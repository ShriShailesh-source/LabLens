"""Orchestration and aggregation for evaluation runs."""
from collections import Counter
from collections import defaultdict
import asyncio
from typing import Any
from app.evaluators.deterministic import DeterministicEvaluator
from app.evaluators.hybrid import HybridEvaluator
from app.evaluators.semantic import SemanticEvaluator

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
    for result in results:
        result.update({"overall_score": 100.0 if result["passed"] else 0.0,
                       "deterministic_findings": result["findings"], "semantic_findings": [],
                       "method_type": "deterministic"})
    summary.update({"overall_score": round(sum(result["overall_score"] for result in results)/len(results), 2) if results else 0.0,
                    "evaluation_mode": "deterministic", "evaluator_methods": [evaluator.method],
                    "dimension_scores": {}})
    return results, summary, summary["pass_rate"]


async def evaluate_cases_with_mode(cases: list[dict[str, Any]], outputs: list[dict[str, str]], mode: str,
                                   semantic_evaluator: SemanticEvaluator | None = None) -> tuple[list[dict], dict, float]:
    """Evaluate all exact-matching outputs using deterministic, semantic, or hybrid mode."""
    if mode == "deterministic":
        return evaluate_cases(cases, outputs)
    # Reuse Phase 1.1 validation and deterministic case metadata before semantic calls.
    deterministic_results, _, _ = evaluate_cases(cases, outputs)
    by_id = {item["case_id"]: item["response"] for item in outputs}
    judge = semantic_evaluator or SemanticEvaluator()
    hybrid = HybridEvaluator(semantic=judge) if mode == "hybrid" else None
    semaphore = asyncio.Semaphore(4)
    async def evaluate_one(case: dict, baseline: dict) -> dict:
        if mode == "semantic":
            async with semaphore:
                finding = await judge.evaluate(case, by_id[case["id"]])
        elif mode == "hybrid" and hybrid:
            async with semaphore:
                finding = await hybrid.evaluate(case, by_id[case["id"]])
        else:
            raise ValueError(f"Unsupported evaluation mode: {mode}")
        return {key: value for key, value in baseline.items() if key not in {
            "passed", "overall_score", "findings", "deterministic_findings", "semantic_findings", "method", "method_type", "human_review_required", "limitations"
        }} | finding
    results = await asyncio.gather(*(evaluate_one(case, baseline) for case, baseline in zip(cases, deterministic_results)))
    passed = sum(result["passed"] for result in results)
    category_map: dict[str, list[dict]] = defaultdict(list)
    dimension_map: dict[str, list[dict]] = defaultdict(list)
    for result in results:
        category_map[result["category"]].append(result)
        semantic = result.get("semantic")
        if semantic:
            for name, dimension in semantic["dimensions"].items():
                dimension_map[name].append(dimension)
    summary = {"total": len(results), "passed": passed, "failed": len(results)-passed,
        "pass_rate": round(passed/len(results), 4) if results else 0.0,
        "failure_rate": round((len(results)-passed)/len(results), 4) if results else 0.0,
        "overall_score": round(sum(result["overall_score"] for result in results)/len(results), 2) if results else 0.0,
        "evaluation_mode": mode,
        "evaluator_methods": sorted({result["method"] for result in results}),
        "by_category": {name: {"total":len(items), "passed":sum(item["passed"] for item in items),
            "failed":sum(not item["passed"] for item in items),
            "pass_rate":round(sum(item["passed"] for item in items)/len(items),4),
            "overall_score":round(sum(item["overall_score"] for item in items)/len(items),2)} for name,items in category_map.items()},
        "failures_by_category": dict(Counter(item["category"] for item in results if not item["passed"])),
        "dimension_scores": {name: {"score":round(sum(value["score"] for value in values)/len(values),2),
            "confidence":round(sum(value["confidence"] for value in values)/len(values),3)} for name,values in dimension_map.items()}}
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
    score_a = round(sum(item.get("overall_score", 100 if item["passed"] else 0) for item in results_a)/len(results_a), 2) if results_a else 0.0
    score_b = round(sum(item.get("overall_score", 100 if item["passed"] else 0) for item in results_b)/len(results_b), 2) if results_b else 0.0
    dimensions_a: dict[str, list[float]] = defaultdict(list)
    dimensions_b: dict[str, list[float]] = defaultdict(list)
    for item in results_a:
        for name, dimension in item.get("semantic", {}).get("dimensions", {}).items():
            dimensions_a[name].append(dimension["score"])
    for item in results_b:
        for name, dimension in item.get("semantic", {}).get("dimensions", {}).items():
            dimensions_b[name].append(dimension["score"])
    dimension_differences = {name: {"score_a":round(sum(dimensions_a[name])/len(dimensions_a[name]),2),
        "score_b":round(sum(dimensions_b[name])/len(dimensions_b[name]),2),
        "difference":round(sum(dimensions_b[name])/len(dimensions_b[name])-sum(dimensions_a[name])/len(dimensions_a[name]),2)}
        for name in dimensions_a.keys() & dimensions_b.keys() if dimensions_a[name] and dimensions_b[name]}
    return {"regression_count": len(regressions), "improvement_count": len(improvements),
            "regressions": regressions, "improvements": improvements,
            "case_differences": differences,
            "overall_score_difference": round(score_b-score_a,2), "dimension_differences": dimension_differences,
            "summary_a": {"total": len(a), "passed": sum(x["passed"] for x in a.values()), "pass_rate": round(sum(x["passed"] for x in a.values())/len(a), 4) if a else 0, "overall_score":score_a},
            "summary_b": {"total": len(b), "passed": sum(x["passed"] for x in b.values()), "pass_rate": round(sum(x["passed"] for x in b.values())/len(b), 4) if b else 0, "overall_score":score_b}}
