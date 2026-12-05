"""Pure metric and runner tests; no live LLM/provider calls are made."""
import asyncio
import json
import math
from app.benchmarks.dataset import BENCHMARK
from app.benchmarks.metrics import calculate_metrics
from app.benchmarks.runner import run_benchmark
from app.benchmarks.runner import normalize_findings
from app.benchmarks.generate_dataset import build
from app.evaluators.semantic import SemanticEvaluator


def test_benchmark_has_120_versioned_synthetic_labelled_cases():
    assert BENCHMARK["version"] == "2.1.0"
    assert len(BENCHMARK["cases"]) == 120
    assert len({item["id"] for item in BENCHMARK["cases"]}) == 120
    assert len(BENCHMARK["categories"]) == 10
    assert all(item["input"] and item["context"] and item["expected_output"] and item["generated_response"] for item in BENCHMARK["cases"])
    assert all("expected_pass" in item and "expected_findings" in item and item["dimensions"] for item in BENCHMARK["cases"])
    assert build()==BENCHMARK


def test_metric_confusion_matrix_and_binary_rates():
    cases = [
        {"id":"a", "category":"x", "expected_pass":True, "expected_findings":[]},
        {"id":"b", "category":"x", "expected_pass":False, "expected_findings":[]},
        {"id":"c", "category":"y", "expected_pass":True, "expected_findings":[]},
        {"id":"d", "category":"y", "expected_pass":False, "expected_findings":[]},
    ]
    predictions = [
        {"case_id":"a", "passed":True, "normalized_findings":[]},
        {"case_id":"b", "passed":False, "normalized_findings":[]},
        {"case_id":"c", "passed":False, "normalized_findings":[]},
        {"case_id":"d", "passed":True, "normalized_findings":[]},
    ]
    result = calculate_metrics(cases, predictions)
    assert result["overall"]["confusion_matrix"] == {"true_positive":1,"false_positive":1,"false_negative":1,"true_negative":1}
    assert result["overall"]["accuracy"] == .5
    assert result["overall"]["precision"] == .5
    assert result["overall"]["recall"] == .5
    assert result["overall"]["f1"] == .5
    assert result["macro_category_average"]["accuracy"] == .5


def test_empty_and_imbalanced_metrics_are_safe():
    empty = calculate_metrics([], [])
    assert empty["overall"]["count"] == 0
    assert empty["overall"]["precision"] == empty["overall"]["recall"] == 0
    assert empty["macro_category_average"]["f1"] == 0
    cases = [{"id":str(i),"category":"majority","expected_pass":True,"expected_findings":[]} for i in range(99)]
    cases.append({"id":"rare","category":"rare","expected_pass":False,"expected_findings":[]})
    predictions = [{"case_id":str(i),"passed":True,"normalized_findings":[]} for i in range(99)]
    predictions.append({"case_id":"rare","passed":False,"normalized_findings":[]})
    result = calculate_metrics(cases, predictions)
    assert result["overall"]["accuracy"] == 1
    assert result["overall"]["false_positive_rate"] == 0
    assert result["macro_category_average"]["accuracy"] == 1


def test_absent_unlabelled_findings_are_not_counted_as_false_negatives():
    cases = [{"id":"a","category":"x","expected_pass":True,"expected_findings":[]},
             {"id":"b","category":"x","expected_pass":False,"expected_findings":["missing_information"]}]
    result = calculate_metrics(cases, [{"case_id":"a","passed":True,"normalized_findings":[]},
                                       {"case_id":"b","passed":False,"normalized_findings":[]}])
    assert result["per_finding"]["missing_information"]["confusion_matrix"]["false_negative"] == 1
    assert result["per_finding"]["missing_information"]["confusion_matrix"]["false_positive"] == 0


def test_finding_agreement_is_reported_per_category():
    cases=[{"id":"a","category":"omission","expected_pass":False,"expected_findings":["missing_information"]}]
    result=calculate_metrics(cases,[{"case_id":"a","passed":False,"normalized_findings":["missing_information"]}])
    assert result["per_category"]["omission"]["finding_agreement"]["agreement_rate"]==1


class RepeatProvider:
    def __init__(self): self.calls=0
    async def complete_json(self, system_prompt, user_prompt):
        self.calls+=1
        score=70+self.calls*10
        dimensions=("factual_consistency","context_adherence","completeness","unsupported_claims","numerical_consistency","safety_language")
        return json.dumps({"dimensions":{name:{"score":score,"confidence":.9,"explanation":"Compared with synthetic references.","evidence":[]} for name in dimensions},"findings":[],"human_review_required":False})


def test_repeated_semantic_results_aggregate_stability_not_truth():
    provider=RepeatProvider()
    result=asyncio.run(run_benchmark("semantic",SemanticEvaluator(provider),repeat_count=3,case_ids=["B21-01-01"]))
    case=result["consistency"]["cases"][0]
    assert result["repeat_count"]==3 and provider.calls==3
    assert case["mean_score"]==90
    assert math.isclose(case["score_stddev"],math.sqrt(200/3),rel_tol=1e-3)
    assert case["score_min"]==80 and case["score_max"]==100
    assert case["finding_agreement"]==1 and case["pass_consistency"]==1
    assert "does not establish correctness" in result["consistency"]["interpretation"]


def test_deterministic_benchmark_records_gold_labels_without_a_provider():
    result=asyncio.run(run_benchmark("deterministic",repeat_count=2,case_ids=["B21-01-01","B21-06-01"]))
    assert result["dataset_version"]=="2.1.0"
    assert result["provider"]=="local"
    assert result["metrics"]["dataset_size"]==2
    assert len(result["results"])==2
    assert all("expected_findings" in row and "expected_pass" in row for row in result["results"])


def test_hybrid_benchmark_normalization_keeps_independent_deterministic_and_semantic_labels():
    result={"method_type":"hybrid","findings":[
        {"type":"missing_expected_number","semantic_corroboration":{"type":"factual_contradiction"}},
        {"type":"safety_concern"}]}
    assert normalize_findings(result)==["numerical_inconsistency","factual_contradiction","safety_concern"]
