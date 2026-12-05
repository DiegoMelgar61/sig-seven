import { describe, expect, it, vi } from 'vitest';
import { ApiClient, ApiError } from '../../src/core/api_client';
import { fakeFetch, page } from '../fixtures';

const BASE = 'http://visor.test';

describe('ApiClient', () => {
  it('resuelve rutas relativas sobre la base y agrega parámetros', async () => {
    const { impl, calls } = fakeFetch({ '/api/x/': { ok: true } });
    const client = new ApiClient({ baseUrl: BASE, fetchImpl: impl });
    await expect(client.getJson('/api/x/', { params: { zona: 'MOD', page_size: 1000 } })).resolves.toEqual({ ok: true });
    expect(calls).toEqual(['/api/x/?zona=MOD&page_size=1000']);
  });

  it('tipa los errores HTTP, de red y de JSON', async () => {
    const http = new ApiClient({ baseUrl: BASE, fetchImpl: fakeFetch({}).impl });
    await expect(http.getJson('/nada/')).rejects.toMatchObject({ kind: 'http', status: 404 });

    const down = new ApiClient({ baseUrl: BASE, fetchImpl: (() => Promise.reject(new TypeError('fail'))) as typeof fetch });
    await expect(down.getJson('/x/')).rejects.toMatchObject({ kind: 'network' });

    const html = new ApiClient({ baseUrl: BASE, fetchImpl: fakeFetch({ '/x/': () => new Response('<html>') }).impl });
    await expect(html.getJson('/x/')).rejects.toMatchObject({ kind: 'invalid-response' });
  });

  it('corta por timeout y distingue la cancelación del llamador', async () => {
    const hang = ((_: RequestInfo | URL, init?: RequestInit) =>
      new Promise((_, reject) => init?.signal?.addEventListener('abort', () => reject(new DOMException('', 'AbortError'))))) as typeof fetch;
    vi.useFakeTimers();
    const slow = new ApiClient({ baseUrl: BASE, fetchImpl: hang, timeoutMs: 100 });
    const timedOut = expect(slow.getJson('/x/')).rejects.toMatchObject({ kind: 'timeout' });
    await vi.advanceTimersByTimeAsync(150);
    await timedOut;
    vi.useRealTimers();

    const controller = new AbortController();
    const pending = slow.getJson('/x/', { signal: controller.signal });
    controller.abort();
    await expect(pending).rejects.toMatchObject({ kind: 'aborted' });
    await expect(slow.getJson('/x/', { signal: controller.signal })).rejects.toBeInstanceOf(ApiError);
  });

  it('recorre todas las páginas manteniéndose en el mismo origen y endpoint', async () => {
    // Django puede informar su propio host en `next`; se ignora y se usa la base del cliente
    const { impl, calls } = fakeFetch({
      '/api/e/?zona=MOD': page([1], 'http://127.0.0.1:8000/api/e/?page=2&zona=MOD'),
      '/api/e/?page=2&zona=MOD': page([2], 'http://127.0.0.1:8000/api/e/?page=3&zona=MOD'),
      '/api/e/?page=3&zona=MOD': page([3]),
    });
    const client = new ApiClient({ baseUrl: BASE, fetchImpl: impl });
    const pages = await client.getAllPages('/api/e/', { params: { zona: 'MOD' } });
    expect(pages).toHaveLength(3);
    expect(calls).toEqual(['/api/e/?zona=MOD', '/api/e/?page=2&zona=MOD', '/api/e/?page=3&zona=MOD']);
  });

  it('rechaza ciclos de paginación y enlaces a otro recurso', async () => {
    const loop = fakeFetch({ '/api/e/': page([1], '/api/e/') });
    await expect(new ApiClient({ baseUrl: BASE, fetchImpl: loop.impl }).getAllPages('/api/e/')).rejects.toMatchObject({
      kind: 'invalid-response',
    });
    const elsewhere = fakeFetch({ '/api/e/': page([1], 'https://otro.test/robar/?page=2') });
    await expect(new ApiClient({ baseUrl: BASE, fetchImpl: elsewhere.impl }).getAllPages('/api/e/')).rejects.toMatchObject({
      kind: 'invalid-response',
    });
    expect(elsewhere.calls).toEqual(['/api/e/']);
  });
});
