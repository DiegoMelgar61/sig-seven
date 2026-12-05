import 'package:flutter/material.dart';

import '../application/campus_controller.dart';

/// Carga y error comunes a búsqueda y listado; con datos listos muestra [child].
class CatalogStatusView extends StatelessWidget {
  final CampusController controller;
  final Widget Function() child;
  const CatalogStatusView({
    super.key,
    required this.controller,
    required this.child,
  });

  @override
  Widget build(BuildContext context) {
    return switch (controller.status) {
      LoadStatus.loading => const Center(child: CircularProgressIndicator()),
      LoadStatus.error => Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.cloud_off, size: 40),
              const SizedBox(height: 8),
              Text(
                controller.errorMessage ?? 'No se pudieron cargar los datos.',
                textAlign: TextAlign.center,
              ),
              const SizedBox(height: 12),
              FilledButton.icon(
                onPressed: controller.load,
                icon: const Icon(Icons.refresh),
                label: const Text('Reintentar'),
              ),
            ],
          ),
        ),
      ),
      LoadStatus.ready => child(),
    };
  }
}

class EmptyMessage extends StatelessWidget {
  final String text;
  const EmptyMessage(this.text, {super.key});

  @override
  Widget build(BuildContext context) => Center(
    child: Padding(
      padding: const EdgeInsets.all(24),
      child: Text(
        text,
        textAlign: TextAlign.center,
        style: Theme.of(context).textTheme.bodyMedium,
      ),
    ),
  );
}
