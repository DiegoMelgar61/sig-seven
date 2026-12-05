// Estado de visibilidad del mapa. Se conserva al cambiar de campus: lo oculto sigue oculto en el siguiente predio.
import { shallowRef } from 'vue';
import { ALL_VISIBLE, toggle, type LayerVisibility, type VisibilityKey } from '../domain/layer_filters';

export function useMapLayers() {
  const visibility = shallowRef<LayerVisibility>(ALL_VISIBLE);
  return {
    visibility,
    toggle: (key: VisibilityKey, code: string) => (visibility.value = toggle(visibility.value, key, code)),
    showAll: () => (visibility.value = ALL_VISIBLE),
  };
}

export type MapLayersState = ReturnType<typeof useMapLayers>;
