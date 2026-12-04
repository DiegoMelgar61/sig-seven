<script setup lang="ts">
// Único componente que carga maplibre-gl: dibuja el predio activo, su máscara y aplica el encuadre y los límites.
// La visibilidad temática se aplica con setFilter: no recrea el mapa ni vuelve a cargar los datos.
// La selección (W4) se resalta en una fuente propia y se encuadra a pedido (frameToken); el clic solo emite el id.
import 'maplibre-gl/dist/maplibre-gl.css';
import { Map as MapLibreMap, NavigationControl, setWorkerUrl, type GeoJSONSource } from 'maplibre-gl';
// MapLibre busca su worker junto a su propio módulo; Vite lo reempaqueta, así que se publica el worker como
// recurso propio (dev y build) y se le indica la URL antes de crear el mapa
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url';
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { geometryBounds, MAX_ZOOM, type BBox } from '../../domain/bounds';
import { summarize, type CampusCatalog } from '../../domain/catalog';
import type { CategoryIndex } from '../../domain/classification';
import type { LayerVisibility } from '../../domain/layer_filters';
import type { SpatialElement } from '../../domain/models';
import { frameCampus, frameElement, refreshLimits, type CameraTarget, type ElementCameraTarget } from './camera';
import { baseStyle, layerFilters, SELECTABLE_LAYERS, SELECTION_SOURCE, selectionData, sourceData, SOURCES } from './layers';

const props = defineProps<{
  catalog: CampusCatalog;
  index: CategoryIndex;
  visibility: LayerVisibility;
  selected: SpatialElement | null;
  frameToken: number;
}>();
const emit = defineEmits<{ select: [id: number] }>();

type MapState = 'starting' | 'ready' | 'unsupported' | 'failed';
const state = ref<MapState>('starting');
const container = ref<HTMLDivElement | null>(null);
const summary = computed(() => summarize(props.catalog));

let map: MapLibreMap | null = null;
let observer: ResizeObserver | null = null;
let frameRequest = 0;
let bbox: BBox | null = null;
// El encuadre espera a que el contenedor tenga tamaño real
let framePending = false;
let elementRequest = 0;
let elementPending = false;

// MapLibre 6 exige WebGL2
function webglAvailable(): boolean {
  try {
    return !!document.createElement('canvas').getContext('webgl2');
  } catch {
    return false;
  }
}

const camera = (): CameraTarget => map as unknown as CameraTarget;

function frame(): void {
  if (!map || !bbox) return;
  framePending = !frameCampus(camera(), bbox);
}

let framedZone = '';

function render(): void {
  if (!map || state.value !== 'ready') return;
  const data = sourceData(props.catalog, props.index);
  for (const id of SOURCES) map.getSource<GeoJSONSource>(id)?.setData(data[id]);
  bbox = geometryBounds(props.catalog.zone.geometry);
  // Una recarga del mismo predio conserva la vista del usuario
  if (props.catalog.zone.code === framedZone) return;
  framedZone = props.catalog.zone.code;
  frame();
}

function applyVisibility(): void {
  if (!map || state.value !== 'ready') return;
  for (const [id, filter] of Object.entries(layerFilters(props.visibility))) map.setFilter(id, filter);
}

function onResize(): void {
  cancelAnimationFrame(frameRequest);
  frameRequest = requestAnimationFrame(() => {
    if (!map) return;
    map.resize();
    if (framePending) frame();
    else if (bbox) refreshLimits(camera(), bbox);
    if (elementPending) frameSelected();
  });
}

function showSelection(): void {
  if (!map || state.value !== 'ready') return;
  map.getSource<GeoJSONSource>(SELECTION_SOURCE)?.setData(selectionData(props.selected));
}

const reducedMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;

// Espera un cuadro: la ficha recién abierta cambia el tamaño del mapa y el encuadre debe usar el tamaño nuevo
function frameSelected(): void {
  elementPending = !!props.selected?.geometry;
  if (!map || state.value !== 'ready' || !elementPending) return;
  cancelAnimationFrame(elementRequest);
  elementRequest = requestAnimationFrame(() => {
    if (!map) return;
    map.resize();
    if (bbox) refreshLimits(camera(), bbox);
    const geometry = props.selected?.geometry ?? null;
    elementPending = !!geometry && !frameElement(map as unknown as ElementCameraTarget, geometry, reducedMotion() ? 0 : 450);
  });
}

// Solo capas efectivamente dibujadas: un elemento oculto por los filtros no se selecciona por accidente
function hitAt(point: { x: number; y: number }): number | null {
  if (!map || state.value !== 'ready') return null;
  const hit = map.queryRenderedFeatures([point.x, point.y], { layers: SELECTABLE_LAYERS }).find((f) => typeof f.id === 'number');
  return hit ? (hit.id as number) : null;
}

onMounted(() => {
  if (!container.value || !webglAvailable()) {
    state.value = 'unsupported';
    return;
  }
  try {
    setWorkerUrl(workerUrl);
    map = new MapLibreMap({
      container: container.value,
      style: baseStyle(),
      attributionControl: false,
      maxZoom: MAX_ZOOM,
      dragRotate: false,
      pitchWithRotate: false,
      touchPitch: false,
      renderWorldCopies: false,
    });
  } catch {
    state.value = 'unsupported';
    return;
  }
  map.touchZoomRotate.disableRotation();
  map.addControl(new NavigationControl({ showCompass: false }), 'top-right');
  map.on('load', () => {
    state.value = 'ready';
    applyVisibility();
    render();
    showSelection();
    // Selección llegada antes que el mapa (enlace directo)
    if (props.selected) frameSelected();
  });
  map.on('click', (event) => {
    const id = hitAt(event.point);
    if (id !== null) emit('select', id);
  });
  map.on('mousemove', (event) => {
    if (map) map.getCanvas().style.cursor = hitAt(event.point) !== null ? 'pointer' : '';
  });
  map.on('webglcontextlost', () => {
    state.value = 'failed';
  });
  // Aviso técnico en consola; al usuario no se le muestran errores crudos
  map.on('error', (event) => console.warn('[mapa]', event.error?.message ?? 'error de MapLibre'));
  observer = new ResizeObserver(onResize);
  observer.observe(container.value);
});

watch([() => props.catalog, () => props.index], render);
watch(() => props.visibility, applyVisibility);
watch(() => props.selected, showSelection);
watch(() => props.frameToken, frameSelected);

onBeforeUnmount(() => {
  cancelAnimationFrame(frameRequest);
  cancelAnimationFrame(elementRequest);
  observer?.disconnect();
  map?.remove();
  map = null;
});
</script>

<template>
  <div class="campus-map">
    <div ref="container" class="canvas" role="region" :aria-label="`Mapa de ${catalog.zone.name}`"></div>
    <div v-if="state === 'unsupported' || state === 'failed'" class="map-fallback" role="alert">
      <strong>{{ state === 'unsupported' ? 'El mapa no puede mostrarse en este navegador' : 'El mapa dejó de responder' }}</strong>
      <span v-if="state === 'unsupported'">
        Se necesita WebGL 2. Actualice el navegador o active la aceleración por hardware.
      </span>
      <span v-else>Recargue la página para volver a dibujarlo.</span>
    </div>
    <button v-if="state === 'ready'" type="button" class="frame-button" @click="frame">Ver campus completo</button>
    <footer class="attribution">
      <span>Datos: {{ summary.attributions.join(' · ') || 'fuente no informada' }}</span>
      <span v-if="summary.unverified > 0" class="provisional">
        Datos provisionales: {{ summary.unverified }} registros sin verificación en campo
      </span>
    </footer>
  </div>
</template>

<style scoped>
.campus-map {
  position: relative;
  width: 100%;
  height: 100%;
  background: var(--exterior);
}
.canvas {
  position: absolute;
  inset: 0;
}
.frame-button {
  position: absolute;
  top: 12px;
  left: 12px;
  z-index: 2;
}
.map-fallback {
  position: absolute;
  inset: 0;
  display: grid;
  place-content: center;
  gap: 6px;
  padding: 24px;
  text-align: center;
  color: var(--ink);
  background: var(--exterior);
}
.attribution {
  position: absolute;
  right: 0;
  bottom: 0;
  z-index: 2;
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 4px 12px;
  max-width: 100%;
  padding: 4px 10px;
  font-size: 12px;
  color: var(--ink-soft);
  background: rgb(255 255 255 / 0.85);
  border-top-left-radius: 6px;
}
.provisional {
  color: var(--warning);
}
</style>
