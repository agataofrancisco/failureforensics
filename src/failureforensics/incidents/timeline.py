"""Vistas de trace para a API e para a UI: árvore de spans, timeline e comparação bom vs mau."""

from __future__ import annotations

import difflib
from typing import Any

from failureforensics.model import Span, TraceView, order_key

_COMPARABLE = (
    "status",
    "error.type",
    "retrieved_count",
    "unsupported_claims",
    "http.status_code",
    "attempt",
    "permission.granted",
    "budget.exceeded",
    "schema.valid",
    "abstained",
)


def span_summary(span: Span, origin_ns: int) -> dict[str, Any]:
    return {
        "span_id": span.span_id,
        "parent_id": span.parent_id,
        "name": span.name,
        "kind": span.kind,
        "status": span.status,
        "status_message": span.status_message,
        "depth": span.depth,
        "orphan": span.orphan,
        "start_offset_ms": round(max(0, span.start_ns - origin_ns) / 1_000_000, 3),
        "duration_ms": round(span.duration_ms, 3),
        "attributes": dict(span.attributes),
    }


def timeline(view: TraceView) -> list[dict[str, Any]]:
    origin = min((s.start_ns for s in view.spans), default=0)
    return [span_summary(s, origin) for s in view.spans]


def span_tree(view: TraceView) -> list[dict[str, Any]]:
    origin = min((s.start_ns for s in view.spans), default=0)
    children = view.children()

    def build(parent: str | None) -> list[dict[str, Any]]:
        nodes = []
        for span in children.get(parent, []):
            node = span_summary(span, origin)
            node["children"] = build(span.span_id)
            nodes.append(node)
        return nodes

    return build(None)


def compare(good: TraceView, bad: TraceView) -> dict[str, Any]:
    """Alinha as duas execuções por (tipo, nome) e lista as diferenças em cada par alinhado."""
    good_list, bad_list = _ordered(good), _ordered(bad)
    keys_good = [(s.kind, s.name) for s in good_list]
    keys_bad = [(s.kind, s.name) for s in bad_list]
    matcher = difflib.SequenceMatcher(a=keys_good, b=keys_bad, autojunk=False)
    rows: list[dict[str, Any]] = []
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op == "equal":
            for offset in range(i2 - i1):
                g, b = good_list[i1 + offset], bad_list[j1 + offset]
                rows.append(
                    {"op": "equal", "good": _brief(g), "bad": _brief(b), "changed": _changed(g, b)}
                )
            continue
        left = good_list[i1:i2]
        right = bad_list[j1:j2]
        for index in range(max(len(left), len(right))):
            g = left[index] if index < len(left) else None
            b = right[index] if index < len(right) else None
            rows.append(
                {
                    "op": "replace" if g and b else ("delete" if g else "insert"),
                    "good": _brief(g) if g else None,
                    "bad": _brief(b) if b else None,
                    "changed": [],
                }
            )
    changed = [r for r in rows if r["op"] != "equal" or r["changed"]]
    return {
        "good_trace": good.trace_id,
        "bad_trace": bad.trace_id,
        "rows": rows,
        "differences": len(changed),
    }


def _ordered(view: TraceView) -> list[Span]:
    return sorted(view.spans, key=order_key)


def _brief(span: Span) -> dict[str, Any]:
    return {"span_id": span.span_id, "name": span.name, "kind": span.kind, "status": span.status}


def _changed(good: Span, bad: Span) -> list[str]:
    keys = [
        k
        for k in _COMPARABLE
        if good.attr(k) != bad.attr(k) or (k == "status" and good.status != bad.status)
    ]
    return keys
