"""Pipeline de importação: parse -> redacção -> tipo semântico -> árvore -> persistência.

Nada é escrito se qualquer trace do pedido for inválido (parse é tudo-ou-nada).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from failureforensics.ingest.otlp import parse_otlp
from failureforensics.ingest.simple import parse_simple
from failureforensics.ingest.types import IngestError, ParsedTrace
from failureforensics.model import Span, TraceView, build_trace
from failureforensics.models import IncidentRow
from failureforensics.redaction.policy import redact_attributes, redact_text
from failureforensics.semantic import SemanticMap
from failureforensics.store.repository import TraceExistsError, save_trace

AfterPersist = Callable[[Session, TraceView], str | None]


class DuplicateTraceError(IngestError):
    """Um trace do pedido já existe na base de dados (HTTP 409)."""


@dataclass(frozen=True)
class ImportedTrace:
    trace_id: str
    span_count: int
    incomplete: bool
    redactions: int
    incident_id: str | None = None
    primary_type: str | None = None


def detect_format(payload: Mapping[str, Any]) -> list[ParsedTrace]:
    if "resourceSpans" in payload:
        return parse_otlp(payload)
    if payload.get("format") == "simple" or "traces" in payload:
        return parse_simple(dict(payload))
    raise IngestError(
        ["formato não reconhecido: esperado OTLP JSON (resourceSpans) ou formato simple"]
    )


def normalize(parsed: ParsedTrace, semantic_map: SemanticMap) -> TraceView:
    """Redige tudo antes de construir o modelo interno."""
    total = 0
    service, hits = redact_text(parsed.service)
    total += hits
    spans: list[Span] = []
    for item in parsed.spans:
        attrs, attr_hits = redact_attributes(item.attributes)
        name, name_hits = redact_text(item.name)
        message, msg_hits = redact_text(item.status_message)
        raw_kind, kind_hits = redact_text(item.raw_kind)
        total += attr_hits + name_hits + msg_hits + kind_hits
        spans.append(
            Span(
                trace_id=parsed.trace_id,
                span_id=item.span_id,
                parent_id=item.parent_id,
                name=name,
                kind=semantic_map.resolve(name, attrs),
                raw_kind=raw_kind,
                status=item.status,
                status_message=message,
                start_ns=item.start_ns,
                end_ns=item.end_ns,
                service=_span_service(attrs, service),
                attributes=attrs,
                redactions=attr_hits + name_hits + msg_hits,
            )
        )
    return build_trace(parsed.trace_id, spans, service=service, redactions=total)


def import_payload(
    session: Session,
    payload: Mapping[str, Any],
    *,
    source: str,
    semantic_map: SemanticMap,
    after_persist: AfterPersist | None = None,
) -> list[ImportedTrace]:
    parsed_traces = detect_format(payload)
    views = [normalize(parsed, semantic_map) for parsed in parsed_traces]
    results: list[ImportedTrace] = []
    try:
        for view in views:
            try:
                save_trace(session, view, source)
            except TraceExistsError as exc:
                raise DuplicateTraceError([f"trace já importado: {exc.trace_id}"]) from exc
            incident_id, primary = (None, None)
            if after_persist is not None:
                incident_id = after_persist(session, view)
                primary = _primary_type_for(session, incident_id)
            results.append(
                ImportedTrace(
                    trace_id=view.trace_id,
                    span_count=len(view.spans),
                    incomplete=view.incomplete,
                    redactions=view.redactions,
                    incident_id=incident_id,
                    primary_type=primary,
                )
            )
        session.commit()
    except Exception:
        session.rollback()
        raise
    return results


def _span_service(attrs: dict[str, Any], default: str) -> str:
    value = attrs.get("ff.service")
    return value if isinstance(value, str) and value else default


def _primary_type_for(session: Session, incident_id: str | None) -> str | None:
    if incident_id is None:
        return None
    row = session.get(IncidentRow, incident_id)
    return row.primary_type if row is not None else None
