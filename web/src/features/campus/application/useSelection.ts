// Selección compartida por mapa, búsqueda, tabla y ficha: una sola fuente de verdad (zona + id del elemento).
// Los atributos se leen siempre del catálogo vigente; aquí no se copian.
import { computed, ref, shallowRef, watch, type ShallowRef } from 'vue';
import type { CampusCatalog } from '../domain/catalog';
import type { SpatialElement } from '../domain/models';
import type { UrlParam } from './useCampusCatalog';

export interface SelectionRef {
  zone: string;
  id: number;
}

export type SelectionOrigin = 'map' | 'search' | 'table' | 'url';

export interface MissingSelection {
  zone: string;
  id: string;
}

// Lo mínimo que se necesita del estado de catálogo (permite probar sin red)
export interface CatalogPort {
  active: Readonly<ShallowRef<CampusCatalog | null>>;
  select(code: string): Promise<void>;
}

export function useSelection(catalog: CatalogPort, url: UrlParam) {
  const selected = shallowRef<SelectionRef | null>(null);
  const origin = ref<SelectionOrigin | null>(null);
  // Selección de otro predio a la espera de que su catálogo cargue
  const pending = shallowRef<SelectionRef | null>(null);
  let pendingOrigin: SelectionOrigin = 'search';
  const missing = shallowRef<MissingSelection | null>(null);
  // Cada selección explícita (o «Ver en el mapa») pide un nuevo encuadre, aunque sea el mismo elemento
  const frameToken = ref(0);

  const find = (target: SelectionRef): SpatialElement | null => {
    const current = catalog.active.value;
    return current && current.zone.code === target.zone ? (current.elements.find((e) => e.id === target.id) ?? null) : null;
  };
  const element = computed(() => (selected.value ? find(selected.value) : null));

  function apply(target: SelectionRef, from: SelectionOrigin): boolean {
    pending.value = null;
    if (!find(target)) {
      // No se acepta un id que no pertenece al catálogo del predio
      selected.value = null;
      missing.value = { zone: target.zone, id: String(target.id) };
      url.remove();
      return false;
    }
    missing.value = null;
    selected.value = target;
    origin.value = from;
    frameToken.value += 1;
    url.write(String(target.id));
    return true;
  }

  function select(target: SelectionRef, from: SelectionOrigin): void {
    missing.value = null;
    if (catalog.active.value?.zone.code === target.zone) {
      apply(target, from);
      return;
    }
    // Otro predio: primero se cambia de campus; el vigilante aplica la selección cuando llega su catálogo
    pending.value = target;
    pendingOrigin = from;
    void catalog.select(target.zone);
  }

  function clear(): void {
    selected.value = null;
    missing.value = null;
    origin.value = null;
    pending.value = null;
    url.remove();
  }

  function reframe(): void {
    if (element.value?.geometry) frameToken.value += 1;
  }

  // Enlace directo ?campus=MOD&elemento=ID, una vez cargado el predio de la URL
  function restoreFromUrl(): void {
    const raw = url.read();
    if (!raw) return;
    const current = catalog.active.value;
    // Sin predio cargado (falló o no existe) no se puede validar: el aviso del campus ya informa
    if (!current) return;
    const id = /^\d+$/.test(raw) ? Number(raw) : 0;
    if (id <= 0) {
      missing.value = { zone: current.zone.code, id: raw };
      url.remove();
      return;
    }
    apply({ zone: current.zone.code, id }, 'url');
  }

  watch(
    () => catalog.active.value,
    (current) => {
      if (pending.value) {
        if (current?.zone.code === pending.value.zone) {
          apply(pending.value, pendingOrigin);
          return;
        }
        // Se eligió otro predio mientras tanto: la selección pendiente ya no corresponde
        if (current) pending.value = null;
      }
      // Nunca se conserva la ficha de un elemento de otro predio
      if (selected.value && current?.zone.code !== selected.value.zone) clear();
      // Recarga del mismo predio: si el elemento ya no existe, se avisa en lugar de dejar la ficha vacía
      else if (selected.value && current && !find(selected.value)) {
        const gone = selected.value;
        clear();
        missing.value = { zone: gone.zone, id: String(gone.id) };
        return;
      }
      missing.value = missing.value && current?.zone.code === missing.value.zone ? missing.value : null;
    },
  );

  return { selected, element, origin, pending, missing, frameToken, select, clear, reframe, restoreFromUrl };
}

export type SelectionState = ReturnType<typeof useSelection>;
