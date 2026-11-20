"""SDK de instrumentação de exemplo para RAG, agentes e gateway.

Cada passo cria um span OpenTelemetry com `ff.kind` e `ff.service` e atributos validados
pelas convenções. Chaves com pontos passam como `set({"http.status_code": 429})` ou, em
kwargs, com `__` no lugar de `.` (`http__status_code=429`).
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any

from opentelemetry.sdk.trace import Span, TracerProvider
from opentelemetry.trace import Status, StatusCode

from failureforensics.instrumentation.conventions import (
    ATTR_KIND,
    ATTR_SERVICE,
    check_attribute,
    check_kind,
)


class StepSpan:
    """Envolve um span activo com validação das convenções."""

    def __init__(self, span: Span) -> None:
        self._span = span

    @property
    def span(self) -> Span:
        return self._span

    def set(self, attrs: Mapping[str, Any] | None = None, **kwargs: Any) -> StepSpan:
        merged: dict[str, Any] = dict(attrs or {})
        for key, value in kwargs.items():
            merged[key.replace("__", ".")] = value
        for key, value in merged.items():
            checked = check_attribute(key, value)
            if checked is not None:
                self._span.set_attribute(key, checked)
        return self

    def ok(self) -> StepSpan:
        self._span.set_status(Status(StatusCode.OK))
        return self

    def fail(self, error_type: str, message: str = "") -> StepSpan:
        """Marca o passo como erro com `error.type` (ex.: `timeout`, `permission_denied`)."""
        self.set({"error.type": error_type})
        self._span.set_status(Status(StatusCode.ERROR, message[:200]))
        return self


class Forensics:
    def __init__(self, provider: TracerProvider, service: str) -> None:
        self.service = service
        self._tracer = provider.get_tracer("failureforensics.sdk")

    @contextmanager
    def step(
        self,
        kind: str,
        name: str,
        attrs: Mapping[str, Any] | None = None,
        **kwargs: Any,
    ) -> Iterator[StepSpan]:
        check_kind(kind)
        with self._tracer.start_as_current_span(name) as span:
            span.set_attribute(ATTR_KIND, kind)
            span.set_attribute(ATTR_SERVICE, self.service)
            step = StepSpan(span).set(attrs, **kwargs)
            yield step

    def ingest(self, name: str = "ingest", attrs: Mapping[str, Any] | None = None, **kw: Any):
        return self.step("ingest", name, attrs, **kw)

    def retrieve(self, name: str = "retrieve", attrs: Mapping[str, Any] | None = None, **kw: Any):
        return self.step("retrieve", name, attrs, **kw)

    def rerank(self, name: str = "rerank", attrs: Mapping[str, Any] | None = None, **kw: Any):
        return self.step("rerank", name, attrs, **kw)

    def generate(self, name: str = "generate", attrs: Mapping[str, Any] | None = None, **kw: Any):
        return self.step("generate", name, attrs, **kw)

    def verify(self, name: str = "verify", attrs: Mapping[str, Any] | None = None, **kw: Any):
        return self.step("verify", name, attrs, **kw)

    def tool_call(self, name: str, attrs: Mapping[str, Any] | None = None, **kw: Any):
        return self.step("tool_call", name, attrs, **kw)

    def approval(self, name: str = "approval", attrs: Mapping[str, Any] | None = None, **kw: Any):
        return self.step("approval", name, attrs, **kw)

    def route(self, name: str = "route", attrs: Mapping[str, Any] | None = None, **kw: Any):
        return self.step("route", name, attrs, **kw)

    def fallback(self, name: str = "fallback", attrs: Mapping[str, Any] | None = None, **kw: Any):
        return self.step("fallback", name, attrs, **kw)
