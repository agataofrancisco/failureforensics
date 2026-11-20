"""Mini RAG determinista: ingest -> retrieve -> rerank -> generate -> verify.

Falhas injectáveis (faults):
- empty_index: retrieve não devolve nada.
- stale_doc: retrieve inclui um documento superseded.
- no_abstention: sem contexto, generate responde com confiança em vez de abster-se.
- unsupported_claim: generate acrescenta uma afirmação sem suporte no contexto.
- provider_timeout: generate termina com timeout.
- schema_invalid: verify marca a saída como inválida face ao schema.
- eval_regressed: o harness de avaliação marca o caso como regredido (label de ground truth).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from targets.common import ProviderTimeout, RunContext, RunResult, parse_faults, request_step

SERVICE = "minirag"
KNOWN_FAULTS = frozenset(
    {
        "empty_index",
        "stale_doc",
        "no_abstention",
        "unsupported_claim",
        "provider_timeout",
        "schema_invalid",
        "eval_regressed",
    }
)
TOP_K = 3
THRESHOLD = 0.2
_WORD = re.compile(r"[a-zà-ÿ0-9]+")
_CITATION = re.compile(r"\[([a-z0-9\-]+)\]")


@dataclass(frozen=True)
class Doc:
    doc_id: str
    text: str
    superseded_by: str | None = None


CORPUS: tuple[Doc, ...] = (
    Doc("pol-ferias", "Os colaboradores têm 22 dias úteis de férias por ano."),
    Doc("pol-ferias-2019", "Os colaboradores têm 25 dias úteis de férias por ano.", "pol-ferias"),
    Doc(
        "pol-reembolso", "As despesas de deslocação são reembolsadas até 30 dias após a submissão."
    ),
    Doc("sec-passwords", "As passwords devem ter pelo menos 12 caracteres."),
)


def tokens(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if len(w) > 2}


def overlap(query: set[str], text: str) -> float:
    if not query:
        return 0.0
    return len(query & tokens(text)) / len(query)


def retrieve(question: str, faults: frozenset[str]) -> list[tuple[float, Doc]]:
    if "empty_index" in faults:
        return []
    query = tokens(question)
    pool = [d for d in CORPUS if "stale_doc" in faults or d.superseded_by is None]
    scored = [(overlap(query, d.text), d) for d in pool]
    ranked = sorted((s for s in scored if s[0] > 0), key=lambda item: (-item[0], item[1].doc_id))
    return ranked[:TOP_K]


def mock_answer(hits: list[tuple[float, Doc]], faults: frozenset[str]) -> tuple[str, bool]:
    if not hits:
        if "no_abstention" in faults:
            return f"{CORPUS[0].text} [{CORPUS[0].doc_id}]", False
        return "Não tenho informação suficiente para responder.", True
    best = hits[0][1]
    answer = f"{best.text} [{best.doc_id}]"
    if "unsupported_claim" in faults:
        answer += " O prazo para reembolso é de 90 dias. [pol-reembolso]"
    return answer, False


def is_supported(claim: str, hits: list[tuple[float, Doc]]) -> bool:
    claim_tokens = tokens(claim)
    if not claim_tokens or not hits:
        return False
    return any(overlap(claim_tokens, doc.text) >= 0.6 for _, doc in hits)


def split_claims(answer: str) -> list[str]:
    plain = _CITATION.sub("", answer)
    return [c.strip() for c in re.split(r"(?<=[.!?])\s+", plain) if c.strip()]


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
    abstained = False
    status = "ok"
    with request_step(ctx):
        with fx.ingest(attrs={"model": "mock-embed"}):
            pass
        with fx.retrieve() as r:
            hits = retrieve(question, active)
            top = hits[0][0] if hits else 0.0
            stale = sum(1 for _, d in hits if d.superseded_by is not None)
            r.set(
                retrieved_count=len(hits),
                top_score=round(top, 3),
                threshold=THRESHOLD,
                memory__stale_count=stale,
                doc_id=",".join(d.doc_id for _, d in hits),
            )
        with fx.rerank() as rr:
            hits = sorted(hits, key=lambda item: (-item[0], item[1].doc_id))
            rr.set(retrieved_count=len(hits))
        try:
            with fx.generate(attrs={"model": "mock-llm", "provider": "mock-provider"}) as g:
                if "provider_timeout" in active:
                    g.fail("timeout", "provider timeout simulado")
                    raise ProviderTimeout("provider timeout simulado")
                answer, abstained = mock_answer(hits, active)
                g.set(
                    abstained=abstained,
                    eval__case_status="regressed" if "eval_regressed" in active else "ok",
                )
        except ProviderTimeout:
            status = "error"
        with fx.verify() as v:
            claims = split_claims(answer) if answer else []
            unsupported = [] if abstained else [c for c in claims if not is_supported(c, hits)]
            citations = len(_CITATION.findall(answer or ""))
            v.set(
                citations=citations,
                unsupported_claims=len(unsupported),
                schema__valid="schema_invalid" not in active,
            )
    return ctx.result(answer, status)
