<script setup lang="ts">
// Leyenda dinámica: solo lo que el mapa dibuja ahora en el campus activo.
import { computed } from 'vue';
import type { Legend } from '../domain/layer_filters';
import LegendSwatch from './LegendSwatch.vue';
import { pathName } from './map/layers';

const props = defineProps<{ legend: Legend; unverified: number; total: number }>();

const provenance = computed(() => {
  if (props.total === 0) return '';
  if (props.unverified === props.total) return 'Todos los registros son provisionales: importados y sin verificación en campo.';
  if (props.unverified > 0) return `${props.unverified} de ${props.total} registros son provisionales (sin verificación en campo).`;
  return 'Todos los registros están verificados en campo.';
});
</script>

<template>
  <section class="legend" aria-labelledby="legend-title">
    <h3 id="legend-title">Leyenda</h3>
    <ul>
      <li><LegendSwatch kind="boundary" /><span>Límite del campus</span></li>
      <li v-for="group in legend.groups" :key="group.code" :data-group="group.code">
        <span class="swatches"><LegendSwatch v-for="kind in group.kinds" :key="kind" :kind="kind" :group="group.code" /></span>
        <span>{{ group.name }}</span>
        <span class="count">{{ group.count }}</span>
      </li>
      <li v-for="path in legend.paths" :key="path.type" :data-path="path.type">
        <LegendSwatch kind="path" :path-type="path.type" />
        <span>{{ pathName(path.type) }}</span>
        <span class="count">{{ path.count }}</span>
      </li>
    </ul>
    <p v-if="legend.groups.length + legend.paths.length === 0" class="note">No hay capas visibles.</p>
    <p v-if="provenance" class="note provisional">{{ provenance }}</p>
  </section>
</template>

<style scoped>
h3 {
  margin: 0 0 6px;
  font-size: 13px;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--ink-soft);
}
ul {
  display: grid;
  gap: 6px;
  margin: 0;
  padding: 0;
  list-style: none;
  font-size: 13px;
}
li {
  display: flex;
  align-items: center;
  gap: 8px;
}
.swatches {
  display: inline-flex;
  align-items: center;
  gap: 2px;
}
.count {
  margin-left: auto;
  color: var(--ink-soft);
  font-variant-numeric: tabular-nums;
}
.note {
  margin: 8px 0 0;
  font-size: 12px;
  color: var(--ink-soft);
}
.provisional {
  color: var(--warning);
}
</style>
