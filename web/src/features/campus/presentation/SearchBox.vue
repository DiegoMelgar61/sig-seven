<script setup lang="ts">
// Buscador del encabezado (combobox ARIA): flechas para recorrer, Enter para elegir y Escape para cerrar.
import { computed, ref, watch } from 'vue';
import { MAX_RESULTS, type SearchResult, type SearchState } from '../application/useSearch';
import { geometryLabel } from '../domain/format';
import { isUnnamed } from '../domain/labels';

const props = defineProps<{ search: SearchState; activeZone: string }>();
const emit = defineEmits<{ pick: [result: SearchResult] }>();
const { query, allCampuses, results, loading, failedZones, retry } = props.search;

const root = ref<HTMLElement | null>(null);
const open = ref(false);
const cursor = ref(-1);
const shown = computed(() => results.value.slice(0, MAX_RESULTS));
const typed = computed(() => query.value.trim() !== '');
const expanded = computed(() => open.value && typed.value);
const optionId = (i: number) => `search-option-${i}`;

watch(shown, () => (cursor.value = -1));

function choose(result: SearchResult): void {
  open.value = false;
  emit('pick', result);
}

function onKey(event: KeyboardEvent): void {
  const count = shown.value.length;
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault();
    open.value = true;
    if (count === 0) return;
    const step = event.key === 'ArrowDown' ? 1 : -1;
    cursor.value = (cursor.value + step + count) % count;
    document.getElementById(optionId(cursor.value))?.scrollIntoView({ block: 'nearest' });
  } else if (event.key === 'Enter' && expanded.value) {
    const result = shown.value[cursor.value] ?? (count === 1 ? shown.value[0] : undefined);
    if (result) {
      event.preventDefault();
      choose(result);
    }
  } else if (event.key === 'Escape' && expanded.value) {
    // Escape cierra primero la lista; la ficha no debe cerrarse con la misma tecla
    event.preventDefault();
    open.value = false;
    cursor.value = -1;
  }
}

// El foco salió del buscador (no a uno de sus resultados): se cierra la lista
function onFocusOut(event: FocusEvent): void {
  if (!root.value?.contains(event.relatedTarget as Node | null)) open.value = false;
}

const title = (r: SearchResult) => (isUnnamed(r.element.name) ? `${r.element.categoryName || 'Elemento'} sin nombre` : r.element.name);
</script>

<template>
  <div ref="root" class="search" @focusout="onFocusOut">
    <label class="sr-only" for="search-input">Buscar infraestructura</label>
    <input
      id="search-input"
      v-model="query"
      type="search"
      role="combobox"
      autocomplete="off"
      placeholder="Buscar edificio, código o categoría"
      aria-controls="search-results"
      aria-autocomplete="list"
      :aria-expanded="expanded"
      :aria-activedescendant="cursor >= 0 ? optionId(cursor) : undefined"
      @focus="open = true"
      @input="open = true"
      @keydown="onKey"
    />
    <label class="scope">
      <input v-model="allCampuses" type="checkbox" />
      Buscar en todos los campus
    </label>

    <div v-if="expanded" class="popup">
      <p v-if="allCampuses && loading" class="state" role="status"><span class="spinner" aria-hidden="true"></span> Cargando otros campus…</p>
      <p v-if="allCampuses && failedZones.length" class="state error" role="status">
        No se pudieron cargar {{ failedZones.length }} campus.
        <button type="button" @click="retry">Reintentar</button>
      </p>
      <ul v-if="shown.length" id="search-results" role="listbox" aria-label="Resultados de búsqueda">
        <li
          v-for="(r, i) in shown"
          :id="optionId(i)"
          :key="`${r.zone}-${r.element.id}`"
          role="option"
          :aria-selected="i === cursor"
          :class="{ active: i === cursor }"
          @mousedown.prevent
          @click="choose(r)"
        >
          <span class="name">{{ title(r) }}</span>
          <span class="meta">
            <span class="mono">{{ r.element.code }}</span> · {{ r.element.categoryName || 'Sin categoría' }} ·
            <span :class="{ other: r.zone !== activeZone }">{{ r.zone === activeZone ? r.zoneName : `Ver en ${r.zoneName}` }}</span>
            <template v-if="!r.element.geometry"> · {{ geometryLabel(null) }}</template>
          </span>
        </li>
      </ul>
      <p v-else-if="!loading" id="search-results" class="state" role="status">Sin resultados para «{{ query.trim() }}».</p>
      <p v-if="results.length > MAX_RESULTS" class="state">Se muestran {{ MAX_RESULTS }} de {{ results.length }}; precise la búsqueda.</p>
    </div>
  </div>
</template>

<style scoped>
.search {
  position: relative;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 12px;
  min-width: 0;
}
input[type='search'] {
  width: min(320px, 100%);
  padding: 7px 10px;
  font: inherit;
  font-size: 14px;
  border: 1px solid var(--line);
  border-radius: 6px;
}
input:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 1px;
}
.scope {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--ink-soft);
}
.popup {
  position: absolute;
  top: calc(100% + 4px);
  left: 0;
  z-index: 20;
  width: min(420px, calc(100vw - 32px));
  max-height: 60vh;
  overflow-y: auto;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 8px;
  box-shadow: 0 6px 20px rgb(0 0 0 / 0.16);
}
ul {
  margin: 0;
  padding: 4px 0;
  list-style: none;
}
li {
  display: grid;
  gap: 2px;
  padding: 7px 12px;
  cursor: pointer;
}
li:hover,
li.active {
  background: #eef3fb;
}
li.active {
  box-shadow: inset 3px 0 0 var(--accent);
}
.name {
  font-size: 14px;
}
.meta {
  font-size: 12px;
  color: var(--ink-soft);
}
.other {
  font-weight: 600;
  color: var(--brand);
}
.mono {
  font-family: ui-monospace, 'Cascadia Mono', Consolas, monospace;
}
.state {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin: 0;
  padding: 8px 12px;
  font-size: 13px;
  color: var(--ink-soft);
}
.state.error {
  color: var(--error);
}
.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}
</style>
