# Arquitectura

## Pipeline

```mermaid
flowchart LR
    SDK[SDK / mini-alvos] -->|OTLP/JSON| IMP[POST /traces/import]
    SIMPLE[formato simple] --> IMP
    IMP --> PARSE[parse defensivo<br/>ingest/otlp.py, simple.py]
    PARSE --> RED[redacção<br/>redaction/policy.py]
    RED --> MODEL[Span / TraceView<br/>model.py]
    MODEL --> DB[(traces, spans)]
    MODEL --> RULES[10 regras<br/>rules/catalog.py]
    RULES --> DIAG[diagnósticos<br/>observado / hipótese]
    DIAG --> INC[(incidentes, versões)]
    INC --> REPLAY[replay sandbox<br/>replay/service.py]
    REPLAY --> DB
    INC --> API[API FastAPI] --> UI[frontend React]
    INC --> REPORT[relatório Markdown]
```

A ordem é fixa: nada é escrito antes da redacção, e a detecção só corre sobre o modelo já redigido.

## Módulos

| Caminho | Função |
|---|---|
| `src/failureforensics/ingest/` | `otlp.py` (OTLP/JSON), `simple.py` (formato simple), `importer.py` (tudo-ou-nada) |
| `src/failureforensics/redaction/` | padrões com validadores (`patterns.py`), política de atributos (`policy.py`) |
| `src/failureforensics/model.py` | `Span`, `TraceView`, `build_trace`, `order_key` |
| `src/failureforensics/semantic.py` | tipo semântico a partir de `config/semantic_map.yaml` |
| `src/failureforensics/instrumentation/` | SDK (`sdk.py`), convenções (`conventions.py`), exportador OTLP/JSON redigido (`recorder.py`) |
| `src/failureforensics/rules/` | `base.py`, `catalog.py` (10 regras), `engine.py` (ordenação) |
| `src/failureforensics/incidents/` | `diagnosis.py`, `service.py` (criação), `queries.py` (versões, feedback, métricas), `timeline.py`, `report.py` |
| `src/failureforensics/replay/` | `eligibility.py` (elegibilidade), `service.py` (execução em sandbox) |
| `src/failureforensics/summary/` | resumo mock e validação de referências `[span:<id>]` |
| `src/failureforensics/evaluation/` | `faults.py` (cenários), `runner.py` (métricas), `report.py` |
| `src/failureforensics/api/` | `app.py`, `auth.py`, `routes_traces.py`, `routes_incidents.py`, `server.py` |
| `targets/` | `minirag`, `miniagent`, `minigateway` (mock determinista com falhas injectáveis) |
| `frontend/` | Vite + React: lista, detalhe com árvore de spans, comparação, exportação |
| `datasets/faults/labels.json` | labels golden da suite |
| `docs/evaluation/` | resultado da última run (gerado) |

## Modelo de dados

SQLite por omissão (`FF_DATABASE_URL`); o SQLAlchemy permite Postgres.

- `traces (trace_id, service, source, incomplete, span_count, redactions, imported_at)`
- `spans (trace_id, span_id, parent_id, name, kind, status, start_ns, end_ns, depth, orphan, attributes JSON)`
- `incidents (id, trace_id, primary_type, severity, status, current_version, summary, summary_status)`
- `incident_versions (incident_id, version, rules_version, reason, diagnoses JSON, chain JSON)`: chave composta; as versões antigas nunca são alteradas.
- `feedback (incident_id, diagnosis_id, verdict, comment, author)`
- `replays (id, incident_id, source_trace_id, replay_trace_id, status, reason, reproduced)`

Cada diagnóstico guardado tem: `id`, `rule_id`, `rules_version`, `type`, `score`, `severity`, `span_ids`, `observed_evidence`, `probable_hypothesis`, `confidence_method`, `recommended_check`, `is_primary`, `status` (`active`, `dismissed`, `confirmed`) e `replay_id` (presente só se o input for sintético e íntegro).

## Formatos de entrada

**OTLP/JSON** (`ExportTraceServiceRequest`): `resourceSpans` → `scopeSpans` → `spans`. `traceId` e `spanId` em hexadecimal (aceita base64 com o tamanho certo). Timestamps como string decimal em nanossegundos. Atributos como `{key, value: {stringValue|intValue|boolValue|doubleValue|arrayValue}}`. Profundidade de arrays limitada a 4.

**Formato simple** (documentado aqui; validado por Pydantic com `extra="forbid"`):

```json
{
  "format": "simple",
  "traces": [
    {
      "trace_id": "t-1",
      "service": "minirag",
      "spans": [
        {"span_id": "s1", "parent_id": null, "name": "retrieve", "kind": "retrieve",
         "status": "ok", "status_message": "", "start_ms": 0, "end_ms": 12.5,
         "attributes": {"retrieved_count": 0}}
      ]
    }
  ]
}
```

Regras: `span_id` e `trace_id` com `[A-Za-z0-9_.:-]{1,64}`; `end_ms >= start_ms`; no máximo 500 traces por pedido, 5000 spans por trace e 200 atributos por span. `kind` é opcional e entra como `ff.kind`.

**Erros**: JSON inválido ou formato desconhecido → 422. Um trace inválido rejeita o pedido inteiro (nada é escrito). Trace já importado → 409. Pedido acima de `FF_MAX_IMPORT_BYTES` (5 MB por omissão) → 413.

**Trace incompleto**: um span cujo pai não existe, ou que faz parte de um ciclo, passa a raiz com `orphan=true`; o trace fica com `incomplete=true`.

## Convenções de atributos

A fonte de verdade é a allowlist em `redaction/policy.py`. O SDK só emite chaves dessa lista. Principais chaves: `ff.kind`, `ff.service`, `ff.seq`, `retrieved_count`, `top_score`, `threshold`, `memory.stale_count`, `abstained`, `unsupported_claims`, `citations`, `schema.valid`, `http.status_code`, `error.type`, `attempt`, `permission.granted`, `tool.mutable`, `sandbox.stubbed`, `budget.limit_usd`, `budget.used_usd`, `budget.exceeded`, `security.injection_detected`, `eval.case_status`, `scenario`, `faults`, `replay_input`, `replay_input.synthetic`.

## API e autenticação

Autenticação por `X-API-Key` com três papéis em ordem crescente: `viewer` (leitura), `analyst` (importação, feedback, replay), `admin`. As chaves vêm de `FF_TOKEN_VIEWER`, `FF_TOKEN_ANALYST` e `FF_TOKEN_ADMIN`. O `X-Actor` (opcional, validado) identifica o autor do feedback. O CLI actua directamente sobre a base de dados local e não passa pela autenticação HTTP.

## Revisão de segurança

Revisão feita sobre o código desta change. Cada achado tem estado: **resolvido** (com teste) ou **documentado** (limitação aceite).

| Área | Achado | Estado |
|---|---|---|
| Redacção | Segredos e PII em atributos ou texto | Resolvido: padrões com validadores, chaves de segredo redigidas, texto não allowlisted removido. Testes em `tests/test_redaction.py`. |
| Redacção | Nomes próprios e moradas não são detectados | Documentado (`docs/learn/03-redaccao.md`). |
| Redacção | Dados escritos em disco pelo SDK | Resolvido: o `TraceRecorder` redige antes de codificar. Teste `test_recorder_redacts_before_writing_to_disk`. |
| Replay | Efeitos externos ao reexecutar | Resolvido: sandbox com stubs; `external_effects` devolvido e testado. Limitação: depende de `tool.mutable` ser marcado. |
| Replay | Input com dados pessoais reexecutado | Resolvido: recusado com `not_replayable`. |
| Replay | Falhas inválidas gravadas num trace provocavam erro 500 | Resolvido nesta revisão: recusado com motivo. Teste `test_replay_with_invalid_stored_faults_is_refused_not_crashed`. |
| Resumo LLM | Referências a spans inexistentes | Resolvido: validação; a referência inválida descarta o resumo (`invalid_reference`). O LLM real não está implementado; só o mock. |
| Ingestão | Pedidos grandes | Resolvido: limite de bytes antes do parse; limites de traces, spans e atributos no formato simple. |
| Ingestão | Arrays OTLP profundamente aninhados | Resolvido nesta revisão: profundidade limitada a 4. Teste `test_deeply_nested_otlp_array_does_not_recurse_forever`. |
| Ingestão | Ids duplicados ou ciclos | Resolvido: duplicados rejeitados; ciclos partidos. |
| Autenticação | Chaves por omissão no código | Documentado: são só de desenvolvimento; a aplicação regista um aviso. Em produção, definir `FF_TOKEN_*`. |
| Autenticação | Comparação de chaves | Resolvido: `hmac.compare_digest`. |
| Autenticação | Sem limite de pedidos nem rotação de chaves | Documentado (fora de âmbito). |
| Exposição | Traces e relatórios visíveis a qualquer papel | Resolvido: leitura exige `viewer`. Documentado: qualquer viewer vê os atributos redigidos de todos os traces. |
| Frontend | Token guardado no browser | Resolvido: por omissão só em memória; `sessionStorage` apenas se o utilizador marcar a opção. |
| Frontend | Texto de traces renderizado como HTML | Resolvido: React escapa todo o texto. |
| Operação | Docker e imagens não testados | Documentado: `docker-compose.yml` e `Dockerfile` marcados como não testados; tags de imagem por fixar. |

## Limitações conhecidas

- Os mini-alvos são mock; as métricas não generalizam para LLMs reais.
- Sem deduplicação de spans entre pedidos (só de traces inteiros, com 409).
- Sem exportador HTTP no SDK; o caminho testado é ficheiro ou API.
- Sem paginação por cursor nem índices otimizados; o filtro por tipo carrega incidentes em memória.
