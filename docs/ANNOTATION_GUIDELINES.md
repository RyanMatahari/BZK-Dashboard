# Independent annotation protocol (v0.2)

Status: workflow implemented, **no independent labels collected**. Synthetic test
cases test code behaviour; they are not human evaluation. Do not tune on held-out
labels. Use full Unicode text; offsets address the saved extracted-text snapshot.
Use `sample --run RUN --output PACKET` to execute the cluster/duplicate-safe selection
and split procedure. All annotation rows include a frozen run_id; do not edit it.

## Unit, source diversity and sampling

A societal question is a dated, attributable passage about a public issue that data
might inform. It need not request data. Parliamentary agendas and portal users are
selected sources, not representative population demand. A question block containing
multiple sentences remains one passage. Several subquestions in a case are clustered
observations, never different people's independent demand.

1. Freeze `run.json`, document hashes, rule version, catalogue universe and candidates.
   Retain both good and failed/zero-match cases. Record the sampled IDs and random seed
   (default suggested seed 42). The tiny packaged demo is a development set only.
2. For an empirical evaluation, recruit two team members; aim for 30–50 passages from
   at least 10 independent documents, both source types and all four demand classes.
   Current live sample has only five parliamentary cases plus two manual requests.
   Expand source diversity within permissions before making population-level claims.
3. Stratify by source type, randomly shuffle **clusters** with the fixed seed, then
   take up to three passages per cluster in round-robin order. Include a separately
   reported negative/ambiguous stratum, not just retrieval admissions. Document any
   deliberate oversampling of classes; do not claim unweighted prevalence.
4. Split development/held-out data at cluster level before rule tuning. Keep all
   occurrences in a duplicate text group on the same side too; merge linked clusters
   into one split group if necessary. Never split subquestions from one case across
   train/test. Report counts by source, document and duplicate group.
5. Each rater works independently on `annotation_questions_rater_A.csv` or B, without
   viewing predicted labels, scores, model rule reasons or the other rater's sheet.
   Source context remains available. Record a local nonpersonal rater code. Do not
   replace `question_id`, `source_cluster_id`, text or offsets.
6. Reconcile disagreements only after recording initial agreement. Save a separate
   adjudicated question CSV; preserve both original sheets. Abstain in notes where
   required context is missing, leaving the label blank (not D0).

## Demand and specificity: separate labels

Use these **exact strings** in `demand_label`:

| Label | Operational rule |
|---|---|
| D3_EXPLICIT_DATA_REQUEST | Directly asks to obtain/release identified data, records, indicators, series or API. The selected Aangevraagde data field supplies request context, but portal pages as a whole need not be D3. |
| D2_DATA_ANSWERABLE_POLICY_QUESTION | Public-policy information question whose answer could be supported by measurable public data. Confirming an empirical premise may qualify; merely requesting policy action does not. |
| D1_PUBLIC_CONCERN | Public issue, opinion or action request without an actionable measurable information requirement. Thematic review only. |
| D0_NOT_RELEVANT | Outside scope or irrelevant/non-information content. The pilot rules can wrongly assign D0 to legitimate out-of-domain needs; human raters must flag that failure. |

Independently use `S2_SPECIFIC` if a variable/phenomenon and meaningful time, geography,
population, scale or format boundary are observable; `S1_PARTIAL` if a measurable
phenomenon is present without adequate bounds; `S0_UNSPECIFIED` otherwise. D1/S2 is
possible. A policy concern mentioning a city is still not automatically D2.

`is_valid_question`: `yes`, `no`, or `uncertain` (optional extraction-precision review).
Audit some complete parent documents too to detect missed questions. This version
computes classification and retrieval metrics; full-document missed-question rate
and requirement-slot precision require an additional reference annotation exercise.

## Requirement annotation

Each admitted D2/D3/S1+ passage may imply several requirements, one per recognized
indicator. Fill the two blank `annotation_requirements_rater_*.csv` sheets, using
`unknown` for unsupported fields and the notes column to record context/partial fit.
Review indicator, geography, time bounds, population, units, spatial/temporal scale,
format and whether several datasets must be combined. These are **inferences**.
Preserve original text and distinguish directly stated from inferred interpretations.
Do not infer units, national scope, causal identification or observation years from
domain knowledge or a catalogue's last-modified timestamp. Years are retained at the
observed precision, not expanded into invented days. A city in an institution's name
need not be the requested geographic scope. Contradictory years need review.

## Candidate suitability and Precision@5

Raters independently assess each frozen requirement/candidate pair using its source
question, inferred requirements and actual dataset metadata/resource documentation.
`annotation_matches_rater_*.csv` contains IDs and ranks, not model scores. Join the
IDs to `requirements.jsonl`, `questions.jsonl`, `documents.jsonl` and `datasets.jsonl`
to prepare a blinded review packet. Randomize candidate presentation order if possible.
Record exact evidence URLs/locators in notes. Do not download resources whose access
conditions are unresolved just to finish annotation.

`judgment`: `usable` (all necessary scope/variable conditions evidenced),
`partially_usable` (contributes but cannot fully answer), `not_usable`, or
`insufficient_information` (evidence unavailable/unclear). Blank means **not labelled**.
Adjudicate into a separate match sheet. A lexical overlap is insufficient for usable.
No linked resource fetch or human acceptance occurred in the current run.

The evaluator treats only `usable` as relevant. Precision@5 divides usable candidates
by **five**, padding unretrieved positions as nonrelevant. Queries with any unlabelled
retrieved pair are excluded and counted as incomplete. Zero-candidate queries are
reported as abstentions, separately from labelled-query mean Precision@5. All supplied
requirements define the query denominator. Report coverage, abstentions and source/
cluster counts alongside the metric; do not select only successful queries. Partial
and insufficient judgments remain visible. Recall is not estimated without a labelled
candidate universe. No metric or agreement is a confidence probability.

```
.venv\Scripts\python.exe scripts/evaluate.py --run outputs/demo --questions labels/adjudicated_questions.csv --matches labels/adjudicated_matches.csv --rater-a labels/questions_A.csv --rater-b labels/questions_B.csv --output outputs/evaluation.json
```

Output: per-class precision/recall/F1 and support, confusion matrices, label coverage,
two-rater percent agreement and Cohen's kappa (null if undefined), and Precision@5
with explicit denominators. Blank sheets yield NOT_EVALUATED and null metrics.
Requirement-slot scoring now computes exact normalized agreement and annotation counts;
partial semantic agreement remains a separate manual judgment. Human-corrected runs
cannot serve as prediction accuracy evidence. Store annotations locally outside Git pending
team data-governance review.

## Error examples (not ground-truth performance labels)

| Case | Expected interpretation / risk |
|---|---|
| Synthetic: “Waar kan ik een dataset met NO2 in Rotterdam in 2020 downloaden?” | D3/S2; acquisition request, unknown units and cadence |
| Synthetic: “Hoe is de NO2 concentratie in Rotterdam veranderd tussen 2020 en 2025?” | D2/S2; trend, no causal attribution |
| Synthetic: “De luchtkwaliteit in Nederland baart mij zorgen.” | D1/S2; thematic only, no requirement or gap |
| Synthetic: “Bedankt voor de koffie.” | D0/S0 |
| Authentic fixture TK 2019 question mentioning Technische Universiteit Eindhoven | v0.2 excludes recognized institution-name cities; other contextual place mentions still need review |
| Authentic TK 2025 question asking to give TNO a role in monitoring | v0.2 action-request guard addresses this failure pattern; complex compound questions still need independent review |
| Authentic TK 2020 question confirming an air-quality/health relationship | May be D2 despite not requesting a dataset; causal evidence often requires multiple datasets/study design |
| Authentic manual request 2018-1672, “Jaargemiddelde luchtkwaliteit per postcode” | Request field supplies explicit-demand context; portal answer reports a format/granularity limitation, not proof of nationally missing data |

No-candidate status is always UNRESOLVED_IN_CATALOG or HUMAN_REVIEW_REQUIRED.
No reuse fact is inferred from text similarity or a portal answer's dataset link.
