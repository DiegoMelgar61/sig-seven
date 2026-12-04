<script setup lang="ts">
// Selector de predio armado desde /zonas/ y agrupado por sede: no conoce códigos fijos.
import { computed } from 'vue';
import type { Sede, Zone } from '../domain/models';

const props = defineProps<{ zones: Zone[]; sedes: Sede[]; modelValue: string; inputId: string }>();
const emit = defineEmits<{ select: [code: string] }>();

const groups = computed(() => {
  const sedeOf = new Map(props.sedes.flatMap((s) => s.zones.map((code) => [code, s] as const)));
  const result = new Map<string, Zone[]>();
  for (const zone of props.zones) {
    const label = sedeOf.get(zone.code)?.name || zone.campus || 'Otros predios';
    result.set(label, [...(result.get(label) ?? []), zone]);
  }
  return [...result].map(([label, zones]) => ({ label, zones }));
});

function onChange(event: Event): void {
  const target = event.target as HTMLSelectElement;
  const code = target.value;
  // El valor visible lo decide el estado: si el predio no se abre, el selector vuelve al activo
  target.value = props.modelValue;
  if (code) emit('select', code);
}
</script>

<template>
  <div class="campus-picker">
    <label :for="inputId">Campus</label>
    <select :id="inputId" :value="modelValue" @change="onChange">
      <option value="" disabled>Elija un campus…</option>
      <optgroup v-for="group in groups" :key="group.label" :label="group.label">
        <option v-for="zone in group.zones" :key="zone.code" :value="zone.code">{{ zone.name }}</option>
      </optgroup>
    </select>
  </div>
</template>

<style scoped>
.campus-picker {
  display: flex;
  align-items: center;
  gap: 8px;
}
label {
  font-size: 13px;
  font-weight: 600;
  color: var(--ink-soft);
}
select {
  min-width: 220px;
  max-width: 100%;
  padding: 7px 10px;
  font: inherit;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 6px;
}
select:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 1px;
}
</style>
