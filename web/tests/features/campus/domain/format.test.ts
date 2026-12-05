import { describe, expect, it } from 'vitest';
import {
  formatArea,
  formatDate,
  formatHectares,
  geometryLabel,
  roleLabel,
  unitTypeLabel,
  verificationLabel,
} from '../../../../src/features/campus/domain/format';

describe('format', () => {
  it('superficie en m² y hectáreas con formato boliviano', () => {
    expect(formatArea(991.8509329524712)).toBe('991,9 m²');
    expect(formatHectares(25000)).toBe('2,50 ha');
  });

  it('fecha en hora de Bolivia; vacía o inválida no se inventa', () => {
    expect(formatDate('2026-12-04T01:21:06-04:00')).toBe('04/12/2026');
    expect(formatDate('')).toBe('');
    expect(formatDate('no es fecha')).toBe('');
  });

  it('etiquetas de geometría y de códigos del backend', () => {
    expect(geometryLabel(null)).toBe('Sin ubicación');
    expect(geometryLabel({ type: 'MultiPolygon', coordinates: [] })).toBe('Multipolígono');
    expect(verificationLabel('IMPORTADO')).toBe('Importado (sin verificar)');
    expect(verificationLabel('')).toBe('No registrado');
    expect(unitTypeLabel('ASOCIACION')).toBe('Federación o asociación');
    expect(roleLabel('DIRECCION_CARRERA')).toBe('Dirección de carrera');
    expect(roleLabel('NUEVO')).toBe('NUEVO');
  });
});
