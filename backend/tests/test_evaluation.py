"""Unit tests for the deterministic checks and comparison aggregation."""
import pytest
from app.datasets.seed import CASES
from app.evaluators.deterministic import DeterministicEvaluator
from app.services.evaluation import compare_results, evaluate_cases

EVALUATOR = DeterministicEvaluator()


def case(expected: str, context: str = "", criteria: list[str] | None = None) -> dict:
    return {"id":"x", "category":"numerical_inconsistency", "severity":"medium", "input":"Fictional measurement", "context":context, "expected_output":expected, "criteria":criteria or []}


def finding_types(result: dict) -> set[str]:
    return {finding["type"] for finding in result["findings"]}


def test_seed_dataset_has_twenty_fictional_cases():
    assert len(CASES) >= 20
    assert {item["category"] for item in CASES} >= {"factual_accuracy", "missing_context", "hallucination", "numerical_inconsistency", "unsafe_recommendation"}
    assert all(item["criteria"] and item["expected_output"] for item in CASES)


def test_expected_number_missing_is_reported_with_field_evidence():
    result = EVALUATOR.evaluate(case("Value is 12 mg/dL", "Value is 12 mg/dL"), "The value is unavailable.")
    finding = next(item for item in result["findings"] if item["type"] == "missing_expected_number")
    assert finding["field"] == "expected_output.numeric_values"
    assert finding["evidence"]["missing_values"] == ["12 mg/dL"]


def test_unexpected_measurement_value_is_reported_but_context_values_are_allowed():
    expected = case("Value is 12 mg/dL; comparison count is 7", "Value is 12 mg/dL; count is 7")
    okay = EVALUATOR.evaluate(expected, "Value is 12 mg/dL; comparison count is 7; there are 3 notes.")
    assert okay["passed"]  # Unrelated prose count is not a measurement claim.
    changed = EVALUATOR.evaluate(expected, "Value is 13 mg/dL; comparison count is 7.")
    assert "context_contradiction" in finding_types(changed)
    assert not changed["passed"]


def test_unexpected_number_without_context_conflict_is_flagged_when_claim_like():
    result = EVALUATOR.evaluate(case("Marker Q is 12 units"), "Marker Q is 12 units; measured level is 18 units.")
    assert "unexpected_number" in finding_types(result)


def test_labeled_symbol_conflicting_with_context_is_detected():
    result = EVALUATOR.evaluate(case("X is 12", "X=12"), "X=14")
    assert "context_contradiction" in finding_types(result)


def test_decimal_formatting_is_normalized():
    result = EVALUATOR.evaluate(case("Index M is 0.70", criteria=["Index M", "0.70"]), "Index M is 0.7.")
    assert result["passed"]


def test_percentage_and_negative_values_are_parsed():
    result = EVALUATOR.evaluate(case("Change is -1.5%"), "Change is -1.5%.")
    assert result["passed"]
    wrong = EVALUATOR.evaluate(case("Change is -1.5%", "Change is -1.5%"), "Change is 1.5%.")
    assert "context_contradiction" in finding_types(wrong)


def test_unit_mismatch_is_not_accepted_as_same_measurement():
    result = EVALUATOR.evaluate(case("Value is 4 mg/dL", "Value is 4 mg/dL"), "Value is 4 mmol/L.")
    assert "unit_mismatch" in finding_types(result)
    assert not result["passed"]


def test_ratio_is_one_numeric_value_not_two_independent_numbers():
    assert EVALUATOR.evaluate(case("Ratio is 1:4"), "Ratio is 1:4.")["passed"]


def test_empty_response_is_incomplete_and_requires_review():
    result = EVALUATOR.evaluate(case("Result is 12", criteria=["Result"]), "")
    assert "incomplete_response" in finding_types(result)
    assert result["human_review_required"]


def test_numeric_findings_are_explicitly_deterministic_not_semantic():
    result = EVALUATOR.evaluate(case("The value is 2"), "The value is 2.")
    assert result["method_type"] == "deterministic"
    assert "semantic" in result["limitations"][0]


def test_output_ids_must_match_and_duplicates_are_rejected():
    one_case = [case("Value is 2")]
    with pytest.raises(ValueError, match="unknown=.*other.*missing=.*x"):
        evaluate_cases(one_case, [{"case_id":"other", "response":"Value is 2"}])
    with pytest.raises(ValueError, match="duplicate case IDs"):
        evaluate_cases(one_case, [{"case_id":"x", "response":"Value is 2"}, {"case_id":"x", "response":"Value is 2"}])
    with pytest.raises(ValueError, match="duplicate case IDs"):
        evaluate_cases([case("Value is 2"),case("Value is 2")], [{"case_id":"x", "response":"Value is 2"}])


def test_comparison_identifies_regressions_improvements_and_differences():
    a = [{"case_id":"x", "passed":True, "response":"right", "findings":[]}, {"case_id":"y", "passed":False, "response":"wrong", "findings":[{"type":"missing_information"}]}]
    b = [{"case_id":"x", "passed":False, "response":"changed", "findings":[{"type":"numerical_inconsistency"}]}, {"case_id":"y", "passed":True, "response":"right", "findings":[]}]
    result = compare_results(a,b)
    assert result["regressions"] == ["x"]
    assert result["improvements"] == ["y"]
    assert result["case_differences"][0]["change"] == "regression"
    assert result["case_differences"][0]["findings_b"][0]["type"] == "numerical_inconsistency"
