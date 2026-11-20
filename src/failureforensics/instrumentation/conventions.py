"""Convenções de atributos do SDK.

A fonte de verdade é a allowlist de redacção (redaction/policy.py): uma chave que o SDK
emite tem de estar lá, senão seria removida na ingestão. Documentação por tipo de passo:
docs/learn/02-instrumentar-rag-agentes-gateway.md.
"""

from __future__ import annotations

from typing import Any

from failureforensics.model import SEMANTIC_KINDS
from failureforensics.redaction.policy import is_allowlisted

ATTR_KIND = "ff.kind"
ATTR_SERVICE = "ff.service"
MAX_STRING_ATTR = 256


class ConventionError(ValueError):
    """Uso incorrecto do SDK: chave fora das convenções ou valor não escalar."""


def check_attribute(key: str, value: Any) -> Any:
    if not isinstance(key, str) or not key:
        raise ConventionError("chave de atributo vazia")
    if not is_allowlisted(key):
        raise ConventionError(f"atributo fora das convenções: {key!r}")
    if value is None or isinstance(value, bool | int | float):
        return value
    if isinstance(value, str):
        return value[:MAX_STRING_ATTR]
    raise ConventionError(f"valor não escalar para {key!r}: {type(value).__name__}")


def check_kind(kind: str) -> str:
    if kind not in SEMANTIC_KINDS:
        raise ConventionError(f"tipo de passo desconhecido: {kind!r}")
    return kind
