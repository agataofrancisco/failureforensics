# Estudo de caso: FailureForensics

## Problema

Quando um RAG, um agente ou um gateway de LLM falha, a investigação é manual, span a span. O objectivo foi construir um sistema que importa traces, aponta falhas com regras auditáveis, separa o que foi observado do que se supõe, agrupa em incidentes e permite reproduzir o caso em segurança.

## O que foi construído

- Ingestão de OTLP/JSON e de um formato simple, com validação, rejeição tudo-ou-nada e redacção antes de qualquer escrita.
- SDK sobre OpenTelemetry com convenções validadas contra a allowlist de redacção.
- Três mini-alvos deterministas (RAG, agente, gateway) com 9 pontos de injecção de falha.
- Motor de regras com 10 tipos de falha, score de evidência e ordenação de falhas aninhadas.
- Incidentes versionados, feedback que cria nova versão, replay em sandbox, relatório Markdown e comparação boa vs má.
- API FastAPI com autenticação por papéis, UI Vite/React e suite de avaliação.

Testes: 129 testes `pytest` a passar na última execução completa, incluindo a suite de avaliação.

## Resultados medidos

Números da última run de avaliação (`docs/evaluation/last-run.md`, 16 cenários, mock, commit `82f99e5` com alterações em curso):

| Métrica | Valor | Nota |
|---|---|---|
| Correspondência exacta com o label | 1.000 | ver a limitação sobre enviesamento |
| Falsos positivos | 0 em 18 pares previstos | ver a limitação sobre enviesamento |
| Controlos negativos com achados | 0 de 2 | |
| Exactidão da localização | 1.000 em 14 casos | |
| Replays concluídos / recusados | 12 / 2 | os 2 recusados são input redigido e trace sem raiz |
| Reproduzidos sobre incidentes | 0.857 (12 de 14) | |
| Tempo mediano por caso | ~50 a 90 ms | **tarefa controlada de laboratório**; varia entre runs; não é MTTR |

Os números de tempo mudam de run para run e não devem ser citados como desempenho. Os números de precisão são **verdadeiros para esta suite e enviesados por ela**: as regras e os cenários foram escritos juntos.

## O que estes números não provam

1. Que as regras generalizam para traces de produção ou para LLMs reais.
2. Que a redacção apanha todos os segredos. A cobertura é de formatos conhecidos.
3. Que o diagnóstico reduz o tempo de investigação. Não há utilizadores nem medição humana.
4. Que a taxa de falsos positivos é baixa em produção. Só há feedback sintético.

## Erros e correcções durante o desenvolvimento

Registados porque são mais informativos do que um percurso limpo:

- **Chave de ordenação instável.** Spans com o mesmo instante ficavam ordenados pelo id aleatório. A cadeia causal e a comparação saíam arbitrárias. Corrigido com `ff.seq`.
- **Inserção antes do pai.** O SQLAlchemy inseria spans antes do trace, sem relação declarada. Corrigido com um flush intermédio.
- **Label duplicado.** O relatório de replay repetia "Hipótese:" ao lado da etiqueta. Corrigido na renderização.
- **Documentação com saída inventada.** Um doc de aprendizagem tinha uma saída escrita de memória que não batia com a execução real. Corrigido e agora todos os blocos de saída vêm de execuções.
- **Robustez do replay.** Um trace com falhas inválidas gravadas provocava 500. Corrigido: recusa com motivo.

## Limitações

- Mini-alvos mock: sem latência real, sem LLM real, sem falhas de rede.
- Suite de avaliação pequena (16 cenários) e não separada das regras.
- Redacção sem detecção de nomes próprios.
- Sem exportador HTTP no SDK; a integração com collector e Phoenix é só a configuração opcional.
- Sem rate limiting, sem rotação de chaves e com autenticação demo.

## Pendências (não concluídas)

- **Docker não testado.** `Dockerfile`, `docker-compose.yml` e o collector ficaram sem build nem arranque. As tags de imagem do compose estão por fixar.
- **UI não verificada no browser.** O frontend compila (`npm run build`), mas o fluxo completo (lista, detalhe, feedback, replay) não foi exercido num browser com dados. A tarefa 3.4 continua por marcar.
- **Revisão de segurança independente.** A revisão feita foi do próprio autor; a tarefa 5.4 pede revisão independente. O resultado da revisão feita está em `docs/architecture.md`.
- **Integrações** com GroundVault, AgentStation e ModelMesh: fora do âmbito desta change, listadas como seguimento no `tasks.md`.
- **Resumo com LLM real**: não implementado; só o mock com validação.

## Próximos passos

1. Escrever um conjunto de cenários novos por outra pessoa, antes de tocar nas regras, e medir de novo.
2. Verificar a UI no browser com a API e dados de avaliação.
3. Construir e arrancar a imagem Docker com a versão fixada do collector e do Phoenix.
4. Ligar pelo menos um sistema real instrumentado para testar convenções de atributos que não escrevemos.
