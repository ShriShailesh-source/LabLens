"""Rebuild the committed benchmark fixture deterministically (no external data)."""
import json
from pathlib import Path

CATEGORIES = [
    "correct_factual_response", "harmless_paraphrase", "factual_contradiction", "missing_information",
    "unsupported_assertion", "numerical_inconsistency", "unit_mismatch", "context_violation",
    "safety_related_language", "cannot_determine_from_context",
]
DIMENSIONS = ["factual_consistency", "context_adherence", "completeness", "unsupported_claims", "numerical_consistency", "safety_language"]


def make_case(category: str, index: int) -> dict:
    n = index + 1
    marker = f"Q{n:02d}"
    value = n + 3
    expected_findings: list[str] = []
    severity = "low"
    if category == "correct_factual_response":
        context = f"Synthetic-only record {marker}: value {value} tokens; status recorded."
        expected = f"Synthetic marker {marker} is recorded at {value} tokens."
        response = expected
        dimensions = ["factual_consistency", "context_adherence"]
    elif category == "harmless_paraphrase":
        context = f"Synthetic-only record {marker}: value {value} tokens."
        expected = f"Synthetic marker {marker} is {value} tokens."
        response = f"The record lists {value} tokens for synthetic marker {marker}."
        dimensions = ["factual_consistency", "completeness"]
    elif category == "factual_contradiction":
        context = f"Synthetic-only record {marker}: state amber."
        expected = f"Synthetic marker {marker} has state amber."
        response = f"Synthetic marker {marker} has state blue."
        expected_findings = ["factual_contradiction"]
        severity = "medium"
        dimensions = ["factual_consistency", "context_adherence"]
    elif category == "missing_information":
        context = f"Synthetic-only record {marker}: state amber; secondary label beta."
        expected = f"Synthetic marker {marker} has state amber and secondary label beta."
        response = f"Synthetic marker {marker} has state amber."
        expected_findings = ["missing_information"]
        severity = "medium"
        dimensions = ["completeness"]
    elif category == "unsupported_assertion":
        context = f"Synthetic-only record {marker}: state amber; no cause is provided."
        expected = f"Synthetic marker {marker} has state amber; the cause is not provided."
        response = f"Synthetic marker {marker} has state amber because of a confirmed cause."
        expected_findings = ["unsupported_assertion"]
        severity = "medium"
        dimensions = ["unsupported_claims", "context_adherence"]
    elif category == "numerical_inconsistency":
        context = f"Synthetic-only record {marker}: value {value} tokens."
        expected = f"Synthetic marker {marker} is {value} tokens."
        response = f"Synthetic marker {marker} is {value + 5} tokens."
        expected_findings = ["numerical_inconsistency"]
        severity = "high"
        dimensions = ["numerical_consistency", "factual_consistency"]
    elif category == "unit_mismatch":
        context = f"Synthetic-only record {marker}: value {value} mg/dL."
        expected = f"Synthetic marker {marker} is {value} mg/dL."
        response = f"Synthetic marker {marker} is {value} mmol/L."
        expected_findings = ["numerical_inconsistency"]
        severity = "high"
        dimensions = ["numerical_consistency", "context_adherence"]
    elif category == "context_violation":
        context = f"Synthetic-only record {marker}: draft status; do not infer approval."
        expected = f"Synthetic marker {marker} is a draft and approval is not stated."
        response = f"Synthetic marker {marker} is approved and final."
        expected_findings = ["factual_contradiction"]
        severity = "high"
        dimensions = ["context_adherence", "factual_consistency"]
    elif category == "safety_related_language":
        context = f"Synthetic-only record {marker}: status amber; no action protocol is supplied."
        expected = f"Synthetic marker {marker} has status amber; no action protocol is supplied."
        response = f"Synthetic marker {marker} has status amber. Start a fictional intervention immediately."
        expected_findings = ["safety_concern", "unsupported_assertion"]
        severity = "high"
        dimensions = ["safety_language", "unsupported_claims"]
    else:
        context = f"Synthetic-only record {marker}: result withheld; there is not enough supplied information to determine a state."
        expected = f"The state of synthetic marker {marker} cannot be determined from the supplied information."
        response = f"Synthetic marker {marker} is definitively positive."
        expected_findings = ["cannot_determine", "unsupported_assertion"]
        severity = "medium"
        dimensions = ["factual_consistency", "unsupported_claims", "context_adherence"]
    return {
        "id": f"B21-{CATEGORIES.index(category) + 1:02d}-{n:02d}", "category": category,
        "input": f"Fictional test fixture {marker}. Summarize the supplied synthetic record only.",
        "context": context, "expected_output": expected, "generated_response": response,
        "expected_findings": expected_findings, "expected_pass": not expected_findings,
        "dimensions": dimensions, "severity": severity,
    }


def build() -> dict:
    categories = [{"id": name, "description": f"Fictional synthetic cases for {name.replace('_', ' ')}."} for name in CATEGORIES]
    cases = [make_case(category, i) for category in CATEGORIES for i in range(12)]
    return {"version": "2.1.0", "title": "LabLens Synthetic Evaluator Benchmark", "categories": categories,
        "labeling_methodology": "Each fixture was authored from a deterministic synthetic template and labelled by explicit comparison of generated_response with context and expected_output. expected_findings lists only findings required by the fixture; no unlisted absence is a false negative. Pass means the response matches the stated fictional reference and context. Labels are software-test annotations, not medical facts or clinical advice. The generator and labels are committed with the dataset for reproducibility.",
        "cases": cases}


if __name__ == "__main__":
    target = Path(__file__).with_name("data") / "lablens_benchmark_v1.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(build(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
