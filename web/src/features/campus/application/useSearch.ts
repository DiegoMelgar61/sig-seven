// Buscador: por defecto, el campus activo; con «Buscar en todos los campus», también los demás predios.
// Los catálogos ajenos se descargan una sola vez (no por tecla), de a uno, y se guardan en memoria.
import { computed, ref, shallowRef, watch, type Ref } from 'vue';
import { ApiError } from '../../../core/api_client';
import type { CampusApi } from '../data/campus_api';
import type { CampusCatalog } from '../domain/catalog';
import type { CategoryIndex } from '../domain/classification';
import type { SpatialElement, Zone } from '../domain/models';
import { normalizeText, searchElements } from '../domain/search';

export interface SearchResult {
  zone: string;
  zoneName: string;
  element: SpatialElement;
  score: number;
}

export const MAX_RESULTS = 20;

interface SearchDeps {
  api: Pick<CampusApi, 'catalog'>;
  zones: Readonly<Ref<Zone[]>>;
  active: Readonly<Ref<CampusCatalog | null>>;
  index: Readonly<Ref<CategoryIndex>>;
}

export function useSearch({ api, zones, active, index }: SearchDeps) {
  const query = ref('');
  const allCampuses = ref(false);
  const cache = shallowRef<Record<string, CampusCatalog>>({});
  const loading = ref(false);
  const failedZones = ref<string[]>([]);
  let controller: AbortController | null = null;

  // El catálogo activo también alimenta la caché
  watch(active, (catalog) => {
    if (catalog) cache.value = { ...cache.value, [catalog.zone.code]: catalog };
  }, { immediate: true });

  async function loadOthers(): Promise<void> {
    if (loading.value) return;
    const missing = zones.value.filter((z) => z.geometry && !cache.value[z.code]);
    if (missing.length === 0) return;
    const current = new AbortController();
    controller = current;
    loading.value = true;
    failedZones.value = [];
    const failed: string[] = [];
    for (const zone of missing) {
      if (current.signal.aborted) break;
      // Pudo entrar a la caché mientras tanto (por ejemplo, al cambiar de campus)
      if (cache.value[zone.code]) continue;
      try {
        const catalog = await api.catalog(zone, current.signal);
        // Una carga cancelada (por ejemplo, por «Actualizar datos») no escribe datos viejos en la caché
        if (current.signal.aborted) break;
        cache.value = { ...cache.value, [zone.code]: catalog };
      } catch (error) {
        if (!(error instanceof ApiError && error.kind === 'aborted')) failed.push(zone.code);
      }
    }
    // Una carga cancelada (se desactivó la opción) no publica su resultado
    if (controller === current) {
      loading.value = false;
      failedZones.value = failed;
      controller = null;
    }
  }

  watch([allCampuses, () => normalizeText(query.value) !== ''], ([all, typed]) => {
    if (all && typed) void loadOthers();
    if (all) return;
    failedZones.value = [];
    if (controller) {
      controller.abort();
      controller = null;
      loading.value = false;
    }
  });

  const results = computed<SearchResult[]>(() => {
    if (!normalizeText(query.value)) return [];
    const activeCode = active.value?.zone.code;
    const catalogs = allCampuses.value
      ? zones.value.map((z) => cache.value[z.code]).filter((c): c is CampusCatalog => !!c)
      : active.value ? [active.value] : [];
    return catalogs
      .flatMap((c) =>
        searchElements(c.elements, query.value, index.value).map((hit) => ({
          zone: c.zone.code,
          zoneName: c.zone.name,
          element: hit.element,
          score: hit.score,
        })),
      )
      .sort((a, b) => a.score - b.score || Number(b.zone === activeCode) - Number(a.zone === activeCode));
  });

  function retry(): Promise<void> {
    failedZones.value = [];
    return loadOthers();
  }

  function dispose(): void {
    controller?.abort();
    controller = null;
  }

  // Tras «Actualizar datos»: los catálogos de otros predios pueden estar desactualizados
  function invalidate(): void {
    dispose();
    loading.value = false;
    cache.value = active.value ? { [active.value.zone.code]: active.value } : {};
    if (allCampuses.value && normalizeText(query.value)) void loadOthers();
  }

  return { query, allCampuses, results, loading, failedZones, retry, invalidate, dispose };
}

export type SearchState = ReturnType<typeof useSearch>;
