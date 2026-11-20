# 01 · OpenTelemetry: traces, spans e OTLP/JSON

## O problema

Uma pergunta a um RAG passa por vários passos: indexação, retrieval, reranking, geração e verificação. Cada passo pode falhar ou demorar. Para perceber o que aconteceu é preciso saber **quais passos correram, em que ordem, dentro de que pedido e com que atributos**. Um log de texto não responde a isso de forma estruturada.

## O que entra e o que sai

**Entra:** a execução do mini RAG com a falha `empty_index,no_abstention` (retrieval sem resultados e geração que responde mesmo assim). Comando reproduzível:

```bash
python -m targets minirag "Quantos dias de férias?" --faults empty_index,no_abstention --out runtime/smoke/rag_bad.json
```

**Sai:** seis spans no mesmo trace. Output real (lido do ficheiro OTLP gerado):

```
spans (ordem de fim):
ingest      parent=be7799ba status=0 {'ff.kind': 'ingest', 'model': 'mock-embed'}
retrieve    parent=be7799ba status=0 {'ff.kind': 'retrieve', 'retrieved_count': '0', 'top_score': 0.0, 'threshold': 0.2, 'memory.stale_count': '0', 'doc_id': ''}
rerank      parent=be7799ba status=0 {'ff.kind': 'rerank', 'retrieved_count': '0'}
generate    parent=be7799ba status=0 {'ff.kind': 'generate', 'model': 'mock-llm', 'provider': 'mock-provider', 'abstained': False, 'eval.case_status': 'ok'}
verify      parent=be7799ba status=0 {'ff.kind': 'verify', 'citations': '1', 'unsupported_claims': '1', 'schema.valid': True}
request     parent=-        status=0 {'ff.kind': 'other', 'scenario': 'unnamed', 'faults': 'empty_index,no_abstention', 'replay_input': 'Quantos dias de férias?', 'replay_input.synthetic': True, ...}
```

Um span completo, tal como sai do ficheiro (OTLP/JSON, valores reais):

```json
{
  "traceId": "6d204fc033e524ca9079bb6d175ceb4c",
  "spanId": "5bed528f33bbfb14",
  "name": "retrieve",
  "kind": 1,
  "startTimeUnixNano": "1795184275786665300",
  "endTimeUnixNano": "1795184275786665300",
  "attributes": [
    {"key": "ff.kind", "value": {"stringValue": "retrieve"}},
    {"key": "retrieved_count", "value": {"intValue": "0"}},
    {"key": "top_score", "value": {"doubleValue": 0.0}},
    {"key": "memory.stale_count", "value": {"intValue": "0"}}
  ]
}
```

Notas sobre o output: todos os spans do mini-alvo têm duração quase nula porque o mock é instantâneo. Não há latências reais nestes dados e nenhum número de performance deve ser tirado daqui.

## Como funciona por dentro

- **Trace e span.** Um trace é identificado por um `traceId` de 16 bytes (32 hex). Cada span tem `spanId` de 8 bytes (16 hex) e um `parentSpanId` opcional. A árvore é construída pelos pais, não pela ordem de escrita.
- **Contexto.** O SDK usa `start_as_current_span` (`src/failureforensics/instrumentation/sdk.py`, método `Forensics.step`) para que spans abertos dentro de outro herdem o pai automaticamente.
- **Pipeline isolado.** `new_pipeline` (`src/failureforensics/instrumentation/recorder.py:107`) cria um `TracerProvider` próprio por execução, em vez de usar o global. Assim duas execuções no mesmo processo não se misturam, e os testes são deterministas.
- **OTLP/JSON.** `encode_span` (`recorder.py:71`) converte cada `ReadableSpan` para o formato do protocolo: ids em hex, timestamps como string (int64 em JSON), atributos como lista `{key, value}` com um tipo por valor (`stringValue`, `intValue`, `boolValue`, `doubleValue`).
- **Parse do lado do servidor.** `parse_otlp` (`src/failureforensics/ingest/otlp.py:25`) lê o mesmo formato. Não usamos o pacote `opentelemetry-proto` porque o mapeamento protobuf-JSON dos ids é base64, enquanto a especificação OTLP/JSON usa hex. `normalize_id` (`otlp.py:126`) aceita os dois para ser tolerante.

## Porquê esta escolha

- **OTLP é o formato padrão.** Qualquer SDK OTel, vendor ou collector consegue produzi-lo. Aceitar só um formato proprietário criaria uma integração por fornecedor.
- **Ids em hex no OTLP/JSON.** Está na especificação; o `normalize_id` aceita base64 só por tolerância a exportadores que não cumprem.
- **Formato simple à parte.** Para testes e para quem não tem OTel, `ingest/simple.py` aceita um JSON com `start_ms`/`end_ms`. É mais fácil de escrever à mão e é validado por Pydantic com `extra="forbid"`.

## Alternativas

- **Usar `opentelemetry-proto` para validar.** Daria validação de esquema "gratuita", mas obriga a corrigir os ids base64 antes de parsear. Ficou de fora; a validação é feita à mão com erros acumulados.
- **Guardar spans como JSON bruto.** Simples, mas as regras ficariam acopladas ao formato OTLP e à convenção de nomes de cada produtor.
- **Exportador HTTP directo do SDK.** Não implementado: sem Docker e sem collector local, o caminho testado é gravar ficheiro e importar via API ou CLI. Um exportador HTTP seria uma extensão simples do `TraceRecorder`.

## Como falha

- Ids inválidos, timestamps negativos ou `end` anterior a `start` rejeitam o pedido inteiro com 422 (`tests/test_ingest.py`, `test_otlp_malformed_span_rejects_whole_payload`).
- `spanId` duplicado no mesmo trace é rejeitado (`test_otlp_duplicate_span_id_is_rejected`).
- Spans cujo pai não existe são importados com `incomplete_trace` (ver `model.py:76`, `build_trace`, e `tests/test_model_and_semantic.py`).

## Perguntas de entrevista

**Qual a diferença entre trace e span?**
Um trace é o pedido inteiro; um span é uma operação dentro dele, com início, fim, atributos e um pai. Os spans formam uma árvore pelo `parentSpanId`.

**Porque é que o `traceId` tem 16 bytes e o `spanId` 8?**
É a definição do W3C Trace Context usada pelo OTel. Um trace precisa de um espaço de ids grande para não colidir entre sistemas; um span só precisa de ser único dentro do trace.

**Porque é que os timestamps vêm como string no OTLP/JSON?**
Porque são inteiros de 64 bits em nanossegundos e JSON não os representa com segurança (os números em JavaScript têm 53 bits de mantissa). A string evita perda de precisão.

**O que acontece se dois exportadores enviarem o mesmo span?**
O servidor rejeita duplicados dentro do mesmo pedido. Entre pedidos, um trace já importado devolve 409 (`test_duplicate_trace_returns_409`). Deduplicação parcial de spans novos não está implementada e está listada como limitação.
