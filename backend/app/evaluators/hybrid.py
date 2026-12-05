"""Hybrid evaluation with conservative, evidence-based finding deduplication."""
import re
from collections.abc import Awaitable
from typing import Any
from app.evaluators.base import Evaluator
from app.evaluators.deterministic import DeterministicEvaluator
from app.evaluators.semantic import SemanticEvaluator

EQUIVALENT_SEMANTIC_TYPES = {
    "missing_information": {"missing_information"},
    "numerical_inconsistency": {"numerical_inconsistency", "missing_information"},
    "context_contradiction": {"factual_contradiction", "numerical_inconsistency"},
    "missing_expected_number": {"factual_contradiction", "missing_information", "numerical_inconsistency"},
    "unit_mismatch": {"numerical_inconsistency", "factual_contradiction"},
    "unexpected_number": {"factual_contradiction", "numerical_inconsistency", "unsupported_assertion"},
    "unsupported_recommendation": {"safety_concern", "unsupported_assertion"},
    "incomplete_response": {"missing_information"},
}
EXPECTED_DIMENSION = {
    "missing_information": "completeness", "numerical_inconsistency": "numerical_consistency",
    "context_contradiction": "factual_consistency", "missing_expected_number": "numerical_consistency",
    "unit_mismatch": "numerical_consistency", "unexpected_number": "unsupported_claims",
    "unsupported_recommendation": "safety_language", "incomplete_response": "completeness",
}
EXPECTED_FIELDS = {
    "missing_information": {"criteria"}, "numerical_inconsistency": {"expected_output.numeric_values", "expected_output.measurement_units", "response.numeric_claims"},
    "context_contradiction": {"response.numeric_claims"}, "missing_expected_number": {"expected_output.numeric_values"},
    "unit_mismatch": {"expected_output.measurement_units"}, "unexpected_number": {"response.numeric_claims"},
    "unsupported_recommendation": {"response.recommendations"}, "incomplete_response": {"response"},
}
GENERIC_EVIDENCE_TOKENS = {"is", "are", "was", "were", "the", "a", "an", "and", "or", "to", "of", "in", "on", "it", "this", "that", "value", "values", "result", "results", "response", "reference", "expected", "marker", "claim", "number", "measurement"}


def _evidence_tokens(item: dict[str, Any]) -> set[str]:
    evidence = item.get("evidence", "")
    if isinstance(evidence, dict):
        text = " ".join(str(value) for value in evidence.values())
    elif isinstance(evidence, list):
        text = " ".join(str(value) for value in evidence)
    else:
        text = str(evidence)
    return {token.casefold() for token in re.findall(r"[\w.%-]+", text) if len(token) > 1}


def finding_equivalence(deterministic: dict[str, Any], semantic: dict[str, Any], case_id: str) -> tuple[bool, str]:
    """Match only same-case, same-severity findings with compatible field/dimension and evidence.

    The same type alone is never sufficient. Reasons are returned for auditability.
    """
    if deterministic.get("case_id", case_id) != semantic.get("case_id", case_id):
        return False, "different_case_id"
    kind = deterministic.get("type")
    semantic_kind = semantic.get("type") or semantic.get("kind")
    if semantic_kind not in EQUIVALENT_SEMANTIC_TYPES.get(kind, set()):
        return False, "incompatible_finding_category"
    if deterministic.get("severity") != semantic.get("severity"):
        return False, "severity_mismatch"
    expected_fields = EXPECTED_FIELDS.get(kind)
    if expected_fields and deterministic.get("field") not in expected_fields:
        return False, "field_mismatch"
    expected_dimension = EXPECTED_DIMENSION.get(kind)
    semantic_dimension = semantic.get("dimension") or semantic.get("field")
    if expected_dimension and semantic_dimension != expected_dimension:
        return False, "dimension_mismatch"
    left, right = _evidence_tokens(deterministic), _evidence_tokens(semantic)
    shared = (left & right) - GENERIC_EVIDENCE_TOKENS
    if not shared:
        return False, "no_evidence_overlap"
    return True, f"compatible_category_dimension_severity_and_evidence_overlap:{','.join(sorted(shared)[:8])}"


class HybridEvaluator(Evaluator):
    """Combine deterministic and semantic evaluations without masking failures."""
    method = "hybrid_v2"
    method_type = "hybrid"

    def __init__(self, deterministic: DeterministicEvaluator | None = None, semantic: SemanticEvaluator | None = None):
        self.deterministic = deterministic or DeterministicEvaluator()
        self.semantic = semantic or SemanticEvaluator()

    def evaluate(self, case: dict[str, Any], response: str) -> Awaitable[dict[str, Any]]:
        return self._evaluate(case, response)

    async def _evaluate(self, case: dict[str, Any], response: str) -> dict[str, Any]:
        deterministic = self.deterministic.evaluate(case, response)
        semantic = await self.semantic.evaluate(case, response)
        deterministic_findings = [{**finding, "source": "deterministic", "case_id": case["id"]} for finding in deterministic["findings"]]
        semantic_findings = [{**finding, "case_id": case["id"]} for finding in semantic["semantic_findings"]]
        merged = []
        used_semantic: set[int] = set()
        for finding in deterministic_findings:
            match = None
            reason = None
            for index, candidate in enumerate(semantic_findings):
                if index in used_semantic:
                    continue
                equivalent, why = finding_equivalence(finding, candidate, case["id"])
                if equivalent:
                    match, reason = index, why
                    break
            if match is None:
                merged.append(finding)
            else:
                corroboration = semantic_findings[match]
                used_semantic.add(match)
                merged.append({**finding, "source": "hybrid", "sources": ["deterministic", "semantic"],
                    "semantic_corroboration": corroboration,
                    "original_findings": {"deterministic": finding, "semantic": corroboration},
                    "deduplication_reason": reason})
        merged.extend({**item, "source": "semantic"} for index, item in enumerate(semantic_findings) if index not in used_semantic)
        deterministic_score = 100 if deterministic["passed"] else 0
        semantic_score = semantic["overall_score"]
        combined_score = round((deterministic_score + semantic_score) / 2, 2)
        passed = deterministic["passed"] and semantic["passed"]
        return {"passed": passed, "overall_score": combined_score, "findings": merged,
            "deterministic_findings": deterministic_findings, "semantic_findings": semantic_findings,
            "semantic": semantic["semantic"], "method": self.method, "method_type": self.method_type,
            "score_formula": "mean(semantic_overall_score, deterministic_binary_score); deterministic pass=100, fail=0",
            "human_review_required": deterministic["human_review_required"] or semantic["human_review_required"],
            "limitations": deterministic["limitations"] + semantic["limitations"]}
