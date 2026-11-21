"""Runner da avaliação: importa cada cenário, compara com o label e calcula as métricas.

Tudo corre em SQLite temporário, com os mini-alvos em modo mock. Os tempos são de laboratório.
"""

from __future__ import annotations

import json
import platform
import statistics
import subprocess
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from failureforensics.config import Settings
from failureforensics.db import make_engine, make_session_factory
from failureforensics.evaluation.faults import load_labels
from failureforensics.evaluation.report import render_markdown
from failureforensics.incidents import queries
from failureforensics.incidents.service import hook_for
from failureforensics.ingest.importer import import_payload
from failureforensics.replay.service import run_replay
from failureforensics.rules import RULESET_VERSION
from failureforensics.semantic import load_semantic_map
from failureforensics.store.repository import load_trace
from targets import TARGETS

ROOT = Path(__file__).resolve().parents[3]
LABELS_PATH = ROOT / "datasets" / "faults" / "labels.json"


@dataclass
class CaseResult:
    id: str
    category: str
    unseen: bool
    expected_types: list[str]
    predicted_types: list[str]
    expected_primary: str | None
    predicted_primary: str | None
    primary_span_ok: bool | None
    exact_match: bool
    incident_id: str | None
    replay_status: str | None
    reproduced: bool | None
    lab_ms: float
    error: str | None = None


def build_payload(label: dict[str, Any]) -> dict[str, Any]:
    result = TARGETS[label["target"]](
        label["question"], label["faults"] or None, scenario=label["id"]
    )
    payload = result.trace
    if label.get("mutation") == "drop_root":
        spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
        payload["resourceSpans"][0]["scopeSpans"][0]["spans"] = [
            s for s in spans if s["name"] != "request"
        ]
    return payload


def _git(args: list[str]) -> str:
    try:
        out = subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=10, check=False
        )
        return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def git_snapshot() -> dict[str, Any]:
    commit = _git(["rev-parse", "--short", "HEAD"]) or "unknown"
    dirty = bool(_git(["status", "--porcelain", "--", "src", "targets", "config", "datasets"]))
    return {"commit": commit, "dirty_worktree": dirty}


def evaluate_case(
    session: Session,
    label: dict[str, Any],
    semantic_map,
    settings: Settings,
) -> CaseResult:
    expected = list(label["expected_types"])
    base = dict(
        id=label["id"],
        category=label["category"],
        unseen=bool(label.get("unseen")),
        expected_types=expected,
        expected_primary=label.get("expected_primary"),
    )
    start = time.perf_counter()
    try:
        payload = build_payload(label)
        (imported,) = import_payload(
            session,
            payload,
            source="eval",
            semantic_map=semantic_map,
            after_persist=hook_for(settings),
        )
    except Exception as exc:  # noqa: BLE001 - registar o erro do caso, não parar a suite
        lab_ms = (time.perf_counter() - start) * 1000
        return CaseResult(
            **base,
            predicted_types=[],
            predicted_primary=None,
            primary_span_ok=None,
            exact_match=False,
            incident_id=None,
            replay_status=None,
            reproduced=None,
            lab_ms=round(lab_ms, 3),
            error=f"{type(exc).__name__}: {exc}"[:200],
        )

    predicted: list[str] = []
    detect_ms = 0.0
    primary_type: str | None = None
    primary_span_ok: bool | None = None
    replay_status: str | None = None
    reproduced: bool | None = None
    if imported.incident_id:
        detail = queries.get_incident(session, imported.incident_id)
        active = [d for d in detail["diagnoses"] if d.get("status", "active") == "active"]
        predicted = sorted({d["type"] for d in active})
        primary_type = active[0]["type"] if active else None
        primary_span_ok = _primary_span_matches(session, imported.trace_id, active, label)
        detect_ms = (time.perf_counter() - start) * 1000
        if expected:
            outcome = run_replay(
                session,
                incident_id=imported.incident_id,
                source_trace=load_trace(session, imported.trace_id),
                original_types=set(predicted),
                semantic_map=semantic_map,
            )
            replay_status = outcome.status
            reproduced = outcome.reproduced if outcome.status == "completed" else None
    # Tempo de importação + detecção (sem replay), por definição do relatório.
    lab_ms_value = round(
        detect_ms if imported.incident_id else (time.perf_counter() - start) * 1000, 3
    )
    return CaseResult(
        **base,
        predicted_types=predicted,
        predicted_primary=primary_type,
        primary_span_ok=primary_span_ok,
        exact_match=sorted(expected) == predicted,
        incident_id=imported.incident_id,
        replay_status=replay_status,
        reproduced=reproduced,
        lab_ms=lab_ms_value,
    )


def _primary_span_matches(
    session: Session, trace_id: str, active: list[dict[str, Any]], label: dict[str, Any]
) -> bool | None:
    expected_span = label.get("expected_span")
    if expected_span is None or not active:
        return None
    view = load_trace(session, trace_id)
    if view is None:
        return False
    span = view.by_id().get(active[0]["span_ids"][0])
    if span is None or span.name != expected_span:
        return False
    for key, value in (label.get("expected_attrs") or {}).items():
        if span.attr(key) != value:
            return False
    return True


def run_evaluation(out_dir: Path, workdir: Path, labels_path: Path = LABELS_PATH) -> dict[str, Any]:
    labels = load_labels(labels_path)
    workdir.mkdir(parents=True, exist_ok=True)
    db_path = workdir / "eval.db"
    if db_path.exists():
        db_path.unlink()
    settings = Settings(
        database_url=f"sqlite:///{db_path.as_posix()}",
        semantic_map_path=str(ROOT / "config" / "semantic_map.yaml"),
        summary_mode="off",
    )
    engine = make_engine(settings.database_url)
    session = make_session_factory(engine)()
    semantic_map = load_semantic_map(settings.semantic_map_path)
    try:
        cases = [evaluate_case(session, label, semantic_map, settings) for label in labels]
    finally:
        session.close()
        engine.dispose()

    metrics = compute_metrics(cases)
    meta = {
        "generated_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "rules_version": RULESET_VERSION,
        "labels_file": str(labels_path.relative_to(ROOT)).replace("\\", "/"),
        "scenario_count": len(cases),
        "python": platform.python_version(),
        "environment": (
            "mock determinista, sem Docker, sem provider real; "
            "tempos = tarefas controladas de laboratório"
        ),
        **git_snapshot(),
    }
    result = {"metadata": meta, "metrics": metrics, "cases": [c.__dict__ for c in cases]}
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "last-run.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (out_dir / "last-run.md").write_text(render_markdown(result), encoding="utf-8")
    return result


def compute_metrics(cases: list[CaseResult]) -> dict[str, Any]:
    counts: dict[str, dict[str, int]] = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
    predicted_pairs = 0
    false_pairs = 0
    for case in cases:
        expected = set(case.expected_types)
        predicted = set(case.predicted_types)
        for kind in expected | predicted:
            if kind in expected and kind in predicted:
                counts[kind]["tp"] += 1
            elif kind in predicted:
                counts[kind]["fp"] += 1
            else:
                counts[kind]["fn"] += 1
        predicted_pairs += len(predicted)
        false_pairs += len(predicted - expected)

    per_type = {}
    for kind, c in sorted(counts.items()):
        tp, fp, fn = c["tp"], c["fp"], c["fn"]
        per_type[kind] = {
            **c,
            "precision": _ratio(tp, tp + fp),
            "recall": _ratio(tp, tp + fn),
        }

    located = [c for c in cases if c.expected_primary is not None and c.primary_span_ok is not None]
    controls = [c for c in cases if c.category == "control"]
    with_incident = [c for c in cases if c.incident_id]
    replayed = [c for c in cases if c.replay_status == "completed"]
    replay_refused = [c for c in cases if c.replay_status == "not_replayable"]
    lab = [c.lab_ms for c in cases if c.error is None]
    return {
        "cases_total": len(cases),
        "cases_errors": sum(1 for c in cases if c.error),
        "exact_match_rate": _ratio(sum(c.exact_match for c in cases), len(cases)),
        "per_type": per_type,
        "false_positive_pairs": false_pairs,
        "predicted_pairs": predicted_pairs,
        "false_positive_rate": _ratio(false_pairs, predicted_pairs),
        "controls_total": len(controls),
        "controls_with_findings": sum(1 for c in controls if c.predicted_types),
        "localization_accuracy": _ratio(sum(1 for c in located if c.primary_span_ok), len(located)),
        "localization_cases": len(located),
        "incidents_created": len(with_incident),
        "replays_completed": len(replayed),
        "replays_not_replayable": len(replay_refused),
        "reproduction_rate_over_incidents": _ratio(
            sum(1 for c in replayed if c.reproduced), len(with_incident)
        ),
        "lab_ms_median": round(statistics.median(lab), 3) if lab else None,
        "lab_ms_total": round(sum(lab), 3),
    }


def _ratio(num: int, den: int) -> float | None:
    return round(num / den, 3) if den else None
