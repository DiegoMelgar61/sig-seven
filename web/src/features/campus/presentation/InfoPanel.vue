<script setup lang="ts">
// Ficha del elemento seleccionado: siete secciones con datos reales de la API. Lo ausente se dice, no se inventa.
// No hace pedidos HTTP: recibe el elemento y sus relaciones ya resueltas.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue';
import type { LoadStatus } from '../application/useRelations';
import { geometryBounds } from '../domain/bounds';
import { OTHER_GROUP_NAME, type CategoryIndex } from '../domain/classification';
import {
  formatArea,
  formatCoordinate,
  formatDate,
  formatHectares,
  geometryLabel,
  isVerified,
  roleLabel,
  unitTypeLabel,
  verificationLabel,
} from '../domain/format';
import { isUnnamed } from '../domain/labels';
import type { SpatialElement, Zone } from '../domain/models';
import type { ElementUnit, Service } from '../domain/relations';

const props = defineProps<{
  element: SpatialElement;
  zone: Zone;
  sedeName: string;
  index: CategoryIndex;
  container: SpatialElement | null;
  units: { status: LoadStatus; items: ElementUnit[] };
  services: { status: LoadStatus; items: Service[] };
  hiddenInMap: boolean;
  excludedFromTable: boolean;
  // Solo con permiso de edición; el Admin vuelve a comprobarlo
  editUrl?: string | null;
}>();
const emit = defineEmits<{ close: []; frame: []; retry: [] }>();

const MISSING = 'No registrado';

const category = computed(() => props.index.byCode.get(props.element.category));
const parentCategory = computed(() => {
  const parent = category.value?.parent;
  return parent ? (props.index.byCode.get(parent)?.name ?? parent) : null;
});
const groupName = computed(() => {
  const root = props.index.rootOf(props.element.category);
  return props.index.byCode.get(root)?.name ?? OTHER_GROUP_NAME;
});
const categoryName = computed(() => category.value?.name ?? (props.element.categoryName || MISSING));
const unnamed = computed(() => isUnnamed(props.element.name));
// Sin nombre propio: título neutro derivado de la categoría, sin inventar un nombre
const title = computed(() => (unnamed.value ? `${categoryName.value} sin nombre registrado` : props.element.name));
const verified = computed(() => isVerified(props.element.provenance.verificationStatus));

const geometry = computed(() => {
  const g = props.element.geometry;
  if (!g) return 'Ubicación pendiente de levantamiento';
  return g.type === 'MultiPolygon' ? `${geometryLabel(g)} · ${g.coordinates.length} partes` : geometryLabel(g);
});
const area = computed(() => {
  const { areaM2, areaStatus, geometry: g } = props.element;
  if (areaStatus === 'AVAILABLE' && areaM2 !== null) {
    return areaM2 >= 1000 ? `${formatArea(areaM2)} (${formatHectares(areaM2)})` : formatArea(areaM2);
  }
  return g?.type === 'Point' ? 'No aplica (elemento puntual)' : 'No disponible';
});
const areaStatus = computed(() => ({ AVAILABLE: 'Disponible', UNAVAILABLE: 'No disponible' })[props.element.areaStatus] ?? MISSING);
const coordinates = computed(() => {
  const g = props.element.geometry;
  return g?.type === 'Point' ? `lat ${formatCoordinate(g.coordinates[1])}, lon ${formatCoordinate(g.coordinates[0])}` : null;
});
const extent = computed(() => {
  const g = props.element.geometry;
  const b = g && g.type !== 'Point' ? geometryBounds(g) : null;
  return b ? `O ${formatCoordinate(b[0])}, S ${formatCoordinate(b[1])}, E ${formatCoordinate(b[2])}, N ${formatCoordinate(b[3])}` : null;
});
const containerText = computed(() => {
  const code = props.element.parent;
  if (!code) return MISSING;
  return props.container ? `${props.container.name} (${code})` : code;
});

const root = ref<HTMLElement | null>(null);
// Quien abrió la ficha recupera el foco al cerrarla (si sigue en la página)
let opener: HTMLElement | null = null;

function onKey(event: KeyboardEvent): void {
  // El buscador marca como atendido su propio Escape; los filtros de la tabla no lo propagan
  if (event.key === 'Escape' && !event.defaultPrevented) emit('close');
}
onMounted(() => {
  opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  document.addEventListener('keydown', onKey);
});
onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKey);
  const active = document.activeElement;
  if (active && active !== document.body && !root.value?.contains(active)) return;
  (opener?.isConnected ? opener : document.getElementById('search-input'))?.focus();
});
</script>

<template>
  <aside ref="root" class="info-panel" aria-labelledby="info-title">
    <header>
      <div>
        <p class="eyebrow">{{ categoryName }} · {{ zone.name }}</p>
        <h2 id="info-title">{{ title }}</h2>
      </div>
      <button type="button" class="close" aria-label="Cerrar ficha" title="Cerrar (Esc)" @click="emit('close')">
        <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
          <path d="M18.3 5.7 16.9 4.3 12 9.2 7.1 4.3 5.7 5.7 10.6 10.6 5.7 15.5l1.4 1.4 4.9-4.9 4.9 4.9 1.4-1.4-4.9-4.9 4.9-4.9Z" fill="currentColor" />
        </svg>
      </button>
    </header>

    <div class="flags">
      <p v-if="!verified" class="flag warning" data-flag="provisional">
        Dato importado, sin verificar en campo (fuente: {{ element.provenance.source || MISSING }}).
      </p>
      <p v-if="unnamed" class="flag" data-flag="unnamed">Pendiente de identificación: el registro no tiene nombre propio.</p>
      <p v-if="!element.geometry" class="flag" data-flag="unlocated">Ubicación pendiente de levantamiento: no se muestra en el mapa.</p>
      <p v-if="hiddenInMap" class="flag" data-flag="hidden">
        Su categoría está oculta en el mapa: se muestra solo el resaltado de este elemento.
      </p>
      <p v-if="excludedFromTable" class="flag" data-flag="table">No figura en la tabla con los filtros actuales.</p>
    </div>

    <div class="actions">
      <button type="button" class="frame" :disabled="!element.geometry" @click="emit('frame')">Ver en el mapa</button>
      <a v-if="editUrl" class="edit" :href="editUrl" target="_blank" rel="noopener">Editar en mantenimiento</a>
    </div>

    <section data-section="identification" aria-labelledby="s1">
      <h3 id="s1">Identificación</h3>
      <dl>
        <dt>Nombre registrado</dt><dd>{{ element.name || MISSING }}</dd>
        <dt>Código</dt><dd class="mono">{{ element.code || MISSING }}</dd>
        <dt>ID de registro</dt><dd class="mono">{{ element.id }}</dd>
        <dt>Tipo de elemento</dt><dd>{{ categoryName }}</dd>
      </dl>
    </section>

    <section data-section="classification" aria-labelledby="s2">
      <h3 id="s2">Clasificación</h3>
      <dl>
        <dt>Categoría</dt><dd>{{ categoryName }} <span class="mono soft">{{ element.category }}</span></dd>
        <dt>Categoría padre</dt><dd>{{ parentCategory ?? 'Ninguna (categoría raíz)' }}</dd>
        <dt>Grupo temático</dt><dd>{{ groupName }}</dd>
      </dl>
    </section>

    <section data-section="location" aria-labelledby="s3">
      <h3 id="s3">Ubicación académica</h3>
      <dl>
        <dt>Campus</dt><dd>{{ zone.name }} <span class="mono soft">{{ zone.code }}</span></dd>
        <dt>Sede</dt><dd>{{ sedeName || MISSING }}</dd>
        <dt>Elemento contenedor</dt><dd :class="{ soft: !element.parent }">{{ containerText }}</dd>
        <dt>Piso</dt><dd :class="{ soft: !element.floor }">{{ element.floor || MISSING }}</dd>
      </dl>
    </section>

    <section data-section="geography" aria-labelledby="s4">
      <h3 id="s4">Datos geográficos</h3>
      <dl>
        <dt>Geometría</dt><dd>{{ geometry }}</dd>
        <dt>Superficie</dt><dd data-field="area">{{ area }}</dd>
        <dt>Estado de la superficie</dt><dd>{{ areaStatus }}</dd>
        <template v-if="coordinates"><dt>Coordenadas (WGS84)</dt><dd class="mono">{{ coordinates }}</dd></template>
      </dl>
    </section>

    <section data-section="units" aria-labelledby="s5">
      <h3 id="s5">Relaciones institucionales</h3>
      <p v-if="units.status === 'loading' || units.status === 'idle'" class="soft">Cargando unidades…</p>
      <p v-else-if="units.status === 'error'" class="section-error" role="status">
        No se pudieron cargar las unidades vinculadas.
        <button type="button" @click="emit('retry')">Reintentar</button>
      </p>
      <p v-else-if="units.items.length === 0" class="soft">Sin unidades vinculadas registradas.</p>
      <ul v-else>
        <li v-for="link in units.items" :key="`${link.unit.id}-${link.location.role}`">
          <strong>{{ link.unit.name }}</strong>
          <span class="soft"> · {{ unitTypeLabel(link.unit.unitType) }} · relación: {{ roleLabel(link.location.role) }}</span>
          <span v-if="link.location.reference" class="reference">{{ link.location.reference }}</span>
        </li>
      </ul>
    </section>

    <section data-section="services" aria-labelledby="s6">
      <h3 id="s6">Servicios</h3>
      <p v-if="services.status === 'loading' || services.status === 'idle'" class="soft">Cargando servicios…</p>
      <p v-else-if="services.status === 'error'" class="section-error" role="status">
        No se pudieron cargar los servicios.
        <button type="button" @click="emit('retry')">Reintentar</button>
      </p>
      <p v-else-if="services.items.length === 0" class="soft">Sin servicios vinculados registrados.</p>
      <ul v-else>
        <li v-for="service in services.items" :key="service.id">
          <strong>{{ service.categoryName }}</strong>
          <span v-if="service.schedule" class="soft"> · horario: {{ service.schedule }}</span>
        </li>
      </ul>
    </section>

    <section data-section="provenance" aria-labelledby="s7">
      <h3 id="s7">Procedencia y verificación</h3>
      <dl>
        <dt>Fuente</dt><dd>{{ element.provenance.source || MISSING }}</dd>
        <dt>Atribución</dt><dd>{{ element.provenance.attribution || MISSING }}</dd>
        <dt>Verificación</dt><dd :class="{ warning: !verified }">{{ verificationLabel(element.provenance.verificationStatus) }}</dd>
        <dt>Fecha de captura</dt><dd>{{ formatDate(element.capturedAt) || MISSING }}</dd>
      </dl>
      <details>
        <summary>Datos técnicos</summary>
        <dl>
          <dt>ID de origen</dt><dd class="mono">{{ element.provenance.sourceRef || MISSING }}</dd>
          <dt>Versión de origen</dt><dd class="mono">{{ element.provenance.sourceVersion || MISSING }}</dd>
          <template v-if="extent"><dt>Extensión (WGS84)</dt><dd class="mono">{{ extent }}</dd></template>
          <dt>Observaciones</dt><dd class="notes">{{ element.notes || MISSING }}</dd>
        </dl>
      </details>
    </section>
  </aside>
</template>

<style scoped>
.info-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
  height: 100%;
  padding: 12px 14px 20px;
  overflow-y: auto;
  font-size: 13px;
  background: var(--surface);
}
header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}
.eyebrow {
  margin: 0 0 2px;
  font-size: 12px;
  color: var(--ink-soft);
}
h2 {
  margin: 0;
  font-size: 17px;
  line-height: 1.25;
  overflow-wrap: anywhere;
}
.close {
  display: grid;
  flex: none;
  place-items: center;
  width: 32px;
  height: 32px;
  padding: 0;
}
.flags {
  display: grid;
  gap: 6px;
}
.flags:empty {
  display: none;
}
.flag {
  margin: 0;
  padding: 6px 8px;
  background: #f1f3f5;
  border-left: 3px solid var(--ink-soft);
  border-radius: 4px;
}
.flag.warning {
  background: #fff4e5;
  border-left-color: var(--warning);
}
.actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 14px;
}
.edit {
  font-size: 14px;
  color: var(--accent);
}
.frame:disabled {
  cursor: default;
  opacity: 0.55;
}
h3 {
  margin: 0 0 6px;
  font-size: 12px;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--ink-soft);
}
dl {
  display: grid;
  grid-template-columns: minmax(96px, 40%) 1fr;
  gap: 4px 10px;
  margin: 0;
}
dt {
  color: var(--ink-soft);
}
dd {
  margin: 0;
  overflow-wrap: anywhere;
}
ul {
  display: grid;
  gap: 6px;
  margin: 0;
  padding-left: 18px;
}
.reference {
  display: block;
  font-size: 12px;
  color: var(--ink-soft);
}
.mono {
  font-family: ui-monospace, 'Cascadia Mono', Consolas, monospace;
  font-size: 12px;
}
.soft {
  color: var(--ink-soft);
}
.warning {
  color: var(--warning);
}
.section-error {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin: 0;
  color: var(--error);
}
details {
  margin-top: 8px;
}
summary {
  margin-bottom: 6px;
  color: var(--ink-soft);
  cursor: pointer;
}
.notes {
  white-space: pre-wrap;
}
p.soft {
  margin: 0;
}
</style>
