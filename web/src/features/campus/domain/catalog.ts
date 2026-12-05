// Catálogo cargado de un predio y su resumen (conteos, atribución y carácter provisional).
import { VERIFIED, type CampusPath, type SpatialElement, type Zone } from './models';

export interface CampusCatalog {
  zone: Zone;
  elements: SpatialElement[];
  paths: CampusPath[];
  // Registros descartados por forma inválida (aviso de datos, no error)
  rejected: number;
}

export interface CatalogSummary {
  elements: number;
  located: number;
  paths: number;
  // Registros con procedencia: la zona, sus elementos y sus senderos
  records: number;
  unverified: number;
  attributions: string[];
}

export function summarize(catalog: CampusCatalog): CatalogSummary {
  const records = [catalog.zone, ...catalog.elements, ...catalog.paths];
  const attributions = new Set(records.map((r) => r.provenance.attribution).filter(Boolean));
  return {
    elements: catalog.elements.length,
    located: catalog.elements.filter((e) => e.geometry !== null).length,
    paths: catalog.paths.length,
    records: records.length,
    unverified: records.filter((r) => r.provenance.verificationStatus !== VERIFIED).length,
    attributions: [...attributions],
  };
}
