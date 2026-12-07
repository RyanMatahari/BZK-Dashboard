"""Attributable local CSV/JSON imports, without claiming an unverified scraper works."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd

from .adapters import GovernmentCatalogueAdapter, bounded, normalize_dataset
from .models import Dataset, Document, digest
from .storage import atomic_write, write_jsonl


def utc(value: str) -> datetime:
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.utcoffset() is None or stamp.utcoffset().total_seconds() != 0:
        raise ValueError("timestamp must be UTC aware, e.g. 2026-12-04T10:00:00Z")
    return stamp


def source_url(value: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme not in ("https", "http") or not parsed.netloc:
        raise ValueError("source_url must be an attributable public HTTP(S) URL")
    return value


def read_rows(path: Path) -> list[dict]:
    if path.stat().st_size > 8_000_000:
        raise ValueError("local import exceeds 8 MB research bound")
    if path.suffix.casefold() == ".csv":
        return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig").to_dict("records")
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.casefold() == ".jsonl":
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    payload = json.loads(text)
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and payload.get("success") is True:
        result = payload.get("result")
        if isinstance(result, dict) and isinstance(result.get("results"), list):
            return result["results"]
    raise ValueError("expected CSV, JSONL, JSON array or successful CKAN results export")


def import_catalogue(path: Path, output: Path, *, url: str, retrieved_at: str,
                     limit: int = 300, access_notes: str) -> list[Dataset]:
    bounded(limit, 300)
    source_url(url)
    utc(retrieved_at)
    rows = read_rows(path)
    if len(rows) > limit:
        raise ValueError("export exceeds selected limit; provide an explicitly bounded export")
    datasets = []
    for number, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError("dataset row must be an object")
        if "dataset_id" in row:
            dataset = Dataset(**row)
        else:
            raw = dict(row)
            raw["notes"] = raw.get("notes") or raw.get("description") or ""
            for source, target, fallback in [("tags_json", "tags", []), ("spatial_json", "spatial", None),
                                             ("temporal_json", "temporal", None), ("resources_json", "resources", [])]:
                if raw.get(source):
                    raw[target] = json.loads(raw[source])
                elif target not in raw:
                    raw[target] = fallback
            if raw.get("tags") and all(isinstance(item, str) for item in raw["tags"]):
                raw["tags"] = [{"name": item} for item in raw["tags"]]
            if raw.get("publisher_name"):
                raw["organization"] = {"title": raw["publisher_name"]}
            dataset = normalize_dataset(raw, retrieved_at, url)
        datasets.append(dataset)
    if not datasets or len({d.dataset_id for d in datasets}) != len(datasets):
        raise ValueError("catalogue import must contain nonempty, unique dataset IDs")
    write_jsonl(output / "datasets.jsonl", datasets)
    write_manifest(path, output, len(datasets), url, retrieved_at, access_notes, "manually_supplied_catalogue_export")
    return datasets


def import_requests(path: Path, output: Path, *, limit: int = 100,
                    access_notes: str) -> list[Document]:
    bounded(limit, 100)
    rows = read_rows(path)
    if not rows or len(rows) > limit:
        raise ValueError("requests import is empty or exceeds selected bound")
    documents = []
    file_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    for number, row in enumerate(rows, 1):
        if row.get("document_id"):
            document = Document(**row)
            if document.acquisition != "manual_excerpt" or document.source_name != "datarequests":
                raise ValueError("request export must be labelled manual_excerpt/datarequests")
        else:
            required = ("external_id", "source_url", "published_at", "retrieved_at_utc", "text_original")
            if not all(row.get(key) for key in required):
                raise ValueError(f"request row {number}: missing attributable ID, URL, dates or exact text")
            text = row["text_original"]
            if re.search(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", text):
                raise ValueError(f"request row {number}: remove contact details in a separately attributed excerpt before import")
            datetime.fromisoformat(row["published_at"].replace("Z", "+00:00"))
            utc(row["retrieved_at_utc"])
            fields = []
            for key in ("requested_period_start", "requested_period_end", "requested_format"):
                if row.get(key):
                    if key.startswith("requested_period"):
                        datetime.fromisoformat(row[key])
                    fields.append({"name": key, "value": row[key], "locator": f"import_sha256={file_hash}; row={number}; column={key}"})
            url = source_url(row["source_url"])
            document = Document(document_id="request:" + row["external_id"], external_id=row["external_id"],
                                source_name="datarequests", source_cluster_id="request:" + row["external_id"],
                                canonical_url=url, content_url=url, published_at=row["published_at"],
                                retrieved_at_utc=row["retrieved_at_utc"], text_original=text,
                                raw_text_sha256=digest(text), source_fields=tuple(fields),
                                extraction_method="manually_supplied_public_request_field",
                                extraction_notes=f"Exact supplied field; import sha256={file_hash}; row={number}. Capture accuracy requires human review.",
                                licence_notes=row.get("licence_notes") or "Source redistribution licence unverified; local research use only",
                                access_notes=access_notes, acquisition="manual_excerpt")
        documents.append(document)
    if len({d.document_id for d in documents}) != len(documents):
        raise ValueError("duplicate request IDs; select one source snapshot explicitly")
    write_jsonl(output / "documents.jsonl", documents)
    write_manifest(path, output, len(documents), "per-record source URLs", "per-record UTC capture times",
                   access_notes, "manually_supplied_public_request_fields")
    return documents


def write_manifest(path: Path, output: Path, count: int, url: str, retrieved_at: str,
                   access_notes: str, acquisition: str) -> None:
    meta = {"input_filename": path.name, "input_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "record_count": count, "source_url": url, "retrieved_at_utc": retrieved_at,
            "imported_at_utc": datetime.now(timezone.utc).isoformat(), "access_notes": access_notes,
            "acquisition": acquisition, "network_requests": 0}
    atomic_write(output / "import_manifest.json", json.dumps(meta, indent=2).encode("utf-8"))
