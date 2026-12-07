# Local operator and reviewer guide

The README gives setup and collection commands. Full operation here means a local,
human-assisted research workflow; independent judgments and source permissions are
inputs, never generated facts.

## Attributed imports

Start with `demo --offline` for the controlled sample. New evidence can come from the
bounded official v5 adapter or supplied local exports. Imports never fetch websites.
Header-only CSV templates are in `examples/`; they are not invented observations.

```powershell
.\.venv\Scripts\python.exe -m bzk_ogd.cli import-catalog --input path/to/catalogue-export.json --source-url "EXACT_PUBLIC_SOURCE_URL" --retrieved-at "ACTUAL_UTC_CAPTURE_TIME" --access-notes "ACTUAL_EXPORT_CONTEXT" --limit 300 --output data/catalogue
.\.venv\Scripts\python.exe -m bzk_ogd.cli import-requests --input path/to/requests.csv --access-notes "ACTUAL_CAPTURE_CONTEXT" --limit 100 --output data/requests
.\.venv\Scripts\python.exe -m bzk_ogd.cli run --input data/live/documents.jsonl --additional-input data/requests/documents.jsonl --catalog data/catalogue/datasets.jsonl --output outputs/research_run
```

Replace uppercase placeholders with observed facts. Catalogue CSV JSON cells use valid
JSON and standard CSV quoting: tag strings, declared spatial names, temporal start/end
objects and resource objects with URLs. The importer also accepts CKAN JSON results
and normalized Dataset JSONL. Conflicting/duplicate IDs, oversized files and invalid
UTC times fail visibly. Original input SHA-256 and access notes are recorded.

Request text is the exact selected requested-data field. Put separately observed dates
and format in their own columns; their cell locators are preserved without rewriting
the passage. Public record/document date is not necessarily exact publication time.
Inspect excerpts for personal content; contact email detection is not a privacy guarantee.

## Frozen runs and local inspection

Use a new output directory when inputs, catalogue, code or configuration change. A
run records those hashes, dependency versions, threshold and artifact checksums.
Identical reruns keep annotation files untouched. Legacy v0.1 outputs remain historical;
regenerate v0.2 predictions in a new directory before review.

Open `report.html` locally. Search passages and expand source text, dates, clusters,
offsets, requirements, slot evidence and candidate explanations. Resource links are
metadata, not proof of accessible or suitable measurements. METADATA_MATCH/COVERS/
PARTIAL/CONFLICT describe unreviewed declarations; UNKNOWN remains an allowed result.

## Independent annotation and adjudication

```powershell
.\.venv\Scripts\python.exe -m bzk_ogd.cli sample --run outputs/research_run --count 50 --per-cluster 3 --seed 42 --output outputs/research_sample
```

The packet contains independent A/B question, requirement and match sheets, a sample
manifest and `split.csv`. Sampling alternates source types, caps passages per cluster,
samples duplicate wording once and keeps duplicate-linked clusters in one split.
Shortfalls are reported. This does not establish population representativeness or
guarantee balanced demand classes. Audit complete documents for missed questions too.

Raters work independently before adjudication. Question sheets omit predicted labels;
requirement/candidate selection itself remains model-dependent and must be reported.
Save adjudicated copies separately in ignored `labels/`; retain original A/B sheets.
Do not alter `run_id`, entity IDs, text or offsets. Blank means unannotated; `unknown`
explicitly marks an unsupported requirement slot. Never copy predictions into reference
labels to report accuracy. See ANNOTATION_GUIDELINES.md for the codebook.

## Apply documented human decisions

```powershell
.\.venv\Scripts\python.exe -m bzk_ogd.cli review --run outputs/research_run --questions labels/questions_adjudicated.csv --requirements labels/requirements_adjudicated.csv --matches labels/matches_adjudicated.csv --reviewer adjudicator_1 --output outputs/research_reviewed
```

This command requires actual completed decisions. Omit any unused optional sheet.
It creates a separate child run and leaves parent predictions intact. Rows must carry
the parent's frozen `run_id`; stale sheets fail even when some entity IDs still match.
The parent's code hash must match before applying corrections. Code changes require
a new baseline and deliberate label migration, not silent reinterpretation.

Question corrections use exact D/S enum labels. `is_valid_question=no` implies D0;
contradictions are rejected. Requirements belong to admitted D2/D3/S1+ questions.
To add one manually, append a row with the matching run_id, known question_id, blank
requirement_id, indicator and explanatory notes. Correct admission labels in the same
batch if necessary. For existing slots, blank preserves a value and `unknown` clears it.
Observed text never changes; corrections retain their human interpretation origin.

Match judgments: usable, partially_usable, not_usable or insufficient_information.
Usable requires a reviewer code, suitability reasoning, actual evidence URL and exact
locator. Assess variable/statistic, geography, time, population, units, granularity,
resource contents and necessary combinations. A keyword/title match alone is insufficient.

An outside-top-five manual selection can be appended using known requirement/dataset
IDs, manual_candidate=yes, reasoning and evidence. It adds a separate human-supported
relationship and never improves baseline Precision@5. A dataset outside the catalogue
snapshot first requires a new attributed import and baseline.

Successive reviews replay prior decisions into another child run; new adjudicated
decisions replace the same entity's earlier decision while parents preserve history.
If reclassification removes a requirement with an accepted support decision, withdraw
or re-adjudicate that decision too. Stale positive edges fail instead of being retained.

## Evaluate original predictions and hand off

```powershell
.\.venv\Scripts\python.exe scripts/evaluate.py --run outputs/research_run --questions labels/questions_adjudicated.csv --requirements labels/requirements_adjudicated.csv --matches labels/matches_adjudicated.csv --rater-a outputs/research_sample/questions_A.csv --rater-b outputs/research_sample/questions_B.csv --split-manifest outputs/research_sample/split.csv --output outputs/evaluation.json
.\.venv\Scripts\python.exe -m bzk_ogd.cli verify-run --run outputs/research_reviewed
```

Evaluate the unreviewed parent, not corrected predictions. The evaluator rejects
reviewed outputs as accuracy evidence. It supports class-level metrics, confusion
matrices, agreement/kappa, extraction precision, exact slot agreement, P@5, top-one
usability and coverage. Blank labels yield NOT_EVALUATED/null. Incomplete queries are
unscored, zero-candidate queries are abstentions, and P@5 divides usable matches by
five. Full-document extraction recall still requires independent gold spans.

The network teammate imports nodes/edges JSONL; reviewed_nodes/reviewed_edges contain
human-assessed support, not reuse. Preserve run IDs, source clusters, evidence kinds,
locators and reviewer provenance. Source subquestions do not equal independent demand.

## Explicit failures

| Failure | Recovery |
|---|---|
| Different/legacy run in output | Choose a new directory; original labels stay protected |
| Integrity failure | Restore trusted frozen artifacts; do not edit predictions in place |
| OFFLINE_CACHE_MISS | Capture the exact query lawfully or supply an attributed input |
| POLICY_BLOCKED | Obtain approved export/access clarification; no bypass is supplied |
| Missing usable evidence | Supply inspected evidence or label insufficient_information |
| No completed decisions | Obtain real annotations; blank sheets are not validation |
| Stale run_id / changed code | Select the correct parent or deliberately migrate labels |
| Empty/scanned/unsupported resource | Inspect manually; no fabricated text is substituted |
