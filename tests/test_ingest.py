"""Importação OTLP/JSON e formato simple: validação, incomplete_trace, tudo-ou-nada, 409, 413."""

import base64
import copy

import pytest
from conftest import auth
from fastapi.testclient import TestClient
from sqlalchemy import text

from failureforensics.db import make_engine
from failureforensics.ingest.importer import detect_format
from failureforensics.ingest.otlp import normalize_id, parse_otlp
from failureforensics.ingest.simple import parse_simple
from failureforensics.ingest.types import IngestError

TRACE_ID = "0af7651916cd43dd8448eb211c80319c"


def otlp_payload(spans: list[dict], service: str = "minirag") -> dict:
    return {
        "resourceSpans": [
            {
                "resource": {
                    "attributes": [{"key": "service.name", "value": {"stringValue": service}}]
                },
                "scopeSpans": [{"spans": spans}],
            }
        ]
    }


def otlp_span(
    span_id: str,
    parent: str | None,
    name: str,
    attrs: list[dict] | None = None,
    status: int = 1,
) -> dict:
    span = {
        "traceId": TRACE_ID,
        "spanId": span_id,
        "name": name,
        "kind": 1,
        "startTimeUnixNano": "1700000000000000000",
        "endTimeUnixNano": "1700000000005000000",
        "attributes": attrs or [],
        "status": {"code": status},
    }
    if parent:
        span["parentSpanId"] = parent
    return span


def test_otlp_hex_and_base64_ids_are_normalized() -> None:
    assert normalize_id("00F067AA0BA902B7", 8) == "00f067aa0ba902b7"
    raw = bytes.fromhex("00f067aa0ba902b7")
    assert normalize_id(base64.b64encode(raw).decode(), 8) == "00f067aa0ba902b7"
    assert normalize_id("zz", 8) is None
    assert normalize_id(None, 16) is None


def test_otlp_attribute_types_are_decoded() -> None:
    attrs = [
        {"key": "retrieved_count", "value": {"intValue": "3"}},
        {"key": "top_score", "value": {"doubleValue": 0.5}},
        {"key": "abstained", "value": {"boolValue": True}},
        {"key": "model", "value": {"stringValue": "mock-llm"}},
    ]
    traces = parse_otlp(otlp_payload([otlp_span("00f067aa0ba902b7", None, "retrieve", attrs)]))
    decoded = traces[0].spans[0].attributes
    assert decoded == {
        "retrieved_count": 3,
        "top_score": 0.5,
        "abstained": True,
        "model": "mock-llm",
    }


def test_otlp_malformed_span_rejects_whole_payload() -> None:
    bad = otlp_span("00f067aa0ba902b7", None, "x")
    bad["startTimeUnixNano"] = "not-a-number"
    with pytest.raises(IngestError) as exc:
        parse_otlp(otlp_payload([bad]))
    assert any("startTimeUnixNano" in e for e in exc.value.errors)


def test_otlp_duplicate_span_id_is_rejected() -> None:
    spans = [otlp_span("00f067aa0ba902b7", None, "a"), otlp_span("00f067aa0ba902b7", None, "b")]
    with pytest.raises(IngestError):
        parse_otlp(otlp_payload(spans))


def test_simple_format_parses_and_uses_service_attribute() -> None:
    payload = {
        "format": "simple",
        "traces": [
            {
                "trace_id": "t-1",
                "spans": [
                    {
                        "span_id": "s1",
                        "name": "retrieve",
                        "kind": "retrieve",
                        "start_ms": 0,
                        "end_ms": 12.5,
                        "attributes": {"retrieved_count": 0, "ff.service": "minirag"},
                    }
                ],
            }
        ],
    }
    traces = parse_simple(payload)
    assert traces[0].service == "minirag"
    assert traces[0].spans[0].end_ns == 12_500_000


def test_simple_format_rejects_unknown_fields() -> None:
    payload = {
        "format": "simple",
        "traces": [
            {
                "trace_id": "t",
                "extra": 1,
                "spans": [{"span_id": "s", "name": "x", "start_ms": 0, "end_ms": 1}],
            }
        ],
    }
    with pytest.raises(IngestError):
        parse_simple(payload)


def test_unknown_format_is_rejected() -> None:
    with pytest.raises(IngestError):
        detect_format({"hello": "world"})


def test_import_otlp_via_api_and_read_incomplete_flag(client: TestClient) -> None:
    spans = [
        otlp_span("1111111111111111", None, "request"),
        otlp_span("2222222222222222", "9999999999999999", "retrieve"),
    ]
    response = client.post("/traces/import", json=otlp_payload(spans), headers=auth("analyst"))
    assert response.status_code == 201
    body = response.json()["traces"][0]
    assert body["trace_id"] == TRACE_ID
    assert body["span_count"] == 2
    assert body["incomplete"] is True


def test_import_simple_via_api(client: TestClient) -> None:
    payload = {
        "format": "simple",
        "traces": [
            {
                "trace_id": "simple-1",
                "service": "svc",
                "spans": [
                    {
                        "span_id": "a",
                        "name": "generate",
                        "start_ms": 0,
                        "end_ms": 5,
                        "status": "error",
                        "attributes": {"error.type": "timeout"},
                    }
                ],
            }
        ],
    }
    response = client.post("/traces/import", json=payload, headers=auth("analyst"))
    assert response.status_code == 201
    assert response.json()["traces"][0]["incomplete"] is False


def test_invalid_payload_persists_nothing(client: TestClient) -> None:
    good = {
        "format": "simple",
        "traces": [
            {
                "trace_id": "keep-me",
                "spans": [{"span_id": "a", "name": "x", "start_ms": 0, "end_ms": 1}],
            }
        ],
    }
    bad = copy.deepcopy(good)
    bad["traces"].append(
        {"trace_id": "bad", "spans": [{"span_id": "b", "name": "", "start_ms": 5, "end_ms": 1}]}
    )
    response = client.post("/traces/import", json=bad, headers=auth("analyst"))
    assert response.status_code == 422
    engine = make_engine(client.app.state.settings.database_url)
    with engine.connect() as conn:
        count = conn.execute(
            text("SELECT COUNT(*) FROM traces WHERE trace_id='keep-me'")
        ).scalar_one()
    assert count == 0
    assert client.post("/traces/import", json=good, headers=auth("analyst")).status_code == 201


def test_duplicate_trace_returns_409(client: TestClient) -> None:
    payload = {
        "format": "simple",
        "traces": [
            {
                "trace_id": "dup",
                "spans": [{"span_id": "a", "name": "x", "start_ms": 0, "end_ms": 1}],
            }
        ],
    }
    assert client.post("/traces/import", json=payload, headers=auth("analyst")).status_code == 201
    assert client.post("/traces/import", json=payload, headers=auth("analyst")).status_code == 409


def test_oversized_body_returns_413(client: TestClient) -> None:
    client.app.state.settings.max_import_bytes = 2048
    body = b'{"x": "' + b"a" * 4000 + b'"}'
    response = client.post(
        "/traces/import",
        content=body,
        headers={**auth("analyst"), "Content-Type": "application/json"},
    )
    assert response.status_code == 413


def test_invalid_json_returns_422(client: TestClient) -> None:
    response = client.post(
        "/traces/import",
        content=b"{not json",
        headers={**auth("analyst"), "Content-Type": "application/json"},
    )
    assert response.status_code == 422


def test_secrets_never_reach_storage(client: TestClient, settings) -> None:
    payload = {
        "format": "simple",
        "traces": [
            {
                "trace_id": "sec-1",
                "spans": [
                    {
                        "span_id": "a",
                        "name": "request",
                        "start_ms": 0,
                        "end_ms": 1,
                        "attributes": {
                            "authorization": "Bearer FAKEFAKE12345678",
                            "replay_input": "fala com ana@example.com",
                        },
                    }
                ],
            }
        ],
    }
    assert client.post("/traces/import", json=payload, headers=auth("analyst")).status_code == 201
    engine = make_engine(settings.database_url)
    with engine.connect() as conn:
        stored = conn.execute(text("SELECT attributes FROM spans WHERE span_id='a'")).scalar_one()
    assert "FAKEFAKE12345678" not in stored
    assert "ana@example.com" not in stored
    assert "[REDACTED:secret]" in stored
