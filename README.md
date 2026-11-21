# FailureForensics

Importa traces de aplicações de IA (RAG, agentes, gateways de LLM), detecta falhas com **regras determinísticas**, separa **observação** de **hipótese**, agrupa tudo em **incidentes versionados** e permite **reproduzir** o caso num sandbox sem efeitos reais.

Não é um backend de tracing completo: visualização e armazenamento a longo prazo ficam para o Phoenix, Langfuse ou Jaeger. Não faz causalidade nem deteção com ML.

## Estado

- Fases 0 a 4 implementadas e testadas (ingestão, redacção, SDK, regras, incidentes, replay, relatório, UI, avaliação).
- Fase 5: Dockerfile, CI e documentação escritos. **O Docker não foi testado localmente** (sem Docker neste ambiente), e a UI não foi verificada no browser (ver `docs/case-study.md`).

## Instalação

Requer Python 3.12 e, para a UI, Node 24.

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"      # Windows; em Linux/macOS: .venv/bin/python
```

## Comandos

```bash
# Testes e lint
pytest
ruff check . && ruff format --check .

# Mini-alvos: correm um pedido e escrevem o trace OTLP/JSON
python -m targets minirag "Quantos dias de férias?" --faults empty_index,no_abstention --out runtime/rag.json
python -m targets minigateway "pergunta curta" --faults rate_limit,timeout_fallback --out runtime/gw.json

# Importar um trace diretamente para a base de dados local (cria incidentes)
python -m failureforensics import runtime/gw.json

# API HTTP (chaves de demonstração por omissão; definir FF_TOKEN_* fora de desenvolvimento)
python -m failureforensics serve --port 8000

# Avaliação de fault injection (escreve docs/evaluation/last-run.md)
python -m failureforensics eval

# UI (com a API a correr em 127.0.0.1:8000)
cd frontend && npm ci && npm run dev
```

Exemplo de importação via HTTP, com a chave de analyst de demonstração:

```bash
curl -X POST http://127.0.0.1:8000/traces/import \
  -H "X-API-Key: demo-analyst-token" -H "Content-Type: application/json" \
  --data-binary @runtime/gw.json
```

## API

| Método | Rota | Papel | Função |
|---|---|---|---|
| GET | `/health` | público | estado |
| POST | `/traces/import` | analyst | importa OTLP/JSON ou formato simple (`docs/architecture.md`) |
| GET | `/incidents` | viewer | lista com filtros `type`, `severity`, `service`, `since`, `limit`, `offset` |
| GET | `/incidents/compare?good=&bad=` | viewer | comparação boa vs má |
| GET | `/incidents/{id}` | viewer | incidente, diagnósticos, versões e replays |
| GET | `/incidents/{id}/detail` | viewer | + árvore de spans e timeline |
| GET | `/incidents/{id}/versions/{n}` | viewer | versão histórica |
| POST | `/incidents/{id}/feedback` | analyst | `false_positive` ou `confirmed`; cria nova versão |
| POST | `/incidents/{id}/replay` | analyst | replay em sandbox (201), ou 409 `not_replayable` |
| GET | `/incidents/{id}/report.md` | viewer | relatório Markdown |
| GET | `/metrics` | viewer | contagens, taxa de falsos positivos e de reprodução |

## Documentação

- `docs/architecture.md`: pipeline, módulos, formatos, API e revisão de segurança.
- `docs/decisions.md`: decisões e alternativas rejeitadas.
- `docs/case-study.md`: o que foi feito, com números medidos e limitações.
- `docs/learn/00` a `09`: aprendizagem (OTel, instrumentação, redacção, regras, replay, métricas, entrevista).
- `docs/evaluation/last-run.md`: resultado da última avaliação, gerado pela run.
- `openspec/changes/bootstrap-failureforensics/`: proposta, design, requisitos e tarefas.

## Segurança em resumo

- Redacção antes de qualquer escrita (segredos, email, telefone, IBAN, cartão, NIF) e allowlist de atributos.
- Replay só para input sintético e íntegro; tools mutáveis são stubs no sandbox.
- Autenticação demo por API key com papéis. Os tokens por omissão no código são só para desenvolvimento.
