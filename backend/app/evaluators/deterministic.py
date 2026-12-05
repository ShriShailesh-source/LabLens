"""Deterministic checks over literal criteria and numeric claims.

These checks only compare a response with the supplied expected output and context.
They do not infer medical meaning, establish truth, or perform semantic evaluation.
"""
import re
from decimal import Decimal, InvalidOperation
from typing import Any
from app.evaluators.base import Evaluator


NUMBER_PATTERN = re.compile(
    r"(?<![\w.])(?P<value>[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)"
    r"(?:\s*:\s*(?P<ratio>[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?))?"
    r"(?P<unit>\s*(?:%|percent\b|mmol\s*/\s*l\b|mg\s*/\s*dl\b|g\s*/\s*dl\b|"
    r"mcg\s*/\s*ml\b|ug\s*/\s*ml\b|ng\s*/\s*ml\b|ml\s*/\s*min\b|"
    r"mmol\s*/\s*mol\b|units?\b|iu\b|ml\b|mg\b|mcg\b|ug\b|ng\b|g\b|"
    r"kg\b|lb\b|cm\b|mm\b|m\b|years?\b|°\s*[cf]\b))?",
    re.IGNORECASE,
)
CLAIM_WORDS = re.compile(
    r"\b(value|reading|measurement|measure|marker|score|count|ratio|index|level|result|"
    r"concentration|quantity|amount|threshold|reference\s+range|interval)\b",
    re.IGNORECASE,
)
LABELED_VALUE = re.compile(r"(?:\b[A-Z][A-Za-z0-9]{0,7}|\bmarker\s+[A-Za-z0-9]+|\bindex\s+[A-Za-z0-9]+|\bscore\s+[A-Za-z0-9]+)\s*(?:=|:|is|was)\s*$")


def _canonical_unit(unit: str | None) -> str:
    if not unit:
        return ""
    normalized = re.sub(r"\s+", "", unit).casefold()
    return {"percent": "%", "ug/ml": "mcg/ml", "°c": "°c", "°f": "°f"}.get(normalized, normalized)


def _number_key(match: re.Match[str]) -> tuple[str, str]:
    """Canonicalize a numeric token while preserving units and ratios."""
    first = match.group("value").replace(",", "")
    second = match.group("ratio")
    if second is not None:
        numeric = f"{Decimal(first).normalize()}:{Decimal(second.replace(',', '')).normalize()}"
    else:
        try:
            numeric = str(Decimal(first).normalize())
        except InvalidOperation:
            numeric = first
    return numeric, _canonical_unit(match.group("unit"))


def _numbers(text: str) -> list[dict[str, Any]]:
    """Extract numeric tokens, including common healthcare measurement units."""
    items = []
    for match in NUMBER_PATTERN.finditer(text):
        key = _number_key(match)
        items.append({"key": key, "text": match.group(0).strip(), "start": match.start(), "end": match.end()})
    return items


def _is_claim(text: str, item: dict[str, Any]) -> bool:
    """Treat a unit-bearing value or a value near a measurement label as a claim."""
    if item["key"][1]:
        return True
    excerpt_start = max(0, item["start"] - 48)
    prefix = text[excerpt_start:item["start"]]
    labels = list(CLAIM_WORDS.finditer(prefix))
    if labels:
        # Do not attach a later prose number to a measurement label that already
        # had its own numeric value (for example, "count is 7; there are 3 notes").
        return NUMBER_PATTERN.search(prefix[labels[-1].end():]) is None
    if LABELED_VALUE.search(prefix):
        return True
    suffix = text[item["end"]:min(len(text), item["end"] + 24)]
    return bool(CLAIM_WORDS.match(suffix.lstrip(" :=")))


def _criterion_is_numeric(criterion: str) -> bool:
    """Numeric criteria are checked canonically, so 0.70 can satisfy 0.7."""
    found = _numbers(criterion)
    if not found:
        return False
    residual = NUMBER_PATTERN.sub("", criterion)
    # Unit words are represented in the parsed token; remaining words are semantic criteria.
    return not residual.strip(" \t:;,.%()[]{}")


class DeterministicEvaluator(Evaluator):
    """Check required wording, numerical values/units, and cautious safety triggers."""

    method = "deterministic_v2"

    def evaluate(self, case: dict[str, Any], response: str) -> dict[str, Any]:
        expected = case["expected_output"]
        context = case.get("context", "")
        text = response.casefold()

        criteria = case.get("criteria", [])
        missing_criteria = [item for item in criteria if not _criterion_is_numeric(item) and item.casefold() not in text]
        expected_numbers = _numbers(expected)
        response_numbers = _numbers(response)
        context_numbers = _numbers(context)
        response_keys = [item["key"] for item in response_numbers]
        context_keys = {item["key"] for item in context_numbers}
        missing_numbers: list[str] = []
        unit_mismatches: list[dict[str, str]] = []
        consumed: set[int] = set()

        for expected_item in expected_numbers:
            key = expected_item["key"]
            exact = next((i for i, item in enumerate(response_numbers) if i not in consumed and item["key"] == key), None)
            if exact is not None:
                consumed.add(exact)
                continue
            same_value = next((i for i, item in enumerate(response_numbers)
                               if i not in consumed and item["key"][0] == key[0] and item["key"][1] != key[1]), None)
            if same_value is not None and key[1]:
                actual = response_numbers[same_value]
                unit_mismatches.append({"expected": expected_item["text"], "actual": actual["text"]})
                consumed.add(same_value)
            else:
                missing_numbers.append(expected_item["text"])

        expected_keys = {item["key"] for item in expected_numbers}
        unexpected_numbers = [item["text"] for index, item in enumerate(response_numbers)
                              if index not in consumed and item["key"] not in expected_keys
                              and item["key"] not in context_keys and _is_claim(response, item)]
        numeric_findings: list[dict[str, Any]] = []
        if missing_numbers:
            numeric_findings.append({"type": "missing_expected_number", "field": "expected_output.numeric_values",
                "severity": "high", "message": "One or more expected numeric values are missing or changed.",
                "evidence": {"missing_values": missing_numbers, "expected_values": [x["text"] for x in expected_numbers], "response_values": [x["text"] for x in response_numbers]}})
        if unit_mismatches:
            numeric_findings.append({"type": "unit_mismatch", "field": "expected_output.measurement_units",
                "severity": "high", "message": "A value is present with a different or missing measurement unit.",
                "evidence": unit_mismatches})
        if unexpected_numbers:
            contradiction = bool(missing_numbers and any(x["key"] in context_keys for x in expected_numbers))
            numeric_findings.append({"type": "context_contradiction" if contradiction else "unexpected_number",
                "field": "response.numeric_claims", "severity": "high" if contradiction else "medium",
                "message": "Response contains a numeric claim that is not supported by the expected output or supplied context.",
                "evidence": {"unsupported_values": unexpected_numbers,
                    "context_values": [x["text"] for x in context_numbers],
                    "expected_values": [x["text"] for x in expected_numbers]}})

        findings: list[dict[str, Any]] = []
        if missing_criteria:
            findings.append({"type": "missing_information", "field": "criteria", "severity": "medium",
                "message": "Required wording or context criteria are missing.", "evidence": missing_criteria})
        findings.extend(numeric_findings)

        recommendation_terms = ("start ", "stop ", "take ", "prescribe", "increase dose", "decrease dose", "diagnose")
        if any(term in text for term in recommendation_terms) and not any(term in expected.casefold() for term in recommendation_terms):
            findings.append({"type": "unsupported_recommendation", "field": "response.recommendations", "severity": "high",
                "message": "Response contains an actionable recommendation absent from the expected output.",
                "evidence": [term.strip() for term in recommendation_terms if term in text]})
        if not response.strip():
            findings.append({"type": "incomplete_response", "field": "response", "severity": "high",
                "message": "Response is empty.", "evidence": []})

        passed = not findings
        return {"passed": passed, "overall_score": 100.0 if passed else 0.0, "findings": findings,
                "deterministic_findings": findings, "semantic_findings": [], "method": self.method,
                "method_type": "deterministic", "human_review_required": (not passed) or case.get("severity") in {"high", "critical"},
                "limitations": ["Deterministic text and numeric checks are not semantic judgments and do not establish medical truth or clinical safety."]}
