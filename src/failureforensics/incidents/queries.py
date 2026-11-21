"""Consultas e alterações de incidentes: listagem com filtros, versões, feedback e métricas."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from failureforensics.models import (
    FeedbackRow,
    IncidentRow,
    IncidentVersionRow,
    ReplayRow,
    TraceRow,
)

VERDICTS = {"false_positive": "dismissed", "confirmed": "confirmed"}


class NotFoundError(LookupError):
    pass


class UnknownDiagnosisError(ValueError):
    pass


@dataclass(frozen=True)
class IncidentFilters:
    primary_type: str | None = None
    severity: str | None = None
    service: str | None = None
    since: datetime | None = None
    limit: int = 50
    offset: int = 0


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _version(session: Session, incident_id: str, number: int) -> IncidentVersionRow | None:
    return session.get(IncidentVersionRow, (incident_id, number))


def _current_version(session: Session, row: IncidentRow) -> IncidentVersionRow:
    version = _version(session, row.id, row.current_version)
    if version is None:  # pragma: no cover - invariante: a versão actual existe sempre
        raise NotFoundError(f"versão em falta: {row.id}")
    return version


def _active_types(diagnoses: list[dict[str, Any]]) -> set[str]:
    return {d["type"] for d in diagnoses if d.get("status", "active") == "active"}


def list_incidents(session: Session, filters: IncidentFilters) -> dict[str, Any]:
    stmt = select(IncidentRow).order_by(IncidentRow.created_at.desc(), IncidentRow.id)
    if filters.severity:
        stmt = stmt.where(IncidentRow.severity == filters.severity)
    if filters.service:
        stmt = stmt.where(IncidentRow.service == filters.service)
    rows = list(session.scalars(stmt).all())
    if filters.since is not None:
        cutoff = _aware(filters.since)
        rows = [r for r in rows if _aware(r.created_at) >= cutoff]
    if filters.primary_type:
        rows = [
            r
            for r in rows
            if filters.primary_type in _active_types(_current_version(session, r).diagnoses)
        ]
    total = len(rows)
    page = rows[filters.offset : filters.offset + filters.limit]
    return {
        "total": total,
        "items": [_summary(r) for r in page],
        "limit": filters.limit,
        "offset": filters.offset,
    }


def _summary(row: IncidentRow) -> dict[str, Any]:
    return {
        "id": row.id,
        "trace_id": row.trace_id,
        "primary_type": row.primary_type,
        "severity": row.severity,
        "service": row.service,
        "status": row.status,
        "current_version": row.current_version,
        "summary_status": row.summary_status,
        "created_at": _aware(row.created_at).isoformat(),
    }


def get_incident(session: Session, incident_id: str) -> dict[str, Any]:
    row = session.get(IncidentRow, incident_id)
    if row is None:
        raise NotFoundError(incident_id)
    version = _current_version(session, row)
    versions = session.scalars(
        select(IncidentVersionRow)
        .where(IncidentVersionRow.incident_id == incident_id)
        .order_by(IncidentVersionRow.version)
    ).all()
    replays = session.scalars(
        select(ReplayRow).where(ReplayRow.incident_id == incident_id).order_by(ReplayRow.created_at)
    ).all()
    return {
        **_summary(row),
        "summary": row.summary,
        "diagnoses": version.diagnoses,
        "chain": version.chain,
        "versions": [
            {
                "version": v.version,
                "rules_version": v.rules_version,
                "reason": v.reason,
                "created_at": _aware(v.created_at).isoformat(),
            }
            for v in versions
        ],
        "replays": [_replay_dict(r) for r in replays],
    }


def get_version(session: Session, incident_id: str, number: int) -> dict[str, Any]:
    version = _version(session, incident_id, number)
    if version is None:
        raise NotFoundError(f"{incident_id} v{number}")
    return {
        "incident_id": incident_id,
        "version": version.version,
        "rules_version": version.rules_version,
        "reason": version.reason,
        "diagnoses": version.diagnoses,
        "chain": version.chain,
    }


def record_feedback(
    session: Session,
    incident_id: str,
    *,
    diagnosis_id: str,
    verdict: str,
    comment: str,
    author: str,
) -> dict[str, Any]:
    """Cria uma nova versão com o diagnóstico marcado. A versão anterior mantém-se consultável."""
    row = session.get(IncidentRow, incident_id)
    if row is None:
        raise NotFoundError(incident_id)
    current = _current_version(session, row)
    diagnoses = [dict(d) for d in current.diagnoses]
    target = next((d for d in diagnoses if d["id"] == diagnosis_id), None)
    if target is None:
        raise UnknownDiagnosisError(diagnosis_id)
    new_status = VERDICTS[verdict]
    target["status"] = new_status
    new_number = row.current_version + 1
    session.add(
        IncidentVersionRow(
            incident_id=incident_id,
            version=new_number,
            rules_version=current.rules_version,
            reason=f"feedback {verdict} em {diagnosis_id} por {author}"[:256],
            diagnoses=diagnoses,
            chain=list(current.chain),
        )
    )
    session.add(
        FeedbackRow(
            incident_id=incident_id,
            diagnosis_id=diagnosis_id,
            diagnosis_type=target["type"],
            verdict=verdict,
            comment=comment[:512],
            author=author[:128],
        )
    )
    row.current_version = new_number
    statuses = {d.get("status", "active") for d in diagnoses}
    row.status = (
        "dismissed"
        if statuses == {"dismissed"}
        else ("confirmed" if statuses == {"confirmed"} else "open")
    )
    session.commit()
    return {
        "incident_id": incident_id,
        "version": new_number,
        "diagnosis_id": diagnosis_id,
        "status": new_status,
    }


def metrics(session: Session) -> dict[str, Any]:
    traces = session.scalar(select(func.count()).select_from(TraceRow)) or 0
    incidents = session.scalars(select(IncidentRow)).all()
    by_type: dict[str, int] = {}
    for row in incidents:
        if row.primary_type:
            by_type[row.primary_type] = by_type.get(row.primary_type, 0) + 1
    fp = (
        session.scalar(
            select(func.count())
            .select_from(FeedbackRow)
            .where(FeedbackRow.verdict == "false_positive")
        )
        or 0
    )
    confirmed = (
        session.scalar(
            select(func.count()).select_from(FeedbackRow).where(FeedbackRow.verdict == "confirmed")
        )
        or 0
    )
    replays = session.scalars(select(ReplayRow)).all()
    completed = [r for r in replays if r.status == "completed"]
    reproduced = [r for r in completed if r.reproduced]
    return {
        "traces_total": traces,
        "incidents_total": len(incidents),
        "incidents_by_primary_type": by_type,
        "feedback": {"false_positive": fp, "confirmed": confirmed},
        "false_positive_rate": round(fp / (fp + confirmed), 3) if fp + confirmed else None,
        "replays_total": len(replays),
        "replays_completed": len(completed),
        "replays_not_replayable": sum(1 for r in replays if r.status == "not_replayable"),
        "reproduction_rate": round(len(reproduced) / len(completed), 3) if completed else None,
    }


def _replay_dict(row: ReplayRow) -> dict[str, Any]:
    return {
        "id": row.id,
        "status": row.status,
        "reason": row.reason,
        "reproduced": row.reproduced,
        "replay_trace_id": row.replay_trace_id,
        "source_trace_id": row.source_trace_id,
    }
