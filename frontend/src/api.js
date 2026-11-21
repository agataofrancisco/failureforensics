// Cliente HTTP mínimo. O token vem do utilizador (campo na UI); nunca é embutido no código.

export class ApiError extends Error {
  constructor(status, detail) {
    super(typeof detail === "string" ? detail : `HTTP ${status}`);
    this.status = status;
    this.detail = detail;
  }
}

export async function apiRequest(path, { token, method = "GET", body, asText = false } = {}) {
  const headers = { Accept: asText ? "text/markdown, application/json" : "application/json" };
  if (token) headers["X-API-Key"] = token;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch(path, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (asText) {
    if (!response.ok) throw new ApiError(response.status, await safeDetail(response));
    return response.text();
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(response.status, data?.detail?.message || data?.detail || null);
  }
  return data;
}

async function safeDetail(response) {
  try {
    const data = await response.json();
    return data?.detail ?? null;
  } catch {
    return null;
  }
}
