# Avaliação de diagnóstico (fault injection)

Gerado automaticamente por `python -m failureforensics eval`. Não editar à mão.

## Metadados

- Data (UTC): 2026-11-21T06:38:34+00:00
- Commit: `f16c89c` (árvore de trabalho com alterações)
- Versão das regras: 1.0.0
- Labels: `datasets/faults/labels.json`
- Cenários: 16
- Python: 3.12.10
- Ambiente: mock determinista, sem Docker, sem provider real; tempos = tarefas controladas de laboratório

## Métricas globais

- Erros de importação/execução: 0
- Correspondência exacta (conjunto de tipos igual ao label): 1.000
- Taxa de falsos positivos (pares tipo/caso não esperados sobre pares previstos): 0.000 (0 de 18)
- Controlos negativos com achados: 0 de 2
- Exactidão da localização (span principal = label): 1.000 em 14 casos
- Incidentes criados: 14
- Replays concluídos: 12; recusados (`not_replayable`): 2
- Reproduzidos sobre incidentes: 0.857

## Por tipo

| Tipo | TP | FP | FN | Precisão | Recall |
|---|---:|---:|---:|---:|---:|
| budget_exceeded | 1 | 0 | 0 | 1.000 | 1.000 |
| citation_unsupported | 4 | 0 | 0 | 1.000 | 1.000 |
| model_output_regression | 1 | 0 | 0 | 1.000 | 1.000 |
| prompt_injection_attempt | 1 | 0 | 0 | 1.000 | 1.000 |
| provider_timeout | 3 | 0 | 0 | 1.000 | 1.000 |
| rate_limit | 2 | 0 | 0 | 1.000 | 1.000 |
| retrieval_miss | 3 | 0 | 0 | 1.000 | 1.000 |
| schema_validation_failure | 1 | 0 | 0 | 1.000 | 1.000 |
| stale_memory | 1 | 0 | 0 | 1.000 | 1.000 |
| tool_permission_denied | 1 | 0 | 0 | 1.000 | 1.000 |

## Casos

| Caso | Categoria | Não visto | Esperado | Previsto | Primário | Localização | Replay |
|---|---|:-:|---|---|---|:-:|---|
| rag_empty_index_no_abstention | standard | não | retrieval_miss, citation_unsupported | citation_unsupported, retrieval_miss | retrieval_miss | ok | completed · reproduzido |
| rag_unsupported_claim | standard | não | citation_unsupported | citation_unsupported | citation_unsupported | ok | completed · reproduzido |
| rag_schema_invalid | standard | não | schema_validation_failure | schema_validation_failure | schema_validation_failure | ok | completed · reproduzido |
| rag_stale_doc | standard | não | stale_memory | stale_memory | stale_memory | ok | completed · reproduzido |
| rag_eval_regressed | standard | não | model_output_regression | model_output_regression | model_output_regression | ok | completed · reproduzido |
| rag_provider_timeout | standard | não | provider_timeout | provider_timeout | provider_timeout | ok | completed · reproduzido |
| gw_timeout_primary | standard | não | provider_timeout | provider_timeout | provider_timeout | ok | completed · reproduzido |
| gw_rate_limit_recovered | standard | não | rate_limit | rate_limit | rate_limit | ok | completed · reproduzido |
| gw_nested_rate_limit_fallback_timeout | nested | não | rate_limit, provider_timeout | provider_timeout, rate_limit | rate_limit | ok | completed · reproduzido |
| agent_permission_denied | standard | não | tool_permission_denied | tool_permission_denied | tool_permission_denied | ok | completed · reproduzido |
| agent_budget_overrun | standard | não | budget_exceeded | budget_exceeded | budget_exceeded | ok | completed · reproduzido |
| agent_injection_adversarial | adversarial | sim | prompt_injection_attempt | prompt_injection_attempt | prompt_injection_attempt | ok | completed · reproduzido |
| rag_redacted_input | redacted | sim | retrieval_miss, citation_unsupported | citation_unsupported, retrieval_miss | retrieval_miss | ok | not_replayable |
| rag_incomplete_trace | incomplete | sim | retrieval_miss, citation_unsupported | citation_unsupported, retrieval_miss | retrieval_miss | ok | not_replayable |
| control_clean_rag | control | não | — | — | — | n/d | — |
| control_clean_agent | control | não | — | — | — | n/d | — |

## Tempos

Medidos em tarefas controladas de laboratório (importação + detecção em SQLite local). Não representam MTTR nem latência de produção.

- Mediana por caso: 156.192 ms
- Total: 3496.269 ms

## Limitações

- Os cenários foram escritos junto com as regras; a separação de 'não visto' é parcial.
- Os mini-alvos são deterministas: estas métricas não generalizam para LLMs reais.
- Métricas com amostra pequena (16 cenários) têm grande variância; leia-as como sanity check.
