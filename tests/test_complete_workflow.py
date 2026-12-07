"""Research lifecycle regressions. Every review/metric here uses SYNTHETIC evidence."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pandas as pd
import pytest

from bzk_ogd.adapters import TK_V5, TweedeKamerAdapter, normalize_dataset
from bzk_ogd.cli import main
from bzk_ogd.extraction import classify, extract_questions, infer_requirements, slots
from bzk_ogd.http import Fetcher
from bzk_ogd.imports import import_catalogue, import_requests
from bzk_ogd.matching import assess_constraints, retrieve
from bzk_ogd.models import Demand, Dataset, Document, Edge, Match, Question, Requirement, Specificity, digest
from bzk_ogd.pipeline import run_pipeline, verify_run
from bzk_ogd.reviews import collect_decisions, review_run
from bzk_ogd.sampling import sample_annotations
from bzk_ogd.storage import read_jsonl

STAMP = "2026-12-04T10:00:00Z"


def source(text: str, identifier="synthetic:1", cluster="synthetic:cluster:1", name="synthetic") -> Document:
    return Document(document_id=identifier, external_id=identifier, source_name=name,
                    source_cluster_id=cluster, canonical_url="https://example.invalid/synthetic",
                    content_url="https://example.invalid/synthetic", published_at="2026-12-04",
                    retrieved_at_utc=STAMP, text_original=text, raw_text_sha256=digest(text),
                    extraction_method="synthetic_fixture", extraction_notes="Synthetic; not empirical evidence",
                    licence_notes="synthetic", access_notes="no network", acquisition="illustrative")


def dataset(identifier="synthetic:dataset:1", *, title="NO2 Rotterdam", spatial="Rotterdam",
            temporal=None, notes="Synthetic NO2 concentrations, annual means; not actual data") -> Dataset:
    return normalize_dataset({"id": identifier, "title": title, "notes": notes,
                              "spatial": spatial, "temporal": temporal or {"start": "2019", "end": "2025"},
                              "resources": [{"url": "https://example.invalid/synthetic-data"}],
                              "tags": [{"name": "NO2"}], "publisher": "https://example.invalid/synthetic-authority"},
                             STAMP, "https://example.invalid/synthetic-catalogue")


@pytest.fixture
def baseline(tmp_path):
    path = tmp_path / "baseline"
    docs = [source("Hoe is de NO2 concentratie in Rotterdam in 2020?"),
            source("De luchtkwaliteit in Delft baart mij zorgen.", "synthetic:2", "synthetic:cluster:2", "synthetic_other")]
    manifest = run_pipeline(docs, [dataset()], path, mode="illustrative synthetic lifecycle test")
    return path, manifest


def csv(path: Path, rows: list[dict]) -> Path:
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def review_csv(run: Path, path: Path, rows: list[dict]) -> Path:
    return csv(path, [{"run_id": verify_run(run)["run_id"], **row} for row in rows])


def usable_sheet(run: Path, path: Path, **updates) -> Path:
    match = read_jsonl(run / "matches.jsonl", Match)[0]
    row = {"requirement_id": match.requirement_id, "dataset_id": match.dataset_id, "judgment": "usable",
           "evidence_url": "https://example.invalid/synthetic-data", "evidence_locator": "SYNTHETIC field NO2, Rotterdam, 2020",
           "notes": "SYNTHETIC assertion for testing evidence gates; not an actual suitability finding"}
    row.update(updates)
    return review_csv(run, path, [row])


def test_identical_text_keeps_distinct_attribution_without_snapshot_collision(tmp_path):
    a = source("Hoeveel NO2 is er in Nederland in 2020?")
    b = source(a.text_original, "synthetic:2", "synthetic:cluster:2")
    summary = run_pipeline([a, b], [dataset()], tmp_path)
    assert summary["documents"] == 2 and summary["source_clusters"] == 2
    assert len(list((tmp_path / "source_snapshots").glob("*.json"))) == 2
    assert len(list((tmp_path / "source_texts").glob("*.txt"))) == 1
    qs = read_jsonl(tmp_path / "questions.jsonl", Question)
    assert len(qs) == 2 and qs[0].duplicate_group_id == qs[1].duplicate_group_id


def test_rerun_preserves_completed_labels_and_frozen_inputs(baseline):
    path, original = baseline
    annotation = path / "annotation_questions_rater_A.csv"
    frame = pd.read_csv(annotation, keep_default_na=False)
    frame.loc[0, "demand_label"] = Demand.D2.value
    frame.loc[0, "notes"] = "SYNTHETIC reviewer work must survive"
    frame.to_csv(annotation, index=False)
    saved = annotation.read_bytes()
    docs, ds = read_jsonl(path / "documents.jsonl", Document), read_jsonl(path / "datasets.jsonl", Dataset)
    assert run_pipeline(docs, ds, path, mode=original["mode"])["run_id"] == original["run_id"]
    assert annotation.read_bytes() == saved
    assert verify_run(path)["run_id"] == original["run_id"]


def test_catalogue_revision_changes_run_identity_and_cannot_overwrite(baseline):
    path, manifest = baseline
    with pytest.raises(ValueError, match="new output"):
        run_pipeline(read_jsonl(path / "documents.jsonl", Document), [dataset(title="Changed")], path)
    assert verify_run(path) == manifest


def test_rejected_cli_run_does_not_corrupt_original_failure_table(baseline):
    path, _ = baseline
    before = (path / "failures.jsonl").read_bytes()
    assert main(["demo", "--output", str(path)]) == 2
    assert (path / "failures.jsonl").read_bytes() == before
    assert list((path / "operation_failures").glob("*.jsonl"))
    verify_run(path)


def test_tampered_predictions_cannot_be_reviewed(baseline, tmp_path):
    path, _ = baseline
    (path / "matches.jsonl").write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="integrity failure"):
        collect_decisions(path, reviewer="synthetic-rater")


@pytest.mark.parametrize("field,value", [("evidence_url", ""), ("evidence_locator", ""), ("notes", "")])
def test_usable_requires_inspected_evidence_and_reasoning(baseline, tmp_path, field, value):
    path, _ = baseline
    sheet = usable_sheet(path, tmp_path / "matches.csv", **{field: value})
    with pytest.raises(ValueError):
        collect_decisions(path, match_sheet=sheet, reviewer="synthetic-rater")


def test_review_round_trip_exports_distinct_supported_edge(baseline, tmp_path):
    path, manifest = baseline
    sheet = usable_sheet(path, tmp_path / "matches.csv")
    output = tmp_path / "reviewed"
    result = review_run(path, output, reviewer="synthetic-rater", match_sheet=sheet)
    assert result["parent_run_id"] == manifest["run_id"] and result["reviewed_support_edges"] == 1
    all_edges = read_jsonl(output / "edges.jsonl", Edge)
    assert any(e.edge_type == "REQUIREMENT_POSSIBLY_SUPPORTED_BY_DATASET" and e.review_state == "HUMAN_REVIEW_REQUIRED" for e in all_edges)
    supported = read_jsonl(output / "reviewed_edges.jsonl", Edge)
    assert len(supported) == 1 and supported[0].edge_type == "REQUIREMENT_SUPPORTED_BY_DATASET"
    assert supported[0].evidence_kind == "human_assessed_support" and supported[0].reviewer == "synthetic-rater"
    assert "SYNTHETIC assertion" in (output / "report.html").read_text(encoding="utf-8")
    assert not any(e.edge_type == "REUSE_ARTIFACT_VERIFIED_USES_DATASET" for e in all_edges)
    assert verify_run(path)["review_decisions"] == 0
    verify_run(output)
    outcomes = [json.loads(line) for line in (output / "requirement_outcomes.jsonl").read_text().splitlines()]
    assert any(row["human_status"] == "REVIEWED_USABLE" and row["usable_dataset_ids"] for row in outcomes)


@pytest.mark.parametrize("judgment", ["partially_usable", "not_usable", "insufficient_information"])
def test_nonusable_judgments_cannot_create_verified_support(baseline, tmp_path, judgment):
    path, _ = baseline
    sheet = usable_sheet(path, tmp_path / "matches.csv", judgment=judgment, evidence_url="", evidence_locator="")
    result = review_run(path, tmp_path / "reviewed", reviewer="synthetic-rater", match_sheet=sheet)
    assert result["review_decisions"] == 1 and result["reviewed_support_edges"] == 0


def test_question_and_requirement_corrections_keep_source_and_parent_predictions(baseline, tmp_path):
    path, _ = baseline
    q = next(q for q in read_jsonl(path / "questions.jsonl", Question) if q.demand_class == Demand.D1)
    qsheet = review_csv(path, tmp_path / "questions.csv", [{"question_id": q.question_id, "demand_label": Demand.D2.value,
                                              "specificity_label": Specificity.S2.value, "notes": "synthetic adjudication"}])
    added = review_csv(path, tmp_path / "requirements.csv", [{"requirement_id": "", "question_id": q.question_id,
                                                "indicator": "PM10", "statistic": "annual_mean", "units": "unknown",
                                                "notes": "SYNTHETIC manually inferred additional variable"}])
    output = tmp_path / "reviewed"
    review_run(path, output, reviewer="synthetic-rater", question_sheet=qsheet, requirement_sheet=added)
    revised = next(x for x in read_jsonl(output / "questions.jsonl", Question) if x.question_id == q.question_id)
    assert revised.demand_class == Demand.D2 and revised.text_original == q.text_original
    assert revised.interpretation_origin == "human"
    req = next(r for r in read_jsonl(output / "requirements.jsonl", Requirement) if r.indicator == "PM10")
    assert req.interpretation_origin == "human" and req.statistic == "annual_mean" and req.units is None
    assert next(x for x in read_jsonl(path / "questions.jsonl", Question) if x.question_id == q.question_id).demand_class == Demand.D1


def test_sequential_review_replays_prior_label_corrections(baseline, tmp_path):
    path, _ = baseline
    q = next(q for q in read_jsonl(path / "questions.jsonl", Question) if q.demand_class == Demand.D1)
    qsheet = review_csv(path, tmp_path / "q.csv", [{"question_id": q.question_id, "demand_label": Demand.D2.value}])
    first = tmp_path / "first"
    review_run(path, first, reviewer="synthetic-rater", question_sheet=qsheet)
    sheet = usable_sheet(first, tmp_path / "m.csv", judgment="insufficient_information")
    second = tmp_path / "second"
    review_run(first, second, reviewer="synthetic-rater", match_sheet=sheet)
    updated = next(x for x in read_jsonl(second / "questions.jsonl", Question) if x.question_id == q.question_id)
    assert updated.demand_class == Demand.D2 and updated.interpretation_origin == "human"


def test_review_cannot_edit_observed_passage(baseline, tmp_path):
    path, _ = baseline
    q = read_jsonl(path / "questions.jsonl", Question)[0]
    sheet = review_csv(path, tmp_path / "q.csv", [{"question_id": q.question_id, "text_original": "rewritten", "demand_label": Demand.D2.value}])
    with pytest.raises(ValueError, match="observed question text"):
        collect_decisions(path, question_sheet=sheet, reviewer="synthetic-rater")


def test_blank_sheets_do_not_count_as_validation(baseline):
    path, _ = baseline
    with pytest.raises(ValueError, match="no completed decisions"):
        collect_decisions(path, question_sheet=path / "annotation_questions_rater_A.csv", reviewer="synthetic-rater")


@pytest.mark.parametrize("text,expected", [
    ("Hoeveel sociale huurwoningen waren er in Delft in 2025?", Demand.D2),
    ("Ik wil geen data over luchtkwaliteit downloaden.", Demand.D1),
    ("Bent u bereid maatregelen voor luchtkwaliteit te nemen?", Demand.D1),
    ("Ik kan de NO2 dataset niet downloaden, waar kan ik gegevens krijgen?", Demand.D3),
])
def test_identified_classification_failure_regressions(text, expected):
    assert classify(text)[0] == expected


def test_relative_dates_institution_names_and_statistics_are_separate():
    text = "Volgens de Technische Universiteit Eindhoven: hoeveel meetstations meten NO2 in Rotterdam vorig jaar?"
    fields = slots(text, published_at="2026-12-04")
    assert fields["geography"] == "Rotterdam" and fields["time_start"] == "2025"
    assert fields["indicators"] == ["meetstations"] and fields["statistic"] == "count_measurement_stations"
    assert fields["qualifiers"] == ("NO2",)
    for evidence in fields["slot_evidence"]:
        assert text[evidence["span_start"]:evidence["span_end"]] == evidence["observed_text"]


def test_invalid_and_conflicting_dates_are_not_silently_repaired():
    invalid = slots("NO2 in Rotterdam op 31-02-2020?")
    assert invalid["time_start"] is None and invalid["inference_reasons"]
    reversed_dates = slots("NO2 tussen 2025 en 2020?")
    assert reversed_dates["time_start"] is None and reversed_dates["time_end"] is None


def test_original_text_survives_pdf_interpretation_normalization():
    d = source("Hoe is de luchtkwali-\nteit in Delft in 2020 veranderd?")
    qs = extract_questions([d])
    assert qs[0].demand_class == Demand.D2 and qs[0].text_original == d.text_original
    assert infer_requirements(qs, [d])[0].indicator == "luchtkwaliteit"


def test_structured_metadata_scope_is_assessed_but_not_verified():
    req = infer_requirements(extract_questions([source("Hoe is de NO2 concentratie in Rotterdam in 2020?")]))[0]
    fit, evidence = assess_constraints(req, dataset())
    assert fit["geography"].startswith("METADATA_MATCH") and fit["time"].startswith("METADATA_COVERS")
    assert fit["accessibility"].startswith("UNKNOWN") and evidence["time"]
    bad = dataset("synthetic:bad", spatial="Delft", temporal={"start": "2023", "end": "2025"})
    fit, _ = assess_constraints(req, bad)
    assert fit["geography"].startswith("METADATA_CONFLICT") and fit["time"].startswith("METADATA_CONFLICT")
    matches, _ = retrieve([req], [bad, dataset()])
    assert matches[0].dataset_id == dataset().dataset_id


def test_geography_only_overlap_cannot_return_wrong_variable():
    req = infer_requirements(extract_questions([source("Hoeveel NO2 in Rotterdam in 2020?")]))[0]
    unrelated = normalize_dataset({"id": "synthetic:other", "title": "Woningen Rotterdam 2020", "notes": "Synthetic housing"}, STAMP, "https://example.invalid")
    matches, resolutions = retrieve([req], [unrelated])
    assert matches == [] and resolutions[0].state == "UNRESOLVED_IN_CATALOG"


def test_local_catalogue_import_retains_provenance_without_contacts(tmp_path):
    exported = tmp_path / "export.json"
    exported.write_text(json.dumps({"success": True, "result": {"count": 1, "results": [{"id": "synthetic:1", "title": "NO2", "notes": "Synthetic", "contact_point_email": "excluded@example.invalid"}]}}))
    output = tmp_path / "catalogue"
    rows = import_catalogue(exported, output, url="https://example.invalid/export", retrieved_at=STAMP,
                            access_notes="Synthetic supplied export; no access claim")
    assert len(rows) == 1 and "excluded@" not in (output / "datasets.jsonl").read_text()
    manifest = json.loads((output / "import_manifest.json").read_text())
    assert manifest["network_requests"] == 0 and manifest["input_sha256"]


def test_manual_request_form_fields_are_observed_context_not_rewritten_text(tmp_path):
    text = "Jaargemiddelde luchtkwaliteit per postcode"
    imported = csv(tmp_path / "requests.csv", [{"external_id": "synthetic:request", "source_url": "https://example.invalid/request",
                                              "published_at": "2026-12-04", "retrieved_at_utc": STAMP, "text_original": text,
                                              "requested_period_start": "2020-01-01", "requested_period_end": "2025-12-31", "requested_format": "CSV"}])
    docs = import_requests(imported, tmp_path / "requests", access_notes="Synthetic supplied manual fields")
    assert docs[0].text_original == text and len(docs[0].source_fields) == 3
    req = infer_requirements(extract_questions(docs), docs)[0]
    assert req.time_start == "2020-01-01" and req.time_end == "2025-12-31" and req.requested_format == "CSV"
    assert any(e.get("locator") for e in req.slot_evidence)


def test_manual_import_rejects_contact_text(tmp_path):
    imported = csv(tmp_path / "requests.csv", [{"external_id": "synthetic:1", "source_url": "https://example.invalid/request",
                                              "published_at": "2026-12-04", "retrieved_at_utc": STAMP,
                                              "text_original": "Contact me at excluded@example.invalid for NO2"}])
    with pytest.raises(ValueError, match="contact details"):
        import_requests(imported, tmp_path / "out", access_notes="synthetic")


def test_sampling_keeps_duplicate_clusters_on_one_side_and_preserves_labels(tmp_path):
    docs = [source("Hoeveel NO2 is er in 2020?", "synthetic:1", "synthetic:c1", "source_a"),
            source("Hoeveel NO2 is er in 2020?", "synthetic:2", "synthetic:c2", "source_b"),
            source("Hoeveel woningen zijn er in Delft?", "synthetic:3", "synthetic:c3", "source_b")]
    run = tmp_path / "run"
    run_pipeline(docs, [dataset()], run)
    output = tmp_path / "sample"
    meta = sample_annotations(run, output, count=50, per_cluster=2, seed=42)
    assert meta["selected"] == 2 and meta["shortfall"] == 48
    split = pd.read_csv(output / "split.csv")
    assert all(group["split"].nunique() == 1 for _, group in split.groupby("split_group"))
    sheet = output / "questions_A.csv"
    text = sheet.read_text() + "SYNTHETIC_WORK_MUST_SURVIVE\n"
    sheet.write_text(text)
    assert sample_annotations(run, output, count=50, per_cluster=2, seed=42) == meta
    assert sheet.read_text() == text


def test_refresh_retains_immutable_observations_and_offline_replays_latest(tmp_path):
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(200, json={"synthetic_revision": len(calls)})
    transport = httpx.MockTransport(handler)
    url = TK_V5 + "/Zaak"
    first = Fetcher(tmp_path, transport=transport, interval=0, sleep=lambda _: None)
    a, _ = first.json(url)
    first.close()
    second = Fetcher(tmp_path, transport=transport, refresh=True, interval=0, sleep=lambda _: None)
    b, _ = second.json(url)
    second.close()
    assert a != b and len(list((tmp_path / "observations").rglob("*.json"))) == 2
    replay = Fetcher(tmp_path, offline=True)
    assert replay.json(url)[0] == b
    replay.close()
    with pytest.raises(ValueError, match="mutually exclusive"):
        Fetcher(tmp_path, offline=True, refresh=True)


def test_v5_uses_documented_resource_not_broken_advertised_operation(tmp_path, monkeypatch):
    observed = []
    def handler(request):
        observed.append(str(request.url))
        return httpx.Response(200, content=b"SYNTHETIC_RESOURCE")
    monkeypatch.setattr("bzk_ogd.adapters.extract_pdf", lambda body: ("Synthetic question: Hoeveel NO2 in Nederland?", "synthetic parser stub for URL routing test"))
    f = Fetcher(tmp_path, transport=httpx.MockTransport(handler), interval=0, sleep=lambda _: None)
    identifier = "9a62a26e-e9db-4f01-9563-285f0f4918c2"
    doc = TweedeKamerAdapter(f).fetch({"Id": "synthetic:case"}, {"Id": identifier, "Datum": "2025-05-20", "#TK.DA.GGM.OData.Resource": {"target": TK_V5 + f"/Document({identifier})/TK.DA.GGM.OData.Resource()"}})
    assert observed == [TK_V5 + f"/Document({identifier})/resource"]
    assert doc.content_url == observed[0]
    f.close()


def test_stale_review_run_id_is_rejected_even_when_entity_ids_match(baseline, tmp_path):
    path, _ = baseline
    sheet = usable_sheet(path, tmp_path / "m.csv")
    frame = pd.read_csv(sheet)
    frame["run_id"] = "run:another-snapshot"
    frame.to_csv(sheet, index=False)
    with pytest.raises(ValueError, match="matching frozen run_id"):
        collect_decisions(path, match_sheet=sheet, reviewer="synthetic-rater")


def test_review_can_add_evidenced_candidate_outside_lexical_top_five(tmp_path):
    run = tmp_path / "run"
    other = normalize_dataset({"id": "synthetic:manual", "title": "Synthetic portal archive", "notes": "Synthetic document contains fields known only through manual inspection"}, STAMP, "https://example.invalid/catalogue")
    run_pipeline([source("Hoeveel NO2 is er in Rotterdam in 2020?")], [dataset(), other], run)
    req = read_jsonl(run / "requirements.jsonl", Requirement)[0]
    sheet = review_csv(run, tmp_path / "m.csv", [{"requirement_id": req.requirement_id, "dataset_id": other.dataset_id,
                                                  "judgment": "usable", "manual_candidate": "yes",
                                                  "evidence_url": "https://example.invalid/synthetic-manual",
                                                  "evidence_locator": "Synthetic inspected field NO2",
                                                  "notes": "SYNTHETIC manual selection outside baseline ranking; test only"}])
    result = review_run(run, tmp_path / "reviewed", reviewer="synthetic-rater", match_sheet=sheet)
    assert result["reviewed_support_edges"] == 1
    assert not any(m.dataset_id == other.dataset_id for m in read_jsonl(run / "matches.jsonl", Match))


def test_evaluation_slot_and_extraction_metrics_use_only_supplied_labels():
    from bzk_ogd.evaluation import extraction_precision, requirement_metrics
    predictions = pd.DataFrame([{"requirement_id": "synthetic:r", "indicator": "NO2", "units": None}])
    labels = pd.DataFrame([{"requirement_id": "synthetic:r", "indicator": "NO2", "units": "unknown"}])
    metrics = requirement_metrics(predictions, labels)
    assert metrics["indicator"]["exact_agreement"] == 1 and metrics["units"]["exact_agreement"] == 1
    result = extraction_precision(pd.DataFrame({"is_valid_question": ["yes", "no", "uncertain", ""]}))
    assert result["precision"] == .5 and result["uncertain"] == 1 and result["recall"] is None


def test_cli_review_and_verification_round_trip(baseline, tmp_path):
    path, _ = baseline
    sheet = usable_sheet(path, tmp_path / "m.csv")
    output = tmp_path / "reviewed"
    assert main(["review", "--run", str(path), "--matches", str(sheet), "--reviewer", "synthetic-rater", "--output", str(output)]) == 0
    assert main(["verify-run", "--run", str(output)]) == 0
    assert main(["sample", "--run", str(path), "--output", str(tmp_path / "packet"), "--count", "20"]) == 0


def test_evaluation_script_rejects_corrected_predictions_as_performance_evidence(baseline, tmp_path, monkeypatch):
    import importlib.util
    path, _ = baseline
    script = Path(__file__).parents[1] / "scripts" / "evaluate.py"
    spec = importlib.util.spec_from_file_location("bzk_evaluate_test", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    output = tmp_path / "reviewed"
    review_run(path, output, reviewer="synthetic-rater", match_sheet=usable_sheet(path, tmp_path / "m.csv"))
    monkeypatch.setattr("sys.argv", [str(script), "--run", str(output)])
    with pytest.raises(SystemExit) as exc:
        module.main()
    assert exc.value.code == 2


def test_same_document_text_with_conflicting_provenance_is_not_silently_merged(tmp_path):
    a = source("Hoeveel NO2 is er in Nederland?")
    b = Document(**{**a.model_dump(), "canonical_url": "https://example.invalid/different-source"})
    with pytest.raises(ValueError, match="multiple revisions"):
        run_pipeline([a, b], [dataset()], tmp_path)


def test_evaluation_script_completes_blank_and_heldout_workflow(baseline, tmp_path, monkeypatch):
    import importlib.util
    path, _ = baseline
    packet = tmp_path / "packet"
    sample_annotations(path, packet, count=10)
    script = Path(__file__).parents[1] / "scripts" / "evaluate.py"
    spec = importlib.util.spec_from_file_location("bzk_blank_evaluate_test", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    output = tmp_path / "metrics.json"
    monkeypatch.setattr("sys.argv", [str(script), "--run", str(path), "--questions", str(packet / "questions_A.csv"),
                                    "--matches", str(packet / "matches_A.csv"), "--requirements", str(packet / "requirements_A.csv"),
                                    "--rater-a", str(packet / "questions_A.csv"), "--rater-b", str(packet / "questions_B.csv"),
                                    "--split-manifest", str(packet / "split.csv"), "--output", str(output)])
    assert module.main() == 0
    result = json.loads(output.read_text())
    assert result["classification"]["demand_label"]["status"] == "NOT_EVALUATED"
    assert result["retrieval"]["mean_precision_at_5"] is None


def test_blank_catalogue_slug_uses_exact_id():
    result = normalize_dataset({"id": "synthetic-id", "name": "", "title": "Synthetic"}, STAMP, "https://example.invalid")
    assert result.catalogue_url.endswith("/synthetic-id")


def test_intake_cannot_overwrite_frozen_run(baseline):
    path, manifest = baseline
    assert main(["ingest", "--offline", "--output", str(path)]) == 2
    assert verify_run(path) == manifest
