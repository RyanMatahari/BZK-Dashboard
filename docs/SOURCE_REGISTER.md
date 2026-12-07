# Source register and initial repository audit

Audit date: 2026-12-04 UTC. Specification: `MASTER_DEVELOPMENT_PLAN (4).md`.
Initial repository: PyCharm sample `main.py`, development plan, copied prompt;
no README, adapters, pilot datasets, tests or Git metadata found. `main.py` retained.
Python 3.12.10 exists at `.venv/Scripts/python.exe`; Python and Git are not on PATH.
No ancestor AGENTS.md found. Prior air-quality pilot mentioned in plan is absent.
Git was subsequently found at `C:/Program Files/Git/cmd/git.exe`; a local repository
and feature branch were initialized. Subsequently, the user requested a GitHub
repository: initially `RyanMatahari/bzk-open-data-intelligence`, subsequently renamed
by the owner to private `RyanMatahari/BZK-Dashboard`, now configured as origin.

Evidence labels: **DOCS** = official documentation read; **LIVE** = actual HTTP
response recorded; **UNVERIFIED** = not established. A successful HTTP status does
not establish permission, correctness of extracted text, or dataset suitability.

| Source / claim | Status / official reference | Operational decision |
|---|---|---|
| TK OData and paging, max default 250 | DOCS: https://opendata.tweedekamer.nl/documentatie/odata-api | Bounded Zaak discovery; follow continuation links, cap pages |
| v4 replaced by v5; GestartOp becomes Datum | DOCS: https://opendata.tweedekamer.nl/nieuws/nieuwe-versie-odata-api ; LIVE: both schemas/discovery respond | v0.2 defaults to v5 with documented /resource: ten PDFs succeeded, plus a fresh two-document check on 2026-12-07. The advertised function URL historically returned 404. See LIVE_SOURCE_TEST_V2.md; freshness is not assumed |
| Zaak relates to Document | DOCS: https://opendata.tweedekamer.nl/documentatie/zaak and https://opendata.tweedekamer.nl/documentatie/document | Fetch only linked written-question documents; never use subject as question wording |
| API does not search full document contents | DOCS: https://opendata.tweedekamer.nl/veelgestelde-vraag/de-inhoud-van-documenten-die-bij-de-data-horen-doorzoekbaar-met-de-apis | Download permitted official resources; extraction failure is a blocker |
| TK access/redistribution | DOCS: https://opendata.tweedekamer.nl/disclaimer ; exact licence for each resource UNVERIFIED | Keep full raw text local; publish only minimal nonpersonal fixtures after inspection; record notes |
| Public requests pre-exist project | DOCS: https://data.overheid.nl/ondersteuning/data-gebruiken/dataverzoeken | Explicit-demand source, self-selected users; never claim new request process |
| Requests machine-readable export | UNVERIFIED; documentation search did not verify one | No invented request API or working scraper claim |
| Requests HTML access | LIVE robots 200: https://data.overheid.nl/robots.txt ; /disclaimer 404; browser access reported robots block | Named AI agents excluded. No request-page scraping in this slice. Two tiny attributed manual excerpts from public search evidence are separate input; terms/licence review pending |
| Catalogue CKAN search | LIVE one 200 response: https://data.overheid.nl/data/api/3/action/package_search?q=luchtkwaliteit&rows=5 ; DOCS anchor: https://data.overheid.nl/opvragen-van-dataset-informatie-de-api-van-dataoverheidnl (browser unavailable) | Five actual records, result count 114; id/name/title/notes/tags/resources/publisher/organization/licence/metadata_modified inspected. No linked files checked. Policy inspection found /data/ exclusion, further live collection disabled; offline projection only |

Live TK policy/schema audit requests are reproducible via `scripts/probe_sources.py`;
data.overheid.nl is excluded from that script after the policy conflict. Status summary
is in `docs/LIVE_SOURCE_TEST.md`. Raw audit responses stay under ignored
`data/audit/`. Cached source snapshots include exact URL, UTC retrieval time and hash.
No authentication, mass crawling, social media, personal identities as graph features,
or reuse collection. Honour access denial without workaround. Academic assessment
does not resolve redistribution rights: university/group licence remains undecided.

Backlog (in order): contracts and offline storage; bounded TK adapter; manual request
input; span extraction and D/S heuristics; <=100 catalogue metadata records and TF-IDF;
typed exports; independent annotation/evaluation; local report and documented limits.
