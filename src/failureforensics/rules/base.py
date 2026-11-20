"""Tipos e helpers comuns às regras. Uma regra é uma função pura `TraceView -> list[Finding]`.

Regras nunca lançam excepções por valores inesperados: `num()` e `flag()` devolvem None
quando o atributo não tem o tipo esperado (ver docs/learn/04-regras-vs-ml.md).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from failureforensics.model import Span

RULESET_VERSION = "1.0.0"


@dataclass(frozen=True)
class Finding:
    rule_id: str
    type: str
    span: Span
    score: float
    observed: tuple[str, ...]
    hypothesis: str
    check: str
    method: str
    related_span_ids: tuple[str, ...] = ()


def num(value: Any) -> float | None:
    """Número seguro: aceita int/float, rejeita bool e strings."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


def flag(value: Any) -> bool | None:
    """Booleano estrito: só True/False reais contam."""
    return value if isinstance(value, bool) else None


def observe(span: Span, attr: str) -> str:
    """Frase factual no formato `<passo>.<atributo> = <valor> no span <id>`."""
    label = span.name if span.kind == "other" else span.kind
    return f"{label}.{attr} = {span.attr(attr)} no span {span.span_id}"


def severity_for(score: float) -> str:
    if score >= 0.9:
        return "high"
    if score >= 0.7:
        return "medium"
    return "low"
