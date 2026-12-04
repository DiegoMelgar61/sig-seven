// Capacidades de mantenimiento informadas por el backend. Solo deciden qué enlaces mostrar:
// el Admin de Django vuelve a exigir sesión y permisos en cada solicitud.

export interface MaintenanceAccess {
  available: boolean;
  adminUrl: string | null;
  canAdd: boolean;
  canChange: boolean;
}

export const CLOSED: MaintenanceAccess = { available: false, adminUrl: null, canAdd: false, canChange: false };

// Solo se aceptan rutas del Admin del mismo origen; cualquier otra forma deja el mantenimiento cerrado
const ADMIN_PATH = /^\/admin\/[\w/-]*\/$/;

export function parseMaintenance(body: unknown): MaintenanceAccess {
  const m = (body as { maintenance?: Record<string, unknown> } | null)?.maintenance;
  if (!m || m.available !== true || typeof m.admin_url !== 'string' || !ADMIN_PATH.test(m.admin_url)) return CLOSED;
  return { available: true, adminUrl: m.admin_url, canAdd: m.can_add_element === true, canChange: m.can_change_element === true };
}

// Formulario de edición del Admin para un elemento ya registrado
export const changeUrl = (access: MaintenanceAccess, id: number): string | null =>
  access.canChange && access.adminUrl ? `${access.adminUrl}${id}/change/` : null;
