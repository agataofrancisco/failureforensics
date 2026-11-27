# Tasks

## 0. Fundações

- [x] 0.1 Criar a estrutura `src/failureforensics/`, `tests/`, `frontend/`, `docs/learn/`, `targets/`, `datasets/faults/`; verificar com `git status`
- [x] 0.2 Confirmar e fixar versões em `pyproject.toml` (FastAPI, Pydantic v2, SQLAlchemy, httpx, pytest, Ruff, opentelemetry-sdk); `Settings`, `.env.example`, `/health`, autenticação demo com papéis; verificar que `ruff check` e `pytest` passam
- [x] 0.3 Escrever `docs/learn/00-visao-geral.md` com o diagrama do pipeline; verificar que corresponde aos módulos
- [x] 0.4 Criar os mini-alvos `targets/minirag`, `targets/miniagent` e `targets/minigateway` em modo mock determinístico, com pontos de injecção de falhas; verificar que cada um corre um pedido de exemplo


## 1. Ingestão e instrumentação

- [x] 1.1 Implementar o modelo de span, a persistência e o mapeamento semântico YAML; verificar com teste de convenções diferentes → mesmo `kind`
- [x] 1.2 Implementar a redacção (segredos, PII, allowlist) antes de qualquer escrita; verificar com testes de `Bearer sk-...`, email, IBAN e casos adversariais
- [x] 1.3 Implementar `POST /traces/import` (OTLP JSON e formato simples, `incomplete_trace`); verificar com fixtures
- [x] 1.4 Implementar o SDK de instrumentação e aplicá-lo aos mini-alvos (RAG, ferramentas, routing); verificar que o mini RAG produz os spans e atributos esperados
- [x] 1.5 Escrever `docs/learn/01` a `03`; verificar com traces reais dos mini-alvos

## 2. Detecção

- [x] 2.1 Implementar o motor de regras versionado e as 10 regras da taxonomia com evidence score; verificar com um trace golden por regra
- [x] 2.2 Implementar os diagnósticos (observação, hipótese, método, check, replay_id) e a ordenação de falhas aninhadas; verificar com o teste rate_limit→fallback→timeout
- [x] 2.3 Implementar o resumo opcional por LLM com validação de referências; verificar com teste de span inexistente → `invalid_reference`
- [x] 2.4 Escrever `docs/learn/04` a `06`; verificar que os exemplos vêm dos testes

## 3. Incidentes e replay

- [x] 3.1 Implementar os incidentes, as versões, os filtros, o feedback e `GET /metrics`; verificar com testes de filtro e falso positivo
- [x] 3.2 Implementar o replay em sandbox (stubs mutáveis, mock por omissão, `not_replayable`); verificar com testes
- [x] 3.3 Implementar o relatório Markdown e a comparação bom vs mau; verificar com o snapshot de um relatório
- [x] 3.4 Implementar as vistas do painel (lista, árvore de spans, lado a lado, exportar); verificar no browser
- [x] 3.5 Escrever `docs/learn/07-replay-seguro.md`; verificar com o teste de stub

## 4. Avaliação

- [x] 4.1 Criar a suite de fault injection (≥8 cenários incluindo incompletos, redigidos, adversariais e aninhados) com labels e um subconjunto "não visto"; verificar a geração
- [x] 4.2 Implementar o runner (precisão/recall por tipo, FP, % reproduzidos, exactidão de localização, tempo de laboratório); verificar o relatório com metadados
- [x] 4.3 Correr a avaliação e documentar os diagnósticos correctos e incorrectos; verificar que os números vêm da run
- [x] 4.4 Escrever `docs/learn/08-metricas-de-diagnostico.md`, o compose opcional com Phoenix; verificar a consistência

## 5. Entrega

- [x] 5.1 Dockerfile, `docker-compose.yml` (marcado como não testado localmente) e CI (Ruff, pytest, experiência em mock, build do frontend); verificar a validade do workflow (2026-11-27: `docker compose up --build` OK: api `/health` 200, Phoenix 200, collector OTel a correr)
- [x] 5.2 `README.md`, `docs/architecture.md`, `docs/decisions.md` e `docs/case-study.md`; verificar que os comandos correm
- [x] 5.3 `docs/learn/09-perguntas-de-entrevista.md` (≥25); verificar a consistência com o código
- [x] 5.4 Revisão de segurança independente (redacção, replay sem efeitos, referências do LLM, exposição de traces); verificar que os achados estão resolvidos ou documentados

## Workflow follow-up

- Ligar ao GroundVault/AgentStation/ModelMesh quando estiverem instrumentados.
- Arquivar após revisão.
