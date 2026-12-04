// Estado del visor: zonas disponibles, predio activo y carga por predio sin mezclar respuestas tardías.
import { computed, ref, shallowRef } from 'vue';
import { ApiError } from '../../../core/api_client';
import type { CampusApi } from '../data/campus_api';
import { summarize, type CampusCatalog } from '../domain/catalog';
import { buildCategoryIndex } from '../domain/classification';
import type { Category, Sede, Zone } from '../domain/models';

export type BootState = 'loading' | 'ready' | 'error';
export type LoadProblem = 'network' | 'server' | 'geometry';

export interface LoadFailure {
  code: string;
  name: string;
  problem: LoadProblem;
}

// Predio elegido en la URL (?campus=MOD), sin vue-router
export interface UrlState {
  read(): string | null;
  write(code: string): void;
}

export interface UrlParam extends UrlState {
  remove(): void;
}

// Un parámetro de la URL; se actualiza con replaceState, sin recargar la página
export function browserUrlState(param = 'campus'): UrlParam {
  const update = (change: (params: URLSearchParams) => void) => {
    const url = new URL(window.location.href);
    change(url.searchParams);
    window.history.replaceState(window.history.state, '', url);
  };
  return {
    read: () => new URLSearchParams(window.location.search).get(param)?.trim().toUpperCase() || null,
    write: (code) => update((p) => p.set(param, code)),
    remove: () => update((p) => p.delete(param)),
  };
}

export function useCampusCatalog(api: CampusApi, url: UrlState) {
  const boot = ref<BootState>('loading');
  const zones = shallowRef<Zone[]>([]);
  const sedes = shallowRef<Sede[]>([]);
  // Jerarquía de categorías: se pide una vez; sin ella todo cae en el grupo OTROS y el mapa sigue funcionando
  const categories = shallowRef<Category[]>([]);
  const index = computed(() => buildCategoryIndex(categories.value));
  // Último predio cargado correctamente: no se reemplaza hasta que llega uno completo
  const active = shallowRef<CampusCatalog | null>(null);
  const pending = ref<string | null>(null);
  const failure = ref<LoadFailure | null>(null);
  const unknownCode = ref<string | null>(null);
  const summary = computed(() => (active.value ? summarize(active.value) : null));
  const selectedCode = computed(() => pending.value ?? active.value?.zone.code ?? '');

  let token = 0;
  let controller: AbortController | null = null;

  // force: vuelve a pedir el predio activo (cambios guardados en el mantenimiento)
  async function select(code: string, force = false): Promise<void> {
    const zone = zones.value.find((z) => z.code === code);
    if (!zone) return;
    if (!force && code === active.value?.zone.code && !pending.value && !failure.value) return;
    controller?.abort();
    const current = new AbortController();
    controller = current;
    const id = ++token;
    unknownCode.value = null;
    failure.value = null;
    if (!zone.geometry) {
      pending.value = null;
      failure.value = { code, name: zone.name, problem: 'geometry' };
      return;
    }
    pending.value = code;
    try {
      const catalog = await api.catalog(zone, current.signal);
      if (id !== token) return;
      if (catalog.rejected > 0) {
        console.warn(`[campus] ${catalog.rejected} registros de ${code} descartados por formato inválido`);
      }
      active.value = catalog;
      url.write(code);
    } catch (error) {
      if (id !== token || (error instanceof ApiError && error.kind === 'aborted')) return;
      const problem = error instanceof ApiError && error.kind === 'http' ? 'server' : 'network';
      failure.value = { code, name: zone.name, problem };
    } finally {
      if (id === token) pending.value = null;
    }
  }

  async function start(): Promise<void> {
    boot.value = 'loading';
    try {
      const [parsed, groups, themes] = await Promise.all([
        api.zones(),
        api.sedes().catch(() => []),
        api.categories().catch(() => {
          console.warn('[campus] no se pudieron cargar las categorías; se agrupan como «Otras categorías»');
          return [];
        }),
      ]);
      if (parsed.rejected > 0) console.warn(`[campus] ${parsed.rejected} zonas descartadas por formato inválido`);
      zones.value = parsed.items;
      sedes.value = groups;
      categories.value = themes;
      boot.value = 'ready';
    } catch {
      boot.value = 'error';
      return;
    }
    const requested = url.read();
    if (requested && zones.value.some((z) => z.code === requested)) await select(requested);
    else if (requested) unknownCode.value = requested;
    else if (zones.value.length === 1) await select(zones.value[0]!.code);
  }

  function retry(): Promise<void> {
    if (boot.value === 'error') return start();
    return failure.value ? select(failure.value.code) : Promise.resolve();
  }

  // Recarga el predio activo; mientras llega se sigue mostrando el catálogo anterior
  function refresh(): Promise<void> {
    return active.value ? select(active.value.zone.code, true) : Promise.resolve();
  }

  function dispose(): void {
    controller?.abort();
    token += 1;
  }

  return { boot, zones, sedes, index, active, pending, failure, unknownCode, summary, selectedCode, start, select, refresh, retry, dispose };
}

export type CampusCatalogState = ReturnType<typeof useCampusCatalog>;
