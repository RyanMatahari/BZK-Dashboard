"""Rebuild reviewed, minimal nonpersonal fixture projections from local audit inputs.

Maintainer command, not a collection adapter. Full responses remain gitignored.
Inspect output for personal content and attribution before committing new fixtures.
"""
from pathlib import Path
import json
from datetime import datetime, timezone

from bzk_ogd.adapters import normalize_dataset
from bzk_ogd.extraction import NUMBER, extract_questions
from bzk_ogd.models import Document, digest
from bzk_ogd.pipeline import FIXTURES
from bzk_ogd.storage import read_jsonl, write_jsonl


def main():
    FIXTURES.mkdir(parents=True, exist_ok=True)
    documents = read_jsonl(Path("data/live/documents.jsonl"), Document)
    # Two contiguous question blocks per distinct document; no author/header fields.
    choices = {"9a62a26e-e9db-4f01-9563-285f0f4918c2": (11, 13),
               "b1b80a77-5142-43da-8f6c-2a2a5a99ddbe": (8, 10),
               "971237e5-8df2-4412-bc87-3b1ad5c948b9": (5, 7),
               "cc47e4c9-0d20-48ee-b3c0-af0aea95c6c2": (1, 3),
               "4c5f773b-0664-4b5d-8642-7c38a3536545": (1, 3)}
    excerpts = []
    for d in documents:
        begin, end = choices[d.external_id]
        markers = list(NUMBER.finditer(d.text_original))
        source_start = markers[begin].start()
        source_end = extract_questions([d])[end - 1].span_end
        text = d.text_original[source_start:source_end]
        obj = d.model_dump(mode="json")
        obj.update(text_original=text, raw_text_sha256=digest(text), extraction_method="reviewed_pdf_excerpt",
                   extraction_notes=d.extraction_notes + f"; fixture is a contiguous excerpt of original extracted text [{source_start}:{source_end}]; original extracted text sha256={d.raw_text_sha256}; no header/authors; fixture offsets refer to this excerpt")
        excerpts.append(Document(**obj))
    # Original manual transcription time, not the time this maintainer script runs.
    timestamp = "2026-12-04T02:25:47.469599+00:00"
    manual = []
    for identifier, suffix, date, text in [
        ("2018-1672", "luchtkwaliteit", "2018-09-25", "Jaargemiddelde luchtkwaliteit per postcode"),
        ("4332", "luchtkwaliteit_2", "2023-09-11", "Actuele Luchtkwaliteitsindex (LKI) in Nederland"),
    ]:
        url = "https://data.overheid.nl/community/datarequest/" + suffix
        manual.append(Document(document_id="request:" + identifier, external_id=identifier,
                     source_name="datarequests", source_cluster_id="request:" + identifier,
                     canonical_url=url, content_url=url, published_at=date, retrieved_at_utc=timestamp,
                     text_original=text, raw_text_sha256=digest(text), acquisition="manual_excerpt",
                     extraction_method="manual_public_field_transcription",
                     extraction_notes="Exact short Aangevraagde data field transcribed from public search evidence on 2026-12-04; requested date used as source date; live page not downloaded; recheck date and wording manually. Other fields intentionally excluded.",
                     licence_notes="Minimal attributed academic excerpt; no asserted open licence for request text; no identities/contact fields retained",
                     access_notes="No HTML scraper/API; search evidence only; robots blocks named AI agents; manual re-verification pending"))
    write_jsonl(FIXTURES / "documents.jsonl", excerpts + manual)
    write_jsonl(FIXTURES / "manual_requests.jsonl", manual)
    events = json.loads(Path("data/audit/requests.json").read_text())
    event = next(e for e in events if "package_search" in e["url"])
    payload = json.loads((Path("data/audit") / event["cache"]).read_bytes())
    datasets = [normalize_dataset(d, event["retrieved_at_utc"], event["url"]) for d in payload["result"]["results"]]
    write_jsonl(FIXTURES / "datasets.jsonl", datasets)
    # Sanitized actual OData shape; only linked question references, not authors.
    original = json.loads(Path("data/audit/tk_discovery.json").read_bytes())
    cases = []
    for case in original["value"]:
        projected = {k: case[k] for k in ("Id", "Soort", "GestartOp", "Verwijderd")}
        projected["Document"] = [{k: doc[k] for k in ("Id", "Soort", "Datum", "Verwijderd", "ContentType", "#TK.DA.GGM.OData.Resource") if k in doc}
                                 for doc in case["Document"] if doc["Soort"] == "Schriftelijke vragen"]
        cases.append(projected)
    (FIXTURES / "tk_discovery.json").write_text(json.dumps({"value": cases, "fixture_notes": "Projection of actual v4 response; retrieved 2026-12-04; full raw hash and URLs in audit report"}, indent=2), encoding="utf-8")
    print("Prepared", len(excerpts), "parliamentary excerpts,", len(manual), "manual request fields,", len(datasets), "catalogue projections")


if __name__ == "__main__":
    main()
