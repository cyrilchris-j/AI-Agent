export const API = (import.meta.env.VITE_API_URL || '').replace(/\/+$/, '');

export async function getJson<T>(path: string): Promise<T> {
  const r = await fetch(`${API}${path}`);
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}`);
  return r.json();
}

export async function postJson<T>(
  path: string,
  body: any,
  extraHeaders?: Record<string, string>
): Promise<T> {
  const r = await fetch(`${API}${path}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(extraHeaders || {}),
    },
    body: JSON.stringify(body),
  });
  if (!r.ok) {
    let detail = `${r.status} ${r.statusText}`;
    try {
      const payload = await r.json();
      detail = payload.detail || detail;
    } catch {
      // ignore json parse failure
    }
    throw new Error(detail);
  }
  return r.json();
}
