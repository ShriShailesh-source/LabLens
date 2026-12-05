"""Hybrid evaluator that retains deterministic and semantic findings separately."""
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
}


class HybridEvaluator(Evaluator):
    """Combine deterministic and semantic evaluations without masking failures.

    The combined score is the arithmetic mean of semantic overall score and a
    deterministic binary score (100 for deterministic pass, 0 for failure).
    A case passes only when both evaluators pass.
    """
    method = "hybrid_v1"
    method_type = "hybrid"

    def __init__(self, deterministic: DeterministicEvaluator | None = None, semantic: SemanticEvaluator | None = None):
        self.deterministic = deterministic or DeterministicEvaluator()
        self.semantic = semantic or SemanticEvaluator()

    def evaluate(self, case: dict[str, Any], response: str) -> Awaitable[dict[str, Any]]:
        return self._evaluate(case, response)

    async def _evaluate(self, case: dict[str, Any], response: str) -> dict[str, Any]:
        deterministic = self.deterministic.evaluate(case, response)
        semantic = await self.semantic.evaluate(case, response)
        deterministic_findings = [{**finding, "source": "deterministic"} for finding in deterministic["findings"]]
        semantic_findings = semantic["semantic_findings"]
        merged = []
        used_semantic: set[int] = set()
        for item in deterministic_findings:
            equivalent_types = EQUIVALENT_SEMANTIC_TYPES.get(item["type"], set())
            equivalent_index = next((index for index, other in enumerate(semantic_findings)
                if index not in used_semantic and other["type"] in equivalent_types), None)
            if equivalent_index is None:
                merged.append(item)
            else:
                used_semantic.add(equivalent_index)
                merged.append({**item, "source": "hybrid", "sources": ["deterministic", "semantic"],
                    "semantic_corroboration": semantic_findings[equivalent_index]})
        merged.extend({**item, "source": "semantic"} for index, item in enumerate(semantic_findings) if index not in used_semantic)
        deterministic_score = 100 if deterministic["passed"] else 0
        semantic_score = semantic["overall_score"]
        combined_score = round((deterministic_score + semantic_score) / 2, 2)
        passed = deterministic["passed"] and semantic["passed"]
        review = deterministic["human_review_required"] or semantic["human_review_required"]
        return {"passed": passed, "overall_score": combined_score, "findings": merged,
            "deterministic_findings": deterministic_findings, "semantic_findings": semantic_findings,
            "semantic": semantic["semantic"], "method": self.method, "method_type": self.method_type,
            "score_formula": "mean(semantic_overall_score, deterministic_binary_score); deterministic pass=100, fail=0",
            "human_review_required": review,
            "limitations": deterministic["limitations"] + semantic["limitations"]}
