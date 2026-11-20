# 00 · Visão geral do FailureForensics

## O problema

Quando uma aplicação RAG, um agente ou um gateway de LLMs falha, raramente há um stack trace útil. O erro pode estar no retrieval que não devolveu nada, numa resposta sem suporte nas fontes, num timeout de um provider, num schema inválido ou numa tentativa de injecção de prompt. Hoje investiga-se isto à mão, span a span.

O FailureForensics recebe traces, normaliza-os, aplica regras determinísticas sobre atributos observáveis e apresenta **observações** e **hipóteses** de causa. Nunca apresenta uma hipótese como facto. Permite também reproduzir o input de um incidente num sandbox, sem efeitos reais.

## O pipeline

```mermaid
flowchart LR
    A[Mini-alvos ou apps reais<br/>SDK de instrumentação] -->|OTLP/JSON ou simple| B[POST /traces/import]
    B --> C[Parse defensivo<br/>ingest/otlp.py, ingest/simple.py]
    C --> D[Redacção<br/>redaction/policy.py]
    D --> E[Modelo interno<br/>model.py: Span, TraceView]
    E --> F[(SQLite / Postgres)]
    E --> G[Motor de regras<br/>rules/]
    G --> H[Diagnósticos<br/>observado vs hipótese]
    H --> I[Incidentes versionados<br/>incidents/]
    I --> J[Replay em sandbox<br/>replay/]
    I --> K[Painel React e relatório Markdown]
```

A regra de ouro: **a redacção acontece antes de qualquer escrita**. Nem a base de dados, nem o ficheiro de trace emitido pelo SDK recebem valores em bruto.

## Módulos e responsabilidades

| Módulo | Responsabilidade |
|---|---|
| `src/failureforensics/ingest/` | Parse de OTLP/JSON e do formato simple, importação tudo-ou-nada |
| `src/failureforensics/redaction/` | Padrões de segredos e PII com validadores, allowlist de atributos |
| `src/failureforensics/model.py` | Modelo interno `Span` e `TraceView`; profundidade, órfãos, ciclos |
| `src/failureforensics/semantic.py` + `config/semantic_map.yaml` | Convenções de nomes -> tipo semântico (`retrieve`, `generate`, ...) |
| `src/failureforensics/instrumentation/` | SDK que cria spans com atributos padronizados e exporta OTLP/JSON redigido |
| `targets/` | Três mini-alvos deterministas com pontos de injecção de falhas |
| `src/failureforensics/api/` | FastAPI, autenticação demo com papéis (viewer, analyst, admin) |
| `src/failureforensics/store/`, `models.py` | Persistência SQLAlchemy |

## Estado desta fase

Esta documentação acompanha a change `bootstrap-failureforensics`. Nesta fase estão implementados a ingestão, a redacção, o SDK e os mini-alvos. O motor de regras, os incidentes, o replay, a UI e a avaliação chegam nas fases seguintes; os documentos correspondentes (`04` a `08`) só são escritos quando o código existir.

## Porquê um sistema próprio e não só um backend de tracing

Phoenix, Langfuse e Jaeger já visualizam traces muito bem. O FailureForensics não tenta competir com eles em armazenamento ou pesquisa. A sua contribuição é a camada **diagnóstica**: transformar atributos de spans em achados auditáveis, com a regra que os gerou, e uma forma segura de reproduzir o caso.

## Perguntas de entrevista

**Porque normalizar para um modelo interno em vez de guardar OTLP cru?**
Porque as regras ficam independentes do produtor. Uma regra pergunta "`retrieved_count` é zero?" e não precisa de saber se o span veio de um SDK OTel, de um log JSON ou de outro vendor. O custo é um passo de normalização, que é testável isoladamente.

**Porque é que a redacção vem antes da persistência e não numa camada de leitura?**
Porque um valor que chega à base de dados fica lá: backups, logs de queries e réplicas herdam-no. Redigir na leitura só esconde o problema na UI. Aqui a redacção é uma barreira de escrita (ver `03-redaccao.md`).

**O que é que este projecto NÃO faz?**
Não é um backend de tracing completo, não faz detecção de anomalias com ML e não afirma causalidade. Estas limitações estão escritas nos requisitos (`openspec/changes/bootstrap-failureforensics/specs/`).
