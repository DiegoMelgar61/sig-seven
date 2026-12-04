import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:geolocator/geolocator.dart';
import 'package:latlong2/latlong.dart';

import '../../places/presentation/map_screen.dart';
import '../../pointing/presentation/campus_pointing_screen.dart';
import '../application/campus_controller.dart';
import '../application/route_controller.dart';
import '../data/campus_api.dart';
import '../domain/geometry.dart';
import '../domain/models.dart';
import 'info_panel.dart';
import 'infrastructure_list_screen.dart';
import 'layers_sheet.dart';
import 'map_style.dart';
import 'route_panel.dart';
import 'search_screen.dart';

/// Vista previa a la carga, entre Módulos y Campo Universitario; luego se encuadran ambas zonas.
const _initialCenter = LatLng(-17.7765, -63.1945);
const _initialZoom = 15.0;
const _initialZones = {'MOD', 'CAM'};
const _maxFitZoom = 18.0;

/// Mapa universitario principal: zonas, senderos e infraestructura de la API.
class CampusMapScreen extends StatefulWidget {
  /// Inyectable en pruebas; por defecto consume la API configurada.
  final CampusController? controller;

  /// Inyectable en pruebas; por defecto consulta rutas a la API configurada.
  final RouteController? routeController;

  /// Las pruebas lo desactivan para no descargar teselas.
  final bool showTiles;

  const CampusMapScreen({
    super.key,
    this.controller,
    this.routeController,
    this.showTiles = true,
  });

  @override
  State<CampusMapScreen> createState() => _CampusMapScreenState();
}

class _CampusMapScreenState extends State<CampusMapScreen> {
  late final CampusController _c =
      widget.controller ?? CampusController(CampusApi());
  late final RouteController _r =
      widget.routeController ?? RouteController(CampusApi());
  final _scaffold = GlobalKey<ScaffoldState>();
  final _map = MapController();
  final _zoneHits = LayerHitNotifier<Object>(null);
  final _shapeHits = LayerHitNotifier<Object>(null);
  final _pathHits = LayerHitNotifier<Object>(null);

  bool _mapReady = false;
  bool _initialFitDone = false;
  bool _locating = false;
  LatLng? _user;

  /// Panel "Cómo llegar" abierto; mientras tanto se oculta la ficha de selección.
  bool _routing = false;
  Object? _fittedRoute;

  // Para detectar el fin de una recarga y si cambió la red de senderos
  bool _wasRefreshing = false;
  late int _networkVersion = _c.networkVersion;

  @override
  void initState() {
    super.initState();
    _c.addListener(_onControllerChange);
    _r.addListener(_onRouteChange);
    if (_c.status != LoadStatus.ready) _c.load();
  }

  @override
  void dispose() {
    _c.removeListener(_onControllerChange);
    if (widget.controller == null) _c.dispose();
    _r.removeListener(_onRouteChange);
    if (widget.routeController == null) _r.dispose();
    _zoneHits.dispose();
    _shapeHits.dispose();
    _pathHits.dispose();
    super.dispose();
  }

  void _onControllerChange() {
    if (!mounted) return;
    setState(() {});
    _fitInitialZones();
    if (_c.networkVersion != _networkVersion) {
      // Solo un cambio de senderos invalida el recorrido; otros datos nuevos no lo afectan
      _networkVersion = _c.networkVersion;
      _r.invalidateResult();
    }
    if (_wasRefreshing && !_c.refreshing) {
      if (_c.refreshError case final error?) {
        _snack(
          '$error Se mantienen los datos anteriores.',
          action: SnackBarAction(label: 'Reintentar', onPressed: _c.load),
        );
      } else {
        _snack('Datos actualizados.');
      }
    }
    _wasRefreshing = _c.refreshing;
  }

  /// Encuadra el recorrido una vez por resultado nuevo.
  void _onRouteChange() {
    if (!mounted) return;
    setState(() {});
    final result = _r.result;
    if (result != null && result.isFound && !identical(result, _fittedRoute)) {
      _fittedRoute = result;
      _fit([...result.line!, ?_r.origin, ?_r.destination]);
    }
  }

  void _openRouting() {
    _c.select(null);
    setState(() => _routing = true);
    if (_r.origin == null) _r.pick(RouteEnd.origin);
  }

  void _closeRouting() {
    _r.clear();
    setState(() => _routing = false);
  }

  /// Pulsación larga: atajo para fijar el origen y luego el destino sin abrir menús.
  void _onLongPress(LatLng point) {
    if (!_routing) _openRouting();
    if (_r.origin == null) {
      _r.setOrigin(point);
    } else {
      _r.setDestination(point);
    }
  }

  Future<void> _useMyLocationAsOrigin() async {
    final p = await _position();
    if (p != null && mounted) _r.setOrigin(p, fromUserLocation: true);
  }

  /// Encuadra MOD y CAM una vez; el usuario puede desplazarse libremente a VAL u otras sedes.
  void _fitInitialZones() {
    if (_initialFitDone || !_mapReady || _c.status != LoadStatus.ready) return;
    _initialFitDone = true;
    final zones = _c.catalog.zones;
    final preferred = zones.where((z) => _initialZones.contains(z.code));
    _fit([
      for (final z in (preferred.isEmpty ? zones : preferred))
        ...z.shape.points,
    ]);
  }

  void _fit(List<LatLng> points) {
    if (points.isEmpty || !_mapReady) return;
    if (points.length == 1) {
      _map.move(points.first, _maxFitZoom);
      return;
    }
    _map.fitCamera(
      CameraFit.bounds(
        bounds: LatLngBounds.fromPoints(points),
        // Margen para la barra de búsqueda arriba y la ficha abajo
        padding: const EdgeInsets.fromLTRB(32, 150, 64, 220),
        maxZoom: _maxFitZoom,
      ),
    );
  }

  /// Selecciona y encuadra; si el registro no tiene ubicación solo se muestra su ficha.
  void _show(Object item) {
    _c.select(item);
    _fit(_c.catalog.focusPoints(item));
  }

  void _onLayerTap(LayerHitNotifier<Object> hits) {
    final values = hits.value?.hitValues;
    if (values != null && values.isNotEmpty) _c.select(values.first);
  }

  Future<void> _openSearch() async {
    final item = await Navigator.of(context).push<Object>(
      MaterialPageRoute(builder: (_) => SearchScreen(controller: _c)),
    );
    if (item != null && mounted) _show(item);
  }

  Future<void> _openList() async {
    final item = await Navigator.of(context).push<Object>(
      MaterialPageRoute(
        builder: (_) => InfrastructureListScreen(controller: _c),
      ),
    );
    if (item != null && mounted) _show(item);
  }

  /// Modo Apuntar con los elementos ya cargados (sin peticiones nuevas); vuelve con la ficha elegida.
  Future<void> _openPointing() async {
    final element = await Navigator.of(context).push<SpatialElement>(
      MaterialPageRoute(
        builder: (_) => CampusPointingScreen(elements: _c.catalog.elements),
      ),
    );
    if (element != null && mounted) _show(element);
  }

  void _openLayers() {
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (_) => SafeArea(child: LayersSheet(controller: _c)),
    );
  }

  Future<void> _locate() async {
    final p = await _position();
    if (p != null && mounted) _map.move(p, 17);
  }

  /// Posición opcional y única, pedida a demanda (sin seguimiento continuo):
  /// sin permiso el mapa sigue funcionando.
  Future<LatLng?> _position() async {
    if (_locating) return null;
    setState(() => _locating = true);
    try {
      if (!await Geolocator.isLocationServiceEnabled()) {
        _snack('Activá el GPS del celular para ver tu ubicación.');
        return null;
      }
      var permission = await Geolocator.checkPermission();
      if (permission == LocationPermission.denied) {
        permission = await Geolocator.requestPermission();
      }
      if (permission == LocationPermission.deniedForever) {
        _snack(
          'El permiso de ubicación está bloqueado. Podés habilitarlo en Ajustes.',
          action: SnackBarAction(
            label: 'Ajustes',
            onPressed: Geolocator.openAppSettings,
          ),
        );
        return null;
      }
      if (permission == LocationPermission.denied) {
        _snack(
          'Sin permiso de ubicación: el mapa funciona igual, sin tu posición.',
        );
        return null;
      }
      final p = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.high,
          timeLimit: Duration(seconds: 15),
        ),
      );
      if (!mounted) return null;
      setState(() => _user = LatLng(p.latitude, p.longitude));
      return _user;
    } catch (_) {
      _snack('No se pudo obtener tu ubicación.');
      return null;
    } finally {
      if (mounted) setState(() => _locating = false);
    }
  }

  void _snack(String text, {SnackBarAction? action}) {
    if (!mounted) return;
    ScaffoldMessenger.of(
      context,
    ).showSnackBar(SnackBar(content: Text(text), action: action));
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      key: _scaffold,
      drawer: _drawer(),
      body: Stack(
        children: [
          _mapView(),
          SafeArea(child: _topBar()),
          Positioned(
            right: 12,
            bottom: _panelOpen ? null : 24,
            top: _panelOpen ? 170 : null,
            child: SafeArea(child: _actions()),
          ),
          if (_routing)
            Align(
              alignment: Alignment.bottomCenter,
              child: SafeArea(child: _routeCard()),
            )
          else if (_c.selection != null)
            Align(
              alignment: Alignment.bottomCenter,
              child: SafeArea(child: _infoCard()),
            ),
        ],
      ),
    );
  }

  bool get _panelOpen => _routing || _c.selection != null;

  /// Al elegir puntos los toques van al mapa, no a la selección de capas.
  VoidCallback? _layerTap(LayerHitNotifier<Object> hits) =>
      _r.isPicking ? null : () => _onLayerTap(hits);

  Widget _mapView() {
    final catalog = _c.catalog;
    final selected = _c.selection;
    final zoneStyle = layerStyles[MapLayer.zones]!;
    final infraStyle = layerStyles[MapLayer.infrastructure]!;
    final located = [
      if (_c.isVisible(MapLayer.infrastructure))
        for (final e in catalog.elements)
          if (e.located) e,
    ];
    final attributions = {
      for (final z in catalog.zones)
        if (z.provenance.attribution.isNotEmpty) z.provenance.attribution,
    };
    return FlutterMap(
      mapController: _map,
      options: MapOptions(
        initialCenter: _initialCenter,
        initialZoom: _initialZoom,
        onMapReady: () {
          _mapReady = true;
          _fitInitialZones();
        },
        onTap: (_, point) => _r.mapTapped(point),
        onLongPress: (_, point) => _onLongPress(point),
      ),
      children: [
        if (widget.showTiles)
          TileLayer(
            urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
            // OSM exige identificar la app; sin esto bloquea los tiles.
            userAgentPackageName: 'bo.edu.sig.apunta_descubre',
          ),
        if (_c.isVisible(MapLayer.zones))
          GestureDetector(
            onTap: _layerTap(_zoneHits),
            child: PolygonLayer<Object>(
              hitNotifier: _zoneHits,
              polygons: [
                for (final z in catalog.zones)
                  for (final rings in z.shape.polygons)
                    Polygon<Object>(
                      points: rings.first,
                      holePointsList: rings.length > 1
                          ? rings.sublist(1)
                          : null,
                      color: zoneStyle.color.withValues(alpha: 0.10),
                      borderColor: identical(z, selected)
                          ? selectedColor
                          : zoneStyle.color,
                      borderStrokeWidth: identical(z, selected)
                          ? 4
                          : zoneStyle.strokeWidth,
                      hitValue: z,
                    ),
              ],
            ),
          ),
        GestureDetector(
          onTap: _layerTap(_shapeHits),
          child: PolygonLayer<Object>(
            hitNotifier: _shapeHits,
            polygons: [
              for (final e in located)
                if (e.shape case final PolygonShape shape)
                  for (final rings in shape.polygons)
                    Polygon<Object>(
                      points: rings.first,
                      holePointsList: rings.length > 1
                          ? rings.sublist(1)
                          : null,
                      color: infraStyle.color.withValues(alpha: 0.25),
                      borderColor: identical(e, selected)
                          ? selectedColor
                          : infraStyle.color,
                      borderStrokeWidth: 2,
                      hitValue: e,
                    ),
            ],
          ),
        ),
        GestureDetector(
          onTap: _layerTap(_pathHits),
          child: PolylineLayer<Object>(
            hitNotifier: _pathHits,
            minimumHitbox: 14,
            polylines: [
              for (final p in catalog.paths)
                if (_c.isVisible(
                  p.kind == PathKind.pedestrian
                      ? MapLayer.pedestrianPaths
                      : MapLayer.internalRoads,
                ))
                  Polyline<Object>(
                    points: p.shape.line,
                    color: identical(p, selected)
                        ? selectedColor
                        : layerStyles[p.kind == PathKind.pedestrian
                                  ? MapLayer.pedestrianPaths
                                  : MapLayer.internalRoads]!
                              .color,
                    strokeWidth:
                        layerStyles[p.kind == PathKind.pedestrian
                                ? MapLayer.pedestrianPaths
                                : MapLayer.internalRoads]!
                            .strokeWidth,
                    hitValue: p,
                  ),
            ],
          ),
        ),
        // Solo la geometría devuelta por la API: nunca una recta entre los puntos pedidos
        if (_r.result?.line case final line?)
          PolylineLayer(
            polylines: [
              Polyline(
                points: line,
                color: routeColor,
                strokeWidth: routeStrokeWidth,
                borderColor: Colors.white,
                borderStrokeWidth: 2,
              ),
            ],
          ),
        MarkerLayer(
          markers: [
            for (final e in located)
              if (e.shape case final PointShape shape)
                Marker(
                  point: shape.point,
                  width: 40,
                  height: 40,
                  child: GestureDetector(
                    onTap: () => _c.select(e),
                    child: Icon(
                      Icons.place,
                      size: identical(e, selected) ? 40 : 32,
                      color: identical(e, selected)
                          ? selectedColor
                          : infraStyle.color,
                      semanticLabel: e.name,
                    ),
                  ),
                ),
            if (_user case final user?)
              Marker(
                point: user,
                width: 28,
                height: 28,
                child: const Icon(
                  Icons.my_location,
                  color: userColor,
                  size: 24,
                  semanticLabel: 'Tu ubicación',
                ),
              ),
            if (_r.origin case final origin?)
              Marker(
                point: origin,
                width: 28,
                height: 28,
                child: Semantics(label: 'Origen', child: RouteEndBadge('A')),
              ),
            if (_r.destination case final destination?)
              Marker(
                point: destination,
                width: 28,
                height: 28,
                child: Semantics(label: 'Destino', child: RouteEndBadge('B')),
              ),
          ],
        ),
        RichAttributionWidget(
          attributions: [
            const TextSourceAttribution('Teselas © OpenStreetMap contributors'),
            for (final a in attributions)
              TextSourceAttribution('Datos $a (ODbL)'),
          ],
        ),
      ],
    );
  }

  Widget _topBar() {
    final zones = _c.catalog.zones;
    return Padding(
      padding: const EdgeInsets.fromLTRB(12, 8, 12, 0),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Material(
            elevation: 3,
            borderRadius: BorderRadius.circular(28),
            child: Row(
              children: [
                IconButton(
                  tooltip: 'Menú',
                  icon: const Icon(Icons.menu),
                  onPressed: () => _scaffold.currentState?.openDrawer(),
                ),
                Expanded(
                  child: InkWell(
                    onTap: _openSearch,
                    child: const Padding(
                      padding: EdgeInsets.symmetric(vertical: 14),
                      child: Text(
                        'Buscar facultades, zonas, servicios…',
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                  ),
                ),
                const Icon(Icons.search),
                IconButton(
                  tooltip: 'Actualizar datos',
                  icon: const Icon(Icons.refresh),
                  onPressed: _c.status == LoadStatus.loading || _c.refreshing
                      ? null
                      : _c.load,
                ),
              ],
            ),
          ),
          if (_c.status == LoadStatus.loading || _c.refreshing)
            const Padding(
              padding: EdgeInsets.only(top: 6),
              child: LinearProgressIndicator(),
            ),
          if (_c.status == LoadStatus.error) _errorBanner(),
          if (zones.isNotEmpty)
            SizedBox(
              height: 48,
              child: ListView(
                scrollDirection: Axis.horizontal,
                padding: const EdgeInsets.only(top: 6),
                children: [
                  for (final z in zones)
                    Padding(
                      padding: const EdgeInsets.only(right: 6),
                      child: ActionChip(
                        avatar: const Icon(Icons.crop_square, size: 16),
                        label: Text(z.name),
                        tooltip: 'Ver zona ${z.code}',
                        onPressed: () => _show(z),
                      ),
                    ),
                ],
              ),
            ),
        ],
      ),
    );
  }

  Widget _errorBanner() {
    return Card(
      margin: const EdgeInsets.only(top: 6),
      color: Theme.of(context).colorScheme.errorContainer,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(12, 4, 4, 4),
        child: Row(
          children: [
            Expanded(
              child: Text(
                _c.errorMessage ?? 'No se pudieron cargar los datos.',
              ),
            ),
            TextButton(onPressed: _c.load, child: const Text('Reintentar')),
          ],
        ),
      ),
    );
  }

  Widget _actions() {
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.end,
      children: [
        FloatingActionButton.extended(
          heroTag: 'point',
          tooltip: 'Apuntar el celular hacia un edificio',
          onPressed: _c.status == LoadStatus.ready ? _openPointing : null,
          icon: const Icon(Icons.explore),
          label: const Text('Apuntar'),
        ),
        const SizedBox(height: 8),
        FloatingActionButton.small(
          heroTag: 'route',
          tooltip: 'Cómo llegar',
          onPressed: _routing ? null : _openRouting,
          child: const Icon(Icons.directions_walk),
        ),
        const SizedBox(height: 8),
        FloatingActionButton.small(
          heroTag: 'layers',
          tooltip: 'Capas y leyenda',
          onPressed: _openLayers,
          child: const Icon(Icons.layers_outlined),
        ),
        const SizedBox(height: 8),
        FloatingActionButton.small(
          heroTag: 'list',
          tooltip: 'Listado de infraestructura',
          onPressed: _openList,
          child: const Icon(Icons.list_alt),
        ),
        const SizedBox(height: 8),
        FloatingActionButton.small(
          heroTag: 'locate',
          tooltip: 'Mi ubicación',
          onPressed: _locate,
          child: _locating
              ? const SizedBox(
                  width: 18,
                  height: 18,
                  child: CircularProgressIndicator(strokeWidth: 2),
                )
              : const Icon(Icons.my_location),
        ),
      ],
    );
  }

  Widget _routeCard() {
    return Card(
      margin: const EdgeInsets.all(12),
      child: ConstrainedBox(
        constraints: BoxConstraints(
          maxHeight: MediaQuery.sizeOf(context).height * 0.45,
        ),
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(16, 4, 8, 12),
          child: RoutePanel(
            controller: _r,
            locating: _locating,
            onUseMyLocation: _useMyLocationAsOrigin,
            onClose: _closeRouting,
          ),
        ),
      ),
    );
  }

  Widget _infoCard() {
    final item = _c.selection!;
    final points = _c.catalog.focusPoints(item);
    return Card(
      margin: const EdgeInsets.all(12),
      child: ConstrainedBox(
        constraints: BoxConstraints(
          maxHeight: MediaQuery.sizeOf(context).height * 0.4,
        ),
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(16, 8, 8, 8),
          child: InfoPanel(
            item: item,
            catalog: _c.catalog,
            onClose: () => _c.select(null),
            onShowOnMap: points.isEmpty ? null : () => _fit(points),
          ),
        ),
      ),
    );
  }

  Widget _drawer() {
    return Drawer(
      child: SafeArea(
        child: ListView(
          children: [
            ListTile(
              title: Text(
                'Mapa UAGRM',
                style: Theme.of(context).textTheme.titleLarge,
              ),
              subtitle: const Text('Universidad Autónoma Gabriel René Moreno'),
            ),
            const Divider(),
            ListTile(
              leading: const Icon(Icons.search),
              title: const Text('Buscar'),
              onTap: () {
                Navigator.pop(context);
                _openSearch();
              },
            ),
            ListTile(
              leading: const Icon(Icons.list_alt),
              title: const Text('Infraestructura'),
              onTap: () {
                Navigator.pop(context);
                _openList();
              },
            ),
            ListTile(
              leading: const Icon(Icons.explore),
              title: const Text('Apuntar'),
              subtitle: const Text('Orientá el celular hacia un edificio'),
              enabled: _c.status == LoadStatus.ready,
              onTap: () {
                Navigator.pop(context);
                _openPointing();
              },
            ),
            ListTile(
              leading: const Icon(Icons.refresh),
              title: const Text('Actualizar datos'),
              subtitle: const Text(
                'Trae la infraestructura registrada recientemente',
              ),
              onTap: () {
                Navigator.pop(context);
                _c.load();
              },
            ),
            const Divider(),
            // Capacidad histórica conservada, separada del mapa universitario
            ListTile(
              leading: const Icon(Icons.account_balance_outlined),
              title: const Text('Lugares patrimoniales'),
              subtitle: const Text('Catálogo histórico del casco viejo'),
              onTap: () {
                Navigator.pop(context);
                Navigator.of(
                  context,
                ).push(MaterialPageRoute(builder: (_) => const MapScreen()));
              },
            ),
          ],
        ),
      ),
    );
  }
}
