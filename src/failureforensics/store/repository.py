"""Leitura e escrita de traces. Recebe só dados já redigidos."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from failureforensics.model import Span, TraceView
from failureforensics.models import SpanRow, TraceRow


class TraceExistsError(ValueError):
    def __init__(self, trace_id: str) -> None:
        self.trace_id = trace_id
        super().__init__(f"trace já importado: {trace_id}")


def save_trace(session: Session, view: TraceView, source: str) -> None:
    if session.get(TraceRow, view.trace_id) is not None:
        raise TraceExistsError(view.trace_id)
    session.add(
        TraceRow(
            trace_id=view.trace_id,
            service=view.service,
            source=source,
            incomplete=view.incomplete,
            span_count=len(view.spans),
            redactions=view.redactions,
        )
    )
    # Sem relationship() o SQLAlchemy não ordena os INSERTs: o trace tem de existir antes dos spans.
    session.flush()
    for span in view.spans:
        session.add(
            SpanRow(
                trace_id=view.trace_id,
                span_id=span.span_id,
                parent_id=span.parent_id,
                name=span.name,
                kind=span.kind,
                raw_kind=span.raw_kind,
                status=span.status,
                status_message=span.status_message,
                start_ns=span.start_ns,
                end_ns=span.end_ns,
                depth=span.depth,
                orphan=span.orphan,
                service=span.service,
                attributes=dict(span.attributes),
            )
        )
    session.flush()


def load_trace(session: Session, trace_id: str) -> TraceView | None:
    row = session.get(TraceRow, trace_id)
    if row is None:
        return None
    rows = session.scalars(
        select(SpanRow)
        .where(SpanRow.trace_id == trace_id)
        .order_by(SpanRow.start_ns, SpanRow.span_id)
    ).all()
    spans = tuple(_to_span(r) for r in rows)
    return TraceView(
        trace_id=row.trace_id,
        service=row.service,
        spans=spans,
        incomplete=row.incomplete,
        redactions=row.redactions,
    )


def list_trace_rows(session: Session, limit: int = 100) -> list[TraceRow]:
    stmt = select(TraceRow).order_by(TraceRow.imported_at.desc()).limit(limit)
    return list(session.scalars(stmt).all())


def _to_span(row: SpanRow) -> Span:
    return Span(
        trace_id=row.trace_id,
        span_id=row.span_id,
        parent_id=row.parent_id,
        name=row.name,
        kind=row.kind,
        raw_kind=row.raw_kind,
        status=row.status,
        status_message=row.status_message,
        start_ns=row.start_ns,
        end_ns=row.end_ns,
        service=row.service,
        attributes=dict(row.attributes or {}),
        orphan=row.orphan,
        depth=row.depth,
    )
