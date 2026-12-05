// Acceso al mantenimiento SIG: se consulta al arrancar y con «Actualizar datos». Ante cualquier fallo queda cerrado.
import { shallowRef } from 'vue';
import type { CampusApi } from '../data/campus_api';
import { CLOSED, type MaintenanceAccess } from '../domain/maintenance';

export function useMaintenance(api: Pick<CampusApi, 'maintenance'>) {
  const access = shallowRef<MaintenanceAccess>(CLOSED);
  // Solo publica la consulta más reciente (arranque y «Actualizar datos» pueden cruzarse)
  let latest = 0;

  async function load(): Promise<void> {
    const id = ++latest;
    let next = CLOSED;
    try {
      next = await api.maintenance();
    } catch {
      // Ante un fallo, cerrado: el enlace nunca se muestra sin confirmación del backend
    }
    if (id === latest) access.value = next;
  }

  return { access, load };
}

export type MaintenanceState = ReturnType<typeof useMaintenance>;
