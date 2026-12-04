import 'package:flutter/material.dart';

import '../application/campus_controller.dart';
import '../domain/geometry.dart';
import 'infrastructure_filters.dart';
import 'map_style.dart';

/// Capas y leyenda en un mismo panel: cada interruptor muestra el símbolo que usa el mapa.
class LayersSheet extends StatelessWidget {
  final CampusController controller;
  const LayersSheet({super.key, required this.controller});

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: controller,
      builder: (context, _) => SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 4),
              child: Text(
                'Capas y leyenda',
                style: Theme.of(context).textTheme.titleMedium,
              ),
            ),
            for (final layer in MapLayer.values)
              SwitchListTile(
                dense: true,
                secondary: LegendSwatch(layerStyles[layer]!),
                title: Text(layerStyles[layer]!.label),
                subtitle: Text(layerStyles[layer]!.description),
                value: controller.isVisible(layer),
                onChanged: (_) => controller.toggleLayer(layer),
              ),
            if (controller.status == LoadStatus.ready)
              Padding(
                padding: const EdgeInsets.symmetric(
                  horizontal: 16,
                  vertical: 8,
                ),
                child: _thematicFilters(),
              ),
            ListTile(
              dense: true,
              leading: const SizedBox(
                width: 28,
                child: Icon(Icons.circle, color: selectedColor, size: 14),
              ),
              title: const Text('Selección actual'),
            ),
            ListTile(
              dense: true,
              leading: const SizedBox(
                width: 28,
                child: Icon(Icons.my_location, color: userColor, size: 18),
              ),
              title: const Text('Tu ubicación (si diste permiso)'),
            ),
            const ListTile(
              dense: true,
              leading: SizedBox(
                width: 28,
                child: Icon(Icons.timeline, color: routeColor, size: 20),
              ),
              title: Text('Recorrido calculado'),
              subtitle: Text('Solo sobre senderos; A = origen, B = destino'),
            ),
          ],
        ),
      ),
    );
  }

  Widget _thematicFilters() {
    final matches = controller.filteredElements;
    final show = controller.isVisible(MapLayer.infrastructure);
    final visible = matches.where((element) => show && element.located);
    final style = layerStyles[MapLayer.infrastructure]!;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text('Filtros de infraestructura'),
        const SizedBox(height: 6),
        InfrastructureFilters(controller: controller),
        Text('${matches.length} elemento(s) · ${visible.length} en el mapa'),
        if (visible.isNotEmpty) ...[
          if (visible.any((element) => element.shape is PointShape))
            Row(
              children: [
                LegendSwatch(style),
                const SizedBox(width: 8),
                const Text('Puntos de infraestructura'),
              ],
            ),
          if (visible.any((element) => element.shape is PolygonShape))
            Row(
              children: [
                LegendSwatch(
                  LayerStyle(
                    '',
                    '',
                    style.color,
                    LegendSymbol.area,
                    strokeWidth: 2,
                  ),
                ),
                const SizedBox(width: 8),
                const Text('Polígonos de infraestructura'),
              ],
            ),
        ],
      ],
    );
  }
}
