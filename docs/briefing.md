# PROMPT 05 — FailureForensics: análise de falhas de pipelines IA

## Produto
Cria um sistema que importa traces de uma aplicação RAG/agent/gateway, detecta falhas e apresenta timeline, hipóteses de causa raiz e passos de reprodução. Não apresentar causalidade como facto quando só existem correlações. Pode ser serviço isolado ou módulo do EvalSentinel.

## Tecnologias
Python FastAPI; OpenTelemetry/OTLP para ingestão de spans; Postgres para eventos e diagnósticos; Arize Phoenix OSS ou Langfuse self-hosted para comparação/integração de tracing quando apropriado. UI React com drilldown em traces; importação JSON/OTLP synthetic. Evita duplicar todo o collector: prioriza regras sobre dados observáveis e ligação a trace IDs. Em local, compose opcional de collector+Jaeger/Phoenix, conforme dependências acessíveis.

## Taxonomia mínima
`retrieval_miss`, `citation_unsupported`, `provider_timeout`, `rate_limit`, `schema_validation_failure`, `tool_permission_denied`, `stale_memory`, `prompt_injection_attempt`, `model_output_regression`, `budget_exceeded`. Define regras determinísticas e scores de evidência; LLM pode resumir o trace mas não inventar spans. Apresenta `observed_evidence`, `probable_hypothesis`, `confidence_method`, `recommended_check`, `replay_id`; separar observação de hipótese.

## Pipeline
SDK de instrumentação exemplar para RAG com spans `ingest`, `retrieve`, `rerank`, `generate`, `verify`; para agentes spans de tool calls e approvals; para gateway spans de routing e failover. Receber eventos, remover segredos e PII de atributos e payloads, normalizar, detectar anomalias, criar relatório, permitir replay de input SINTÉTICO isolado sem executar mutações reais. Versionar incidentes e permitir marcar false positives.

## Interface
Página de incidentes, filtro por tipo/severidade/data, diagrama da árvore de spans, lado a lado de execuções boas vs ruins, geração de relatório Markdown e botão "reproduzir em sandbox". Rotas `/traces/import`, `/incidents`, `/incidents/{id}`, `/incidents/{id}/replay`, `/incidents/{id}/feedback`, `/metrics`.

## Testes e prova
Cria fault-injection suite com >=8 cenários e golden labels que apontem etapa real de falha. Mede precisão/recall de classificação, percentagem de incidentes reproduzidos, false positive rate e tempo médio de localização em tarefas de teste controladas (não inventar ganho real de MTTR empresarial). Inclui casos de trace incompleto, dados redigidos, mensagens adversariais e falhas aninhadas. Documenta exemplos de diagnósticos correctos e incorretos.

## Regras de execução (obrigatórias)
És um agente sénior de software engineering e AI engineering. A tua missão é IMPLEMENTAR código funcional neste repositório, não apenas escrever um plano ou pseudocódigo. Primeiro inspecciona o repositório; depois propõe em `IMPLEMENTATION_PLAN.md` um plano curto e segue-o por fases até teres uma versão executável. Não pares após criar ficheiros vazios. Usa documentação oficial actual das bibliotecas e fixa versões compatíveis; não inventes APIs nem dependências. Caso não tenhas acesso a rede/credenciais, implementa adaptadores, mocks determinísticos e testes locais, mas distingue explicitamente o que foi testado de verdade do que foi apenas preparado.

Normas comuns: Python 3.11+ (salvo indicação explícita), tipagem, Pydantic v2, configuração por `.env.example`, FastAPI com OpenAPI, Ruff, pytest, logging estruturado sem secrets/PII, Dockerfile, `docker-compose.yml` quando fizer sentido, healthcheck e README claro (arranque, decisões de arquitectura, ameaças, limitações, custos, credenciais e deploy). Não coloques chaves no cliente ou no Git; valida entradas, implementa timeouts/retries limitados e autenticacao para operações administrativas. Inclui modo DEMO com dados sintéticos e sem pagamento; implementa testes unitários e testes de integração determinísticos em CI, mais uma suite de integração real opcional. Escreve `docs/architecture.md`, `docs/decisions.md`, `docs/case-study.md` com métricas REAIS ou campos `TODO: medir` (nunca inventes resultados). Entrega exactamente os comandos de execução e testes e lista limitações.

Para deployment, prepara backend persistente numa VM/serviço de containers e frontend estático quando possível; não assumes que Vercel Functions suporta Redis, workers long-running, volumes persistentes ou treino GPU. Se houver persistência, usa serviço gerido/volume externo e documenta credenciais, migrações e backups. Antes de concluir, executa testes, corrige falhas, regista o output e documenta o que não foi possível executar.
