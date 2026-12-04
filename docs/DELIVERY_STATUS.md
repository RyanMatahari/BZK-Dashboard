# Assignment 1 engineering handoff — 2026-12-04

The stopping boundary is implemented: reproducible extraction and lexical candidate
retrieval from controlled public documents, explicit human-review requirements, typed
candidate edges and limitations. This is a source-traceable proof of concept; empirical
research validation and external course deliverables remain outstanding.

| Item | Implementation / verification status |
|---|---|
| Repository audit, original files retained | IMPLEMENTED / TESTED by inspection; no prior working pilot existed |
| Source register and actual request evidence | IMPLEMENTED / LIVE TESTED; 17 HTTP events recorded in source_audit_events.jsonl |
| Package, pins, CLI, Pydantic contracts, JSONL/CSV storage | IMPLEMENTED / OFFLINE TESTED on Windows Python 3.12.10 |
| TK v4 Zaak discovery and linked PDF extraction | IMPLEMENTED / LIVE TESTED: 5 cases, 5 downloaded PDFs, all 200 |
| TK v5 schema/discovery/resource route | IMPLEMENTED / LIVE PARTIAL FAILURE: schema/discovery 200, advertised resource 404; no full-text success claimed |
| Dataverzoeken | Manual-input adapter IMPLEMENTED / OFFLINE TESTED; 2 authentic short public-field transcriptions; public API UNVERIFIED, live scraper NOT IMPLEMENTED |
| Span extraction, D/S rules, dedup and requirements | IMPLEMENTED / OFFLINE TESTED; human correctness UNTESTED |
| CKAN metadata projection and bounded retrieval interface | IMPLEMENTED / OFFLINE TESTED; initial 5-record response LIVE TESTED once, subsequent live collection BLOCKED by robots-policy conflict |
| TF-IDF and top-5 explanations | IMPLEMENTED / OFFLINE TESTED; human dataset fitness UNTESTED; no resources downloaded |
| Typed evidence network contract/export | IMPLEMENTED / OFFLINE TESTED; chart/graph analysis NOT IMPLEMENTED; zero verified reuse edges |
| Independent annotation templates, protocol and metrics | IMPLEMENTED / OFFLINE TESTED with synthetic labels; actual human agreement/precision/F1/P@5 NOT EVALUATED |
| Deterministic offline fixture demo and report | IMPLEMENTED / OFFLINE TESTED, byte-comparison regression |
| Full local-source demonstration | IMPLEMENTED / TESTED from fetched snapshots and manual excerpts; exact source links/dates retained |
| Git collaboration | IMPLEMENTED: private GitHub repository RyanMatahari/bzk-open-data-intelligence, origin configured, main and feature branch published; PR/collaborator/teacher access not configured |
| Python 3.11 / other operating systems | Code target supported; runtime/install UNTESTED |
| BZK choice of topic, interviews, independent raters, teacher access | HUMAN FOLLOW-UP, not completed by this build |

## Actual checks and controlled outputs

```
.venv\Scripts\python.exe -m pytest -q
51 passed in 13.37s

.venv\Scripts\python.exe -m pip check
No broken requirements found.

.venv\Scripts\python.exe -m compileall -q src scripts tests
# exit 0
```

Tests disable sockets. They cover HTTP/pagination/parser failures and bounds; synthetic
PDF extraction and scanned-document abstention; source/metadata hash integrity; source
instance/cluster dedup; D1 routing; no-gap states; evidence-gated reuse; deterministic
exports and referential integrity; independent-label metrics; dry-run and policy block.
Passing these tests does not estimate demand-classification or retrieval accuracy.

| Run | Distinct sources/clusters | Extracted passages | D2 | D3 | Requirements | Metadata records | Candidate links | Typed edges |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Packaged illustrative demo | 7 (5 parliamentary excerpts + 2 manual request fields) | 12 | 6 | 2 | 8 | 5 | 36 | 61 |
| Full local fetched-document processing | 7 (5 full PDFs + 2 manual request fields) | 55 | 9 | 2 | 11 | 5 | 46 | 117 |

The full run has 24 D1 and 20 D0 passages. Multiple questions within a source cluster
are not independent observations of people's demand. One of the eleven requirements
returned zero candidates and is UNRESOLVED_IN_CATALOG. Two additional audit failures
(v5 404, catalogue policy block) are included in the local live report. The fixture
demo has no fetch failures because it performs no requests. No empirically labelled
performance metrics or verified-use links exist.

## Sample actual retrieval output

| Observed/inferred need | Rank-1 candidate title | Raw cosine | Shared terms | Status |
|---|---|---:|---|---|
| Manual request 2018-1672; inferred luchtkwaliteit / postcode / jaargemiddelde | Luchtkwaliteit Provinciale Wegen (prognose 2020) | 0.1746 | jaargemiddelde, luchtkwaliteit | HUMAN_REVIEW_REQUIRED; postcode/period suitability unknown |
| Manual request 4332; inferred luchtkwaliteit / Nederland | Luchtkwaliteitsonderzoeken gemeente Groningen | 0.2429 | luchtkwaliteit | HUMAN_REVIEW_REQUIRED; national coverage not demonstrated |
| A parliamentary fijnstof requirement | Luchtkwaliteitsonderzoeken gemeente Groningen | 0.3010 | fijnstof | HUMAN_REVIEW_REQUIRED; variable/health evidence not verified |

These weak-looking matches illustrate limitations of the five-record corpus. They
are not an independent evaluation of precision, and are not evidence of reuse.
Dataset IDs, full rankings and exact metadata URLs are in the generated JSONL/CSV.

## Reviewable files and commands

Actual file tree and installation/live commands: README.md. Key entry point:
`src/bzk_ogd/cli.py`; domain contracts: `models.py`; ingestion: `adapters.py` and
`http.py`; analysis: `extraction.py`, `matching.py`; exports: `pipeline.py`, `graph.py`,
`report.py`; evaluation: `evaluation.py` and `scripts/evaluate.py`. Full source data,
reports and local labels are ignored by Git. Sanitized fixtures are packaged.

Open local `outputs/demo/report.html` or `outputs/live/report.html`. Run the demo
on a fresh checkout to recreate exports. Minimal network import contract:
`docs/NETWORK_HANDOFF.md`; import `nodes.jsonl` and `edges.jsonl`, retain all evidence
fields and cluster IDs, filter inferred and verified layers separately.

## Unresolved blockers and next human work

1. Resolve data.overheid.nl API/robots/terms permission conflict with the provider;
   obtain an approved catalogue/request export if possible. No workaround is built.
2. Resolve official TK v5 document-resource 404 and confirm current supported full-text
   route. v4 works in this audit, but migration advice warns of retirement; continuity
   and freshness are unverified. Do not assume five sampled records cover recent cases.
3. Re-verify the two manually transcribed request dates/fields against a permissible
   source; confirm redistribution/licensing and team retention/code licence decisions.
4. Collect independent source-diverse labels with two raters and adjudication; inspect
   PDFs/spans visually, assess requirement slots and resource fitness, then evaluate a
   frozen held-out sample. Current sample has only seven clusters and cannot meet the
   aspirational 10+ independently sourced document target.
5. Confirm BZK's domain and decision owner; arrange consented stakeholder interview
   and grant teammate/teacher/TA access to the private shared Git repository. Those
   access grants and stakeholder work remain pending.

No further technical blocker prevents the offline Assignment 1 demonstrator. Scalable
collection, semantic NLP, hosting and network analytics remain outside this handoff.
