"""Deterministic local vertical slice and tidy exports."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .extraction import extract_questions, infer_requirements
from .graph import export_graph
from .matching import retrieve
from .models import Dataset, Document, Edge, Failure, Match, Question, Requirement, Resolution, VERSION
from .report import render_report
from .storage import immutable_write, read_jsonl, write_jsonl

FIXTURES = Path(__file__).parent / "fixtures"


def write_csv(path: Path, rows, columns: list[str] | None = None) -> None:
    items = []
    for row in rows:
        raw = row.model_dump(mode="json") if hasattr(row, "model_dump") else row
        items.append({k: json.dumps(v, ensure_ascii=False, sort_keys=True) if isinstance(v, (list, dict)) else v for k, v in raw.items()})
    pd.DataFrame(items, columns=columns).to_csv(path, index=False, lineterminator="\n", encoding="utf-8")


def run_pipeline(documents: list[Document], datasets: list[Dataset], output: Path,
                 *, failures: list[Failure] | None = None, mode: str = "illustrative demo",
                 timestamp: datetime | None = None) -> dict:
    failures = failures or []
    # Different revisions of a source are not independent observations. Resolve first,
    # otherwise stable IDs with varying source content could obscure revision provenance.
    unique = {}
    for d in documents:
        if d.document_id in unique and unique[d.document_id].raw_text_sha256 != d.raw_text_sha256:
            raise ValueError("multiple revisions for one document; select one snapshot explicitly")
        unique[d.document_id] = d
    documents = sorted(unique.values(), key=lambda d: d.document_id)
    datasets = sorted({d.dataset_id: d for d in datasets}.values(), key=lambda d: d.dataset_id)
    timestamp = timestamp or max((d.retrieved_at_utc for d in documents), default=datetime(2000, 1, 1, tzinfo=timezone.utc))
    questions = extract_questions(documents)
    requirements = infer_requirements(questions)
    matches, resolutions = retrieve(requirements, datasets)
    nodes, edges = export_graph(documents, questions, requirements, datasets, matches, timestamp)
    output.mkdir(parents=True, exist_ok=True)
    groups = dict(documents=documents, questions=questions, requirements=requirements,
                  datasets=datasets, matches=matches, resolutions=resolutions, failures=failures,
                  nodes=nodes, edges=edges)
    schemas = dict(documents=Document, questions=Question, requirements=Requirement,
                   datasets=Dataset, matches=Match, resolutions=Resolution, failures=Failure, edges=Edge)
    for name, items in groups.items():
        write_jsonl(output / f"{name}.jsonl", items)
        columns = list(schemas[name].model_fields) if name in schemas else ["node_id", "node_type", "label", "source_cluster_id", "url", "demand_class", "duplicate_group_id"]
        write_csv(output / f"{name}.csv", items, columns)
    # Full source snapshots are only saved locally; the output folder is gitignored.
    for d in documents:
        immutable_write(output / "source_snapshots" / (d.raw_text_sha256 + ".json"), d.model_dump_json(indent=2).encode())
    review_questions = [{"question_id": q.question_id, "document_id": q.document_id, "source_cluster_id": q.source_cluster_id,
                         "source_name": unique[q.document_id].source_name, "source_url": unique[q.document_id].content_url,
                         "span_start": q.span_start, "span_end": q.span_end, "text_original": q.text_original,
                         "rater_id": "", "demand_label": "", "specificity_label": "", "is_valid_question": "", "notes": ""} for q in questions]
    question_columns = ["question_id", "document_id", "source_cluster_id", "source_name", "source_url", "span_start", "span_end", "text_original", "rater_id", "demand_label", "specificity_label", "is_valid_question", "notes"]
    write_csv(output / "annotation_questions_rater_A.csv", review_questions, question_columns)
    write_csv(output / "annotation_questions_rater_B.csv", review_questions, question_columns)
    requirement_columns = ["requirement_id", "question_id", "rater_id", "indicator", "geography", "time_start", "time_end", "population", "units", "spatial_granularity", "temporal_granularity", "requested_format", "requires_multiple_datasets", "notes"]
    review_requirements = [{key: r.requirement_id if key == "requirement_id" else r.question_id if key == "question_id" else "" for key in requirement_columns} for r in requirements]
    write_csv(output / "annotation_requirements_rater_A.csv", review_requirements, requirement_columns)
    write_csv(output / "annotation_requirements_rater_B.csv", review_requirements, requirement_columns)
    review_matches = [{"requirement_id": m.requirement_id, "question_id": next(r.question_id for r in requirements if r.requirement_id == m.requirement_id),
                       "dataset_id": m.dataset_id, "rank": m.rank, "rater_id": "", "judgment": "", "notes": ""} for m in matches]
    write_csv(output / "annotation_matches_rater_A.csv", review_matches,
              ["requirement_id", "question_id", "dataset_id", "rank", "rater_id", "judgment", "notes"])
    write_csv(output / "annotation_matches_rater_B.csv", review_matches,
              ["requirement_id", "question_id", "dataset_id", "rank", "rater_id", "judgment", "notes"])
    render_report(output / "report.html", documents=documents, questions=questions, requirements=requirements,
                  datasets=datasets, matches=matches, failures=failures, mode=mode, run_timestamp=timestamp.isoformat())
    summary = {"mode": mode, "pipeline_version": VERSION, "run_timestamp": timestamp.isoformat(),
               "timestamp_semantics": "deterministic maximum document retrieval time; not wall-clock execution time",
               "documents": len(documents), "source_clusters": len({d.source_cluster_id for d in documents}),
               "questions": len(questions), "unique_text_groups": len({q.duplicate_group_id for q in questions}),
               "requirements": len(requirements), "datasets": len(datasets), "matches": len(matches),
               "edges": len(edges), "failures": len(failures), "verified_reuse_edges": 0,
               "input_manifest": [{"id": d.document_id, "text_sha256": d.raw_text_sha256} for d in documents]}
    (output / "run.json").write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    return summary


def offline_demo(output: Path) -> dict:
    return run_pipeline(read_jsonl(FIXTURES / "documents.jsonl", Document),
                        read_jsonl(FIXTURES / "datasets.jsonl", Dataset), output,
                        mode="illustrative demo: controlled authentic excerpts + cached catalogue projections; no live fetch in this run")
