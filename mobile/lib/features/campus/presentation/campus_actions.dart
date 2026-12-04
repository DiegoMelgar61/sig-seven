import 'package:flutter/material.dart';

/// Acciones fijas fuera del mapa para dejar libres la cartografía y la ficha.
class CampusActions extends StatelessWidget {
  final VoidCallback? onPointing;
  final VoidCallback? onRoute;
  final VoidCallback onLayers;
  final VoidCallback onTable;
  final VoidCallback? onLocate;
  final bool locating;

  const CampusActions({
    super.key,
    required this.onPointing,
    required this.onRoute,
    required this.onLayers,
    required this.onTable,
    required this.onLocate,
    required this.locating,
  });

  @override
  Widget build(BuildContext context) => Material(
    color: Theme.of(context).colorScheme.surfaceContainer,
    child: SafeArea(
      top: false,
      child: Row(
        children: [
          _Action(
            Icons.explore_outlined,
            'Apuntar',
            'Apuntar el celular hacia un edificio',
            onPointing,
          ),
          _Action(Icons.directions_walk, 'Ruta', 'Cómo llegar', onRoute),
          _Action(Icons.layers_outlined, 'Capas', 'Capas y leyenda', onLayers),
          _Action(
            Icons.list_alt,
            'Tabla',
            'Listado de infraestructura',
            onTable,
          ),
          _Action(
            Icons.my_location,
            'Ubicación',
            'Mi ubicación',
            onLocate,
            busy: locating,
          ),
        ],
      ),
    ),
  );
}

class _Action extends StatelessWidget {
  final IconData icon;
  final String label;
  final String tooltip;
  final VoidCallback? onTap;
  final bool busy;

  const _Action(
    this.icon,
    this.label,
    this.tooltip,
    this.onTap, {
    this.busy = false,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final color = onTap == null
        ? theme.disabledColor
        : theme.colorScheme.onSurface;
    return Expanded(
      child: Tooltip(
        message: tooltip,
        child: Semantics(
          button: true,
          enabled: onTap != null,
          child: InkWell(
            onTap: onTap,
            child: ConstrainedBox(
              constraints: const BoxConstraints(minHeight: 56),
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 2, vertical: 6),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    if (busy)
                      const SizedBox.square(
                        dimension: 22,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    else
                      Icon(icon, size: 22, color: color),
                    const SizedBox(height: 2),
                    Text(
                      label,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: theme.textTheme.labelSmall?.copyWith(color: color),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
