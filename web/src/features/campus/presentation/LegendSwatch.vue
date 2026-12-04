<script setup lang="ts">
// Muestra de simbología con los mismos colores que las capas del mapa.
import { computed } from 'vue';
import type { GeometryKind } from '../domain/classification';
import { COLORS, groupStyle, ROAD } from './map/layers';

const props = defineProps<{ kind: GeometryKind | 'path' | 'boundary'; group?: string; pathType?: string }>();

const style = computed(() => {
  if (props.kind === 'boundary') return { borderColor: COLORS.boundary };
  if (props.kind === 'path') return { borderColor: props.pathType === ROAD ? COLORS.road : COLORS.footpath };
  const s = groupStyle(props.group ?? '');
  if (props.kind === 'point') return { background: s.point };
  if (props.kind === 'line') return { borderColor: s.outline };
  return { background: s.fill, borderColor: s.outline };
});
const variant = computed(() => (props.kind === 'path' ? (props.pathType === ROAD ? 'road' : 'footpath') : props.kind));
</script>

<template>
  <span class="swatch" :class="variant" :style="style" aria-hidden="true"></span>
</template>

<style scoped>
.swatch {
  display: inline-block;
  flex: none;
  width: 16px;
  height: 12px;
}
.area {
  border: 1.5px solid;
  border-radius: 2px;
}
.point {
  width: 10px;
  height: 10px;
  margin: 0 3px;
  border: 1.5px solid #fff;
  border-radius: 50%;
  box-shadow: 0 0 0 1px rgb(0 0 0 / 0.25);
}
.line,
.boundary,
.road,
.footpath {
  height: 0;
  border-top: 2px solid;
}
.road {
  border-top-width: 5px;
  border-radius: 3px;
  opacity: 0.8;
}
.footpath {
  border-top-style: dashed;
}
</style>
