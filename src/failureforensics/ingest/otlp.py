"""Parser defensivo de OTLP/JSON (ExportTraceServiceRequest em JSON).

Convenções do OTLP/JSON usadas aqui:
- traceId e spanId são strings hexadecimais (não base64, ao contrário do mapping protobuf-JSON);
- int64 (timestamps) chegam como string decimal;
- atributos são listas de {key, value: {stringValue|intValue|boolValue|doubleValue|arrayValue}}.
Este módulo nunca lança excepções para valores inesperados: acumula erros e levanta IngestError.
"""

from __future__ import annotations

import base64
import binascii
import re
from collections.abc import Mapping
from typing import Any

from failureforensics.ingest.types import IngestError, ParsedSpan, ParsedTrace

_HEX_ONLY = re.compile(r"^[0-9a-fA-F]+$")
_DIGITS = re.compile(r"^\d{1,20}$")
_ZERO_IDS = {"0" * 32, "0" * 16}


def parse_otlp(payload: Mapping[str, Any]) -> list[ParsedTrace]:
    errors: list[str] = []
    resource_spans = payload.get("resourceSpans")
    if not isinstance(resource_spans, list):
        raise IngestError(["resourceSpans tem de ser uma lista"])

    grouped: dict[str, list[ParsedSpan]] = {}
    services: dict[str, str] = {}
    seen: dict[str, set[str]] = {}

    for r_index, resource in enumerate(resource_spans):
        if not isinstance(resource, Mapping):
            errors.append(f"resourceSpans[{r_index}]: esperado objecto")
            continue
        res_attrs = _attributes_to_dict(
            _get_mapping(resource, "resource").get("attributes"),
            f"resourceSpans[{r_index}].resource",
            errors,
        )
        service = _str_or_default(res_attrs.get("service.name"), "unknown")
        scope_list = resource.get("scopeSpans")
        if scope_list is None:
            scope_list = resource.get("instrumentationLibrarySpans", [])
        if not isinstance(scope_list, list):
            errors.append(f"resourceSpans[{r_index}].scopeSpans: esperada lista")
            continue
        for s_index, scope in enumerate(scope_list):
            spans = scope.get("spans", []) if isinstance(scope, Mapping) else None
            if not isinstance(spans, list):
                errors.append(
                    f"resourceSpans[{r_index}].scopeSpans[{s_index}].spans: esperada lista"
                )
                continue
            for p_index, raw in enumerate(spans):
                where = f"resourceSpans[{r_index}].scopeSpans[{s_index}].spans[{p_index}]"
                parsed = _parse_span(raw, where, errors)
                if parsed is None:
                    continue
                trace_id, span = parsed
                ids = seen.setdefault(trace_id, set())
                if span.span_id in ids:
                    errors.append(f"{where}: spanId duplicado no trace {trace_id}")
                    continue
                ids.add(span.span_id)
                grouped.setdefault(trace_id, []).append(span)
                services.setdefault(trace_id, service)

    if errors:
        raise IngestError(errors)
    return [
        ParsedTrace(trace_id=tid, service=services.get(tid, "unknown"), spans=tuple(spans))
        for tid, spans in grouped.items()
    ]


def _parse_span(raw: Any, where: str, errors: list[str]) -> tuple[str, ParsedSpan] | None:
    if not isinstance(raw, Mapping):
        errors.append(f"{where}: esperado objecto")
        return None
    local: list[str] = []
    trace_id = normalize_id(raw.get("traceId"), 16)
    span_id = normalize_id(raw.get("spanId"), 8)
    if trace_id is None:
        local.append("traceId inválido (32 hex ou base64 de 16 bytes)")
    if span_id is None:
        local.append("spanId inválido (16 hex ou base64 de 8 bytes)")
    parent_raw = raw.get("parentSpanId")
    parent_id = normalize_id(parent_raw, 8) if parent_raw not in (None, "") else None
    if parent_id in _ZERO_IDS:
        parent_id = None
    start_ns = _nano(raw.get("startTimeUnixNano"))
    end_ns = _nano(raw.get("endTimeUnixNano"))
    if start_ns is None or end_ns is None:
        local.append("startTimeUnixNano/endTimeUnixNano inválidos")
    elif end_ns < start_ns:
        local.append("endTimeUnixNano anterior a startTimeUnixNano")
    name = raw.get("name")
    if not isinstance(name, str) or not name:
        local.append("name em falta")
    status_raw = raw.get("status") if isinstance(raw.get("status"), Mapping) else {}
    status = _status_code(status_raw.get("code"))
    message = status_raw.get("message") if isinstance(status_raw.get("message"), str) else ""
    attrs = _attributes_to_dict(raw.get("attributes"), where, local)
    if local:
        errors.extend(f"{where}: {problem}" for problem in local)
        return None
    assert trace_id is not None and span_id is not None  # validado acima
    span = ParsedSpan(
        span_id=span_id,
        parent_id=parent_id,
        name=str(name),
        raw_kind=str(raw.get("kind", "")),
        status=status,
        status_message=message,
        start_ns=int(start_ns or 0),
        end_ns=int(end_ns or 0),
        attributes=attrs,
    )
    return trace_id, span


def normalize_id(value: Any, expected_bytes: int) -> str | None:
    """Converte um id para hex minúsculo com `expected_bytes` bytes (16 para trace, 8 para span).

    Aceita hex (2 * bytes caracteres) ou base64 que descodifique para o número certo de bytes.
    Qualquer outro valor devolve None.
    """
    if not isinstance(value, str) or not value:
        return None
    if len(value) == expected_bytes * 2 and _HEX_ONLY.match(value):
        return value.lower()
    try:
        raw = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        return None
    if len(raw) != expected_bytes:
        return None
    return raw.hex()


def _nano(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, str) and _DIGITS.match(value):
        return int(value)
    return None


def _status_code(value: Any) -> str:
    if value in (2, "2", "STATUS_CODE_ERROR", "ERROR"):
        return "error"
    if value in (1, "1", "STATUS_CODE_OK", "OK"):
        return "ok"
    return "unset"


def _get_mapping(container: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    value = container.get(key)
    return value if isinstance(value, Mapping) else {}


def _str_or_default(value: Any, default: str) -> str:
    return value if isinstance(value, str) and value else default


def _attributes_to_dict(value: Any, where: str, errors: list[str]) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, list):
        errors.append(f"{where}.attributes: esperada lista de {{key, value}}")
        return {}
    result: dict[str, Any] = {}
    for item in value:
        if not isinstance(item, Mapping) or not isinstance(item.get("key"), str):
            errors.append(f"{where}.attributes: entrada sem key válida")
            continue
        result[item["key"]] = _any_value(item.get("value"))
    return result


MAX_ARRAY_DEPTH = 4


def _any_value(value: Any, depth: int = 0) -> Any:
    if not isinstance(value, Mapping) or depth > MAX_ARRAY_DEPTH:
        return None
    if "stringValue" in value:
        return str(value["stringValue"])
    if "boolValue" in value:
        return bool(value["boolValue"])
    if "intValue" in value:
        try:
            return int(value["intValue"])
        except (TypeError, ValueError):
            return None
    if "doubleValue" in value:
        try:
            return float(value["doubleValue"])
        except (TypeError, ValueError):
            return None
    if isinstance(value.get("arrayValue"), Mapping):
        items = value["arrayValue"].get("values", [])
        if isinstance(items, list):
            return [_any_value(v, depth + 1) for v in items]
    return None
