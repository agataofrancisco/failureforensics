"""Formato JSON simplificado (documentado em docs/architecture.md).

{"format": "simple",
 "traces": [{"trace_id": "t1", "service": "minirag",
             "spans": [{"span_id": "s1", "parent_id": null, "name": "retrieve",
                        "kind": "retrieve", "status": "ok",
                        "start_ms": 0, "end_ms": 12.5,
                        "attributes": {"retrieved_count": 0}}]}]}
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from failureforensics.ingest.types import IngestError, ParsedSpan, ParsedTrace

_ID_PATTERN = r"^[A-Za-z0-9_.:\-]{1,64}$"


class SimpleSpan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    span_id: str = Field(pattern=_ID_PATTERN)
    parent_id: str | None = Field(default=None, pattern=_ID_PATTERN)
    name: str = Field(min_length=1, max_length=256)
    kind: str | None = Field(default=None, max_length=64)
    status: Literal["ok", "error", "unset"] = "unset"
    status_message: str = Field(default="", max_length=1024)
    start_ms: float = Field(ge=0)
    end_ms: float = Field(ge=0)
    attributes: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _ordered(self) -> SimpleSpan:
        if self.end_ms < self.start_ms:
            raise ValueError("end_ms é anterior a start_ms")
        return self

    @field_validator("attributes")
    @classmethod
    def _limit_attributes(cls, value: dict[str, Any]) -> dict[str, Any]:
        if len(value) > 200:
            raise ValueError("demasiados atributos (máximo 200)")
        return value


class SimpleTrace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trace_id: str = Field(pattern=_ID_PATTERN)
    service: str | None = Field(default=None, max_length=128)
    spans: list[SimpleSpan] = Field(min_length=1, max_length=5000)


class SimpleImport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: Literal["simple"]
    traces: list[SimpleTrace] = Field(min_length=1, max_length=500)


def parse_simple(payload: dict[str, Any]) -> list[ParsedTrace]:
    try:
        body = SimpleImport.model_validate(payload)
    except ValidationError as exc:
        errors = [
            f"{'/'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in exc.errors()[:20]
        ]
        raise IngestError(errors) from exc

    traces: list[ParsedTrace] = []
    seen_traces: set[str] = set()
    for trace in body.traces:
        if trace.trace_id in seen_traces:
            raise IngestError([f"trace_id duplicado no pedido: {trace.trace_id}"])
        seen_traces.add(trace.trace_id)
        span_ids = [s.span_id for s in trace.spans]
        if len(set(span_ids)) != len(span_ids):
            raise IngestError([f"spanId duplicado no trace {trace.trace_id}"])
        spans = tuple(_to_parsed(span) for span in trace.spans)
        traces.append(
            ParsedTrace(
                trace_id=trace.trace_id,
                service=trace.service or _service_from_spans(trace),
                spans=spans,
            )
        )
    return traces


def _to_parsed(span: SimpleSpan) -> ParsedSpan:
    attrs = dict(span.attributes)
    if span.kind and "ff.kind" not in attrs:
        attrs["ff.kind"] = span.kind
    return ParsedSpan(
        span_id=span.span_id,
        parent_id=span.parent_id,
        name=span.name,
        raw_kind=span.kind or "",
        status=span.status,
        status_message=span.status_message,
        start_ns=round(span.start_ms * 1_000_000),
        end_ns=round(span.end_ms * 1_000_000),
        attributes=attrs,
    )


def _service_from_spans(trace: SimpleTrace) -> str:
    for span in trace.spans:
        value = span.attributes.get("ff.service")
        if isinstance(value, str) and value:
            return value
    return "unknown"
