"""Tipos intermédios da ingestão. Ainda sem redacção nem tipo semântico."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


class IngestError(ValueError):
    """Payload mal formado. `errors` lista uma mensagem por problema encontrado."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__("; ".join(errors[:5]))


@dataclass(frozen=True)
class ParsedSpan:
    span_id: str
    parent_id: str | None
    name: str
    raw_kind: str
    status: str
    status_message: str
    start_ns: int
    end_ns: int
    attributes: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ParsedTrace:
    trace_id: str
    service: str
    spans: tuple[ParsedSpan, ...]
