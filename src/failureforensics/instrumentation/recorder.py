"""Exportador em memória que codifica OTLP/JSON, redigindo ANTES de escrever em disco."""

from __future__ import annotations

import json
import threading
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult
from opentelemetry.trace import SpanKind, StatusCode, format_span_id, format_trace_id

from failureforensics.redaction.policy import redact_attributes, redact_text

_OTLP_KIND = {
    SpanKind.INTERNAL: 1,
    SpanKind.SERVER: 2,
    SpanKind.CLIENT: 3,
    SpanKind.PRODUCER: 4,
    SpanKind.CONSUMER: 5,
}
_OTLP_STATUS = {StatusCode.UNSET: 0, StatusCode.OK: 1, StatusCode.ERROR: 2}


class TraceRecorder(SpanExporter):
    def __init__(self) -> None:
        self._spans: list[ReadableSpan] = []
        self._lock = threading.Lock()

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        with self._lock:
            self._spans.extend(spans)
        return SpanExportResult.SUCCESS

    def shutdown(self) -> None:
        return None

    def force_flush(self, timeout_millis: int = 30_000) -> bool:
        return True

    def to_otlp(self) -> dict[str, Any]:
        """ExportTraceServiceRequest em JSON, agrupado por service.name."""
        with self._lock:
            spans = list(self._spans)
        by_service: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for sequence, span in enumerate(spans):
            service = str(span.resource.attributes.get("service.name", "unknown"))
            by_service[service].append(encode_span(span, sequence))
        return {
            "resourceSpans": [
                {
                    "resource": {
                        "attributes": [_kv("service.name", service)],
                    },
                    "scopeSpans": [{"scope": {"name": "failureforensics.sdk"}, "spans": items}],
                }
                for service, items in by_service.items()
            ]
        }

    def write(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_otlp(), ensure_ascii=False, indent=2), encoding="utf-8")
        return path


def encode_span(span: ReadableSpan, sequence: int = 0) -> dict[str, Any]:
    ctx = span.get_span_context()
    if ctx is None:  # pragma: no cover - SDK sempre define contexto em spans terminados
        raise ValueError("span sem contexto")
    name, _ = redact_text(span.name)
    message, _ = redact_text(span.status.description or "")
    attrs, _ = redact_attributes(dict(span.attributes or {}))
    # Ordem de fim no processo: desempata spans com o mesmo instante (ver model.order_key).
    attrs["ff.seq"] = sequence
    encoded: dict[str, Any] = {
        "traceId": format_trace_id(ctx.trace_id),
        "spanId": format_span_id(ctx.span_id),
        "name": name,
        "kind": _OTLP_KIND.get(span.kind, 1),
        "startTimeUnixNano": str(span.start_time or 0),
        "endTimeUnixNano": str(span.end_time or 0),
        "attributes": [_kv(key, value) for key, value in attrs.items() if value is not None],
        "status": {"code": _OTLP_STATUS.get(span.status.status_code, 0), "message": message},
    }
    if span.parent is not None:
        encoded["parentSpanId"] = format_span_id(span.parent.span_id)
    return encoded


def _kv(key: str, value: Any) -> dict[str, Any]:
    return {"key": key, "value": _any_value(value)}


def _any_value(value: Any) -> dict[str, Any]:
    if isinstance(value, bool):
        return {"boolValue": value}
    if isinstance(value, int):
        return {"intValue": str(value)}
    if isinstance(value, float):
        return {"doubleValue": value}
    return {"stringValue": str(value)}


def new_pipeline(service: str) -> tuple[TracerProvider, TraceRecorder]:
    """Cria um TracerProvider isolado (sem estado global) ligado a um recorder."""
    provider = TracerProvider(resource=Resource.create({"service.name": service}))
    recorder = TraceRecorder()
    provider.add_span_processor(SimpleSpanProcessor(recorder))
    return provider, recorder
