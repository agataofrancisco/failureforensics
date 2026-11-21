import { useState } from "react";
import Compare from "./components/Compare.jsx";
import IncidentDetail from "./components/IncidentDetail.jsx";
import IncidentList from "./components/IncidentList.jsx";

const TOKEN_KEY = "ff_api_key";

// O token fica em memória por omissão. Guardá-lo em sessionStorage é uma opção explícita do
// utilizador ("Lembrar nesta sessão") e falha em silêncio se o armazenamento não existir.
function readStoredToken() {
  try {
    return sessionStorage.getItem(TOKEN_KEY) || "";
  } catch {
    return "";
  }
}

export default function App() {
  const [token, setToken] = useState(readStoredToken);
  const [remember, setRemember] = useState(false);
  const [view, setView] = useState({ name: "list" });

  function updateToken(value) {
    setToken(value);
    try {
      if (remember) sessionStorage.setItem(TOKEN_KEY, value);
      else sessionStorage.removeItem(TOKEN_KEY);
    } catch {
      /* sem sessionStorage: continua só em memória */
    }
  }

  return (
    <div className="app">
      <header className="topbar">
        <strong className="brand">FailureForensics</strong>
        <nav aria-label="Principal">
          <button type="button" aria-current={view.name === "list"} onClick={() => setView({ name: "list" })}>
            Incidentes
          </button>
          <button type="button" aria-current={view.name === "compare"} onClick={() => setView({ name: "compare" })}>
            Comparar
          </button>
        </nav>
        <label className="token">
          <span>API key</span>
          <input
            type="password"
            value={token}
            placeholder="chave de papel"
            autoComplete="off"
            onChange={(event) => updateToken(event.target.value)}
          />
        </label>
        <label className="remember">
          <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
          <span>Lembrar nesta sessão</span>
        </label>
      </header>

      <main>
        {view.name === "list" && (
          <IncidentList token={token} onOpen={(id) => setView({ name: "detail", id })} />
        )}
        {view.name === "detail" && (
          <IncidentDetail
            key={view.id}
            token={token}
            incidentId={view.id}
            onBack={() => setView({ name: "list" })}
          />
        )}
        {view.name === "compare" && <Compare token={token} />}
      </main>
    </div>
  );
}
