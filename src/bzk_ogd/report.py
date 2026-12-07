"""Escaped local review report: all questions, constraints, review evidence and exports."""
from __future__ import annotations
import json
from collections import Counter
from html import escape
from pathlib import Path
from urllib.parse import urlparse
from .models import Demand
from .storage import atomic_write


def link(url: str, label: str) -> str:
    if urlparse(url).scheme not in ('https', 'http'):
        return escape(label)
    return f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">{escape(label)}</a>'


def render_report(path: Path, *, documents, questions, requirements, datasets, matches, failures,
                  mode: str, run_timestamp: str, reviews=None) -> None:
    reviews = reviews or []
    ds = {d.dataset_id: d for d in datasets}
    docs = {d.document_id: d for d in documents}
    match_reviews = {(d.payload['requirement_id'], d.payload['dataset_id']): d for d in reviews if d.entity_type == 'match'}
    counts = Counter(q.demand_class.value for q in questions)
    rows = []
    for source in sorted({d.source_name for d in documents}):
        selected = [d for d in documents if d.source_name == source]
        identifiers = {d.document_id for d in selected}
        rows.append(f'<tr><td>{escape(source)}</td><td>{len(identifiers)}</td><td>{len({d.source_cluster_id for d in selected})}</td><td>{sum(q.document_id in identifiers for q in questions)}</td></tr>')
    blocks = []
    for q in questions:
        document = docs[q.document_id]
        requirement_blocks = []
        for req in [r for r in requirements if r.question_id == q.question_id]:
            candidates = []
            automatic = [m for m in matches if m.requirement_id == req.requirement_id]
            pairs = [(m.dataset_id, m) for m in automatic]
            pairs += [(dataset_id, None) for (req_id, dataset_id), review in match_reviews.items()
                      if req_id == req.requirement_id and dataset_id not in {m.dataset_id for m in automatic}]
            for dataset_id, match in pairs:
                dataset = ds[dataset_id]
                review = match_reviews.get((req.requirement_id, dataset_id))
                status = review.payload['judgment'] if review else 'HUMAN_REVIEW_REQUIRED'
                review_text = (f'<p>Human judgment: <strong>{escape(status)}</strong>; reviewer {escape(review.reviewer)}; '
                               f'{escape(str(review.reviewed_at_utc))}. {escape(review.notes)} '
                               f'{link(review.evidence_url or "", "Review evidence")} {escape(review.evidence_locator or "")}</p>') if review else '<p>Unreviewed lexical candidate.</p>'
                fits = '<br>'.join(f'<strong>{escape(k)}</strong>: {escape(v)}' for k, v in match.constraint_fit.items()) if match else 'Manual selection; no baseline rank/score; excluded from baseline Precision@5.'
                why = (escape(', '.join(match.shared_terms)) + '<details><summary>Field evidence</summary><pre>' +
                       escape(json.dumps(match.constraint_evidence, indent=2, ensure_ascii=False)) + '</pre></details>') if match else 'Human supplied relationship'
                resources = ' '.join(link(url, f'Resource {i + 1}') for i, url in enumerate(dataset.resource_urls))
                rank = str(match.rank) if match else 'manual'
                score = f'{match.raw_score:.4f}' if match else 'n/a'
                candidates.append(f'<tr><td>{rank}</td><td>{link(dataset.catalogue_url, dataset.title)}<br>{resources}{review_text}</td><td>{score}<br>{why}</td><td>{fits}</td></tr>')
            req_json = json.dumps(req.model_dump(mode='json'), indent=2, ensure_ascii=False)
            table = ('<table><tr><th>Rank</th><th>Dataset and human review</th><th>Lexical explanation</th><th>Metadata fit (unreviewed unless evidence assessed)</th></tr>' + ''.join(candidates) + '</table>') if candidates else '<p><strong>UNRESOLVED_IN_CATALOG</strong>: no candidate at the selected threshold within this snapshot. Government data availability is unknown.</p>'
            requirement_blocks.append(f'<h3>{escape(req.indicator or "Unknown indicator")} — {escape(req.statistic or "statistic unknown")}</h3><details><summary>Requirement, missing slots and exact inference evidence</summary><pre>{escape(req_json)}</pre></details>{table}')
        if not requirement_blocks:
            route = 'Thematic review only' if q.demand_class == Demand.D1 else 'No admitted requirement; inspect classification/specificity before adding data requirements'
            requirement_blocks.append(f'<p>{route}.</p>')
        form_context = '<pre>' + escape(json.dumps(document.source_fields, indent=2, ensure_ascii=False)) + '</pre>' if document.source_fields else ''
        blocks.append(f'<details class="question"><summary>{escape(q.demand_class.value[:2])} / {escape(q.specificity_class.value[:2])} — {escape(q.text_original[:140])}</summary>'
                      f'<blockquote>{escape(q.text_original)}</blockquote><p>Interpretation: {escape(q.interpretation_origin)}; domain: {escape(q.domain)}; '
                      f'{link(document.content_url, "Source content")}; published {escape(document.published_at)}; retrieved {escape(str(document.retrieved_at_utc))}. '
                      f'Cluster: {escape(q.source_cluster_id)}; Unicode span [{q.span_start}:{q.span_end}].</p>'
                      f'<p>Rules/interpretation notes: {escape("; ".join(q.rule_reasons))}</p>{form_context}{"".join(requirement_blocks)}</details>')
    errors = ''.join(f'<li>{escape(f.code)}: {escape(f.detail)} — {link(f.url, "source")}</li>' for f in failures)
    provenance = ''.join(f'<li>{link(d.canonical_url, d.external_id)} — {escape(d.acquisition)}; captured {escape(str(d.retrieved_at_utc))}; text SHA-256 {escape(d.raw_text_sha256)}; {escape(d.extraction_notes)}</li>' for d in documents)
    provenance += ''.join(f'<li>{link(url, "Catalogue metadata snapshot")} — captured {escape(timestamp)}</li>' for url, timestamp in sorted({(d.metadata_url, str(d.retrieved_at_utc)) for d in datasets}))
    supported = sum(d.entity_type == 'match' and d.payload.get('judgment') == 'usable' for d in reviews)
    export_names = ('questions.csv', 'requirements.csv', 'datasets.csv', 'matches.csv', 'resolutions.csv', 'requirement_outcomes.csv', 'nodes.jsonl', 'edges.jsonl', 'reviewed_edges.jsonl', 'reviews.jsonl', 'run.json')
    exports = ' | '.join(f'<a href="{name}">{name}</a>' for name in export_names)
    annotations = ' | '.join(f'<a href="annotation_{kind}_rater_{rater}.csv">{kind} rater {rater}</a>' for kind in ('questions', 'requirements', 'matches') for rater in ('A', 'B'))
    html = f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>BZK local evidence review</title>
<style>body{{font:15px/1.5 system-ui;max-width:1250px;margin:2rem auto;padding:0 1rem;color:#152d3b}}table{{border-collapse:collapse;width:100%;margin:1rem 0}}td,th{{border:1px solid #b8c7ce;padding:.6rem;text-align:left;vertical-align:top}}blockquote{{white-space:pre-wrap;border-left:4px solid #18786e;padding:1rem;background:#f1f7f6}}pre{{white-space:pre-wrap;overflow-wrap:anywhere}}details.question{{border:1px solid #ccd6dc;padding:1rem;margin:1rem 0}}summary{{cursor:pointer;font-weight:600}}input{{padding:.7rem;width:min(90%,700px)}}.notice{{background:#fff7dc;padding:1rem}}a{{color:#075b91}}@media print{{details{{display:block}}}}</style>
<h1>Societal information needs — local evidence review</h1><p>{escape(mode)}. Reproducibility timestamp: {escape(run_timestamp)} (document capture cutoff, not execution time).</p>
<div class="notice">{len(reviews)} imported human decisions; {supported} human-assessed usable links. Independent held-out performance is not established by this report. Lexical scores are not probabilities. No verified reuse is claimed.</div>
<table><tr><th>Source type</th><th>Distinct documents/excerpts</th><th>Source clusters</th><th>Passages</th></tr>{''.join(rows)}</table>
<p>{len(questions)} passages, {len(requirements)} requirements, {len(datasets)} catalogue records, {len(matches)} lexical candidates. {escape(json.dumps(counts))}. Several subquestions do not represent several independent people's demand.</p>
<p>Exports: {exports}</p><p>Annotation sheets (existing work survives reruns): {annotations}</p>
<label for="search">Filter passages and evidence</label><br><input id="search" type="search" placeholder="Search question, requirement, dataset, or review status">
<button id="expand" type="button">Expand visible passages</button>{''.join(blocks)}
<h2>Collection failures and limitations</h2><ul>{errors or '<li>No failure record supplied for this local run.</li>'}</ul>
<p>Topic selection and the finite rule vocabulary affect coverage. Parliamentary questions and portal users are self-selected signals, not a population survey. Requirement fields remain inferences. Metadata fit does not establish actual resource contents, measurement quality, join compatibility or causality. D1 is thematic review. An unresolved catalogue search cannot establish a national data gap. Independently verified reuse collection remains a separate task.</p>
<p>Live data.overheid.nl collection remains disabled pending access-policy clarification. Manually supplied exports and request fields must retain attribution and permission notes. Human corrections create derivative runs; parent predictions and source text remain preserved.</p>
<h2>Source provenance</h2><ul>{provenance}</ul>
<script>const input=document.getElementById('search');input.addEventListener('input',()=>{{const term=input.value.toLocaleLowerCase();document.querySelectorAll('.question').forEach(q=>q.hidden=!q.textContent.toLocaleLowerCase().includes(term));}});document.getElementById('expand').addEventListener('click',()=>document.querySelectorAll('.question').forEach(q=>{{if(!q.hidden)q.open=true;}}));</script></html>'''
    atomic_write(path, html.encode('utf-8'))
