"""A small escaped local report, with document counts and explicit review limits."""
from __future__ import annotations

import json
from collections import Counter
from html import escape
from pathlib import Path

from .models import Demand


def render_report(path: Path, *, documents, questions, requirements, datasets, matches, failures,
                  mode: str, run_timestamp: str) -> None:
    ds = {d.dataset_id: d for d in datasets}
    rs = {r.requirement_id: r for r in requirements}
    qs = {q.question_id: q for q in questions}
    docs = {d.document_id: d for d in documents}
    rows = []
    for source in sorted({d.source_name for d in documents}):
        selected = [d for d in documents if d.source_name == source]
        rows.append(f"<tr><td>{escape(source)}</td><td>{len({d.document_id for d in selected})}</td>"
                    f"<td>{len({d.source_cluster_id for d in selected})}</td><td>{sum(q.document_id in {d.document_id for d in selected} for q in questions)}</td></tr>")
    counts = Counter(q.demand_class.value for q in questions)
    admitted = [q for q in questions if q.demand_class in (Demand.D2, Demand.D3)]
    representative = next((m for m in matches if qs[rs[m.requirement_id].question_id].demand_class == Demand.D2), next(iter(matches), None))
    example = "<p>No matched requirement. Inspect failure records and unresolved requirements.</p>"
    if representative:
        requirement = rs[representative.requirement_id]
        question = qs[requirement.question_id]
        document = docs[question.document_id]
        examples = [m for m in matches if m.requirement_id == requirement.requirement_id]
        candidates = "".join(f"<tr><td>{m.rank}</td><td><a href='{escape(ds[m.dataset_id].catalogue_url, quote=True)}'>{escape(ds[m.dataset_id].title)}</a></td>"
                             f"<td>{m.raw_score:.4f}</td><td>{escape(', '.join(m.shared_terms))}</td><td>All constraint fits UNKNOWN; human review required</td></tr>" for m in examples)
        example = f"<blockquote>{escape(question.text_original)}</blockquote><p>{question.demand_class.value}; {question.specificity_class.value}. " + \
                  f"<a href='{escape(document.content_url, quote=True)}'>Exact source</a>; published {escape(document.published_at)}; retrieved {escape(str(document.retrieved_at_utc))}; " + \
                  f"cluster {escape(document.source_cluster_id)}; locator [{question.span_start}:{question.span_end}].</p>" + \
                  f"<p>Inferred requirement (unreviewed): {escape(json.dumps(requirement.model_dump(mode='json'), ensure_ascii=False))}</p>" + \
                  "<table><tr><th>Rank</th><th>Dataset candidate</th><th>TF-IDF cosine</th><th>Shared terms</th><th>Fit</th></tr>" + candidates + "</table>"
    ambiguous = next((q for q in questions if q.demand_class in (Demand.D1, Demand.D0)), None)
    failure_text = "<p>" + (escape(ambiguous.text_original) + " — " + ambiguous.demand_class.value + "; possible rule error; inspect manually." if ambiguous else "No automatic negative example in this sample; see synthetic failure cases in annotation guidelines.") + "</p>"
    failure_text += "".join(f"<p>{escape(f.code)}: {escape(f.detail)} (<a href='{escape(f.url, quote=True)}'>source</a>)</p>" for f in failures)
    links = "".join(f"<li><a href='{escape(d.canonical_url, quote=True)}'>{escape(d.external_id)}</a>: {escape(d.acquisition)}; retrieved {escape(str(d.retrieved_at_utc))}</li>" for d in documents)
    catalogue_sources = "".join(f"<li><a href='{escape(url, quote=True)}'>Catalogue metadata snapshot</a>; retrieved {escape(timestamp)}</li>" for url, timestamp in sorted({(d.metadata_url, str(d.retrieved_at_utc)) for d in datasets}))
    html = f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>BZK research demonstrator</title>
<style>body{{font:15px/1.5 system-ui;max-width:1100px;margin:2rem auto;padding:0 1rem}}table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #ccc;padding:.4rem;text-align:left}}blockquote{{border-left:3px solid #576;padding:1rem}}p{{overflow-wrap:anywhere}}</style>
<h1>Societal information needs — research proof of concept</h1>
<p><strong>{escape(mode)}</strong>. Reproducibility timestamp (latest document capture, not wall-clock execution): {escape(run_timestamp)}. Topic: tentative luchtkwaliteit pilot. No independent human validation completed.</p>
<table><tr><th>Source</th><th>Distinct documents/excerpts</th><th>Source clusters</th><th>Extracted passages/subquestions</th></tr>{''.join(rows)}</table>
<p>{len(admitted)} D2/D3 candidates; {len(requirements)} inferred requirements; {len(datasets)} catalogue records; {len(matches)} candidate links. Demand counts: {escape(json.dumps(counts))}. Subquestions are not independent people's demand.</p>
<h2>One traceable example and top candidates</h2>{example}
<h2>Ambiguous/failure example</h2>{failure_text}
<h2>Pending human review and limitations</h2><p>Rule labels and requirement slots need two independent raters. Scores measure lexical similarity; geography, time, units, population, resource availability and fitness remain unverified. D1 goes to thematic review. No match means UNRESOLVED_IN_CATALOG. There are zero verified reuse edges. Source selection reflects parliamentary agendas and self-selected portal users, not population prevalence. Catalogue search is topic-bounded; no national gap conclusion is possible. Fixture excerpts omit other questions; PDF extraction needs visual inspection.</p>
<p>data.overheid.nl live catalogue collection is disabled after a robots-policy conflict. Metadata may be a previously captured audit snapshot. Manual request excerpts are not a scraper. Check docs/SOURCE_REGISTER.md and docs/LIVE_SOURCE_TEST.md for scope and access notes.</p>
<h2>Source references</h2><ul>{links}{catalogue_sources}</ul></html>"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
