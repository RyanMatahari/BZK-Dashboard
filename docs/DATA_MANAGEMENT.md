# Local evidence handling

Implemented: `.gitignore` excludes `.env`, virtual environments, IDE configuration,
raw/cache/live data, outputs and local labels. Full parliamentary headers can contain
names; retain those only locally with the raw text, never as graph features. Public
request fixtures contain only the selected data-field passage, record ID, dates and
source provenance. No requester names, profiles, contact fields or private content
are collected. Catalogue projection excludes emails, maintainer names and user IDs.

Minimal fixture excerpts and metadata projections were inspected for personal/contact
content. Their source URLs, timestamps, original resource/full-text hashes and excerpt
locators remain in the fixture. Original catalogue-record hash uses canonical sorted
JSON, not the HTTP byte stream; audit request hash covers HTTP response bytes. A
separate projection hash protects the retained sanitized metadata. Full raw audit and
API responses stay ignored, since even public metadata may contain contact fields.

Operational collection does not imply permission for redistribution. TK source-specific
licence is unverified; minimal attributed academic excerpts are kept separate from
full raw texts. Manual request excerpts carry no asserted open licence. Each dataset
retains its own reported licence, which is metadata, not a legal suitability decision.
Confirm repository/source-text publication and retention with the university/team
before external release. No repository/code licence has been selected automatically.

Observed access conflict: data.overheid.nl robots.txt excluded `/data/` and named AI
agents. Initial catalogue metadata was captured before those exclusions were inspected;
this was a sequencing error in the feasibility probe. No further requests to that
host are made by the implemented live adapter or revised audit script. Ask the portal
provider about approved API access/export; do not rotate user agents, mirror, proxy
or guess authenticated endpoints. Request input remains an explicitly manual route.

Retries, caching and response-size/page limits control API load. No authentication,
secret, login, CAPTCHA, bulk crawl or social platform is involved. Automatic requests
are restricted to documented HTTPS source hosts; cross-origin continuations and
redirects fail visibly. A robots 500 on TK is recorded rather than treated as HTML
crawl permission; this implementation uses the documented public API only.

Local retention default: keep the small reproducibility snapshots until Assignment 1
review; the team must set a later retention/deletion policy. Avoid uploading full raw
files/annotation notes to Git. Generated reports are local research artefacts, not
public hosting. Review text and access policy before sharing any export externally.
