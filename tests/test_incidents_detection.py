"""Incidentes criados na importação: diagnósticos, cadeia causal, replay_id e resumo validado."""

import json
from pathlib import Path

from conftest import auth
from sqlalchemy import select

from failureforensics.db import make_engine, make_session_factory
from failureforensics.incidents.service import open_incident
from failureforensics.ingest.importer import normalize
from failureforensics.ingest.simple import parse_simple
from failureforensics.models import IncidentRow, IncidentVersionRow
from failureforensics.semantic import load_semantic_map
from failureforensics.store.repository import save_trace
from failureforensics.summary.validator import validate_summary

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "golden"


def golden_payload(name: str) -> dict:
    return json.loads((GOLDEN / f"{name}.json").read_text(encoding="utf-8"))


def session_for(settings):
    engine = make_engine(settings.database_url)
    return make_session_factory(engine)()


def test_chain_import_creates_incident_with_ordered_diagnoses(client, settings) -> None:
    response = client.post(
        "/traces/import",
        json=golden_payload("chain_rate_limit_fallback_timeout"),
        headers=auth("analyst"),
    )
    assert response.status_code == 201
    trace = response.json()["traces"][0]
    assert trace["primary_type"] == "rate_limit"
    assert trace["incident_id"].startswith("inc_")

    session = session_for(settings)
    version = session.scalars(
        select(IncidentVersionRow).where(IncidentVersionRow.incident_id == trace["incident_id"])
    ).one()
    types = [d["type"] for d in version.diagnoses]
    assert types == ["rate_limit", "provider_timeout"]
    assert version.diagnoses[0]["is_primary"] is True
    assert version.diagnoses[1]["is_primary"] is False
    assert version.rules_version == "1.0.0"
    # A cadeia causal inclui os achados e os passos de encaminhamento (route, fallback).
    assert version.chain == ["route", "call1", "fb", "call2"]


def test_diagnosis_separates_observation_from_hypothesis(client, settings) -> None:
    client.post("/traces/import", json=golden_payload("R1_retrieval_miss"), headers=auth("analyst"))
    session = session_for(settings)
    row = session.scalars(select(IncidentRow)).one()
    version = session.scalars(
        select(IncidentVersionRow).where(IncidentVersionRow.incident_id == row.id)
    ).one()
    (diagnosis,) = version.diagnoses
    assert diagnosis["observed_evidence"] == [
        "retrieve.retrieved_count = 0 no span ret",
        "retrieve.top_score = 0.0 no span ret",
        "generate.abstained = False no span gen",
    ]
    assert diagnosis["probable_hypothesis"].startswith("Hipótese")
    assert diagnosis["confidence_method"]
    assert diagnosis["recommended_check"]
    assert diagnosis["replay_id"] == f"replay:{row.id}"


def test_redacted_replay_input_has_no_replay_id(client, settings) -> None:
    payload = golden_payload("R4_rate_limit")
    payload["traces"][0]["trace_id"] = "g-r4-redacted"
    payload["traces"][0]["spans"][0]["attributes"]["replay_input"] = "contacta ana@example.com"
    assert client.post("/traces/import", json=payload, headers=auth("analyst")).status_code == 201
    session = session_for(settings)
    row = session.scalars(select(IncidentRow).where(IncidentRow.trace_id == "g-r4-redacted")).one()
    version = session.scalars(
        select(IncidentVersionRow).where(IncidentVersionRow.incident_id == row.id)
    ).one()
    assert version.diagnoses[0]["replay_id"] is None


def test_clean_trace_creates_no_incident(client, settings) -> None:
    response = client.post(
        "/traces/import", json=golden_payload("control_clean_rag"), headers=auth("analyst")
    )
    assert response.json()["traces"][0]["incident_id"] is None
    session = session_for(settings)
    assert session.scalars(select(IncidentRow)).all() == []


def test_summary_is_off_by_default(client, settings) -> None:
    client.post(
        "/traces/import", json=golden_payload("R3_provider_timeout"), headers=auth("analyst")
    )
    session = session_for(settings)
    row = session.scalars(select(IncidentRow)).one()
    assert row.summary is None
    assert row.summary_status is None


def test_mock_summary_cites_only_existing_spans(client, settings) -> None:
    settings.summary_mode = "mock"
    client.post(
        "/traces/import", json=golden_payload("R2_citation_unsupported"), headers=auth("analyst")
    )
    session = session_for(settings)
    row = session.scalars(select(IncidentRow)).one()
    assert row.summary_status == "ok"
    assert "[span:ver]" in row.summary


def test_fabricated_span_reference_is_rejected(settings) -> None:
    parsed = parse_simple(golden_payload("R2_citation_unsupported"))[0]
    view = normalize(parsed, load_semantic_map(settings.semantic_map_path))

    def fabricating(view_arg, findings):
        return "Afirmação sustentada em [span:span-inexistente]."

    session = session_for(settings)
    save_trace(session, view, "test")
    incident_id = open_incident(session, view, summary_mode="mock", summarizer=fabricating)
    session.commit()
    row = session.get(IncidentRow, incident_id)
    assert row.summary_status == "invalid_reference"
    assert row.summary is None


def test_validator_accepts_known_refs_and_rejects_unknown() -> None:
    assert validate_summary("ok [span:a1]", {"a1"}) == ("ok [span:a1]", "ok")
    assert validate_summary("ko [span:zz]", {"a1"}) == (None, "invalid_reference")
