// Encuadre del predio: quita los límites anteriores, encuadra sin animación y fija los límites nuevos.
import { cameraLimits, MAX_ZOOM, type BBox, type Padding } from '../../domain/bounds';

// Lo mínimo que se usa del mapa; permite probar la secuencia sin WebGL
export interface CameraTarget {
  getContainer(): HTMLElement;
  setMaxBounds(bounds: BBox | null): unknown;
  setMinZoom(zoom: number | null): unknown;
  fitBounds(bounds: BBox, options: { padding: Padding; animate: false; maxZoom: number }): unknown;
}

// Espacio para los controles superpuestos: acercar/alejar (derecha), «Ver campus completo» (arriba) y atribución (abajo)
export const MAP_PADDING: Padding = { top: 64, right: 56, bottom: 48, left: 24 };

function limitsFor(map: CameraTarget, bbox: BBox) {
  const el = map.getContainer();
  return cameraLimits(bbox, { width: el.clientWidth, height: el.clientHeight }, MAP_PADDING);
}

// false si el contenedor todavía no tiene tamaño: se reintenta cuando lo tenga
export function frameCampus(map: CameraTarget, bbox: BBox): boolean {
  const limits = limitsFor(map, bbox);
  if (!limits) return false;
  // Sin esto, los límites del predio anterior (VAL está a ~10 km de MOD) bloquean el salto
  map.setMaxBounds(null);
  map.setMinZoom(0);
  map.fitBounds(bbox, { padding: MAP_PADDING, animate: false, maxZoom: MAX_ZOOM });
  map.setMinZoom(limits.minZoom);
  map.setMaxBounds(limits.maxBounds);
  return true;
}

// Tras un cambio de tamaño: recalcula los límites sin volver a encuadrar
export function refreshLimits(map: CameraTarget, bbox: BBox): boolean {
  const limits = limitsFor(map, bbox);
  if (!limits) return false;
  map.setMinZoom(limits.minZoom);
  map.setMaxBounds(limits.maxBounds);
  return true;
}
