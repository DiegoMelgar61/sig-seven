<script setup lang="ts">
// Panel lateral de capas: grupos temáticos, categorías, circulación y leyenda. Solo emite cambios de visibilidad;
// nunca altera el catálogo. En pantallas estrechas se abre sobre el mapa y se cierra sin redimensionarlo.
import { computed, nextTick, ref } from 'vue';
import type { PathTypeCount, ThemeGroup } from '../domain/classification';
import type { Legend, LayerVisibility, VisibilityKey } from '../domain/layer_filters';
import LegendSwatch from './LegendSwatch.vue';
import MapLegend from './MapLegend.vue';
import { pathName } from './map/layers';

const props = defineProps<{
  groups: ThemeGroup[];
  paths: PathTypeCount[];
  visibility: LayerVisibility;
  legend: Legend;
  unverified: number;
  total: number;
}>();
const emit = defineEmits<{ toggle: [key: VisibilityKey, code: string]; showAll: [] }>();

const NARROW = '(max-width: 720px)';
const open = ref(!(window.matchMedia?.(NARROW).matches ?? false));
const openButton = ref<HTMLButtonElement | null>(null);
const closeButton = ref<HTMLButtonElement | null>(null);

// El botón pulsado desaparece: el foco pasa al que lo reemplaza
async function setOpen(value: boolean): Promise<void> {
  open.value = value;
  await nextTick();
  (value ? closeButton : openButton).value?.focus();
}

const anyHidden = computed(
  () => props.visibility.hiddenGroups.size + props.visibility.hiddenCategories.size + props.visibility.hiddenPaths.size > 0,
);
const drawnOf = (group: ThemeGroup) => {
  const drawn = { area: 0, line: 0, point: 0 };
  for (const c of group.categories) for (const [k, n] of Object.entries(c.drawn)) drawn[k as keyof typeof drawn] += n;
  return drawn;
};
// Forma de la muestra del grupo: la de su geometría dibujada predominante
const groupKind = (group: ThemeGroup) => {
  const drawn = drawnOf(group);
  return drawn.point > drawn.area && drawn.point >= drawn.line ? 'point' : drawn.line > drawn.area ? 'line' : 'area';
};
// Registros sin geometría: cuentan en el catálogo, pero no se dibujan
const unlocated = (group: ThemeGroup) => {
  const drawn = drawnOf(group);
  return group.count - drawn.area - drawn.line - drawn.point;
};
const partiallyHidden = (group: ThemeGroup) =>
  !props.visibility.hiddenGroups.has(group.code) && group.categories.some((c) => props.visibility.hiddenCategories.has(c.code));
</script>

<template>
  <aside class="layer-panel" :class="{ open }" aria-label="Capas y leyenda">
    <div class="rail">
      <button
        ref="openButton"
        type="button"
        class="icon-button"
        :aria-expanded="open"
        aria-label="Mostrar capas y leyenda"
        title="Capas y leyenda"
        @click="setOpen(true)"
      >
        <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
          <path d="M12 3 2 8l10 5 10-5-10-5Zm-7.6 8.8L2 13l10 5 10-5-2.4-1.2L12 15.6l-7.6-3.8Zm0 5L2 18l10 5 10-5-2.4-1.2L12 20.6l-7.6-3.8Z" fill="currentColor" />
        </svg>
      </button>
    </div>
    <div v-if="open" id="layer-panel-body" class="panel-body">
      <header>
        <h2>Capas</h2>
        <button
          ref="closeButton"
          type="button"
          class="icon-button"
          aria-expanded="true"
          aria-label="Ocultar capas y leyenda"
          title="Ocultar panel"
          @click="setOpen(false)"
        >
          <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
            <path d="M15.4 5.4 14 4l-8 8 8 8 1.4-1.4L8.8 12l6.6-6.6Z" fill="currentColor" />
          </svg>
        </button>
      </header>

      <section aria-labelledby="themes-title">
        <h3 id="themes-title">Infraestructura</h3>
        <p v-if="groups.length === 0" class="empty">Este campus no tiene elementos cargados.</p>
        <ul class="groups">
          <li v-for="group in groups" :key="group.code" :data-group="group.code">
            <label class="row">
              <input
                type="checkbox"
                :checked="!visibility.hiddenGroups.has(group.code)"
                :indeterminate="partiallyHidden(group)"
                @change="emit('toggle', 'hiddenGroups', group.code)"
              />
              <LegendSwatch :kind="groupKind(group)" :group="group.code" />
              <span class="name">{{ group.name }}</span>
              <span class="count">{{ group.count }}</span>
            </label>
            <p v-if="unlocated(group) > 0" class="unlocated">{{ unlocated(group) }} sin ubicación en el mapa</p>
            <details v-if="group.categories.length > 1">
              <summary>{{ group.categories.length }} categorías</summary>
              <ul>
                <li v-for="category in group.categories" :key="category.code" :data-category="category.code">
                  <label class="row">
                    <input
                      type="checkbox"
                      :checked="!visibility.hiddenCategories.has(category.code)"
                      :disabled="visibility.hiddenGroups.has(group.code)"
                      @change="emit('toggle', 'hiddenCategories', category.code)"
                    />
                    <span class="name">{{ category.name }}</span>
                    <span class="count">{{ category.count }}</span>
                  </label>
                </li>
              </ul>
            </details>
          </li>
        </ul>
      </section>

      <section v-if="paths.length" aria-labelledby="paths-title">
        <h3 id="paths-title">Circulación</h3>
        <ul class="groups">
          <li v-for="path in paths" :key="path.type" :data-path="path.type">
            <label class="row">
              <input type="checkbox" :checked="!visibility.hiddenPaths.has(path.type)" @change="emit('toggle', 'hiddenPaths', path.type)" />
              <LegendSwatch kind="path" :path-type="path.type" />
              <span class="name">{{ pathName(path.type) }}</span>
              <span class="count">{{ path.count }}</span>
            </label>
          </li>
        </ul>
      </section>

      <button type="button" class="show-all" :disabled="!anyHidden" @click="emit('showAll')">Mostrar todo</button>

      <MapLegend :legend="legend" :unverified="unverified" :total="total" />
    </div>
  </aside>
</template>

<style scoped>
.layer-panel {
  position: relative;
  display: flex;
  flex: none;
  height: 100%;
  background: var(--surface);
  border-right: 1px solid var(--line);
}
.rail {
  display: flex;
  justify-content: center;
  width: 44px;
  padding-top: 10px;
}
.open .rail {
  display: none;
}
.icon-button {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  padding: 0;
}
.panel-body {
  display: flex;
  flex-direction: column;
  gap: 14px;
  width: 300px;
  padding: 10px 14px 16px;
  overflow-y: auto;
  background: var(--surface);
}
header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
h2 {
  margin: 0;
  font-size: 16px;
}
h3 {
  margin: 0 0 6px;
  font-size: 13px;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--ink-soft);
}
ul {
  margin: 0;
  padding: 0;
  list-style: none;
}
.groups {
  display: grid;
  gap: 4px;
}
.row {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 30px;
  font-size: 14px;
  cursor: pointer;
}
.row input {
  margin: 0;
}
.name {
  min-width: 0;
  overflow-wrap: anywhere;
}
.count {
  margin-left: auto;
  font-size: 13px;
  color: var(--ink-soft);
  font-variant-numeric: tabular-nums;
}
details {
  margin: 0 0 4px 22px;
  font-size: 13px;
}
summary {
  color: var(--ink-soft);
  cursor: pointer;
}
details .row {
  min-height: 26px;
  font-size: 13px;
}
.unlocated {
  margin: -4px 0 4px 22px;
  font-size: 12px;
  color: var(--ink-soft);
}
.empty {
  margin: 0;
  font-size: 13px;
  color: var(--ink-soft);
}
.show-all {
  align-self: flex-start;
}
.show-all:disabled {
  cursor: default;
  opacity: 0.55;
}
/* Pantalla estrecha: el carril queda fijo y el panel se abre encima del mapa sin cambiar su tamaño */
@media (max-width: 720px) {
  .open .rail {
    display: flex;
  }
  .panel-body {
    position: absolute;
    inset: 0 auto 0 0;
    z-index: 6;
    width: min(320px, calc(100vw - 48px));
    box-shadow: 4px 0 16px rgb(0 0 0 / 0.18);
  }
}
</style>
