"""Evaluate frozen pipeline outputs against independent/adjudicated annotations."""
import argparse
import json
from pathlib import Path

import pandas as pd

from bzk_ogd.evaluation import classification_metrics, load_csv, precision_at_five, rater_agreement


def jsonl_table(path: Path, columns: list[str]) -> pd.DataFrame:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return pd.DataFrame(rows, columns=columns)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--questions", type=Path, help="adjudicated question labels")
    parser.add_argument("--matches", type=Path, help="adjudicated match labels")
    parser.add_argument("--rater-a", type=Path)
    parser.add_argument("--rater-b", type=Path)
    parser.add_argument("--output", type=Path, default=Path("outputs/evaluation.json"))
    args = parser.parse_args()
    result = {"note": "These metrics require independent human labels. Fixture regression tests are not empirical performance evidence."}
    if bool(args.rater_a) != bool(args.rater_b):
        parser.error("provide both --rater-a and --rater-b")
    if args.questions:
        predictions = jsonl_table(args.run / "questions.jsonl", ["question_id", "demand_class", "specificity_class"])
        result["classification"] = classification_metrics(predictions, load_csv(args.questions, ["question_id"]))
    if args.matches:
        candidates = jsonl_table(args.run / "matches.jsonl", ["requirement_id", "dataset_id", "rank"])
        requirements = jsonl_table(args.run / "requirements.jsonl", ["requirement_id"])
        result["retrieval"] = precision_at_five(candidates, load_csv(args.matches, ["requirement_id", "dataset_id"]), requirements.requirement_id.tolist())
    if args.rater_a:
        result["agreement"] = rater_agreement(load_csv(args.rater_a, ["question_id"]), load_csv(args.rater_b, ["question_id"]))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
