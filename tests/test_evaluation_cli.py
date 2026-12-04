import pandas as pd
import pytest

from bzk_ogd.cli import main
from bzk_ogd.evaluation import classification_metrics, precision_at_five, rater_agreement
from bzk_ogd.models import Demand, Specificity


def test_synthetic_precision_at_5_and_unlabelled_queries():
    candidates = pd.DataFrame([{"requirement_id": "r1", "dataset_id": "d1", "rank": 1},
                               {"requirement_id": "r1", "dataset_id": "d2", "rank": 2},
                               {"requirement_id": "r2", "dataset_id": "d1", "rank": 1}])
    labels = pd.DataFrame([{"requirement_id": "r1", "dataset_id": "d1", "judgment": "usable"},
                          {"requirement_id": "r1", "dataset_id": "d2", "judgment": "insufficient_information"}])
    result = precision_at_five(candidates, labels, ["r1", "r2", "r3"])
    assert result["mean_precision_at_5"] == 0.2  # synthetic arithmetic test, not empirical result
    assert result["queries_incomplete"] == 1 and result["queries_abstained"] == 1
    assert result["queries_evaluated"] == 1


def test_unlabelled_data_produces_no_metrics():
    predictions = pd.DataFrame([{"question_id": "q", "demand_class": Demand.D2.value, "specificity_class": Specificity.S1.value}])
    labels = pd.DataFrame([{"question_id": "q", "demand_label": "", "specificity_label": ""}])
    assert classification_metrics(predictions, labels)["demand_label"]["status"] == "NOT_EVALUATED"
    assert rater_agreement(labels, labels)["demand_label"]["status"] == "NOT_EVALUATED"


def test_class_level_metrics_use_independent_labels():
    predictions = pd.DataFrame([{"question_id": "q1", "demand_class": Demand.D2.value, "specificity_class": Specificity.S1.value},
                                {"question_id": "q2", "demand_class": Demand.D1.value, "specificity_class": Specificity.S1.value}])
    labels = pd.DataFrame([{"question_id": "q1", "demand_label": Demand.D2.value, "specificity_label": Specificity.S1.value},
                          {"question_id": "q2", "demand_label": Demand.D2.value, "specificity_label": Specificity.S1.value}])
    result = classification_metrics(predictions, labels)
    assert result["demand_label"]["class_metrics"][Demand.D2.value]["recall"] == 0.5
    assert len(result["demand_label"]["confusion_matrix"]) == 4


def test_dry_run_writes_nothing_and_makes_no_request(tmp_path, capsys):
    target = tmp_path / "no-write"
    assert main(["ingest", "--source", "tweedekamer", "--limit", "5", "--dry-run", "--output", str(target)]) == 0
    assert not target.exists()
    assert '"network_requests": 0' in capsys.readouterr().out


def test_policy_block_cli_returns_explicit_failure(tmp_path):
    assert main(["fetch-catalog", "--output", str(tmp_path)]) == 2
    assert "POLICY_BLOCKED" in (tmp_path / "failures.jsonl").read_text()


def test_offline_cache_miss_cli_fails_visibly(tmp_path):
    assert main(["ingest", "--offline", "--cache", str(tmp_path / "empty"), "--output", str(tmp_path / "out")]) == 2
    assert "OFFLINE_CACHE_MISS" in (tmp_path / "out" / "failures.jsonl").read_text()
