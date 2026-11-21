# Decisões

Cada decisão indica o contexto, a escolha, as alternativas rejeitadas e o custo aceite. As decisões estão alinhadas com `openspec/changes/bootstrap-failureforensics/design.md` (D1 a D8).

## D1 · Modelo interno de span em vez de OTLP cru
**Escolha:** `Span` e `TraceView` próprios, criados na ingestão. **Porquê:** as regras ficam independentes do produtor. **Custo:** um passo de normalização a manter.

## D2 · Redacção em pipeline antes de escrever
**Escolha:** padrões com validadores (Luhn, IBAN mod 97, dígito de controlo do NIF) e allowlist de atributos, aplicados na importação e na exportação do SDK. **Alternativas:** redigir só na UI (rejeitado: os dados já estavam guardados); detector de PII com modelo (adiado: dependência pesada e probabilística). **Custo:** nomes próprios não são detectados.

## D3 · Regras puras com score de evidência, sem ML
**Escolha:** dez funções `TraceView -> list[Finding]`, versionadas por `RULESET_VERSION`. **Porquê:** explicabilidade e ausência de dados rotulados. **Alternativas:** classificador supervisionado (fica para depois de haver dados); LLM como classificador (rejeitado: pode inventar evidência). **Custo:** os limiares são escolhas de projecto, não calibração.

## D4 · Falhas aninhadas: tempo primeiro, precedência só para empates
**Escolha:** ordenação por início, fim, `ff.seq` e profundidade; a tabela de precedência só desempata. **Porquê:** a única ordem verificável no trace é a temporal; uma tabela de tipos como critério principal diria causa sem prova. **Descoberta:** spans de duração zero no mock começam no mesmo instante; o desempate por `span_id` dava ordens arbitrárias. Corrigido com `ff.seq` (ordem de fim no processo) e um teste de regressão.

## D5 · Resumo por LLM opcional, só com mock
**Escolha:** `FF_SUMMARY_MODE=mock` gera um resumo que cita spans; o validador descarta referências inexistentes (`invalid_reference`). **Porquê:** cumprir o requisito sem depender de um provider. **Custo:** o LLM real não está implementado.

## D6 · Replay: recusar em vez de adivinhar
**Escolha:** só input sintético e íntegro; tools mutáveis são stubs; `external_effects` devolvido. **Alternativas:** reexecutar input redigido (rejeitado); provider real (adiado, exigiria flag e tecto de custo). **Custo:** o sandbox depende da marcação `tool.mutable`.

## D7 · UI Vite + React com servidor como fonte de verdade
**Escolha:** o frontend não calcula métricas nem alinha traces; mostra o que a API devolve. **Porquê:** uma única implementação das regras de alinhamento e de métricas, testada no backend. **Custo:** a UI depende da API para qualquer cálculo.

## D8 · Documentação pedagógica em pt-PT, com saídas reais
**Escolha:** cada doc de `docs/learn/` cola saídas capturadas ao correr o código. Quando uma saída não batia com o texto (por exemplo, a ordem da cadeia causal), o texto foi corrigido. **Custo:** os docs precisam de ser regenerados se o output mudar.

## D9 · Avaliação com labels escritos antes do cálculo
**Escolha:** `datasets/faults/labels.json` gerado a partir de uma declaração no código e verificado por teste. **Porquê:** o teste não pode confirmar o próprio resultado. **Custo:** os cenários e as regras foram escritos juntos, o que enviesa os resultados; a limitação está em `docs/learn/08`.

## D10 · Autenticação demo por API key com papéis
**Escolha:** três chaves por variável de ambiente, comparação em tempo constante. **Alternativas:** OAuth/OIDC (fora de âmbito). **Custo:** sem rotação nem expiração.

## D11 · Mini-alvos mock e deterministas
**Escolha:** lógica pura, sem rede nem aleatoriedade; só os timestamps dos spans vêm do relógio. **Porquê:** labels exactos e reprodutibilidade. **Custo:** as métricas não dizem nada sobre LLMs reais.

## D12 · Um SDK sobre OpenTelemetry sem estado global
**Escolha:** `new_pipeline` cria um `TracerProvider` por execução. **Porquê:** testes isolados e sem contaminação entre execuções. **Custo:** não há integração automática com o SDK global de uma aplicação real.

## Dependências fixas
Versões exactas em `pyproject.toml` (FastAPI 0.165.0, Pydantic 2.14.4, SQLAlchemy 2.1.9, OpenTelemetry SDK 1.45.2, pytest 9.2.0, Ruff 0.17.6) e em `frontend/package.json` (React 19.3.1, Vite 8.3.8, @vitejs/plugin-react 6.3.0). As versões foram lidas do PyPI e do npm no momento da instalação.
