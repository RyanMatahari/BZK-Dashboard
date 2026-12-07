# Minimal network teammate contract

Updated for v0.2. Run identity, reviewed-support relations and checksum validation are
implemented. Legacy v0.1 runs retain their original narrower schema.

Implemented and offline tested. Import `nodes.jsonl` and `edges.jsonl` from one frozen
run; join by `node_id` ↔ `source_id`/`target_id`. UTF-8 JSONL, one record per line;
CSV mirrors serialize compound fields as JSON strings. `run.json` identifies version,
input hashes, run timestamp and counts. Do not mix revisions silently.

Node types: DOCUMENT, QUESTION, REQUIREMENT, DATASET, PUBLISHER. Source-scoped
document/catalogue IDs are stable. Question IDs include source document ID, extracted
text hash and Unicode span, so extraction revisions create new question instances.
`source_cluster_id` groups TK subquestions by originating Zaak, request excerpts by
request ID. `duplicate_group_id` groups normalized equal text without deleting source
instances; neither subquestions nor duplicate occurrences are independent demand.

| Edge | Evidence kind | Meaning |
|---|---|---|
| DOCUMENT_CONTAINS_QUESTION | observed | Passage at exact offsets in immutable extracted text |
| QUESTION_IMPLIES_REQUIREMENT | inferred | Unreviewed rule interpretation of passage |
| REQUIREMENT_POSSIBLY_SUPPORTED_BY_DATASET | inferred | Lexical retrieval candidate, never demonstrated use/suitability |
| REQUIREMENT_SUPPORTED_BY_DATASET | human_assessed_support | Dated human usable judgment with reviewer, reasoning and exact dataset evidence |
| PUBLISHER_PUBLISHES_DATASET | catalog_metadata | Publisher/organization fields as returned by catalogue |
| REUSE_ARTIFACT_VERIFIED_USES_DATASET | verified_usage | Optional future reviewed positive evidence of actual use; none collected |

Every edge has `edge_id`, `source_id`, `target_id`, `edge_type`, `evidence_kind`,
`evidence_url`, `evidence_locator`, `extractor_version`, `review_state`, `created_at`.
Observed metadata is OBSERVED_UNREVIEWED; inferences are HUMAN_REVIEW_REQUIRED.
No inferred candidate edge can be relabelled VERIFIED. v0.2 adds human-supported
relationships separately, retaining review_id/reviewer/verified_at and evidence locator.
Their VERIFIED state records a human assertion, not a guarantee of data fitness by software.

Reuse contract additionally requires reviewer, verified_at, exact_dataset_identifier,
positive usage excerpt, its checked SHA-256, and an exact code/methods locator. A URL
mention alone cannot pass the research review, even if a syntactic model is populated.
Models enforce field presence/hash/edge semantics; humans must verify evidence truth.
No GitHub/OpenAlex adapter is implemented or claimed.

Join edge locators to `documents.jsonl` text hash and source_snapshots to reproduce
question spans. For packaged fixtures, extraction notes map excerpt offsets into the
original full extracted document. Dataset provenance retains exact metadata request
URL, original canonical-record hash and sanitized projection hash; catalogue URLs are
candidate evidence, not verified accessible downloads.

`reviewed_nodes.jsonl`/`reviewed_edges.jsonl`, also available through
`export_graph(..., validated_only=True)`, contain accepted support edges. They are empty
until actual evidence-backed decisions are imported. Keep inferred and reviewed views
separate. `reviews.jsonl` and parent_run_id preserve interpretation history. Do not compute reuse
centrality, policy importance, national gaps or population demand from candidate
edges. A network diagram/analysis is not implemented; export is the handoff boundary.
