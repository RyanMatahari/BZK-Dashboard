"""Evaluate frozen pipeline outputs against independent/adjudicated annotations."""
import argparse
import json
import hashlib
from pathlib import Path

import pandas as pd

from bzk_ogd.evaluation import classification_metrics, extraction_precision, load_csv, precision_at_five, rater_agreement, requirement_metrics
from bzk_ogd.pipeline import verify_run


def jsonl_table(path: Path, columns: list[str]) -> pd.DataFrame:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return pd.DataFrame(rows, columns=columns)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--questions", type=Path, help="adjudicated question labels")
    parser.add_argument("--matches", type=Path, help="adjudicated match labels")
    parser.add_argument("--requirements", type=Path, help="independent/adjudicated requirement-slot reference labels")
    parser.add_argument("--split-manifest", type=Path, help="sample split.csv to restrict held-out evaluation")
    parser.add_argument("--split", choices=["heldout", "development"], default="heldout")
    parser.add_argument("--rater-a", type=Path)
    parser.add_argument("--rater-b", type=Path)
    parser.add_argument("--output", type=Path, default=Path("outputs/evaluation.json"))
    args = parser.parse_args()
    manifest = verify_run(args.run)
    if manifest.get("review_decisions"):
        parser.error("evaluate frozen unreviewed predictions, not human-corrected derivative outputs")
    result = {"run_id": manifest["run_id"], "note": "These metrics require independent human labels. Fixture regression tests are not empirical performance evidence.",
              "label_files_sha256": {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in
                                     [("questions", args.questions), ("matches", args.matches), ("requirements", args.requirements),
                                      ("rater_a", args.rater_a), ("rater_b", args.rater_b)] if path}}
    known_questions = set(jsonl_table(args.run / "questions.jsonl", ["question_id"]).question_id)
    known_requirements = set(jsonl_table(args.run / "requirements.jsonl", ["requirement_id"]).requirement_id)
    known_pairs = set(map(tuple, jsonl_table(args.run / "matches.jsonl", ["requirement_id", "dataset_id"]).to_numpy()))

    def labels_csv(path, keys):
        frame = load_csv(path, keys)
        if "run_id" not in frame or any(frame.run_id != manifest["run_id"]):
            raise ValueError("label rows require the matching frozen run_id")
        if keys == ["question_id"] and not set(frame.question_id) <= known_questions:
            raise ValueError("label rows reference unknown questions")
        if keys == ["requirement_id"] and not set(frame.requirement_id) <= known_requirements:
            raise ValueError("label rows reference unknown requirements")
        if keys == ["requirement_id", "dataset_id"] and not set(map(tuple, frame[keys].to_numpy())) <= known_pairs:
            raise ValueError("evaluation labels must reference frozen baseline candidate pairs")
        return frame

    allowed = None
    if args.split_manifest:
        split = labels_csv(args.split_manifest, ["question_id"])
        if not {"split_group", "split"} <= set(split.columns):
            parser.error("split manifest lacks split_group/split")
        if any(group.split.nunique() > 1 for _, group in split.groupby("split_group")):
            parser.error("split group crosses development/heldout boundary")
        allowed = set(split.loc[split.split == args.split, "question_id"])
        result["split"] = args.split
        result["split_manifest_sha256"] = hashlib.sha256(args.split_manifest.read_bytes()).hexdigest()
    if bool(args.rater_a) != bool(args.rater_b):
        parser.error("provide both --rater-a and --rater-b")
    if args.questions:
        predictions = jsonl_table(args.run / "questions.jsonl", ["question_id", "demand_class", "specificity_class"])
        labels = labels_csv(args.questions, ["question_id"])
        if allowed is not None:
            predictions = predictions[predictions.question_id.isin(allowed)]
            labels = labels[labels.question_id.isin(allowed)]
        result["classification"] = classification_metrics(predictions, labels)
        result["extraction"] = extraction_precision(labels)
    if args.matches:
        candidates = jsonl_table(args.run / "matches.jsonl", ["requirement_id", "dataset_id", "rank"])
        requirements = jsonl_table(args.run / "requirements.jsonl", ["requirement_id", "question_id"])
        labels = labels_csv(args.matches, ["requirement_id", "dataset_id"])
        if allowed is not None:
            requirements = requirements[requirements.question_id.isin(allowed)]
            identifiers = set(requirements.requirement_id)
            candidates = candidates[candidates.requirement_id.isin(identifiers)]
            labels = labels[labels.requirement_id.isin(identifiers)]
        result["retrieval"] = precision_at_five(candidates, labels, requirements.requirement_id.tolist())
    if args.requirements:
        from bzk_ogd.models import Requirement
        predictions = jsonl_table(args.run / "requirements.jsonl", list(Requirement.model_fields))
        labels = labels_csv(args.requirements, ["requirement_id"])
        if allowed is not None:
            predictions = predictions[predictions.question_id.isin(allowed)]
            labels = labels[labels.requirement_id.isin(set(predictions.requirement_id))]
        result["requirements"] = requirement_metrics(predictions, labels)
    if args.rater_a:
        a, b = labels_csv(args.rater_a, ["question_id"]), labels_csv(args.rater_b, ["question_id"])
        if allowed is not None:
            a, b = a[a.question_id.isin(allowed)], b[b.question_id.isin(allowed)]
        result["agreement"] = rater_agreement(a, b)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
