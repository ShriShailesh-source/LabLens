"""Metrics against explicitly human-labelled binary outcomes and finding types."""
from collections import Counter, defaultdict
from typing import Any


def _rates(tp: int, fp: int, fn: int, tn: int) -> dict[str, Any]:
    div = lambda n, d: (n / d) if d else 0.0
    precision = div(tp, tp + fp)
    recall = div(tp, tp + fn)
    return {
        "accuracy": div(tp + tn, tp + fp + fn + tn),
        "precision": precision,
        "recall": recall,
        "f1": div(2 * precision * recall, precision + recall),
        "false_positive_rate": div(fp, fp + tn),
        "false_negative_rate": div(fn, fn + tp),
        "confusion_matrix": {"true_positive": tp, "false_positive": fp, "false_negative": fn, "true_negative": tn},
        "count": tp + fp + fn + tn,
    }


def _row_counts(rows: list[dict], expected: bool, predicted: bool) -> tuple[int, int, int, int]:
    tp = sum(bool(r["expected"]) and bool(r["predicted"]) for r in rows)
    fp = sum(not bool(r["expected"]) and bool(r["predicted"]) for r in rows)
    fn = sum(bool(r["expected"]) and not bool(r["predicted"]) for r in rows)
    tn = sum(not bool(r["expected"]) and not bool(r["predicted"]) for r in rows)
    return tp, fp, fn, tn


def calculate_metrics(cases: list[dict[str, Any]], predictions: list[dict[str, Any]]) -> dict[str, Any]:
    """Return pass/fail and finding-type metrics, including safe empty-data behavior.

    A false negative finding is counted only for a finding kind explicitly present
    in that case's `expected_findings` gold label.
    """
    pred = {item["case_id"]: item for item in predictions}
    rows = []
    category_rows: dict[str, list[dict]] = defaultdict(list)
    category_finding_rows: dict[str, list[dict]] = defaultdict(list)
    finding_rows: dict[str, list[dict]] = defaultdict(list)
    case_lookup = {case["id"]: case for case in cases}
    finding_universe = {kind for case in cases for kind in case.get("expected_findings", [])}
    for result in predictions:
        finding_universe.update(result.get("normalized_findings", []))
    for case in cases:
        result = pred.get(case["id"], {})
        # Failure is the positive class for TP/FP/FN/TN in the API and UI.
        row = {"expected": not bool(case["expected_pass"]), "predicted": not bool(result.get("passed", False))}
        rows.append(row)
        category_rows[case["category"]].append(row)
        expected_findings = set(case.get("expected_findings", []))
        predicted_findings = set(result.get("normalized_findings", []))
        for kind in finding_universe:
            label_row = {"expected": kind in expected_findings, "predicted": kind in predicted_findings}
            finding_rows[kind].append(label_row)
            category_finding_rows[case["category"]].append(label_row)
    counts = _row_counts(rows, True, True)
    per_category = {}
    for name, items in sorted(category_rows.items()):
        metrics = _rates(*_row_counts(items, True, True))
        agreement_counts = _row_counts(category_finding_rows[name], True, True)
        agreement_total = sum(agreement_counts)
        metrics["finding_agreement"] = {"matched": agreement_counts[0] + agreement_counts[3],
            "label_decisions": agreement_total,
            "agreement_rate": (agreement_counts[0] + agreement_counts[3]) / agreement_total if agreement_total else 0.0}
        per_category[name] = metrics
    per_finding = {name: _rates(*_row_counts(items, True, True)) for name, items in sorted(finding_rows.items())}
    macro = {key: sum(item[key] for item in per_category.values()) / len(per_category) if per_category else 0.0
             for key in ("accuracy", "precision", "recall", "f1", "false_positive_rate", "false_negative_rate")}
    all_finding_rows = [item for values in finding_rows.values() for item in values]
    fcounts = _row_counts(all_finding_rows, True, True)
    return {"overall": _rates(*counts), "per_category": per_category, "macro_category_average": macro,
            "micro_finding_average": _rates(*fcounts), "per_finding": per_finding,
            "finding_agreement": {"matched": fcounts[0] + fcounts[3], "label_decisions": sum(fcounts),
                                  "agreement_rate": (fcounts[0] + fcounts[3]) / sum(fcounts) if sum(fcounts) else 0.0},
            "dataset_size": len(cases), "evaluated_cases": sum(case["id"] in pred for case in cases)}
