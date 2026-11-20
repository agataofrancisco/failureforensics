"""POST /traces/import: importa OTLP/JSON ou o formato simple."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from failureforensics.api.app import get_session
from failureforensics.api.auth import Principal, require_role
from failureforensics.ingest.importer import DuplicateTraceError, import_payload
from failureforensics.ingest.types import IngestError

router = APIRouter(tags=["traces"])


@router.post("/traces/import", status_code=status.HTTP_201_CREATED)
async def import_traces(
    request: Request,
    principal: Principal = require_role("analyst"),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    cfg = request.app.state.settings
    raw = await request.body()
    if len(raw) > cfg.max_import_bytes:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "pedido acima do limite")
    try:
        payload = json.loads(raw)
    except (ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"JSON inválido: {exc}") from exc
    if not isinstance(payload, dict):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "o corpo tem de ser um objecto JSON"
        )

    try:
        results = import_payload(
            session,
            payload,
            source="import",
            semantic_map=request.app.state.semantic_map,
            after_persist=request.app.state.after_persist,
        )
    except DuplicateTraceError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail={"errors": exc.errors}) from exc
    except IngestError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"message": "payload inválido", "errors": exc.errors},
        ) from exc
    return {
        "imported_by": principal.actor,
        "traces": [
            {
                "trace_id": r.trace_id,
                "span_count": r.span_count,
                "incomplete": r.incomplete,
                "redactions": r.redactions,
                "incident_id": r.incident_id,
                "primary_type": r.primary_type,
            }
            for r in results
        ],
    }
