"""Modelo interno de span e de trace. As regras só veem estes objectos, nunca OTLP cru."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from typing import Any

SEMANTIC_KINDS = (
    "ingest",
    "retrieve",
    "rerank",
    "generate",
    "verify",
    "tool_call",
    "approval",
    "route",
    "fallback",
    "other",
)


@dataclass(frozen=True)
class Span:
    trace_id: str
    span_id: str
    parent_id: str | None
    name: str
    kind: str
    raw_kind: str
    status: str
    status_message: str
    start_ns: int
    end_ns: int
    service: str
    attributes: dict[str, Any] = field(default_factory=dict)
    orphan: bool = False
    depth: int = 0
    redactions: int = 0

    @property
    def duration_ms(self) -> float:
        return max(0, self.end_ns - self.start_ns) / 1_000_000

    def attr(self, key: str, default: Any = None) -> Any:
        return self.attributes.get(key, default)


@dataclass(frozen=True)
class TraceView:
    trace_id: str
    service: str
    spans: tuple[Span, ...]
    incomplete: bool
    redactions: int = 0

    def by_id(self) -> dict[str, Span]:
        return {s.span_id: s for s in self.spans}

    def children(self) -> dict[str | None, list[Span]]:
        result: dict[str | None, list[Span]] = {}
        known = {s.span_id for s in self.spans}
        for span in self.spans:
            parent = span.parent_id if span.parent_id in known else None
            result.setdefault(parent, []).append(span)
        return result

    def roots(self) -> list[Span]:
        return self.children().get(None, [])

    def root(self) -> Span | None:
        roots = self.roots()
        return roots[0] if roots else None


SEQ_ATTR = "ff.seq"
_NO_SEQ = 1 << 62


def order_key(span: Span) -> tuple[int, int, int, str]:
    """Ordem temporal estável: início, fim, sequência de emissão (ff.seq) e, por fim, id."""
    seq = span.attributes.get(SEQ_ATTR)
    seq_value = seq if isinstance(seq, int) and not isinstance(seq, bool) else _NO_SEQ
    return (span.start_ns, span.end_ns, seq_value, span.span_id)


def build_trace(
    trace_id: str,
    spans: Iterable[Span],
    *,
    service: str | None = None,
    redactions: int = 0,
) -> TraceView:
    """Calcula profundidade, órfãos e ordem temporal.

    Pai inexistente ou ciclo: o span passa a raiz marcada como órfão (`orphan=True`).
    """
    # Ordem temporal; desempate pelo fim. Um route de duração zero fica antes do
    # irmão que começa no mesmo instante (ver docs/learn/06-falhas-aninhadas.md).
    items = sorted(spans, key=order_key)
    ids = {s.span_id for s in items}
    parents: dict[str, str | None] = {}
    orphan_ids: set[str] = set()
    for span in items:
        if span.parent_id is None:
            parents[span.span_id] = None
        elif span.parent_id in ids and span.parent_id != span.span_id:
            parents[span.span_id] = span.parent_id
        else:
            parents[span.span_id] = None
            orphan_ids.add(span.span_id)

    _break_cycles(parents, orphan_ids)
    depths = _compute_depths(parents)

    rebuilt = tuple(
        replace(
            s,
            parent_id=parents[s.span_id],
            orphan=s.orphan or s.span_id in orphan_ids,
            depth=depths[s.span_id],
        )
        for s in items
    )
    return TraceView(
        trace_id=trace_id,
        service=service or _first_service(rebuilt),
        spans=rebuilt,
        incomplete=any(s.orphan for s in rebuilt),
        redactions=redactions,
    )


def _break_cycles(parents: dict[str, str | None], orphan_ids: set[str]) -> None:
    acyclic: set[str] = set()
    for start in list(parents):
        path: list[str] = []
        on_path: set[str] = set()
        current: str | None = start
        while current is not None and current not in acyclic:
            if current in on_path:
                parents[current] = None
                orphan_ids.add(current)
                break
            on_path.add(current)
            path.append(current)
            current = parents[current]
        acyclic.update(path)


def _compute_depths(parents: dict[str, str | None]) -> dict[str, int]:
    depths: dict[str, int] = {}
    for start in parents:
        path: list[str] = []
        current: str | None = start
        while current is not None and current not in depths:
            path.append(current)
            current = parents[current]
        base = -1 if current is None else depths[current]
        for node in reversed(path):
            base += 1
            depths[node] = base
    return depths


def _first_service(spans: tuple[Span, ...]) -> str:
    for span in spans:
        if span.service and span.service != "unknown":
            return span.service
    return "unknown"
