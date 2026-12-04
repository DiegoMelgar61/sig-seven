<script setup lang="ts">
// Tabla SIG del predio activo: franja inferior plegable, filtros, orden por columna y totales.
// Recibe las filas ya filtradas; solo ordena y presenta. Seleccionar una fila emite el id, no modifica estado propio.
import { computed, nextTick, ref, watch } from 'vue';
import {
  availableArea,
  cellValue,
  NO_FILTERS,
  sortRows,
  tableTotals,
  type CategoryOption,
  type SortDirection,
  type SortKey,
  type TableFilters,
} from '../domain/attribute_table';
import type { CategoryIndex } from '../domain/classification';
import { formatArea, formatDate } from '../domain/format';
import type { SpatialElement } from '../domain/models';

const props = defineProps<{
  rows: SpatialElement[];
  hiddenByLayers: number;
  total: number;
  options: CategoryOption[];
  filters: TableFilters;
  index: CategoryIndex;
  selectedId: number | null;
  selectedExcluded: boolean;
  zoneName: string;
}>();
const emit = defineEmits<{ select: [id: number]; 'update:filters': [filters: TableFilters]; showAllLayers: [] }>();

interface Column {
  key: SortKey;
  label: string;
  numeric?: boolean;
}

const DEFAULT_COLUMNS: Column[] = [
  { key: 'code', label: 'Código' },
  { key: 'name', label: 'Nombre' },
  { key: 'category', label: 'Categoría' },
  { key: 'geometry', label: 'Geometría' },
  { key: 'area', label: 'Superficie m²', numeric: true },
  { key: 'verification', label: 'Verificación' },
  { key: 'source', label: 'Fuente' },
];
const OPTIONAL_COLUMNS: Column[] = [
  { key: 'parentCategory', label: 'Categoría padre' },
  { key: 'container', label: 'Contenedor' },
  { key: 'floor', label: 'Piso' },
  { key: 'capturedAt', label: 'Fecha de captura' },
  { key: 'sourceRef', label: 'ID de origen' },
];

const expanded = ref(false);
const sortKey = ref<SortKey>('code');
const direction = ref<SortDirection>('asc');
const extra = ref<SortKey[]>([]);
const body = ref<HTMLElement | null>(null);

const columns = computed(() => [...DEFAULT_COLUMNS, ...OPTIONAL_COLUMNS.filter((c) => extra.value.includes(c.key))]);
const sorted = computed(() => sortRows(props.rows, sortKey.value, direction.value, props.index));
// Cada celda se formatea una sola vez por cambio de filas, orden o columnas
const view = computed(() => sorted.value.map((row) => ({ row, cells: columns.value.map((c) => display(row, c.key)) })));
// Un solo punto de tabulación en el cuerpo (fila seleccionada o primera); las flechas recorren el resto
const tabStop = computed(() => (sorted.value.some((r) => r.id === props.selectedId) ? props.selectedId : (sorted.value[0]?.id ?? null)));
const totals = computed(() => tableTotals(props.rows));
const filtered = computed(() => JSON.stringify(props.filters) !== JSON.stringify(NO_FILTERS));
const emptyCategory = computed(() => {
  const option = props.options.find((o) => o.code === props.filters.category);
  return option && option.count === 0 ? option : null;
});
const m2 = new Intl.NumberFormat('es-BO', { maximumFractionDigits: 1 });

function sortBy(key: SortKey): void {
  if (sortKey.value === key) direction.value = direction.value === 'asc' ? 'desc' : 'asc';
  else {
    sortKey.value = key;
    direction.value = 'asc';
  }
}

const ariaSort = (key: SortKey) => (sortKey.value !== key ? 'none' : direction.value === 'asc' ? 'ascending' : 'descending');

function display(row: SpatialElement, key: SortKey): string {
  if (key === 'area') {
    const area = availableArea(row);
    return area === null ? '' : m2.format(area);
  }
  if (key === 'capturedAt') return formatDate(row.capturedAt);
  const value = cellValue(row, key, props.index);
  return value === null ? '' : String(value);
}

function update(change: Partial<TableFilters>): void {
  emit('update:filters', { ...props.filters, ...change });
}

function onRowKey(event: KeyboardEvent, id: number): void {
  if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault();
    emit('select', id);
  } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault();
    const row = event.currentTarget as HTMLElement;
    const next = (event.key === 'ArrowDown' ? row.nextElementSibling : row.previousElementSibling) as HTMLElement | null;
    next?.focus();
  }
}

// La fila seleccionada desde otro origen se muestra solo si la tabla está abierta; no se abre sola
watch(
  [() => props.selectedId, expanded],
  async ([id, open]) => {
    if (!open || id === null) return;
    await nextTick();
    body.value?.querySelector<HTMLElement>(`tr[data-id="${id}"]`)?.scrollIntoView({ block: 'nearest' });
  },
);
</script>

<template>
  <section class="attribute-table" :class="{ expanded }" aria-label="Tabla de atributos">
    <div class="bar">
      <button type="button" class="toggle" :aria-expanded="expanded" aria-controls="attribute-body" @click="expanded = !expanded">
        <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" :class="{ flipped: expanded }">
          <path d="M7.4 15.4 12 10.8l4.6 4.6L18 14l-6-6-6 6Z" fill="currentColor" />
        </svg>
        Tabla de atributos
      </button>
      <span class="count">{{ rows.length }} de {{ total }} elementos<template v-if="filtered || hiddenByLayers"> (filtrados)</template></span>
    </div>

    <div v-if="expanded" id="attribute-body" class="body">
      <!-- Escape dentro de los filtros pertenece al control, no debe cerrar la ficha -->
      <div class="filters" @keydown.esc.stop>
        <label>
          <span>Texto</span>
          <input type="search" :value="filters.text" placeholder="Nombre, código o categoría" @input="update({ text: ($event.target as HTMLInputElement).value })" />
        </label>
        <label>
          <span>Categoría</span>
          <select :value="filters.category" @change="update({ category: ($event.target as HTMLSelectElement).value })">
            <option value="">Todas</option>
            <option v-for="o in options" :key="o.code" :value="o.code">{{ ' '.repeat(o.depth) }}{{ o.name }} ({{ o.count }})</option>
          </select>
        </label>
        <label>
          <span>Verificación</span>
          <select :value="filters.verification" @change="update({ verification: ($event.target as HTMLSelectElement).value as TableFilters['verification'] })">
            <option value="">Todas</option>
            <option value="verified">Verificados</option>
            <option value="unverified">Sin verificar</option>
          </select>
        </label>
        <label>
          <span>Geometría</span>
          <select :value="filters.geometry" @change="update({ geometry: ($event.target as HTMLSelectElement).value as TableFilters['geometry'] })">
            <option value="">Todas</option>
            <option value="located">Con ubicación</option>
            <option value="unlocated">Sin ubicación</option>
          </select>
        </label>
        <button v-if="filtered" type="button" @click="emit('update:filters', { ...NO_FILTERS })">Limpiar filtros</button>
        <details class="columns">
          <summary>Columnas</summary>
          <label v-for="c in OPTIONAL_COLUMNS" :key="c.key" class="check">
            <input v-model="extra" type="checkbox" :value="c.key" />
            {{ c.label }}
          </label>
        </details>
      </div>

      <div class="notes">
        <p v-if="hiddenByLayers" data-note="layers">
          {{ hiddenByLayers }} elementos de capas ocultas en el mapa no se listan.
          <button type="button" @click="emit('showAllLayers')">Mostrar todas las capas</button>
        </p>
        <p v-if="selectedId !== null && selectedExcluded" data-note="selected">El elemento seleccionado no cumple los filtros actuales.</p>
      </div>

      <div ref="body" class="scroll">
        <table v-if="rows.length">
          <thead>
            <tr>
              <th v-for="c in columns" :key="c.key" scope="col" :aria-sort="ariaSort(c.key)" :class="{ numeric: c.numeric }">
                <button type="button" class="sort" @click="sortBy(c.key)">
                  {{ c.label }}
                  <span aria-hidden="true">{{ sortKey === c.key ? (direction === 'asc' ? '▲' : '▼') : '' }}</span>
                </button>
              </th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="{ row, cells } in view"
              :key="row.id"
              :data-id="row.id"
              :tabindex="row.id === tabStop ? 0 : -1"
              :class="{ selected: row.id === selectedId }"
              :aria-current="row.id === selectedId ? 'true' : undefined"
              @click="emit('select', row.id)"
              @keydown="onRowKey($event, row.id)"
            >
              <td v-for="(c, i) in columns" :key="c.key" :class="{ numeric: c.numeric, empty: !cells[i] }">
                {{ cells[i] || 'Sin dato' }}
              </td>
            </tr>
          </tbody>
        </table>
        <div v-else class="empty-state" role="status">
          <p v-if="emptyCategory">Categoría definida, sin registros en {{ zoneName }}.</p>
          <p v-else>Ningún elemento cumple los filtros.</p>
          <button v-if="filtered" type="button" @click="emit('update:filters', { ...NO_FILTERS })">Limpiar filtros</button>
        </div>
      </div>

      <dl class="totals" aria-label="Totales">
        <div><dt>Elementos en {{ zoneName }}</dt><dd>{{ total }}</dd></div>
        <div><dt>Filas filtradas</dt><dd>{{ totals.rows }}</dd></div>
        <div><dt>Con superficie</dt><dd>{{ totals.withArea }}<template v-if="totals.withoutArea"> ({{ totals.withoutArea }} sin superficie, fuera de la suma)</template></dd></div>
        <div><dt>Suma de superficies de elementos filtrados</dt><dd data-total="area">{{ totals.withArea ? formatArea(totals.areaSum) : 'Sin superficies registradas' }}</dd></div>
      </dl>
    </div>
  </section>
</template>

<style scoped>
.attribute-table {
  display: flex;
  flex: none;
  flex-direction: column;
  min-height: 0;
  font-size: 13px;
  background: var(--surface);
  border-top: 1px solid var(--line);
}
.attribute-table.expanded {
  height: 40vh;
}
.bar {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 4px 10px;
}
.toggle {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 5px 10px;
  box-shadow: none;
}
.flipped {
  transform: rotate(180deg);
}
.count {
  color: var(--ink-soft);
}
.body {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 6px;
  min-height: 0;
  padding: 0 10px 8px;
}
.filters {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 8px 12px;
}
.filters label {
  display: grid;
  gap: 2px;
  font-size: 12px;
  color: var(--ink-soft);
}
.filters input[type='search'],
.filters select {
  max-width: 260px;
  padding: 5px 6px;
  font: inherit;
  font-size: 13px;
  color: var(--ink);
  border: 1px solid var(--line);
  border-radius: 5px;
}
.filters :focus-visible,
tr:focus-visible,
summary:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 1px;
}
.columns {
  position: relative;
  align-self: center;
}
.columns summary {
  color: var(--ink-soft);
  cursor: pointer;
}
.columns[open] {
  display: grid;
  gap: 4px;
  padding: 6px 8px;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 6px;
}
.filters .check {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--ink);
}
.notes p {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin: 0;
  color: var(--warning);
}
.notes button {
  padding: 3px 8px;
  font-size: 12px;
}
.scroll {
  flex: 1;
  min-height: 0;
  overflow: auto;
  border: 1px solid var(--line);
  border-radius: 6px;
}
table {
  width: 100%;
  border-collapse: collapse;
  white-space: nowrap;
}
th {
  position: sticky;
  top: 0;
  z-index: 1;
  padding: 0;
  text-align: left;
  background: #f1f3f5;
  border-bottom: 1px solid var(--line);
}
.sort {
  display: flex;
  gap: 4px;
  width: 100%;
  padding: 6px 8px;
  font-size: 12px;
  font-weight: 600;
  background: none;
  border: 0;
  border-radius: 0;
  box-shadow: none;
}
th.numeric .sort {
  justify-content: flex-end;
}
td {
  max-width: 320px;
  padding: 5px 8px;
  overflow: hidden;
  text-overflow: ellipsis;
  border-bottom: 1px solid #eceff2;
}
td.numeric {
  text-align: right;
  font-variant-numeric: tabular-nums;
}
td.empty {
  color: var(--ink-soft);
  font-style: italic;
}
tbody tr {
  cursor: pointer;
}
tbody tr:hover {
  background: #f6f8fb;
}
tr.selected {
  background: #fff1dc;
  box-shadow: inset 3px 0 0 #ff8f00;
}
tr.selected:hover {
  background: #ffe8c7;
}
.empty-state {
  display: grid;
  justify-items: center;
  gap: 8px;
  padding: 20px;
  color: var(--ink-soft);
}
.empty-state p {
  margin: 0;
}
.totals {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 20px;
  margin: 0;
}
.totals div {
  display: flex;
  gap: 6px;
}
.totals dt {
  color: var(--ink-soft);
}
.totals dd {
  margin: 0;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
@media (max-width: 720px) {
  .attribute-table.expanded {
    height: 45vh;
  }
}
</style>
