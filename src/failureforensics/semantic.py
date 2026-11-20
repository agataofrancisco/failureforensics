"""Resolução do tipo semântico de um span a partir de convenções de nomes configuráveis."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from failureforensics.model import SEMANTIC_KINDS


class SemanticMap:
    def __init__(self, kinds: dict[str, list[str]]) -> None:
        self._by_name: dict[str, str] = {}
        for kind, names in kinds.items():
            if kind not in SEMANTIC_KINDS:
                raise ValueError(f"tipo semântico desconhecido no mapeamento: {kind!r}")
            for name in names:
                self._by_name[name.strip().lower()] = kind

    @classmethod
    def from_file(cls, path: str | Path) -> SemanticMap:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or not isinstance(raw.get("kinds"), dict):
            raise ValueError("semantic map inválido: falta a chave 'kinds'")
        kinds: dict[str, list[str]] = {}
        for kind, names in raw["kinds"].items():
            if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
                raise ValueError(f"nomes inválidos para o tipo {kind!r}")
            kinds[str(kind)] = names
        return cls(kinds)

    def resolve(self, name: Any, attributes: dict[str, Any] | None = None) -> str:
        """Devolve o tipo semântico. Valores não-string nunca lançam excepção."""
        attrs = attributes or {}
        explicit = attrs.get("ff.kind")
        if isinstance(explicit, str) and explicit.strip() in SEMANTIC_KINDS:
            return explicit.strip()
        if isinstance(name, str):
            kind = self._by_name.get(name.strip().lower())
            if kind is not None:
                return kind
        return "other"


@lru_cache(maxsize=4)
def load_semantic_map(path: str) -> SemanticMap:
    return SemanticMap.from_file(path)
