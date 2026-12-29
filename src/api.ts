// All callers pass paths beginning with /api, including download links.
export const API = (import.meta.env.VITE_API_URL || '').trim().replace(/\/+$/, '').replace(/\/api$/, '');

const TRANSIENT = new Set([408, 502, 503, 504]);
const RETRY_DELAY_MS = 1500;

class ApiError extends Error {
  constructor(message: string, readonly retryable = false) {
    super(message);
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const isRead = !init;
  // Allow for a sleeping backend plus the investigation budget. A dropped POST
  // may already have created an incident or recorded a human decision.
  const timeoutMs = isRead ? 45000 : 135000;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(API + path, { ...init, signal: controller.signal });
    if (!response.ok) {
      let message = `HTTP ${response.status} ${response.statusText}`.trim();
      if (!TRANSIENT.has(response.status)) {
        const payload = await response.json().catch(() => null);
        if (typeof payload?.detail === 'string') message = payload.detail;
      }
      throw new ApiError(message, TRANSIENT.has(response.status));
    }
    // Keep the deadline active while the response body is downloading.
    return await response.json();
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (controller.signal.aborted || (err instanceof Error && err.name === 'AbortError')) {
      throw new ApiError(isRead
        ? 'The API did not respond in time. Check backend availability and retry.'
        : 'The request timed out. Check incident history and approval status before submitting again.', true);
    }
    if (err instanceof SyntaxError) {
      throw new ApiError('Expected JSON from the API. Check VITE_API_URL and the /api route.');
    }
    const guidance = API
      ? 'Check the backend, VITE_API_URL and CORS_ORIGINS.'
      : 'Start the local backend or check the /api proxy.';
    throw new ApiError(`Could not reach the API. ${guidance}${isRead ? '' : ' Check incident history before resubmitting.'}`, true);
  } finally {
    clearTimeout(timer);
  }
}

export async function getJson<T>(path: string): Promise<T> {
  try {
    return await requestJson<T>(path);
  } catch (error) {
    if (!(error instanceof ApiError && error.retryable)) throw error;
    await new Promise(resolve => setTimeout(resolve, RETRY_DELAY_MS));
    return requestJson<T>(path);
  }
}

export function postJson<T>(path: string, body: unknown, extraHeaders?: Record<string, string>): Promise<T> {
  return requestJson<T>(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...extraHeaders },
    body: JSON.stringify(body),
  });
}
