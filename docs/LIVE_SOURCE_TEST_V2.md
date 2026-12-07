# Updated live-source checks: v0.2

Checked 2026-12-04 and freshly 2026-12-07 UTC. Successful responses demonstrate bounded access at those observation times, not ongoing freshness or dataset suitability. Raw payloads remain local/ignored. Sanitized request evidence: source_audit_events_v2.jsonl.

| Check | Recorded UTC time | Status | Cache replay | Exact URL |
|---|---|---|---|---|
| v5_resource_route | 2026-12-04T03:00:01.907519+00:00 | 200 | False | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/Document(9a62a26e-e9db-4f01-9563-285f0f4918c2)/resource> |
| v5_five_documents | 2026-12-04T03:14:43.652950+00:00 | 200 | False | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/$metadata> |
| v5_five_documents | 2026-12-04T03:14:45.225368+00:00 | 200 | False | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/Zaak?%24top=5&%24filter=Verwijderd+eq+false+and+Soort+eq+%27Schriftelijke+vragen%27+and+contains%28Onderwerp%2C%27luchtkwaliteit%27%29&%24orderby=Datum+desc&%24expand=Document&%24format=application%2Fjson%3Bodata.metadata%3Dfull> |
| v5_five_documents | 2026-12-04T03:14:47.156110+00:00 | 200 | False | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/Document(9a62a26e-e9db-4f01-9563-285f0f4918c2)/resource> |
| v5_five_documents | 2026-12-04T03:14:48.162761+00:00 | 200 | False | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/Document(b1b80a77-5142-43da-8f6c-2a2a5a99ddbe)/resource> |
| v5_five_documents | 2026-12-04T03:14:49.162995+00:00 | 200 | False | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/Document(971237e5-8df2-4412-bc87-3b1ad5c948b9)/resource> |
| v5_five_documents | 2026-12-04T03:14:50.150913+00:00 | 200 | False | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/Document(cc47e4c9-0d20-48ee-b3c0-af0aea95c6c2)/resource> |
| v5_five_documents | 2026-12-04T03:14:51.154518+00:00 | 200 | False | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/Document(4c5f773b-0664-4b5d-8642-7c38a3536545)/resource> |
| v5_ten_documents | 2026-12-04T03:14:43.652950+00:00 | 200 | True | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/$metadata> |
| v5_ten_documents | 2026-12-04T03:18:01.790060+00:00 | 200 | False | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/Zaak?%24top=10&%24filter=Verwijderd+eq+false+and+Soort+eq+%27Schriftelijke+vragen%27+and+contains%28Onderwerp%2C%27luchtkwaliteit%27%29&%24orderby=Datum+desc&%24expand=Document&%24format=application%2Fjson%3Bodata.metadata%3Dfull> |
| v5_ten_documents | 2026-12-04T03:14:47.156110+00:00 | 200 | True | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/Document(9a62a26e-e9db-4f01-9563-285f0f4918c2)/resource> |
| v5_ten_documents | 2026-12-04T03:14:48.162761+00:00 | 200 | True | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/Document(b1b80a77-5142-43da-8f6c-2a2a5a99ddbe)/resource> |
| v5_ten_documents | 2026-12-04T03:14:49.162995+00:00 | 200 | True | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/Document(971237e5-8df2-4412-bc87-3b1ad5c948b9)/resource> |
| v5_ten_documents | 2026-12-04T03:14:50.150913+00:00 | 200 | True | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/Document(cc47e4c9-0d20-48ee-b3c0-af0aea95c6c2)/resource> |
| v5_ten_documents | 2026-12-04T03:14:51.154518+00:00 | 200 | True | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/Document(4c5f773b-0664-4b5d-8642-7c38a3536545)/resource> |
| v5_ten_documents | 2026-12-04T03:18:05.462449+00:00 | 200 | False | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/Document(94ab83fb-5628-45c4-98bc-dd50e7fff8ef)/resource> |
| v5_ten_documents | 2026-12-04T03:18:06.471720+00:00 | 200 | False | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/Document(61ea7084-a736-4538-bff0-379f81b7ae99)/resource> |
| v5_ten_documents | 2026-12-04T03:18:07.465768+00:00 | 200 | False | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/Document(a78d4435-3516-4296-9e0b-1be81b9e78c8)/resource> |
| v5_ten_documents | 2026-12-04T03:18:08.477632+00:00 | 200 | False | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/Document(dcb663d0-72a3-496b-84ea-66f56078f6be)/resource> |
| v5_ten_documents | 2026-12-04T03:18:09.487293+00:00 | 200 | False | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/Document(e92960d6-ccc5-4e03-bbdd-fe4aa642e7fe)/resource> |
| v5_fresh_20261207 | 2026-12-07T05:28:31.935746+00:00 | 200 | False | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/$metadata> |
| v5_fresh_20261207 | 2026-12-07T05:28:33.822936+00:00 | 200 | False | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/Zaak?%24top=2&%24filter=Verwijderd+eq+false+and+Soort+eq+%27Schriftelijke+vragen%27+and+contains%28Onderwerp%2C%27luchtkwaliteit%27%29&%24orderby=Datum+desc&%24expand=Document&%24format=application%2Fjson%3Bodata.metadata%3Dfull> |
| v5_fresh_20261207 | 2026-12-07T05:28:35.207757+00:00 | 200 | False | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/Document(9a62a26e-e9db-4f01-9563-285f0f4918c2)/resource> |
| v5_fresh_20261207 | 2026-12-07T05:28:36.210412+00:00 | 200 | False | <https://gegevensmagazijn.tweedekamer.nl/OData/v5/Document(b1b80a77-5142-43da-8f6c-2a2a5a99ddbe)/resource> |

## Findings

- LIVE TESTED: documented v5 `/Document(GUID)/resource` returned a PDF and pypdf extracted it successfully. The prior advertised `TK.DA.GGM.OData.Resource()` function URL returned 404; that historical failure did not establish that v5 document downloads were unavailable.
- LIVE TESTED: the upgraded adapter obtained ten distinct linked written-question documents with zero failures in its bounded ten-case batch. Previously cached responses are explicitly marked above; not every replay was a new network request.
- FRESH LIVE TESTED on 2026-12-07: `ingest --limit 2 --refresh` obtained metadata, discovery and two PDF resources with zero failures. Prior cache bodies/observation metadata were retained. Source document dates are not capture times and do not establish current source completeness.
- NO FURTHER data.overheid.nl fetches: its live catalogue adapter remains policy-blocked. Local attribution-preserving imports are implemented and offline tested; the demonstration still uses five previously captured catalogue projections.
- Requests remain manual, attributed fields. No documented request API/export was verified and no HTML scraper is claimed.
- UNTESTED RESEARCH CLAIMS: independent classifier/retrieval accuracy, resource fitness beyond inspected metadata, representative population demand, verified reuse and policy impact. Human decisions exercised in regression tests are explicitly synthetic.

## Reproduce the supported route

```powershell
.\.venv\Scripts\python.exe -m bzk_ogd.cli ingest --source tweedekamer --odata-version v5 --topic luchtkwaliteit --limit 5 --output data/new_v5_batch
# Use --refresh for a new observation; no refresh means exact cache replay is permitted.
```

Official route documentation: https://opendata.tweedekamer.nl/documentatie/odata-api ; migration guidance: https://opendata.tweedekamer.nl/nieuws/nieuwe-versie-odata-api .
