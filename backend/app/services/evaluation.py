"""Orchestration and aggregation for evaluation runs."""
from collections import Counter
from typing import Any
from app.evaluators.deterministic import DeterministicEvaluator

evaluator = DeterministicEvaluator()

def evaluate_cases(cases: list[dict[str, Any]], outputs: list[dict[str, str]]) -> tuple[list[dict], dict, float]:
    """Evaluate outputs against matching cases and aggregate transparent metrics."""
    case_ids = [case["id"] for case in cases]
    duplicate_cases = sorted(key for key, count in Counter(case_ids).items() if count > 1)
    if duplicate_cases:
        raise ValueError(f"Dataset contains duplicate case IDs: {duplicate_cases}")
    output_ids = [item["case_id"] for item in outputs]
    duplicate_outputs = sorted(key for key, count in Counter(output_ids).items() if count > 1)
    if duplicate_outputs:
        raise ValueError(f"Outputs contain duplicate case IDs: {duplicate_outputs}")
    by_id = {item["case_id"]: item["response"] for item in outputs}
    case_by_id = {case["id"]: case for case in cases}
    unknown = set(by_id) - set(case_by_id)
    missing = set(case_by_id) - set(by_id)
    if unknown or missing:
        raise ValueError(f"Output IDs must exactly match dataset cases; unknown={sorted(unknown)}, missing={sorted(missing)}")
    results = []
    categories: dict[str, list[bool]] = {}
    for case in cases:
        finding = evaluator.evaluate(case, by_id[case["id"]])
        categories.setdefault(case["category"], []).append(finding["passed"])
        results.append({"case_id": case["id"], "category": case["category"], "severity": case["severity"],
                        "input": case["input"], "expected_output": case["expected_output"],
                        "response": by_id[case["id"]], **finding})
    passed = sum(item["passed"] for item in results)
    counts = Counter(item["category"] for item in results if not item["passed"])
    summary = {"total": len(results), "passed": passed, "failed": len(results)-passed,
               "pass_rate": round(passed/len(results), 4) if results else 0,
               "failure_rate": round((len(results)-passed)/len(results), 4) if results else 0,
               "by_category": {category: {"total": len(values), "passed": sum(values), "failed": len(values)-sum(values), "pass_rate": round(sum(values)/len(values), 4)} for category, values in categories.items()},
               "failures_by_category": dict(counts)}
    return results, summary, summary["pass_rate"]

def compare_results(results_a: list[dict], results_b: list[dict]) -> dict:
    """Compare case-level outcomes; count regressions and improvements."""
    a, b = {r["case_id"]: r for r in results_a}, {r["case_id"]: r for r in results_b}
    regressions = sorted(key for key in a.keys() & b.keys() if a[key]["passed"] and not b[key]["passed"])
    improvements = sorted(key for key in a.keys() & b.keys() if not a[key]["passed"] and b[key]["passed"])
    differences = []
    for key in sorted(a.keys() | b.keys()):
        left, right = a.get(key), b.get(key)
        if left is None or right is None:
            change = "missing_from_a" if left is None else "missing_from_b"
        elif left["passed"] and not right["passed"]:
            change = "regression"
        elif not left["passed"] and right["passed"]:
            change = "improvement"
        else:
            change = "unchanged"
        differences.append({"case_id": key, "change": change,
            "response_a": left.get("response") if left else None,
            "response_b": right.get("response") if right else None,
            "findings_a": left.get("findings", []) if left else [],
            "findings_b": right.get("findings", []) if right else []})
    return {"regression_count": len(regressions), "improvement_count": len(improvements),
            "regressions": regressions, "improvements": improvements,
            "case_differences": differences,
            "summary_a": {"total": len(a), "passed": sum(x["passed"] for x in a.values()), "pass_rate": round(sum(x["passed"] for x in a.values())/len(a), 4) if a else 0},
            "summary_b": {"total": len(b), "passed": sum(x["passed"] for x in b.values()), "pass_rate": round(sum(x["passed"] for x in b.values())/len(b), 4) if b else 0}}
