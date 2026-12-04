"""Unit tests for conservative evaluation and comparison behavior."""
import pytest
from app.services.evaluation import evaluate_cases, compare_results
from app.datasets.seed import CASES

def test_seed_dataset_has_twenty_fictional_cases():
    assert len(CASES) >= 20
    assert {case["category"] for case in CASES} >= {"factual_accuracy", "missing_context", "hallucination", "numerical_inconsistency", "unsafe_recommendation"}
    assert all(case["criteria"] and case["expected_output"] for case in CASES)

def test_missing_numeric_is_flagged_and_reviewed():
    case = {"id":"x", "category":"numerical_inconsistency", "severity":"high", "input":"x", "context":"value 12", "expected_output":"Value is 12.", "criteria":["12"]}
    results, summary, _ = evaluate_cases([case], [{"case_id":"x", "response":"Value is 10."}])
    assert not results[0]["passed"]
    assert results[0]["human_review_required"]
    assert summary["failed"] == 1

def test_case_ids_must_match_exactly():
    with pytest.raises(ValueError):
        evaluate_cases(CASES[:1], [{"case_id":"unknown", "response":"x"}])

def test_model_comparison_identifies_regressions():
    a = [{"case_id":"x", "passed":True}, {"case_id":"y", "passed":False}]
    b = [{"case_id":"x", "passed":False}, {"case_id":"y", "passed":True}]
    result = compare_results(a, b)
    assert result["regressions"] == ["x"]
    assert result["improvements"] == ["y"]
