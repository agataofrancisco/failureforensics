# 08 · Métricas de diagnóstico

## O problema

Dizer que um diagnóstico "funciona" não basta. É preciso medir: quantas falhas se detectam (recall), quantas detecções estão certas (precisão), quantos alarmes falsos aparecem, se a falha principal é localizada no span certo e se o caso se reproduz. Sem números medidos, qualquer afirmação é opinião.

Esta fase mede o que o sistema faz **no seu próprio laboratório**. Não mede MTTR de produção, nem a qualidade de LLMs reais.

## O que entra e o que sai

**Entra:** a suite de fault injection (`datasets/faults/labels.json`, 16 cenários). Cada cenário tem um label golden: tipos esperados, span principal e atributos do span.

```bash
python -m failureforensics eval
```

**Sai:** `docs/evaluation/last-run.md` e `last-run.json`, gerados pela run. Números reais desta run (commit `82f99e5`, árvore com alterações, regras 1.0.0):

```
Correspondência exacta (conjunto de tipos igual ao label): 1.000
Taxa de falsos positivos: 0.000 (0 de 18 pares previstos)
Controlos negativos com achados: 0 de 2
Exactidão da localização: 1.000 em 14 casos
Incidentes criados: 14 · replays concluídos: 12 · recusados (not_replayable): 2
Reproduzidos sobre incidentes: 0.857 (12 de 14)
```

Por tipo (excerto): `retrieval_miss` TP 3, FP 0, FN 0; `citation_unsupported` TP 4; `rate_limit` TP 2; `provider_timeout` TP 3. Todos com precisão e recall 1.000.

## Como funciona por dentro

- **Labels** (`src/failureforensics/evaluation/faults.py`): cada `Scenario` declara `expected_types`, `expected_primary`, `expected_span` e `expected_attrs`. O ficheiro JSON é gerado a partir deste código e o teste `test_labels_file_matches_scenarios_in_code` garante que os dois coincidem.
- **Categorias**: `standard`, `nested` (cadeia), `adversarial` (injecção no input), `redacted` (email no input), `incomplete` (span raiz removido) e `control` (sem falhas, controlo negativo).
- **Runner** (`src/failureforensics/evaluation/runner.py`): para cada cenário constrói o trace (correndo o alvo ou aplicando a mutação), importa-o pelo pipeline real com detecção e compara com o label. Usa SQLite temporário.
- **Métricas** (`compute_metrics`, mesmo ficheiro):
  - TP, FP e FN por tipo: `tp` se esperado e previsto; `fp` se só previsto; `fn` se só esperado.
  - Precisão = TP/(TP+FP); recall = TP/(TP+FN).
  - Taxa de falsos positivos = pares (caso, tipo) previstos e não esperados sobre todos os pares previstos.
  - Localização: o span do primeiro diagnóstico activo tem o nome e os atributos do label.
  - Reprodução: replays concluídos com o mesmo tipo, sobre o total de incidentes criados. Os replays recusados contam como não reproduzidos.
- **Tempos**: medidos com `time.perf_counter` entre a construção do payload e a detecção, sem replay. São tarefas controladas de laboratório, e o relatório diz isso.

## Porquê esta escolha

- **Labels escritos antes do cálculo.** Os labels são uma declaração do esperado, não uma saída do sistema. Isto evita que o teste confirme o próprio resultado.
- **Precisão e recall por tipo.** Um valor global esconde tipos que falham. A média de exactidão mistura casos fáceis com difíceis.
- **Controlos negativos.** Sem eles, um sistema que aponta falhas em tudo teria recall perfeito.
- **Localização separada da classificação.** Acertar o tipo e errar o span é um erro diferente: o investigador vai ao sítio errado.
- **Tempo como laboratório.** Um número de MTTR exige incidentes reais com tempo de resolução humano. Nada disso existe aqui.

## Alternativas

- **Dataset externo de falhas de LLM.** Melhor cobertura, mas nenhum dos existentes tem traces OTel no formato do nosso modelo; a adaptação seria outro projecto.
- **Métricas de ML (AUC, calibração).** As regras não produzem probabilidades; forçar isso seria fabricar números.
- **Avaliação em produção com feedback humano.** O endpoint de feedback já existe (`/incidents/{id}/feedback`) e alimentaria a taxa de falsos positivos, mas não há utilizadores reais para a medir.

## Como falha (e o que esta run não prova)

Esta run não encontrou diagnósticos incorrectos. Esse resultado **não é um sinal de precisão real**, por três razões que devem ser ditas antes dos números:

1. **Os cenários foram escritos junto com as regras.** As regras foram desenhadas olhando para os mesmos atributos que os alvos emitem. Um conjunto de cenários novo, escrito por outra pessoa, poderia falhar onde estas regras não falham.
2. **Os cenários marcados como "não visto" não estão totalmente separados.** São variantes criadas depois, mas usam os mesmos alvos e os mesmos atributos. A coluna "Não visto" no relatório deve ser lida com esta ressalva.
3. **Os alvos são deterministas.** Um LLM real produz respostas que variam; a `unsupported_claim` do mock é uma frase fixa que o verificador apanha sempre.

Limitações concretas que sabemos existir e que não são medidas por esta suite:

- **Cadeias com falhas independentes** (sem relação de tempo ou de árvore). A ordenação só tem uma regra temporal; não há caso no conjunto.
- **Falhas com o mesmo instante em traces reais.** No mock, o `ff.seq` desempata. Num trace real pode haver ambiguidade.
- **Atributos renomeados** pelo produtor. Os cenários usam as convenções do SDK; um produtor externo com outros nomes ficaria sem detecção, e esse caso não está medido.

Quando uma regra classificar mal um cenário, o caso deve entrar nesta secção com a causa, como exige a especificação `forensics-evaluation`. Nesta run não há casos desses.

Exemplo de como ler um resultado que parece correcto: o cenário `rag_empty_index_no_abstention` tem dois tipos esperados (`retrieval_miss` e `citation_unsupported`). A correspondência exacta conta-o como certo, mas a ordem importa: o primário é `retrieval_miss` porque o `retrieve` começa antes do `verify`. Se o label dissesse o contrário, a localização falharia mesmo com o conjunto de tipos certo.

## Perguntas de entrevista

**Qual a diferença entre precisão e recall, e qual importa mais aqui?**
Precisão mede quantas detecções estão certas; recall mede quantas falhas reais foram detectadas. Num diagnóstico, um falso positivo custa tempo do investigador e um falso negativo custa uma falha escondida. Por isso o relatório mostra ambos por tipo e a taxa de falsos positivos à parte.

**Porque é que os controlos negativos são importantes?**
Sem casos sem falha, o recall pode ser 1.0 com um sistema que aponta falhas em tudo. O controlo mede o custo dos alarmes em casos saudáveis.

**Porque é que não reportas MTTR?**
Porque MTTR mede tempo humano de resolução em incidentes reais. O que medimos é o tempo de importação e detecção numa máquina de laboratório, e o relatório diz isso.

**Como sabes que os labels não estão enviesados pelo código?**
Não se consegue provar por completo. Mitigo com labels como ficheiro versionado, com um teste que liga o ficheiro ao código, e com a secção de limitações. A protecção real é a suite de cenários escritos por outra pessoa, que ainda não existe.

**O que faria para ter uma avaliação honesta?**
Escrever cenários novos antes de tocar nas regras, de preferência por outra pessoa; separar um conjunto de teste que nunca é olhado durante o desenvolvimento; e medir falsos positivos com feedback real de investigadores.
