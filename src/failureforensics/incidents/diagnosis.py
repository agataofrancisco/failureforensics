"""Converte achados em diagnósticos guardáveis: observação separada de hipótese."""

from __future__ import annotations

from typing import Any

from failureforensics.model import TraceView
from failureforensics.rules.base import RULESET_VERSION, Finding, severity_for

ROUTING_KINDS = ("route", "fallback")


def build_diagnoses(
    findings: list[Finding], incident_id: str, replayable: bool
) -> list[dict[str, Any]]:
    diagnoses: list[dict[str, Any]] = []
    for index, finding in enumerate(findings):
        diagnoses.append(
            {
                "id": f"{finding.rule_id}:{finding.span.span_id}",
                "rule_id": finding.rule_id,
                "rules_version": RULESET_VERSION,
                "type": finding.type,
                "score": round(finding.score, 3),
                "severity": severity_for(finding.score),
                "span_ids": [finding.span.span_id, *finding.related_span_ids],
                "observed_evidence": list(finding.observed),
                "probable_hypothesis": finding.hypothesis,
                "confidence_method": finding.method,
                "recommended_check": finding.check,
                "is_primary": index == 0,
                "status": "active",
                "replay_id": f"replay:{incident_id}" if replayable else None,
            }
        )
    return diagnoses


def causal_chain(view: TraceView, findings: list[Finding]) -> list[str]:
    """Spans relevantes por ordem temporal: achados e passos de encaminhamento (route/fallback)."""
    wanted = {f.span.span_id for f in findings}
    chain = [s for s in view.spans if s.span_id in wanted or s.kind in ROUTING_KINDS]
    return [
        s.span_id for s in sorted(chain, key=lambda s: (s.start_ns, s.end_ns, s.depth, s.span_id))
    ]
