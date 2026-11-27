# FailureForensics

**Post-mortems for AI apps. Import traces from RAG pipelines, agents and LLM gateways, detect
failures with auditable rules, separate what was observed from what is suspected, and replay the
incident in a side-effect-free sandbox.**

When an AI system misbehaves, investigation usually means reading spans one by one. FailureForensics
ingests OpenTelemetry traces, redacts sensitive data before anything is stored, and runs a
deterministic rule engine that names the failure. It groups findings into versioned incidents and
lets an analyst reproduce the case safely. It complements tracing tools such as Phoenix, Langfuse
and Jaeger rather than replacing them.

## Highlights

- **Observation is not hypothesis.** Every diagnosis keeps the evidence (span attributes, timings,
  errors) apart from the inferred cause, and shows both in the report.
- **Deterministic, auditable rules.** 10 failure types, each with an evidence score, and no ML
  black box. Nested failures are ordered by precedence so the root cause comes first:
  - budget exceeded, rate limit, provider timeout,
  - tool permission denied, schema validation failure,
  - prompt-injection attempt, retrieval miss, stale memory,
  - unsupported citation, model output regression.
- **Redaction before storage.** Secrets, emails, phone numbers, IBANs, cards and tax IDs are
  redacted, behind an attribute allowlist, all before the first write.
- **Safe replay.** Only synthetic, intact input can be replayed, and mutating tools are stubs in the
  sandbox. Redacted or rootless traces are refused with a reason.
- **Versioned incidents.** Analyst feedback (`false_positive` or `confirmed`) creates a new version,
  and good and bad runs can be compared side by side.
- **Instrumented targets included.** Three deterministic mini-systems (a RAG, an agent and a
  gateway) with 9 fault-injection points generate realistic traces.

## Results (fault-injection evaluation, 16 scenarios)

From [`docs/evaluation/last-run.md`](docs/evaluation/last-run.md):

| Metric | Result |
|---|---|
| Exact match with the injected label | 1.000 |
| False positives | 0 of 18 predicted pairs |
| Negative controls with findings | 0 of 2 |
| Localisation accuracy | 1.000 over 14 cases |
| Replays completed / refused | 12 / 2 (refused: redacted input, trace without a root) |
| Incidents reproduced | 0.857 (12 of 14) |

**Honest caveat:** these numbers hold for this suite and are biased by it, because the rules and
scenarios were written together. They don't show that the rules generalise to production traces or
real LLMs, or that investigations get faster. The next step is scenarios written by someone else,
before touching the rules. See [`docs/case-study.md`](docs/case-study.md), including the bugs found
along the way.

## Pipeline

```mermaid
flowchart LR
    APP[RAG, agent, gateway<br/>OpenTelemetry SDK] --> IMP[Import<br/>OTLP/JSON]
    IMP --> RED[Redaction<br/>+ attribute allowlist]
    RED --> DB[(Spans and traces)]
    DB --> RULES[Rule engine<br/>10 failure types]
    RULES --> INC[Versioned incident<br/>observation vs hypothesis]
    INC --> REP[Markdown report]
    INC --> RPL[Sandbox replay<br/>stubbed tools]
    INC --> UI[React UI<br/>span tree, compare]
```

## Tech stack

Python 3.12 · FastAPI · OpenTelemetry · SQLAlchemy · Pydantic v2 · React + Vite · pytest · Ruff ·
Docker Compose (with an OTel Collector and Phoenix) · GitHub Actions

## Run it locally

```bash
python -m venv .venv && .venv/Scripts/python -m pip install -e ".[dev]"

# generate a failing trace with injected faults, then import it
python -m targets minigateway "short question" --faults rate_limit,timeout_fallback --out runtime/gw.json
python -m failureforensics import runtime/gw.json

python -m failureforensics serve --port 8000      # API (demo keys by default)
python -m failureforensics eval                   # fault-injection evaluation
cd frontend && npm ci && npm run dev              # UI
```

**Docker** (API, OpenTelemetry Collector and Phoenix). Verified on 2026-11-27: API `/health`
returns 200 and the Phoenix UI is served on port 6006. The compose file refuses to start without
role tokens, so set `FF_TOKEN_ADMIN`, `FF_TOKEN_ANALYST` and `FF_TOKEN_VIEWER` in your shell, then
run `docker compose up --build`.

## API (excerpt)

| Method | Route | Role | Purpose |
|---|---|---|---|
| POST | `/traces/import` | analyst | import OTLP/JSON or the simple format |
| GET | `/incidents` | viewer | list with filters |
| GET | `/incidents/{id}/detail` | viewer | span tree and timeline |
| GET | `/incidents/compare?good=&bad=` | viewer | good against bad run |
| POST | `/incidents/{id}/feedback` | analyst | creates a new incident version |
| POST | `/incidents/{id}/replay` | analyst | sandbox replay, or 409 `not_replayable` |
| GET | `/incidents/{id}/report.md` | viewer | Markdown post-mortem |
| GET | `/metrics` | viewer | counts, false-positive and reproduction rates |

## Quality checks

```bash
ruff check . && ruff format --check .
pytest              # 129 tests, including the evaluation suite
```

## Known limitations

- **Mock targets only:** no real latency, LLMs or network failures.
- **Small suite:** 16 scenarios, not independent from the rules.
- **Narrow redaction:** it covers known formats only, with no detection of personal names.
- **Demo security:** API-key auth, with no rate limiting or key rotation.

## Documentation

- [`docs/architecture.md`](docs/architecture.md): pipeline, formats, API and security review.
- [`docs/decisions.md`](docs/decisions.md), [`docs/case-study.md`](docs/case-study.md)
- [`docs/learn/`](docs/learn/) (Portuguese): OpenTelemetry traces and spans, instrumenting RAG,
  agents and gateways, redaction, rules against ML, observation against hypothesis, nested
  failures, safe replay and diagnostic metrics, plus interview questions.
