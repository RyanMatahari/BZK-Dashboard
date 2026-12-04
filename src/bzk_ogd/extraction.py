"""Auditable Dutch air-quality rules; intentionally narrow and uncalibrated."""
from __future__ import annotations

import re

from .models import Demand, Document, Question, Requirement, Specificity, digest, stable_id

INDICATORS = {
    "NO2": r"\bno\s*2\b|stikstofdioxide",
    "PM10": r"\bpm\s*10\b",
    "PM2.5": r"\bpm\s*2[.,]5\b",
    "O3": r"\bo\s*3\b|ozon",
    "CO2": r"\bco\s*2\b|koolstofdioxide",
    "fijnstof": r"fijnstof",
    "luchtkwaliteit": r"(?:binnen)?luchtkwaliteit|luchtvervuiling|schone lucht|binnenlucht",
    "waterkwaliteit": r"waterkwaliteit|grondwaterkwaliteit",
    "verkeer": r"hoeveelheid verkeer|verkeersintensiteit",
}
GEO = r"\b(?:Nederland|Rotterdam|Amsterdam|Den Haag|Utrecht|Eindhoven|Hilversum|Gelderland)\b"
NUMBER = re.compile(r"(?im)^[ \t]*Vraag[ \t]+(\d{1,2})[.)]?[ \t]*\r?$" )
BARE_NUMBER = re.compile(r"(?m)^[ \t]*(\d{1,2})[.)][ \t]+")


def slots(text: str) -> dict:
    """Return inferred slots; preserve only observable words, leave unknowns null."""
    lower = text.casefold()
    indicators = [label for label, pattern in INDICATORS.items() if re.search(pattern, lower)]
    if any(v in indicators for v in ("NO2", "PM10", "PM2.5", "O3", "CO2", "fijnstof")):
        indicators = [v for v in indicators if v != "luchtkwaliteit"]
    if "PM10" in indicators or "PM2.5" in indicators:
        indicators = [v for v in indicators if v != "fijnstof"]
    years = re.findall(r"\b(?:19|20)\d{2}\b", text)
    dates = re.findall(r"\b(\d{2})-(\d{2})-((?:19|20)\d{2})\b", text)
    # Preserve explicit ordering; never silently invent an enclosing date interval.
    time_values = [f"{y}-{m}-{d}" for d, m, y in dates] if dates else years
    geo = list(dict.fromkeys(re.findall(GEO, text, flags=re.I)))
    population_match = re.search(r"basisscholen|scholen|kinderen|pati[eë]nten|ouderen|bewoners", lower)
    spatial = next((w for w in ("postcode", "buurt", "wijk", "gemeente", "provincie", "meetstation") if w in lower), None)
    temporal = next((w for w in ("jaargemiddelde", "jaarlijks", "uurgemiddelde", "dagelijks", "wekelijks") if w in lower), None)
    unit = re.search(r"(?:µg|μg|ug|mg)/m[³3]|\bppm\b", lower)
    fmt = re.search(r"\b(csv|json|pdf|xml)\b", text, re.I)
    return dict(indicators=indicators, geography="; ".join(geo) or None,
                time_start=time_values[0] if time_values else None,
                time_end=time_values[-1] if len(time_values) > 1 else None,
                population=population_match.group() if population_match else None,
                units=unit.group() if unit else None, spatial_granularity=spatial,
                temporal_granularity=temporal, requested_format=fmt.group().upper() if fmt else None)


def classify(text: str, *, explicit_request_source: bool = False) -> tuple[Demand, Specificity, tuple[str, ...]]:
    """Two independent axes; reasons are rule hits, never confidence probabilities."""
    fields = slots(text)
    lower = text.casefold()
    variable = bool(fields["indicators"])
    bounded = any(fields[k] for k in ("geography", "time_start", "population", "spatial_granularity", "temporal_granularity", "requested_format"))
    specificity = Specificity.S2 if variable and bounded else Specificity.S1 if variable else Specificity.S0
    question = "?" in text
    measurable = bool(re.search(r"hoeveel|hoe (?:is|zijn|heeft|hebben|ontwikkel)|concentratie|gemiddeld|aantal|percentage|effect|verband|ontwikkeling|metingen|meetgegevens|mate|cijfers|overschrijd", lower))
    data_request = bool(re.search(r"(?:op zoek naar|verkrijg|download|beschikbaar stell|ontvangen|aanlever|kunt u.*(?:gegevens|data|cijfers)|waar.*(?:data|dataset|gegevens))", lower))
    if explicit_request_source and text.strip():
        # This flag is only for the manually selected 'Aangevraagde data' field,
        # not arbitrary portal pages, answers, or even all requests (which can be non-data requests).
        if variable or re.search(r"dataset|\bdata\b|gegevens|cijfers", lower):
            return Demand.D3, specificity, ("request-field explicitly asks for identifiable data; verify manually",)
    if data_request and re.search(r"\bdata\b|dataset|gegevens|cijfers|meetgegevens", lower):
        return Demand.D3, specificity, ("direct acquisition phrase + data noun",)
    if question and variable and measurable:
        return Demand.D2, specificity, ("question + pilot indicator + measurable evidence phrase",)
    if variable or re.search(r"gezondheid|bezorgd|zorgen|beleid|overheid|minister", lower):
        return Demand.D1, specificity, ("public issue without recognised measurable information requirement",)
    return Demand.D0, specificity, ("no pilot-domain evidence rule; out-of-domain review may change class",)


def spans(document: Document) -> list[tuple[int, int]]:
    """Numbered question blocks first; fallback paragraphs, keeping exact text offsets."""
    text = document.text_original
    markers = list(NUMBER.finditer(text)) or list(BARE_NUMBER.finditer(text))
    candidates = []
    if markers:
        for i, marker in enumerate(markers):
            start = marker.end()
            end = markers[i + 1].start() if i + 1 < len(markers) else len(text)
            # End at final question mark to exclude PDF footnotes/footer when possible.
            last_question = text.rfind("?", start, end)
            if last_question >= start:
                end = last_question + 1
            candidates.append((start, end))
    else:
        candidates = [(m.start(), m.end()) for m in re.finditer(r"\S[\s\S]*?(?=\n\s*\n|\Z)", text)]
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
            demand, specificity, reasons = classify(text, explicit_request_source=document.source_name == "datarequests")
            normalized = re.sub(r"\s+", " ", text.casefold()).strip()
            questions.append(Question(question_id=stable_id("question", document.document_id, document.raw_text_sha256, str(start), str(end)),
                                      document_id=document.document_id, source_cluster_id=document.source_cluster_id,
                                      text_original=text, span_start=start, span_end=end, content_sha256=digest(text),
                                      duplicate_group_id=stable_id("duplicate", normalized), demand_class=demand,
                                      specificity_class=specificity, rule_reasons=reasons))
    # Same source snapshot repeated must not inflate counts; different source instances survive.
    return list({q.question_id: q for q in questions}.values())


def infer_requirements(questions: list[Question]) -> list[Requirement]:
    result = []
    for q in questions:
        if q.demand_class not in (Demand.D2, Demand.D3) or q.specificity_class == Specificity.S0:
            continue
        fields = slots(q.text_original)
        indicators = fields.pop("indicators")
        for indicator in indicators:
            missing = tuple(k for k, value in fields.items() if value is None)
            result.append(Requirement(requirement_id=stable_id("requirement", q.question_id, indicator),
                                      question_id=q.question_id, indicator=indicator, **fields,
                                      missing_slots=missing,
                                      requires_multiple_datasets="possible" if len(indicators) > 1 or fields["population"] else "unknown",
                                      evidence_locator=f"text_original[{q.span_start}:{q.span_end}]"))
    return result
