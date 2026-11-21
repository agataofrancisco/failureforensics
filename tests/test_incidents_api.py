"""API de incidentes: filtros, feedback com versões, replay em sandbox, relatório e comparação."""

import json
import os
import re
from pathlib import Path

from conftest import auth
from fastapi.testclient import TestClient

from targets import minigateway, minirag

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "golden"
SNAPSHOTS = ROOT / "tests" / "snapshots"


def golden(name: str) -> dict:
    return json.loads((GOLDEN / f"{name}.json").read_text(encoding="utf-8"))


def import_payload(client: TestClient, payload: dict) -> dict:
    response = client.post("/traces/import", json=payload, headers=auth("analyst"))
    assert response.status_code == 201, response.text
    return response.json()["traces"][0]


def import_run(client: TestClient, run_result) -> dict:
    return import_payload(client, run_result.trace)


def seed_standard_incidents(client: TestClient) -> dict[str, dict]:
    out = {}
    for name in ("R1_retrieval_miss", "R2_citation_unsupported", "R4_rate_limit"):
        out[name] = import_payload(client, golden(name))
    return out


def test_filter_by_type_and_severity(client: TestClient) -> None:
    seed_standard_incidents(client)
    by_type = client.get("/incidents?type=citation_unsupported", headers=auth("viewer")).json()
    assert by_type["total"] == 1
    assert by_type["items"][0]["primary_type"] == "citation_unsupported"
    high = client.get("/incidents?severity=high", headers=auth("viewer")).json()
    assert {item["primary_type"] for item in high["items"]} >= {"rate_limit"}
    assert all(item["severity"] == "high" for item in high["items"])


def test_filter_by_service_and_since(client: TestClient) -> None:
    seed_standard_incidents(client)
    minigw = client.get("/incidents?service=minigateway", headers=auth("viewer")).json()
    assert minigw["total"] == 1
    future = client.get("/incidents?since=2999-01-01T00:00:00", headers=auth("viewer")).json()
    assert future["total"] == 0
    past = client.get("/incidents?since=2000-01-01T00:00:00", headers=auth("viewer")).json()
    assert past["total"] == 3


def test_filter_validation_rejects_bad_severity(client: TestClient) -> None:
    response = client.get("/incidents?severity=critical", headers=auth("viewer"))
    assert response.status_code == 422


def test_feedback_false_positive_creates_new_version_and_keeps_old(client: TestClient) -> None:
    created = import_payload(client, golden("R1_retrieval_miss"))
    incident_id = created["incident_id"]
    detail = client.get(f"/incidents/{incident_id}", headers=auth("viewer")).json()
    diagnosis_id = detail["diagnoses"][0]["id"]

    response = client.post(
        f"/incidents/{incident_id}/feedback",
        json={
            "diagnosis_id": diagnosis_id,
            "verdict": "false_positive",
            "comment": "índice está correcto",
        },
        headers=auth("analyst", actor="ana"),
    )
    assert response.status_code == 201
    assert response.json()["version"] == 2

    current = client.get(f"/incidents/{incident_id}", headers=auth("viewer")).json()
    assert current["current_version"] == 2
    assert current["diagnoses"][0]["status"] == "dismissed"
    assert current["status"] == "dismissed"

    previous = client.get(f"/incidents/{incident_id}/versions/1", headers=auth("viewer")).json()
    assert previous["diagnoses"][0]["status"] == "active"
    assert previous["reason"] == "detecção inicial"

    metrics = client.get("/metrics", headers=auth("viewer")).json()
    assert metrics["feedback"]["false_positive"] == 1
    assert metrics["false_positive_rate"] == 1.0


def test_feedback_rejects_unknown_diagnosis_and_bad_verdict(client: TestClient) -> None:
    created = import_payload(client, golden("R1_retrieval_miss"))
    incident_id = created["incident_id"]
    unknown = client.post(
        f"/incidents/{incident_id}/feedback",
        json={"diagnosis_id": "nao-existe", "verdict": "confirmed"},
        headers=auth("analyst"),
    )
    assert unknown.status_code == 404
    bad_verdict = client.post(
        f"/incidents/{incident_id}/feedback",
        json={"diagnosis_id": "x", "verdict": "maybe"},
        headers=auth("analyst"),
    )
    assert bad_verdict.status_code == 422
    viewer = client.post(
        f"/incidents/{incident_id}/feedback",
        json={"diagnosis_id": "x", "verdict": "confirmed"},
        headers=auth("viewer"),
    )
    assert viewer.status_code == 403


def test_replay_reproduces_retrieval_miss_in_sandbox(client: TestClient) -> None:
    created = import_payload(client, golden("R1_retrieval_miss"))
    response = client.post(f"/incidents/{created['incident_id']}/replay", headers=auth("analyst"))
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "completed"
    assert body["reproduced"] is True
    assert body["external_effects"] == 0
    assert "retrieval_miss" in body["replayed_types"]
    assert body["replay_trace_id"]


def test_replay_of_mutable_tool_has_no_external_effects(client: TestClient) -> None:
    created = import_payload(client, golden("R10_budget_exceeded"))
    body = client.post(
        f"/incidents/{created['incident_id']}/replay", headers=auth("analyst")
    ).json()
    assert body["status"] == "completed"
    assert body["external_effects"] == 0


def test_redacted_input_is_refused_with_reason(client: TestClient) -> None:
    payload = golden("R4_rate_limit")
    payload["traces"][0]["trace_id"] = "g-r4-redacted-replay"
    payload["traces"][0]["spans"][0]["attributes"]["replay_input"] = "contacta ana@example.com"
    created = import_payload(client, payload)
    response = client.post(f"/incidents/{created['incident_id']}/replay", headers=auth("analyst"))
    assert response.status_code == 409
    body = response.json()
    assert body["status"] == "not_replayable"
    assert "redigido" in body["reason"]
    assert body["replay_trace_id"] is None


def test_replay_of_live_run_uses_synthetic_input(client: TestClient) -> None:
    run = minirag.app.run("Quantos dias de férias?", "empty_index,no_abstention")
    created = import_run(client, run)
    assert created["incident_id"] is not None
    body = client.post(
        f"/incidents/{created['incident_id']}/replay", headers=auth("analyst")
    ).json()
    assert body["status"] == "completed"
    assert body["reproduced"] is True


def test_report_contains_evidence_hypothesis_checks_and_span_links(client: TestClient) -> None:
    created = import_payload(client, golden("chain_rate_limit_fallback_timeout"))
    text = client.get(f"/incidents/{created['incident_id']}/report.md", headers=auth("viewer")).text
    assert "## Achados" in text
    assert "**Hipótese (não confirmada):**" in text
    assert "Check recomendado" in text
    assert "](#span-" in text


def test_report_snapshot_is_stable(client: TestClient) -> None:
    created = import_payload(client, golden("chain_rate_limit_fallback_timeout"))
    text = client.get(f"/incidents/{created['incident_id']}/report.md", headers=auth("viewer")).text
    normalized = re.sub(r"inc_[0-9a-f]{16}", "inc_SNAPSHOT", text)
    target = SNAPSHOTS / "incident_report_chain.md"
    if os.environ.get("UPDATE_SNAPSHOTS") == "1" or not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(normalized, encoding="utf-8")
    assert normalized == target.read_text(encoding="utf-8")


def test_compare_good_and_bad_runs_shows_differences(client: TestClient) -> None:
    good = import_run(client, minirag.app.run("Quantos dias de férias?"))
    bad = import_run(
        client, minirag.app.run("Quantos dias de férias?", "empty_index,no_abstention")
    )
    body = client.get(
        f"/incidents/compare?good={good['trace_id']}&bad={bad['trace_id']}", headers=auth("viewer")
    ).json()
    assert body["differences"] > 0
    ops = {row["op"] for row in body["rows"]}
    assert "equal" in ops
    equal_rows = [r for r in body["rows"] if r["op"] == "equal"]
    assert any("retrieved_count" in r["changed"] for r in equal_rows)


def test_compare_unknown_trace_returns_404(client: TestClient) -> None:
    response = client.get("/incidents/compare?good=a&bad=b", headers=auth("viewer"))
    assert response.status_code == 404


def test_detail_returns_tree_with_nested_children(client: TestClient) -> None:
    created = import_payload(client, golden("chain_rate_limit_fallback_timeout"))
    detail = client.get(
        f"/incidents/{created['incident_id']}/detail", headers=auth("viewer")
    ).json()
    roots = detail["tree"]
    assert len(roots) == 1
    assert roots[0]["name"] == "request"
    assert len(roots[0]["children"]) == 4
    assert len(detail["timeline"]) == 5


def test_metrics_reflect_replays(client: TestClient) -> None:
    created = import_payload(client, golden("R4_rate_limit"))
    client.post(f"/incidents/{created['incident_id']}/replay", headers=auth("analyst"))
    metrics = client.get("/metrics", headers=auth("viewer")).json()
    assert metrics["replays_completed"] >= 1
    assert metrics["reproduction_rate"] == 1.0
    assert metrics["incidents_by_primary_type"]["rate_limit"] >= 1


def test_unknown_incident_is_404(client: TestClient) -> None:
    assert client.get("/incidents/inc_missing", headers=auth("viewer")).status_code == 404
    assert client.post("/incidents/inc_missing/replay", headers=auth("analyst")).status_code == 404


def test_gateway_run_detail_is_consistent(client: TestClient) -> None:
    run = minigateway.app.run("pergunta curta", "rate_limit,timeout_fallback")
    created = import_run(client, run)
    detail = client.get(f"/incidents/{created['incident_id']}", headers=auth("viewer")).json()
    assert [d["type"] for d in detail["diagnoses"]] == ["rate_limit", "provider_timeout"]


def test_replay_with_invalid_stored_faults_is_refused_not_crashed(client: TestClient) -> None:
    payload = golden("R4_rate_limit")
    payload["traces"][0]["trace_id"] = "g-r4-bad-faults"
    payload["traces"][0]["spans"][0]["attributes"]["faults"] = "nao_existe"
    created = import_payload(client, payload)
    response = client.post(f"/incidents/{created['incident_id']}/replay", headers=auth("analyst"))
    assert response.status_code == 409
    assert response.json()["status"] == "not_replayable"


def test_deeply_nested_otlp_array_does_not_recurse_forever() -> None:
    from failureforensics.ingest.otlp import _any_value

    value: dict = {"stringValue": "x"}
    for _ in range(50):
        value = {"arrayValue": {"values": [value]}}
    assert _any_value(value) is not None
