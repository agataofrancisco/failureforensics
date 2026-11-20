"""Motor de regras: executa o catálogo e ordena falhas aninhadas (D4).

Ordem: (início temporal, profundidade na árvore, precedência de dependência).
Quando `rate_limit`, `fallback` e `provider_timeout` aparecem no mesmo trace, o
`rate_limit` é o primeiro (mais cedo e mais a montante). As restantes são mantidas.
"""

from __future__ import annotations

from failureforensics.model import TraceView
from failureforensics.rules.base import RULESET_VERSION, Finding
from failureforensics.rules.catalog import CATALOG

# Precedência usada só como desempate: causas a montante antes de consequências.
PRECEDENCE: tuple[str, ...] = (
    "budget_exceeded",
    "rate_limit",
    "provider_timeout",
    "tool_permission_denied",
    "schema_validation_failure",
    "prompt_injection_attempt",
    "retrieval_miss",
    "stale_memory",
    "citation_unsupported",
    "model_output_regression",
)
_RANK = {name: index for index, name in enumerate(PRECEDENCE)}


def evaluate(view: TraceView) -> list[Finding]:
    findings: list[Finding] = []
    for rule in CATALOG:
        findings.extend(rule(view))
    return sorted(
        findings,
        key=lambda f: (
            f.span.start_ns,
            f.span.end_ns,
            f.span.depth,
            _RANK.get(f.type, len(PRECEDENCE)),
        ),
    )


def primary(findings: list[Finding]) -> Finding | None:
    return findings[0] if findings else None


__all__ = ["PRECEDENCE", "RULESET_VERSION", "evaluate", "primary"]
