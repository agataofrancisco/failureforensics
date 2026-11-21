import { useCallback, useEffect, useState } from "react";
import { ApiError, apiRequest } from "../api.js";
import { describeError } from "./IncidentList.jsx";
import SpanTree from "./SpanTree.jsx";

export default function IncidentDetail({ token, incidentId, onBack }) {
  const [detail, setDetail] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [replay, setReplay] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    if (!token) return;
    apiRequest(`/incidents/${encodeURIComponent(incidentId)}/detail`, { token })
      .then((body) => {
        setDetail(body);
        setError("");
      })
      .catch((err) => setError(describeError(err)));
  }, [incidentId, token]);

  useEffect(() => {
    load();
  }, [load]);

  async function sendFeedback(diagnosisId, verdict, comment) {
    setBusy(true);
    setNotice("");
    try {
      const result = await apiRequest(`/incidents/${encodeURIComponent(incidentId)}/feedback`, {
        token,
        method: "POST",
        body: { diagnosis_id: diagnosisId, verdict, comment },
      });
      setNotice(`Feedback registado: versão ${result.version} criada.`);
      load();
    } catch (err) {
      setNotice(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  async function runReplay() {
    setBusy(true);
    setReplay(null);
    try {
      const body = await apiRequest(`/incidents/${encodeURIComponent(incidentId)}/replay`, {
        token,
        method: "POST",
      });
      setReplay({ ok: true, body });
    } catch (err) {
      if (err instanceof ApiError && err.status === 409 && err.detail) {
        setReplay({ ok: false, body: { reason: String(err.detail) } });
      } else {
        setReplay({ ok: false, body: { reason: describeError(err) } });
      }
    } finally {
      setBusy(false);
      load();
    }
  }

  async function exportReport() {
    try {
      const markdown = await apiRequest(`/incidents/${encodeURIComponent(incidentId)}/report.md`, {
        token,
        asText: true,
      });
      const blob = new Blob([markdown], { type: "text/markdown;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `incidente-${incidentId}.md`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setNotice(describeError(err));
    }
  }

  if (!token) return <p className="notice">Introduza uma API key para ver este incidente.</p>;
  if (error) {
    return (
      <section className="panel">
        <button type="button" onClick={onBack}>Voltar</button>
        <p className="notice" role="alert">{error}</p>
      </section>
    );
  }
  if (!detail) return <p className="muted">A carregar…</p>;

  const incident = detail.incident;
  return (
    <section className="panel">
      <div className="row between">
        <button type="button" onClick={onBack}>← Lista</button>
        <div className="row">
          <button type="button" onClick={exportReport}>Exportar Markdown</button>
          <button type="button" onClick={runReplay} disabled={busy}>Reproduzir em sandbox</button>
        </div>
      </div>
      <h2>{incident.primary_type}</h2>
      <p className="muted">
        Incidente <code>{incident.id}</code> · trace <code>{incident.trace_id}</code> · versão {incident.current_version}
        {" · "}estado {incident.status}
      </p>
      {notice && <p className="notice" role="status">{notice}</p>}
      {replay && <ReplayResult result={replay} />}

      {incident.summary && (
        <div className="summary">
          <h3>Resumo gerado (validado)</h3>
          <p>{incident.summary}</p>
        </div>
      )}
      {incident.summary_status && incident.summary_status !== "ok" && (
        <p className="notice">Resumo descartado: {incident.summary_status}.</p>
      )}

      <h3>Achados</h3>
      {incident.diagnoses.map((d) => (
        <DiagnosisCard key={d.id} diagnosis={d} busy={busy} onFeedback={sendFeedback} />
      ))}

      <h3>Árvore de spans</h3>
      <p className="muted">Cada linha tem o início e a duração medidos no trace. Duração zero = instantâneo no mock.</p>
      <SpanTree nodes={detail.tree} />

      <h3>Versões</h3>
      <ul className="versions">
        {incident.versions.map((v) => (
          <li key={v.version}>
            v{v.version} · {v.reason} · regras {v.rules_version}
          </li>
        ))}
      </ul>

      {incident.replays.length > 0 && (
        <>
          <h3>Replays</h3>
          <ul className="versions">
            {incident.replays.map((r) => (
              <li key={r.id}>
                {r.id}: {r.status}{r.reproduced ? " · reproduzido" : ""} · {r.reason}
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

function DiagnosisCard({ diagnosis: d, busy, onFeedback }) {
  const [comment, setComment] = useState("");
  const dismissed = d.status === "dismissed";
  return (
    <article className={`diagnosis ${dismissed ? "dismissed" : ""}`}>
      <header className="row between">
        <strong>
          {d.type}
          {d.is_primary ? " · candidato principal" : ""}
        </strong>
        <span className={`sev sev-${d.severity}`}>{d.severity}</span>
      </header>
      <p className="muted">score de evidência {d.score} · estado {d.status}</p>

      <h4>Observado (factos do trace)</h4>
      <ul>
        {d.observed_evidence.map((item) => (
          <li key={item}><code>{item}</code></li>
        ))}
      </ul>

      <h4>Hipótese (não confirmada)</h4>
      <p>{d.probable_hypothesis}</p>

      <p><strong>Método:</strong> {d.confidence_method}</p>
      <p><strong>Check recomendado:</strong> {d.recommended_check}</p>
      <p>
        <strong>Spans:</strong>{" "}
        {d.span_ids.map((sid) => (
          <a key={sid} href={`#span-${sid}`}><code>{sid}</code></a>
        ))}
      </p>
      {d.replay_id && <p className="muted">Replay possível: <code>{d.replay_id}</code></p>}

      <div className="feedback">
        <input
          value={comment}
          maxLength={512}
          placeholder="Comentário (opcional)"
          onChange={(e) => setComment(e.target.value)}
        />
        <button type="button" disabled={busy || dismissed} onClick={() => onFeedback(d.id, "false_positive", comment)}>
          Marcar falso positivo
        </button>
        <button type="button" disabled={busy} onClick={() => onFeedback(d.id, "confirmed", comment)}>
          Confirmar
        </button>
      </div>
    </article>
  );
}

function ReplayResult({ result }) {
  const body = result.body;
  return (
    <div className={`replay ${result.ok ? "ok" : "refused"}`} role="status">
      {result.ok ? (
        <>
          <strong>Replay concluído.</strong>{" "}
          reproduzido: {body.reproduced ? "sim" : "não"} · efeitos externos: {body.external_effects} · tipos no replay:{" "}
          {body.replayed_types.length ? body.replayed_types.join(", ") : "nenhum"}
        </>
      ) : (
        <>
          <strong>Replay recusado.</strong> {body.reason}
        </>
      )}
    </div>
  );
}
