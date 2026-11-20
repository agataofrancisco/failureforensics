"""Modelo de span/trace e mapeamento semântico (convenções diferentes -> mesmo kind)."""

from pathlib import Path

from failureforensics.model import Span, build_trace
from failureforensics.semantic import SemanticMap, load_semantic_map

ROOT = Path(__file__).resolve().parents[1]


def _span(sid, parent, start=0, end=10, name="x", kind="other"):
    return Span(
        trace_id="t1",
        span_id=sid,
        parent_id=parent,
        name=name,
        kind=kind,
        raw_kind="",
        status="unset",
        status_message="",
        start_ns=start,
        end_ns=end,
        service="svc",
    )


def test_different_conventions_map_to_same_kind() -> None:
    mapping = load_semantic_map(str(ROOT / "config" / "semantic_map.yaml"))
    assert mapping.resolve("retrieve") == "retrieve"
    assert mapping.resolve("vector_search") == "retrieve"
    assert mapping.resolve("Retrieval") == "retrieve"


def test_explicit_ff_kind_wins_over_name() -> None:
    mapping = SemanticMap({"generate": ["chat"]})
    assert mapping.resolve("chat", {"ff.kind": "verify"}) == "verify"


def test_unknown_values_never_raise() -> None:
    mapping = SemanticMap({"generate": ["chat"]})
    assert mapping.resolve(None) == "other"
    assert mapping.resolve(42) == "other"
    assert mapping.resolve("chat", {"ff.kind": ["lista"]}) == "generate"


def test_orphan_spans_are_flagged_and_grouped_under_root() -> None:
    view = build_trace("t1", [_span("a", None), _span("b", "missing", start=5)])
    by_id = view.by_id()
    assert view.incomplete is True
    assert by_id["b"].orphan is True
    assert by_id["b"].parent_id is None
    assert by_id["b"].depth == 0


def test_depths_follow_the_tree() -> None:
    view = build_trace("t1", [_span("a", None), _span("b", "a", start=1), _span("c", "b", start=2)])
    depths = {s.span_id: s.depth for s in view.spans}
    assert depths == {"a": 0, "b": 1, "c": 2}
    assert view.incomplete is False


def test_cycles_are_broken_without_hanging() -> None:
    view = build_trace("t1", [_span("a", "b"), _span("b", "a", start=1)])
    assert view.incomplete is True
    assert [s.span_id for s in view.roots()] == ["a"]
    assert view.by_id()["a"].orphan is True
    assert view.by_id()["b"].depth == 1


def test_zero_duration_span_sorts_before_sibling_starting_same_instant() -> None:
    route = _span("zz-route", None, start=5, end=5, kind="route")
    call = _span("aa-call", None, start=5, end=9, kind="generate")
    view = build_trace("t1", [call, route])
    assert [s.span_id for s in view.spans] == ["zz-route", "aa-call"]
