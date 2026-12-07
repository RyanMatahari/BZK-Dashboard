"""Versioned Dutch lexical rules with source spans and explicit limitations."""
from __future__ import annotations
import re
from datetime import date, datetime
from .models import Demand, Document, Question, Requirement, Specificity, digest, stable_id

# Transparent pilot vocabulary: these are not trained or exhaustive classifiers.
INDICATORS = {
    'NO2': r'\bno\s*[2₂]\b|stikstofdioxide', 'PM10': r'\bpm\s*10\b',
    'PM2.5': r'\bpm\s*2[.,]5\b', 'O3': r'\bo\s*[3₃]\b|ozon',
    'CO2': r'\bco\s*[2₂]\b|koolstofdioxide', 'fijnstof': r'fijnstof',
    'luchtkwaliteit': r'(?:binnen)?luchtkwaliteit|luchtvervuiling|schone lucht|binnenlucht',
    'waterkwaliteit': r'(?:grond)?waterkwaliteit', 'verkeer': r'hoeveelheid verkeer|verkeersintensiteit',
    'sociale huurwoningen': r'sociale huurwoning\w*', 'woningen': r'\bwoningen\b|woningvoorraad',
    'huurprijzen': r'huurprij\w*|huurstijging\w*', 'wachtlijsten': r'wachtlijst\w*|wachttijd\w*',
    'energieverbruik': r'energieverbruik|elektriciteitsverbruik|gasverbruik',
    'werkloosheid': r'werklo\w*', 'inkomen': r'\binkomen\w*|armoede', 'meetstations': r'meetstation\w*',
}
PLACES = ('Nederland', 'Rotterdam', 'Amsterdam', 'Den Haag', 'Utrecht', 'Eindhoven', 'Hilversum',
          'Gelderland', 'Delft', 'Groningen', 'Tilburg', 'Leiden', 'Vught', 'Helvoirt', 'Helmond',
          'Zuid-Holland', 'Noord-Holland', 'Noord-Brabant', 'Limburg', 'Zeeland', 'Flevoland',
          'Friesland', 'Overijssel', 'Drenthe', 'Italië', 'Europa')
GEO = r'\b(?:' + '|'.join(re.escape(p) for p in sorted(PLACES, key=len, reverse=True)) + r')\b'
NUMBER = re.compile(r'(?im)^[ \t]*Vraag[ \t]+(\d{1,3})[.)]?[ \t]*\r?$')
BARE_NUMBER = re.compile(r'(?m)^[ \t]*(\d{1,3})[.)][ \t]+')
SLOT_FIELDS = ('geography', 'time_start', 'time_end', 'population', 'units', 'spatial_granularity',
               'temporal_granularity', 'requested_format', 'statistic', 'relationship')


def interpretation_text(text: str) -> str:
    """Normalize only an interpretation copy; preserve the observed source text."""
    return re.sub(r'\s+', ' ', re.sub(r'(?<=\w)-\s*\n\s*(?=\w)', '', text)).casefold()


def domain_for(text: str) -> str:
    lower = interpretation_text(text)
    for domain, pattern in [('air_quality', r'lucht|fijnstof|\bno[2₂]\b|\bpm'),
                            ('housing', r'woning|huur|wachtlijst'), ('water', r'waterkwaliteit'),
                            ('energy', r'energie|elektriciteit|gasverbruik'),
                            ('mobility', r'verkeer|meetstation'), ('social', r'werkloos|inkomen|armoede')]:
        if re.search(pattern, lower):
            return domain
    return 'unknown'


def slots(text: str, *, published_at: str | None = None) -> dict:
    """Infer slots with original-passage evidence; leave unsupported fields unknown."""
    lower = interpretation_text(text)
    indicators = [label for label, pattern in INDICATORS.items() if re.search(pattern, lower)]
    if any(v in indicators for v in ('NO2', 'PM10', 'PM2.5', 'O3', 'CO2', 'fijnstof')):
        indicators = [v for v in indicators if v != 'luchtkwaliteit']
    if 'PM10' in indicators or 'PM2.5' in indicators:
        indicators = [v for v in indicators if v != 'fijnstof']
    if 'sociale huurwoningen' in indicators:
        indicators = [v for v in indicators if v != 'woningen']
    count_stations = bool(re.search(r'hoeveel meetstations|aantal meetstations', lower))
    qualifiers = tuple(v for v in indicators if v != 'meetstations') if count_stations else ()
    if 'meetstations' in indicators:
        if count_stations:
            indicators = ['meetstations']
        else:
            indicators.remove('meetstations')
    evidence, reasons = [], []

    def record(field, value, match, rule='literal'):
        evidence.append({'field': field, 'value': value, 'span_start': match.start(),
                         'span_end': match.end(), 'observed_text': text[match.start():match.end()], 'rule': rule})

    places = []
    canonical = {p.casefold(): p for p in PLACES}
    for match in re.finditer(GEO, text, re.I):
        context = text[max(0, match.start() - 65):match.start()]
        if re.search(r'(?:universiteit|university|\bTU)(?:\s+(?:van|te|of))?\s*$', context, re.I):
            reasons.append('city in institution name excluded from geographic requirement')
            continue
        place = canonical[match.group().casefold()]
        if place not in places:
            places.append(place)
        record('geography', place, match)
    dates, occupied = [], []
    for match in re.finditer(r'\b(\d{2})-(\d{2})-((?:19|20)\d{2})\b|\b((?:19|20)\d{2})-(\d{2})-(\d{2})\b', text):
        day, month, year, yi, mi, di = match.groups()
        occupied.append((match.start(), match.end()))
        try:
            value = date(int(year or yi), int(month or mi), int(day or di)).isoformat()
            dates.append((value, match))
        except ValueError:
            reasons.append('invalid calendar date requires review')
    for match in re.finditer(r'\b(?:19|20)\d{2}\b', text):
        if not any(a <= match.start() < b for a, b in occupied):
            dates.append((match.group(), match))
    dates.sort(key=lambda item: item[1].start())
    if not dates and published_at:
        reference = datetime.fromisoformat(published_at.replace('Z', '+00:00')).date()
        relative = re.search(r'vorig jaar|afgelopen jaar|dit jaar', text, re.I)
        if relative:
            year = reference.year - (0 if relative.group().casefold() == 'dit jaar' else 1)
            dates.append((str(year), relative))
            reasons.append('relative year anchored to source publication date')
    time_start = dates[0][0] if dates else None
    time_end = dates[-1][0] if len(dates) > 1 else None
    if dates:
        record('time_start', time_start, dates[0][1], 'date or publication-anchored relative year')
        if time_end:
            record('time_end', time_end, dates[-1][1])
        if time_end and time_start > time_end:
            reasons.append('reversed/conflicting dates: temporal bounds left unknown')
            time_start = time_end = None
    if len(dates) > 2:
        reasons.append('multiple dates may describe different claims; verify scope')

    def first(field, pattern):
        match = re.search(pattern, text, re.I)
        if match:
            value = match.group().casefold()
            record(field, value, match)
            return value
        return None

    population = first('population', r'basisscholen|scholen|kinderen|pati[eë]nten|ouderen|bewoners')
    spatial = first('spatial_granularity', r'postcode|buurt|wijk|gemeente|provincie|meetstation')
    temporal = first('temporal_granularity', r'jaargemiddelde|jaarlijks|uurgemiddelde|dagelijks|wekelijks')
    unit = first('units', r'(?:µg|μg|ug|mg)/m[³3]|\bppm\b|\bkwh\b|\beuro\b|\bprocent\b')
    fmt = first('requested_format', r'\b(?:csv|json|pdf|xml)\b')
    statistic = None
    for label, pattern in [('count_measurement_stations', r'hoeveel meetstations|aantal meetstations'),
                            ('exceedance_count', r'aantal overschrijd|overschrijdingsdagen'),
                            ('annual_mean', r'jaargemiddelde|jaarlijks gemiddelde'),
                            ('mean', r'gemiddeld'), ('trend', r'verander|ontwikkeling|toegenomen|afgenomen'),
                            ('percentage', r'percentage|\bprocent\b'), ('count', r'hoeveel|\baantal\b'),
                            ('concentration', r'concentratie')]:
        if re.search(pattern, lower):
            statistic = label
            break
    relationship = ('association' if re.search(r'verband|correlatie|samenhang', lower) else
                    'effect_requires_study_design' if re.search(r'\beffect\w*|causaal', lower) else None)
    for label in indicators:
        match = re.search(INDICATORS[label], text, re.I)
        if match:
            record('indicator', label, match)
        else:
            reasons.append(f'{label}: recognized after whitespace normalization; inspect full passage')
    return dict(indicators=indicators, geography='; '.join(places) or None, time_start=time_start,
                time_end=time_end, population=population, units=unit, spatial_granularity=spatial,
                temporal_granularity=temporal, requested_format=fmt.upper() if fmt else None,
                statistic=statistic, relationship=relationship, inference_reasons=tuple(reasons),
                slot_evidence=tuple(evidence), qualifiers=qualifiers)


def classify(text: str, *, explicit_request_source: bool = False,
             published_at: str | None = None) -> tuple[Demand, Specificity, tuple[str, ...]]:
    fields = slots(text, published_at=published_at)
    lower = interpretation_text(text)
    variable = bool(fields['indicators'])
    bounded = any(fields[k] for k in ('geography', 'time_start', 'population', 'spatial_granularity', 'temporal_granularity', 'requested_format'))
    specificity = Specificity.S2 if variable and bounded else Specificity.S1 if variable else Specificity.S0
    question = '?' in text
    measurable = bool(re.search(r'\bhoeveel\b|\bhoe (?:is|zijn|heeft|hebben|ontwikkel)|concentratie|gemiddeld|\baantal\b|percentage|\beffect\w*|\bverband\b|ontwikkeling|metingen|meetgegevens|\bmate\b|cijfers|overschrijd|verschil|sterftecijfer', lower))
    acquisition = bool(re.search(r'op zoek naar|waar.*(?:data|dataset|gegevens)|(?:wil|wens|graag|nodig|verzoek|zoek).{0,80}(?:data|dataset|gegevens|cijfers)|(?:dataset|data|gegevens|cijfers).{0,60}(?:verkrijgen|downloaden|ontvangen|aanleveren|beschikbaar stellen)|kunt u.*(?:beschikbaar stellen|verstrekken|toesturen|publiceren)', lower))
    refusal = bool(re.search(r'(?:wil|wens|hoef|vraag|zoek).{0,35}\b(?:geen|niet)\b|\bgeen (?:data|dataset|gegevens).*nodig', lower))
    inability = bool(re.search(r'(?:kan|kon|lukt|kunnen).{0,60}\bniet\b', lower))
    negated = refusal or (bool(re.search(r'\bniet (?:downloaden|ontvangen|aanvragen)\b', lower)) and not inability)
    if negated:
        return Demand.D1 if variable else Demand.D0, specificity, ('negated acquisition is not a direct request',)
    if explicit_request_source and (variable or re.search(r'dataset|\bdata\b|gegevens|cijfers', lower)):
        return Demand.D3, specificity, ('selected requested-data field supplies explicit request context',)
    if acquisition and re.search(r'\bdata\b|dataset|gegevens|cijfers|meetgegevens', lower):
        return Demand.D3, specificity, ('acquisition phrase and data noun; negation checked',)
    if re.match(r'(?:bent u bereid|wilt u|gaat u|zult u)', lower):
        return Demand.D1, specificity, ('policy action request; measurable premise needs manual interpretation',)
    if re.match(r'(?:kent u|heeft u kennisgenomen|bent u bekend)', lower):
        return Demand.D1, specificity, ('awareness question; inspect empirical subclauses manually',)
    if question and variable and measurable:
        return Demand.D2, specificity, ('empirical question and recognized variable; scope separate',)
    if variable or re.search(r'gezondheid|bezorgd|zorgen|beleid|overheid|minister|publiek|gemeente', lower):
        return Demand.D1, specificity, ('public issue without recognized actionable measurement question',)
    return Demand.D0, specificity, ('no recognized public information requirement; unknown domains need review',)


def spans(document: Document) -> list[tuple[int, int]]:
    text = document.text_original
    markers = list(NUMBER.finditer(text)) or list(BARE_NUMBER.finditer(text))
    candidates = []
    if markers:
        for i, marker in enumerate(markers):
            start = marker.end()
            end = markers[i + 1].start() if i + 1 < len(markers) else len(text)
            last_question = text.rfind('?', start, end)
            if last_question >= start:
                end = last_question + 1
            candidates.append((start, end))
    else:
        candidates = [(m.start(), m.end()) for m in re.finditer(r'\S[\s\S]*?(?=\n\s*\n|\Z)', text)]
    result = []
    for start, end in candidates:
        while start < end and text[start].isspace():
            start += 1
        while end > start and text[end - 1].isspace():
            end -= 1
        if end > start:
            result.append((start, end))
    return result


def extract_questions(documents: list[Document]) -> list[Question]:
    questions = []
    for document in documents:
        for start, end in spans(document):
            text = document.text_original[start:end]
            demand, specificity, reasons = classify(text, explicit_request_source=document.source_name == 'datarequests', published_at=document.published_at)
            if document.source_fields and specificity == Specificity.S1:
                specificity = Specificity.S2
                reasons += ('specificity also supported by separately retained structured request fields',)
            normalized = re.sub(r'\s+', ' ', text.casefold()).strip()
            questions.append(Question(question_id=stable_id('question', document.document_id, document.raw_text_sha256, str(start), str(end)),
                                      document_id=document.document_id, source_cluster_id=document.source_cluster_id,
                                      text_original=text, span_start=start, span_end=end, content_sha256=digest(text),
                                      duplicate_group_id=stable_id('duplicate', normalized), demand_class=demand,
                                      specificity_class=specificity, rule_reasons=reasons, domain=domain_for(text)))
    return list({q.question_id: q for q in questions}.values())


def infer_requirements(questions: list[Question], documents: list[Document] | None = None) -> list[Requirement]:
    dates = {d.document_id: d.published_at for d in documents or []}
    source_fields = {d.document_id: d.source_fields for d in documents or []}
    result = []
    for q in questions:
        if q.demand_class not in (Demand.D2, Demand.D3) or q.specificity_class == Specificity.S0:
            continue
        fields = slots(q.text_original, published_at=dates.get(q.document_id))
        indicators = fields.pop('indicators')
        for observed in source_fields.get(q.document_id, ()):
            key = {'requested_period_start': 'time_start', 'requested_period_end': 'time_end',
                   'requested_format': 'requested_format'}.get(observed['name'])
            if key and not fields[key]:
                fields[key] = observed['value']
                fields['slot_evidence'] += ({'field': key, 'value': observed['value'],
                                            'observed_text': observed['value'], 'locator': observed['locator'],
                                            'rule': 'separate observed request form field'},)
        for indicator in indicators:
            missing = tuple(k for k in SLOT_FIELDS if fields[k] is None)
            result.append(Requirement(requirement_id=stable_id('requirement', q.question_id, indicator),
                                      question_id=q.question_id, indicator=indicator, **fields, missing_slots=missing,
                                      requires_multiple_datasets='possible' if len(indicators) > 1 or fields['population'] or fields['relationship'] else 'unknown',
                                      evidence_locator=f'text_original[{q.span_start}:{q.span_end}]'))
    return result
