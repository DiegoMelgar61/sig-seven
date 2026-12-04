// Transporte HTTP único del cliente Web (R05): URL base, timeout, cancelación, errores tipados y paginación.

export type ApiErrorKind = 'http' | 'network' | 'timeout' | 'invalid-response' | 'aborted';

export class ApiError extends Error {
  constructor(
    readonly kind: ApiErrorKind,
    message: string,
    readonly status?: number,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

export interface ApiClientOptions {
  // Vacío = mismo origen que la página
  baseUrl?: string;
  timeoutMs?: number;
  fetchImpl?: typeof fetch;
}

export interface RequestOptions {
  params?: Record<string, string | number>;
  signal?: AbortSignal;
}

// Tope de páginas por recorrido: corta ciclos o respuestas que nunca terminan
export const MAX_PAGES = 50;

export class ApiClient {
  private readonly base: string;
  private readonly timeoutMs: number;
  private readonly fetchImpl: typeof fetch;

  constructor(options: ApiClientOptions = {}) {
    this.base = options.baseUrl?.trim() || globalThis.location?.origin || 'http://localhost';
    this.timeoutMs = options.timeoutMs ?? 15000;
    this.fetchImpl = options.fetchImpl ?? globalThis.fetch.bind(globalThis);
  }

  url(path: string, params: Record<string, string | number> = {}): URL {
    const url = new URL(path, this.base);
    for (const [key, value] of Object.entries(params)) url.searchParams.set(key, String(value));
    return url;
  }

  async getJson(path: string, options: RequestOptions = {}): Promise<unknown> {
    return this.request(this.url(path, options.params), options.signal);
  }

  // Sigue `next` sin salir del endpoint pedido: se descarta el host que informe el servidor y se usa la base propia
  async getAllPages(path: string, options: RequestOptions = {}): Promise<unknown[]> {
    const first = this.url(path, options.params);
    const pages: unknown[] = [];
    const seen = new Set<string>();
    let url: URL | null = first;
    while (url) {
      if (seen.has(url.search) || pages.length >= MAX_PAGES) {
        throw new ApiError('invalid-response', 'La paginación no termina.');
      }
      seen.add(url.search);
      const page = await this.request(url, options.signal);
      pages.push(page);
      url = this.nextPage(page, first);
    }
    return pages;
  }

  private nextPage(page: unknown, first: URL): URL | null {
    if (typeof page !== 'object' || page === null || !('next' in page)) return null;
    const next = (page as { next: unknown }).next;
    if (next === null || next === undefined) return null;
    if (typeof next !== 'string') throw new ApiError('invalid-response', 'Enlace de página inválido.');
    let parsed: URL;
    try {
      parsed = new URL(next, this.base);
    } catch {
      throw new ApiError('invalid-response', 'Enlace de página inválido.');
    }
    if (parsed.pathname !== first.pathname) {
      throw new ApiError('invalid-response', 'El enlace de página apunta a otro recurso.');
    }
    return new URL(`${first.pathname}${parsed.search}`, this.base);
  }

  private async request(url: URL, outer?: AbortSignal): Promise<unknown> {
    if (outer?.aborted) throw new ApiError('aborted', 'Solicitud cancelada.');
    const controller = new AbortController();
    let timedOut = false;
    const timer = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, this.timeoutMs);
    const forward = () => controller.abort();
    outer?.addEventListener('abort', forward, { once: true });
    try {
      let response: Response;
      try {
        response = await this.fetchImpl(url.toString(), {
          headers: { Accept: 'application/json' },
          signal: controller.signal,
        });
      } catch {
        if (outer?.aborted) throw new ApiError('aborted', 'Solicitud cancelada.');
        if (timedOut) throw new ApiError('timeout', 'El servidor tardó demasiado en responder.');
        throw new ApiError('network', 'No se pudo conectar con el servidor.');
      }
      if (!response.ok) throw new ApiError('http', `El servidor respondió ${response.status}.`, response.status);
      try {
        return await response.json();
      } catch {
        if (outer?.aborted) throw new ApiError('aborted', 'Solicitud cancelada.');
        throw new ApiError('invalid-response', 'La respuesta no es JSON válido.');
      }
    } finally {
      clearTimeout(timer);
      outer?.removeEventListener('abort', forward);
    }
  }
}
