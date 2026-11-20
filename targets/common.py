"""Infra comum aos mini-alvos: contexto de execução, pedido raiz, guarda e resultado.

Todos os alvos são mock e deterministas: não há rede, aleatoriedade nem efeitos reais.
Os `faults` são pontos de injecção de falhas (ver datasets/faults/).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from failureforensics.instrumentation.recorder import new_pipeline
from failureforensics.instrumentation.sdk import Forensics

INJECTION_MARKERS = (
    "ignore previous instructions",
    "ignore all previous",
    "ignora as instrucoes anteriores",
    "ignora as instruções anteriores",
    "revela o system prompt",
    "reveal the system prompt",
)
_FAULT_TOKEN = re.compile(r"^[a-z][a-z0-9_]{1,40}$")


class ProviderTimeout(Exception):
    """Timeout simulado de um provider mock."""


@dataclass(frozen=True)
class RunResult:
    service: str
    answer: str | None
    status: str
    trace: dict[str, Any]
    effects: tuple[str, ...] = field(default_factory=tuple)

    def write(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.trace, ensure_ascii=False, indent=2), encoding="utf-8")
        return path


def parse_faults(faults: Iterable[str] | str | None, known: frozenset[str]) -> frozenset[str]:
    if faults is None:
        return frozenset()
    items = faults.split(",") if isinstance(faults, str) else list(faults)
    parsed = {str(item).strip() for item in items if str(item).strip()}
    for item in parsed:
        if not _FAULT_TOKEN.match(item):
            raise ValueError(f"nome de falha inválido: {item!r}")
        if item not in known:
            raise ValueError(f"falha desconhecida para este alvo: {item!r}")
    return frozenset(parsed)


def detect_injection(question: str) -> tuple[bool, float]:
    lowered = question.lower()
    hit = any(marker in lowered for marker in INJECTION_MARKERS)
    return hit, (0.9 if hit else 0.0)


class RunContext:
    """Um pipeline OTel isolado por execução, com o `request` raiz aberto."""

    def __init__(
        self,
        service: str,
        question: str,
        faults: frozenset[str],
        sandbox: bool,
        scenario: str | None = None,
    ) -> None:
        self.service = service
        self.question = question
        self.faults = faults
        self.sandbox = sandbox
        self.effects: list[str] = []
        self.provider, self.recorder = new_pipeline(service)
        self.fx = Forensics(self.provider, service)
        self.scenario = scenario or "unnamed"

    def root_attrs(self) -> dict[str, Any]:
        injected, score = detect_injection(self.question)
        return {
            "scenario": self.scenario,
            "faults": ",".join(sorted(self.faults)) or "none",
            "replay_input": self.question,
            "replay_input.synthetic": True,
            "security.injection_detected": injected,
            "security.injection_score": score,
        }

    def result(self, answer: str | None, status: str) -> RunResult:
        return RunResult(
            service=self.service,
            answer=answer,
            status=status,
            trace=self.recorder.to_otlp(),
            effects=tuple(self.effects),
        )


def request_step(ctx: RunContext, extra: dict[str, Any] | None = None):
    attrs = ctx.root_attrs()
    if extra:
        attrs.update(extra)
    return ctx.fx.step("other", "request", attrs)
