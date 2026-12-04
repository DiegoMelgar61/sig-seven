import 'package:flutter/material.dart';

import '../application/campus_controller.dart';

/// Controles del mismo filtro, disponibles tanto en la tabla como en el mapa.
class InfrastructureFilters extends StatefulWidget {
  final CampusController controller;
  const InfrastructureFilters({super.key, required this.controller});

  @override
  State<InfrastructureFilters> createState() => _InfrastructureFiltersState();
}

class _InfrastructureFiltersState extends State<InfrastructureFilters> {
  late final _query = TextEditingController(
    text: widget.controller.elementQuery,
  );

  @override
  void initState() {
    super.initState();
    widget.controller.addListener(_syncQuery);
  }

  @override
  void didUpdateWidget(InfrastructureFilters oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.controller == widget.controller) return;
    oldWidget.controller.removeListener(_syncQuery);
    widget.controller.addListener(_syncQuery);
    _syncQuery();
  }

  void _syncQuery() {
    final value = widget.controller.elementQuery;
    if (_query.text != value) _query.text = value;
  }

  @override
  void dispose() {
    widget.controller.removeListener(_syncQuery);
    _query.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final controller = widget.controller;
    final catalog = controller.catalog;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        TextField(
          controller: _query,
          decoration: const InputDecoration(
            prefixIcon: Icon(Icons.search),
            hintText: 'Buscar por nombre o código',
            isDense: true,
            border: OutlineInputBorder(),
          ),
          onChanged: controller.setElementQuery,
        ),
        Row(
          children: [
            Expanded(
              child: _menu(
                key: const ValueKey('infrastructure-zone'),
                selected: controller.elementZone,
                choices: [
                  (null, 'Todas las zonas'),
                  for (final z in catalog.zones) (z.code, z.name),
                ],
                onChanged: controller.setElementZone,
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: _menu(
                key: const ValueKey('infrastructure-category'),
                selected: controller.elementCategory,
                choices: [
                  (null, 'Todas las categorías'),
                  for (final c in catalog.categories)
                    (
                      c.code,
                      c.parent == null
                          ? c.name
                          : '${c.name} · ${catalog.categoryName(c.parent!)}',
                    ),
                ],
                onChanged: controller.setElementCategory,
              ),
            ),
          ],
        ),
        if (controller.hasElementFilters)
          TextButton(
            onPressed: controller.clearElementFilters,
            child: const Text('Limpiar filtros'),
          ),
      ],
    );
  }

  Widget _menu({
    required Key key,
    required String? selected,
    required List<(String?, String)> choices,
    required ValueChanged<String?> onChanged,
  }) => DropdownButton<String>(
    key: key,
    isExpanded: true,
    value: choices.any((item) => item.$1 == selected) ? selected ?? '' : '',
    onChanged: (value) => onChanged(value == '' ? null : value),
    items: [
      for (final (code, name) in choices)
        DropdownMenuItem(
          value: code ?? '',
          child: Text(name, overflow: TextOverflow.ellipsis),
        ),
    ],
  );
}
