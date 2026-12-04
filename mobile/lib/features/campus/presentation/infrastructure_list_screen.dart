import 'package:flutter/material.dart';

import '../application/campus_controller.dart';
import '../domain/catalog.dart';
import '../domain/search.dart';
import 'catalog_status_view.dart';
import 'info_panel.dart';

/// Listado consultable de elementos espaciales. Devuelve (pop) el elemento a mostrar en el mapa.
class InfrastructureListScreen extends StatefulWidget {
  final CampusController controller;
  const InfrastructureListScreen({super.key, required this.controller});

  @override
  State<InfrastructureListScreen> createState() =>
      _InfrastructureListScreenState();
}

class _InfrastructureListScreenState extends State<InfrastructureListScreen> {
  String _query = '';
  String? _category;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Infraestructura')),
      body: ListenableBuilder(
        listenable: widget.controller,
        builder: (context, _) =>
            CatalogStatusView(controller: widget.controller, child: _body),
      ),
    );
  }

  Widget _body() {
    final catalog = widget.controller.catalog;
    if (catalog.elements.isEmpty) {
      return const EmptyMessage(
        'Todavía no hay infraestructura levantada en el catálogo.\n'
        'Los edificios, oficinas, servicios y laboratorios aparecerán aquí '
        'a medida que se incorpore el levantamiento de campo.',
      );
    }
    final items = filterElements(catalog, query: _query, category: _category);
    final located = items.where((e) => e.located).length;
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 8, 12, 0),
          child: TextField(
            decoration: const InputDecoration(
              prefixIcon: Icon(Icons.search),
              hintText: 'Buscar por nombre o código',
              isDense: true,
              border: OutlineInputBorder(),
            ),
            onChanged: (value) => setState(() => _query = value),
          ),
        ),
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 12),
          child: DropdownButton<String?>(
            isExpanded: true,
            value: _category,
            hint: const Text('Todas las categorías'),
            items: [
              const DropdownMenuItem(
                value: null,
                child: Text('Todas las categorías'),
              ),
              for (final c in catalog.categories)
                DropdownMenuItem(
                  value: c.code,
                  child: Text(c.parent == null ? c.name : '   ${c.name}'),
                ),
            ],
            onChanged: (value) => setState(() => _category = value),
          ),
        ),
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 12),
          child: Align(
            alignment: Alignment.centerLeft,
            child: Text(
              '${items.length} elemento(s) · $located con ubicación',
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ),
        ),
        Expanded(
          child: items.isEmpty
              ? const EmptyMessage('Ningún elemento coincide con el filtro.')
              : ListView.separated(
                  itemCount: items.length,
                  separatorBuilder: (_, _) => const Divider(height: 1),
                  itemBuilder: (context, i) {
                    final e = items[i];
                    return ListTile(
                      title: Text(e.name),
                      subtitle: Text(
                        '${e.categoryName} · Zona ${e.zone}'
                        '${e.located ? '' : '\n$pendingLocationText'}',
                      ),
                      trailing: Icon(
                        e.located ? Icons.place : Icons.location_off_outlined,
                      ),
                      onTap: () => showInfoSheet(
                        context,
                        e,
                        catalog,
                        onShowOnMap: e.located
                            ? () => Navigator.of(context).pop(e)
                            : null,
                      ),
                    );
                  },
                ),
        ),
      ],
    );
  }
}
