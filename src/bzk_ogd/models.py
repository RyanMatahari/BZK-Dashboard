"""Immutable evidence contracts. Unknown is explicit; heuristic scores are not probabilities."""
from __future__ import annotations

import hashlib
from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

VERSION = "bzk-ogd/0.2.0"


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def stable_id(prefix: str, *parts: str) -> str:
    return prefix + ":" + digest("\x1f".join(parts))[:24]


class FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Demand(StrEnum):
    D3 = "D3_EXPLICIT_DATA_REQUEST"
    D2 = "D2_DATA_ANSWERABLE_POLICY_QUESTION"
    D1 = "D1_PUBLIC_CONCERN"
    D0 = "D0_NOT_RELEVANT"


class Specificity(StrEnum):
    S2 = "S2_SPECIFIC"
    S1 = "S1_PARTIAL"
    S0 = "S0_UNSPECIFIED"


class Document(FrozenModel):
    document_id: str
    external_id: str
    source_name: str
    source_cluster_id: str
    canonical_url: str
    content_url: str
    published_at: str
    retrieved_at_utc: datetime
    text_original: str
    raw_text_sha256: str
    resource_sha256: str | None = None
    extraction_method: str
    extraction_version: str = VERSION
    extraction_notes: str
    licence_notes: str
    access_notes: str
    acquisition: Literal["live_api", "manual_excerpt", "illustrative"]
    source_fields: tuple[dict[str, str], ...] = ()

    @model_validator(mode="after")
    def check_provenance(self):
        from urllib.parse import urlparse
        if not all(value.strip() for value in (self.document_id, self.external_id, self.source_name, self.source_cluster_id)):
            raise ValueError("source identifiers and cluster must not be blank")
        for url in (self.canonical_url, self.content_url):
            parsed = urlparse(url)
            if parsed.scheme not in ("https", "http") or not parsed.netloc:
                raise ValueError("source references must be public HTTP(S) URLs")
        datetime.fromisoformat(self.published_at.replace("Z", "+00:00"))
        if digest(self.text_original) != self.raw_text_sha256:
            raise ValueError("source text checksum mismatch")
        if not self.text_original.strip():
            raise ValueError("empty source text is not an observation")
        if self.retrieved_at_utc.utcoffset() is None or self.retrieved_at_utc.utcoffset().total_seconds() != 0:
            raise ValueError("retrieval timestamp must be UTC aware")
        return self


class Question(FrozenModel):
    question_id: str
    document_id: str
    source_cluster_id: str
    text_original: str
    span_start: int
    span_end: int
    content_sha256: str
    duplicate_group_id: str
    demand_class: Demand
    specificity_class: Specificity
    rule_reasons: tuple[str, ...]
    review_state: Literal["HUMAN_REVIEW_REQUIRED"] = "HUMAN_REVIEW_REQUIRED"
    extractor_version: str = VERSION
    domain: str = "unknown"
    interpretation_origin: Literal["rule", "human"] = "rule"
    interpretation_reviewer: str | None = None


class Requirement(FrozenModel):
    requirement_id: str
    question_id: str
    indicator: str | None
    geography: str | None = None
    time_start: str | None = None
    time_end: str | None = None
    population: str | None = None
    units: str | None = None
    spatial_granularity: str | None = None
    temporal_granularity: str | None = None
    requested_format: str | None = None
    requires_multiple_datasets: Literal["unknown", "possible", "yes"] = "unknown"
    missing_slots: tuple[str, ...] = ()
    inference_label: Literal["RULE_BASED_INFERENCE"] = "RULE_BASED_INFERENCE"
    evidence_locator: str
    review_state: Literal["HUMAN_REVIEW_REQUIRED"] = "HUMAN_REVIEW_REQUIRED"
    statistic: str | None = None
    relationship: str | None = None
    qualifiers: tuple[str, ...] = ()
    inference_reasons: tuple[str, ...] = ()
    slot_evidence: tuple[dict, ...] = ()
    interpretation_origin: Literal["rule", "human"] = "rule"
    interpretation_reviewer: str | None = None


class Dataset(FrozenModel):
    dataset_id: str
    external_id: str
    catalogue_url: str
    metadata_url: str
    title: str
    description: str
    tags: tuple[str, ...] = ()
    publisher: str | None = None
    publisher_identifier: str | None = None
    resource_urls: tuple[str, ...] = ()
    licence: str | None = None
    spatial: str | None = None
    temporal: str | None = None
    modified_at: str | None = None
    retrieved_at_utc: datetime
    raw_metadata_sha256: str
    metadata_projection_sha256: str | None = None

    @model_validator(mode="after")
    def check_projection(self):
        if self.retrieved_at_utc.utcoffset() is None or self.retrieved_at_utc.utcoffset().total_seconds() != 0:
            raise ValueError("catalogue retrieval time must be UTC aware")
        if self.metadata_projection_sha256:
            projection = self.model_dump(mode="json", exclude={"metadata_projection_sha256"})
            import json
            if digest(json.dumps(projection, sort_keys=True, ensure_ascii=False)) != self.metadata_projection_sha256:
                raise ValueError("sanitized metadata projection checksum mismatch")
        return self


class Match(FrozenModel):
    requirement_id: str
    dataset_id: str
    rank: int = Field(ge=1, le=5)
    raw_score: float = Field(gt=0)
    retrieval_method: str = "tfidf-cosine-title-description-tags"
    extractor_version: str = VERSION
    shared_terms: tuple[str, ...]
    constraint_fit: dict[str, str]
    review_state: Literal["HUMAN_REVIEW_REQUIRED"] = "HUMAN_REVIEW_REQUIRED"
    constraint_evidence: dict[str, str] = {}


class Resolution(FrozenModel):
    requirement_id: str
    state: Literal["UNRESOLVED_IN_CATALOG", "HUMAN_REVIEW_REQUIRED"]
    candidate_count: int = Field(ge=0)


class RequirementOutcome(FrozenModel):
    """Keep retrieval abstention separate from subsequent actual reviewer decisions."""
    requirement_id: str
    question_id: str
    source_cluster_id: str
    source_url: str
    retrieval_state: Literal["UNRESOLVED_IN_CATALOG", "HUMAN_REVIEW_REQUIRED"]
    human_status: Literal["PENDING", "REVIEWED_USABLE", "PARTIAL_SUPPORT", "INSUFFICIENT_INFORMATION", "REVIEWED_NOT_USABLE"]
    usable_dataset_ids: tuple[str, ...] = ()
    review_ids: tuple[str, ...] = ()
    next_action: str


class Failure(FrozenModel):
    source: str
    stage: str
    url: str
    code: str
    detail: str
    retrieved_at_utc: datetime


EdgeType = Literal[
    "DOCUMENT_CONTAINS_QUESTION", "QUESTION_IMPLIES_REQUIREMENT",
    "REQUIREMENT_POSSIBLY_SUPPORTED_BY_DATASET", "PUBLISHER_PUBLISHES_DATASET",
    "REUSE_ARTIFACT_VERIFIED_USES_DATASET",
    "REQUIREMENT_SUPPORTED_BY_DATASET",
]


class Edge(FrozenModel):
    edge_id: str
    source_id: str
    target_id: str
    edge_type: EdgeType
    evidence_kind: Literal["observed", "inferred", "catalog_metadata", "verified_usage", "human_assessed_support"]
    evidence_url: str
    evidence_locator: str
    extractor_version: str = VERSION
    review_state: Literal["HUMAN_REVIEW_REQUIRED", "OBSERVED_UNREVIEWED", "VERIFIED"]
    created_at: datetime
    reviewer: str | None = None
    verified_at: datetime | None = None
    usage_evidence_excerpt: str | None = None
    usage_evidence_sha256: str | None = None
    exact_dataset_identifier: str | None = None
    review_id: str | None = None

    @model_validator(mode="after")
    def enforce_semantics(self):
        expected = {"DOCUMENT_CONTAINS_QUESTION": "observed", "QUESTION_IMPLIES_REQUIREMENT": "inferred",
                    "REQUIREMENT_POSSIBLY_SUPPORTED_BY_DATASET": "inferred",
                    "PUBLISHER_PUBLISHES_DATASET": "catalog_metadata",
                    "REUSE_ARTIFACT_VERIFIED_USES_DATASET": "verified_usage",
                    "REQUIREMENT_SUPPORTED_BY_DATASET": "human_assessed_support"}
        if self.evidence_kind != expected[self.edge_type]:
            raise ValueError("edge type and evidence kind disagree")
        if self.evidence_kind == "inferred" and self.review_state != "HUMAN_REVIEW_REQUIRED":
            raise ValueError("candidate inference cannot be exported as verified")
        if self.evidence_kind == "human_assessed_support":
            if not all([self.reviewer, self.verified_at, self.review_id, self.evidence_url,
                        self.evidence_locator, self.review_state == "VERIFIED"]):
                raise ValueError("reviewed support requires a dated reviewer decision and exact evidence")
        if self.edge_type == "REUSE_ARTIFACT_VERIFIED_USES_DATASET":
            if not all([self.reviewer, self.verified_at, self.usage_evidence_excerpt,
                        self.usage_evidence_sha256, self.exact_dataset_identifier,
                        self.evidence_locator, self.review_state == "VERIFIED"]):
                raise ValueError("verified reuse requires inspected positive usage evidence and reviewer")
            if digest(self.usage_evidence_excerpt) != self.usage_evidence_sha256:
                raise ValueError("usage evidence checksum mismatch")
            if self.exact_dataset_identifier not in self.usage_evidence_excerpt:
                raise ValueError("usage excerpt must contain the exact dataset identifier")
        return self


class ReviewDecision(FrozenModel):
    """A human assertion attached to one immutable run, not an algorithmic label."""
    review_id: str
    run_id: str
    entity_type: Literal["question", "requirement", "match"]
    entity_id: str
    reviewer: str = Field(min_length=1)
    reviewed_at_utc: datetime
    payload: dict
    evidence_url: str | None = None
    evidence_locator: str | None = None
    notes: str = ""

    @model_validator(mode="after")
    def validate_review(self):
        if self.reviewed_at_utc.utcoffset() is None or self.reviewed_at_utc.utcoffset().total_seconds() != 0:
            raise ValueError("review time must be UTC aware")
        if self.entity_type == "match" and self.payload.get("judgment") == "usable":
            from urllib.parse import urlparse
            parsed = urlparse(self.evidence_url or "")
            if parsed.scheme not in ("https", "http") or not parsed.netloc or not self.evidence_locator:
                raise ValueError("usable requires actual dataset evidence URL and locator")
        return self
