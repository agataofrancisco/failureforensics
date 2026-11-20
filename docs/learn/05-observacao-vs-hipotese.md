# 05 · Observação versus hipótese

## O problema

Um diagnóstico automático pode dizer "a falha foi X" com a mesma confiança com que mostra um facto medido. Quem o lê, sobretudo sob pressão num incidente, tende a agir sobre a frase e não sobre a evidência. Isto é o pior erro de um sistema de diagnóstico: transformar correlação em causalidade sem o dizer.

A solução é tornar a separação **estrutural**: cada diagnóstico tem campos diferentes para o que foi visto e para o que se supõe.

## O que entra e o que sai

**Entra:** um trace de gateway com `rate_limit` seguido de fallback e timeout, importado com `POST /traces/import` (ou pelo CLI).

**Sai:** dois diagnósticos guardados na versão 1 do incidente. Output real lido da base de dados (`IncidentVersionRow.diagnoses`):

```json
{"type": "rate_limit", "score": 0.95, "severity": "high", "is_primary": true,
 "span_ids": ["80e2ec7ac1e3391f"],
 "observed_evidence": ["generate.http.status_code = 429 no span 80e2ec7ac1e3391f"],
 "confidence_method": "http.status_code == 429",
 "replay_id": "replay:inc_55b22485f43c4a8a"}
```

```json
{"type": "provider_timeout", "score": 0.95, "severity": "high", "is_primary": false,
 "span_ids": ["1c4b83d1d7883585"],
 "observed_evidence": ["generate.error.type = timeout no span 1c4b83d1d7883585"],
 "confidence_method": "error.type == 'timeout'",
 "replay_id": "replay:inc_55b22485f43c4a8a"}
```

```json
{"type": "provider_timeout", "score": 0.95, "severity": "high", "is_primary": false,
 "span_ids": ["865e6054e2f2bfb7"],
 "observed_evidence": ["generate.error.type = timeout no span 865e6054e2f2bfb7"],
 "confidence_method": "error.type == 'timeout'",
 "replay_id": "replay:inc_a2d1bc80b0704794"}
```

Os campos do diagnóstico, na ordem em que o contrato os exige (`src/failureforensics/incidents/diagnosis.py:13`, `build_diagnoses`):

| Campo | Conteúdo | Tipo de afirmação |
|---|---|---|
| `observed_evidence` | Factos do trace, com o span de origem | Observação |
| `probable_hypothesis` | Explicação provável, começa sempre por "Hipótese" | Hipótese |
| `confidence_method` | A condição exacta que disparou a regra | Método |
| `recommended_check` | O que verificar a seguir | Acção |
| `replay_id` | Presente só se o input for sintético e íntegro | Referência |

## Como funciona por dentro

- **Observação é gerada, não escrita.** `observe()` (`src/failureforensics/rules/base.py:42`) constrói a frase a partir do atributo real: `<passo>.<atributo> = <valor> no span <id>`. O texto da observação nunca vem de um LLM e nunca interpreta o valor.
- **Hipótese é um texto fixo por regra**, escrito com o verbo "Hipótese" e com a frase "Não confirmado pelo trace" quando se justifica. Está no catálogo (`rules/catalog.py`), não é gerado.
- **Secções separadas na API.** O diagnóstico é um dicionário com chaves próprias. A UI da fase 3 mostra as duas em colunas diferentes.
- **Teste que trava a regressão.** `test_observation_and_hypothesis_are_separate_fields` (`tests/test_rules_golden.py`) exige que a observação contenha "no span" e que a hipótese comece por "Hipótese". `test_diagnosis_separates_observation_from_hypothesis` (`tests/test_incidents_detection.py`) verifica o contrato na base de dados.

## Porquê esta escolha

- **Ler um diagnóstico deve ser rápido e honesto.** Quem está no incidente precisa de saber em 10 segundos o que foi medido. Misturar medição e suposição obriga a ler tudo com cuidado.
- **Facilita a revisão.** Um investigador pode aceitar a observação e rejeitar a hipótese. O feedback de falso positivo da fase 3 actua sobre o diagnóstico, não sobre um texto livre.
- **Evita causalidade implícita.** A frase "o rate limit causou o timeout" não aparece em lado nenhum. O que existe é "o rate limit foi o primeiro achado na cadeia" (ver `06-falhas-aninhadas.md`).

## Alternativas

- **Um único campo de texto com a explicação.** Simples, mas impossível de auditar automaticamente e fácil de ler como facto.
- **LLM a redigir o diagnóstico.** Rejeitado para o diagnóstico: o LLM pode inventar evidência. Permitido só como resumo com referências validadas (`summary/validator.py:12`), que nunca cria diagnósticos.

## Como falha

- **Observação incompleta.** Se a regra não listar um atributo relevante, o investigador vê menos evidência. O golden de cada regra fixa a observação esperada, por isso uma mudança silenciosa parte o teste.
- **Hipótese errada mas plausível.** Este é o risco real. A mitigação é a secção "Limitações" da documentação e o feedback de falso positivo; não há mitigação técnica completa.
- **Valor com dados pessoais na observação.** A observação usa só atributos allowlisted e redigidos (ver `03-redaccao.md`), por isso não copia texto livre.

## Perguntas de entrevista

**Qual a diferença entre observação e hipótese num diagnóstico?**
A observação é o que foi medido no trace e pode ser verificado por qualquer pessoa com acesso aos spans. A hipótese é uma explicação que pode ser verdadeira ou não, e que precisa de um teste para ser confirmada. O sistema só consegue garantir a primeira.

**Porque é que o campo `confidence_method` existe?**
Porque um score sem método é uma afirmação sem prova. O método diz a condição exacta, e quem lê pode verificá-la sozinho no trace.

**Porque é que o LLM não escreve o diagnóstico?**
Porque o LLM pode inventar evidência, e um diagnóstico com evidência inventada é pior do que nenhum. O LLM só pode resumir o que já foi observado, e o resumo é rejeitado se citar um span que não existe.

**Como verificas que uma hipótese não foi apresentada como facto?**
Com o contrato estrutural (campos separados) e com um teste que exige o prefixo "Hipótese" em todas as hipóteses. Não há forma de verificar automaticamente se a hipótese está certa; isso é o papel da avaliação com labels.
