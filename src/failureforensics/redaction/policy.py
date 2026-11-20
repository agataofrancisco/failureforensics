"""Política de redacção de atributos e textos antes de persistir.

Regras:
1. Chaves com nome de segredo (password, token, authorization, ...) -> `[REDACTED:secret]`.
2. Valores escalares (bool, int, float) passam sem alteração.
3. Strings só são guardadas se a chave estiver na allowlist; caso contrário
   `[REDACTED:not_allowlisted]`.
4. Qualquer string guardada passa pelo `scrub_text` (segredos e PII) e é truncada.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from failureforensics.redaction.patterns import scrub_text

MAX_VALUE_CHARS = 512
SECRET_KEY_RE = re.compile(
    r"(?i)(password|passwd|secret|token|api[_-]?key|authorization|cookie|credential|private[_-]?key)"
)

# Chaves exactas ou prefixos terminados em `.*`.
ALLOWED_KEYS: frozenset[str] = frozenset(
    {
        "ff.kind",
        "ff.service",
        "retrieved_count",
        "citations",
        "top_score",
        "threshold",
        "unsupported_claims",
        "abstained",
        "http.status_code",
        "http.method",
        "http.route",
        "error.type",
        "schema.valid",
        "permission.granted",
        "tool.name",
        "tool.mutable",
        "sandbox.stubbed",
        "memory.stale_count",
        "security.injection_detected",
        "security.injection_score",
        "eval.case_status",
        "budget.limit_usd",
        "budget.used_usd",
        "budget.exceeded",
        "model",
        "provider",
        "route",
        "attempt",
        "faults",
        "replay_input",
        "replay_input.synthetic",
        "doc_id",
        "query_hash",
        "approval.decision",
        "scenario",
        "status.code",
    }
)
ALLOWED_PREFIXES: tuple[str, ...] = ("ff.",)


def is_allowlisted(key: str) -> bool:
    return key in ALLOWED_KEYS or key.startswith(ALLOWED_PREFIXES)


def redact_text(text: str) -> tuple[str, int]:
    """Texto livre (nomes de span, mensagens de estado): scrub + truncagem."""
    scrubbed, count = scrub_text(text)
    return _truncate(scrubbed), count


def redact_attributes(attributes: Mapping[str, Any]) -> tuple[dict[str, Any], int]:
    """Devolve (atributos redigidos, número de redacções aplicadas)."""
    result: dict[str, Any] = {}
    total = 0
    for raw_key, value in attributes.items():
        key = str(raw_key)[:128]
        key_clean, key_hits = scrub_text(key)
        total += key_hits
        if isinstance(value, Mapping):
            nested, hits = redact_attributes({f"{key_clean}.{k}": v for k, v in value.items()})
            result.update(nested)
            total += hits
            continue
        if SECRET_KEY_RE.search(key) and value not in (None, ""):
            result[key_clean] = "[REDACTED:secret]"
            total += 1
            continue
        redacted, hits = _redact_value(key, value)
        result[key_clean] = redacted
        total += hits
    return result, total


def _redact_value(key: str, value: Any) -> tuple[Any, int]:
    if value is None:
        return None, 0
    if isinstance(value, bool | int | float):
        return value, 0
    if isinstance(value, list | tuple):
        value = ",".join(str(item) for item in value)
    text = str(value)
    if not is_allowlisted(key):
        return "[REDACTED:not_allowlisted]", 1
    cleaned, hits = redact_text(text)
    return cleaned, hits


def _truncate(text: str) -> str:
    if len(text) <= MAX_VALUE_CHARS:
        return text
    return text[: MAX_VALUE_CHARS - 1] + "…"
