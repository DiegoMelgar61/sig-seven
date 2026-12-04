import 'package:flutter/material.dart';

import '../application/campus_controller.dart';
import '../domain/search.dart';
import 'catalog_status_view.dart';
import 'info_panel.dart';

const _kindIcons = {
  SearchKind.zone: Icons.crop_square,
  SearchKind.faculty: Icons.school_outlined,
  SearchKind.unit: Icons.account_tree_outlined,
  SearchKind.element: Icons.apartment,
  SearchKind.service: Icons.room_service_outlined,
};

/// Búsqueda universitaria. Devuelve (pop) el registro a mostrar en el mapa, solo si está localizado.
class SearchScreen extends StatefulWidget {
  final CampusController controller;
  const SearchScreen({super.key, required this.controller});

  @override
  State<SearchScreen> createState() => _SearchScreenState();
}

class _SearchScreenState extends State<SearchScreen> {
  String _query = '';
  final Set<SearchKind> _kinds = {...SearchKind.values};

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: TextField(
          autofocus: true,
          decoration: const InputDecoration(
            hintText: 'Facultad, zona, servicio…',
            border: InputBorder.none,
          ),
          textInputAction: TextInputAction.search,
          onChanged: (value) => setState(() => _query = value),
        ),
      ),
      body: ListenableBuilder(
        listenable: widget.controller,
        builder: (context, _) =>
            CatalogStatusView(controller: widget.controller, child: _results),
      ),
    );
  }

  Widget _results() {
    final catalog = widget.controller.view;
    final results = search(
      catalog,
      _query,
      kinds: _kinds,
      infrastructure: widget.controller.filteredElements,
    );
    return Column(
      children: [
        if (widget.controller.hasElementFilters)
          TextButton(
            onPressed: widget.controller.clearElementFilters,
            child: const Text('Limpiar filtros de infraestructura'),
          ),
        SizedBox(
          height: 52,
          child: ListView(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
            children: [
              for (final kind in SearchKind.values)
                Padding(
                  padding: const EdgeInsets.only(right: 6),
                  child: FilterChip(
                    label: Text(searchKindLabels[kind]!),
                    selected: _kinds.contains(kind),
                    onSelected: (on) => setState(
                      () => on ? _kinds.add(kind) : _kinds.remove(kind),
                    ),
                  ),
                ),
            ],
          ),
        ),
        Expanded(
          child: results.isEmpty
              ? EmptyMessage(
                  _kinds.isEmpty
                      ? 'Elegí al menos un tipo de resultado.'
                      : widget.controller.activeZoneCode == null
                      ? 'Elija un campus en el mapa para buscar en él.'
                      : _query.isEmpty
                      ? 'No hay registros cargados.'
                      : 'Sin resultados para «$_query».',
                )
              : ListView.separated(
                  itemCount: results.length,
                  separatorBuilder: (_, _) => const Divider(height: 1),
                  itemBuilder: (context, i) => _tile(results[i]),
                ),
        ),
      ],
    );
  }

  Widget _tile(SearchResult r) {
    final catalog = widget.controller.view;
    return ListTile(
      leading: Icon(_kindIcons[r.kind]),
      title: Text(r.title),
      subtitle: Text(r.subtitle),
      trailing: Icon(
        r.located ? Icons.place : Icons.location_off_outlined,
        semanticLabel: r.located ? 'Con ubicación' : 'Sin ubicación',
      ),
      onTap: () {
        final item = resolveResult(catalog, r);
        if (item == null) return;
        showInfoSheet(
          context,
          item,
          catalog,
          onShowOnMap: r.located ? () => Navigator.of(context).pop(item) : null,
        );
      },
    );
  }
}
