# v0.2 complete local workflow handoff — 2026-12-07

The local product supports intake/import, inference, candidate retrieval, independent
annotation packets, evidence-backed human corrections, derivative reports, evaluation
and typed exports. External source permissions and actual independent judgments remain
inputs. This handoff does not claim automated nationwide needs assessment or measured
research accuracy.

## Observed verification

| Check | Actual result |
|---|---|
| Existing interpreter offline suite | `python -m pytest -q`: **91 passed in 25.71s** |
| Clean Windows Python 3.12 virtual environment | Locked dependency install, editable package install and pip check succeeded; current suite **91 passed in 29.27s** |
| Frozen artifact verification | Demo verified successfully; 27 generated table/report checksums |
| Original v5 resource problem | Advertised function URL returned 404; documented `/resource` returned 200 PDF and extracted text |
| Bounded v5 collection | Ten distinct linked written-question documents, zero collection/extraction failures |
| Fresh live observation, 2026-12-07 | Two documents with `--refresh`, zero failures; old cache observations retained |
| Attribution-preserving imports | CKAN snapshot/CSV/JSONL and manual request fields covered by offline tests; no unverified HTML scraper |
| Human correction/support lifecycle | End-to-end synthetic regression tests cover actual CSV import, audit history, source preservation, support edges and reports |
| Independent performance | **NOT EVALUATED**: no independent rater data supplied; blank sheets yield null metrics |
| GitHub matrix | All four Windows/Ubuntu × Python 3.11/3.12 jobs passed, including offline tests, demo and artifact verification; [observed run](https://github.com/RyanMatahari/BZK-Dashboard/actions/runs/47758578381) |

Tests disable sockets and use explicitly synthetic judgments where a reviewed
relationship is needed. Test success is software verification, not empirical precision.
The source request log is `source_audit_events_v2.jsonl`; full raw data remain ignored.

## Actual controlled outputs

| Run | Distinct documents/clusters | Passages | Requirements | Metadata | Candidates | Typed edges |
|---|---:|---:|---:|---:|---:|---:|
| `outputs/demo_v2` | 7 | 12 | 8 | 5 | 36 | 61 |
| `outputs/live_v2` | 12 (10 parliamentary + 2 manual requests) | 92 | 22 | 5 | 92 | 211 |

Both have zero imported real human decisions and zero verified reuse edges. The
live-source processing uses existing fetched snapshots; it makes no additional HTTP
requests. Individual source capture dates remain visible. Subquestions are clustered
observations, not independent people. These counts must not be presented as performance
or representativeness measures.

The generated independent annotation packet selects **32 passages across 12 source
clusters**, with 3 held-out split groups at seed 42 and a cap of 3 passages per
cluster. The requested count was 50; the shortfall of 18 is recorded instead of
inflating the sample with further subquestions from the same sources.

## Changes that close the review's engineering gaps

- Annotation sheets are create-only. Changed input/code/catalogue/configuration cannot
  overwrite a frozen run. Intake commands cannot overwrite frozen artifacts either.
- Distinct source metadata snapshots are keyed separately from shared text hashes.
  Identical text no longer collides, and conflicting attribution for one document ID
  is rejected instead of silently replaced.
- Run manifests include normalized source/catalogue hashes, code files, runtime versions,
  matching threshold, review provenance and output checksums. Cache refresh preserves
  immutable observation history. Labels carry matching run IDs; stale labels fail.
- Interpretation copies handle selected negation/action patterns, relative dates, more
  Dutch places/domains, institution names, requested statistics and qualifiers. Exact
  source text remains fixed. Finite rules still need empirical evaluation.
- Matching requires variable overlap and an explicit cosine threshold; structured
  spatial/time metadata produce separate unreviewed coverage/conflict assessments.
  Unknown contents, access, quality and joins are not invented.
- Review commands import label/slot corrections or reasoned manual requirements into
  separate child runs. Human usable decisions require reviewer, reasoning, evidence URL
  and locator. Outside-top-five manual selections are separated from baseline metrics.
- Accepted support edges coexist with inferred candidates. Requirement outcomes keep
  search-stage abstention separate from later human assessments and suggest a next
  review/provider action without asserting a national data gap.
- Reports expose every source passage, slot evidence, candidate reason, fit assessment,
  human judgment and linked export with local search/expand controls.
- Sampling balances source types, caps per-cluster observations and groups duplicates
  across development/held-out splits. Evaluation adds slot agreement, extraction
  precision, top-one usability and coverage; corrected predictions cannot masquerade
  as independent accuracy results.

## Minimal operator and teammate handoff

Run `demo --offline`, open `outputs/demo_v2/report.html`, then use USER_GUIDE.md for
imports, annotation, review and evaluation. Full commands and actual tree are in README.
Original supplied files and v0.1 evidence remain preserved; current code lives under
`src/bzk_ogd`. Read NETWORK_HANDOFF.md before importing the typed JSONL files.

Published upgrade: [pull request 1](https://github.com/RyanMatahari/BZK-Dashboard/pull/1)
on `feature/complete-research-workflow`. The separately staged local prototype PDF
was inspected for alignment and retained locally with its original contents/staging;
it is not part of the final software commit.

The network teammate receives frozen nodes/edges, reviewed support nodes/edges,
requirement outcomes, review decisions and parent/run IDs. Candidate similarity,
human-assessed support and actual dataset reuse remain distinct evidence types.

## External dependencies and honest boundaries

1. data.overheid.nl live collection remains disabled pending access-policy clarification
   or an approved export. Existing five-record metadata is sufficient to reproduce code,
   not to assess topic-wide discoverability. No source permission is invented.
2. Two independent raters must label a frozen, source-diverse sample; inspect complete
   documents for missed questions and actual resource documentation for suitability.
   Templates, code and synthetic tests cannot substitute for that exercise.
3. BZK must confirm domain, decision owner and useful follow-up actions; consented
   stakeholder interviews, licensing/retention decisions and repository access grants
   remain team work.
4. Complex language, incomplete metadata, scanned/unsupported documents and incompatible
   dataset joins can still require manual handling. Failures are explicit; no LLM
   generation, hidden OCR, fabricated matches or automatic national-gap assertion is used.

Those boundaries do not prevent the local human-assisted workflow from running.
Production hosting, national crawling, advanced network analytics and reuse collection
remain outside the agreed Assignment 1 scope.
