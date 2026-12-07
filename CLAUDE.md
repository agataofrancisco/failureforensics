# FailureForensics

Importa traces de apps de IA, aplica regras determinísticas de falha, gera incidentes versionados e replay em sandbox.

## Stack
Python >=3.12,<3.13 · código em `src/` · CLI `failureforensics` (`failureforensics.cli:main`) · OTel collector + Phoenix · Frontend Vite + React 19.

## Directórios
`src/` · `config/` · `datasets/` · `deploy/` · `runtime/` · `scripts/` · `targets/` · `tests/` · `frontend/` · `openspec/{changes,specs,config.yaml}`

## Comandos
- Testes: `pytest`
- Lint: `ruff check .` (line-length 100)
- Stack: `docker compose up` (api, otel-collector, phoenix)
- Frontend (em `frontend/`): `npm run dev` e `npm run build`.

## Regras
- Regras de falha determinísticas e testáveis; incidentes versionados, nunca sobrescritos.
- Replay só em sandbox.
- Specs em `openspec/`; sem segredos no repo.
- Trabalhar neste repositório. Consultar apenas a spec relevante em `openspec/specs/` ou na mudança activa em `openspec/changes/`. Abrir `docs/briefing.md` quando for necessário recuperar os objectivos originais.
