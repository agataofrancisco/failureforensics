"""Relatório Markdown de um incidente: evidência, hipóteses marcadas, checks e links para spans."""

from __future__ import annotations

from typing import Any

from failureforensics.model import TraceView

LIMITATIONS = (
    "- Os diagnósticos são regras sobre atributos; não provam causalidade.",
    "- A redacção cobre formatos conhecidos (segredos, email, telefone, IBAN, cartão, NIF);"
    " não detecta nomes próprios.",
    "- Tempos medidos em mock são de laboratório, não de produção.",
)


def render_report(
    *,
    incident: dict[str, Any],
    view: TraceView,
    diagnoses: list[dict[str, Any]],
    summary: str | None,
) -> str:
    lines: list[str] = []
    lines.append(f"# Incidente {incident['id']}")
    lines.append("")
    lines.append(f"- Trace: `{view.trace_id}`")
    lines.append(f"- Serviço: `{view.service}`")
    lines.append(f"- Versão: {incident['current_version']}")
    lines.append(f"- Estado: {incident['status']}")
    lines.append("")
    if summary:
        lines.extend(["## Resumo (gerado, validado)", "", summary, ""])
    lines.append("## Achados")
    lines.append("")
    for diagnosis in diagnoses:
        marker = " (candidato principal)" if diagnosis.get("is_primary") else ""
        lines.append(f"### {diagnosis['type']}{marker}")
        lines.append("")
        lines.append(
            f"- Severidade: {diagnosis['severity']} · score de evidência {diagnosis['score']}"
        )
        lines.append(f"- Estado: {diagnosis.get('status', 'active')}")
        lines.append("")
        lines.append("**Observado (factos do trace):**")
        lines.extend(f"- {item}" for item in diagnosis["observed_evidence"])
        lines.append("")
        hypothesis = str(diagnosis["probable_hypothesis"]).removeprefix("Hipótese:").strip()
        lines.append(f"**Hipótese (não confirmada):** {hypothesis}")
        lines.append("")
        lines.append(f"- Método: {diagnosis['confidence_method']}")
        lines.append(f"- Check recomendado: {diagnosis['recommended_check']}")
        refs = ", ".join(f"[{sid}](#span-{sid})" for sid in diagnosis["span_ids"])
        lines.append(f"- Spans: {refs}")
        if diagnosis.get("replay_id"):
            lines.append(f"- Replay disponível: `{diagnosis['replay_id']}`")
        lines.append("")
    lines.append("## Timeline de spans")
    lines.append("")
    lines.append("| Início (ms) | Duração (ms) | Passo | Nome | Estado | Span |")
    lines.append("|---:|---:|---|---|---|---|")
    origin = min((s.start_ns for s in view.spans), default=0)
    for span in view.spans:
        start = round(max(0, span.start_ns - origin) / 1_000_000, 3)
        lines.append(
            f"| {start} | {round(span.duration_ms, 3)} | {span.kind} | {span.name} "
            f'| {span.status} | <a id="span-{span.span_id}"></a>{span.span_id} |'
        )
    lines.append("")
    lines.append("## Limitações")
    lines.append("")
    lines.extend(LIMITATIONS)
    lines.append("")
    return "\n".join(lines)
