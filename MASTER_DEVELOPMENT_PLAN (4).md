# MASTER DEVELOPMENT PLAN — BZK Societal Question Intelligence

**Project:** TU Delft EPA221B, Group 2, BZK Case 4: From supply-driven to demand-driven open data  
**Version:** 1.0 | **As of:** 4 December 2026  
**Audience:** student development team, technical reviewer, case owner  
**Status:** engineering design specification — not evidence that the proposed features have been implemented or validated.

## 0. The decision to make before writing code

**We are not building a crawler that collects arbitrary questions from the internet.** We are building a reproducible, source-traceable *societal information-need discovery pipeline* that identifies public questions potentially answerable using government data, converts these into explicit data requirements, and supplies defensible candidate links to government datasets and a separate verified-reuse network.

A good output is: **"This question, published by this source on this date, appears to require these variables at this geographic and temporal granularity. These datasets might help. This link is still unverified. Here is why it was proposed. A reviewer can accept, reject, or flag it for further investigation."**

A bad output is: "The system found 800 unanswered societal needs and 300 missing datasets", when these are merely weak keyword overlaps and unobserved catalog results.

**Primary users:** BZK Open Data policy team and potentially portal managers; secondary users: data providers, researchers and reuse communities. Verify who will actually act on outputs with BZK.

**Research question:** How can publicly observable signals of societal information demand be collected, translated into assessable data requirements, and linked transparently to catalogued government data to support BZK's decisions on discoverability and potential gaps?

**Supplementary questions:** (1) Which source types yield explicit requests versus implicit demand? (2) Which extraction/matching errors dominate? (3) How accurately can reviewers judge proposed question–dataset matches? (4) Which patterns merit human follow-up or metadata improvements? (5) Which links, if any, can be independently VERIFIED as reuse?

## 1. Source decisions — collection must be API-first

| Tier | Source | Intended signal | Implementation | Main bias / caveat |
|---|---|---|---|---|
| A — MVP | data.overheid.nl public *dataverzoeken* | **Explicit requests for particular government data** | Inspect public request listing; use a documented API only if one is confirmed; otherwise compliant, throttled HTML parser only after checking robots/terms | Selection bias toward active users who know the portal; not all request outcomes imply missing datasets |
| A — MVP | Tweede Kamer Open Data Portal: `Zaak` of type `Schriftelijke vragen` and linked `Document` | **Public-policy questions suggesting data needs** | Official OData v4 (service base `/OData/v4/2.0`), follow `Zaak`–`Document` relations, retrieve allowed document resources where needed | Politicians' agenda is not representative of public demand; one document may contain many questions |
| A — MVP | data.overheid.nl catalog metadata | **Data supply, not demand** | CKAN-compatible `package_search` and dataset record metadata, verify current response fields | Catalog entry does not demonstrate data suitability or working resource URLs |
| B — expansion | KOOP official publications via SRU | Broader official questions/publications | Official search interface / SRU after exact query/date/access checks | Many publications are statements, not questions; complex document formats |
| B — expansion | Selected municipality council questions | Local demand | Municipality-specific open API when offered | Highly fragmented APIs and formats; choose one municipality only |
| C — optional | Academic abstracts, NGOs, petitions | Thematic needs / potential research questions | Licensed APIs/public pages with explicit restrictions | Research interests and advocacy are not proof of requests for a government dataset |
| C — excluded from initial MVP | Reddit, X, generic forums | Unstructured discussion / public concerns | No collection initially | Consent/privacy, platform policy, representativeness, sarcasm, political selection bias and low precision |

**Important:** Do not conflate (i) sources discussing social problems, (ii) explicit requests for a dataset, (iii) questions possibly answerable with government data, and (iv) recorded dataset reuse. The output must preserve this distinction.

### Verified documentation anchors (do not imply live extraction has been tested)

- Data.overheid.nl official catalog API example: `https://data.overheid.nl/data/api/3/action/package_search` — see [official API explanation](https://data.overheid.nl/opvragen-van-dataset-informatie-de-api-van-dataoverheidnl).
- Data.overheid.nl existing dataverzoeken and their status process: [official support page](https://data.overheid.nl/ondersteuning/data-gebruiken/dataverzoeken). There is no verified public machine-readable API for the request listing in this specification; investigate first.
- Tweede Kamer documented OData service: `https://gegevensmagazijn.tweedekamer.nl/OData/v4/2.0`; [OData reference](https://opendata.tweedekamer.nl/documentatie/odata-api), [Zaak entity](https://opendata.tweedekamer.nl/documentatie/zaak), [Document entity](https://opendata.tweedekamer.nl/documentatie/document). The documented `Zaak.Soort` includes `Schriftelijke vragen`; check live schema and deleted filters. Official documentation reports up to 250 results per page; follow pagination.
- **Crucial limitation:** [Tweede Kamer FAQ](https://opendata.tweedekamer.nl/veelgestelde-vraag/de-inhoud-van-documenten-die-bij-de-data-horen-doorzoekbaar-met-de-apis): *full document contents are not searchable via their API*. You must retrieve linked documents and extract text or use a suitable official full-text search interface rather than promise full-text OData search.
- KOOP official publications dataset/SRU: [official dataset page](https://data.overheid.nl/dataset/officiele-bekendmakingen).
- GitHub code search, **separate later reuse pipeline**, requires authentication and has a search-specific rate limit; see [GitHub REST search docs](https://docs.github.com/en/rest/search/search). Never scrape the GitHub website for code search or expose a token.
- OpenAlex Works API, **separate later reuse pipeline**, for publication discovery; metadata links alone are *not* verified dataset use: [OpenAlex API](https://help.openalex.org/api/). Check current authentication, rate limits and terms before implementation.

## 2. An operational definition of “societal question”

A **societal question candidate** is a public, attributable, dated passage that states or implies an information need concerning a collective or public-policy issue with a plausible connection to information held or published by a public authority. It is **not** automatically a request for open data, nor proof that a data gap exists.

### Two-axis annotation: mandatory

**Demand strength** (what is actually observable):
- `D3_EXPLICIT_DATA_REQUEST`: directly requests a data series, dataset, statistical indicator, API, or records; e.g. "Where can I obtain neighbourhood-level NO2 concentrations for 2020–2025?"
- `D2_DATA_ANSWERABLE_POLICY_QUESTION`: explicit policy/public-interest question requiring potentially measurable evidence; e.g. "How did NO2 levels change near schools?"
- `D1_PUBLIC_CONCERN`: expresses a social issue but has no concrete measurable information need; e.g. "Air quality in my area worries me."
- `D0_NOT_RELEVANT`: unrelated, non-public or non-information-seeking content.

**Data specificity** (what a reviewer could reproduce):
- `S2_SPECIFIC`: variable/phenomenon AND at least one meaningful boundary (time, geographic area, population/granularity or requested format).
- `S1_PARTIAL`: a measurable phenomenon, but insufficient bounds.
- `S0_UNSPECIFIED`: no defensible measurable indicator.

**MVP admission policy:** process all A-tier text through classification. Include `D3` and `D2` in the matching queue if `S1+`; for `S1`, record missing slots and human review. Store `D1` separately for qualitative thematic trend analysis (do not automatically generate 'missing dataset' labels). Exclude `D0`. Record both *raw observed wording* and *inferred data requirement* separately. Use a reviewer-reproducible annotation manual; avoid interpreting a public sentiment as representative demand.

**Question splitting**: a single Kamervragen document can contain 10–20 questions. Represent parent document and individual extracted subquestions; prevent counting each subquestion as an independent person/source. Track `source_cluster_id` to avoid pseudo-replication (the previous air-quality pilot used multiple questions from one parliamentary document).

### Example (ILLUSTRATIVE, NOT A DATA-VERIFIED EXAMPLE)

Observed: "Hoe is de NO2-concentratie bij basisscholen in Rotterdam tussen 2020 en 2025 veranderd?"
- Source category: parliamentary/public policy question; `D2`, `S2`.
- Inferred data requirement: pollutant=`NO2`; geography=`Rotterdam`; locations=`primary schools`; period=`2020–2025`; frequency/granularity=`unspecified`; measure=`ambient concentration`, with unit to be verified.
- Candidate data could include monitoring observations and school location datasets, but neither alone necessarily answers the question. `NEEDS_COMBINATION` is a legitimate outcome.
- If no candidate is found: status=`UNRESOLVED_IN_CATALOG`, **not** `MISSING_GOVERNMENT_DATA`.

## 3. System architecture and the boundaries between the two EPA methods

**EPA112 — Data science component:** legitimate contribution is not scraping alone. It must include repeatable extraction, document normalization, Dutch text segmentation, question classification, slot extraction, baseline data retrieval and evaluation.

**EPA133 — Network modelling component:** can use the same outputs to build a **typed evidence graph** with explicit question–requirement–dataset–provider and, when demonstrated, reuse-artifact links. Validate with network measures that answer a BZK decision; do not apply community detection or betweenness to a tiny or artificial graph merely for show. If actual focus becomes actor strategy rather than dataset relations, revisit EPA121 before claiming EPA133.

**Architectural flow:**

`Source adapter -> raw immutable record & provenance -> text extraction -> segment into observed questions -> D/S classification -> data-requirement extraction -> human review queue -> CKAN dataset metadata -> lexical retrieval baseline -> candidate ranking -> reviewer decision -> typed graph export -> actionable BZK evidence view.`

**Separate branch:** `Reuse evidence adapter (GitHub/OpenAlex) -> exact dataset identifier/link matching -> human verification -> only then REUSES edge`. Do **not** treat repository descriptions, word overlap, URL mentions, or a topic similarity as proof of dataset use.

### Proposed relational schema (SQLite first; JSONL exports)

`source_documents`: `document_id`, `source_name`, `source_type`, `external_id`, `canonical_url`, `published_at`, `retrieved_at_utc`, `licence`, `raw_sha256`, `raw_location`, `content_type`, `parse_status`, `source_cluster_id`, `ingest_version`, `access_notes`.

`question_candidates`: `question_id`, `document_id`, `text_original`, `language`, `span_start`, `span_end`, `demand_class`, `specificity_class`, `topic_tags`, `confidence_if_calibrated`, `review_status`, `reviewer_a`, `reviewer_b`, `created_at`, `extractor_version`.

`data_requirements`: `requirement_id`, `question_id`, `indicator`, `unit`, `population`, `geography`, `time_start`, `time_end`, `temporal_resolution`, `spatial_resolution`, `required_variables_json`, `missing_slots_json`, `is_inferred`, `review_status`.

`catalog_datasets`: `dataset_id`, `catalogue_url`, `title`, `description`, `publisher`, `keywords_json`, `landing_page`, `resource_urls_json`, `licence`, `spatial_json`, `temporal_json`, `modified_at`, `retrieved_at`, `raw_sha256`.

`match_candidates`: `requirement_id`, `dataset_id`, `retrieval_method`, `method_version`, `rank`, `raw_score`, `why_candidate_json`, `constraint_fit_json`, `validation_status`, `reviewed_by`, `validation_notes`.

`reuse_artifacts`: `artifact_id`, `artifact_type`, `external_url`, `repo_or_publication_id`, `title`, `retrieved_at`, `raw_evidence_location`, `verification_status`.

`observed_reuse_edges`: `artifact_id`, `dataset_id`, `evidence_type`, `exact_locator`, `evidence_excerpt_hash`, `review_status`, `reviewed_by`.

`audit_events`: `event_id`, `entity`, `entity_id`, `action`, `actor_or_tool`, `timestamp_utc`, `details_json`.

**Keys:** source-scoped stable IDs, e.g. `tk:zaak:<GUID>`, `tk:question:<GUID>:3`, `catalog:<dataset-id>`, `request:<record-id>`. No raw personal names/emails from public requests into the analytics tables. Store source text only when licensing and retention rules permit.

**Edge vocabulary for graph export:**
1. `DOCUMENT_CONTAINS_QUESTION` — observed structural fact.
2. `QUESTION_IMPLIES_REQUIREMENT` — analyst/model inference, marked as such.
3. `REQUIREMENT_POSSIBLY_SUPPORTED_BY_DATASET` — algorithmic candidate, never a reuse fact.
4. `REQUIREMENT_SUPPORTED_BY_DATASET` — human-reviewed, scope/quality documented.
5. `PUBLISHER_PUBLISHES_DATASET` — observed catalog metadata.
6. `REUSE_ARTIFACT_REFERENCES_DATASET` — a citation/URL/mention only (not necessarily usage).
7. `REUSE_ARTIFACT_VERIFIED_USES_DATASET` — manually corroborated usage with locator.

Every edge must carry `edge_id`, `source_id`, `evidence_url`, `evidence_kind`, `confidence_or_label`, `created_at`, `verified_at`, `reviewer`, and `pipeline_version`. Separate inferred and verified views by default.

## 4. Detailed implementation sequence

### Phase 0 — validate feasibility before scraping (half-day)
- Create a source inventory with URL, authority, terms/robots, API availability, authentication, licence, allowable request pattern, update frequency and extraction limitations.
- In a **dry run**, retrieve at most five records from each A-tier source; save request/response status, sanitized JSON example, schema-field map and retrieval timestamps. Do not silently substitute a different source after failure.
- Confirm legal/ethical storage and extraction approach with team, especially document texts and personal data.

### Phase 1 — controlled ingestion (1 day)
- Implement `SourceAdapter` interface: `discover(start,end,domain,limit)`, `fetch(id)`, `normalize(record)`; concrete implementations `TweedeKamerAdapter`, `DataRequestsAdapter`, `GovernmentCatalogueAdapter`.
- Prefer official APIs. If an HTML scraper is necessary: first inspect robots and terms; use a descriptive User-Agent, conservative delay, retry with exponential backoff/429 handling, strict maximum pages, no CAPTCHA bypass or login circumvention, incremental checkpoints.
- Default `--dry-run --limit 20`. Cache originals with a content checksum and keep an immutable source manifest. No scraping on import, no hidden network calls in tests.
- PDF text parsing only for documents officially downloadable and machine readable; flag scanned/low-quality PDFs rather than pretend clean extraction.

### Phase 2 — question recognition and annotation (1 day)
- Split paragraphs/numbered questions, deduplicate within and across documents while preserving source instances. Link all questions to a `source_cluster_id` (document/thread).
- Implement transparent rule/keyword baseline, optionally a simple Dutch text classifier if labeled data exist. Do not claim an ML model is accurate without an independent evaluation.
- Extract requirements: topic and measurable indicators; dates; geography; target population; units; spatial/temporal scale. Preserve uncertain or conflicting fields.
- Build reviewer CSV/JSONL annotation sheet and instructions. Two team members independently label at least 30–50 *source-diverse* candidates; reconcile discrepancies. Track class imbalance and disagreement.

### Phase 3 — dataset candidate matching (1 day)
- Load data.overheid.nl metadata, retain publisher, dataset ID, descriptions, tags, resources, update dates, spatial/temporal coverage (where present).
- Implement baseline `TF-IDF` or `BM25` matching; do not confuse textual relevance with dataset suitability. Separate hard/soft filters for geography, time, required variable, level of aggregation, accessibility and licence.
- Output top-5 candidates, explain matching terms, show missing-coverage flags, permit reviewer judgments: `usable`, `partially_usable`, `not_usable`, `insufficient_information`.
- Evaluate on hand-labeled pairs; use Precision@5 with a stated denominator, and abstention/coverage; optionally Recall@K only if candidate universe adequately labeled. Keep an independent held-out sample where feasible.
- Optional semantic embeddings AFTER baseline and validation; compare on identical, paired queries; never embed personal data into external services without review.

### Phase 4 — export and initial network proof of concept (half-day to 1 day)
- Export typed nodes/edges with explicit evidence provenance; exclude unverified edges from the verified-reuse graph.
- First analysis: by question source, number/percentage with at least one **human-reviewed usable match**; counts of common *candidate* datasets and limitations; no "missing dataset" conclusions.
- Second analysis (only with verified reuse): dataset-artifact bipartite components, actual observed co-use, provider coverage. Warn that GitHub/academic evidence undercounts most reuse.
- Compare decisions obtainable from graph to a simple ranked table. If graph adds no actionable insight, keep it as a modest visual output, not an inflated EPA133 contribution.

### Phase 5 — demonstration and handoff
- `python -m bzk_ogd.cli ingest --source tweedekamer --limit 20 --dry-run`
- `python -m bzk_ogd.cli extract-questions --input data/raw/manifest.jsonl`
- `python -m bzk_ogd.cli classify --input data/processed/questions.jsonl`
- `python -m bzk_ogd.cli fetch-catalog --query luchtkwaliteit --limit 100`
- `python -m bzk_ogd.cli match --input data/processed/requirements.jsonl --top-k 5`
- `python -m bzk_ogd.cli export-graph --validated-only`
- `python -m bzk_ogd.cli report --output outputs/summary.html`

These are **target interface commands**, not assertions of existing implementation.

## 5. Python repository for two laptops and PyCharm

```
bzk-open-data-intelligence/
├── README.md                    # set-up, reproducibility, scope, limitations
├── pyproject.toml               # pinned/reproducible dependencies
├── .env.example                 # names of needed secrets; no secret values
├── .gitignore                   # .env, raw personal data, caches, large files
├── LICENSE                      # confirm with university/group
├── docs/
│   ├── SOURCE_REGISTER.md       # API, terms, schema, legal status
│   ├── ANNOTATION_GUIDELINES.md
│   ├── DATA_DICTIONARY.md
│   ├── METHODS_AND_EVALUATION.md
│   └── DECISIONS.md
├── src/bzk_ogd/
│   ├── cli.py
│   ├── config.py
│   ├── models.py                 # Pydantic record / validation types
│   ├── storage.py                # SQLite/JSONL; provenance-aware
│   ├── sources/{base,tweede_kamer,data_requests,catalogue}.py
│   ├── processing/{extract_text,segment,normalize,detect,requirements}.py
│   ├── matching/{lexical,constraints,evaluate}.py
│   └── graph/{build,metrics,export}.py
├── tests/{test_models,test_parsers,test_dedup,test_classification,
│          test_matching,test_graph_provenance,test_source_errors}.py
├── data/{samples,annotations}/  # only safe redistributable material
├── scripts/
└── outputs/                      # generated, not committed by default
```

**Collaboration:** PyCharm is each person's local IDE, while a shared **Git** repository coordinates code and review. Private GitHub/GitLab repo is fine if teacher/TA access is granted and course rules permit; TU-specific hosting is not automatically required. Protect `main`, use short feature branches and pull requests, add mandatory review + tests, keep issues and task ownership visible. Never store API keys or consented interview data in Git. Run locally on each laptop; cloud hosting is optional and not needed for the course MVP.

Suggested ownership: societal-source definition and research sampling (Ryan + Mats); adapters and data structures (Wojciech); user testing/consented stakeholder interviews (Ruben + relevant teammate); dashboard concept and BZK decision workflow (Ryan); integration, tests and documentation (shared). Confirm actual division with the group.

## 6. Scientific evaluation and precise success criteria

**Annotation units:** individual question candidates, clustered by originating document. Do not report 5 questions in one article as 5 independent societal actors. Design a sample of at least ~30–50 questions from several documents and both A-tier sources (scale only if feasible), include negative examples.

**Reference labels:** dual-coded source class (`D0–D3`), specificity (`S0–S2`), requirement slots, and at least a subset of candidate dataset matches. Report agreement (percent agreement and Cohen's kappa where appropriate, with class proportions) and adjudication process. Maintain blind reviews to avoid confirmation bias.

**Measures:**
- Extraction: `valid_question_candidates / manually reviewed extracted candidates` (precision); missed-question rate on a small sampled subset of source documents, if fully hand annotated.
- Classification: per-class precision, recall, F1, confusion matrix (do not report accuracy alone on imbalanced classes).
- Requirement extraction: exact/partial agreement for indicators, location, time and population; `unknown` allowed.
- Matching: Precision@5, top-1 usable, percentage of cases with at least one reviewed usable candidate, proportion correctly abstained; compare baseline vs candidate improvement on same queries.
- Network: number of genuinely verified dataset–reuse-artifact edges, fraction of edges with an accessible locator, diversity of observed sources. No centrality or causal-impact claims without valid graph and sensible missing-data analysis.
- Policy usability: 2–3 case-owner/provider tasks: identify a need, inspect supporting evidence and recommend one concrete follow-up; ask for accuracy, clarity, perceived usefulness and feasibility.

**Interpretation guardrails:** an unknown match is not a data gap; a weak similarity is not evidence of reuse; an absent GitHub link is not evidence that nobody uses a dataset; high degree is not policy importance; content from the Tweede Kamer represents parliamentary attention rather than a statistically representative sample of public preferences.

### Acceptance gates
- **Gate A (source integrity):** each analyzed observation has a reachable canonical source URL or defensible archived record, source ID and retrieval timestamp; no silent failures.
- **Gate B (definition):** annotators can consistently distinguish data requests, policy questions, broad concerns and irrelevant text; report disagreement.
- **Gate C (reproducibility):** fresh clone + documented local install + 1 deterministic sample run completes without secrets or network dependency in tests.
- **Gate D (matching honesty):** each candidate is labeled inferred/unverified until reviewed; a no-match case is not falsely labeled missing data.
- **Gate E (network integrity):** type-checked nodes/edges; no `VERIFIED_USES` edge without inspected positive evidence; no metrics that imply impact from sample visibility.
- **Gate F (course readiness):** repository link and README, data management/consent compliance, annotated slides with honest results, source DOIs when available and AI statement.

## 7. Course-stage scope: what is actually feasible

### By Assignment 1 — Thursday 10 December 2026, 18:00 CET (verify in Brightspace/ANS)

**Minimum defensible proof of concept:**
1. Source register plus two authentic source types; automated one official source adapter and a second sample ingestion route.
2. At least 15–30 distinct candidate questions across several documents (aspirational, if source permits), with 10+ from independently sourced documents; label counts accurately.
3. Operational codebook with at least one completed dual-annotation exercise; a small CSV of extracted indicator/location/time requirements.
4. CKAN dataset metadata retrieval or clearly labeled cached official record samples; a working baseline candidate ranker with explained examples and failure cases.
5. A tiny type-safe network visualization showing **candidate** links; verified reuse only if actually observed and reviewed.
6. Runnable README, provenance manifest, screenshots, observed limitations. Existing prior pilot (5 questions from one document / 8 catalog records) may seed development but must not be presented as representative validation.
7. At least one actual consented stakeholder interview for the assignment (separate course requirement). Do not substitute someone else's survey's seven interviews.

**Stretch only if everything above works:** first GitHub exact-identifier reuse link, human-verified; one benchmark comparing lexical and simple semantic matcher; a local Streamlit demonstration.

**Deliberately exclude for Assignment 1:** national-scale continuous crawl, Reddit, automated claims of national data gaps, fully autonomous LLM agents, production hosting, sophisticated graph community algorithms without adequate records, individual user profiling, forced reuser login, daily scheduling.

### By Assignment 2 — January 2027

Expand to a source-diverse labeled benchmark, validated matching performance, a small verified reuse dataset if accessible, network analyses that answer BZK's chosen decision, at least three interviews including two outside the case-owner organization, realistic policy workflow, deployment/maintenance constraints and evidence-backed comparisons to at least two current existing products. Add error analysis, sensitivity and qualitative user testing before claims of performance.

## 8. Scientific and operational risks

| Risk | Consequence | Mitigation |
|---|---|---|
| Public parliamentary questions ≠ population demand | Wrong policy priorities | Treat as one observable source/stratum; never population weighting; compare against direct request channel |
| Poor metadata / missing spatial coverage | False high-ranked matches | Show field-specific fit, uncertainty and human review |
| Source changes / robots / terms / API errors | Non-repeatable pipeline | API-first, source register, tests, caching, rate control, fail visibly |
| PDF extraction quality / duplicate questions | Noise and inflated sample | Text quality checks, cluster IDs, representative document-level sampling |
| Wrong graph edge semantics | False claims of reuse/importance | Separate candidate, verified relevance, explicit reference and verified reuse edges |
| Data requests may contain personal data | Privacy/legal risk | Only public sanitized fields; minimal retention; no identities in graph |
| Network too sparse | Meaningless centrality/community results | Graph-versus-table benchmark; say when graph adds no value |
| LLM text generation/classification hallucination | Fake questions or data fields | Preserve exact evidence spans; require review; no generative question fabrication |
| Co-authored repo conflicts | Integration failures | Feature branches, reviews, pinned deps, deterministic tests |
| No consented interview or missing repository access | Rubric penalty | Schedule early; use approved form, restricted OneDrive, verify teacher repo access |

## 9. Product mockup: one convincing end-to-end story for the teacher

Dashboard need not be the scientific product: it can expose the rigorously obtained dataset/question relationships.

**Page 1 — Observed needs:** filters for source, date, topic, demand type, specificity. Clearly show `PARLIAMENTARY QUESTION` vs `DATA REQUEST`, count documents separately from extracted questions.

**Page 2 — Question detail:** original exact quotation; source URL; inferred variable/location/time; review state; top-ranked candidates with fit/missing fields; button to mark `usable`, `partial`, `unverified`, `rejected`.

**Page 3 — Evidence graph:** node groups Question → Requirement → Dataset → Publisher; separate optional verified reuse layer; legend distinguishes observed, inferred and reviewed links; graph nodes clickable to original URLs.

**Page 4 — BZK action queue:** `Improve metadata for dataset X`, `Ask provider about required geographic granularity`, `Investigate unresolved question`, `Request direct reuser feedback`. Every suggested action must link back to specific evidence and a known decision owner; do not claim to automatically publish datasets or measure societal value.

## 10. Decisions needing group/BZK confirmation

1. **Primary outcome:** Should BZK act on **demand detection**, **question-to-dataset discovery**, or **reuse visibility** first? One pilot cannot fully solve all three.
2. **Policy domain:** Prior air-quality pilot is available, but test with BZK whether air quality, housing or an HVD domain best aligns with real interest and metadata accessibility.
3. **Data requests:** Is public bulk/API access available? Can BZK supply anonymized request export? Do not reverse-engineer authenticated interfaces.
4. **Human validation:** Which staff/providers can label sample match suitability and inspect action recommendations?
5. **EPA133 fit:** Does the first-year network model qualify as intended with proposed data and method depth? Validate with teacher, not assume.
6. **Data governance:** What text can be stored/published in repository; what belongs in restricted OneDrive?
7. **Client action:** Who receives the output? In what existing BZK/KOOP/data provider process would they take a decision?

## 11. References most relevant to the build

**Primary official documentation:** [BZK case brief, uploaded]; [TU Delft Assignment 1 official rubric, uploaded]; [TU Delft EPA products lecture, uploaded]; [Tweede Kamer OData and entity model](https://opendata.tweedekamer.nl/documentatie/odata-api); [Tweede Kamer full text limitations](https://opendata.tweedekamer.nl/veelgestelde-vraag/de-inhoud-van-documenten-die-bij-de-data-horen-doorzoekbaar-met-de-apis); [data.overheid.nl CKAN search](https://data.overheid.nl/opvragen-van-dataset-informatie-de-api-van-dataoverheidnl); [data requests process](https://data.overheid.nl/ondersteuning/data-gebruiken/dataverzoeken); [GitHub search restrictions](https://docs.github.com/en/rest/search/search); [OpenAlex API](https://help.openalex.org/api/).

**University/scientific foundations (do not overclaim these papers describe our implementation):** Janssen, Charalabidis & Zuiderwijk (2012), *Benefits, Adoption Barriers and Myths of Open Data*, DOI [10.1080/10580530.2012.716740](https://doi.org/10.1080/10580530.2012.716740); Van Loenen et al. (2021), *Towards Value-Creating and Sustainable Open Data Ecosystems*, DOI [10.29379/jedem.v13i2.644](https://doi.org/10.29379/jedem.v13i2.644); Zuiderwijk & de Reuver (2021), OGD barriers, DOI [10.1108/TG-09-2020-0271](https://doi.org/10.1108/TG-09-2020-0271); Koesten et al. (2020), *Dataset Reuse: Toward Translating Principles to Practice*, DOI [10.1016/j.patter.2020.100136](https://doi.org/10.1016/j.patter.2020.100136); Shaharudin et al. (2024), intermediaries, DOI [10.1017/dap.2024.63](https://doi.org/10.1017/dap.2024.63). Cite with correct article content, not as authority for untested graph performance.

---
**End of development plan.** The accompanying Codex prompt translates it into staged engineering instructions.
