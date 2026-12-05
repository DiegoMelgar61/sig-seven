// Formato de valores para ficha y tabla. Las etiquetas de códigos repiten las de backend/infraestructura/models.py.
import { VERIFIED, type Geometry } from './models';

const decimal1 = new Intl.NumberFormat('es-BO', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const decimal2 = new Intl.NumberFormat('es-BO', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const decimal6 = new Intl.NumberFormat('es-BO', { minimumFractionDigits: 6, maximumFractionDigits: 6 });
// Fecha en hora de Bolivia, independiente de la zona del navegador
const dateFormat = new Intl.DateTimeFormat('es-BO', { day: '2-digit', month: '2-digit', year: 'numeric', timeZone: 'America/La_Paz' });

export const formatArea = (m2: number) => `${decimal1.format(m2)} m²`;
export const formatHectares = (m2: number) => `${decimal2.format(m2 / 10000)} ha`;
export const formatCoordinate = (value: number) => decimal6.format(value);

export function formatDate(iso: string): string {
  const date = new Date(iso);
  return iso && !Number.isNaN(date.getTime()) ? dateFormat.format(date) : '';
}

export function geometryLabel(geometry: Geometry | null): string {
  if (!geometry) return 'Sin ubicación';
  return { Point: 'Punto', LineString: 'Línea', Polygon: 'Polígono', MultiPolygon: 'Multipolígono' }[geometry.type];
}

const VERIFICATION: Record<string, string> = { IMPORTADO: 'Importado (sin verificar)', VERIFICADO: 'Verificado', RECHAZADO: 'Rechazado' };
export const verificationLabel = (status: string) => VERIFICATION[status] ?? (status || 'No registrado');
export const isVerified = (status: string) => status === VERIFIED;

const UNIT_TYPES: Record<string, string> = {
  RECTORADO: 'Rectorado',
  VICERRECTORADO: 'Vicerrectorado',
  ORGANO_ESPECIAL: 'Órgano especial',
  ASOCIACION: 'Federación o asociación',
  FACULTAD: 'Facultad',
  CARRERA: 'Carrera',
  POSTGRADO: 'Escuela de postgrado',
  OFICINA: 'Oficina o dirección',
  OTRO: 'Otro',
};
export const unitTypeLabel = (code: string) => UNIT_TYPES[code] ?? code;

const ROLES: Record<string, string> = {
  SEDE_PRINCIPAL: 'Sede principal',
  DECANATURA: 'Decanatura',
  VICEDECANATURA: 'Vicedecanatura',
  DIRECCION_CARRERA: 'Dirección de carrera',
  OFICINA: 'Oficina',
  AULAS: 'Aulas',
  OTRO: 'Otro',
};
export const roleLabel = (code: string) => ROLES[code] ?? code;
