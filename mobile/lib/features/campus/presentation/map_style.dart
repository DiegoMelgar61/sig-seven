import 'package:flutter/material.dart';

import '../application/campus_controller.dart';

enum LegendSymbol { area, line, point }

/// Estilo de una capa: lo usan el mapa y la leyenda, así nunca se contradicen.
class LayerStyle {
  final String label;
  final String description;
  final Color color;
  final LegendSymbol symbol;
  final double strokeWidth;
  const LayerStyle(
    this.label,
    this.description,
    this.color,
    this.symbol, {
    this.strokeWidth = 3,
  });
}

const layerStyles = {
  MapLayer.zones: LayerStyle(
    'Zonas universitarias',
    'Predios de la UAGRM',
    Color(0xFF1565C0),
    LegendSymbol.area,
    strokeWidth: 2,
  ),
  MapLayer.pedestrianPaths: LayerStyle(
    'Senderos peatonales',
    'Red importada, sin verificación en campo',
    Color(0xFF2E7D32),
    LegendSymbol.line,
    strokeWidth: 2.5,
  ),
  MapLayer.internalRoads: LayerStyle(
    'Vías internas',
    'Circulación vehicular dentro del predio',
    Color(0xFF795548),
    LegendSymbol.line,
    strokeWidth: 4,
  ),
  MapLayer.infrastructure: LayerStyle(
    'Infraestructura localizada',
    'Puntos y polígonos según el filtro actual',
    Color(0xFFC62828),
    LegendSymbol.point,
  ),
};

/// Resalta lo seleccionado sin reutilizar el color de ninguna capa.
const selectedColor = Color(0xFFFF8F00);
const userColor = Color(0xFF1E88E5);

/// Recorrido calculado: color y grosor distintos de senderos, vías y selección.
const routeColor = Color(0xFF6A1B9A);
const routeStrokeWidth = 6.0;

/// Muestra del símbolo de una capa para la leyenda.
class LegendSwatch extends StatelessWidget {
  final LayerStyle style;
  const LegendSwatch(this.style, {super.key});

  @override
  Widget build(BuildContext context) {
    final c = style.color;
    return SizedBox(
      width: 28,
      height: 20,
      child: Center(
        child: switch (style.symbol) {
          LegendSymbol.area => Container(
            width: 24,
            height: 16,
            decoration: BoxDecoration(
              color: c.withValues(alpha: 0.15),
              border: Border.all(color: c, width: style.strokeWidth),
            ),
          ),
          LegendSymbol.line => Container(
            width: 26,
            height: style.strokeWidth,
            color: c,
          ),
          LegendSymbol.point => Icon(Icons.place, color: c, size: 20),
        },
      ),
    );
  }
}
