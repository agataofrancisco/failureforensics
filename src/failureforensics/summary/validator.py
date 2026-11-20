"""Valida referências `[span:<id>]` de um resumo. Referências inexistentes invalidam o resumo."""

from __future__ import annotations

import re

REF_PATTERN = re.compile(r"\[span:([A-Za-z0-9_.:\-]{1,64})\]")
STATUS_OK = "ok"
STATUS_INVALID = "invalid_reference"


def validate_summary(text: str, known_span_ids: set[str]) -> tuple[str | None, str]:
    """Devolve (texto, estado). Com referências desconhecidas o texto é descartado."""
    refs = set(REF_PATTERN.findall(text))
    unknown = refs - known_span_ids
    if unknown:
        return None, STATUS_INVALID
    return text, STATUS_OK
