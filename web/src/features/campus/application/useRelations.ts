// Unidades y servicios vinculados, en memoria: se piden una vez (unidades) o una vez por predio (servicios).
// Un fallo solo afecta a su sección de la ficha; el mapa y los datos principales siguen disponibles.
import { shallowRef } from 'vue';
import type { CampusApi } from '../data/campus_api';
import type { Service, Unit } from '../domain/relations';

export type LoadStatus = 'idle' | 'loading' | 'ready' | 'error';

interface Slot<T> {
  status: LoadStatus;
  data: T;
}

export function useRelations(api: Pick<CampusApi, 'units' | 'services'>) {
  const units = shallowRef<Slot<Unit[]>>({ status: 'idle', data: [] });
  const services = shallowRef<Record<string, Slot<Service[]>>>({});
  // Cambia con cada invalidación: una respuesta anterior no pisa el estado nuevo
  let epoch = 0;

  async function loadUnits(): Promise<void> {
    if (units.value.status === 'loading' || units.value.status === 'ready') return;
    units.value = { status: 'loading', data: [] };
    const started = epoch;
    let slot: Slot<Unit[]>;
    try {
      slot = { status: 'ready', data: await api.units() };
    } catch {
      slot = { status: 'error', data: [] };
    }
    if (started === epoch) units.value = slot;
  }

  async function loadServices(zone: string): Promise<void> {
    const current = services.value[zone]?.status;
    if (current === 'loading' || current === 'ready') return;
    services.value = { ...services.value, [zone]: { status: 'loading', data: [] } };
    const started = epoch;
    let slot: Slot<Service[]>;
    try {
      slot = { status: 'ready', data: await api.services(zone) };
    } catch {
      slot = { status: 'error', data: [] };
    }
    if (started === epoch) services.value = { ...services.value, [zone]: slot };
  }

  // Lo necesario para la ficha de un elemento de esa zona; lo ya cargado no se vuelve a pedir
  function ensure(zone: string): Promise<unknown> {
    return Promise.all([loadUnits(), loadServices(zone)]);
  }

  const servicesFor = (zone: string): Slot<Service[]> => services.value[zone] ?? { status: 'idle', data: [] };

  // Tras «Actualizar datos»: la próxima ficha vuelve a pedir unidades y servicios
  function invalidate(): void {
    epoch += 1;
    units.value = { status: 'idle', data: [] };
    services.value = {};
  }

  return { units, servicesFor, ensure, invalidate };
}

export type RelationsState = ReturnType<typeof useRelations>;
