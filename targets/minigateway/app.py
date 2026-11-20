"""Mini gateway determinista: route -> provider A -> (fallback) -> provider B.

Falhas injectáveis (faults):
- rate_limit: o provider primário responde 429.
- timeout_primary: o provider primário termina com timeout.
- timeout_fallback: o provider de fallback termina com timeout.

Combinações úteis: `rate_limit,timeout_fallback` produz a cadeia rate_limit -> fallback -> timeout.
"""

from __future__ import annotations

from targets.common import ProviderTimeout, RunContext, RunResult, parse_faults, request_step

SERVICE = "minigateway"
KNOWN_FAULTS = frozenset({"rate_limit", "timeout_primary", "timeout_fallback"})
PRIMARY = "provider-a"
FALLBACK = "provider-b"


class RateLimited(Exception):
    """Resposta 429 simulada."""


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
    answer: str | None = None
    status = "ok"
    with request_step(ctx):
        with fx.route(attrs={"route": "primary", "provider": PRIMARY}):
            pass
        try:
            answer = _call(ctx, PRIMARY, attempt=1, fault=_primary_fault(active))
        except (RateLimited, ProviderTimeout):
            with fx.fallback(attrs={"route": "fallback", "attempt": 2}):
                pass
            try:
                answer = _call(ctx, FALLBACK, attempt=2, fault=_fallback_fault(active))
            except (RateLimited, ProviderTimeout):
                status = "error"
    return ctx.result(answer, status)


def _primary_fault(active: frozenset[str]) -> str | None:
    if "rate_limit" in active:
        return "rate_limit"
    if "timeout_primary" in active:
        return "timeout"
    return None


def _fallback_fault(active: frozenset[str]) -> str | None:
    return "timeout" if "timeout_fallback" in active else None


def _call(ctx: RunContext, provider: str, *, attempt: int, fault: str | None) -> str:
    with ctx.fx.generate(
        "provider.call",
        attrs={"provider": provider, "attempt": attempt, "model": "mock-llm"},
    ) as span:
        if fault == "rate_limit":
            span.set({"http.status_code": 429})
            span.fail("rate_limit", "429 Too Many Requests (simulado)")
            raise RateLimited(provider)
        if fault == "timeout":
            span.fail("timeout", f"timeout em {provider} (simulado)")
            raise ProviderTimeout(provider)
        span.set({"http.status_code": 200}).ok()
        return f"Resposta mock de {provider} para: {ctx.question[:40]}"
