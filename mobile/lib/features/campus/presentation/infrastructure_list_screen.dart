import 'package:flutter/material.dart';

import '../application/campus_controller.dart';
import '../domain/catalog.dart';
import '../domain/labels.dart';
import '../domain/models.dart';
import 'attribute_format.dart';
import 'catalog_status_view.dart';
import 'info_panel.dart';
import 'infrastructure_filters.dart';

/// Tabla adaptable: cada fila conserva sus rótulos en pantallas estrechas.
class InfrastructureListScreen extends StatelessWidget {
  final CampusController controller;
  const InfrastructureListScreen({super.key, required this.controller});

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Infraestructura')),
    body: ListenableBuilder(
      listenable: controller,
      builder: (context, _) => CatalogStatusView(
        controller: controller,
        child: () => _table(context),
      ),
    ),
  );

  Widget _table(BuildContext context) {
    final catalog = controller.view;
    final items = controller.filteredElements;
    final located = items.where((element) => element.located).length;
    return CustomScrollView(
      slivers: [
        SliverToBoxAdapter(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(12, 8, 12, 4),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                InfrastructureFilters(controller: controller),
                Text('${items.length} elemento(s) · $located con ubicación'),
              ],
            ),
          ),
        ),
        if (items.isEmpty)
          SliverFillRemaining(
            hasScrollBody: false,
            child: EmptyMessage(
              controller.activeZoneCode == null
                  ? 'Elige un campus en el mapa para ver su infraestructura.'
                  : catalog.elements.isEmpty
                  ? 'Todavía no hay infraestructura levantada en el catálogo.'
                  : 'Ningún elemento coincide con el filtro.',
            ),
          )
        else
          SliverList.separated(
            itemCount: items.length,
            separatorBuilder: (_, _) => const Divider(height: 1),
            itemBuilder: (context, i) {
              final element = items[i];
              return ListTile(
                key: ValueKey('infrastructure-${element.id}'),
                title: Text(displayName(element, element.categoryName)),
                subtitle: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      '${element.code} · ${element.categoryName} · Zona ${element.zone}',
                    ),
                    Text(
                      '${elementGeometryLabel(element)} · Superficie: ${elementAreaLabel(element)}',
                    ),
                    Text(
                      'Fuente: ${element.provenance.source} · ${verificationLabel(element.provenance.verificationStatus)}',
                    ),
                    if (!element.located) const Text(pendingLocationText),
                  ],
                ),
                trailing: Icon(
                  element.located ? Icons.place : Icons.location_off_outlined,
                ),
                onTap: () => showInfoSheet(
                  context,
                  element,
                  catalog,
                  onShowOnMap: element.located
                      ? () => Navigator.of(context).pop(element)
                      : null,
                ),
              );
            },
          ),
      ],
    );
  }
}
