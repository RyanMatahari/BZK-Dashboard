"""Metrics from independently supplied labels; blank labels never become negatives."""
from __future__ import annotations

import math
from pathlib import Path

import pandas as pd
from sklearn.metrics import classification_report, cohen_kappa_score, confusion_matrix

from .models import Demand, Specificity

DEMAND_LABELS = [d.value for d in Demand]
SPECIFICITY_LABELS = [s.value for s in Specificity]
JUDGMENTS = {"usable", "partially_usable", "not_usable", "insufficient_information"}


def load_csv(path: Path, keys: list[str]) -> pd.DataFrame:
    data = pd.read_csv(path, keep_default_na=False, dtype=str)
    if not set(keys) <= set(data.columns):
        raise ValueError(f"required CSV keys missing: {keys}")
    if data.duplicated(keys).any() or (data[keys] == "").any().any():
        raise ValueError("duplicate or empty annotation key")
    return data


def classification_metrics(predictions: pd.DataFrame, labels: pd.DataFrame) -> dict:
    result = {}
    if predictions.question_id.duplicated().any() or labels.question_id.duplicated().any():
        raise ValueError("duplicate question IDs")
    unknown = set(labels.question_id) - set(predictions.question_id)
    if unknown:
        raise ValueError("labels contain unknown question IDs")
    for truth, predicted, classes in [("demand_label", "demand_class", DEMAND_LABELS),
                                       ("specificity_label", "specificity_class", SPECIFICITY_LABELS)]:
        if truth not in labels:
            result[truth] = {"status": "NOT_EVALUATED", "n": 0}
            continue
        annotated = labels[labels[truth] != ""]
        if not set(annotated[truth]) <= set(classes):
            raise ValueError(f"invalid labels in {truth}")
        joined = predictions[["question_id", predicted]].merge(annotated[["question_id", truth]], on="question_id", validate="one_to_one")
        if joined.empty:
            result[truth] = {"status": "NOT_EVALUATED", "n": 0}
        else:
            result[truth] = {"status": "EVALUATED", "n": len(joined), "class_order": classes,
                             "class_metrics": classification_report(joined[truth], joined[predicted], labels=classes, output_dict=True, zero_division=0),
                             "confusion_matrix": confusion_matrix(joined[truth], joined[predicted], labels=classes).tolist(),
                             "annotation_coverage": len(joined) / len(predictions)}
    return result


def rater_agreement(a: pd.DataFrame, b: pd.DataFrame) -> dict:
    joined = a.merge(b, on="question_id", suffixes=("_a", "_b"), validate="one_to_one")
    result = {}
    for label, allowed in [("demand_label", DEMAND_LABELS), ("specificity_label", SPECIFICITY_LABELS)]:
        if label + "_a" not in joined or label + "_b" not in joined:
            continue
        rows = joined[(joined[label + "_a"] != "") & (joined[label + "_b"] != "")]
        if not set(rows[label + "_a"]) | set(rows[label + "_b"]) <= set(allowed):
            raise ValueError("invalid rater label")
        if rows.empty:
            result[label] = {"status": "NOT_EVALUATED", "n": 0}
            continue
        left, right = rows[label + "_a"], rows[label + "_b"]
        # Kappa undefined when both raters give only the same one class.
        kappa = float(cohen_kappa_score(left, right)) if len(set(left) | set(right)) > 1 else None
        result[label] = {"n": len(rows), "agreement": float((left == right).mean()),
                         "cohen_kappa": kappa if kappa is not None and math.isfinite(kappa) else None,
                         "rater_a_distribution": left.value_counts().to_dict(), "rater_b_distribution": right.value_counts().to_dict()}
    return result


def precision_at_five(candidates: pd.DataFrame, labels: pd.DataFrame, requirement_ids: list[str]) -> dict:
    keys = ["requirement_id", "dataset_id"]
    if candidates.duplicated(keys).any() or labels.duplicated(keys).any():
        raise ValueError("duplicate candidate/label pair")
    if not set(labels.get("judgment", [])) - {""} <= JUDGMENTS:
        raise ValueError("invalid suitability judgment")
    if not candidates.empty:
        ranks = candidates["rank"].astype(int)
        if not ranks.between(1, 5).all() or candidates.duplicated(["requirement_id", "rank"]).any():
            raise ValueError("candidate ranks must be unique within 1..5")
    candidate_keys = set(map(tuple, candidates[keys].to_numpy()))
    if not set(map(tuple, labels[keys].to_numpy())) <= candidate_keys:
        raise ValueError("labels include pairs outside frozen candidate output")
    if not set(candidates.requirement_id) <= set(requirement_ids):
        raise ValueError("candidate references unknown requirement")
    judgments = {(r.requirement_id, r.dataset_id): r.judgment for r in labels.itertuples() if r.judgment}
    per_query = []
    incomplete = 0
    abstained = 0
    for identifier in sorted(set(requirement_ids)):
        rows = candidates[candidates.requirement_id == identifier].sort_values("rank", key=lambda x: x.astype(int))
        if rows.empty:
            abstained += 1
            continue
        selected = [judgments.get((r.requirement_id, r.dataset_id)) for r in rows.itertuples()]
        if any(j is None for j in selected):
            incomplete += 1
            continue
        relevant = sum(j == "usable" for j in selected)
        per_query.append({"requirement_id": identifier, "retrieved": len(rows), "usable": relevant,
                          "precision_at_5": relevant / 5, "has_usable": relevant > 0,
                          "insufficient_information": selected.count("insufficient_information")})
    return {"status": "EVALUATED" if per_query else "NOT_EVALUATED", "denominator_per_query": 5,
            "definition": "Only usable is relevant. Fewer than 5 retrieved candidates are padded as nonrelevant. Unlabelled candidate queries excluded, not scored zero; abstentions reported separately.",
            "queries_total": len(set(requirement_ids)), "queries_evaluated": len(per_query),
            "queries_incomplete": incomplete, "queries_abstained": abstained,
            "mean_precision_at_5": sum(q["precision_at_5"] for q in per_query) / len(per_query) if per_query else None,
            "fraction_with_usable": sum(q["has_usable"] for q in per_query) / len(per_query) if per_query else None,
            "per_query": per_query}
