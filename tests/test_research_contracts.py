from datetime import datetime, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

from bzk_ogd.extraction import classify, extract_questions, infer_requirements
from bzk_ogd.graph import export_graph
from bzk_ogd.matching import retrieve
from bzk_ogd.models import Demand, Document, Edge, Resolution, Specificity, digest
from bzk_ogd.pipeline import FIXTURES, offline_demo
from bzk_ogd.storage import immutable_write, read_jsonl


def document(text: str, identifier: str = "synthetic:1", cluster: str = "synthetic:cluster") -> Document:
    return Document(document_id=identifier, external_id=identifier, source_name="synthetic",
                    source_cluster_id=cluster, canonical_url="https://example.invalid/synthetic",
                    content_url="https://example.invalid/synthetic", published_at="2020-01-01",
                    retrieved_at_utc=datetime(2026, 12, 4, tzinfo=timezone.utc), text_original=text,
                    raw_text_sha256=digest(text), extraction_method="synthetic_test_text",
                    extraction_notes="synthetic, not evidence", licence_notes="synthetic", access_notes="no fetch",
                    acquisition="illustrative")


@pytest.mark.parametrize("text,demand,specificity", [
    ("Waar kan ik een dataset met NO2 in Rotterdam in 2020 downloaden?", Demand.D3, Specificity.S2),
    ("Hoe is de NO2 concentratie in Rotterdam veranderd tussen 2020 en 2025?", Demand.D2, Specificity.S2),
    ("Hoeveel fijnstof wordt gemeten?", Demand.D2, Specificity.S1),
    ("Ik maak me zorgen over luchtkwaliteit.", Demand.D1, Specificity.S1),
    ("Luchtkwaliteit in Nederland baart zorgen.", Demand.D1, Specificity.S2),
    ("Bedankt voor de koffie.", Demand.D0, Specificity.S0),
])
def test_transparent_two_axis_rules(text, demand, specificity):
    actual, spec, reasons = classify(text)
    assert (actual, spec) == (demand, specificity)
    assert reasons


def test_offsets_and_cluster_dedup_preserve_source_instances():
    text = "Header\n2\nVraag 1\nHoeveel NO2 is gemeten in Rotterdam in 2020?\nVraag 2\nHoeveel fijnstof is gemeten?\n1 footer"
    a, b = document(text), document(text, "synthetic:2", "synthetic:other")
    questions = extract_questions([a, a, b])
    assert len(questions) == 4
    assert len({q.source_cluster_id for q in questions}) == 2
    assert len({q.duplicate_group_id for q in questions}) == 2
    for q in questions:
        assert text[q.span_start:q.span_end] == q.text_original
        assert digest(q.text_original) == q.content_sha256
    assert len({q.question_id for q in questions}) == 4
    assert all("Header" not in q.text_original and "footer" not in q.text_original for q in questions)


def test_separate_requirements_and_unknowns():
    questions = extract_questions([document("Hoeveel NO2 en PM10 zijn gemeten bij scholen in Rotterdam tussen 2020 en 2025?")])
    requirements = infer_requirements(questions)
    assert {r.indicator for r in requirements} == {"NO2", "PM10"}
    assert all(r.units is None and "units" in r.missing_slots for r in requirements)
    assert all(r.requires_multiple_datasets == "possible" for r in requirements)
    assert all(r.time_start == "2020" and r.time_end == "2025" for r in requirements)


def test_d1_thematic_only_even_if_specific():
    qs = extract_questions([document("De luchtkwaliteit in Nederland baart mij zorgen in 2020.")])
    assert qs[0].demand_class == Demand.D1
    assert infer_requirements(qs) == []


def test_no_gap_claim_and_no_negative_evidence_from_absence():
    reqs = infer_requirements(extract_questions([document("Hoeveel NO2 is gemeten in 2020?")]))
    matches, states = retrieve(reqs, [])
    assert matches == []
    assert states[0].state == "UNRESOLVED_IN_CATALOG"
    with pytest.raises(ValidationError):
        Resolution(requirement_id="x", state="MISSING_GOVERNMENT_DATA", candidate_count=0)


def test_source_text_integrity_and_immutability():
    d = document("Synthetic source text")
    with pytest.raises(ValidationError):
        d.canonical_url = "changed"
    with pytest.raises(ValidationError):
        Document(**{**d.model_dump(), "text_original": "changed without updating hash"})


def test_no_verified_reuse_without_inspected_usage_evidence():
    base = dict(edge_id="edge:1", source_id="artifact:1", target_id="catalog:1",
                edge_type="REUSE_ARTIFACT_VERIFIED_USES_DATASET", evidence_kind="verified_usage",
                evidence_url="https://example.invalid/artifact", evidence_locator="code:line42",
                review_state="VERIFIED", created_at=datetime(2026, 12, 4, tzinfo=timezone.utc))
    with pytest.raises(ValidationError, match="positive usage evidence"):
        Edge(**base)
    evidence = "Synthetic fixture: code downloads and analyses dataset catalog:1; NOT actual evidence."
    edge = Edge(**base, reviewer="synthetic-rater", verified_at=datetime(2026, 12, 4, tzinfo=timezone.utc),
                usage_evidence_excerpt=evidence, usage_evidence_sha256=digest(evidence), exact_dataset_identifier="catalog:1")
    assert edge.review_state == "VERIFIED"


def test_candidate_edge_cannot_be_relabelled_verified():
    with pytest.raises(ValidationError, match="cannot be exported as verified"):
        Edge(edge_id="e", source_id="r", target_id="d", edge_type="REQUIREMENT_POSSIBLY_SUPPORTED_BY_DATASET",
             evidence_kind="inferred", evidence_url="https://example.invalid", evidence_locator="synthetic",
             review_state="VERIFIED", created_at=datetime(2026, 12, 4, tzinfo=timezone.utc))


def test_immutable_snapshot_conflict(tmp_path):
    path = tmp_path / "snapshot"
    immutable_write(path, b"a")
    immutable_write(path, b"a")
    with pytest.raises(ValueError, match="conflict"):
        immutable_write(path, b"b")


def test_offline_demo_reproducibility_and_graph_integrity(tmp_path):
    first, second = tmp_path / "a", tmp_path / "b"
    assert offline_demo(first) == offline_demo(second)
    files = [p.relative_to(first) for p in first.rglob("*") if p.is_file()]
    assert files
    for p in files:
        assert (first / p).read_bytes() == (second / p).read_bytes(), str(p)
    import json
    nodes = [json.loads(x) for x in (first / "nodes.jsonl").read_text(encoding="utf-8").splitlines()]
    edges = read_jsonl(first / "edges.jsonl", Edge)
    ids = {n["node_id"] for n in nodes}
    assert all(e.source_id in ids and e.target_id in ids and e.evidence_url and e.evidence_locator for e in edges)
    assert not any(e.edge_type == "REUSE_ARTIFACT_VERIFIED_USES_DATASET" for e in edges)
    assert "illustrative demo" in (first / "report.html").read_text(encoding="utf-8")


def test_conflicting_document_revisions_are_rejected(tmp_path):
    from bzk_ogd.pipeline import run_pipeline
    with pytest.raises(ValueError, match="multiple revisions"):
        run_pipeline([document("version one"), document("version two")], [], tmp_path)


def test_validated_graph_is_empty_without_reviews():
    docs = [document("Hoeveel NO2 is gemeten?")]
    qs = extract_questions(docs)
    nodes, edges = export_graph(docs, qs, infer_requirements(qs), [], [], docs[0].retrieved_at_utc, validated_only=True)
    assert nodes == [] and edges == []


def test_matching_explanation_and_constraint_unknowns():
    from bzk_ogd.models import Dataset
    from bzk_ogd.storage import read_jsonl
    reqs = infer_requirements(extract_questions([document("Hoeveel fijnstof is er in Nederland in 2020?")]))
    datasets = read_jsonl(FIXTURES / "datasets.jsonl", Dataset)
    matches, _ = retrieve(reqs, datasets)
    assert matches and len(matches) <= 5
    assert all(m.shared_terms and all(v.startswith("UNKNOWN") for v in m.constraint_fit.values()) for m in matches)


def test_empty_run_overwrites_tables_and_preserves_headers(tmp_path):
    from bzk_ogd.pipeline import run_pipeline
    offline_demo(tmp_path)
    run_pipeline([], [], tmp_path)
    assert (tmp_path / "questions.jsonl").read_text() == ""
    assert len((tmp_path / "questions.csv").read_text().splitlines()) == 1
    assert "demand_label" in (tmp_path / "annotation_questions_rater_A.csv").read_text()
