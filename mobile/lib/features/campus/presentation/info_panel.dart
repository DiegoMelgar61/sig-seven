import 'package:flutter/material.dart';

import '../domain/catalog.dart';
import '../domain/labels.dart';
import '../domain/models.dart';
import 'attribute_format.dart';

/// Ficha de una zona, sendero, elemento, unidad o servicio. Omite los campos vacíos.
class InfoPanel extends StatelessWidget {
  final Object item;
  final CampusCatalog catalog;
  final VoidCallback? onClose;

  /// Null cuando el registro no tiene ubicación: no se ofrece centrar el mapa.
  final VoidCallback? onShowOnMap;

  const InfoPanel({
    super.key,
    required this.item,
    required this.catalog,
    this.onClose,
    this.onShowOnMap,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final (title, kind, rows, provenance, located) = _describe();
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    kind,
                    style: theme.textTheme.labelMedium?.copyWith(
                      color: theme.colorScheme.primary,
                    ),
                  ),
                  Text(title, style: theme.textTheme.titleMedium),
                ],
              ),
            ),
            if (onClose != null)
              IconButton(
                tooltip: 'Cerrar',
                icon: const Icon(Icons.close),
                onPressed: onClose,
                visualDensity: VisualDensity.compact,
              ),
          ],
        ),
        // El aviso de dato no verificado va arriba para que se vea antes que los atributos
        if (provenance != null && !provenance.verified)
          _Notice(
            icon: Icons.info_outline,
            text: verificationLabel(provenance.verificationStatus),
          ),
        if (!located)
          const _Notice(
            icon: Icons.location_off_outlined,
            text: pendingLocationText,
          ),
        const SizedBox(height: 4),
        for (final (label, value) in rows)
          if (value.isNotEmpty) _Row(label, value),
        if (provenance != null) ...[
          if (provenance.attribution.isNotEmpty)
            _Row('Fuente', '${provenance.source} · ${provenance.attribution}')
          else if (provenance.source.isNotEmpty)
            _Row('Fuente', provenance.source),
        ],
        if (onShowOnMap != null)
          Align(
            alignment: Alignment.centerRight,
            child: TextButton.icon(
              onPressed: onShowOnMap,
              icon: const Icon(Icons.map_outlined),
              label: const Text('Ver en el mapa'),
            ),
          ),
      ],
    );
  }

  /// «Nombre (código)»; si la zona no está en el catálogo se muestra solo el código.
  String _campusLabel(String code) {
    final zone = catalog.zoneByCode(code);
    return zone == null ? code : '${zone.name} ($code)';
  }

  (String, String, List<(String, String)>, Provenance?, bool) _describe() {
    final item = this.item;
    final serviceElement = item is Service
        ? catalog.elementById(item.elementId)
        : null;
    return switch (item) {
      Zone z => (
        z.name,
        'Zona universitaria',
        [
          ('Código', z.code),
          ('Sede', z.campus),
          ('Superficie', areaLabel(z.areaM2, status: z.areaStatus)),
          ('Levantamiento', _coverage(z.coverageStatus)),
        ],
        z.provenance,
        true,
      ),
      CampusPath p => (
        p.name.isEmpty
            ? (p.kind == PathKind.pedestrian
                  ? 'Sendero peatonal'
                  : 'Vía interna')
            : p.name,
        'Sendero',
        [
          (
            'Tipo',
            p.kind == PathKind.pedestrian ? 'Peatonal' : 'Vehicular interno',
          ),
          ('Zona', p.zone),
          (
            'Longitud',
            p.lengthM == null ? '' : '${p.lengthM!.toStringAsFixed(1)} m',
          ),
          ('Superficie del piso', p.surface),
        ],
        p.provenance,
        true,
      ),
      SpatialElement e => (
        displayName(e, e.categoryName),
        e.categoryName.isEmpty ? 'Infraestructura' : e.categoryName,
        [
          if (isUnnamed(e.name)) ('Nombre registrado', 'pendiente'),
          ('Código', e.code),
          ('Campus', _campusLabel(e.zone)),
          ('Piso', e.floor),
          ('Geometría', elementGeometryLabel(e)),
          ('Superficie', elementAreaLabel(e)),
          ('Dentro de', e.parent ?? ''),
          (
            'Accesos registrados',
            catalog
                .entrancesOf(e)
                .map((a) => displayName(a, a.categoryName))
                .join(', '),
          ),
          ('Fecha de captura', e.capturedAt?.split('T').first ?? ''),
          ('Descripción y captura', e.notes),
          ('Unidades', catalog.unitsOf(e).map((u) => u.name).join(', ')),
          (
            'Servicios',
            catalog.servicesOf(e).map((s) => s.categoryName).join(', '),
          ),
        ],
        e.provenance,
        e.located,
      ),
      OrgUnit u => (
        u.name,
        u.typeLabel,
        [
          ('Código', u.code),
          ('Sede', u.campus ?? ''),
          ('Depende de', u.parent ?? ''),
          (
            'Ubicaciones',
            catalog
                .locatedElementsOf(u)
                .map((e) => '${displayName(e, e.categoryName)} (${e.zone})')
                .join(', '),
          ),
        ],
        u.provenance,
        catalog.unitLocated(u),
      ),
      Service s => (
        s.categoryName,
        'Servicio',
        [
          (
            'Ubicado en',
            serviceElement == null
                ? s.element
                : displayName(serviceElement, serviceElement.categoryName),
          ),
          ('Código del elemento', serviceElement?.code ?? ''),
          (
            'Geometría del elemento',
            serviceElement == null ? '' : elementGeometryLabel(serviceElement),
          ),
          (
            'Superficie del elemento',
            serviceElement?.areaM2 == null
                ? ''
                : elementAreaLabel(serviceElement!),
          ),
          ('Zona', s.zone),
          ('Horario', s.schedule),
        ],
        serviceElement?.provenance,
        serviceElement?.located ?? false,
      ),
      _ => ('', '', const [], null, false),
    };
  }
}

String _coverage(String status) => switch (status) {
  'COMPLETA' => 'Completo',
  'EN_CURSO' => 'En curso',
  _ => 'Infraestructura interna aún no levantada',
};

class _Row extends StatelessWidget {
  final String label;
  final String value;
  const _Row(this.label, this.value);

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 2),
      child: Text.rich(
        TextSpan(
          children: [
            TextSpan(
              text: '$label: ',
              style: theme.textTheme.bodySmall?.copyWith(
                fontWeight: FontWeight.w600,
              ),
            ),
            TextSpan(text: value, style: theme.textTheme.bodySmall),
          ],
        ),
      ),
    );
  }
}

class _Notice extends StatelessWidget {
  final IconData icon;
  final String text;
  const _Notice({required this.icon, required this.text});

  @override
  Widget build(BuildContext context) {
    final color = Theme.of(context).colorScheme.tertiary;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        children: [
          Icon(icon, size: 16, color: color),
          const SizedBox(width: 6),
          Expanded(
            child: Text(text, style: TextStyle(fontSize: 12, color: color)),
          ),
        ],
      ),
    );
  }
}

/// Muestra la ficha en un panel inferior modal (búsqueda y listado).
Future<void> showInfoSheet(
  BuildContext context,
  Object item,
  CampusCatalog catalog, {
  VoidCallback? onShowOnMap,
}) {
  return showModalBottomSheet<void>(
    context: context,
    showDragHandle: true,
    isScrollControlled: true,
    builder: (sheetContext) => SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
        child: InfoPanel(
          item: item,
          catalog: catalog,
          onShowOnMap: onShowOnMap == null
              ? null
              : () {
                  Navigator.of(sheetContext).pop();
                  onShowOnMap();
                },
        ),
      ),
    ),
  );
}
