import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../../campus/domain/catalog.dart';
import '../../campus/domain/labels.dart';
import '../../campus/domain/models.dart';
import '../../campus/domain/route.dart';
import '../../campus/domain/zone_proximity.dart';
import '../application/campus_pointing_controller.dart';
import '../data/device_sensors.dart';
import '../domain/campus_pointing.dart';
import '../domain/sensor_readings.dart';

/// Ficha de un registro del catálogo; la aporta quien compone la app para no depender de `campus/presentation`.
typedef InfoBuilder =
    Widget Function(
      BuildContext context,
      Object item,
      CampusCatalog catalog, {
      required VoidCallback onClose,
      VoidCallback? onShowOnMap,
    });

/// Modo Apuntar: identifica infraestructura del campus activo por GPS y brújula. Devuelve con `pop`
/// el elemento que se quiere ver en el mapa.
class CampusPointingScreen extends StatefulWidget {
  /// Catálogo del campus activo, leído al momento (el origen de los datos nunca se copia).
  final CampusCatalog Function() catalog;
  final Zone? Function() zone;

  /// Avisa recargas y cambios de campus; no genera peticiones.
  final Listenable? changes;
  final InfoBuilder infoBuilder;

  /// Inyectable en pruebas con sensores simulados.
  final DeviceSensors sensors;
  final PointingThresholds thresholds;

  const CampusPointingScreen({
    super.key,
    required this.catalog,
    required this.zone,
    required this.infoBuilder,
    this.changes,
    this.sensors = const DeviceSensors(),
    this.thresholds = const PointingThresholds(),
  });

  @override
  State<CampusPointingScreen> createState() => _CampusPointingScreenState();
}

class _CampusPointingScreenState extends State<CampusPointingScreen>
    with WidgetsBindingObserver {
  late final _c = CampusPointingController(
    sensors: widget.sensors,
    elements: () => widget.catalog().elements,
    zone: widget.zone,
    thresholds: widget.thresholds,
  );
  bool _stoppedInBackground = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _c.addListener(_changed);
    widget.changes?.addListener(_c.catalogChanged);
    _c.start();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    widget.changes?.removeListener(_c.catalogChanged);
    _c.removeListener(_changed);
    _c.dispose();
    super.dispose();
  }

  void _changed() {
    if (mounted) setState(() {});
  }

  /// En segundo plano no se leen sensores; al volver (por ejemplo, de Ajustes) se reintenta.
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.paused) {
      _stoppedInBackground = _c.listening || _c.phase == PointingPhase.starting;
      if (_stoppedInBackground) _c.stop();
    } else if (state == AppLifecycleState.resumed &&
        (_stoppedInBackground ||
            _c.phase == PointingPhase.locationOff ||
            _c.phase == PointingPhase.permissionBlocked)) {
      _stoppedInBackground = false;
      _c.start();
    }
  }

  /// Ficha sobre el apuntado: el elemento se toma del catálogo actual por id y código.
  Future<void> _showInfo(SpatialElement candidate) async {
    final catalog = widget.catalog();
    final live = catalog.elementByIdentity(candidate.id, candidate.code);
    if (live == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('El elemento ya no existe en el catálogo actualizado.'),
        ),
      );
      return;
    }
    final showOnMap = await showModalBottomSheet<bool>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (sheet) => SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(16, 0, 8, 16),
          child: widget.infoBuilder(
            sheet,
            live,
            catalog,
            onClose: () => Navigator.of(sheet).pop(false),
            onShowOnMap: () => Navigator.of(sheet).pop(true),
          ),
        ),
      ),
    );
    if (showOnMap == true && mounted) Navigator.of(context).pop(live);
  }

  void _backToMap() => Navigator.of(context).pop();

  @override
  Widget build(BuildContext context) {
    final attributions = {
      for (final e in widget.catalog().elements)
        if (e.provenance.attribution.isNotEmpty) e.provenance.attribution,
    };
    return Scaffold(
      appBar: AppBar(title: const Text('Apuntar')),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            ..._content(),
            const SizedBox(height: 24),
            Text(
              'Se usa el GPS y la brújula del celular; tu ubicación no se envía al servidor.',
              style: Theme.of(context).textTheme.bodySmall,
            ),
            for (final a in attributions)
              Text(
                'Datos $a (ODbL)',
                style: Theme.of(context).textTheme.bodySmall,
              ),
          ],
        ),
      ),
    );
  }

  List<Widget> _content() {
    return switch (_c.phase) {
      PointingPhase.starting => [const _Waiting('Preparando los sensores…')],
      PointingPhase.waitingLocation => [
        const _Waiting('Buscando tu ubicación…'),
      ],
      PointingPhase.waitingHeading => [const _Waiting('Leyendo la brújula…')],
      PointingPhase.locationOff => [
        _Problem(
          'Activa el GPS del celular para usar Apuntar.',
          action: 'Abrir ajustes de ubicación',
          onAction: widget.sensors.openLocationSettings,
          onRetry: _c.start,
        ),
      ],
      PointingPhase.permissionDenied => [
        _Problem(
          'Apuntar necesita tu ubicación para saber qué hay frente a ti.',
          action: 'Dar permiso',
          onAction: _c.start,
        ),
      ],
      PointingPhase.permissionBlocked => [
        _Problem(
          'El permiso de ubicación está bloqueado. Puedes habilitarlo en Ajustes.',
          action: 'Ajustes',
          onAction: widget.sensors.openAppSettings,
          onRetry: _c.start,
        ),
      ],
      PointingPhase.compassUnavailable => [
        const _Problem(
          'Este celular no informa su orientación (brújula). Puedes buscar los edificios en el mapa o en la búsqueda.',
        ),
      ],
      PointingPhase.sensorError => [
        _Problem(
          'Se perdió la señal de los sensores. Revisa que el GPS siga activo.',
          action: 'Reintentar',
          onAction: _c.start,
        ),
      ],
      PointingPhase.noCampus => [
        _Problem(
          'Selecciona un campus en el mapa para usar Apuntar.',
          action: 'Ver mapa',
          onAction: _backToMap,
        ),
      ],
      PointingPhase.outOfRange => [
        _Problem(
          'Estás fuera del rango útil del campus seleccionado (a ${formatDistance(_c.zoneStatus?.distanceM ?? 0)}). '
          'Acércate a menos de ${widget.thresholds.maxDistanceM.round()} m para apuntar.',
          action: 'Ver mapa',
          onAction: _backToMap,
          onRetry: _c.start,
        ),
      ],
      PointingPhase.active => _active(),
    };
  }

  String _name(SpatialElement e) => displayName(e, _categoryOf(e));

  List<Widget> _active() {
    final result = _c.result;
    final heading = _c.heading;
    if (result == null) return [const _Waiting('Calculando…')];
    final theme = Theme.of(context);
    final candidates = result.candidates;
    final accuracy = _c.fix?.accuracyM;
    return [
      if (heading != null) ...[
        _Radar(
          result: result,
          maxDistanceM: widget.thresholds.maxDistanceM,
          toleranceDeg: widget.thresholds.toleranceDeg,
        ),
        Center(
          child: Text(
            'Orientación ${heading.round()}° · ${_c.reference == HeadingReference.geographic ? 'norte geográfico' : 'norte magnético, sin corregir'}'
            '${accuracy == null ? '' : ' · GPS ±${accuracy.round()} m'}',
            style: theme.textTheme.bodySmall,
          ),
        ),
        const SizedBox(height: 12),
      ],
      if (result.outcome == PointingOutcome.invalidHeading)
        const _Warning(
          'La brújula no da una orientación válida. Mueve el celular haciendo un 8 para calibrarla.',
        ),
      if (result.headingUnstable)
        const _Warning(
          'Orientación inestable: sostén el celular firme o calibra la brújula haciendo un 8.',
        ),
      if (result.locationImprecise)
        _Warning(
          accuracy == null
              ? 'El GPS no informa su precisión: los resultados son solo posibles.'
              : 'Ubicación imprecisa (±${accuracy.round()} m): los resultados son solo posibles.',
        ),
      if (result.inside.isNotEmpty)
        Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: Text(
            'Estás dentro o junto a: ${result.inside.map(_name).join(', ')}',
          ),
        ),
      if (_c.zoneStatus case (
        :final proximity,
        :final distanceM,
      ) when proximity == ZoneProximity.near)
        _Warning('Estás junto al campus (a ${distanceM.round()} m).'),
      if (result.outcome == PointingOutcome.none)
        Text(
          'No hay infraestructura cartografiada en esa dirección (hasta ${widget.thresholds.maxDistanceM.round()} m). '
          'Puede haber edificios que todavía no están en el mapa.',
        ),
      if (candidates.isNotEmpty) ...[
        Text(
          result.outcome == PointingOutcome.ambiguous
              ? 'Varios candidatos posibles: elige el correcto'
              : result.definitive
              ? 'Estás apuntando a'
              : 'Posiblemente (sin confirmar)',
          style: theme.textTheme.titleMedium,
        ),
        _CandidateTile(candidates.first, onOpen: _showInfo, highlight: true),
        if (candidates.length > 1) ...[
          if (result.outcome != PointingOutcome.ambiguous)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text(
                'También en esa dirección',
                style: theme.textTheme.labelLarge,
              ),
            ),
          for (final c in candidates.skip(1))
            _CandidateTile(c, onOpen: _showInfo),
        ],
      ],
    ];
  }
}

String _categoryOf(SpatialElement e) =>
    e.categoryName.isEmpty ? e.category : e.categoryName;

class _CandidateTile extends StatelessWidget {
  final PointingCandidate candidate;
  final ValueChanged<SpatialElement> onOpen;
  final bool highlight;
  const _CandidateTile(
    this.candidate, {
    required this.onOpen,
    this.highlight = false,
  });

  @override
  Widget build(BuildContext context) {
    final e = candidate.element;
    final theme = Theme.of(context);
    return Card(
      color: highlight ? theme.colorScheme.primaryContainer : null,
      child: ListTile(
        title: Text(displayName(e, _categoryOf(e))),
        subtitle: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '${_categoryOf(e)} · ${e.code} · ≈ ${formatDistance(candidate.distanceM)}',
            ),
            Text(
              candidate.direct
                  ? 'En la línea de apuntado'
                  : 'Desvío ${candidate.offsetDeg.round()}°',
            ),
            if (!e.provenance.verified)
              Text(
                verificationLabel(e.provenance.verificationStatus),
                style: TextStyle(color: theme.colorScheme.onSurfaceVariant),
              ),
          ],
        ),
        trailing: TextButton(
          onPressed: () => onOpen(e),
          child: const Text('Ver información'),
        ),
      ),
    );
  }
}

/// Vista con la orientación hacia arriba: el cono de tolerancia y los candidatos por distancia.
class _Radar extends StatelessWidget {
  final PointingResult result;
  final double maxDistanceM;
  final double toleranceDeg;
  const _Radar({
    required this.result,
    required this.maxDistanceM,
    required this.toleranceDeg,
  });

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Semantics(
      label: 'Vista de orientación con ${result.candidates.length} candidatos',
      child: SizedBox(
        height: 200,
        child: RepaintBoundary(
          child: ClipRect(
            child: CustomPaint(
              painter: _RadarPainter(
                result,
                maxDistanceM,
                toleranceDeg,
                scheme.primary,
                scheme.outline,
              ),
              size: Size.infinite,
            ),
          ),
        ),
      ),
    );
  }
}

class _RadarPainter extends CustomPainter {
  final PointingResult result;
  final double maxDistanceM;
  final double toleranceDeg;
  final Color accent;
  final Color muted;
  _RadarPainter(
    this.result,
    this.maxDistanceM,
    this.toleranceDeg,
    this.accent,
    this.muted,
  );

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height - 8);
    final radius = math.max(
      0.0,
      math.min(size.height - 16, size.width / 2 - 8),
    );
    final line = Paint()
      ..color = muted
      ..style = PaintingStyle.stroke;
    canvas.drawCircle(center, radius, line);
    canvas.drawCircle(center, radius / 2, line);
    final cone = Path()..moveTo(center.dx, center.dy);
    final tol = toleranceDeg * math.pi / 180;
    cone.arcTo(
      Rect.fromCircle(center: center, radius: radius),
      -math.pi / 2 - tol,
      2 * tol,
      false,
    );
    cone.close();
    canvas.drawPath(cone, Paint()..color = accent.withValues(alpha: 0.15));
    final candidates = result.candidates;
    for (var i = candidates.length - 1; i >= 0; i--) {
      final c = candidates[i];
      final angle = c.relativeDeg * math.pi / 180;
      final r = radius * (c.distanceM / maxDistanceM).clamp(0.05, 1.0);
      canvas.drawCircle(
        center + Offset(r * math.sin(angle), -r * math.cos(angle)),
        i == 0 ? 8 : 5,
        Paint()..color = i == 0 ? accent : muted,
      );
    }
    canvas.drawCircle(center, 5, Paint()..color = accent);
  }

  @override
  bool shouldRepaint(_RadarPainter old) =>
      old.result != result ||
      old.maxDistanceM != maxDistanceM ||
      old.toleranceDeg != toleranceDeg ||
      old.accent != accent ||
      old.muted != muted;
}

class _Waiting extends StatelessWidget {
  final String text;
  const _Waiting(this.text);

  @override
  Widget build(BuildContext context) => Column(
    children: [
      const SizedBox(height: 32),
      const CircularProgressIndicator(),
      const SizedBox(height: 16),
      Text(text, textAlign: TextAlign.center),
    ],
  );
}

class _Problem extends StatelessWidget {
  final String text;
  final String? action;
  final VoidCallback? onAction;
  final VoidCallback? onRetry;
  const _Problem(this.text, {this.action, this.onAction, this.onRetry});

  @override
  Widget build(BuildContext context) => Column(
    children: [
      const SizedBox(height: 32),
      const Icon(Icons.explore_off_outlined, size: 48),
      const SizedBox(height: 16),
      Text(text, textAlign: TextAlign.center),
      const SizedBox(height: 16),
      Wrap(
        spacing: 8,
        alignment: WrapAlignment.center,
        children: [
          if (action != null)
            FilledButton(onPressed: onAction, child: Text(action!)),
          if (onRetry != null)
            OutlinedButton(onPressed: onRetry, child: const Text('Reintentar')),
        ],
      ),
    ],
  );
}

class _Warning extends StatelessWidget {
  final String text;
  const _Warning(this.text);

  @override
  Widget build(BuildContext context) => Card(
    color: Theme.of(context).colorScheme.tertiaryContainer,
    child: Padding(
      padding: const EdgeInsets.all(12),
      child: Row(
        children: [
          const Icon(Icons.warning_amber_outlined),
          const SizedBox(width: 8),
          Expanded(child: Text(text)),
        ],
      ),
    ),
  );
}
