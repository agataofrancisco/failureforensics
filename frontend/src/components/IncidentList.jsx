import { useEffect, useState } from "react";
import { apiRequest } from "../api.js";
import Metrics from "./Metrics.jsx";

export const TYPES = [
  "retrieval_miss",
  "citation_unsupported",
  "provider_timeout",
  "rate_limit",
  "schema_validation_failure",
  "tool_permission_denied",
  "stale_memory",
  "prompt_injection_attempt",
  "model_output_regression",
  "budget_exceeded",
];

export function describeError(err) {
  if (err?.status === 401) return "API key em falta ou inválida.";
  if (err?.status === 403) return "O papel desta chave não permite esta acção.";
  return err?.message || "Erro inesperado.";
}

export default function IncidentList({ token, onOpen }) {
  const [filters, setFilters] = useState({ type: "", severity: "", service: "", since: "" });
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!token) return undefined;
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(filters)) {
      if (value) params.set(key, value);
    }
    let cancelled = false;
    apiRequest(`/incidents?${params.toString()}`, { token })
      .then((body) => {
        if (!cancelled) {
          setData(body);
          setError("");
        }
      })
      .catch((err) => {
        if (!cancelled) setError(describeError(err));
      });
    return () => {
      cancelled = true;
    };
  }, [filters, token]);

  function update(key, value) {
    setFilters((current) => ({ ...current, [key]: value }));
  }

  return (
    <section className="panel">
      <Metrics token={token} />
      <h2>Incidentes</h2>
      <form className="filters" onSubmit={(event) => event.preventDefault()}>
        <label>
          Tipo
          <select value={filters.type} onChange={(e) => update("type", e.target.value)}>
            <option value="">Todos</option>
            {TYPES.map((t) => (
              <option key={t} value={t}>{t}</option>
            ))}
          </select>
        </label>
        <label>
          Severidade
          <select value={filters.severity} onChange={(e) => update("severity", e.target.value)}>
            <option value="">Todas</option>
            <option value="high">alta</option>
            <option value="medium">média</option>
            <option value="low">baixa</option>
          </select>
        </label>
        <label>
          Serviço
          <input value={filters.service} placeholder="minirag" onChange={(e) => update("service", e.target.value)} />
        </label>
        <label>
          Desde
          <input type="date" value={filters.since} onChange={(e) => update("since", e.target.value)} />
        </label>
      </form>

      {error && <p className="notice" role="alert">{error}</p>}
      {!token && <p className="notice">Introduza uma API key para ver os incidentes.</p>}
      {data && data.items.length === 0 && <p className="muted">Sem incidentes com estes filtros.</p>}
      {data && data.items.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Tipo principal</th>
                <th scope="col">Severidade</th>
                <th scope="col">Serviço</th>
                <th scope="col">Estado</th>
                <th scope="col">Versão</th>
                <th scope="col">Criado</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((item) => (
                <tr key={item.id}>
                  <td>
                    <button type="button" className="link" onClick={() => onOpen(item.id)}>
                      {item.primary_type}
                    </button>
                  </td>
                  <td>
                    <span className={`sev sev-${item.severity}`}>{item.severity}</span>
                  </td>
                  <td>{item.service}</td>
                  <td>{item.status}</td>
                  <td>{item.current_version}</td>
                  <td>{new Date(item.created_at).toLocaleString("pt-PT")}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="muted">{data.total} incidente(s) no total.</p>
        </div>
      )}
    </section>
  );
}
