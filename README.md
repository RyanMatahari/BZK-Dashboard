# BZK societal information-need workflow — v0.2

Local Python research workflow for TU Delft MSc EPA, BZK Case 4. It preserves source
passages, infers explicit requirements and proposes **unverified** catalogue links.
Specification: [MASTER_DEVELOPMENT_PLAN (4).md](<MASTER_DEVELOPMENT_PLAN (4).md>).
The original PyCharm `main.py` and supplied documents are preserved.

Implemented: bounded v5 discovery/PDF download; attributed request/catalogue imports;
D/S rules, separate requirements and TF-IDF with metadata constraints; frozen runs;
protected annotation sheets; human correction and evidence-gated support edges;
searchable local reports; source-balanced sampling, held-out splits and independent-
label evaluation. No API key is needed. See [operator guide](docs/USER_GUIDE.md).

Live checks: ten v5 resources downloaded/extracted successfully; a fresh two-document
check on 2026-12-07 also succeeded. The documented `/resource` operation works; the
advertised function URL previously returned 404. Five catalogue records remain from
the original audit. Further collection is disabled pending access-policy clarification.
A request API is **not verified**; attributed local imports are supported. See
[source register](docs/SOURCE_REGISTER.md) and [updated live evidence](docs/LIVE_SOURCE_TEST_V2.md).

## Local setup (PowerShell / PyCharm)

Python 3.11+ code target; tested on Windows with Python 3.12.10. Set PyCharm's project
interpreter to `.venv\Scripts\python.exe`. The current workspace already has that
interpreter. For a fresh checkout with a Python launcher installed:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe -m pip install -e . --no-deps --no-build-isolation
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m bzk_ogd.cli demo --offline
.\.venv\Scripts\python.exe -m bzk_ogd.cli verify-run --run outputs/demo_v2
Start-Process .\outputs\demo_v2\report.html
```

Install needs internet/PyPI; demo and tests run offline. Direct dependencies are pinned
in `pyproject.toml`; `requirements-lock.txt` also pins the tested transitive versions.
GitHub CI also checks Python 3.11/3.12 on Windows/Linux when its workflow runs; see the
current delivery status for observed results. No Docker, server, credentials or `.env`
values required. `main.py` remains the original starter, not the pipeline entry point.

The deterministic fixture run is explicitly an **illustrative demo** using two
contiguous question blocks from each of five authentic documents, two manually
transcribed request fields and five sanitized metadata projections. Each excerpt
retains original source/date, resource checksum and full-text-to-excerpt locator.
It is a development sample, not a validation set. Repeated runs with identical
dependencies and fixtures produce identical outputs; regression tests compare bytes.

## Bounded live fetch and separate local processing

```powershell
# No HTTP requests or writes; shows chosen scope.
.\.venv\Scripts\python.exe -m bzk_ogd.cli ingest --source tweedekamer --limit 5 --topic luchtkwaliteit --dry-run

# Uses working, schema-checked v5 by default. Maximum 10 documents, 8 MB/response,
# 10 pages/continuation chain, 25-second timeouts, 3 attempts and >=1 s spacing.
.\.venv\Scripts\python.exe -m bzk_ogd.cli ingest --source tweedekamer --limit 5 --topic luchtkwaliteit --output data/live

# Optional dates are inclusive UTC day bounds. Example scope only; not tested live.
.\.venv\Scripts\python.exe -m bzk_ogd.cli ingest --limit 5 --since 2020-01-01 --until 2025-12-31 --dry-run

# Explicit-demand input is manual JSONL, never represented as scraped/API requests.
.\.venv\Scripts\python.exe -m bzk_ogd.cli ingest --source datarequests --limit 2 --offline --output data/manual

# Extract, classify, infer, retrieve, export and report from local snapshots.
.\.venv\Scripts\python.exe -m bzk_ogd.cli run --input data/live/documents.jsonl --manual-requests src/bzk_ogd/fixtures/manual_requests.jsonl --failures data/live/failures.jsonl --offline --output outputs/live_v2

# Intended API contract; currently fails explicitly with POLICY_BLOCKED and no HTTP.
.\.venv\Scripts\python.exe -m bzk_ogd.cli fetch-catalog --topic luchtkwaliteit --limit 100
```

`--offline` reads an exact response cache; a miss fails explicitly. `--refresh` creates
a fresh API observation while retaining older metadata/bodies; it cannot be combined
with offline mode. v5 uses the tested `/resource` route; v4 remains an explicit legacy
option. Document dates and capture times stay separate; freshness is not assumed.

Catalogue code implements bounded CKAN paging/field projection. Its live mode is
disabled after the policy audit; no override switch is provided. Offline tests use
mocked responses and sanitized projections. `fetch-catalog --offline` requires an
exact query cache and is not a promise that the original audit URL matches its query.
Use packaged `datasets.jsonl` for the reproducible demo. Expanded collection remains
deferred pending access clarification. Attributed local CKAN JSON/JSONL/CSV exports
work through `import-catalog`; request-field exports work through `import-requests`.
Header-only templates are in `examples/`. These commands make no network requests.

The proposed multi-command interface in the plan is reduced to `run` for extraction,
classification, matching, graph export and report, so all stages use the same source
snapshot. Separate intermediate JSONL/CSV files remain available for inspection.
Normal failures return exit code 2 and `failures.jsonl`; dry runs return 0 without I/O.
Raw source bodies and full-text exports stay under ignored `data/` and `outputs/`.
Use `--refresh` for a new observation; cached retrieval time stays original on replay.

## Outputs and interpretation

Each run writes `documents`, `questions`, `requirements`, `datasets`, `matches`,
`resolutions`, `nodes`, `edges`, `failures`, `reviews`, `reviewed_nodes` and
`reviewed_edges` as JSONL/CSV, plus `run.json`, immutable `source_snapshots/` and
deduplicated `source_texts/`, a searchable `report.html`, and protected paired annotation
sheets for questions, requirements and candidate suitability. Compound CSV cells
contain JSON. CSVs should be imported as text into a research tool; source strings
are retained unchanged. Reports escape source markup. `run_timestamp` is the latest
input-document capture time, held deterministic; individual HTTP events record actual
request times. It is not the wall-clock execution time of a later offline run.

Stable source IDs, `source_cluster_id`, UTC retrieval time, source URLs and SHA-256
are mandatory. Unicode offsets address **extracted text**, not PDF bytes. Source text
is never corrected in place. Equal text is grouped without removing different source
instances. Multiple subquestions are not independent people or representative demand.

Only D2/D3 with S1+ enter retrieval. D1 is thematic review; D0 includes out-of-domain
false-negative risks. Rules expose reasons, not confidence probabilities. Each
recognized indicator gets a separate inferred requirement; unspecified units, dates,
population, granularity and combination needs remain unknown. Selected statistics and
qualifiers are retained. The finite vocabulary covers air quality and selected housing,
water, energy, mobility and social indicators; complex or unknown domains need review.

TF-IDF fits only catalogue title/description/tags; deterministic ties use dataset ID.
Candidates require indicator overlap and minimum cosine (default 0.03, configurable),
with declared metadata conflicts sorted after other candidates. Shared terms and field
evidence explain ranking. Structured geography/time declarations yield unreviewed
MATCH/COVERS/PARTIAL/CONFLICT assessments; unsupported suitability stays UNKNOWN.
A last-modified date is not temporal coverage. No match becomes
UNRESOLVED_IN_CATALOG; never a claim that government lacks data. No reuse adapter or
verified reuse edge exists. No linked dataset files have been validated.

Read [annotation protocol and failure examples](docs/ANNOTATION_GUIDELINES.md),
[minimal network handoff](docs/NETWORK_HANDOFF.md), [data management](docs/DATA_MANAGEMENT.md)
and [current implementation/test status](docs/DELIVERY_STATUS_V2.md). The network teammate
imports `nodes.jsonl` and `edges.jsonl`; candidate edges always remain inferred.
Human `usable` decisions with reviewer, reasoning and exact evidence add a separate
REQUIREMENT_SUPPORTED_BY_DATASET relationship, never a reuse fact.

## Independent evaluation

Two raters label source-diverse clusters independently using blank sheets; adjudicate
to separate files and preserve disagreements. Keep labelled hold-out clusters and
duplicate groups out of rule tuning. Example command after labels actually exist:

```powershell
.\.venv\Scripts\python.exe -m bzk_ogd.cli sample --run outputs/demo_v2 --count 50 --per-cluster 3 --seed 42 --output outputs/annotation_sample
.\.venv\Scripts\python.exe scripts/evaluate.py --run outputs/demo_v2 --questions labels/adjudicated_questions.csv --requirements labels/adjudicated_requirements.csv --matches labels/adjudicated_matches.csv --rater-a labels/questions_A.csv --rater-b labels/questions_B.csv --split-manifest outputs/annotation_sample/split.csv --output outputs/evaluation.json
```

Evaluator computes class-level metrics, confusion matrices, agreement/kappa, extraction
precision, exact requirement-slot agreement, P@5, top-one usability and coverage.
It rejects human-corrected derivatives as prediction accuracy evidence. Blank labels yield
NOT_EVALUATED/null; fixture test arithmetic is not empirical performance. No manual
evaluation or consented stakeholder interview has been completed by this software task.

## Files and team workflow

```text
README.md                         pyproject.toml / requirements-lock.txt
.gitignore / .env.example          original main.py and supplied plan/prompt
src/bzk_ogd/
  __init__.py  models.py  storage.py  http.py  adapters.py  imports.py
  extraction.py  matching.py  graph.py  report.py  pipeline.py
  evaluation.py  cli.py  reviews.py  sampling.py
  fixtures/ documents.jsonl  manual_requests.jsonl  datasets.jsonl  tk_discovery.json
scripts/ evaluate.py  probe_sources.py  prepare_fixtures.py
tests/ conftest.py  test_adapters.py  test_research_contracts.py  test_evaluation_cli.py
       test_complete_workflow.py
examples/ request_import_template.csv catalogue_import_template.csv review_requirement_template.csv
.github/workflows/tests.yml
docs/ SOURCE_REGISTER.md  LIVE_SOURCE_TEST.md  ANNOTATION_GUIDELINES.md
      NETWORK_HANDOFF.md  DATA_MANAGEMENT.md  DELIVERY_STATUS_V2.md USER_GUIDE.md
```

The private shared repository is
[RyanMatahari/bzk-open-data-intelligence](https://github.com/RyanMatahari/bzk-open-data-intelligence).
`origin` points to its HTTPS clone URL. The upgrade is developed on
`feature/complete-research-workflow`; select that branch until its PR is merged.
The original `feature/assignment1-vertical-slice` branch is retained. Commits record the
audit, implementation and repository handoff. Git was found at
`C:\Program Files\Git\cmd\git.exe` but is absent from PATH here. Grant teammates and
teacher/TA access separately, and use feature branches plus review for future changes.
Each teammate uses their own local PyCharm interpreter and checkout.

Excluded: national crawling, social media, LLM matching, hosting, automated gap claims,
advanced graph analysis and unverified reuse collection. University/group code licence
and external republication of source excerpts remain team governance decisions; no
open licence is asserted for code or excerpts by this repository.
