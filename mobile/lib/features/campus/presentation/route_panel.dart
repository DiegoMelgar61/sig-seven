import 'package:flutter/material.dart';

import '../application/route_controller.dart';
import '../domain/route.dart';
import 'map_style.dart';

/// Panel de "Cómo llegar": elegir puntos, calcular, ver distancia, estado y avisos.
class RoutePanel extends StatelessWidget {
  final RouteController controller;
  final VoidCallback onUseMyLocation;
  final VoidCallback onClose;
  final bool locating;

  const RoutePanel({
    super.key,
    required this.controller,
    required this.onUseMyLocation,
    required this.onClose,
    this.locating = false,
  });

  @override
  Widget build(BuildContext context) {
    final r = controller;
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            Expanded(
              child: Text(
                'Cómo llegar',
                style: Theme.of(context).textTheme.titleMedium,
              ),
            ),
            IconButton(
              tooltip: 'Ocultar panel de ruta',
              icon: const Icon(Icons.close),
              onPressed: onClose,
            ),
          ],
        ),
        Flexible(
          child: SingleChildScrollView(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (r.isPicking)
                  Text(
                    r.status == RouteStatus.pickingOrigin
                        ? 'Toca el mapa para elegir el origen.'
                        : 'Toca el mapa para elegir el destino.',
                    style: TextStyle(
                      color: Theme.of(context).colorScheme.primary,
                    ),
                  ),
                _status(context),
                _endRow(
                  context,
                  label: 'A',
                  title: r.origin == null
                      ? 'Origen sin elegir'
                      : (r.originIsUserLocation
                            ? 'Origen: tu ubicación'
                            : 'Origen: punto en el mapa'),
                  picking: r.status == RouteStatus.pickingOrigin,
                  onPick: () => r.pick(RouteEnd.origin),
                  pickTooltip: 'Elegir origen en el mapa',
                  extra: IconButton(
                    tooltip: 'Usar mi ubicación como origen',
                    onPressed: locating ? null : onUseMyLocation,
                    icon: locating
                        ? const SizedBox(
                            width: 18,
                            height: 18,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : const Icon(Icons.my_location),
                  ),
                ),
                _endRow(
                  context,
                  label: 'B',
                  title: r.destination == null
                      ? 'Destino sin elegir'
                      : 'Destino: punto en el mapa',
                  picking: r.status == RouteStatus.pickingDestination,
                  onPick: () => r.pick(RouteEnd.destination),
                  pickTooltip: 'Elegir destino en el mapa',
                ),
                SwitchListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Incluir vías internas'),
                  subtitle: const Text(
                    'Su tránsito peatonal no está confirmado',
                  ),
                  value: r.includeInternalRoads,
                  onChanged: r.setIncludeInternalRoads,
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 8),
        Row(
          children: [
            Expanded(
              child: FilledButton.icon(
                onPressed: r.canCalculate ? r.calculate : null,
                icon: const Icon(Icons.directions_walk),
                label: Text(
                  r.status == RouteStatus.error ? 'Reintentar' : 'Calcular',
                ),
              ),
            ),
            const SizedBox(width: 8),
            Tooltip(
              message: 'Borrar recorrido',
              child: TextButton(
                onPressed: r.clear,
                child: const Text('Limpiar'),
              ),
            ),
          ],
        ),
      ],
    );
  }

  Widget _endRow(
    BuildContext context, {
    required String label,
    required String title,
    required bool picking,
    required VoidCallback onPick,
    required String pickTooltip,
    Widget? extra,
  }) {
    return Row(
      children: [
        RouteEndBadge(label),
        const SizedBox(width: 12),
        Expanded(child: Text(title)),
        IconButton(
          tooltip: pickTooltip,
          isSelected: picking,
          onPressed: onPick,
          icon: const Icon(Icons.touch_app_outlined),
          selectedIcon: const Icon(Icons.touch_app),
        ),
        ?extra,
      ],
    );
  }

  Widget _status(BuildContext context) {
    final r = controller;
    final result = r.result;
    switch (r.status) {
      case RouteStatus.calculating:
        return const Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Calculando recorrido…'),
            SizedBox(height: 4),
            LinearProgressIndicator(),
          ],
        );
      case RouteStatus.error:
        return Semantics(
          liveRegion: true,
          child: Text(r.errorMessage ?? 'No se pudo calcular.'),
        );
      case RouteStatus.found || RouteStatus.unavailable when result != null:
        return Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              result.isFound
                  ? 'Recorrido a pie: ${formatDistance(result.distanceM!)}'
                  : result.message,
              style: Theme.of(context).textTheme.titleSmall,
            ),
            for (final w in result.warnings)
              Padding(
                padding: const EdgeInsets.only(top: 2),
                child: Text(
                  '• $w',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ),
          ],
        );
      default:
        return const SizedBox.shrink();
    }
  }
}

/// Marca A/B: la misma en el panel y en el mapa.
class RouteEndBadge extends StatelessWidget {
  final String label;
  const RouteEndBadge(this.label, {super.key});

  @override
  Widget build(BuildContext context) {
    return CircleAvatar(
      radius: 12,
      backgroundColor: routeColor,
      child: Text(
        label,
        style: const TextStyle(
          color: Colors.white,
          fontWeight: FontWeight.bold,
        ),
      ),
    );
  }
}
