"""Rotas de incidentes: listagem, detalhe, versões, feedback, replay, relatório e métricas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from failureforensics.api.app import get_session
from failureforensics.api.auth import Principal, require_role
from failureforensics.incidents import queries
from failureforensics.incidents.report import render_report
from failureforensics.incidents.timeline import compare, span_tree, timeline
from failureforensics.models import IncidentRow
from failureforensics.replay.service import run_replay
from failureforensics.store.repository import load_trace

router = APIRouter(tags=["incidents"])
Severity = Literal["low", "medium", "high"]


class FeedbackIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    diagnosis_id: str = Field(min_length=1, max_length=128)
    verdict: Literal["false_positive", "confirmed"]
    comment: str = Field(default="", max_length=512)


def _not_found(exc: Exception) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"não encontrado: {exc}")


@router.get("/incidents")
def list_incidents(
    type: str | None = Query(default=None, max_length=64),
    severity: Severity | None = None,
    service: str | None = Query(default=None, max_length=128),
    since: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _principal: Principal = require_role("viewer"),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    filters = queries.IncidentFilters(
        primary_type=type,
        severity=severity,
        service=service,
        since=since,
        limit=limit,
        offset=offset,
    )
    return queries.list_incidents(session, filters)


@router.get("/incidents/compare")
def compare_traces(
    good: str = Query(min_length=1, max_length=128),
    bad: str = Query(min_length=1, max_length=128),
    _principal: Principal = require_role("viewer"),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    good_view = load_trace(session, good)
    bad_view = load_trace(session, bad)
    if good_view is None or bad_view is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "trace não encontrado")
    return compare(good_view, bad_view)


@router.get("/incidents/{incident_id}")
def get_incident(
    incident_id: str,
    _principal: Principal = require_role("viewer"),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    try:
        return queries.get_incident(session, incident_id)
    except queries.NotFoundError as exc:
        raise _not_found(exc) from exc


@router.get("/incidents/{incident_id}/detail")
def get_incident_detail(
    incident_id: str,
    _principal: Principal = require_role("viewer"),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    try:
        incident = queries.get_incident(session, incident_id)
    except queries.NotFoundError as exc:
        raise _not_found(exc) from exc
    view = load_trace(session, incident["trace_id"])
    return {
        "incident": incident,
        "tree": span_tree(view) if view else [],
        "timeline": timeline(view) if view else [],
    }


@router.get("/incidents/{incident_id}/versions/{number}")
def get_version(
    incident_id: str,
    number: int,
    _principal: Principal = require_role("viewer"),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    try:
        return queries.get_version(session, incident_id, number)
    except queries.NotFoundError as exc:
        raise _not_found(exc) from exc


@router.post("/incidents/{incident_id}/feedback", status_code=status.HTTP_201_CREATED)
def post_feedback(
    incident_id: str,
    body: FeedbackIn,
    principal: Principal = require_role("analyst"),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    try:
        return queries.record_feedback(
            session,
            incident_id,
            diagnosis_id=body.diagnosis_id,
            verdict=body.verdict,
            comment=body.comment,
            author=principal.actor,
        )
    except queries.NotFoundError as exc:
        raise _not_found(exc) from exc
    except queries.UnknownDiagnosisError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"diagnóstico desconhecido: {exc}") from exc


@router.post("/incidents/{incident_id}/replay")
def post_replay(
    incident_id: str,
    request: Request,
    _principal: Principal = require_role("analyst"),
    session: Session = Depends(get_session),
) -> JSONResponse:
    row = session.get(IncidentRow, incident_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "incidente não encontrado")
    view = load_trace(session, row.trace_id)
    if view is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "trace do incidente não encontrado")
    version = queries.get_incident(session, incident_id)
    original = {d["type"] for d in version["diagnoses"] if d.get("status", "active") == "active"}
    outcome = run_replay(
        session,
        incident_id=incident_id,
        source_trace=view,
        original_types=original,
        semantic_map=request.app.state.semantic_map,
    )
    body = {
        "replay_id": outcome.replay_id,
        "status": outcome.status,
        "reason": outcome.reason,
        "reproduced": outcome.reproduced,
        "replay_trace_id": outcome.replay_trace_id,
        "external_effects": outcome.external_effects,
        "replayed_types": list(outcome.replayed_types),
    }
    if outcome.status == "not_replayable":
        return JSONResponse(body, status_code=status.HTTP_409_CONFLICT)
    return JSONResponse(body, status_code=status.HTTP_201_CREATED)


@router.get("/incidents/{incident_id}/report.md")
def get_report(
    incident_id: str,
    _principal: Principal = require_role("viewer"),
    session: Session = Depends(get_session),
) -> Response:
    try:
        incident = queries.get_incident(session, incident_id)
    except queries.NotFoundError as exc:
        raise _not_found(exc) from exc
    view = load_trace(session, incident["trace_id"])
    if view is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "trace do incidente não encontrado")
    markdown = render_report(
        incident=incident, view=view, diagnoses=incident["diagnoses"], summary=incident["summary"]
    )
    return Response(content=markdown, media_type="text/markdown; charset=utf-8")


@router.get("/metrics")
def get_metrics(
    _principal: Principal = require_role("viewer"),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    return queries.metrics(session)
