# 03 · Redacção antes de guardar

## O problema

Traces de IA carregam segredos e dados pessoais em sítios inesperados: um cabeçalho `Authorization` numa chamada HTTP, uma chave de API num atributo de configuração, o email de um cliente no prompt. Quando o trace é guardado, esses valores ficam em backups, logs de queries e réplicas. Remover depois é difícil, por isso a redacção tem de acontecer **antes** da escrita.

## O que entra e o que sai

**Entra:** um span com valores sensíveis, importado como formato simple.

```json
{"format": "simple", "traces": [{"trace_id": "dogfood-sec", "service": "minirag",
  "spans": [{"span_id": "r1", "name": "request", "start_ms": 0, "end_ms": 3,
    "attributes": {"authorization": "Bearer FAKEFAKE12345678", "replay_input": "contacta ana@example.com"}}]}]}
```

**Sai:** a resposta real do servidor ao importar este payload (`curl ... /traces/import`):

```json
{"imported_by":"analyst","traces":[{"trace_id":"dogfood-sec","span_count":1,"incomplete":false,"redactions":2,"incident_id":null,"primary_type":null}]}
```

E o valor guardado na base de dados (teste `test_secrets_never_reach_storage`): o cabeçalho passa a `[REDACTED:secret]` e o email dentro do `replay_input` a `[REDACTED:email]`. O número `redactions: 2` conta as substituições feitas.

Exemplos reais de `scrub_text` (`src/failureforensics/redaction/patterns.py:88`):

```
'Bearer sk-FAKE0123456789abcdef'        -> '[REDACTED:secret]'
'ana.teste@example.com'                  -> '[REDACTED:email]'
'PT50 0002 0123 1234 5678 9015 4'        -> '[REDACTED:iban]'     (mod 97 válido)
'4111 1111 1111 1111'                    -> '[REDACTED:card]'     (Luhn válido)
'nif 123456789'                          -> 'nif [REDACTED:nif]' (dígito de controlo válido)
```

E a política por atributo (`redact_attributes`, `src/failureforensics/redaction/policy.py:78`):

```
{'http.request.header.authorization': '[REDACTED:secret]',
 'user.prompt': '[REDACTED:not_allowlisted]',
 'retrieved_count': 0}
```

## Como funciona por dentro

Há duas camadas.

1. **Padrões com validadores** (`patterns.py`). Cada regra é uma regex e, quando aplicável, um validador matemático. Um número de 16 dígitos só vira `[REDACTED:card]` se passar Luhn; um IBAN só se o mod 97 der 1; um NIF só se o dígito de controlo bater. Isto reduz falsos positivos: um número de telemetria qualquer não é tratado como cartão.
2. **Política por chave** (`policy.py`).
   - Chave com nome de segredo (`password`, `token`, `authorization`, `cookie`, ...) recebe sempre `[REDACTED:secret]`, mesmo que o valor pareça inocente (`SECRET_KEY_RE`, `policy.py:20`).
   - Escalares (`bool`, `int`, `float`) passam sem alteração; são números de telemetria e não contêm texto.
   - Strings só são guardadas se a chave estiver na allowlist (`is_allowlisted`, `policy.py:68`). Caso contrário ficam `[REDACTED:not_allowlisted]`. É a barreira para texto livre (prompts, respostas) em atributos novos.
   - Qualquer string guardada passa por `scrub_text` e é truncada a 512 caracteres.

A ordem no pipeline está em `src/failureforensics/ingest/importer.py:50` (`normalize`): atributos, nomes, mensagens de estado e o tipo de span são redigidos antes de se construir o `Span`. O `save_trace` só recebe o modelo já redigido.

No lado do SDK, `TraceRecorder.to_otlp` e `encode_span` (`src/failureforensics/instrumentation/recorder.py:71`) aplicam a mesma política antes de escrever o ficheiro. Por isso um trace gerado localmente também não contém email em claro, mesmo antes de ser importado. Há um teste explícito: `test_recorder_redacts_before_writing_to_disk`.

## Porquê esta escolha

- **Allowlist em vez de denylist de texto.** Não conseguimos listar todos os segredos possíveis, mas conseguimos listar as chaves que o projecto usa. Um atributo novo com texto livre fica redigido por defeito, o que é o comportamento seguro.
- **Validadores.** Sem eles, qualquer sequência de 9 dígitos vira NIF e qualquer sequência de 16 dígitos vira cartão. Os validadores transformam uma regex barulhenta numa detecção com critério.
- **Redacção em duas camadas.** O SDK redige para o ficheiro local e o servidor redige na importação. Um trace de outra origem não fica sem protecção.

## Alternativas

- **Microsoft Presidio ou um detector de PII com modelo.** Mais cobertura de nomes e moradas, mas introduz uma dependência pesada e probabilística. Fica como alternativa para uma fase posterior; não foi feito.
- **Redigir só na leitura (UI).** Rejeitado: os dados já estavam guardados.
- **Hash em vez de marcador.** Um hash deixa correlacionar valores entre traces e pode ser revertido por dicionário, por isso foi rejeitado para segredos.

## Como falha

Limitações conhecidas e documentadas, para não as esconder:

- **Nomes próprios e moradas não são detectados.** Só email, telefone (formatos PT e internacional), IBAN, cartão, NIF e segredos com prefixo conhecido.
- **Um segredo sem formato reconhecível e sem chave sensível passa** se a chave não estiver na allowlist (nesse caso é redigido por `not_allowlisted`) ou se estiver numa chave allowlisted sem padrão conhecido. Esta é a limitação principal.
- **Um NIF são 9 dígitos com validador.** Uma sequência de 9 dígitos que passe o controlo é tratada como NIF, mesmo que seja outra coisa.
- **Truncagem a 512 caracteres** pode cortar um padrão a meio e deixá-lo sem ser detectado. A redacção acontece antes da truncagem, pelo que o padrão completo é tratado primeiro, mas um segredo muito longo pode ficar com o início visível.

Os testes com casos adversariais estão em `tests/test_redaction.py`: segredos em chaves, valores aninhados, texto não allowlisted, validadores que rejeitam números parecidos.

## Perguntas de entrevista

**Porque é que redigir antes de guardar é mais importante do que redigir na apresentação?**
Porque a base de dados é cópia de muitos sítios: backups, réplicas, logs de queries, exports. Um valor escrito fica exposto a todos eles. Redigir na UI só esconde o valor onde o utilizador olha.

**O que é um validador de Luhn e porque o usamos?**
É a soma de verificação dos números de cartão: dobra-se um dígito em cada dois, subtrai-se 9 quando passa de 9, e a soma tem de dar múltiplo de 10. Serve para distinguir um cartão de qualquer outra sequência de 16 dígitos.

**Porque é que a allowlist é mais segura do que uma lista de padrões proibidos?**
A denylist falha por omissão: um segredo com formato novo passa. A allowlist falha fechada: um atributo novo com texto fica redigido até alguém decidir explicitamente que é seguro.

**Porque é que o hash não serve para redigir segredos?**
Porque um hash de um valor previsível (um email, um cartão) pode ser revertido por dicionário, e porque permite correlacionar o mesmo segredo em vários traces.

**Como testas que a redacção não tem falsos negativos?**
Não se prova a ausência. Testa-se um conjunto de casos adversariais conhecidos, documenta-se a limitação e faz-se revisão independente (ver a secção de segurança da fase 5 no `tasks.md`).
