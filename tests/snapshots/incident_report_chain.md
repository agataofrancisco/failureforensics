# Incidente inc_SNAPSHOT

- Trace: `g-chain`
- Serviço: `minigateway`
- Versão: 1
- Estado: open

## Achados

### rate_limit (candidato principal)

- Severidade: high · score de evidência 0.95
- Estado: active

**Observado (factos do trace):**
- generate.http.status_code = 429 no span call1

**Hipótese (não confirmada):** o provider aplicou limite de pedidos (quota ou pico de tráfego).

- Método: http.status_code == 429
- Check recomendado: Verificar quotas do provider, a política de retry com backoff e a concorrência do cliente.
- Spans: [call1](#span-call1)
- Replay disponível: `replay:inc_SNAPSHOT`

### provider_timeout

- Severidade: high · score de evidência 0.95
- Estado: active

**Observado (factos do trace):**
- generate.error.type = timeout no span call2

**Hipótese (não confirmada):** o provider não respondeu dentro do limite; pode haver degradação do provider ou um timeout configurado baixo. Não confirmado pelo trace.

- Método: error.type == 'timeout'
- Check recomendado: Ver o timeout configurado e o estado do provider; testar o mesmo pedido com fallback.
- Spans: [call2](#span-call2)
- Replay disponível: `replay:inc_SNAPSHOT`

## Timeline de spans

| Início (ms) | Duração (ms) | Passo | Nome | Estado | Span |
|---:|---:|---|---|---|---|
| 0.0 | 100.0 | other | request | unset | <a id="span-root"></a>root |
| 5.0 | 1.0 | route | route | unset | <a id="span-route"></a>route |
| 10.0 | 10.0 | generate | provider.call | error | <a id="span-call1"></a>call1 |
| 21.0 | 1.0 | fallback | fallback | unset | <a id="span-fb"></a>fb |
| 23.0 | 37.0 | generate | provider.call | error | <a id="span-call2"></a>call2 |

## Limitações

- Os diagnósticos são regras sobre atributos; não provam causalidade.
- A redacção cobre formatos conhecidos (segredos, email, telefone, IBAN, cartão, NIF); não detecta nomes próprios.
- Tempos medidos em mock são de laboratório, não de produção.
