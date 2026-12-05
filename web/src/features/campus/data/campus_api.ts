// Operaciones de /api/infraestructura/ que usa el visor; el transporte es el de core/api_client.ts.
import { ApiError, type ApiClient } from '../../../core/api_client';
import type { CampusCatalog } from '../domain/catalog';
import {
  parseCategories,
  parseElements,
  parsePaths,
  parseSedes,
  parseZones,
  type Category,
  type Parsed,
  type Sede,
  type Zone,
} from '../domain/models';
import { parseMaintenance, type MaintenanceAccess } from '../domain/maintenance';
import { parseServices, parseUnits, type Service, type Unit } from '../domain/relations';

const BASE = '/api/infraestructura/';
// Máximo que admite el backend: normalmente una sola página por predio
const PAGE_SIZE = 1000;

export interface CampusApi {
  zones(signal?: AbortSignal): Promise<Parsed<Zone>>;
  sedes(signal?: AbortSignal): Promise<Sede[]>;
  categories(signal?: AbortSignal): Promise<Category[]>;
  // Todas las unidades con sus ubicaciones (inventario pequeño: se piden una vez)
  units(signal?: AbortSignal): Promise<Unit[]>;
  services(zone: string, signal?: AbortSignal): Promise<Service[]>;
  catalog(zone: Zone, signal?: AbortSignal): Promise<CampusCatalog>;
  // Lectura de capacidades de la sesión de Django (cookie del mismo origen); nunca escribe
  maintenance(signal?: AbortSignal): Promise<MaintenanceAccess>;
}

function parseOrFail<T>(parse: () => T): T {
  try {
    return parse();
  } catch {
    throw new ApiError('invalid-response', 'La respuesta no tiene el formato esperado.');
  }
}

// Une las páginas sin repetir ids y descarta registros de otra zona (no se mezclan predios)
function merge<T extends { id: number; zone: string }>(pages: unknown[], zone: string, parse: (page: unknown) => Parsed<T>) {
  const byId = new Map<number, T>();
  let rejected = 0;
  for (const page of pages) {
    const parsed = parseOrFail(() => parse(page));
    rejected += parsed.rejected;
    for (const item of parsed.items) {
      if (item.zone !== zone) rejected += 1;
      else if (!byId.has(item.id)) byId.set(item.id, item);
    }
  }
  return { items: [...byId.values()], rejected };
}

export function createCampusApi(client: ApiClient): CampusApi {
  const all = (resource: string, zone: string, signal?: AbortSignal) =>
    client.getAllPages(`${BASE}${resource}/`, { params: { zona: zone, page_size: PAGE_SIZE }, signal });

  return {
    async zones(signal) {
      const body = await client.getJson(`${BASE}zonas/`, { signal });
      return parseOrFail(() => parseZones(body));
    },
    async sedes(signal) {
      const body = await client.getJson(`${BASE}sedes/`, { signal });
      return parseOrFail(() => parseSedes(body));
    },
    async categories(signal) {
      const body = await client.getJson(`${BASE}categorias/`, { signal });
      return parseOrFail(() => parseCategories(body));
    },
    async units(signal) {
      const pages = await client.getAllPages(`${BASE}unidades/`, { params: { page_size: PAGE_SIZE }, signal });
      return parseOrFail(() => parseUnits(pages));
    },
    async services(zone, signal) {
      const pages = await all('servicios', zone, signal);
      // Un servicio de otra zona no se vincula a este predio
      return parseOrFail(() => parseServices(pages)).filter((s) => s.zone === zone);
    },
    async catalog(zone, signal) {
      const [elementPages, pathPages] = await Promise.all([
        all('elementos', zone.code, signal),
        all('senderos', zone.code, signal),
      ]);
      const elements = merge(elementPages, zone.code, parseElements);
      const paths = merge(pathPages, zone.code, parsePaths);
      return { zone, elements: elements.items, paths: paths.items, rejected: elements.rejected + paths.rejected };
    },
    async maintenance(signal) {
      return parseMaintenance(await client.getJson(`${BASE}capacidades/`, { signal }));
    },
  };
}
