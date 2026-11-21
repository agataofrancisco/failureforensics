import { useState } from "react";
import { apiRequest } from "../api.js";
import { describeError } from "./IncidentList.jsx";

// Comparação lado a lado de uma execução boa e de uma má. O alinhamento é feito pelo servidor.
export default function Compare({ token }) {
  const [good, setGood] = useState("");
  const [bad, setBad] = useState("");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    setError("");
    setResult(null);
    try {
      const params = new URLSearchParams({ good: good.trim(), bad: bad.trim() });
      setResult(await apiRequest(`/incidents/compare?${params.toString()}`, { token }));
    } catch (err) {
      setError(describeError(err));
    }
  }

  return (
    <section className="panel">
      <h2>Comparar execução boa e má</h2>
      <form className="filters" onSubmit={submit}>
        <label>
          Trace bom
          <input value={good} onChange={(e) => setGood(e.target.value)} required maxLength={128} />
        </label>
        <label>
          Trace mau
          <input value={bad} onChange={(e) => setBad(e.target.value)} required maxLength={128} />
        </label>
        <button type="submit" disabled={!token}>Comparar</button>
      </form>
      {!token && <p className="notice">Introduza uma API key para comparar traces.</p>}
      {error && <p className="notice" role="alert">{error}</p>}
      {result && (
        <>
          <p className="muted">{result.differences} diferença(s) em {result.rows.length} linha(s) alinhadas.</p>
          <div className="table-wrap">
            <table className="compare">
              <thead>
                <tr>
                  <th scope="col">Bom</th>
                  <th scope="col">Alinhamento</th>
                  <th scope="col">Mau</th>
                  <th scope="col">Atributos diferentes</th>
                </tr>
              </thead>
              <tbody>
                {result.rows.map((row, index) => (
                  <tr key={index} className={`op-${row.op}`}>
                    <td>{row.good ? <SpanCell span={row.good} /> : "—"}</td>
                    <td>{row.op}</td>
                    <td>{row.bad ? <SpanCell span={row.bad} /> : "—"}</td>
                    <td>{row.changed.length ? row.changed.join(", ") : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}

function SpanCell({ span }) {
  return (
    <span>
      <span className="kind">{span.kind}</span> {span.name} <span className="muted">({span.status})</span>
    </span>
  );
}
