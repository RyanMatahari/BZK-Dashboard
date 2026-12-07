"""Lexical retrieval with separate, evidence-labelled metadata constraints."""
from __future__ import annotations
import json
import re
from datetime import date
from html import unescape
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel
from .models import Dataset, Match, Requirement, Resolution

STOP_WORDS = 'de het een en van voor in op met te is zijn aan dat die dit om als bij tot wordt door of u uw deze welke wat hoe kunt kan ook er naar niet wel dan over ze'.split()
ALIASES = {'no2': ('stikstofdioxide', 'no₂'), 'pm10': ('pm 10',), 'pm2.5': ('pm 2.5', 'pm2,5', 'pm 2,5'),
           'co2': ('co₂', 'koolstofdioxide'), 'o3': ('ozon', 'o₃'),
           'meetstation': ('meetstations',), 'luchtkwaliteit': ('luchtkwaliteitsindex',)}


def clean(text: str) -> str:
    text = re.sub(r'<[^>]*>', ' ', unescape(text)).casefold()
    for canonical, aliases in ALIASES.items():
        for alias in aliases:
            text = re.sub(r'(?<!\w)' + re.escape(alias) + r'(?!\w)', canonical, text)
    return text


def coverage_labels(value: str | None) -> list[str]:
    if not value:
        return []
    try:
        raw = json.loads(value)
    except (ValueError, TypeError):
        raw = value
    if isinstance(raw, str):
        # Geometry/URI codes alone do not establish a human-readable geographic scope.
        if raw.startswith(('http:', 'https:', '{')):
            return []
        return [s.strip().casefold() for s in re.split(r';|\|', raw) if s.strip()]
    if isinstance(raw, list):
        return [label for item in raw for label in coverage_labels(json.dumps(item))]
    if isinstance(raw, dict):
        return [label for key in ('name', 'label', 'prefLabel', 'geography') if key in raw
                for label in coverage_labels(json.dumps(raw[key]))]
    return []


def interval(value: str | None, upper: bool = False) -> date | None:
    if not value:
        return None
    text = str(value).strip()[:10]
    try:
        if re.fullmatch(r'\d{4}', text):
            return date(int(text), 12 if upper else 1, 31 if upper else 1)
        return date.fromisoformat(text)
    except ValueError:
        return None


def temporal_intervals(value: str | None) -> list[tuple[date | None, date | None]]:
    if not value:
        return []
    try:
        raw = json.loads(value)
    except ValueError:
        raw = value
    if isinstance(raw, list):
        return [bounds for item in raw for bounds in temporal_intervals(json.dumps(item))]
    if isinstance(raw, dict):
        start = next((raw[k] for k in ('start', 'start_date', 'startDate', 'begin', 'temporal_start') if raw.get(k)), None)
        end = next((raw[k] for k in ('end', 'end_date', 'endDate', 'until', 'temporal_end') if raw.get(k)), None)
        return [(interval(start), interval(end, True))] if start or end else []
    if isinstance(raw, str):
        pieces = re.findall(r'\b\d{4}-\d{2}-\d{2}\b|\b(?:19|20)\d{2}\b', raw)
        if len(pieces) == 2:
            return [(interval(pieces[0]), interval(pieces[1], True))]
        if len(pieces) == 1:
            return [(interval(pieces[0]), interval(pieces[0], True))]
    return []


def assess_constraints(req: Requirement, dataset: Dataset) -> tuple[dict[str, str], dict[str, str]]:
    fit = {key: 'UNKNOWN: independent suitability review required' for key in
           ('variable', 'geography', 'time', 'population', 'units', 'granularity', 'accessibility', 'licence_fit', 'statistic')}
    evidence = {}
    text = clean(' '.join([dataset.title, dataset.description, ' '.join(dataset.tags)]))
    if req.indicator and clean(req.indicator) in text:
        evidence['variable_hint'] = 'Literal/synonym mention in title/description/tags; does not establish a measurement column'
    if req.units and clean(req.units) in text:
        evidence['units_hint'] = 'Unit string mentioned; field semantics require review'
    labels = coverage_labels(dataset.spatial)
    requested = [s.strip().casefold() for s in (req.geography or '').split(';') if s.strip()]
    normalize = lambda s: 'nederland' if s in ('netherlands', 'nederland', 'nl', 'nld') else s
    labels = [normalize(s) for s in labels]
    requested = [normalize(s) for s in requested]
    if labels and requested:
        if set(requested) <= set(labels):
            fit['geography'] = 'METADATA_MATCH: declared scope matches requested labels; unreviewed'
        elif 'nederland' in labels and all(place not in ('italië', 'europa') for place in requested):
            # Scope labels are extracted from the project's finite Dutch place vocabulary.
            from .extraction import PLACES
            dutch = {p.casefold() for p in PLACES} - {'italië', 'europa'}
            fit['geography'] = ('METADATA_COVERS: declared national scope contains recognized Dutch places; unreviewed'
                                if set(requested) <= dutch else 'UNKNOWN: geographic containment unestablished')
        elif 'nederland' in requested:
            fit['geography'] = 'METADATA_PARTIAL: only narrower geographic labels declared; national completeness unestablished'
        else:
            fit['geography'] = 'METADATA_CONFLICT: declared geographic labels differ; verify boundaries manually'
        evidence['geography'] = 'dataset.spatial=' + str(dataset.spatial) + '; requirement.geography=' + str(req.geography)
    requested_start = interval(req.time_start)
    requested_end = interval(req.time_end or req.time_start, True)
    periods = temporal_intervals(dataset.temporal)
    if periods and requested_start and requested_end:
        if any(a and b and a <= requested_start and b >= requested_end for a, b in periods):
            fit['time'] = 'METADATA_COVERS: declared interval covers requested period; unreviewed'
        elif all((b and b < requested_start) or (a and a > requested_end) for a, b in periods):
            fit['time'] = 'METADATA_CONFLICT: declared periods do not overlap requested period'
        else:
            fit['time'] = 'METADATA_PARTIAL_OR_UNKNOWN: full requested temporal coverage unestablished'
        evidence['time'] = 'dataset.temporal=' + str(dataset.temporal) + '; requested=' + str(req.time_start) + '/' + str(req.time_end)
    evidence['accessibility'] = 'Resource URLs are metadata only; no download claim is made'
    evidence['licence_fit'] = 'Reported licence: ' + str(dataset.licence or 'unknown') + '; suitability not assessed automatically'
    return fit, evidence


def retrieve(requirements: list[Requirement], datasets: list[Dataset], top_k: int = 5,
             *, min_score: float = 0.03) -> tuple[list[Match], list[Resolution]]:
    if not 1 <= top_k <= 5 or not 0 <= min_score <= 1:
        raise ValueError('top_k must be 1..5 and min_score must be 0..1')
    datasets = sorted({d.dataset_id: d for d in datasets}.values(), key=lambda d: d.dataset_id)
    if not datasets:
        return [], [Resolution(requirement_id=r.requirement_id, state='UNRESOLVED_IN_CATALOG', candidate_count=0) for r in requirements]
    corpus = [clean(' '.join([d.title, d.description, ' '.join(d.tags)])) for d in datasets]
    vectorizer = TfidfVectorizer(strip_accents='unicode', stop_words=STOP_WORDS,
                                 token_pattern=r'(?u)\b\w[\w.]*\b', sublinear_tf=True)
    try:
        matrix = vectorizer.fit_transform(corpus)
    except ValueError as exc:
        if 'empty vocabulary' not in str(exc):
            raise
        return [], [Resolution(requirement_id=r.requirement_id, state='UNRESOLVED_IN_CATALOG', candidate_count=0) for r in requirements]
    names = vectorizer.get_feature_names_out()
    analyze = vectorizer.build_analyzer()
    matches, resolutions = [], []
    for req in requirements:
        query = clean(' '.join(x for x in [req.indicator, ' '.join(req.qualifiers), req.geography, req.population, req.spatial_granularity,
                                          req.temporal_granularity, req.time_start, req.time_end] if x))
        qvec = vectorizer.transform([query])
        scores = linear_kernel(qvec, matrix).ravel()
        indicator_terms = set(analyze(clean(req.indicator or '')))
        assessments = {i: assess_constraints(req, dataset) for i, dataset in enumerate(datasets)}
        positive = [i for i in range(len(datasets)) if scores[i] > 0 and scores[i] >= min_score
                    and indicator_terms.intersection(analyze(corpus[i]))]
        # Preserve raw lexical scores; explicit metadata conflicts sort after other candidates.
        chosen = sorted(positive, key=lambda i: (sum(v.startswith('METADATA_CONFLICT') for v in assessments[i][0].values()),
                                                 -float(scores[i]), datasets[i].dataset_id))[:top_k]
        for rank, i in enumerate(chosen, 1):
            contributions = qvec.multiply(matrix[i]).tocoo()
            terms = tuple(names[j] for j, _ in sorted(zip(contributions.col, contributions.data), key=lambda t: (-t[1], names[t[0]])))
            fit, evidence = assessments[i]
            evidence['ranking'] = f'Indicator token required; minimum cosine={min_score}; declared conflicts sort last; score is not probability'
            for field in ('title', 'description', 'tags'):
                value = ' '.join(datasets[i].tags) if field == 'tags' else getattr(datasets[i], field)
                shared = sorted(set(terms).intersection(analyze(clean(value))))
                if shared:
                    evidence[field + '_overlap'] = ', '.join(shared)
            matches.append(Match(requirement_id=req.requirement_id, dataset_id=datasets[i].dataset_id,
                                 rank=rank, raw_score=float(scores[i]), shared_terms=terms,
                                 constraint_fit=fit, constraint_evidence=evidence,
                                 retrieval_method='tfidf-cosine-indicator-gated-metadata-conflict-order'))
        resolutions.append(Resolution(requirement_id=req.requirement_id,
                                      state='HUMAN_REVIEW_REQUIRED' if chosen else 'UNRESOLVED_IN_CATALOG', candidate_count=len(chosen)))
    return matches, resolutions
