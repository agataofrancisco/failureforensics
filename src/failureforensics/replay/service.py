"""Replay em sandbox: reexecuta o input sintético do incidente e liga o novo trace ao incidente.

Garantias:
- só reproduz input com `replay_input.synthetic=true` e sem marcadores de redacção;
- o alvo corre com `sandbox=True`: tools mutáveis são stubs e `external_effects` tem de ser 0;
- o trace do replay entra na base pelo mesmo pipeline de importação (redacção incluída).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from failureforensics.ingest.importer import import_payload
from failureforensics.model import TraceView
from failureforensics.models import ReplayRow
from failureforensics.replay.eligibility import check_replayable
from failureforensics.rules import evaluate
from failureforensics.semantic import SemanticMap
from failureforensics.store.repository import load_trace
from targets import TARGETS


@dataclass(frozen=True)
class ReplayOutcome:
    replay_id: str
    status: str
    reason: str
    reproduced: bool
    replay_trace_id: str | None
    external_effects: int
    replayed_types: tuple[str, ...]


def _faults_text(view: TraceView) -> str:
    root = view.root()
    raw = root.attr("faults") if root else None
    if not isinstance(raw, str) or raw == "none":
        return ""
    return ",".join(part for part in raw.split(",") if part)


def run_replay(
    session: Session,
    *,
    incident_id: str,
    source_trace: TraceView,
    original_types: set[str],
    semantic_map: SemanticMap,
) -> ReplayOutcome:
    replay_id = f"rpl_{uuid.uuid4().hex[:12]}"
    eligible, reason = check_replayable(source_trace)
    if not eligible:
        _save(
            session,
            replay_id,
            incident_id,
            source_trace.trace_id,
            None,
            "not_replayable",
            reason,
            False,
        )
        return ReplayOutcome(replay_id, "not_replayable", reason, False, None, 0, ())

    root = source_trace.root()
    service = root.service if root and root.service else source_trace.service
    runner = TARGETS.get(service)
    if runner is None:
        reason = f"alvo sem adaptador de replay: {service}"
        _save(
            session,
            replay_id,
            incident_id,
            source_trace.trace_id,
            None,
            "not_replayable",
            reason,
            False,
        )
        return ReplayOutcome(replay_id, "not_replayable", reason, False, None, 0, ())

    question = str(root.attr("replay_input"))
    try:
        result = runner(question, _faults_text(source_trace), sandbox=True)
    except ValueError as exc:  # falhas inválidas gravadas no trace: recusar, não rebentar
        reason = f"input de replay inválido para o alvo: {exc}"[:256]
        _save(
            session,
            replay_id,
            incident_id,
            source_trace.trace_id,
            None,
            "not_replayable",
            reason,
            False,
        )
        return ReplayOutcome(replay_id, "not_replayable", reason, False, None, 0, ())
    imported = import_payload(session, result.trace, source="replay", semantic_map=semantic_map)
    new_trace_id = imported[0].trace_id
    replay_view = load_trace(session, new_trace_id)
    replayed = tuple(sorted({f.type for f in evaluate(replay_view)})) if replay_view else ()
    reproduced = bool(original_types & set(replayed))
    _save(
        session,
        replay_id,
        incident_id,
        source_trace.trace_id,
        new_trace_id,
        "completed",
        "replay em sandbox",
        reproduced,
    )
    return ReplayOutcome(
        replay_id,
        "completed",
        "replay em sandbox",
        reproduced,
        new_trace_id,
        len(result.effects),
        replayed,
    )


def _save(
    session: Session,
    replay_id: str,
    incident_id: str,
    source_trace_id: str,
    replay_trace_id: str | None,
    status: str,
    reason: str,
    reproduced: bool,
) -> None:
    session.add(
        ReplayRow(
            id=replay_id,
            incident_id=incident_id,
            source_trace_id=source_trace_id,
            replay_trace_id=replay_trace_id,
            status=status,
            reason=reason,
            reproduced=reproduced,
        )
    )
    session.commit()
