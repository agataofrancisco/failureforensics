"""Relatório Markdown da avaliação: metadados, métricas por tipo, casos e limitações."""

from __future__ import annotations

from typing import Any


def _pct(value: float | None) -> str:
    return "n/d" if value is None else f"{value:.3f}"


def render_markdown(result: dict[str, Any]) -> str:
    meta = result["metadata"]
    m = result["metrics"]
    lines = [
        "# Avaliação de diagnóstico (fault injection)",
        "",
        "Gerado automaticamente por `python -m failureforensics eval`. Não editar à mão.",
        "",
        "## Metadados",
        "",
        f"- Data (UTC): {meta['generated_at_utc']}",
        f"- Commit: `{meta['commit']}`"
        + (" (árvore de trabalho com alterações)" if meta["dirty_worktree"] else ""),
        f"- Versão das regras: {meta['rules_version']}",
        f"- Labels: `{meta['labels_file']}`",
        f"- Cenários: {meta['scenario_count']}",
        f"- Python: {meta['python']}",
        f"- Ambiente: {meta['environment']}",
        "",
        "## Métricas globais",
        "",
        f"- Erros de importação/execução: {m['cases_errors']}",
        f"- Correspondência exacta (conjunto de tipos igual ao label): {_pct(m['exact_match_rate'])}",
        f"- Taxa de falsos positivos (pares tipo/caso não esperados sobre pares previstos): "
        f"{_pct(m['false_positive_rate'])} ({m['false_positive_pairs']} de {m['predicted_pairs']})",
        f"- Controlos negativos com achados: {m['controls_with_findings']} de {m['controls_total']}",
        f"- Exactidão da localização (span principal = label): {_pct(m['localization_accuracy'])} "
        f"em {m['localization_cases']} casos",
        f"- Incidentes criados: {m['incidents_created']}",
        f"- Replays concluídos: {m['replays_completed']}; recusados (`not_replayable`): {m['replays_not_replayable']}",
        f"- Reproduzidos sobre incidentes: {_pct(m['reproduction_rate_over_incidents'])}",
        "",
        "## Por tipo",
        "",
        "| Tipo | TP | FP | FN | Precisão | Recall |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for kind, row in m["per_type"].items():
        lines.append(
            f"| {kind} | {row['tp']} | {row['fp']} | {row['fn']} | {_pct(row['precision'])} | {_pct(row['recall'])} |"
        )
    lines += [
        "",
        "## Casos",
        "",
        "| Caso | Categoria | Não visto | Esperado | Previsto | Primário | Localização | Replay |",
        "|---|---|:-:|---|---|---|:-:|---|",
    ]
    for case in result["cases"]:
        expected = ", ".join(case["expected_types"]) or "—"
        predicted = ", ".join(case["predicted_types"]) or "—"
        loc = (
            "n/d"
            if case["primary_span_ok"] is None
            else ("ok" if case["primary_span_ok"] else "errada")
        )
        replay = case["replay_status"] or "—"
        if case["reproduced"] is not None:
            replay += " · reproduzido" if case["reproduced"] else " · não reproduzido"
        if case["error"]:
            predicted = f"ERRO: {case['error']}"
        lines.append(
            f"| {case['id']} | {case['category']} | {'sim' if case['unseen'] else 'não'} | {expected} | "
            f"{predicted} | {case['predicted_primary'] or '—'} | {loc} | {replay} |"
        )
    lines += [
        "",
        "## Tempos",
        "",
        "Medidos em tarefas controladas de laboratório (importação + detecção em SQLite local). "
        "Não representam MTTR nem latência de produção.",
        "",
        f"- Mediana por caso: {m['lab_ms_median']} ms",
        f"- Total: {m['lab_ms_total']} ms",
        "",
        "## Limitações",
        "",
        "- Os cenários foram escritos junto com as regras; a separação de 'não visto' é parcial.",
        "- Os mini-alvos são deterministas: estas métricas não generalizam para LLMs reais.",
        "- Métricas com amostra pequena (16 cenários) têm grande variância; leia-as como sanity check.",
        "",
    ]
    return "\n".join(lines)
