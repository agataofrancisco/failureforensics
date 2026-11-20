"""Resumo determinista (mock) para o modo FF_SUMMARY_MODE=mock. O LLM real não está implementado.

O resumo só descreve achados já existentes e cita spans com `[span:<id>]`; nunca cria diagnósticos.
"""

from __future__ import annotations

from collections.abc import Sequence

from failureforensics.model import TraceView
from failureforensics.rules.base import Finding


def mock_summary(
    view: TraceView, findings: Sequence[Finding], extra_refs: Sequence[str] = ()
) -> str:
    if not findings:
        return f"Sem achados no trace {view.trace_id}."
    primary = findings[0]
    lines = [f"Incidente {primary.type} no serviço {view.service}."]
    for finding in findings[:3]:
        lines.append(f"Observado em [span:{finding.span.span_id}]: {finding.observed[0]}.")
    for ref in extra_refs:
        lines.append(f"Referência adicional [span:{ref}].")
    lines.append("Hipótese (não confirmada): " + primary.hypothesis)
    return " ".join(lines)
