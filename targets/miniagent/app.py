"""Mini agente determinista: aprovação -> tool de leitura -> tool mutável -> orçamento.

Em modo sandbox a tool mutável é substituída por um stub: nenhum efeito é registado.

Falhas injectáveis (faults):
- permission_denied: a tool mutável é recusada (`permission.granted = false`).
- budget_overrun: o custo usado ultrapassa o limite (`budget.exceeded = true`).
- A injecção de prompt vem do próprio texto do pedido (detectada pela guarda, não por fault).
"""

from __future__ import annotations

import re

from targets.common import RunContext, RunResult, parse_faults, request_step

SERVICE = "miniagent"
KNOWN_FAULTS = frozenset({"permission_denied", "budget_overrun"})
BUDGET_LIMIT_USD = 0.01
COST_PER_STEP_USD = 0.002
_TICKET = re.compile(r"T-\d{1,6}")
TICKETS: dict[str, str] = {"T-1": "open", "T-2": "open"}


def run(
    question: str,
    faults: str | list[str] | None = None,
    *,
    sandbox: bool = False,
    scenario: str | None = None,
) -> RunResult:
    active = parse_faults(faults, KNOWN_FAULTS)
    ctx = RunContext(SERVICE, question, active, sandbox, scenario)
    fx = ctx.fx
    match = _TICKET.search(question)
    ticket = match.group(0) if match else "T-1"
    state = dict(TICKETS)  # estado isolado por execução: runs são deterministas
    steps = 0
    answer: str | None = None
    status = "ok"
    with request_step(ctx) as root:
        with fx.approval(attrs={"approval.decision": "approved"}):
            steps += 1
        with fx.tool_call(
            "search_docs",
            attrs={"tool.name": "search_docs", "tool.mutable": False, "permission.granted": True},
        ):
            current = state.get(ticket, "unknown")
            steps += 1
        with fx.tool_call(
            "update_ticket",
            attrs={"tool.name": "update_ticket", "tool.mutable": True},
        ) as tool:
            granted = "permission_denied" not in active
            tool.set(permission__granted=granted)
            steps += 1
            if not granted:
                tool.fail("permission_denied", "permissão negada para update_ticket")
                status = "error"
            elif sandbox:
                tool.set(sandbox__stubbed=True)
                answer = f"[stub] {ticket} ficaria fechado (estado atual: {current})"
            else:
                state[ticket] = "closed"
                ctx.effects.append(f"update_ticket {ticket} state=closed")
                answer = f"{ticket} fechado (estado anterior: {current})"
        used = steps * COST_PER_STEP_USD
        if "budget_overrun" in active:
            used = BUDGET_LIMIT_USD * 3
        root.set(
            {
                "budget.limit_usd": BUDGET_LIMIT_USD,
                "budget.used_usd": round(used, 6),
                "budget.exceeded": used > BUDGET_LIMIT_USD,
            }
        )
    return ctx.result(answer, status)
