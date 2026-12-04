"""Explainable TF-IDF candidate retrieval. It never verifies dataset suitability."""
from __future__ import annotations

import re
from html import unescape

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

from .models import Dataset, Match, Requirement, Resolution

STOP_WORDS = "de het een en van voor in op met te is zijn aan dat die dit om als bij tot wordt door of u uw deze welke wat hoe kunt kan ook er naar niet wel dan over ze".split()


def clean(text: str) -> str:
    return re.sub(r"<[^>]*>", " ", unescape(text))


def retrieve(requirements: list[Requirement], datasets: list[Dataset], top_k: int = 5) -> tuple[list[Match], list[Resolution]]:
    if not 1 <= top_k <= 5:
        raise ValueError("top_k must be 1..5")
    datasets = sorted({d.dataset_id: d for d in datasets}.values(), key=lambda d: d.dataset_id)
    matches, resolutions = [], []
    if not datasets:
        return [], [Resolution(requirement_id=r.requirement_id, state="UNRESOLVED_IN_CATALOG", candidate_count=0) for r in requirements]
    corpus = [clean(" ".join([d.title, d.description, " ".join(d.tags)])) for d in datasets]
    vectorizer = TfidfVectorizer(lowercase=True, strip_accents="unicode", stop_words=STOP_WORDS,
                                 token_pattern=r"(?u)\b\w[\w.]*\b", sublinear_tf=True)
    try:
        matrix = vectorizer.fit_transform(corpus)
    except ValueError as exc:
        if "empty vocabulary" not in str(exc):
            raise
        return [], [Resolution(requirement_id=r.requirement_id, state="UNRESOLVED_IN_CATALOG", candidate_count=0) for r in requirements]
    names = vectorizer.get_feature_names_out()
    for req in requirements:
        query = " ".join(x for x in [req.indicator, req.geography, req.population, req.spatial_granularity, req.temporal_granularity] if x)
        qvec = vectorizer.transform([query])
        scores = linear_kernel(qvec, matrix).ravel()
        order = sorted(range(len(datasets)), key=lambda i: (-float(scores[i]), datasets[i].dataset_id))
        chosen = [i for i in order if scores[i] > 0][:top_k]
        for rank, i in enumerate(chosen, 1):
            dataset = datasets[i]
            contributions = qvec.multiply(matrix[i]).tocoo()
            terms = tuple(names[j] for j, _ in sorted(zip(contributions.col, contributions.data), key=lambda t: (-t[1], names[t[0]])))
            # Coverage metadata is retained for a human; keyword overlap cannot establish coverage.
            fit = {
                "variable": "UNKNOWN: matching terms are lexical evidence, not measurement verification",
                "geography": "UNKNOWN: " + ("spatial metadata present; interpretation required" if dataset.spatial else "no structured spatial coverage"),
                "time": "UNKNOWN: " + ("temporal metadata present; interpretation required" if dataset.temporal else "no structured temporal coverage; modified date is not coverage"),
                "population": "UNKNOWN", "units": "UNKNOWN", "granularity": "UNKNOWN",
                "accessibility": "UNKNOWN: linked resources not fetched", "licence_fit": "UNKNOWN: terms require review",
            }
            matches.append(Match(requirement_id=req.requirement_id, dataset_id=dataset.dataset_id,
                                 rank=rank, raw_score=float(scores[i]), shared_terms=terms, constraint_fit=fit))
        resolutions.append(Resolution(requirement_id=req.requirement_id,
                                      state="HUMAN_REVIEW_REQUIRED" if chosen else "UNRESOLVED_IN_CATALOG",
                                      candidate_count=len(chosen)))
    return matches, resolutions
