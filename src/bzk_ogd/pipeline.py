"""Deterministic local vertical slice and tidy exports."""
from __future__ import annotations

import json
import hashlib
import platform
from importlib.metadata import version
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .extraction import extract_questions, infer_requirements
from .graph import export_graph
from .matching import retrieve
from .models import Dataset, Document, Edge, Failure, Match, Question, Requirement, RequirementOutcome, Resolution, ReviewDecision, VERSION, digest, stable_id
from .report import render_report
from .storage import atomic_write, immutable_write, read_jsonl, write_jsonl

FIXTURES = Path(__file__).parent / "fixtures"


def write_csv(path: Path, rows, columns: list[str] | None = None, *, create_only: bool = False) -> None:
    if create_only and path.exists():
        return
    items = []
    for row in rows:
        raw = row.model_dump(mode="json") if hasattr(row, "model_dump") else row
        items.append({k: json.dumps(v, ensure_ascii=False, sort_keys=True) if isinstance(v, (list, dict)) else v for k, v in raw.items()})
    content = pd.DataFrame(items, columns=columns).to_csv(index=False, lineterminator="\n").encode("utf-8")
    if create_only:
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("xb") as handle:
                handle.write(content)
        except FileExistsError:
            pass  # Another process created the review sheet; never replace it.
    else:
        atomic_write(path, content)


def fingerprint(rows) -> str:
    return digest(json.dumps([r.model_dump(mode="json") for r in rows], ensure_ascii=False, sort_keys=True))


def verify_run(path: Path) -> dict:
    """Refuse review/evaluation against tampered or incomplete frozen artefacts."""
    manifest = json.loads((path / "run.json").read_text(encoding="utf-8"))
    if not manifest.get("run_id") or not manifest.get("artifact_sha256"):
        raise ValueError("legacy/unfrozen run: regenerate in a new output directory")
    for name, expected in manifest["artifact_sha256"].items():
        target = path / name
        if target.parent != path or not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != expected:
            raise ValueError(f"frozen run integrity failure: {name}")
    return manifest


def run_pipeline(documents: list[Document], datasets: list[Dataset], output: Path,
                 *, failures: list[Failure] | None = None, mode: str = "illustrative demo",
                 timestamp: datetime | None = None, decisions: list[ReviewDecision] | None = None,
                 parent_run_id: str | None = None, min_score: float = 0.03) -> dict:
    failures = failures or []
    # Different revisions of a source are not independent observations. Resolve first,
    # otherwise stable IDs with varying source content could obscure revision provenance.
    unique = {}
    for d in documents:
        if d.document_id in unique and unique[d.document_id] != d:
            raise ValueError("multiple revisions for one document; select one snapshot explicitly")
        unique[d.document_id] = d
    documents = sorted(unique.values(), key=lambda d: d.document_id)
    unique_datasets = {}
    for dataset in datasets:
        if dataset.dataset_id in unique_datasets and dataset != unique_datasets[dataset.dataset_id]:
            raise ValueError("conflicting dataset snapshots: select one revision explicitly")
        unique_datasets[dataset.dataset_id] = dataset
    datasets = sorted(unique_datasets.values(), key=lambda d: d.dataset_id)
    decisions = sorted(decisions or [], key=lambda d: d.review_id)
    if len({(d.entity_type, d.entity_id) for d in decisions}) != len(decisions):
        raise ValueError("conflicting duplicate review decisions; adjudicate first")
    if decisions and (not parent_run_id or any(d.run_id != parent_run_id for d in decisions)):
        raise ValueError("reviews must reference the explicitly selected parent run")
    code_hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(__file__).parent.glob("*.py"))}
    environment = {name: version(name) for name in ("pydantic", "pandas", "scikit-learn", "pypdf", "httpx")}
    identity = {"documents_sha256": fingerprint(documents), "catalogue_sha256": fingerprint(datasets),
                "reviews_sha256": fingerprint(decisions), "failures_sha256": fingerprint(failures),
                "code_sha256": digest(json.dumps(code_hashes, sort_keys=True)), "pipeline_version": VERSION,
                "environment": environment, "python": platform.python_version(), "min_score": min_score,
                "parent_run_id": parent_run_id, "mode": mode,
                "timestamp_override": timestamp.isoformat() if timestamp else None}
    run_id = stable_id("run", json.dumps(identity, sort_keys=True))
    if (output / "run.json").exists():
        existing = json.loads((output / "run.json").read_text(encoding="utf-8"))
        if existing.get("run_id") != run_id:
            raise ValueError("output contains a different or legacy run; choose a new output directory to preserve annotations")
    elif output.exists() and any(output.glob("annotation*.csv")):
        raise ValueError("annotation files without a manifest: choose a new output directory")
    timestamp = timestamp or max((d.retrieved_at_utc for d in documents), default=datetime(2000, 1, 1, tzinfo=timezone.utc))
    questions = extract_questions(documents)
    from .reviews import apply_question_reviews, apply_requirement_reviews
    questions = apply_question_reviews(questions, decisions)
    requirements = apply_requirement_reviews(infer_requirements(questions, documents), questions, decisions)
    matches, resolutions = retrieve(requirements, datasets, min_score=min_score)
    nodes, edges = export_graph(documents, questions, requirements, datasets, matches, timestamp, reviews=decisions)
    verified_nodes, verified_edges = export_graph(documents, questions, requirements, datasets, matches,
                                                 timestamp, reviews=decisions, validated_only=True)
    qs = {q.question_id: q for q in questions}
    docs_by_id = {d.document_id: d for d in documents}
    states = {r.requirement_id: r.state for r in resolutions}
    outcomes = []
    for requirement in requirements:
        reviews = [d for d in decisions if d.entity_type == "match" and d.payload["requirement_id"] == requirement.requirement_id]
        usable = tuple(sorted(d.payload["dataset_id"] for d in reviews if d.payload["judgment"] == "usable"))
        judgments = {d.payload["judgment"] for d in reviews}
        if usable:
            status, action = "REVIEWED_USABLE", "Document how the reviewed data answers the requirement; preserve evidence and limitations"
        elif "partially_usable" in judgments:
            status, action = "PARTIAL_SUPPORT", "Identify complementary data or refine required scope; do not infer a national data gap"
        elif "insufficient_information" in judgments:
            status, action = "INSUFFICIENT_INFORMATION", "Inspect resource documentation or ask the provider about unknown coverage"
        elif judgments:
            status, action = "REVIEWED_NOT_USABLE", "Refine requirements/search or ask the provider; unreviewed data may still help"
        else:
            status = "PENDING"
            action = "Assess candidate evidence" if states[requirement.requirement_id] == "HUMAN_REVIEW_REQUIRED" else "Refine catalogue search or ask the provider; data availability remains unknown"
        q = qs[requirement.question_id]
        outcomes.append(RequirementOutcome(requirement_id=requirement.requirement_id, question_id=q.question_id,
                        source_cluster_id=q.source_cluster_id, source_url=docs_by_id[q.document_id].content_url,
                        retrieval_state=states[requirement.requirement_id], human_status=status,
                        usable_dataset_ids=usable, review_ids=tuple(d.review_id for d in reviews), next_action=action))
    output.mkdir(parents=True, exist_ok=True)
    groups = dict(documents=documents, questions=questions, requirements=requirements,
                  datasets=datasets, matches=matches, resolutions=resolutions, failures=failures,
                  nodes=nodes, edges=edges, reviews=decisions, reviewed_nodes=verified_nodes, reviewed_edges=verified_edges,
                  requirement_outcomes=outcomes)
    schemas = dict(documents=Document, questions=Question, requirements=Requirement,
                   datasets=Dataset, matches=Match, resolutions=Resolution, failures=Failure, edges=Edge,
                   reviews=ReviewDecision, reviewed_edges=Edge, requirement_outcomes=RequirementOutcome)
    for name, items in groups.items():
        write_jsonl(output / f"{name}.jsonl", items)
        columns = list(schemas[name].model_fields) if name in schemas else ["node_id", "node_type", "label", "source_cluster_id", "url", "demand_class", "duplicate_group_id", "statistic", "interpretation_origin"]
        write_csv(output / f"{name}.csv", items, columns)
    # Full source snapshots are only saved locally; the output folder is gitignored.
    for d in documents:
        snapshot_id = stable_id("document", d.document_id, digest(d.model_dump_json()))
        immutable_write(output / "source_snapshots" / (snapshot_id.replace(":", "_") + ".json"), d.model_dump_json(indent=2).encode())
        immutable_write(output / "source_texts" / (d.raw_text_sha256 + ".txt"), d.text_original.encode("utf-8"))
    review_questions = [{"question_id": q.question_id, "document_id": q.document_id, "source_cluster_id": q.source_cluster_id,
                         "run_id": run_id,
                         "source_name": unique[q.document_id].source_name, "source_url": unique[q.document_id].content_url,
                         "span_start": q.span_start, "span_end": q.span_end, "text_original": q.text_original,
                         "rater_id": "", "demand_label": "", "specificity_label": "", "is_valid_question": "", "notes": ""} for q in questions]
    question_columns = ["run_id", "question_id", "document_id", "source_cluster_id", "source_name", "source_url", "span_start", "span_end", "text_original", "rater_id", "demand_label", "specificity_label", "is_valid_question", "notes"]
    write_csv(output / "annotation_questions_rater_A.csv", review_questions, question_columns, create_only=True)
    write_csv(output / "annotation_questions_rater_B.csv", review_questions, question_columns, create_only=True)
    requirement_columns = ["run_id", "requirement_id", "question_id", "rater_id", "indicator", "geography", "time_start", "time_end", "population", "units", "spatial_granularity", "temporal_granularity", "requested_format", "statistic", "relationship", "requires_multiple_datasets", "notes"]
    review_requirements = [{key: run_id if key == "run_id" else r.requirement_id if key == "requirement_id" else r.question_id if key == "question_id" else "" for key in requirement_columns} for r in requirements]
    write_csv(output / "annotation_requirements_rater_A.csv", review_requirements, requirement_columns, create_only=True)
    write_csv(output / "annotation_requirements_rater_B.csv", review_requirements, requirement_columns, create_only=True)
    review_matches = [{"run_id": run_id, "requirement_id": m.requirement_id, "question_id": next(r.question_id for r in requirements if r.requirement_id == m.requirement_id),
                       "dataset_id": m.dataset_id, "rank": m.rank, "rater_id": "", "judgment": "", "notes": ""} for m in matches]
    for row in review_matches:
        row.update(evidence_url="", evidence_locator="")
    match_columns = ["run_id", "requirement_id", "question_id", "dataset_id", "rank", "rater_id", "judgment", "evidence_url", "evidence_locator", "notes"]
    write_csv(output / "annotation_matches_rater_A.csv", review_matches, match_columns, create_only=True)
    write_csv(output / "annotation_matches_rater_B.csv", review_matches, match_columns, create_only=True)
    render_report(output / "report.html", documents=documents, questions=questions, requirements=requirements,
                  datasets=datasets, matches=matches, failures=failures, mode=mode, run_timestamp=timestamp.isoformat(), reviews=decisions)
    summary = {"mode": mode, "pipeline_version": VERSION, "run_timestamp": timestamp.isoformat(),
               "run_id": run_id, "identity": identity, "parent_run_id": parent_run_id, "code_files_sha256": code_hashes,
               "timestamp_semantics": "deterministic maximum document retrieval time; not wall-clock execution time",
               "documents": len(documents), "source_clusters": len({d.source_cluster_id for d in documents}),
               "questions": len(questions), "unique_text_groups": len({q.duplicate_group_id for q in questions}),
               "requirements": len(requirements), "datasets": len(datasets), "matches": len(matches),
               "edges": len(edges), "failures": len(failures), "verified_reuse_edges": 0,
               "input_manifest": [{"id": d.document_id, "text_sha256": d.raw_text_sha256} for d in documents],
               "catalogue_manifest": [{"id": d.dataset_id, "raw_sha256": d.raw_metadata_sha256, "projection_sha256": d.metadata_projection_sha256} for d in datasets],
               "review_decisions": len(decisions), "reviewed_support_edges": len(verified_edges),
               "artifact_sha256": {name + suffix: hashlib.sha256((output / (name + suffix)).read_bytes()).hexdigest()
                                   for name in groups for suffix in (".jsonl", ".csv")}}
    summary["artifact_sha256"]["report.html"] = hashlib.sha256((output / "report.html").read_bytes()).hexdigest()
    atomic_write(output / "run.json", json.dumps(summary, indent=2, sort_keys=True).encode("utf-8"))
    return summary


def offline_demo(output: Path) -> dict:
    return run_pipeline(read_jsonl(FIXTURES / "documents.jsonl", Document),
                        read_jsonl(FIXTURES / "datasets.jsonl", Dataset), output,
                        mode="illustrative demo: controlled authentic excerpts + cached catalogue projections; no live fetch in this run")
