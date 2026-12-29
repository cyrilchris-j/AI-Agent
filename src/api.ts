export const API = (import.meta.env.VITE_API_URL || '').replace(/\/+$/, '');

async function fetchWithTimeout(input: string, init: RequestInit | undefined, timeoutMs: number): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(input, { ...init, signal: controller.signal });
  } catch (err: any) {
    if (err?.name === 'AbortError') {
      throw new Error('Request timed out waiting for backend/LLM response. Render free tier cold-starts can take ~25s; retry once.');
    }
    throw err;
  } finally {
    clearTimeout(timer);
  }
}

export async function getJson<T>(path: string): Promise<T> {
  const r = await fetchWithTimeout(`${API}${path}`, undefined, 20000);
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}`);
  return r.json();
}

export async function postJson<T>(
  path: string,
  body: any,
  extraHeaders?: Record<string, string>
): Promise<T> {
  const r = await fetchWithTimeout(
    `${API}${path}`,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(extraHeaders || {}),
      },
      body: JSON.stringify(body),
    },
    75000
  );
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
