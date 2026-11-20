"""Criação de incidentes a partir de traces importados (versão 1 com os diagnósticos)."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Sequence

from sqlalchemy.orm import Session

from failureforensics.config import Settings
from failureforensics.incidents.diagnosis import build_diagnoses, causal_chain
from failureforensics.model import TraceView
from failureforensics.models import IncidentRow, IncidentVersionRow
from failureforensics.replay.eligibility import check_replayable
from failureforensics.rules import RULESET_VERSION, Finding, evaluate
from failureforensics.rules.base import severity_for
from failureforensics.summary.mock import mock_summary
from failureforensics.summary.validator import validate_summary

Summarizer = Callable[[TraceView, Sequence[Finding]], str]
_SEVERITY_ORDER = {"low": 0, "medium": 1, "high": 2}


def new_incident_id() -> str:
    return f"inc_{uuid.uuid4().hex[:16]}"


def open_incident(
    session: Session,
    view: TraceView,
    *,
    summary_mode: str = "off",
    summarizer: Summarizer | None = None,
) -> str | None:
    """Corre as regras sobre o trace. Devolve o id do incidente, ou None se não há achados."""
    findings = evaluate(view)
    if not findings:
        return None
    incident_id = new_incident_id()
    replayable, _reason = check_replayable(view)
    diagnoses = build_diagnoses(findings, incident_id, replayable)
    severity = max((severity_for(f.score) for f in findings), key=lambda s: _SEVERITY_ORDER[s])
    row = IncidentRow(
        id=incident_id,
        trace_id=view.trace_id,
        primary_type=findings[0].type,
        severity=severity,
        service=view.service,
        status="open",
        current_version=1,
    )
    session.add(row)
    session.add(
        IncidentVersionRow(
            incident_id=incident_id,
            version=1,
            rules_version=RULESET_VERSION,
            reason="detecção inicial",
            diagnoses=diagnoses,
            chain=causal_chain(view, findings),
        )
    )
    if summary_mode != "off":
        text = (summarizer or mock_summary)(view, findings)
        known = {s.span_id for s in view.spans}
        checked, status = validate_summary(text, known)
        row.summary = checked
        row.summary_status = status
    session.flush()
    return incident_id


def hook_for(settings: Settings) -> Callable[[Session, TraceView], str | None]:
    """Função pós-persistência usada pela API e pelo CLI."""

    def hook(session: Session, view: TraceView) -> str | None:
        return open_incident(session, view, summary_mode=settings.summary_mode)

    return hook
