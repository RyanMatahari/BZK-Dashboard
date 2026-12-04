# BZK societal information-need research demonstrator

Local Python proof of concept for TU Delft MSc EPA, BZK Case 4. It preserves source
passages, infers explicit requirements and proposes **unverified** catalogue links.
Specification: [MASTER_DEVELOPMENT_PLAN (4).md](<MASTER_DEVELOPMENT_PLAN (4).md>).
The original PyCharm `main.py` and supplied documents are preserved.

Implemented: bounded Tweede Kamer Zaak discovery and linked PDF download; manual
request ingestion; immutable text provenance; D0–D3/S0–S2 rules; separate requirement
records; explainable TF-IDF candidates; JSONL/CSV and typed network exports; local HTML
report; blind two-rater templates and metrics from actual labels. No API key needed.

Live audit on 2026-12-04: five v4 cases/PDFs fetched and text extracted. v5 schema/case
discovery worked but its advertised document resource returned 404. Five catalogue
records were captured by an initial probe; further requests stopped after inspection
of conflicting robots exclusions. A request API is **not verified**; two minimal public
request-field excerpts are manual input. See [source register](docs/SOURCE_REGISTER.md)
and [exact live test evidence](docs/LIVE_SOURCE_TEST.md). Do not treat API availability
as permission to override the host's access restrictions.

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
Start-Process .\outputs\demo\report.html
```

Install needs internet/PyPI; demo and tests run offline. Direct dependencies are pinned
in `pyproject.toml`; `requirements-lock.txt` also pins the tested transitive versions.
Cross-platform/3.11 installs are untested. No Docker, server, credentials or `.env`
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

# Uses working, schema-checked v4 by default. Maximum 10 documents, 8 MB/response,
# 10 pages/continuation chain, 25-second timeouts, 3 attempts and >=1 s spacing.
.\.venv\Scripts\python.exe -m bzk_ogd.cli ingest --source tweedekamer --odata-version v4 --limit 5 --topic luchtkwaliteit --output data/live

# Optional dates are inclusive UTC day bounds. Example scope only; not tested live.
.\.venv\Scripts\python.exe -m bzk_ogd.cli ingest --limit 5 --since 2020-01-01 --until 2025-12-31 --dry-run

# Explicit-demand input is manual JSONL, never represented as scraped/API requests.
.\.venv\Scripts\python.exe -m bzk_ogd.cli ingest --source datarequests --limit 2 --offline --output data/manual

# Extract, classify, infer, retrieve, export and report from local snapshots.
.\.venv\Scripts\python.exe -m bzk_ogd.cli run --input data/live/documents.jsonl --manual-requests src/bzk_ogd/fixtures/manual_requests.jsonl --failures data/live/failures.jsonl --offline --output outputs/live

# Intended API contract; currently fails explicitly with POLICY_BLOCKED and no HTTP.
.\.venv\Scripts\python.exe -m bzk_ogd.cli fetch-catalog --topic luchtkwaliteit --limit 100
```

`--offline` ingestion only reads an exact matching response cache; a cache miss is an
explicit failure, never an implicit request. `--odata-version v5` is available for
diagnosis but the one tested v5 resource failed. No silent fallback or fabricated text.
Official migration guidance conflicts with the still-working v4 route: document
dates in this sample range 2019–2025; do not infer that the results are current.

Catalogue code implements bounded CKAN paging/field projection. Its live mode is
disabled after the policy audit; no override switch is provided. Offline tests use
mocked responses and sanitized projections. `fetch-catalog --offline` requires an
exact query cache and is not a promise that the original audit URL matches its query.
Use packaged `datasets.jsonl` for the reproducible demo. Collection of 100–300 records
is deferred pending access clarification; this slice deliberately uses only five.

The proposed multi-command interface in the plan is reduced to `run` for extraction,
classification, matching, graph export and report, so all stages use the same source
snapshot. Separate intermediate JSONL/CSV files remain available for inspection.
Normal failures return exit code 2 and `failures.jsonl`; dry runs return 0 without I/O.
Raw source bodies and full-text exports stay under ignored `data/` and `outputs/`.
Use a new cache directory for a new observation; cached retrieval time stays original.

## Outputs and interpretation

Each run writes `documents`, `questions`, `requirements`, `datasets`, `matches`,
`resolutions`, `nodes`, `edges`, `failures` as JSONL (and CSV for nonempty tables),
`run.json`, immutable `source_snapshots/`, `report.html`, and paired blank annotation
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
population, granularity and combination needs remain unknown. The narrow air-quality
vocabulary is a reversible pilot default pending BZK's choice.

TF-IDF fits only catalogue title/description/tags; deterministic ties use dataset ID.
Each positive-score top-5 candidate exposes shared terms and raw cosine score. Variable,
geography, time, units, population, scale, access and licence suitability remain UNKNOWN
until review. A last-modified date is not temporal coverage. No match becomes
UNRESOLVED_IN_CATALOG; never a claim that government lacks data. No reuse adapter or
verified reuse edge exists. No linked dataset files have been validated.

Read [annotation protocol and failure examples](docs/ANNOTATION_GUIDELINES.md),
[minimal network handoff](docs/NETWORK_HANDOFF.md), [data management](docs/DATA_MANAGEMENT.md)
and [implementation/test checklist](docs/DELIVERY_STATUS.md). The network teammate
imports `nodes.jsonl` and `edges.jsonl`; candidate edges always remain inferred.

## Independent evaluation

Two raters label source-diverse clusters independently using blank sheets; adjudicate
to separate files and preserve disagreements. Keep labelled hold-out clusters and
duplicate groups out of rule tuning. Example command after labels actually exist:

```powershell
.\.venv\Scripts\python.exe scripts/evaluate.py --run outputs/demo --questions labels/adjudicated_questions.csv --matches labels/adjudicated_matches.csv --rater-a labels/questions_A.csv --rater-b labels/questions_B.csv --output outputs/evaluation.json
```

Evaluator computes class-level precision/recall/F1, confusion matrices, coverage,
agreement/kappa and Precision@5 with an explicit denominator. Blank labels yield
NOT_EVALUATED/null; fixture test arithmetic is not empirical performance. No manual
evaluation or consented stakeholder interview has been completed by this software task.

## Files and team workflow

```text
README.md                         pyproject.toml / requirements-lock.txt
.gitignore / .env.example          original main.py and supplied plan/prompt
src/bzk_ogd/
  __init__.py  models.py  storage.py  http.py  adapters.py
  extraction.py  matching.py  graph.py  report.py  pipeline.py
  evaluation.py  cli.py
  fixtures/ documents.jsonl  manual_requests.jsonl  datasets.jsonl  tk_discovery.json
scripts/ evaluate.py  probe_sources.py  prepare_fixtures.py
tests/ conftest.py  test_adapters.py  test_research_contracts.py  test_evaluation_cli.py
docs/ SOURCE_REGISTER.md  LIVE_SOURCE_TEST.md  ANNOTATION_GUIDELINES.md
      NETWORK_HANDOFF.md  DATA_MANAGEMENT.md  DELIVERY_STATUS.md
```

The private shared repository is
[RyanMatahari/bzk-open-data-intelligence](https://github.com/RyanMatahari/bzk-open-data-intelligence).
`origin` points to its HTTPS clone URL. `main` contains the demonstrator; the original
`feature/assignment1-vertical-slice` branch is retained. Readable commits record the
audit, implementation and repository handoff. Git was found at
`C:\Program Files\Git\cmd\git.exe` but is absent from PATH here. Grant teammates and
teacher/TA access separately, and use feature branches plus review for future changes.
Each teammate uses their own local PyCharm interpreter and checkout.

Excluded: national crawling, social media, LLM matching, hosting, automated gap claims,
advanced graph analysis and unverified reuse collection. University/group code licence
and external republication of source excerpts remain team governance decisions; no
open licence is asserted for code or excerpts by this repository.
