"""Deterministic annotation sampling and splits without document/duplicate leakage."""
from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path

from .models import Document, Match, Question, Requirement, stable_id
from .pipeline import verify_run, write_csv
from .storage import atomic_write, read_jsonl


def sample_annotations(run: Path, output: Path, *, count: int = 50,
                       per_cluster: int = 3, seed: int = 42) -> dict:
    if not 1 <= count <= 300 or not 1 <= per_cluster <= 300:
        raise ValueError("sampling bounds must be 1..300")
    manifest = verify_run(run)
    if output.resolve() == run.resolve():
        raise ValueError("sample packet must have its own output directory")
    qs = read_jsonl(run / "questions.jsonl", Question)
    docs = {d.document_id: d for d in read_jsonl(run / "documents.jsonl", Document)}
    rng = random.Random(seed)
    parents = {q.source_cluster_id: q.source_cluster_id for q in qs}

    def find(key):
        while parents[key] != key:
            parents[key] = parents[parents[key]]
            key = parents[key]
        return key

    duplicates = {}
    for q in qs:
        if q.duplicate_group_id in duplicates:
            a, b = find(q.source_cluster_id), find(duplicates[q.duplicate_group_id])
            parents[max(a, b)] = min(a, b)
        else:
            duplicates[q.duplicate_group_id] = q.source_cluster_id
    by_source = defaultdict(lambda: defaultdict(list))
    for q in qs:
        by_source[docs[q.document_id].source_name][q.source_cluster_id].append(q)
    queues = {}
    for source, clusters in sorted(by_source.items()):
        keys = sorted(clusters)
        rng.shuffle(keys)
        queue = []
        for cluster in keys:
            items = sorted(clusters[cluster], key=lambda q: q.question_id)
            rng.shuffle(items)
            queue.extend(items[:per_cluster])
        queues[source] = queue
    selected, seen_text = [], set()
    while len(selected) < count and any(queues.values()):
        for source in sorted(queues):
            if queues[source] and len(selected) < count:
                q = queues[source].pop(0)
                if q.duplicate_group_id not in seen_text:
                    selected.append(q)
                    seen_text.add(q.duplicate_group_id)
    groups = sorted({find(q.source_cluster_id) for q in selected})
    rng.shuffle(groups)
    heldout = set(groups[:max(1, len(groups) // 4)]) if len(groups) > 1 else set()
    rows = []
    for q in selected:
        d = docs[q.document_id]
        group = find(q.source_cluster_id)
        rows.append({"run_id": manifest["run_id"], "question_id": q.question_id, "document_id": q.document_id, "source_cluster_id": q.source_cluster_id,
                     "source_name": d.source_name, "source_url": d.content_url, "text_original": q.text_original,
                     "published_at": d.published_at, "source_fields_json": json.dumps(d.source_fields, ensure_ascii=False),
                     "span_start": q.span_start, "span_end": q.span_end, "split_group": group,
                     "split": "heldout" if group in heldout else "development",
                     "rater_id": "", "demand_label": "", "specificity_label": "", "is_valid_question": "", "notes": ""})
    selected_ids = {q.question_id for q in selected}
    requirements = [r for r in read_jsonl(run / "requirements.jsonl", Requirement) if r.question_id in selected_ids]
    req_ids = {r.requirement_id for r in requirements}
    match_columns = ["run_id", "requirement_id", "dataset_id", "rank", "rater_id", "judgment", "evidence_url", "evidence_locator", "notes"]
    # Use frozen predictions, never a mutable annotation sheet.
    match_rows = [{"run_id": manifest["run_id"], "requirement_id": m.requirement_id, "dataset_id": m.dataset_id, "rank": m.rank,
                   "rater_id": "", "judgment": "", "evidence_url": "", "evidence_locator": "", "notes": ""}
                  for m in read_jsonl(run / "matches.jsonl", Match) if m.requirement_id in req_ids]
    rng.shuffle(match_rows)
    sample_id = stable_id("sample", manifest["run_id"], str(seed), str(count), str(per_cluster))
    result = {"sample_id": sample_id, "run_id": manifest["run_id"], "seed": seed,
              "requested": count, "selected": len(selected), "per_cluster_cap": per_cluster,
              "clusters": len({q.source_cluster_id for q in selected}), "split_groups": len(groups),
              "heldout_groups": len(heldout), "question_ids": [q.question_id for q in selected],
              "shortfall": count - len(selected), "sampling": "source round-robin; random document clusters; exact duplicate groups sampled once"}
    if (output / "sample.json").exists():
        old = json.loads((output / "sample.json").read_text(encoding="utf-8"))
        if old != result:
            raise ValueError("sample directory belongs to another frozen selection")
    for rater in ("A", "B"):
        columns = list(rows[0]) if rows else ["run_id", "question_id", "demand_label", "specificity_label", "is_valid_question"]
        write_csv(output / f"questions_{rater}.csv", rows, columns, create_only=True)
        write_csv(output / f"matches_{rater}.csv", match_rows, match_columns, create_only=True)
        req_rows = [{key: manifest["run_id"] if key == "run_id" else r.requirement_id if key == "requirement_id" else r.question_id if key == "question_id" else ""
                     for key in ("run_id", "requirement_id", "question_id", "rater_id", "indicator", "geography", "time_start", "time_end", "population", "units", "spatial_granularity", "temporal_granularity", "requested_format", "statistic", "relationship", "requires_multiple_datasets", "notes")} for r in requirements]
        columns = list(req_rows[0]) if req_rows else ["run_id", "requirement_id", "question_id", "rater_id", "indicator", "notes"]
        write_csv(output / f"requirements_{rater}.csv", req_rows, columns, create_only=True)
    write_csv(output / "split.csv", [{key: row[key] for key in ("run_id", "question_id", "source_cluster_id", "split_group", "split")} for row in rows],
              ["run_id", "question_id", "source_cluster_id", "split_group", "split"])
    atomic_write(output / "sample.json", json.dumps(result, indent=2, sort_keys=True).encode("utf-8"))
    return result
