import { afterEach, expect, it, vi } from 'vitest';
import { getJson, postJson } from './api';

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

it('retries a timed-out read once and then returns the incident list', async () => {
  vi.useFakeTimers();
  const fetchMock = vi.fn()
    .mockImplementationOnce((_url, init) => new Promise((_resolve, reject) => {
      init.signal.addEventListener('abort', () => reject(new DOMException('timeout', 'AbortError')));
    }))
    .mockResolvedValueOnce(Response.json([]));
  vi.stubGlobal('fetch', fetchMock);
  const request = getJson('/api/incidents');
  await vi.advanceTimersByTimeAsync(47000);
  await expect(request).resolves.toEqual([]);
  expect(fetchMock).toHaveBeenCalledTimes(2);
});

it('limits retries on a persistent gateway failure', async () => {
  vi.useFakeTimers();
  const fetchMock = vi.fn(async () => new Response('', { status: 503 }));
  vi.stubGlobal('fetch', fetchMock);
  const check = expect(getJson('/api/scenarios')).rejects.toThrow('HTTP 503');
  await vi.runAllTimersAsync();
  await check;
  expect(fetchMock).toHaveBeenCalledTimes(2);
});

it('identifies a frontend HTML fallback without retrying it', async () => {
  const fetchMock = vi.fn(async () => new Response('<html>'));
  vi.stubGlobal('fetch', fetchMock);
  await expect(getJson('/api/incidents')).rejects.toThrow('VITE_API_URL');
  expect(fetchMock).toHaveBeenCalledTimes(1);
});

it.each(['/api/investigations', '/api/incidents/demo/approval'])('never replays a failed POST to %s', async path => {
  const fetchMock = vi.fn(async () => new Response('', { status: 504 }));
  vi.stubGlobal('fetch', fetchMock);
  await expect(postJson(path, {})).rejects.toThrow('HTTP 504');
  expect(fetchMock).toHaveBeenCalledTimes(1);
});
