# 09 · Perguntas de entrevista

Perguntas com respostas curtas. Cada resposta aponta para código ou teste real. Onde o projecto não resolve o problema, a resposta diz isso.

## Observabilidade e OpenTelemetry

**1. Qual a diferença entre trace e span?**
Um trace é um pedido inteiro; um span é uma operação dentro dele, com início, fim, atributos e um pai (`parentSpanId`). Os spans formam uma árvore. Ver `01-opentelemetry-traces-spans.md`.

**2. Porque é que o OTLP/JSON usa hexadecimal para os ids e strings para os timestamps?**
Os ids são bytes e a especificação OTLP/JSON usa hex. Os timestamps são int64 em nanossegundos; em JSON um número perde precisão acima de 2^53, por isso vão como string. Ver `src/failureforensics/ingest/otlp.py`.

**3. Porque não usaste `opentelemetry-proto` para parsear?**
O mapeamento protobuf-JSON dos ids é base64, enquanto o OTLP/JSON usa hex. Um parse com o pacote obrigava a corrigir os ids antes. O parser próprio é defensivo e acumula erros (`parse_otlp`).

**4. O que é um span de duração zero e porque causou problemas?**
Um span cujo início e fim coincidem. No mock acontece muito, e vários spans podem começar no mesmo nanossegundo. Sem uma chave de ordenação estável, a ordem dependia do `span_id` aleatório. Corrigido com `ff.seq` e um teste de regressão.

**5. Como se propaga o contexto entre spans?**
Com `start_as_current_span`, que usa o contexto actual do processo. O SDK do projecto (`instrumentation/sdk.py`) usa um `TracerProvider` por execução, para não depender do global.

## Instrumentação

**6. Como garantes que o SDK e a redacção não divergem?**
A allowlist (`redaction/policy.py`) é a fonte de verdade. O SDK valida cada chave contra ela (`conventions.check_attribute`). Uma chave que não está na lista não chega a ser emitida.

**7. Porque é que os mini-alvos são mock?**
Para ter falhas com label conhecido e reprodutibilidade. Um LLM real não garante quando falha, e torna os testes caros e não deterministas.

**8. Qual o risco de um produtor renomear um atributo?**
A regra deixa de disparar sem erro. A mitigação é o mapeamento semântico e as convenções documentadas; não é uma solução completa, e está registado como limitação.

## Redacção e segurança

**9. Porque é que a redacção acontece antes da escrita?**
Um valor escrito fica em backups, réplicas e logs. Redigir só na leitura esconde o valor na UI, mas não o remove. Ver `03-redaccao.md`.

**10. O que é um validador de Luhn e porque o usamos?**
Uma soma de verificação para números de cartão. Sem o validador, qualquer sequência de 16 dígitos seria tratada como cartão. Ver `redaction/patterns.py`.

**11. Porque é que a allowlist é mais segura do que uma denylist?**
Uma denylist falha por omissão: um segredo com formato novo passa. A allowlist falha fechada: texto livre fica redigido até alguém o autorizar explicitamente.

**12. Porque é que o hash não serve para redigir segredos?**
Um valor previsível pode ser revertido por dicionário, e um hash permite correlacionar o mesmo segredo entre traces.

**13. Como sabes que a redacção não tem falsos negativos?**
Não se prova. Testam-se casos adversariais conhecidos, documenta-se a limitação (nomes próprios não são detectados) e recomenda-se revisão independente.

**14. Como garantes que um replay não tem efeitos colaterais?**
O input só é reproduzido se for sintético e íntegro; as tools mutáveis são stubs no sandbox; o número de efeitos é devolvido e tem de ser zero. A garantia depende da marcação correcta de `tool.mutable`.

## Regras e diagnóstico

**15. Quando é que uma regra é melhor do que ML?**
Quando há poucos dados, quando a decisão precisa de ser explicada e auditada, e quando um falso positivo tem de ser corrigido de imediato. Um diagnóstico de incidente cumpre as três.

**16. O que é um score de evidência e em que se distingue de uma probabilidade?**
É uma escala ordinal escolhida pelo autor da regra para comparar padrões. Não é calibrada. Por isso a UI não o mostra como percentagem.

**17. Como separas observação de hipótese?**
Com campos diferentes no diagnóstico: `observed_evidence` é gerado a partir dos atributos reais; `probable_hypothesis` é um texto fixo que começa por "Hipótese" (teste `test_every_hypothesis_is_marked_as_hypothesis`). Ver `05-observacao-vs-hipotese.md`.

**18. Porque é que o LLM não escreve o diagnóstico?**
Pode inventar evidência. No projecto, o resumo LLM só cita spans, e o validador descarta referências inexistentes (`summary/validator.py`).

**19. Como ordenas falhas aninhadas?**
Por início, fim, sequência de emissão e profundidade. A precedência de tipos só desempata. O primeiro é o candidato principal; os restantes ficam na lista. Ver `06-falhas-aninhadas.md`.

**20. Porque não usar a gravidade para escolher a causa?**
Gravidade mede impacto, não origem. Um timeout pode ser o sintoma mais grave e ter um 429 como origem.

## Incidentes, versões e replay

**21. Como guardas o histórico de um diagnóstico que muda?**
Cada alteração cria uma nova linha em `incident_versions` com a chave `(incident_id, version)`. As versões antigas não são alteradas. O feedback é uma alteração e cria uma versão (`queries.record_feedback`, teste `test_feedback_false_positive_creates_new_version_and_keeps_old`).

**22. O que acontece quando um investigador marca um falso positivo?**
O diagnóstico passa a `dismissed` numa nova versão; o incidente fica `dismissed` se todos os diagnósticos o forem; a contagem entra nas métricas de falsos positivos.

**23. Porque é que um replay recusa inputs redigidos?**
Porque reexecutar um texto com marcadores altera o caso. O resultado não confirmaria o diagnóstico.

**24. Porque é que o replay não cria novo incidente?**
Para não duplicar diagnósticos a partir de execuções provocadas pelo próprio investigador. O trace do replay fica ligado ao incidente por `ReplayRow`.

## Avaliação

**25. Qual a diferença entre precisão e recall, e qual importa mais?**
Precisão mede quantas detecções estão certas; recall mede quantas falhas reais foram detectadas. Num diagnóstico, um falso positivo custa tempo e um falso negativo esconde uma falha. Por isso o relatório mostra os dois por tipo.

**26. Porque são importantes os controlos negativos?**
Sem casos saudáveis, um sistema que aponta falhas em tudo teria recall máximo. Os controlos medem o custo dos alarmes.

**27. Porque é que não reportas MTTR?**
MTTR mede tempo humano de resolução em incidentes reais. O que o projecto mede é o tempo de importação e detecção num laboratório, e o relatório diz isso.

**28. Como sabes que os labels não estão enviesados pelo código?**
Não se consegue provar por completo. Os labels estão num ficheiro versionado, um teste liga o ficheiro ao código, e a limitação está escrita. O que falta é uma suite escrita por outra pessoa.

**29. O que faria para ter uma avaliação honesta?**
Escrever cenários novos antes de tocar nas regras, separar um conjunto de teste que não é olhado durante o desenvolvimento, e medir falsos positivos com feedback real.

## Engenharia

**30. Porque é que a importação é tudo-ou-nada?**
Para não deixar traces parciais na base de dados. Se o trace 2 de 3 for inválido, nem o 1 fica guardado (`import_payload`, teste `test_invalid_payload_persists_nothing`).

**31. Como lidas com dados inesperados sem rebentar?**
As regras usam `num()` e `flag()`, que devolvem `None` em vez de lançar erro. O parse não lança excepções para valores estranhos; acumula erros. Teste `test_rules_never_raise_on_unexpected_attribute_types`.

**32. Porque é que um erro de replay é um 409 e não um 500?**
Porque é uma recusa previsível (input não reproduzível), não uma falha do servidor. O 500 ficaria reservado a erros reais. Um caso que antes dava 500 (falhas inválidas gravadas) foi corrigido para 409.

**33. Porque é que a árvore de spans é construída pelo servidor?**
Para que a UI e o relatório usem o mesmo algoritmo. Ciclos e órfãos são tratados num só sítio (`model.build_trace`).

**34. O que é que o frontend não faz?**
Não calcula métricas nem alinha traces: mostra o que a API devolve. Assim, há uma só implementação para testar.

**35. Porque é que o token da UI está só em memória por omissão?**
Um token em `localStorage` fica disponível a qualquer script da página. Em memória, só dura enquanto a página estiver aberta. A opção de lembrar é explícita.

**36. Como garantes que um dado de um trace não é executado como HTML?**
React escapa o texto por omissão. O projecto não usa `dangerouslySetInnerHTML`.

**37. O que é que a revisão de segurança encontrou?**
Entre outros: uma falha de replay que dava 500 com faltas inválidas guardadas, e um parse de arrays OTLP sem limite de profundidade. Ambos corrigidos com teste. A tabela completa está em `docs/architecture.md`.

**38. O que deixaste de fora e porquê?**
Rate limiting, rotação de chaves, OIDC, provider LLM real e exportador HTTP no SDK. São caminhos naturais, mas não fazem parte do problema central.

**39. Como versionas as regras?**
Com `RULESET_VERSION`, gravado em cada versão do incidente. Um relatório sabe com que regras foi produzido. Alterar uma regra deve subir a versão.

**40. Porque é que as dependências estão fixas com `==`?**
Para que um build de amanhã seja o mesmo de hoje. As versões foram lidas do índice no momento da instalação.
