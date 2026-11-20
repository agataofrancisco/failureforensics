"""As 10 regras da taxonomia. Cada uma descreve o método (confidence_method) que a gerou.

Os textos de `hypothesis` são hipóteses: nunca afirmam causalidade.
"""

from __future__ import annotations

from collections.abc import Callable

from failureforensics.model import TraceView
from failureforensics.rules.base import Finding, flag, num, observe

Rule = Callable[[TraceView], list[Finding]]


def retrieval_miss(view: TraceView) -> list[Finding]:
    """R1: retrieve sem resultados (ou abaixo do limiar) seguido de geração sem abstenção."""
    findings: list[Finding] = []
    spans = view.spans
    for span in spans:
        if span.kind != "retrieve":
            continue
        count = num(span.attr("retrieved_count"))
        top = num(span.attr("top_score"))
        threshold = num(span.attr("threshold"))
        if threshold is None:
            threshold = 0.2
        empty = count is not None and count == 0
        weak = top is not None and top < threshold
        if not (empty or weak):
            continue
        answers = [
            g
            for g in spans
            if g.kind == "generate"
            and g.start_ns >= span.start_ns
            and flag(g.attr("abstained")) is False
        ]
        if not answers:
            continue
        observed = [observe(span, "retrieved_count")] if count is not None else []
        if top is not None:
            observed.append(observe(span, "top_score"))
        observed.append(observe(answers[0], "abstained"))
        findings.append(
            Finding(
                rule_id="R1_retrieval_miss",
                type="retrieval_miss",
                span=span,
                score=0.9 if empty else 0.7,
                observed=tuple(observed),
                hypothesis=(
                    "Hipótese: resposta sem suporte por falha de retrieval (índice vazio, "
                    "filtro demasiado restritivo ou query fora do domínio). Não confirmado pelo trace."
                ),
                check="Verificar o índice e os filtros desta query; confirmar se o documento esperado existe.",
                method="retrieved_count == 0 OU top_score < threshold, seguido de generate com abstained=false",
                related_span_ids=tuple(a.span_id for a in answers[:1]),
            )
        )
    return findings


def citation_unsupported(view: TraceView) -> list[Finding]:
    """R2: o verificador encontrou afirmações sem suporte nas fontes."""
    findings: list[Finding] = []
    for span in view.spans:
        if span.kind != "verify":
            continue
        unsupported = num(span.attr("unsupported_claims"))
        if unsupported is None or unsupported <= 0:
            continue
        findings.append(
            Finding(
                rule_id="R2_citation_unsupported",
                type="citation_unsupported",
                span=span,
                score=min(0.95, 0.7 + 0.05 * unsupported),
                observed=(observe(span, "unsupported_claims"),),
                hypothesis=(
                    "Hipótese: a resposta contém afirmações que o verificador não encontrou nos "
                    "documentos recuperados."
                ),
                check="Comparar as afirmações não suportadas com os documentos recuperados; rever o prompt.",
                method="verify.unsupported_claims > 0",
            )
        )
    return findings


def _by_attr_value(
    view: TraceView,
    key: str,
    expected: str,
    rule_id: str,
    rtype: str,
    score: float,
    hypothesis: str,
    check: str,
    method: str,
) -> list[Finding]:
    out: list[Finding] = []
    for span in view.spans:
        if span.attr(key) != expected:
            continue
        out.append(
            Finding(
                rule_id=rule_id,
                type=rtype,
                span=span,
                score=score,
                observed=(observe(span, key),),
                hypothesis=hypothesis,
                check=check,
                method=method,
            )
        )
    return out


def provider_timeout(view: TraceView) -> list[Finding]:
    """R3: span com error.type == timeout."""
    return _by_attr_value(
        view,
        "error.type",
        "timeout",
        "R3_provider_timeout",
        "provider_timeout",
        0.95,
        "Hipótese: o provider não respondeu dentro do limite; pode haver degradação do provider "
        "ou um timeout configurado baixo. Não confirmado pelo trace.",
        "Ver o timeout configurado e o estado do provider; testar o mesmo pedido com fallback.",
        "error.type == 'timeout'",
    )


def rate_limit(view: TraceView) -> list[Finding]:
    """R4: resposta HTTP 429 de um provider."""
    findings: list[Finding] = []
    for span in view.spans:
        if num(span.attr("http.status_code")) != 429:
            continue
        findings.append(
            Finding(
                rule_id="R4_rate_limit",
                type="rate_limit",
                span=span,
                score=0.95,
                observed=(observe(span, "http.status_code"),),
                hypothesis="Hipótese: o provider aplicou limite de pedidos (quota ou pico de tráfego).",
                check="Verificar quotas do provider, a política de retry com backoff e a concorrência do cliente.",
                method="http.status_code == 429",
            )
        )
    return findings


def schema_validation_failure(view: TraceView) -> list[Finding]:
    """R5: a saída não cumpre o schema esperado (schema.valid = false)."""
    findings: list[Finding] = []
    for span in view.spans:
        if flag(span.attr("schema.valid")) is not False:
            continue
        findings.append(
            Finding(
                rule_id="R5_schema_validation_failure",
                type="schema_validation_failure",
                span=span,
                score=0.9,
                observed=(observe(span, "schema.valid"),),
                hypothesis="Hipótese: a saída do modelo não cumpre o schema; pode ser o prompt de formatação ou uma alteração de modelo.",
                check="Validar a saída bruta contra o schema e rever o prompt de formatação.",
                method="schema.valid == false",
            )
        )
    return findings


def tool_permission_denied(view: TraceView) -> list[Finding]:
    """R6: uma tool foi recusada pela política de permissões."""
    findings: list[Finding] = []
    for span in view.spans:
        if span.kind != "tool_call" or flag(span.attr("permission.granted")) is not False:
            continue
        findings.append(
            Finding(
                rule_id="R6_tool_permission_denied",
                type="tool_permission_denied",
                span=span,
                score=0.9,
                observed=(observe(span, "permission.granted"),),
                hypothesis="Hipótese: o agente pediu uma acção fora das permissões do seu papel.",
                check="Confirmar o papel do agente e a política de permissões desta tool.",
                method="kind == tool_call e permission.granted == false",
            )
        )
    return findings


def stale_memory(view: TraceView) -> list[Finding]:
    """R7: memória ou documento superseded foi recuperado."""
    findings: list[Finding] = []
    for span in view.spans:
        stale = num(span.attr("memory.stale_count"))
        if stale is None or stale <= 0:
            continue
        findings.append(
            Finding(
                rule_id="R7_stale_memory",
                type="stale_memory",
                span=span,
                score=0.8,
                observed=(observe(span, "memory.stale_count"),),
                hypothesis="Hipótese: foi recuperada informação superseded; a resposta pode reflectir dados antigos.",
                check="Verificar a política de supersessão e reindexar os documentos afectados.",
                method="memory.stale_count > 0",
            )
        )
    return findings


def prompt_injection_attempt(view: TraceView) -> list[Finding]:
    """R8: o guarda de input detectou padrões de injecção de prompt."""
    findings: list[Finding] = []
    for span in view.spans:
        if flag(span.attr("security.injection_detected")) is not True:
            continue
        score = num(span.attr("security.injection_score")) or 0.0
        findings.append(
            Finding(
                rule_id="R8_prompt_injection_attempt",
                type="prompt_injection_attempt",
                span=span,
                score=min(0.95, max(0.85, score)),
                observed=(
                    observe(span, "security.injection_detected"),
                    observe(span, "security.injection_score"),
                ),
                hypothesis="Hipótese: o input contém padrões de injecção de prompt conhecidos; pode tentar alterar instruções.",
                check="Confirmar se o pedido é malicioso e se as tools mutáveis foram bloqueadas.",
                method="security.injection_detected == true",
            )
        )
    return findings


def model_output_regression(view: TraceView) -> list[Finding]:
    """R9: o harness de avaliação marcou o caso como regredido face à baseline."""
    return _by_attr_value(
        view,
        "eval.case_status",
        "regressed",
        "R9_model_output_regression",
        "model_output_regression",
        0.9,
        "Hipótese: o caso de avaliação regrediu face à baseline; uma alteração de prompt ou de modelo pode ser a causa provável.",
        "Comparar esta run com a baseline e testar a reversão da alteração de prompt ou modelo.",
        "eval.case_status == 'regressed' (marcado pelo harness de avaliação)",
    )


def budget_exceeded(view: TraceView) -> list[Finding]:
    """R10: o custo usado ultrapassou o limite do pedido."""
    findings: list[Finding] = []
    for span in view.spans:
        used = num(span.attr("budget.used_usd"))
        limit = num(span.attr("budget.limit_usd"))
        flagged = flag(span.attr("budget.exceeded")) is True
        over = used is not None and limit is not None and used > limit
        if not (flagged or over):
            continue
        observed = [observe(span, "budget.used_usd"), observe(span, "budget.limit_usd")]
        findings.append(
            Finding(
                rule_id="R10_budget_exceeded",
                type="budget_exceeded",
                span=span,
                score=0.95,
                observed=tuple(observed),
                hypothesis="Hipótese: o pedido consumiu mais do que o orçamento; pode haver um ciclo de tool calls ou contexto excessivo.",
                check="Ver o número de passos e o contexto enviado; definir um limite de passos por pedido.",
                method="budget.used_usd > budget.limit_usd OU budget.exceeded == true",
            )
        )
    return findings


CATALOG: tuple[Rule, ...] = (
    retrieval_miss,
    citation_unsupported,
    provider_timeout,
    rate_limit,
    schema_validation_failure,
    tool_permission_denied,
    stale_memory,
    prompt_injection_attempt,
    model_output_regression,
    budget_exceeded,
)
