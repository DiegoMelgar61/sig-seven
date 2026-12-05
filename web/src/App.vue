<script setup lang="ts">
// Composición del visor: encabezado (selector, búsqueda, estado), capas a la izquierda, mapa, ficha a la derecha y tabla abajo.
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import type { CampusCatalogState } from './features/campus/application/useCampusCatalog';
import { useMapLayers } from './features/campus/application/useMapLayers';
import type { MaintenanceState } from './features/campus/application/useMaintenance';
import type { RelationsState } from './features/campus/application/useRelations';
import type { SearchResult, SearchState } from './features/campus/application/useSearch';
import type { SelectionState } from './features/campus/application/useSelection';
import { categoryOptions, filterRows, NO_FILTERS, type TableFilters } from './features/campus/domain/attribute_table';
import { classify, countPathTypes } from './features/campus/domain/classification';
import { isElementVisible, legendFor } from './features/campus/domain/layer_filters';
import { changeUrl } from './features/campus/domain/maintenance';
import { servicesOf, unitsOf } from './features/campus/domain/relations';
import AttributeTable from './features/campus/presentation/AttributeTable.vue';
import CampusPicker from './features/campus/presentation/CampusPicker.vue';
import InfoPanel from './features/campus/presentation/InfoPanel.vue';
import LayerPanel from './features/campus/presentation/LayerPanel.vue';
import CampusMap from './features/campus/presentation/map/CampusMap.vue';
import { GROUP_ORDER } from './features/campus/presentation/map/layers';
import SearchBox from './features/campus/presentation/SearchBox.vue';

const props = defineProps<{
  catalog: CampusCatalogState;
  selection: SelectionState;
  relations: RelationsState;
  search: SearchState;
  maintenance: MaintenanceState;
}>();
const { boot, zones, sedes, index, active, pending, failure, unknownCode, summary, selectedCode, select, refresh, retry, dispose } =
  props.catalog;
const access = props.maintenance.access;
const { element: selected, frameToken, missing } = props.selection;
const layers = useMapLayers();
const visibility = layers.visibility;

// Tabla: filtros propios más la visibilidad de capas del mapa (W3)
const tableFilters = ref<TableFilters>({ ...NO_FILTERS });
const table = computed(() =>
  active.value ? filterRows(active.value.elements, index.value, visibility.value, tableFilters.value) : { rows: [], hiddenByLayers: 0 },
);
const options = computed(() => (active.value ? categoryOptions(index.value, active.value.elements) : []));

// Ficha: todo se deriva del elemento seleccionado y del catálogo vigente
const hiddenInMap = computed(() => {
  const e = selected.value;
  return !!e && !isElementVisible(visibility.value, index.value.rootOf(e.category), e.category);
});
const excludedFromTable = computed(() => !!selected.value && !table.value.rows.some((r) => r.id === selected.value!.id));
const container = computed(() => {
  const code = selected.value?.parent;
  return code ? (active.value?.elements.find((e) => e.code === code) ?? null) : null;
});
const sedeName = computed(() => sedes.value.find((s) => active.value && s.zones.includes(active.value.zone.code))?.name ?? '');
const units = computed(() => {
  const slot = props.relations.units.value;
  return { status: slot.status, items: selected.value ? unitsOf(selected.value.id, slot.data) : [] };
});
const services = computed(() => {
  const slot = props.relations.servicesFor(selected.value?.zone ?? '');
  return { status: slot.status, items: selected.value ? servicesOf(selected.value.id, slot.data) : [] };
});
const loadRelations = () => selected.value && void props.relations.ensure(selected.value.zone);
watch(selected, loadRelations);
const editUrl = computed(() => (selected.value ? changeUrl(access.value, selected.value.id) : null));

// «Actualizar datos»: vuelve a leer la API sin reiniciar el visor; la selección se conserva si el elemento sigue existiendo
async function refreshData(): Promise<void> {
  void props.maintenance.load();
  await refresh();
  // Después de recargar el predio: la ficha no queda sin unidades ni servicios mientras tanto
  props.search.invalidate();
  props.relations.invalidate();
  loadRelations();
}

function selectFromMap(id: number): void {
  if (active.value) props.selection.select({ zone: active.value.zone.code, id }, 'map');
}
function selectFromTable(id: number): void {
  if (active.value) props.selection.select({ zone: active.value.zone.code, id }, 'table');
}
function selectFromSearch(result: SearchResult): void {
  props.selection.select({ zone: result.zone, id: result.element.id }, 'search');
}

// Conteos del campus activo: dependen solo del catálogo, no de lo que esté oculto
const groups = computed(() => (active.value ? classify(active.value.elements, index.value, GROUP_ORDER) : []));
const pathTypes = computed(() => (active.value ? countPathTypes(active.value.paths) : []));
const legend = computed(() => legendFor(groups.value, pathTypes.value, visibility.value));

interface Notice {
  tone: 'error' | 'warning' | 'info';
  text: string;
  retry: boolean;
  dismiss?: () => void;
}

const pendingName = computed(() => zones.value.find((z) => z.code === pending.value)?.name ?? '');
const decimal = new Intl.NumberFormat('es-BO', { maximumFractionDigits: 1 });
const area = computed(() => {
  const m2 = active.value?.zone.areaM2;
  return m2 ? `${decimal.format(m2 / 10000)} ha` : '';
});

const notices = computed<Notice[]>(() => {
  const list: Notice[] = [];
  const current = active.value;
  if (failure.value) {
    const { name, problem } = failure.value;
    const kept = current ? ` Se mantiene ${current.zone.name}.` : '';
    if (problem === 'geometry') {
      list.push({ tone: 'error', text: `El límite de ${name} no es válido y no se puede dibujar.${kept}`, retry: false });
    } else {
      const cause = problem === 'server' ? 'El servidor no pudo responder' : 'No hay conexión con el servidor';
      list.push({ tone: 'error', text: `No se pudo cargar ${name}. ${cause}.${kept}`, retry: true });
    }
  }
  if (unknownCode.value) {
    list.push({ tone: 'warning', text: `El campus «${unknownCode.value}» no existe. Elija otro en el selector.`, retry: false });
  }
  if (current && summary.value && summary.value.elements + summary.value.paths === 0) {
    list.push({ tone: 'info', text: `${current.zone.name} todavía no tiene infraestructura cargada; se muestra solo su límite.`, retry: false });
  }
  if (missing.value) {
    const where = current ? ` en ${current.zone.name}` : '';
    list.push({
      tone: 'warning',
      text: `El elemento «${missing.value.id}» no existe${where}. No se muestra ninguna ficha.`,
      retry: false,
      dismiss: props.selection.clear,
    });
  }
  if (current && current.rejected > 0) {
    list.push({ tone: 'info', text: `${current.rejected} registros con formato inválido no se muestran.`, retry: false });
  }
  return list;
});

onBeforeUnmount(() => {
  dispose();
  props.search.dispose();
});
</script>

<template>
  <div class="app">
    <header class="topbar">
      <div class="brand">
        <span class="logo" aria-hidden="true">S7</span>
        <div>
          <h1>SIG-SEVEN</h1>
          <p>Visor geográfico universitario · UAGRM</p>
        </div>
      </div>
      <CampusPicker
        v-if="boot === 'ready' && zones.length > 0"
        input-id="campus-header"
        :zones="zones"
        :sedes="sedes"
        :model-value="selectedCode"
        @select="select"
      />
      <SearchBox v-if="active" :search="search" :active-zone="active.zone.code" @pick="selectFromSearch" />
      <div class="tools">
        <button v-if="active" type="button" :disabled="!!pending" @click="refreshData">Actualizar datos</button>
        <a v-if="access.available && access.adminUrl" class="maintenance" :href="access.adminUrl" target="_blank" rel="noopener">
          Mantenimiento SIG
        </a>
      </div>
      <div class="status" aria-live="polite">
        <template v-if="pending">
          <span class="spinner" aria-hidden="true"></span>
          <span>Cargando {{ pendingName }}…</span>
        </template>
        <template v-else-if="active && summary">
          <strong>{{ active.zone.name }}</strong>
          <span>{{ summary.elements }} elementos · {{ summary.paths }} senderos<template v-if="area"> · {{ area }}</template></span>
        </template>
      </div>
    </header>

    <main class="stage">
      <LayerPanel
        v-if="active && summary"
        :groups="groups"
        :paths="pathTypes"
        :visibility="visibility"
        :legend="legend"
        :unverified="summary.unverified"
        :total="summary.records"
        @toggle="layers.toggle"
        @show-all="layers.showAll"
      />
      <div class="center">
        <div class="map-row">
          <div class="map-area">
            <div v-if="pending && active" class="loading-bar" aria-hidden="true"></div>
            <div v-if="notices.length" class="notices">
              <div v-for="notice in notices" :key="notice.text" class="notice" :class="notice.tone" :role="notice.tone === 'error' ? 'alert' : 'status'">
                <span>{{ notice.text }}</span>
                <button v-if="notice.retry" type="button" @click="retry">Reintentar</button>
                <button v-if="notice.dismiss" type="button" @click="notice.dismiss">Cerrar aviso</button>
              </div>
            </div>

            <CampusMap
              v-if="active"
              :catalog="active"
              :index="index"
              :visibility="visibility"
              :selected="selected"
              :frame-token="frameToken"
              @select="selectFromMap"
            />

            <section v-else class="placeholder">
              <div class="card">
                <template v-if="boot === 'loading'">
                  <span class="spinner" aria-hidden="true"></span>
                  <p>Cargando campus disponibles…</p>
                </template>
                <template v-else-if="boot === 'error'">
                  <h2>No se pudo conectar con SIG-SEVEN</h2>
                  <p>Compruebe la conexión e inténtelo de nuevo.</p>
                  <button type="button" @click="retry">Reintentar</button>
                </template>
                <template v-else-if="zones.length === 0">
                  <h2>No hay campus disponibles</h2>
                  <p>El servidor todavía no tiene predios registrados.</p>
                </template>
                <template v-else-if="pending">
                  <span class="spinner" aria-hidden="true"></span>
                  <p>Cargando {{ pendingName }}…</p>
                </template>
                <template v-else>
                  <h2>Elija un campus</h2>
                  <p>El mapa muestra únicamente la infraestructura del predio seleccionado.</p>
                  <CampusPicker input-id="campus-welcome" :zones="zones" :sedes="sedes" :model-value="selectedCode" @select="select" />
                </template>
              </div>
            </section>
          </div>
          <InfoPanel
            v-if="active && selected"
            class="info"
            :element="selected"
            :zone="active.zone"
            :sede-name="sedeName"
            :index="index"
            :container="container"
            :units="units"
            :services="services"
            :hidden-in-map="hiddenInMap"
            :excluded-from-table="excludedFromTable"
            :edit-url="editUrl"
            @close="selection.clear"
            @frame="selection.reframe"
            @retry="loadRelations"
          />
        </div>
        <AttributeTable
          v-if="active"
          v-model:filters="tableFilters"
          :rows="table.rows"
          :hidden-by-layers="table.hiddenByLayers"
          :total="active.elements.length"
          :options="options"
          :index="index"
          :selected-id="selected?.id ?? null"
          :selected-excluded="excludedFromTable"
          :zone-name="active.zone.name"
          @select="selectFromTable"
          @show-all-layers="layers.showAll"
        />
      </div>
    </main>
  </div>
</template>

<style>
:root {
  --ink: #1d2733;
  --ink-soft: #536170;
  --line: #c9d0d8;
  --surface: #ffffff;
  --exterior: #dfe3e8;
  --brand: #1f3b5c;
  --accent: #2563eb;
  --warning: #9a4a00;
  --error: #b42318;
  font-family: system-ui, 'Segoe UI', Roboto, sans-serif;
  font-size: 15px;
  color: var(--ink);
  background: var(--exterior);
}
* {
  box-sizing: border-box;
}
html,
body,
#app {
  height: 100%;
  margin: 0;
}
button {
  padding: 7px 12px;
  font: inherit;
  font-size: 14px;
  color: var(--ink);
  cursor: pointer;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 6px;
  box-shadow: 0 1px 2px rgb(0 0 0 / 0.08);
}
button:hover {
  border-color: var(--ink-soft);
}
button:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 1px;
}
.spinner {
  display: inline-block;
  width: 14px;
  height: 14px;
  border: 2px solid var(--line);
  border-top-color: var(--brand);
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}
@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
@media (prefers-reduced-motion: reduce) {
  .spinner {
    animation-duration: 2.4s;
  }
}
</style>

<style scoped>
.app {
  display: flex;
  flex-direction: column;
  height: 100%;
}
.topbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 24px;
  padding: 10px 16px;
  background: var(--surface);
  border-bottom: 1px solid var(--line);
}
.brand {
  display: flex;
  align-items: center;
  gap: 10px;
}
.logo {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  font-weight: 700;
  color: #fff;
  background: var(--brand);
  border-radius: 8px;
}
h1 {
  margin: 0;
  font-size: 17px;
  letter-spacing: 0.02em;
}
.brand p {
  margin: 0;
  font-size: 12px;
  color: var(--ink-soft);
}
.tools {
  display: flex;
  align-items: center;
  gap: 12px;
}
.tools button:disabled {
  cursor: default;
  opacity: 0.55;
}
.maintenance {
  font-size: 14px;
  font-weight: 600;
  color: var(--brand);
}
.status {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 10px;
  margin-left: auto;
  font-size: 13px;
  color: var(--ink-soft);
}
.status strong {
  color: var(--ink);
}
.stage {
  position: relative;
  display: flex;
  flex: 1;
  min-height: 0;
}
.center {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
}
.map-row {
  display: flex;
  flex: 1;
  min-height: 0;
}
.map-area {
  position: relative;
  flex: 1;
  min-width: 0;
  min-height: 0;
}
.info {
  flex: none;
  width: 340px;
  border-left: 1px solid var(--line);
}
.loading-bar {
  position: absolute;
  inset: 0 0 auto;
  z-index: 3;
  height: 3px;
  background: linear-gradient(90deg, transparent, var(--brand), transparent);
  background-size: 50% 100%;
  animation: slide 1.1s linear infinite;
}
@keyframes slide {
  from {
    background-position: -50% 0;
  }
  to {
    background-position: 150% 0;
  }
}
.notices {
  position: absolute;
  top: 12px;
  left: 50%;
  z-index: 4;
  display: grid;
  gap: 8px;
  width: min(560px, calc(100% - 32px));
  transform: translateX(-50%);
}
.notice {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  font-size: 14px;
  background: var(--surface);
  border: 1px solid var(--line);
  border-left: 4px solid var(--ink-soft);
  border-radius: 6px;
  box-shadow: 0 2px 8px rgb(0 0 0 / 0.12);
}
.notice.error {
  border-left-color: var(--error);
}
.notice.warning {
  border-left-color: var(--warning);
}
.notice button {
  flex: none;
}
.placeholder {
  display: grid;
  place-items: center;
  height: 100%;
  padding: 16px;
}
.card {
  display: grid;
  justify-items: center;
  gap: 10px;
  max-width: 440px;
  padding: 28px 24px;
  text-align: center;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 10px;
}
.card h2 {
  margin: 0;
  font-size: 18px;
}
.card p {
  margin: 0;
  color: var(--ink-soft);
}
/* Por debajo de 1200 px la ficha al costado dejaría el mapa demasiado angosto: pasa debajo, desplazable */
@media (max-width: 1199px) {
  .map-row {
    flex-direction: column;
  }
  .info {
    width: auto;
    height: auto;
    max-height: 45%;
    border-top: 1px solid var(--line);
    border-left: 0;
  }
}
@media (max-width: 640px) {
  .status {
    margin-left: 0;
  }
}
</style>
