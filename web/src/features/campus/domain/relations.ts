// Relaciones institucionales y servicios de un elemento. Solo vínculos explícitos de la API (element_id), nunca por cercanía.

export interface UnitLocation {
  elementId: number;
  zone: string;
  role: string;
  reference: string;
}

export interface Unit {
  id: number;
  code: string;
  name: string;
  unitType: string;
  locations: UnitLocation[];
  verificationStatus: string;
}

export interface Service {
  id: number;
  elementId: number;
  zone: string;
  category: string;
  categoryName: string;
  // Vacío si no está registrado: no se muestra un horario
  schedule: string;
}

export interface ElementUnit {
  unit: Unit;
  location: UnitLocation;
}

type Json = Record<string, unknown>;
const isObject = (value: unknown): value is Json => typeof value === 'object' && value !== null && !Array.isArray(value);
const text = (value: unknown): string => (typeof value === 'string' ? value : '');
const validId = (value: unknown): value is number => Number.isInteger(value);

// Página de DRF ({results: [...]}) o lista simple
function results(page: unknown): unknown[] {
  if (Array.isArray(page)) return page;
  if (isObject(page) && Array.isArray(page.results)) return page.results;
  throw new TypeError('Se esperaba una lista de resultados.');
}

export function parseUnits(pages: unknown[]): Unit[] {
  return pages.flatMap(results).flatMap((item) => {
    if (!isObject(item) || !validId(item.id)) return [];
    const locations = (Array.isArray(item.locations) ? item.locations : []).flatMap((l) =>
      isObject(l) && validId(l.element_id)
        ? [{ elementId: l.element_id, zone: text(l.zone), role: text(l.role), reference: text(l.reference) }]
        : [],
    );
    return [{
      id: item.id,
      code: text(item.code),
      name: text(item.name) || text(item.code),
      unitType: text(item.unit_type),
      locations,
      verificationStatus: text(item.verification_status),
    }];
  });
}

export function parseServices(pages: unknown[]): Service[] {
  return pages.flatMap(results).flatMap((item) =>
    isObject(item) && validId(item.id) && validId(item.element_id)
      ? [{
          id: item.id,
          elementId: item.element_id,
          zone: text(item.zone),
          category: text(item.category),
          categoryName: text(item.category_name) || text(item.category),
          schedule: text(item.schedule).trim(),
        }]
      : [],
  );
}

export function unitsOf(elementId: number, units: readonly Unit[]): ElementUnit[] {
  return units.flatMap((unit) => unit.locations.filter((l) => l.elementId === elementId).map((location) => ({ unit, location })));
}

export function servicesOf(elementId: number, services: readonly Service[]): Service[] {
  return services.filter((s) => s.elementId === elementId);
}
