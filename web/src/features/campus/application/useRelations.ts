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

  async function loadUnits(): Promise<void> {
    if (units.value.status === 'loading' || units.value.status === 'ready') return;
    units.value = { status: 'loading', data: [] };
    try {
      units.value = { status: 'ready', data: await api.units() };
    } catch {
      units.value = { status: 'error', data: [] };
    }
  }

  async function loadServices(zone: string): Promise<void> {
    const current = services.value[zone]?.status;
    if (current === 'loading' || current === 'ready') return;
    services.value = { ...services.value, [zone]: { status: 'loading', data: [] } };
    let slot: Slot<Service[]>;
    try {
      slot = { status: 'ready', data: await api.services(zone) };
    } catch {
      slot = { status: 'error', data: [] };
    }
    services.value = { ...services.value, [zone]: slot };
  }

  // Lo necesario para la ficha de un elemento de esa zona; lo ya cargado no se vuelve a pedir
  function ensure(zone: string): Promise<unknown> {
    return Promise.all([loadUnits(), loadServices(zone)]);
  }

  const servicesFor = (zone: string): Slot<Service[]> => services.value[zone] ?? { status: 'idle', data: [] };

  return { units, servicesFor, ensure };
}

export type RelationsState = ReturnType<typeof useRelations>;
