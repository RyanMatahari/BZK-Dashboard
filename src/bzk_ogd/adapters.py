"""Official OData discovery, PDF extraction, catalogue projection and manual input."""
from __future__ import annotations

import hashlib
import io
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse

import pypdf
from pypdf import PdfReader

from .http import Fetcher, PolicyBlocked, SourceError
from .models import Dataset, Document, digest
from .storage import immutable_write, read_jsonl

TK_V4 = "https://gegevensmagazijn.tweedekamer.nl/OData/v4/2.0"
TK_V5 = "https://gegevensmagazijn.tweedekamer.nl/OData/v5"
CATALOGUE = "https://data.overheid.nl/data/api/3/action/package_search"
CATALOGUE_POLICY_BLOCK = (
    "2026-12-04 robots.txt disallows /data/ and named AI agents; published API guidance "
    "conflicts with crawl policy. Live catalogue collection disabled pending provider clarification. "
    "Use cached metadata or offline fixtures. No HTTP request made."
)


def bounded(limit: int, maximum: int) -> int:
    if not 1 <= limit <= maximum:
        raise ValueError(f"limit must be between 1 and {maximum}")
    return limit


def extract_pdf(body: bytes) -> tuple[str, str]:
    """Return exact pypdf output, joined by form feed; no dehyphenation/rewriting."""
    if not body.startswith(b"%PDF-"):
        raise ValueError("resource is not a PDF")
    reader = PdfReader(io.BytesIO(body), strict=True)
    if reader.is_encrypted or len(reader.pages) > 30:
        raise ValueError("encrypted document or more than 30 pages")
    text = "\n\f\n".join(page.extract_text() or "" for page in reader.pages)
    if len(text.strip()) < 50 or text.count("\ufffd") > max(3, len(text) // 200):
        raise ValueError("empty/scanned or poor-quality PDF extraction; manual review needed")
    return text, f"pypdf {pypdf.__version__}; page separator=LF FF LF; offsets are Unicode code points in extracted text, not PDF bytes"


class TweedeKamerAdapter:
    def __init__(self, fetcher: Fetcher, base: str = TK_V5):
        if base not in (TK_V4, TK_V5):
            raise ValueError("use a documented TK service root")
        self.fetcher, self.base = fetcher, base

    def check_schema(self) -> str:
        raw, meta = self.fetcher.get(self.base + "/$metadata")
        try:
            root = ET.fromstring(raw)
            entities = {e.get("Name"): {p.get("Name") for p in e}
                        for e in root.iter() if e.tag.endswith("EntityType")}
            date = "GestartOp" if self.base == TK_V4 else "Datum"
            if not {"Id", "Soort", "Onderwerp", "Verwijderd", "Document", date} <= entities.get("Zaak", set()):
                raise ValueError("required Zaak fields/relation missing")
            if not {"Id", "Soort", "Datum", "Verwijderd", "ContentType"} <= entities.get("Document", set()):
                raise ValueError("required Document fields missing")
            return date
        except (ET.ParseError, ValueError) as exc:
            raise self.fetcher.fail(meta["url"], "SCHEMA_ERROR", str(exc), "schema") from exc

    def pages(self, url: str, params: dict | None = None, *, max_pages: int = 10):
        visited: set[str] = set()
        for _ in range(max_pages):
            if url in visited:
                raise self.fetcher.fail(url, "PAGINATION_LOOP", "repeated continuation URL")
            visited.add(url)
            value, meta = self.fetcher.json(url, params)
            params = None
            if not isinstance(value.get("value"), list):
                raise self.fetcher.fail(meta["url"], "SCHEMA_ERROR", "missing OData value array", "parse")
            if not all(isinstance(row, dict) for row in value["value"]):
                raise self.fetcher.fail(meta["url"], "SCHEMA_ERROR", "OData entities must be objects", "parse")
            yield value["value"], meta
            next_link = value.get("@odata.nextLink")
            if not next_link:
                return
            url = urljoin(self.base + "/", next_link)
            if not url.startswith(self.base + "/"):
                raise self.fetcher.fail(url, "UNSAFE_CONTINUATION", "unexpected continuation origin/path")
        raise self.fetcher.fail(url, "PAGE_LIMIT", "bounded pagination exhausted")

    def discover(self, *, topic: str = "luchtkwaliteit", limit: int = 5,
                 since: str | None = None, until: str | None = None) -> list[dict]:
        bounded(limit, 10)
        date = self.check_schema()
        clauses = ["Verwijderd eq false", "Soort eq 'Schriftelijke vragen'"]
        if topic:
            clauses.append("contains(Onderwerp,'" + topic.replace("'", "''") + "')")
        for boundary, op in [(since, "ge"), (until, "le")]:
            if boundary:
                datetime.fromisoformat(boundary)
                clauses.append(f"{date} {op} {boundary}T{'00:00:00' if op == 'ge' else '23:59:59'}Z")
        params = {"$top": str(limit), "$filter": " and ".join(clauses),
                  "$orderby": f"{date} desc", "$expand": "Document",
                  "$format": "application/json;odata.metadata=full"}
        records = []
        for rows, _ in self.pages(self.base + "/Zaak", params):
            for row in rows:
                if row.get("Verwijderd"):
                    continue
                if not row.get("Id"):
                    raise self.fetcher.fail(self.base + "/Zaak", "MISSING_ID", "Zaak has no identifier")
                records.append(row)
                if len(records) >= limit:
                    return records
        return records

    def linked_documents(self, case: dict) -> list[dict]:
        docs = list(case.get("Document") or [])
        next_link = case.get("Document@odata.nextLink")
        if next_link:
            url = urljoin(self.base + "/", next_link)
            if not url.startswith(self.base + "/"):
                raise self.fetcher.fail(url, "UNSAFE_CONTINUATION", "unexpected document continuation")
            for rows, _ in self.pages(url):
                docs.extend(rows)
        if not docs and "Document" not in case:
            for rows, _ in self.pages(self.base + f"/Zaak({case['Id']})/Document"):
                docs.extend(rows)
        return [d for d in docs if not d.get("Verwijderd") and d.get("Soort") == "Schriftelijke vragen"]

    def fetch(self, case: dict, document: dict) -> Document:
        identifier = document.get("Id", "")
        if not re.fullmatch(r"[0-9a-fA-F-]{36}", identifier):
            raise self.fetcher.fail(self.base, "MISSING_REFERENCE", "invalid linked document identifier")
        url = self.base + f"/Document({identifier})"
        resource = (document.get("#TK.DA.GGM.OData.Resource") or {}).get("target")
        # /resource is an officially documented operation, used if full metadata lacks a target.
        # The advertised function URL returned 404 in the v5 audit. The documented
        # /resource operation was then independently live-tested (200 PDF).
        resource = url + "/resource" if self.base == TK_V5 else resource or url + "/resource"
        if not resource.startswith(url + "/"):
            raise self.fetcher.fail(resource, "UNSAFE_RESOURCE", "resource not attached to linked document")
        raw, meta = self.fetcher.get(resource)
        try:
            text, notes = extract_pdf(raw)
        except Exception as exc:
            raise self.fetcher.fail(resource, "TEXT_EXTRACTION_FAILED", type(exc).__name__ + ": " + str(exc), "pdf") from exc
        published = document.get("Datum")
        if not published:
            raise self.fetcher.fail(url, "MISSING_DATE", "document has no publication date")
        return Document(document_id="tk:document:" + identifier, external_id=identifier,
                        source_name="tweedekamer", source_cluster_id="tk:zaak:" + case["Id"],
                        canonical_url=url, content_url=resource, published_at=published,
                        retrieved_at_utc=meta["retrieved_at_utc"], text_original=text,
                        raw_text_sha256=digest(text), resource_sha256=meta["sha256"],
                        extraction_method="pdf_text", extraction_notes=notes,
                        licence_notes="Official public parliamentary document; per-resource redistribution licence unverified; full raw text kept local",
                        access_notes="Documented public API GET; bounded fetch; no HTML crawl; selected service root=" + self.base,
                        acquisition="live_api")

    def collect(self, **kwargs) -> tuple[list[Document], list]:
        documents, failures = [], []
        seen = set()
        for case in self.discover(**kwargs):
            try:
                refs = self.linked_documents(case)
                if not refs:
                    raise self.fetcher.fail(self.base + f"/Zaak({case['Id']})", "MISSING_REFERENCE", "no nondeleted written-question document linked")
                for ref in refs[:10]:
                    if ref.get("Id") not in seen:
                        seen.add(ref.get("Id"))
                        documents.append(self.fetch(case, ref))
                        if len(documents) >= kwargs.get("limit", 5):
                            return documents, failures
                if len(refs) > 10:
                    raise self.fetcher.fail(self.base, "REFERENCE_LIMIT", "more than 10 linked question documents; truncated")
            except SourceError as exc:
                failures.append(exc.failure)
        return documents, failures


def normalize_dataset(row: dict, retrieved_at: str, metadata_url: str) -> Dataset:
    """Project only research metadata; exclude contact names, emails and user IDs."""
    if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not isinstance(row.get("title"), str) or not row.get("id") or not row.get("title"):
        raise ValueError("catalogue record missing id/title")
    organization = row.get("organization") or {}
    if not isinstance(organization, dict) or not isinstance(row.get("tags", []), list) or not isinstance(row.get("resources", []), list):
        raise ValueError("catalogue organization/tags/resources schema mismatch")
    if not all(isinstance(resource, dict) for resource in row.get("resources", [])):
        raise ValueError("catalogue resource must be an object")
    tags = tuple(t["name"] for t in row.get("tags", []) if isinstance(t, dict) and t.get("name"))
    projected = dict(dataset_id="catalog:" + row["id"], external_id=row["id"],
                     catalogue_url="https://data.overheid.nl/dataset/" + (row.get("name") or row["id"]),
                     metadata_url=metadata_url, title=row["title"], description=row.get("notes") or "",
                     tags=tags, publisher=organization.get("title") or row.get("publisher"),
                     publisher_identifier=row.get("publisher") or organization.get("id"),
                     resource_urls=tuple(r["url"] for r in row.get("resources", []) if r.get("url")),
                     licence=row.get("license_url") or row.get("license_id"),
                     spatial=json.dumps(row["spatial"], ensure_ascii=False) if row.get("spatial") else None,
                     temporal=json.dumps(row.get("temporal") or row.get("temporal_coverage"), ensure_ascii=False)
                     if row.get("temporal") or row.get("temporal_coverage") else None,
                     modified_at=row.get("metadata_modified"), retrieved_at_utc=retrieved_at,
                     raw_metadata_sha256=digest(json.dumps(row, sort_keys=True, ensure_ascii=False)))
    normalized = Dataset(**projected)
    projected["metadata_projection_sha256"] = digest(json.dumps(normalized.model_dump(mode="json", exclude={"metadata_projection_sha256"}), sort_keys=True, ensure_ascii=False))
    return Dataset(**projected)


class GovernmentCatalogueAdapter:
    def __init__(self, fetcher: Fetcher):
        self.fetcher = fetcher

    def discover(self, *, topic: str = "luchtkwaliteit", limit: int = 100) -> list[Dataset]:
        bounded(limit, 300)
        if not self.fetcher.offline:
            raise PolicyBlocked(CATALOGUE_POLICY_BLOCK)
        result = []
        for start in range(0, limit, 100):
            payload, meta = self.fetcher.json(CATALOGUE, {"q": topic, "rows": min(100, limit - start), "start": start})
            result.extend(self.normalize_response(payload, meta))
            if len(result) >= payload["result"]["count"]:
                break
        unique = {d.dataset_id: d for d in result}
        return list(unique.values())[:limit]

    @staticmethod
    def normalize_response(payload: dict, meta: dict) -> list[Dataset]:
        result = payload.get("result")
        if payload.get("success") is not True or not isinstance(result, dict) or not isinstance(result.get("results"), list) or not isinstance(result.get("count"), int):
            raise ValueError("CKAN error or results schema mismatch")
        return [normalize_dataset(row, meta["retrieved_at_utc"], meta["url"]) for row in payload["result"]["results"]]


class DataRequestsAdapter:
    """Manual JSONL input only. There is no verified public requests API/scraper."""
    def discover(self, path: Path, *, limit: int = 5) -> list[Document]:
        bounded(limit, 10)
        docs = read_jsonl(path, Document)
        if any(d.acquisition != "manual_excerpt" or d.source_name != "datarequests" for d in docs):
            raise ValueError("request inputs must be labelled manual_excerpt/datarequests")
        return docs[:limit]
