"""Testes golden do motor de regras: um trace por regra, mais cadeia aninhada e controlo limpo."""

import json
from pathlib import Path

import pytest

from failureforensics.ingest.importer import normalize
from failureforensics.ingest.simple import parse_simple
from failureforensics.model import TraceView
from failureforensics.rules import RULESET_VERSION, evaluate
from failureforensics.rules.base import Finding
from failureforensics.rules.catalog import CATALOG
from failureforensics.semantic import load_semantic_map

ROOT = Path(__file__).resolve().parents[1]
GOLDEN_DIR = ROOT / "tests" / "golden"
EXPECTED = json.loads((GOLDEN_DIR / "expected.json").read_text(encoding="utf-8"))
SEMANTIC = load_semantic_map(str(ROOT / "config" / "semantic_map.yaml"))


def load_view(name: str) -> TraceView:
    payload = json.loads((GOLDEN_DIR / f"{name}.json").read_text(encoding="utf-8"))
    (parsed,) = parse_simple(payload)
    return normalize(parsed, SEMANTIC)


def types_of(findings: list[Finding]) -> list[str]:
    return [f.type for f in findings]


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_golden_trace_produces_expected_types(name: str) -> None:
    findings = evaluate(load_view(name))
    expected = EXPECTED[name]
    assert sorted(set(types_of(findings))) == sorted(expected["types"])
    if expected["primary"] is None:
        assert findings == []
    else:
        assert findings[0].type == expected["primary"]


def test_every_rule_in_the_catalog_has_a_golden_positive() -> None:
    covered = {EXPECTED[name]["primary"] for name in EXPECTED if EXPECTED[name]["primary"]}
    assert len(CATALOG) == 10
    assert covered >= {
        "retrieval_miss",
        "citation_unsupported",
        "provider_timeout",
        "rate_limit",
        "schema_validation_failure",
        "tool_permission_denied",
        "stale_memory",
        "prompt_injection_attempt",
        "model_output_regression",
        "budget_exceeded",
    }


def test_nested_chain_keeps_all_failures_with_rate_limit_as_primary() -> None:
    findings = evaluate(load_view("chain_rate_limit_fallback_timeout"))
    assert types_of(findings) == ["rate_limit", "provider_timeout"]
    assert findings[0].span.attr("attempt") == 1
    assert findings[1].span.attr("attempt") == 2


def test_observation_and_hypothesis_are_separate_fields() -> None:
    (finding,) = evaluate(load_view("R1_retrieval_miss"))
    assert finding.observed, "tem de haver evidência observada"
    assert all("no span" in item for item in finding.observed)
    assert "Hipótese" in finding.hypothesis
    assert "causa" not in finding.observed[0].lower()


def test_retrieval_miss_observation_matches_spec_wording() -> None:
    (finding,) = evaluate(load_view("R1_retrieval_miss"))
    assert finding.observed[0] == "retrieve.retrieved_count = 0 no span ret"


def test_retrieval_miss_requires_a_non_abstaining_answer() -> None:
    view = load_view("R1_retrieval_miss")
    spans = tuple(
        s.__class__(**{**s.__dict__, "attributes": {**s.attributes, "abstained": True}})
        if s.kind == "generate"
        else s
        for s in view.spans
    )
    changed = TraceView(view.trace_id, view.service, spans, view.incomplete, view.redactions)
    assert [f.type for f in evaluate(changed)] == []


def test_rules_version_is_recorded() -> None:
    assert RULESET_VERSION == "1.0.0"


def test_rules_never_raise_on_unexpected_attribute_types() -> None:
    view = load_view("R4_rate_limit")
    weird = []
    for span in view.spans:
        attrs = {
            k: ["not", "scalar"] if k == "http.status_code" else v
            for k, v in span.attributes.items()
        }
        weird.append(span.__class__(**{**span.__dict__, "attributes": attrs}))
    odd = TraceView(view.trace_id, view.service, tuple(weird), view.incomplete, 0)
    assert evaluate(odd) == []


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_every_hypothesis_is_marked_as_hypothesis(name: str) -> None:
    for finding in evaluate(load_view(name)):
        assert finding.hypothesis.startswith("Hipótese"), finding.rule_id
        assert "causou" not in finding.hypothesis.lower(), finding.rule_id
