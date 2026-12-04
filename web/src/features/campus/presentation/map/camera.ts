// Encuadre del predio: quita los límites anteriores, encuadra sin animación y fija los límites nuevos.
import { cameraLimits, geometryBounds, MAX_ZOOM, type BBox, type Padding } from '../../domain/bounds';
import type { Geometry, Position } from '../../domain/models';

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

// Encuadre de un elemento seleccionado (W4). El usuario puede moverse después: no se fuerza de nuevo la cámara.
export interface ElementCameraTarget {
  getContainer(): HTMLElement;
  fitBounds(bounds: BBox, options: { padding: Padding; maxZoom: number; duration: number }): unknown;
  easeTo(options: { center: Position; zoom: number; duration: number }): unknown;
}

// Zoom de detalle: un edificio no se acerca tanto que quede recortado; un punto se centra a escala de edificio
export const ELEMENT_MAX_ZOOM = 19;
export const POINT_ZOOM = 18.5;
const ELEMENT_PADDING: Padding = { top: 72, right: 64, bottom: 56, left: 56 };

// Margen proporcional en mapas chicos (ventana estrecha con la ficha abierta): sin esto fitBounds no puede encuadrar
function paddingFor(width: number, height: number): Padding {
  const cap = (value: number, size: number) => Math.min(value, Math.floor(size * 0.15));
  const p = ELEMENT_PADDING;
  return { top: cap(p.top, height), right: cap(p.right, width), bottom: cap(p.bottom, height), left: cap(p.left, width) };
}

// false si no hay geometría (no se inventan coordenadas) o el contenedor todavía no tiene tamaño
export function frameElement(map: ElementCameraTarget, geometry: Geometry | null, duration: number): boolean {
  const el = map.getContainer();
  if (!geometry || !el.clientWidth || !el.clientHeight) return false;
  if (geometry.type === 'Point') {
    map.easeTo({ center: geometry.coordinates, zoom: POINT_ZOOM, duration });
    return true;
  }
  const bbox = geometryBounds(geometry);
  if (!bbox) return false;
  map.fitBounds(bbox, { padding: paddingFor(el.clientWidth, el.clientHeight), maxZoom: ELEMENT_MAX_ZOOM, duration });
  return true;
}
