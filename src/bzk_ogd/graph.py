"""Typed evidence export contract for the downstream network teammate."""
from __future__ import annotations

from datetime import datetime

from .models import Dataset, Document, Edge, Match, Question, Requirement, ReviewDecision, stable_id


def export_graph(documents: list[Document], questions: list[Question], requirements: list[Requirement],
                 datasets: list[Dataset], matches: list[Match], created_at: datetime,
                 *, validated_only: bool = False, reviews: list[ReviewDecision] | None = None) -> tuple[list[dict], list[Edge]]:
    nodes: dict[str, dict] = {}
    edges = []

    def node(identifier: str, kind: str, label: str, **kwargs) -> None:
        nodes[identifier] = {"node_id": identifier, "node_type": kind, "label": label, **kwargs}

    def edge(source: str, target: str, kind: str, evidence: str, url: str, locator: str) -> None:
        edges.append(Edge(edge_id=stable_id("edge", source, target, kind), source_id=source,
                          target_id=target, edge_type=kind, evidence_kind=evidence, evidence_url=url,
                          evidence_locator=locator, created_at=created_at,
                          review_state="HUMAN_REVIEW_REQUIRED" if evidence == "inferred" else "OBSERVED_UNREVIEWED"))

    docs = {d.document_id: d for d in documents}
    qs = {q.question_id: q for q in questions}
    rs = {r.requirement_id: r for r in requirements}
    ds = {d.dataset_id: d for d in datasets}
    for d in documents:
        node(d.document_id, "DOCUMENT", d.external_id, source_cluster_id=d.source_cluster_id, url=d.canonical_url)
    for q in questions:
        d = docs[q.document_id]
        node(q.question_id, "QUESTION", q.text_original, source_cluster_id=q.source_cluster_id,
             demand_class=q.demand_class.value, duplicate_group_id=q.duplicate_group_id,
             interpretation_origin=q.interpretation_origin)
        edge(d.document_id, q.question_id, "DOCUMENT_CONTAINS_QUESTION", "observed", d.content_url,
             f"text_original[{q.span_start}:{q.span_end}]; sha256={d.raw_text_sha256}")
    for r in requirements:
        d = docs[qs[r.question_id].document_id]
        node(r.requirement_id, "REQUIREMENT", r.indicator or "unknown", statistic=r.statistic,
             interpretation_origin=r.interpretation_origin)
        edge(r.question_id, r.requirement_id, "QUESTION_IMPLIES_REQUIREMENT", "inferred", d.content_url, r.evidence_locator)
    for d in datasets:
        node(d.dataset_id, "DATASET", d.title, url=d.catalogue_url)
        if d.publisher:
            publisher = stable_id("publisher", d.publisher_identifier or d.publisher)
            node(publisher, "PUBLISHER", d.publisher)
            edge(publisher, d.dataset_id, "PUBLISHER_PUBLISHES_DATASET", "catalog_metadata", d.metadata_url,
                 f"result.results[id={d.external_id}].publisher/organization; raw_metadata_sha256={d.raw_metadata_sha256}")
    for m in matches:
        if m.requirement_id not in rs or m.dataset_id not in ds:
            raise ValueError("dangling match reference")
        d = ds[m.dataset_id]
        edge(m.requirement_id, m.dataset_id, "REQUIREMENT_POSSIBLY_SUPPORTED_BY_DATASET", "inferred", d.metadata_url,
             f"result.results[id={d.external_id}]; shared_terms={','.join(m.shared_terms)}; rank={m.rank}; raw_score={m.raw_score:.8f}")
    for review in reviews or []:
        if review.entity_type != "match" or review.payload.get("judgment") != "usable":
            continue
        source, target = review.payload["requirement_id"], review.payload["dataset_id"]
        if source not in rs or target not in ds:
            raise ValueError("usable review references inactive requirement/dataset; withdraw or re-adjudicate it")
        edges.append(Edge(edge_id=stable_id("edge-reviewed", source, target, review.review_id),
                          source_id=source, target_id=target, edge_type="REQUIREMENT_SUPPORTED_BY_DATASET",
                          evidence_kind="human_assessed_support", evidence_url=review.evidence_url,
                          evidence_locator=review.evidence_locator, review_state="VERIFIED",
                          created_at=created_at, verified_at=review.reviewed_at_utc,
                          reviewer=review.reviewer, review_id=review.review_id))
    if validated_only:
        edges = [e for e in edges if e.review_state == "VERIFIED"]
        used = {identifier for e in edges for identifier in (e.source_id, e.target_id)}
        nodes = {key: value for key, value in nodes.items() if key in used}
    return sorted(nodes.values(), key=lambda n: n["node_id"]), sorted(edges, key=lambda e: e.edge_id)
