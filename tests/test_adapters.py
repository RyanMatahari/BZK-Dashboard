import io
import json
from pathlib import Path

import httpx
import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from bzk_ogd.adapters import (CATALOGUE, GovernmentCatalogueAdapter, TK_V4, TweedeKamerAdapter,
                             DataRequestsAdapter, extract_pdf, normalize_dataset)
from bzk_ogd.http import Fetcher, PolicyBlocked, SourceError
from bzk_ogd.models import Document
from bzk_ogd.pipeline import FIXTURES
from bzk_ogd.storage import read_jsonl

SCHEMA = b'''<Schema xmlns="http://docs.oasis-open.org/odata/ns/edm"><EntityType Name="Zaak"><Property Name="Id"/><Property Name="Soort"/><Property Name="Onderwerp"/><Property Name="Verwijderd"/><Property Name="GestartOp"/><NavigationProperty Name="Document"/></EntityType><EntityType Name="Document"><Property Name="Id"/><Property Name="Soort"/><Property Name="Datum"/><Property Name="Verwijderd"/><Property Name="ContentType"/></EntityType></Schema>'''


def fetcher(tmp_path, handler, offline=False, sleep=lambda x: None):
    return Fetcher(tmp_path, offline=offline, transport=httpx.MockTransport(handler), interval=0, sleep=sleep)


def test_429_retry_cache_and_offline_replay(tmp_path):
    calls, delays = [], []
    def handler(request):
        calls.append(request)
        return httpx.Response(429, headers={"Retry-After": "0"}) if len(calls) == 1 else httpx.Response(200, json={"value": []})
    f = fetcher(tmp_path, handler, sleep=delays.append)
    payload, meta = f.json(TK_V4 + "/Zaak")
    assert len(calls) == 2 and payload == {"value": []}
    f.close()
    replay = fetcher(tmp_path, lambda r: pytest.fail("network attempted"), offline=True)
    assert replay.json(TK_V4 + "/Zaak") == (payload, meta)
    replay.close()


@pytest.mark.parametrize("status", [400, 403, 404, 410, 429, 500])
def test_errors_are_explicit_bounded_failures(tmp_path, status):
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(status)
    f = fetcher(tmp_path, handler)
    with pytest.raises(SourceError) as exc:
        f.get(TK_V4 + "/Zaak")
    assert exc.value.failure.code == f"HTTP_{status}"
    assert len(calls) == (3 if status in (429, 500) else 1)
    f.close()


def test_timeout_retries_and_failure_record(tmp_path):
    calls = []
    def handler(request):
        calls.append(request)
        raise httpx.ReadTimeout("synthetic timeout", request=request)
    f = fetcher(tmp_path, handler)
    with pytest.raises(SourceError, match="TRANSPORT_ERROR"):
        f.get(TK_V4 + "/Zaak")
    assert len(calls) == 3
    f.close()


def test_long_retry_after_returns_without_early_retry(tmp_path):
    f = fetcher(tmp_path, lambda r: httpx.Response(429, headers={"Retry-After": "3600"}))
    with pytest.raises(SourceError, match="retry later"):
        f.get(TK_V4 + "/Zaak")
    assert len(f.events) == 1
    f.close()


def test_json_parser_errors(tmp_path):
    f = fetcher(tmp_path, lambda r: httpx.Response(200, text="<html>not JSON</html>"))
    with pytest.raises(SourceError, match="PARSE_ERROR"):
        f.json(TK_V4 + "/Zaak")
    f.close()


def test_schema_change_stops_before_query(tmp_path):
    f = fetcher(tmp_path, lambda r: httpx.Response(200, content=b"<Schema/>"))
    with pytest.raises(SourceError, match="SCHEMA_ERROR"):
        TweedeKamerAdapter(f).discover(limit=5)
    assert len(f.events) == 1
    f.close()


def test_actual_sanitized_odata_schema_and_continuation(tmp_path):
    actual = json.loads((FIXTURES / "tk_discovery.json").read_text())
    calls = []
    def handler(request):
        calls.append(request)
        if request.url.path.endswith("$metadata"):
            return httpx.Response(200, content=SCHEMA)
        if request.url.params.get("$skiptoken"):
            return httpx.Response(200, json={"value": actual["value"][1:3]})
        assert "GestartOp ge 2020-01-01T00:00:00Z" in request.url.params["$filter"]
        return httpx.Response(200, json={"value": actual["value"][:1], "@odata.nextLink": TK_V4 + "/Zaak?$skiptoken=test"})
    f = fetcher(tmp_path, handler)
    rows = TweedeKamerAdapter(f, TK_V4).discover(limit=3, since="2020-01-01")
    assert len(rows) == 3 and len(calls) == 3
    assert rows[0]["Document"][0]["Soort"] == "Schriftelijke vragen"
    f.close()


def test_deleted_records_and_missing_references(tmp_path):
    def handler(request):
        if request.url.path.endswith("$metadata"):
            return httpx.Response(200, content=SCHEMA)
        return httpx.Response(200, json={"value": [{"Id": "deleted", "Verwijderd": True}, {"Id": "case", "Document": []}]})
    f = fetcher(tmp_path, handler)
    docs, failures = TweedeKamerAdapter(f, TK_V4).collect(limit=5)
    assert docs == [] and len(failures) == 1
    assert failures[0].code == "MISSING_REFERENCE"
    f.close()


def test_cross_origin_continuation_is_rejected(tmp_path):
    f = fetcher(tmp_path, lambda r: httpx.Response(200, json={"value": [], "@odata.nextLink": "https://example.invalid/steal"}))
    with pytest.raises(SourceError, match="UNSAFE_CONTINUATION"):
        list(TweedeKamerAdapter(f, TK_V4).pages(TK_V4 + "/Zaak"))
    f.close()


def test_pagination_loop_is_bounded(tmp_path):
    f = fetcher(tmp_path, lambda r: httpx.Response(200, json={"value": [], "@odata.nextLink": TK_V4 + "/Zaak"}))
    with pytest.raises(SourceError, match="PAGINATION_LOOP"):
        list(TweedeKamerAdapter(f, TK_V4).pages(TK_V4 + "/Zaak"))
    f.close()


def test_live_catalogue_is_policy_blocked_without_request(tmp_path):
    f = fetcher(tmp_path, lambda r: pytest.fail("must not request blocked host"))
    with pytest.raises(PolicyBlocked, match="robots"):
        GovernmentCatalogueAdapter(f).discover(limit=100)
    assert f.events == []
    f.close()


def test_metadata_projection_excludes_contact_features():
    row = {"id": "synthetic", "title": "NO2", "notes": "Synthetic description", "tags": [{"name": "lucht"}],
           "contact_point_email": "not-retained@example.invalid", "creator_user_id": "private",
           "organization": {"title": "Synthetic public authority"}, "publisher": "https://example.invalid/authority"}
    record = normalize_dataset(row, "2026-12-04T00:00:00Z", CATALOGUE)
    exported = record.model_dump_json()
    assert "not-retained" not in exported and "private" not in exported
    assert record.publisher == "Synthetic public authority"
    assert record.spatial is None and record.temporal is None


@pytest.mark.parametrize("payload", [{"success": False}, {"success": True, "result": {}}, {"success": True, "result": None}, {"success": True, "result": {"count": 1, "results": [{"id": "no-title"}]}}])
def test_ckan_schema_errors(payload):
    with pytest.raises(ValueError):
        GovernmentCatalogueAdapter.normalize_response(payload, {"url": CATALOGUE, "retrieved_at_utc": "2026-12-04T00:00:00Z"})


def test_pdf_parser_does_not_invent_scanned_or_invalid_text():
    with pytest.raises(ValueError, match="not a PDF"):
        extract_pdf(b"<html>blocked</html>")
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    output = io.BytesIO()
    writer.write(output)
    with pytest.raises(ValueError, match="empty/scanned"):
        extract_pdf(output.getvalue())


def test_pdf_text_extraction_synthetic_resource():
    writer = PdfWriter()
    page = writer.add_blank_page(width=400, height=300)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"), NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})})
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 20 250 Td (Synthetic question: How much NO2 was measured in Rotterdam in 2020?) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    output = io.BytesIO()
    writer.write(output)
    text, notes = extract_pdf(output.getvalue())
    assert "How much NO2" in text and "pypdf" in notes


def test_manual_requests_are_labelled_and_bounded():
    docs = DataRequestsAdapter().discover(FIXTURES / "manual_requests.jsonl", limit=1)
    assert len(docs) == 1 and docs[0].acquisition == "manual_excerpt"
    with pytest.raises(ValueError, match="limit"):
        DataRequestsAdapter().discover(FIXTURES / "manual_requests.jsonl", limit=11)


def test_sanitized_metadata_projection_hash_rejects_tampering():
    from bzk_ogd.models import Dataset
    from pydantic import ValidationError
    rows = read_jsonl(FIXTURES / "datasets.jsonl", Dataset)
    obj = rows[0].model_dump()
    obj["description"] = "changed without updating source projection hash"
    with pytest.raises(ValidationError, match="projection checksum"):
        Dataset(**obj)


def test_mocked_offline_catalogue_pagination(tmp_path):
    from bzk_ogd.storage import immutable_write
    import hashlib
    requests = []
    def handler(request):
        requests.append(request)
        start = int(request.url.params['start'])
        row = {"id": "synthetic-" + str(start), "title": "NO2 synthetic", "notes": "Synthetic metadata"}
        return httpx.Response(200, json={"success": True, "result": {"count": 101, "results": [row]}})
    # Seed an exact-query cache with MockTransport, then prove adapter replays it offline.
    seed = fetcher(tmp_path, handler)
    for start, rows in [(0, 100), (100, 1)]:
        seed.json(CATALOGUE, {"q": "luchtkwaliteit", "rows": rows, "start": start})
    seed.close()
    replay = fetcher(tmp_path, lambda r: pytest.fail("network attempted"), offline=True)
    datasets = GovernmentCatalogueAdapter(replay).discover(limit=101)
    assert len(datasets) == 2 and len(replay.events) == 2
    replay.close()
