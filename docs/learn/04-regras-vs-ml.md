# 04 · Regras determinísticas versus ML

## O problema

Para detectar uma falha num trace há duas maneiras óbvias: escrever regras sobre os atributos, ou treinar um classificador com exemplos. A tentação de usar ML é forte, mas numa fase inicial há três problemas: não há dataset rotulado de traces reais, um modelo não explica porque disparou, e um falso positivo com ML é difícil de corrigir.

## O que entra e o que sai

**Entra:** um trace golden, por exemplo o de um retrieval sem resultados (`tests/golden/R1_retrieval_miss.json`).

**Sai:** um achado com a regra que o gerou. Output real da regra R1 sobre esse trace (`evaluate` em `src/failureforensics/rules/engine.py:30`):

```
rule_id:  R1_retrieval_miss
type:     retrieval_miss
score:    0.9
method:   retrieved_count == 0 OU top_score < threshold, seguido de generate com abstained=false
observed: ('retrieve.retrieved_count = 0 no span ret', 'retrieve.top_score = 0.0 no span ret', 'generate.abstained = False no span gen')
```

O mesmo método aparece no diagnóstico guardado (`confidence_method`), por isso quem lê o incidente sabe **porque** foi disparado.

## Como funciona por dentro

- **Regra = função pura.** Cada regra é `TraceView -> list[Finding]` (`src/failureforensics/rules/catalog.py`). Não tem estado, não lê a base de dados e não depende da ordem de execução. Isto permite testar cada uma com um trace golden.
- **Catálogo fechado.** `CATALOG` (`catalog.py:288`) lista as 10 regras. Adicionar uma regra é alterar o catálogo e, por convenção, subir `RULESET_VERSION` (`rules/base.py`).
- **Segurança de tipos.** `num()` e `flag()` (`rules/base.py:30` e `:37`) devolvem `None` para qualquer valor que não seja do tipo esperado. Um `retrieved_count` que chega como lista não dispara nem rebenta; a regra simplesmente não vê evidência. O teste `test_rules_never_raise_on_unexpected_attribute_types` cobre isto.
- **Score de evidência.** Cada regra atribui um score fixo ou uma fórmula simples. Por exemplo, R2 usa `min(0.95, 0.7 + 0.05 * n)`, onde `n` é o número de afirmações não suportadas. O score é uma **força de evidência** do padrão, não uma probabilidade calibrada.

## Porquê esta escolha

- **Explicabilidade obrigatória.** Num incidente, a pergunta é "porque é que isto foi marcado?". Uma regra responde com a condição exacta e com os spans. Um modelo responde com um número.
- **Sem dados rotulados.** Os 12 traces golden foram escritos à mão com o seu resultado esperado. Um classificador precisaria de centenas de exemplos reais, que não existem neste projecto.
- **Correcção barata.** Um falso positivo de regra corrige-se alterando uma condição e reexecutando testes. Um falso positivo de modelo exige recolher dados e retreinar.
- **Versionamento.** `RULESET_VERSION` fica gravado em cada versão do incidente (`rules_version`). Um relatório sabe com que regras foi produzido.

## Alternativas

- **Classificador supervisionado** (por exemplo, sobre embeddings dos atributos). Fica para depois, quando houver um dataset maior. Seria uma regra adicional com score, não um substituto.
- **Detecção de anomalias** (desvio de latência ou de contagens). Excluída do âmbito: exige linhas de base de produção que não existem aqui.
- **LLM como classificador.** Rejeitado para decisão. O LLM só resume (ver `05-observacao-vs-hipotese.md` e `summary/`).

## Como falha

- **Atributos renomeados.** Se o produtor passar `retrieved_count` a `retrieval.count`, a regra fica cega sem erro. Mitigação: o mapeamento semântico e as convenções do SDK (`02-instrumentar-rag-agentes-gateway.md`). Não é solução completa, e está registado como risco na change.
- **Limiares arbitrários.** `threshold = 0.2` e os scores fixos são escolhas de projecto, não calibração. Estão documentados como tal.
- **Regra que dispara em tudo.** O trace de controlo limpo (`control_clean_rag`) garante que o caso negativo não produz achados (`tests/test_rules_golden.py`, parâmetro `control_clean_rag`).

## Perguntas de entrevista

**Quando é que uma regra é melhor do que ML?**
Quando há poucos dados, quando a decisão tem de ser explicada e auditada, quando o custo de um erro é alto e a correcção tem de ser imediata. Um diagnóstico de incidente cumpre as três.

**O que é um score de evidência e em que se distingue de uma probabilidade?**
É uma escala ordinal definida pelo autor da regra para comparar a força de padrões diferentes. Não é calibrado: um score 0.9 não quer dizer "90% de probabilidade de ser esta falha". Por isso a UI não o apresenta como percentagem.

**Como testas uma regra sem dados reais?**
Com traces golden escritos a partir do comportamento esperado, um por regra, mais um controlo negativo. Os golden são gerados por `scripts/make_golden.py` para serem reproduzíveis e revistos à mão.

**Como sabes que a regra R1 não está a disparar em demasia?**
Com o controlo negativo e com a suite de fault injection da fase 4, que mede precisão, recall e falsos positivos por tipo. Os números só entram na documentação quando vêm de uma run.
