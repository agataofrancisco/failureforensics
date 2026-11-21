# 07 · Replay seguro em sandbox

## O problema

Para confirmar uma hipótese é preciso voltar a correr o caso. Mas o trace original veio de produção: reexecutá-lo pode enviar emails, mudar tickets, gastar dinheiro num provider ou expor dados. O replay tem de reproduzir a falha **sem efeitos reais**, e recusar quando não consegue garantir isso.

## O que entra e o que sai

**Entra:** o incidente de um orçamento excedido (`tests/golden/R10_budget_exceeded.json`), cujo span `update_ticket` é uma tool mutável.

**Sai:** o pedido `POST /incidents/{id}/replay` (papel analyst), com a resposta real:

```json
{"replay_id": "rpl_06473dfa381d", "status": "completed", "reason": "replay em sandbox",
 "reproduced": true, "replay_trace_id": "71edbbc67dcc7ac2a6131130763d928f",
 "external_effects": 0, "replayed_types": ["budget_exceeded"]}
```

O replay reproduziu `budget_exceeded` (`reproduced: true`) e a tool mutável não produziu efeitos (`external_effects: 0`). Um input redigido responde `409` com `status: not_replayable` e o motivo (teste `test_redacted_input_is_refused_with_reason`).

## Como funciona por dentro

- **Elegibilidade** (`src/failureforensics/replay/eligibility.py`, `check_replayable`): o span raiz tem de ter `replay_input` de texto, `replay_input.synthetic = true` e nenhum marcador `[REDACTED:`. Caso contrário, `not_replayable` com o motivo.
- **Adaptador** (`src/failureforensics/replay/service.py`, `run_replay`): o `service` do span raiz escolhe o alvo no registo `targets.TARGETS`. O alvo recebe a pergunta sintética e as falhas gravadas no span raiz (`faults`), e corre com `sandbox=True`.
- **Stub de tools mutáveis** (`targets/miniagent/app.py`): quando `sandbox=True`, `update_ticket` não altera o estado; regista `sandbox.stubbed=true` e a lista de efeitos fica vazia. `external_effects` é o número de efeitos registados e tem de ser 0. Os testes verificam isto.
- **Importação**: o trace do replay entra pelo mesmo pipeline de importação (com redacção) e fica ligado ao incidente por `ReplayRow`. Não cria novo incidente.
- **Reprodução**: `reproduced` é verdadeiro se algum tipo de diagnóstico activo do original aparecer no replay.

## Porquê esta escolha

- **Recusar é melhor do que adivinhar.** Um input redigido não é o input real; reexecutá-lo com um texto parcial daria um resultado sem valor e enganador. A recusa com motivo é o comportamento honesto.
- **Stub na fronteira da tool, não no alvo inteiro.** O alvo continua a exercitar a sua lógica (aprovação, permissões, orçamento) e só o efeito externo é substituído.
- **Mock por omissão.** Não há provider real nesta fase. Um provider real exigiria flag e tecto de custo, e fica fora deste âmbito.

## Alternativas

- **Replay com provider real e ferramentas reais em conta de teste.** Mais fiel, mas um erro de configuração envia efeitos reais. Rejeitado para esta fase.
- **Gravar e reproduzir respostas (record/replay de HTTP).** Útil para providers reais; não se aplica aos mocks, que já são deterministas.
- **Reexecutar o input redigido.** Rejeitado pelas razões acima.

## Como falha

- **Tool mutável não marcada.** Se o produtor não marcar `tool.mutable=true`, o stub não é aplicado. O sandbox depende da instrumentação; é a limitação principal e está documentada.
- **Alvo sem adaptador.** Devolve `not_replayable` com "alvo sem adaptador de replay", em vez de falhar em silêncio.
- **Falsa reprodução.** Um replay pode reproduzir o tipo por outro caminho. `reproduced` mede o tipo, não a causa.

Testes que fixam o comportamento: `test_replay_reproduces_retrieval_miss_in_sandbox`, `test_replay_of_mutable_tool_has_no_external_effects`, `test_redacted_input_is_refused_with_reason`, `test_miniagent_sandbox_stubs_mutable_tool_without_effects`.

## Perguntas de entrevista

**Como garantes que um replay não tem efeitos colaterais?**
Três camadas: o input só é reproduzido se for sintético e íntegro; as tools mutáveis são substituídas por stubs no modo sandbox; e o número de efeitos registados é devolvido e tem de ser zero. A garantia depende da marcação correcta das tools, por isso não é absoluta.

**Porque é que o replay recusa inputs redigidos?**
Porque reexecutar um texto com marcadores altera o caso. Um resultado de um caso diferente não serve para confirmar um diagnóstico.

**Porque é que o replay não cria um novo incidente?**
Para não duplicar diagnósticos a partir de execuções provocadas pelo próprio investigador. O trace do replay fica ligado ao incidente original.
