# Live-source test report

Actual HTTP observations on 2026-12-04 UTC. Raw payloads are local/ignored; sanitized request evidence is in `source_audit_events.jsonl`. These are feasibility checks, not empirical relevance metrics.

| Test group | UTC request/capture time | Status | Exact URL |
|---|---|---|---|
| initial_audit | 2026-12-04T02:16:38.655443+00:00 | 200 | <https://gegevensmagazijn.tweedekamer.nl/OData/v4/2.0/$metadata> |
| initial_audit | 2026-12-04T02:16:41.937485+00:00 | 200 | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/$metadata> |
| initial_audit | 2026-12-04T02:16:44.624181+00:00 | 200 | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/Zaak?$top=1&$filter=Soort%20eq%20%27Schriftelijke%20vragen%27&$expand=Document> |
| initial_audit | 2026-12-04T02:16:47.102548+00:00 | 500 | <https://gegevensmagazijn.tweedekamer.nl/robots.txt> |
| initial_audit | 2026-12-04T02:16:49.433380+00:00 | 200 | <https://data.overheid.nl/robots.txt> |
| initial_audit | 2026-12-04T02:16:54.043528+00:00 | 404 | <https://data.overheid.nl/disclaimer> |
| initial_audit | 2026-12-04T02:16:56.631036+00:00 | 200 | <https://data.overheid.nl/data/api/3/action/package_search?q=luchtkwaliteit&rows=5> |
| v4_collect | 2026-12-04T02:22:12.173284+00:00 | 200 | <https://gegevensmagazijn.tweedekamer.nl/OData/v4/2.0/$metadata> |
| v4_collect | 2026-12-04T02:22:13.760967+00:00 | 200 | <https://gegevensmagazijn.tweedekamer.nl/OData/v4/2.0/Zaak?%24top=5&%24filter=Verwijderd+eq+false+and+Soort+eq+%27Schriftelijke+vragen%27+and+contains%28Onderwerp%2C%27luchtkwaliteit%27%29&%24orderby=GestartOp+desc&%24expand=Document&%24format=application%2Fjson%3Bodata.metadata%3Dfull> |
| v4_collect | 2026-12-04T02:22:15.275630+00:00 | 200 | <https://gegevensmagazijn.tweedekamer.nl/OData/v4/2.0/Document(9a62a26e-e9db-4f01-9563-285f0f4918c2)/TK.DA.GGM.OData.Resource()> |
| v4_collect | 2026-12-04T02:22:16.289061+00:00 | 200 | <https://gegevensmagazijn.tweedekamer.nl/OData/v4/2.0/Document(b1b80a77-5142-43da-8f6c-2a2a5a99ddbe)/TK.DA.GGM.OData.Resource()> |
| v4_collect | 2026-12-04T02:22:17.292047+00:00 | 200 | <https://gegevensmagazijn.tweedekamer.nl/OData/v4/2.0/Document(971237e5-8df2-4412-bc87-3b1ad5c948b9)/TK.DA.GGM.OData.Resource()> |
| v4_collect | 2026-12-04T02:22:18.291614+00:00 | 200 | <https://gegevensmagazijn.tweedekamer.nl/OData/v4/2.0/Document(cc47e4c9-0d20-48ee-b3c0-af0aea95c6c2)/TK.DA.GGM.OData.Resource()> |
| v4_collect | 2026-12-04T02:22:19.295157+00:00 | 200 | <https://gegevensmagazijn.tweedekamer.nl/OData/v4/2.0/Document(4c5f773b-0664-4b5d-8642-7c38a3536545)/TK.DA.GGM.OData.Resource()> |
| v5_collect | 2026-12-04T02:30:13.364699+00:00 | 200 | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/$metadata> |
| v5_collect | 2026-12-04T02:30:15.375388+00:00 | 200 | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/Zaak?%24top=1&%24filter=Verwijderd+eq+false+and+Soort+eq+%27Schriftelijke+vragen%27+and+contains%28Onderwerp%2C%27luchtkwaliteit%27%29&%24orderby=Datum+desc&%24expand=Document&%24format=application%2Fjson%3Bodata.metadata%3Dfull> |
| v5_collect | 2026-12-04T02:30:16.385597+00:00 | 404 | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/Document(9a62a26e-e9db-4f01-9563-285f0f4918c2)/TK.DA.GGM.OData.Resource()> |

## Outcomes and limits

- **LIVE TESTED:** v4 and v5 metadata responses expose actual property names. v4 `Zaak.GestartOp`, v5 `Zaak.Datum`; both relate to Document. v4 written-question discovery used nondeleted records, title/subject topic filtering (not full-text search), limit 5, date ordering and expanded Document references.
- **LIVE TESTED:** five v4 linked written-question resources returned 200 PDF. pypdf 6.4.1 extracted nonempty text. Per-resource bytes, text hashes and retrieval times are retained locally and minimal excerpt fixtures carry provenance. No answer documents were analysed as questions.
- **LIVE FAILED:** v5 metadata and discovery returned 200, but its advertised resource operation returned 404 for the tested document. No v5 question text was fabricated and no alternative route was silently substituted. v4 remains the working default; migration is unresolved.
- **LIVE TESTED ONCE:** requested CKAN `q=luchtkwaliteit&rows=5`; 200, success=true, result.count=114, five results. Fields included id/name/title/notes/tags/resources, publisher/organization, licence and metadata_modified. Coverage was absent in sampled fields; modification date is not observation coverage. The raw payload contains contact metadata and stays ignored.
- **POLICY BLOCK:** data.overheid.nl robots returned 200, with /data/ and named-AI-agent exclusions, plus a crawl delay. The probe requested catalogue metadata before inspecting the downloaded policy: a sequencing error, now corrected by disabling further collection. `/disclaimer` returned 404, so complete terms remain unverified. This is not a permitted working HTML scraper, nor a claim of approved API access.
- **LIVE FAILED:** TK robots endpoint returned 500; this does not authorize HTML crawling. Only documented API operations were used.
- **MANUAL INPUT:** two exact short public request-field excerpts were transcribed from search evidence, with requested date/ID. No direct request page was downloaded; dates/wording and redistribution conditions require team review. A documented request export API was not verified.
- **OFFLINE TESTED:** mocked 429/backoff, timeouts, OData errors, continuation limits/loops, deletion/missing references, schema/parser errors, cache replay/miss and policy failure. Live error handling under every possible server condition is untested.
- **UNTESTED:** live continuation beyond this sample, date-bounded query, resource accessibility/fitness, live 100?300-record collection, independent annotation, held-out performance and verified reuse. Live queries have no claim to population coverage or current completeness.

## Authentic example URLs

1. https://gegevensmagazijn.tweedekamer.nl/OData/v4/2.0/Document(971237e5-8df2-4412-bc87-3b1ad5c948b9)/TK.DA.GGM.OData.Resource() ? downloaded 200, written questions about air-quality measurement.
2. https://data.overheid.nl/community/datarequest/luchtkwaliteit ? manual request 2018-1672, dated 2018-09-25 in public evidence.
3. https://data.overheid.nl/community/datarequest/luchtkwaliteit_2 ? manual request 4332, dated 2023-09-11 in public evidence.

Exact source/date, extraction notes and hashes are in fixtures; no guarantee these URLs or service behaviour remain unchanged after this audit. Official migration notice: https://opendata.tweedekamer.nl/nieuws/nieuwe-versie-odata-api .
