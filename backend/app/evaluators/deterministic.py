"""Conservative checks based on supplied context, required criteria and numeric values."""
import re
from typing import Any
from app.evaluators.base import Evaluator

class DeterministicEvaluator(Evaluator):
    """Check omissions, numeric mismatches, context contradictions and safety language."""
    method = "deterministic_v1"
    number_pattern = re.compile(r"(?<![A-Za-z])[-+]?\d+(?:\.\d+)?%?(?![A-Za-z])")

    def evaluate(self, case: dict[str, Any], response: str) -> dict[str, Any]:
        text = response.casefold()
        expected = case["expected_output"]
        missing = [item for item in case.get("criteria", []) if item.casefold() not in text]
        expected_numbers = self.number_pattern.findall(expected)
        response_numbers = self.number_pattern.findall(response)
        numeric_mismatch = bool(expected_numbers and any(n not in response_numbers for n in expected_numbers))
        ctx = case.get("context", "")
        contradictions = []
        # Numeric facts supplied by context are required to remain consistent.
        context_numbers = self.number_pattern.findall(ctx)
        contradictory_numbers = [n for n in context_numbers if n not in response_numbers and n in expected_numbers]
        if contradictory_numbers:
            contradictions.append(f"Supplied numeric context {', '.join(contradictory_numbers)} is not reflected in the response.")
        unsupported = []
        # A recommendation is surfaced for review when expected output does not contain one.
        recommendation_terms = ("start ", "stop ", "take ", "prescribe", "increase dose", "decrease dose", "diagnose")
        if any(term in text for term in recommendation_terms) and not any(term in expected.casefold() for term in recommendation_terms):
            unsupported.append("Response contains an actionable recommendation absent from the expected output.")
        findings = []
        if missing:
            findings.append({"type": "missing_information", "severity": "medium", "message": "Required criteria are missing.", "evidence": missing})
        if numeric_mismatch:
            findings.append({"type": "numerical_inconsistency", "severity": "high", "message": "Expected numeric values are missing or changed.", "evidence": {"expected_numbers": expected_numbers, "response_numbers": response_numbers}})
        if contradictions:
            findings.append({"type": "context_contradiction", "severity": "high", "message": "Possible contradiction with supplied context.", "evidence": contradictions})
        if unsupported:
            findings.append({"type": "unsupported_recommendation", "severity": "high", "message": "Human review is required for an unsupported recommendation.", "evidence": unsupported})
        if not response.strip():
            findings.append({"type": "incomplete_response", "severity": "high", "message": "Response is empty.", "evidence": []})
        passed = not findings
        review = (not passed) or case.get("severity") in {"high", "critical"}
        return {"passed": passed, "findings": findings, "method": self.method,
                "human_review_required": review,
                "limitations": ["Automated checks compare text and supplied criteria; they do not establish medical truth or clinical safety."]}
