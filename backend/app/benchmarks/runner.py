"""Evaluate versioned gold cases with a selected evaluator and optional repeats."""
import asyncio
from datetime import datetime, timezone
from typing import Any
from app.benchmarks.dataset import BENCHMARK
from app.benchmarks.metrics import calculate_metrics
from app.evaluators.deterministic import DeterministicEvaluator
from app.evaluators.semantic import SemanticEvaluator
from app.evaluators.hybrid import HybridEvaluator
from app.evaluators.provider import LLMConfig

BENCHMARK_EVALUATOR_VERSION = "lablens-evaluators-2.1.0"
NORMALIZED_TYPE = {
    "missing_expected_number": "numerical_inconsistency", "unit_mismatch": "numerical_inconsistency",
    "unexpected_number": "numerical_inconsistency", "context_contradiction": "factual_contradiction",
    "unsupported_recommendation": "unsupported_assertion", "incomplete_response": "missing_information",
    "missing_information": "missing_information", "factual_contradiction": "factual_contradiction",
    "harmless_paraphrase": "harmless_paraphrase", "numerical_inconsistency": "numerical_inconsistency",
    "unsupported_assertion": "unsupported_assertion", "safety_concern": "safety_concern",
    "cannot_determine": "cannot_determine",
}


def normalize_findings(result: dict) -> list[str]:
    kinds = []
    findings = result.get("findings", []) if result.get("method_type") == "hybrid" else (result.get("semantic_findings", []) or result.get("findings", []))
    expanded = []
    for item in findings:
        expanded.append(item)
        if item.get("semantic_corroboration"):
            expanded.append(item["semantic_corroboration"])
    for item in expanded:
        kind = item.get("kind") or item.get("type")
        normalized = NORMALIZED_TYPE.get(kind)
        if normalized and normalized not in kinds:
            kinds.append(normalized)
    return kinds


async def run_benchmark(mode: str, semantic_evaluator: SemanticEvaluator | None = None,
                        repeat_count: int = 1, case_ids: list[str] | None = None) -> dict[str, Any]:
    selected = [item for item in BENCHMARK["cases"] if case_ids is None or item["id"] in case_ids]
    if case_ids is not None and len(selected) != len(set(case_ids)):
        unknown = sorted(set(case_ids) - {item["id"] for item in BENCHMARK["cases"]})
        raise ValueError(f"Unknown benchmark case IDs: {unknown}")
    if repeat_count < 1 or repeat_count > 20:
        raise ValueError("repeat_count must be between 1 and 20")
    if mode not in {"deterministic", "semantic", "hybrid"}:
        raise ValueError("Unsupported benchmark mode")
    evaluator = DeterministicEvaluator()
    semantic = semantic_evaluator or SemanticEvaluator()
    hybrid = HybridEvaluator(semantic=semantic)
    per_case_runs: dict[str, list[dict]] = {case["id"]: [] for case in selected}
    semaphore = asyncio.Semaphore(4)

    async def one(case: dict) -> dict:
        if mode == "deterministic":
            result = evaluator.evaluate(case, case["generated_response"])
        else:
            async with semaphore:
                result = await (semantic.evaluate(case, case["generated_response"]) if mode == "semantic"
                                else hybrid.evaluate(case, case["generated_response"]))
        return {"case_id": case["id"], "category": case["category"], "passed": result["passed"],
                "score": float(result.get("overall_score", 100 if result["passed"] else 0)),
                "findings": result.get("findings", []), "normalized_findings": normalize_findings(result),
                "expected_pass": case["expected_pass"], "expected_findings": case["expected_findings"]}

    for _ in range(repeat_count):
        evaluated = await asyncio.gather(*(one(case) for case in selected))
        for result in evaluated:
            per_case_runs[result["case_id"]].append(result)
    aggregated = []
    consistency_cases = []
    for case in selected:
        runs = per_case_runs[case["id"]]
        # The first execution supplies the confusion matrix outcome; repeats are
        # retained separately and never counted as extra independent cases.
        aggregated.append(runs[0])
        score_values = [run["score"] for run in runs]
        mean_score = sum(score_values) / len(score_values)
        variance = sum((value - mean_score) ** 2 for value in score_values) / len(score_values)
        finding_sets = [set(run["normalized_findings"]) for run in runs]
        agreement = sum(len(finding_sets[0] & finding) / len(finding_sets[0] | finding) if finding_sets[0] | finding else 1.0
                        for finding in finding_sets) / len(finding_sets)
        consistency_cases.append({"case_id": case["id"], "mean_score": round(mean_score, 4),
            "score_stddev": round(variance ** 0.5, 4), "score_min": min(score_values), "score_max": max(score_values),
            "finding_agreement": round(agreement, 4),
            "pass_consistency": round(sum(run["passed"] == runs[0]["passed"] for run in runs) / len(runs), 4),
            "runs": runs})
    scores = [item["mean_score"] for item in consistency_cases]
    consistency = {"repeat_count": repeat_count, "mean_score": round(sum(scores) / len(scores), 4) if scores else 0.0,
        "score_stddev_mean": round(sum(item["score_stddev"] for item in consistency_cases) / len(consistency_cases), 4) if consistency_cases else 0.0,
        "score_min": min((item["score_min"] for item in consistency_cases), default=0),
        "score_max": max((item["score_max"] for item in consistency_cases), default=0),
        "finding_agreement_mean": round(sum(item["finding_agreement"] for item in consistency_cases) / len(consistency_cases), 4) if consistency_cases else 0.0,
        "pass_consistency_mean": round(sum(item["pass_consistency"] for item in consistency_cases) / len(consistency_cases), 4) if consistency_cases else 0.0,
        "cases": consistency_cases,
        "interpretation": "Repeated-run consistency measures output stability only; it does not establish correctness."}
    judge_provider = getattr(semantic, "_provider", None)
    config = LLMConfig.from_env()
    provider = "local" if mode == "deterministic" else getattr(judge_provider, "provider_name", "mock_or_custom")
    model = "none" if mode == "deterministic" else (getattr(judge_provider, "model", None) or config.model or "mock_or_custom")
    return {"dataset_version": BENCHMARK["version"], "evaluator_version": BENCHMARK_EVALUATOR_VERSION,
        "provider": provider, "provider_model": model, "mode": mode, "repeat_count": repeat_count,
        "run_timestamp": datetime.now(timezone.utc).isoformat(), "metrics": calculate_metrics(selected, aggregated),
        "results": aggregated, "consistency": consistency, "labeling_methodology": BENCHMARK["labeling_methodology"]}
