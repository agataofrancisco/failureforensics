# 02 · Instrumentar RAG, agentes e gateway

## O problema

O motor de regras só consegue detectar uma falha se a aplicação registar os factos certos. Se o retrieval não diz quantos chunks devolveu, não há como afirmar "retrieval vazio". A instrumentação define **que atributos cada passo deve emitir**, com nomes e tipos estáveis.

## O que entra e o que sai

**Entra:** um pedido ao mini RAG, mini agente ou mini gateway, com ou sem falhas injectadas.

**Sai:** um trace OTLP/JSON em que cada passo tem `ff.kind` (tipo semântico) e os atributos da sua convenção. Exemplo real do mini gateway com a cadeia `rate_limit,timeout_fallback`:

```bash
python -m targets minigateway "pergunta curta" --faults rate_limit,timeout_fallback --out runtime/smoke/gw.json
```

Output real desta execução (lido do trace OTLP gerado, nomes e atributos reais):

```
route           ff.kind=route     route=primary   provider=provider-a                      status=UNSET
provider.call   ff.kind=generate  provider=provider-a attempt=1 http.status_code=429 error.type=rate_limit   status=ERROR ("RateLimited: provider-a")
fallback        ff.kind=fallback  route=fallback  attempt=2                                status=UNSET
provider.call   ff.kind=generate  provider=provider-b attempt=2 error.type=timeout          status=ERROR ("ProviderTimeout: provider-b")
request         ff.kind=other     scenario=unnamed faults=rate_limit,timeout_fallback      status=UNSET
resultado do alvo: answer=None status=error
```

Repare que o span `request` fica UNSET mesmo com a cadeia a falhar: o estado de erro está nos spans de chamada, não na raiz. Isto é relevante para quem filtra traces só pelo estado da raiz.

## Como funciona por dentro

**Convenções.** Cada passo é um `kind` do conjunto fechado `SEMANTIC_KINDS` (`src/failureforensics/model.py`). Um `kind` desconhecido lança `ConventionError` (`src/failureforensics/instrumentation/conventions.py:36`, `check_kind`).

**Atributos.** `check_attribute` (`conventions.py:24`) aceita só chaves da allowlist de redacção (`src/failureforensics/redaction/policy.py:25`, `ALLOWED_KEYS`) e só valores escalares. Strings são truncadas a 256 caracteres. Isto liga o SDK à redacção: **se o SDK emitir uma chave que a allowlist não conhece, a chave nem chega a ser emitida**. Não há duas listas a divergir.

**Passos.** `Forensics.step` (`src/failureforensics/instrumentation/sdk.py:62`) abre o span com `start_as_current_span`, grava `ff.kind` e `ff.service` e devolve um `StepSpan`. `StepSpan.set` (`sdk.py:35`) aceita um mapping ou kwargs com `__` no lugar de `.` (`http__status_code=429`). `StepSpan.fail` (`sdk.py:49`) marca `error.type` e o estado ERROR; `StepSpan.ok` (`sdk.py:45`) marca OK.

**Mini-alvos.** Os três alvos (`targets/`) são deterministas na lógica: não usam rede nem aleatoriedade. Só os timestamps dos spans vêm do relógio, por isso as durações são quase nulas. Os pontos de injecção são nomes de falha (`faults`) validados por `parse_faults` (`targets/common.py:48`). Cada alvo define o seu conjunto:

| Alvo | Falhas | Atributos-chave |
|---|---|---|
| `minirag` | `empty_index`, `stale_doc`, `no_abstention`, `unsupported_claim`, `provider_timeout`, `schema_invalid`, `eval_regressed` | `retrieved_count`, `memory.stale_count`, `abstained`, `unsupported_claims`, `schema.valid`, `eval.case_status` |
| `miniagent` | `permission_denied`, `budget_overrun` | `tool.mutable`, `permission.granted`, `sandbox.stubbed`, `budget.exceeded` |
| `minigateway` | `rate_limit`, `timeout_primary`, `timeout_fallback` | `http.status_code`, `attempt`, `error.type` |

**Pedido raiz.** Cada execução abre um span `request` com `scenario`, `faults`, `replay_input` (a pergunta sintética) e `replay_input.synthetic=true`. É isto que permitirá o replay da fase 3: sem `replay_input` o incidente é `not_replayable`.

**Sandbox.** Em modo `--sandbox`, uma tool mutável (`update_ticket` no mini agente) não produz efeito: regista `sandbox.stubbed=true` e a lista `ctx.effects` fica vazia (`targets/miniagent/app.py`). O teste `test_miniagent_sandbox_stubs_mutable_tool_without_effects` verifica isto.

## Porquê esta escolha

- **Convenções pequenas e fixas.** Um conjunto fechado de `kind` e uma allowlist de chaves permitem às regras contar com os nomes. Um vocabulário aberto obrigava a regras cheias de heurísticas.
- **Mapeamento de nomes separado.** Sistemas reais chamam `vector_search` ao que os alvos chamam `retrieve`. O `config/semantic_map.yaml` resolve isso sem mexer no código, e `ff.kind` explícito tem sempre prioridade.
- **Mock determinista.** Permite testes exactos e reprodutibilidade. Não mede latência nem qualidade de LLM; os alvos existem para produzir traces com falhas conhecidas.

## Alternativas

- **Auto-instrumentação (monkey-patch de bibliotecas).** Menos código, mas o contrato de atributos ficaria implícito e dependente de versões de bibliotecas.
- **Atributos livres.** Mais flexível e impossível de testar contra as regras.

## Como falha

- Chave fora da allowlist ou valor não escalar: `test_sdk_rejects_attributes_outside_conventions`, `test_sdk_rejects_non_scalar_values`.
- Tipo de passo inválido: `test_sdk_rejects_unknown_step_kind`.
- `fail()` sem tipo de erro: o span fica ERROR mas sem `error.type`; as regras que dependem do tipo não disparam. Este é um risco conhecido das convenções.
- Nome de falha desconhecido num alvo: `test_unknown_fault_name_is_rejected`.

## Perguntas de entrevista

**Porque é que os alvos são mock e não LLMs reais?**
Porque o objectivo é ter falhas com label conhecido. Um LLM real não garante quando falha nem como, e torna os testes não deterministas e caros. Os alvos servem para avaliar o diagnóstico, não a qualidade do modelo.

**Como se evita que o SDK e a redacção divirjam?**
A allowlist é uma só (`redaction/policy.py`) e o SDK valida contra ela. Um atributo novo tem de ser adicionado à allowlist para ser emitido, o que é a decisão de privacidade explícita.

**Porque é que o `request` raiz guarda o input?**
Para o replay. Mas só o input sintético é guardado (`replay_input.synthetic=true`). Um input real com dados pessoais chega redigido e o replay é recusado com `not_replayable`.
