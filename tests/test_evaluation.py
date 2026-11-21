"""Suite de avaliação: labels coerentes com o código, categorias obrigatórias e aritmética das métricas."""

import json
from pathlib import Path

from failureforensics.evaluation.faults import SCENARIOS, load_labels
from failureforensics.evaluation.runner import (
    LABELS_PATH,
    CaseResult,
    compute_metrics,
    run_evaluation,
)


def test_labels_file_matches_scenarios_in_code() -> None:
    labels = load_labels(LABELS_PATH)
    assert [label["id"] for label in labels] == [s.id for s in SCENARIOS]
    assert (
        json.loads(LABELS_PATH.read_text(encoding="utf-8"))["scenarios"][0]["id"] == SCENARIOS[0].id
    )


def test_suite_has_required_categories_and_size() -> None:
    labels = load_labels(LABELS_PATH)
    assert len(labels) >= 8
    categories = {label["category"] for label in labels}
    assert {"incomplete", "redacted", "adversarial", "nested", "control"} <= categories
    assert any(label["unseen"] for label in labels)


def test_every_non_control_label_names_expected_span() -> None:
    for label in load_labels(LABELS_PATH):
        if label["category"] == "control":
            assert label["expected_types"] == []
        else:
            assert label["expected_types"], label["id"]
            assert label["expected_primary"] in label["expected_types"], label["id"]


def _case(cid: str, expected: list[str], predicted: list[str], span_ok=None, **extra) -> CaseResult:
    defaults = dict(
        id=cid,
        category="standard",
        unseen=False,
        expected_types=expected,
        predicted_types=predicted,
        expected_primary=expected[0] if expected else None,
        predicted_primary=predicted[0] if predicted else None,
        primary_span_ok=span_ok,
        exact_match=sorted(expected) == sorted(predicted),
        incident_id=None,
        replay_status=None,
        reproduced=None,
        lab_ms=1.0,
    )
    defaults.update(extra)
    return CaseResult(**defaults)


def test_metrics_arithmetic_on_known_cases() -> None:
    cases = [
        _case("a", ["rate_limit"], ["rate_limit"], span_ok=True),
        _case("b", ["retrieval_miss"], ["retrieval_miss", "stale_memory"], span_ok=False),
        _case("c", [], ["budget_exceeded"], category="control"),
    ]
    m = compute_metrics(cases)
    assert m["per_type"]["rate_limit"]["tp"] == 1
    assert m["per_type"]["stale_memory"]["fp"] == 1
    assert m["per_type"]["budget_exceeded"]["fp"] == 1
    assert m["per_type"]["retrieval_miss"]["fn"] == 0
    assert m["false_positive_pairs"] == 2
    assert m["predicted_pairs"] == 4
    assert m["false_positive_rate"] == 0.5
    assert m["localization_accuracy"] == 0.5
    assert m["controls_with_findings"] == 1


def test_full_run_completes_without_errors(tmp_path: Path) -> None:
    result = run_evaluation(tmp_path / "out", tmp_path / "work")
    assert result["metrics"]["cases_total"] == len(load_labels(LABELS_PATH))
    assert result["metrics"]["cases_errors"] == 0
    assert (tmp_path / "out" / "last-run.md").exists()
    assert (tmp_path / "out" / "last-run.json").exists()
