# 06 · Falhas aninhadas

## O problema

Uma falha raramente vem sozinha. Num gateway, um `429` do provider primário leva a um fallback, e o provider de fallback pode também falhar com timeout. Se o diagnóstico listar só o timeout, o investigador vai procurar a causa no provider errado. Se listar tudo sem ordem, não sabe por onde começar.

O requisito é listar **todas** as falhas e indicar **uma** como candidata principal, sem fingir que se sabe a causa.

## O que entra e o que sai

**Entra:** o mini gateway com a cadeia `rate_limit,timeout_fallback`: o primário responde 429, o fallback termina com timeout.

```bash
python -m targets minigateway "pergunta curta" --faults rate_limit,timeout_fallback --out runtime/smoke/gw.json
```

**Sai:** dois diagnósticos, com `rate_limit` como primário. Output real da base de dados:

```
rate_limit        score=0.95 is_primary=True   span=80e2ec7ac1e3391f  (provider.call, attempt=1, http=429)
provider_timeout  score=0.95 is_primary=False  span=1c4b83d1d7883585  (provider.call, attempt=2, error.type=timeout)
chain (por tempo, desempate pelo fim):
  36d755d1ae6f424b  route           route=primary provider=provider-a
  80e2ec7ac1e3391f  provider.call    attempt=1  http=429  error.type=rate_limit
  5b8219dd180e6441  fallback         attempt=2
  1c4b83d1d7883585  provider.call    attempt=2  error.type=timeout
```

A cadeia tem quatro spans, por ordem temporal: o `route`, o primeiro `provider.call` (o 429), o `fallback` e o segundo `provider.call` (o timeout). O route e o fallback não são achados, mas entram na cadeia porque explicam o caminho.

Nota sobre a ordem: o `route` e o primeiro `provider.call` começam no mesmo instante, porque o mock é instantâneo. O desempate é pelo fim do span: o route tem duração zero e fica primeiro. Antes desta correcção, o desempate era pelo `span_id`, que é arbitrário, e a cadeia saía com o 429 à frente do route. Um teste de regressão fixa a ordem (`test_zero_duration_span_sorts_before_sibling_starting_same_instant`).

## Como funciona por dentro

A ordenação está em `src/failureforensics/rules/engine.py:30` (`evaluate`):

```python
sorted(findings, key=lambda f: (f.span.start_ns, f.span.depth, _RANK.get(f.type, len(PRECEDENCE))))
```

Por ordem de prioridade:

1. **Início temporal, depois fim.** O span mais cedo é o mais a montante. Um `429` acontece antes do timeout do fallback. Se dois spans começam no mesmo instante, ganha o que acaba primeiro.
2. **Profundidade na árvore.** Desempata spans com o mesmo início e fim, por exemplo o pai e o filho.
3. **Precedência de dependência** (`PRECEDENCE`, `engine.py:15`). Desempate final, com causas conhecidas antes de consequências: `budget_exceeded`, `rate_limit`, `provider_timeout`, ...

O primeiro da lista fica com `is_primary = true` (`src/failureforensics/incidents/diagnosis.py:13`). Os restantes **não são descartados**: continuam na lista, sem a marca.

A cadeia causal (`causal_chain`, `diagnosis.py:39`) junta os spans dos achados aos spans de encaminhamento (`route`, `fallback`) e ordena-os por tempo.

## Porquê esta escolha

- **Não descartar falhas.** Um fallback que falha também é informação: mostra que o fallback não resolveu o problema. Descartá-lo esconderia a segunda decisão errada.
- **Ordenar por tempo primeiro.** É a única ordem que não depende de conhecimento do domínio e que se pode verificar no trace. Uma falha que começou depois não pode ser a causa de uma que começou antes.
- **Precedência só como desempate.** Se a precedência ganhasse ao tempo, o sistema diria "o timeout é a causa" só porque um tipo está numa lista. Usar a lista só para empates mantém a ordem baseada em factos.

## Alternativas

- **Grafo de causalidade com arestas explícitas.** Mais expressivo, mas exige que o produtor declare dependências. Não temos essa informação nos traces actuais.
- **Só a falha mais grave.** Esconde falhas em cadeia e obriga a escolher gravidade como critério de causa, o que não é causa.
- **Causalidade inferida por LLM.** Rejeitado: o LLM afirmaria causalidade sem prova.

## Como falha

- **Falhas paralelas com o mesmo instante.** Dois spans que começam no mesmo nanossegundo caem no desempate por profundidade e precedência. A ordem é determinista, mas pode não ser a causal. Este caso é limitação conhecida.
- **Ciclos ou spans órfãos.** A árvore quebra ciclos e marca órfãos (`src/failureforensics/model.py:76`, `build_trace`), por isso a ordenação não entra em loop. Os testes cobrem ciclos (`tests/test_model_and_semantic.py`).
- **Causa fora do trace.** Se o `429` veio de um proxy que não está instrumentado, o trace mostra o sintoma e não a origem. A cadeia só é tão completa quanto a instrumentação.

Testes que fixam este comportamento:

- `test_nested_chain_keeps_all_failures_with_rate_limit_as_primary` (`tests/test_rules_golden.py`)
- `test_gateway_nested_chain_rate_limit_fallback_timeout` (`tests/test_sdk_and_targets.py`)
- `test_chain_import_creates_incident_with_ordered_diagnoses` (`tests/test_incidents_detection.py`), que exige a cadeia exacta.

## Perguntas de entrevista

**Porque é que o `rate_limit` é o primário e não o timeout, se o timeout é o erro final?**
Porque o timeout só acontece depois do 429 e num provider diferente. O erro final é a consequência, não a causa mais provável. O primário é o primeiro achado na cadeia temporal.

**Porque não usar a gravidade para escolher o primário?**
Gravidade diz o impacto, não a origem. Um timeout pode ser o pior sintoma e ter um 429 como origem. Misturar as duas coisas faz o diagnóstico responder a uma pergunta diferente.

**O que significa "candidato principal"?**
É o achado que o sistema propõe como ponto de partida para investigar, com justificação temporal. A palavra "candidato" marca que pode não ser a causa real. Quem decide é o investigador.

**Como testarias uma cadeia com 3 falhas independentes?**
Com um trace golden em que as falhas não têm relação de tempo nem de árvore, e verificaria que a ordem é a do tempo e que as três ficam na lista. Ainda não temos este caso; fica na lista de limitações.
