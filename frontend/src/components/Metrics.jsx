import { useEffect, useState } from "react";
import { apiRequest } from "../api.js";

// Métricas calculadas pelo servidor a partir de contagens reais. Nada é estimado aqui.
export default function Metrics({ token }) {
  const [metrics, setMetrics] = useState(null);

  useEffect(() => {
    if (!token) return undefined;
    let cancelled = false;
    apiRequest("/metrics", { token })
      .then((body) => {
        if (!cancelled) setMetrics(body);
      })
      .catch(() => {
        if (!cancelled) setMetrics(null);
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  if (!metrics) return null;
  const rate = (value) => (value === null || value === undefined ? "sem dados" : value);
  const cards = [
    ["Traces", metrics.traces_total],
    ["Incidentes", metrics.incidents_total],
    ["Falsos positivos (taxa)", rate(metrics.false_positive_rate)],
    ["Reprodução (replays)", rate(metrics.reproduction_rate)],
  ];
  return (
    <div className="cards" aria-label="Métricas">
      {cards.map(([label, value]) => (
        <div className="card" key={label}>
          <span className="card-label">{label}</span>
          <span className="card-value">{String(value)}</span>
        </div>
      ))}
    </div>
  );
}
