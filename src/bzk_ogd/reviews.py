"""Import human decisions against a frozen run; preserve predictions and audit history."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .extraction import SLOT_FIELDS
from .models import (Dataset, Demand, Document, Failure, Question, Requirement,
                     ReviewDecision, Specificity, digest, stable_id)
from .storage import read_jsonl

JUDGMENTS = {"usable", "partially_usable", "not_usable", "insufficient_information"}
REQ_FIELDS = ("indicator", *SLOT_FIELDS, "requires_multiple_datasets")


def sheet(path: Path, keys: list[str]) -> list[dict[str, str]]:
    rows = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    if not set(keys) <= set(rows.columns):
        raise ValueError("review sheet keys missing or duplicated")
    keyed = rows if keys != ["requirement_id"] else rows[rows.requirement_id != ""]
    if keyed.duplicated(keys).any():
        raise ValueError("review sheet keys missing or duplicated")
    return rows.to_dict("records")


def collect_decisions(run: Path, *, question_sheet: Path | None = None,
                      requirement_sheet: Path | None = None, match_sheet: Path | None = None,
                      reviewer: str, reviewed_at: datetime | None = None) -> tuple[dict, list[ReviewDecision]]:
    from .pipeline import verify_run
    manifest = verify_run(run)
    if not reviewer.strip():
        raise ValueError("reviewer code is required")
    timestamp = reviewed_at or datetime.now(timezone.utc)
    qs = {q.question_id: q for q in read_jsonl(run / "questions.jsonl", Question)}
    requirements = {r.requirement_id: r for r in read_jsonl(run / "requirements.jsonl", Requirement)}
    datasets = {d.dataset_id for d in read_jsonl(run / "datasets.jsonl", Dataset)}
    candidates = {(r["requirement_id"], r["dataset_id"]) for r in
                  (json.loads(line) for line in (run / "matches.jsonl").read_text(encoding="utf-8").splitlines())}
    documents = {d.document_id: d for d in read_jsonl(run / "documents.jsonl", Document)}
    decisions = []

    def rows(path, keys):
        data = sheet(path, keys)
        if any(row.get("run_id") != manifest["run_id"] for row in data):
            raise ValueError("review rows require the matching frozen run_id; do not reuse stale annotation sheets")
        return data

    def decision(kind: str, identifier: str, payload: dict, row: dict, url=None, locator=None):
        author = row.get("rater_id", "").strip() or reviewer.strip()
        review_id = stable_id("review", manifest["run_id"], kind, identifier, author,
                              timestamp.isoformat(), json.dumps(payload, sort_keys=True),
                              row.get("evidence_url") or url or "", row.get("evidence_locator") or locator or "", row.get("notes", ""))
        decisions.append(ReviewDecision(review_id=review_id, run_id=manifest["run_id"],
                         entity_type=kind, entity_id=identifier, reviewer=author,
                         reviewed_at_utc=timestamp, payload=payload,
                         evidence_url=row.get("evidence_url") or url,
                         evidence_locator=row.get("evidence_locator") or locator,
                         notes=row.get("notes", "")))

    if question_sheet:
        for row in rows(question_sheet, ["question_id"]):
            identifier = row["question_id"]
            if identifier not in qs:
                raise ValueError("unknown question ID in review sheet")
            q = qs[identifier]
            if row.get("text_original") and row["text_original"] != q.text_original:
                raise ValueError("observed question text was edited; use label/requirement corrections only")
            payload = {k: row[k] for k in ("demand_label", "specificity_label", "is_valid_question") if row.get(k)}
            if not payload:
                continue
            if payload.get("demand_label"):
                Demand(payload["demand_label"])
            if payload.get("specificity_label"):
                Specificity(payload["specificity_label"])
            if payload.get("is_valid_question") not in (None, "yes", "no", "uncertain"):
                raise ValueError("is_valid_question must be yes/no/uncertain")
            if payload.get("is_valid_question") == "no":
                if payload.get("demand_label") not in (None, Demand.D0.value):
                    raise ValueError("invalid passage cannot simultaneously be a D1/D2/D3 demand")
                payload["demand_label"] = Demand.D0.value
            d = documents[q.document_id]
            decision("question", identifier, payload, row, d.content_url,
                     f"text_original[{q.span_start}:{q.span_end}]; sha256={d.raw_text_sha256}")

    if requirement_sheet:
        for row in rows(requirement_sheet, ["requirement_id"]):
            payload = {key: row[key] for key in REQ_FIELDS if row.get(key)}
            if not payload:
                continue
            identifier = row["requirement_id"]
            qid = row.get("question_id") or (requirements[identifier].question_id if identifier in requirements else None)
            if qid not in qs:
                raise ValueError("requirement review must reference a known question")
            if identifier not in requirements:
                if not payload.get("indicator") or not row.get("notes"):
                    raise ValueError("new manual requirement requires indicator, question ID and explanation")
                expected = stable_id("requirement", qid, payload["indicator"])
                if identifier and identifier != expected:
                    raise ValueError("new requirement ID must be blank or its deterministic derived ID")
                identifier = expected
                payload["manual_add"] = True
            elif requirements[identifier].question_id != qid:
                raise ValueError("requirement was assigned to a different question")
            payload["question_id"] = qid
            if payload.get("requires_multiple_datasets") not in (None, "unknown", "possible", "yes"):
                raise ValueError("combination status must be unknown/possible/yes")
            for key in REQ_FIELDS:
                if key in payload and key != "requires_multiple_datasets" and payload[key].casefold() in ("unknown", "unspecified", "null"):
                    payload[key] = None
            q = qs[qid]
            decision("requirement", identifier, payload, row, documents[q.document_id].content_url,
                     f"text_original[{q.span_start}:{q.span_end}]")

    if match_sheet:
        for row in rows(match_sheet, ["requirement_id", "dataset_id"]):
            judgment = row.get("judgment", "")
            if not judgment:
                continue
            if judgment not in JUDGMENTS:
                raise ValueError("unknown suitability judgment")
            pair = (row["requirement_id"], row["dataset_id"])
            active_requirements = set(requirements) | {d.entity_id for d in decisions if d.entity_type == "requirement"}
            if pair[0] not in active_requirements or pair[1] not in datasets:
                raise ValueError("match review references unknown requirement/dataset")
            manual = pair not in candidates
            if manual and (row.get("manual_candidate") != "yes" or not row.get("notes")):
                raise ValueError("outside-top-5 pair requires manual_candidate=yes and explanation; excluded from baseline P@5")
            if judgment == "usable" and not row.get("notes"):
                raise ValueError("usable judgment requires suitability reasoning in notes")
            payload = {"requirement_id": pair[0], "dataset_id": pair[1], "judgment": judgment, "manual_candidate": manual}
            decision("match", stable_id("match", *pair), payload, row)
    if not decisions:
        raise ValueError("no completed decisions found; blank annotations are not human validation")
    keys = [(d.entity_type, d.entity_id) for d in decisions]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate decisions; adjudicate before import")
    return manifest, decisions


def apply_question_reviews(questions: list[Question], decisions: list[ReviewDecision]) -> list[Question]:
    by_id = {q.question_id: q for q in questions}
    for d in decisions:
        if d.entity_type != "question":
            continue
        if d.entity_id not in by_id:
            raise ValueError("review refers to a question outside this snapshot")
        obj = by_id[d.entity_id].model_dump()
        if d.payload.get("demand_label"):
            obj["demand_class"] = Demand(d.payload["demand_label"])
        if d.payload.get("specificity_label"):
            obj["specificity_class"] = Specificity(d.payload["specificity_label"])
        obj.update(interpretation_origin="human", interpretation_reviewer=d.reviewer,
                   rule_reasons=("Human interpretation; original algorithmic prediction retained in parent run",))
        by_id[d.entity_id] = Question(**obj)
    return sorted(by_id.values(), key=lambda q: q.question_id)


def apply_requirement_reviews(requirements: list[Requirement], questions: list[Question],
                              decisions: list[ReviewDecision]) -> list[Requirement]:
    by_id = {r.requirement_id: r for r in requirements}
    qs = {q.question_id: q for q in questions}
    for d in decisions:
        if d.entity_type != "requirement":
            continue
        qid = d.payload.get("question_id")
        if qid not in qs or qs[qid].demand_class not in (Demand.D2, Demand.D3) or qs[qid].specificity_class == Specificity.S0:
            raise ValueError("requirement must belong to an admitted D2/D3 question; review its label first")
        if d.entity_id in by_id:
            obj = by_id[d.entity_id].model_dump()
        elif d.payload.get("manual_add"):
            q = qs[qid]
            obj = Requirement(requirement_id=d.entity_id, question_id=qid, indicator=None,
                              evidence_locator=f"text_original[{q.span_start}:{q.span_end}]").model_dump()
        else:
            raise ValueError("requirement no longer active after label correction; split review into successive runs")
        obj.update({key: d.payload[key] for key in REQ_FIELDS if key in d.payload})
        obj.update(interpretation_origin="human", interpretation_reviewer=d.reviewer,
                   inference_reasons=("Human-corrected requirement; source text is unchanged",), slot_evidence=())
        obj["missing_slots"] = tuple(key for key in SLOT_FIELDS if obj[key] is None)
        by_id[d.entity_id] = Requirement(**obj)
    return sorted(by_id.values(), key=lambda r: r.requirement_id)


def review_run(run: Path, output: Path, *, reviewer: str, question_sheet: Path | None = None,
               requirement_sheet: Path | None = None, match_sheet: Path | None = None) -> dict:
    from .pipeline import run_pipeline, verify_run
    if output.resolve() == run.resolve():
        raise ValueError("review output must be a new directory; preserve original predictions")
    manifest, decisions = collect_decisions(run, question_sheet=question_sheet,
                                           requirement_sheet=requirement_sheet, match_sheet=match_sheet, reviewer=reviewer)
    import hashlib
    code_hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(__file__).parent.glob("*.py"))}
    if digest(json.dumps(code_hashes, sort_keys=True)) != manifest["identity"]["code_sha256"]:
        raise ValueError("parent used different pipeline code; regenerate predictions in a new run before importing labels")
    if manifest.get("parent_run_id"):
        # Reviewed questions/requirements must be replayed, not replaced by fresh rules.
        previous = read_jsonl(run / "reviews.jsonl", ReviewDecision)
        new_keys = {(d.entity_type, d.entity_id) for d in decisions}
        for item in previous:
            if (item.entity_type, item.entity_id) not in new_keys:
                copied = item.model_dump()
                copied["run_id"] = manifest["run_id"]
                copied["review_id"] = stable_id("review-replay", item.review_id, manifest["run_id"])
                decisions.append(ReviewDecision(**copied))
    return run_pipeline(read_jsonl(run / "documents.jsonl", Document),
                        read_jsonl(run / "datasets.jsonl", Dataset), output,
                        failures=read_jsonl(run / "failures.jsonl", Failure), decisions=decisions,
                        parent_run_id=manifest["run_id"], min_score=manifest["identity"]["min_score"],
                        mode="Human-reviewed derivative; original predictions preserved in parent run" +
                        ("; illustrative demo parent" if "illustrative" in manifest["mode"].casefold() else ""))
