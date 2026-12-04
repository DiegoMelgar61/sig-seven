import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:geolocator/geolocator.dart';
import 'package:latlong2/latlong.dart';

import '../../../core/api_client.dart';
import '../../photo_search/domain/photo_result.dart';
import '../application/campus_controller.dart';
import '../application/route_controller.dart';
import '../data/campus_api.dart';
import '../domain/catalog.dart';
import '../domain/geometry.dart';
import '../domain/labels.dart';
import '../domain/models.dart';
import '../domain/zone_proximity.dart';
import 'campus_actions.dart';
import 'info_panel.dart';
import 'infrastructure_list_screen.dart';
import 'layers_sheet.dart';
import 'map_style.dart';
import 'route_panel.dart';
import 'search_screen.dart';

/// Pantalla de apuntado: aviso de cambios, catálogo del campus activo y campus activo (ambos leídos al momento).
typedef PointingBuilder =
    Widget Function(
      BuildContext context,
      Listenable changes,
      CampusCatalog Function() catalog,
      Zone? Function() zone,
    );

/// Vista previa de la ciudad mientras no hay datos; luego se encuadran las zonas del catálogo.
const _initialCenter = LatLng(-17.7765, -63.1945);
const _initialZoom = 15.0;
const _maxFitZoom = 18.0;

/// Margen (≈1,5 km) alrededor del campus activo para ver sus accesos sin recorrer la ciudad.
const _campusPaddingDeg = 0.015;

/// Pantalla de búsqueda por foto; recibe el campus activo para ofrecer cambiar de campus.
typedef PhotoSearchBuilder =
    Widget Function(
      BuildContext context,
      String? activeZoneCode,
      String? Function(String code) zoneNameOf,
    );

/// Mapa universitario principal: zonas, senderos e infraestructura de la API.
class CampusMapScreen extends StatefulWidget {
  /// Inyectable en pruebas; por defecto consume la API configurada.
  final CampusController? controller;

  /// Inyectable en pruebas; por defecto consulta rutas a la API configurada.
  final RouteController? routeController;

  /// Las pruebas lo desactivan para no descargar teselas.
  final bool showTiles;
  final PhotoSearchBuilder? photoSearchBuilder;
  final PointingBuilder? pointingBuilder;
  final WidgetBuilder? placesBuilder;
  final ApiClient? apiClient;

  const CampusMapScreen({
    super.key,
    this.controller,
    this.routeController,
    this.showTiles = true,
    this.photoSearchBuilder,
    this.pointingBuilder,
    this.placesBuilder,
    this.apiClient,
  });

  @override
  State<CampusMapScreen> createState() => _CampusMapScreenState();
}

class _CampusMapScreenState extends State<CampusMapScreen> {
  late final _api = CampusApi(widget.apiClient);
  late final CampusController _c = widget.controller ?? CampusController(_api);
  late final RouteController _r =
      widget.routeController ?? RouteController(_api);
  final _scaffold = GlobalKey<ScaffoldState>();
  // Se recrea con cada campus: un controlador con cámara vieja rechaza el límite nuevo
  var _map = MapController();
  final _zoneHits = LayerHitNotifier<Object>(null);
  final _shapeHits = LayerHitNotifier<Object>(null);
  final _pathHits = LayerHitNotifier<Object>(null);

  bool _mapReady = false;

  /// Encuadre pedido mientras el mapa nuevo aún no estaba listo.
  (int, List<LatLng>)? _deferredFit;
  bool _initialFitDone = false;
  int _zoneVersion = 0;
  bool _locating = false;
  LatLng? _user;
  int _selectionIntent = 0;
  int _cameraIntent = 0;

  /// Panel "Cómo llegar" abierto; mientras tanto se oculta la ficha de selección.
  bool _routing = false;
  Object? _fittedRoute;

  // Para detectar el fin de una recarga y si cambió la red de senderos
  bool _wasRefreshing = false;
  int _networkVersion = 0;

  @override
  void initState() {
    super.initState();
    _zoneVersion = _c.zoneVersion;
    // Se lee al abrir: de forma diferida, el primer cambio de senderos podía pasar inadvertido
    _networkVersion = _c.networkVersion;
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
    _map.dispose();
    _zoneHits.dispose();
    _shapeHits.dispose();
    _pathHits.dispose();
    super.dispose();
  }

  void _onControllerChange() {
    if (!mounted) return;
    setState(() {});
    if (_c.zoneVersion != _zoneVersion) {
      _zoneVersion = _c.zoneVersion;
      _onZoneChanged();
    } else {
      _fitCampus();
    }
    _showNotices();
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

  /// Otro campus: el recorrido y los puntos elegidos ya no valen y la cámara pasa a él.
  void _onZoneChanged() {
    _r.clear();
    // Sin campus no hay red donde trazar: se cierra la ruta en vez de aceptar cualquier punto
    if (_c.activeZone == null) _routing = false;
    if (_routing) _r.pick(RouteEnd.origin);
    final old = _map;
    _map = MapController();
    _mapReady = false;
    _initialFitDone = false;
    // Se libera tras el cuadro: el mapa anterior aún usa el controlador al reconstruirse
    WidgetsBinding.instance.addPostFrameCallback((_) => old.dispose());
  }

  void _showNotices() {
    if (_c.lostZoneCode case final code?) {
      _snack(
        'El campus $code ya no existe en el catálogo actualizado. Elige otro campus.',
      );
    }
    if (_c.lostSelectionNotice case final notice?) _snack(notice);
    if ((_c.movedSelection, _c.movedSelectionNotice) case (
      final item?,
      final notice?,
    )) {
      // El cambio de campus queda en manos del usuario; sin destino conocido no hay acción
      final zone = _c.movedSelectionZone;
      _snack(
        notice,
        action: zone == null
            ? null
            : SnackBarAction(
                label: 'Ver en ${zone.code}',
                onPressed: () {
                  if (_c.catalog.find(item) case final live?) _show(live);
                },
              ),
      );
    }
    _c.clearNotices();
  }

  /// Límite de navegación del campus activo; null si no hay campus.
  LatLngBounds? _campusBounds(Zone? zone) {
    if (zone == null || zone.shape.points.isEmpty) return null;
    final bounds = LatLngBounds.fromPoints(zone.shape.points);
    return LatLngBounds(
      LatLng(bounds.south - _campusPaddingDeg, bounds.west - _campusPaddingDeg),
      LatLng(bounds.north + _campusPaddingDeg, bounds.east + _campusPaddingDeg),
    );
  }

  /// Un punto elegido para la ruta debe caer dentro del campus (o junto a él, por sus accesos).
  bool _acceptRoutePoint(LatLng point) {
    final zone = _c.activeZone;
    if (zone != null &&
        zoneProximity(point, zone).proximity != ZoneProximity.outside) {
      return true;
    }
    _snack('Elige un punto dentro del campus seleccionado.');
    return false;
  }

  /// Encuadra el recorrido una vez por resultado nuevo.
  void _onRouteChange() {
    if (!mounted) return;
    setState(() {});
    final result = _r.result;
    if (_routing &&
        result != null &&
        result.isFound &&
        !identical(result, _fittedRoute)) {
      _fittedRoute = result;
      _fit([...result.line!, ?_r.origin, ?_r.destination]);
    }
  }

  void _openRouting() {
    if (_c.activeZone == null) {
      _snack('Elige un campus para trazar una ruta.');
      return;
    }
    _selectionIntent++;
    setState(() => _routing = true);
    if (_r.origin == null) _r.pick(RouteEnd.origin);
    if (_r.result?.line case final line?) {
      _fit([...line, ?_r.origin, ?_r.destination]);
    }
  }

  void _closeRouting() {
    setState(() => _routing = false);
    if (_c.selection case final item?) _fit(_c.view.focusPoints(item));
  }

  /// Pulsación larga: atajo para fijar el origen y luego el destino sin abrir menús.
  void _onLongPress(LatLng point) {
    if (!_routing) _openRouting();
    if (!_routing || !_acceptRoutePoint(point)) return;
    if (_r.origin == null) {
      _r.setOrigin(point);
    } else {
      _r.setDestination(point);
    }
  }

  Future<void> _useMyLocationAsOrigin() async {
    final inputVersion = _r.inputVersion;
    final status = _r.status;
    final p = await _position(warnOutside: false);
    if (p != null &&
        mounted &&
        _routing &&
        _r.inputVersion == inputVersion &&
        _r.status == status) {
      final zone = _c.activeZone;
      if (zone != null &&
          zoneProximity(p, zone).proximity == ZoneProximity.outside) {
        // Nunca se crea un tramo sintético desde fuera del campus: el origen se elige a mano
        _snack(
          'Tu ubicación está fuera del campus seleccionado. Elige el origen tocando el mapa.',
        );
        return;
      }
      _r.setOrigin(p, fromUserLocation: true);
    }
  }

  /// Encuadra el campus activo, o todas las zonas mientras no se elija uno; una vez por cambio.
  void _fitCampus() {
    if (_initialFitDone || !_mapReady || _c.status != LoadStatus.ready) return;
    _initialFitDone = true;
    final active = _c.activeZone;
    _fit([
      for (final z in active == null ? _c.catalog.zones : [active])
        ...z.shape.points,
    ]);
  }

  void _fit(List<LatLng> points) {
    if (points.isEmpty) return;
    final intent = ++_cameraIntent;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted || intent != _cameraIntent) return;
      if (!_mapReady) {
        _deferredFit = (intent, points);
        return;
      }
      final size = _map.camera.nonRotatedSize;
      // La ficha tiene espacio propio; el encuadre usa el tamaño real del mapa.
      _map.fitCamera(
        CameraFit.bounds(
          bounds: LatLngBounds.fromPoints(points),
          padding: EdgeInsets.fromLTRB(
            size.width * .08,
            (size.height * .36).clamp(0, 112).toDouble(),
            size.width * .08,
            size.height * .12,
          ),
          maxZoom: _maxFitZoom,
        ),
      );
    });
    WidgetsBinding.instance.ensureVisualUpdate();
  }

  /// Selecciona y encuadra; si el registro no tiene ubicación solo se muestra su ficha.
  void _show(Object item) {
    // Un registro de otro campus nunca se dibuja en el activo: se cambia de campus primero
    if (_zoneCodeOf(item) case final code? when code != _c.activeZoneCode) {
      _c.selectZone(code);
    }
    final elements = switch (item) {
      SpatialElement e => [e],
      OrgUnit u => _c.view.locatedElementsOf(u),
      Service s => [?_c.view.elementById(s.elementId)],
      _ => const <SpatialElement>[],
    };
    if (item is Zone && !_c.isVisible(MapLayer.zones)) {
      _c.toggleLayer(MapLayer.zones);
    }
    _c.revealElements(elements);
    _selectOnMap(item);
    // Solo la parte del campus activo: una unidad en dos campus no mezcla encuadres
    _fit(_c.view.focusPoints(item));
  }

  /// Campus al que pertenece un registro; las unidades se ubican por sus elementos.
  String? _zoneCodeOf(Object item) => switch (item) {
    Zone z => z.code,
    SpatialElement e => e.zone,
    CampusPath p => p.zone,
    Service s => s.zone,
    OrgUnit u => _unitZoneCode(u),
    _ => null,
  };

  String? _unitZoneCode(OrgUnit unit) {
    final zones = [for (final e in _c.catalog.locatedElementsOf(unit)) e.zone];
    return zones.contains(_c.activeZoneCode)
        ? _c.activeZoneCode
        : zones.firstOrNull;
  }

  /// Elegir campus desde el selector: cambia la vista y encuadra la zona.
  void _chooseZone(Zone zone) {
    _selectionIntent++;
    _cameraIntent++;
    if (zone.code == _c.activeZoneCode) {
      _fit(zone.shape.points);
    } else {
      _c.selectZone(zone.code);
    }
  }

  void _selectOnMap(Object? item) {
    _selectionIntent++;
    _cameraIntent++;
    if (_routing) setState(() => _routing = false);
    _c.select(item);
  }

  void _onLayerTap(LayerHitNotifier<Object> hits) {
    final values = hits.value?.hitValues;
    if (values != null && values.isNotEmpty) _selectOnMap(values.first);
  }

  Future<void> _openCatalogScreen(WidgetBuilder builder) async {
    final intent = ++_selectionIntent;
    final item = await Navigator.of(
      context,
    ).push<Object>(MaterialPageRoute(builder: builder));
    if (!mounted || intent != _selectionIntent || item == null) return;
    final current = _c.catalog.find(item);
    if (current == null) {
      _snack('El resultado ya no está en el catálogo.');
      return;
    }
    _show(current);
  }

  Future<void> _openSearch() =>
      _openCatalogScreen((_) => SearchScreen(controller: _c));

  Future<void> _openPhotoSearch() async {
    final builder = widget.photoSearchBuilder;
    if (builder == null) return;
    final intent = ++_selectionIntent;
    final selected = await Navigator.of(context).push<PhotoCandidate>(
      MaterialPageRoute(
        builder: (context) => builder(
          context,
          _c.activeZoneCode,
          (code) => _c.catalog.zoneByCode(code)?.name,
        ),
      ),
    );
    final id = selected?.elementId;
    final code = selected?.elementCode;
    if (!mounted ||
        intent != _selectionIntent ||
        id == null ||
        code == null ||
        selected?.located != true) {
      return;
    }
    if (_c.catalog.elementByIdentity(id, code)?.located != true ||
        _c.refreshing) {
      // El resultado debe existir en la misma instantánea que dibuja el marcador.
      await _c.load();
    }
    if (!mounted || intent != _selectionIntent) return;
    final element = _c.catalog.elementByIdentity(id, code);
    if (element == null || !element.located) {
      _snack('El resultado no tiene una ubicación disponible en el mapa.');
      return;
    }
    _show(element);
  }

  Future<void> _openList() =>
      _openCatalogScreen((_) => InfrastructureListScreen(controller: _c));

  /// Modo Apuntar sobre el campus activo, siempre actual y sin peticiones nuevas; vuelve con el elemento elegido.
  Future<void> _openPointing() async {
    if (widget.pointingBuilder case final builder?) {
      await _openCatalogScreen(
        (context) => builder(context, _c, () => _c.view, () => _c.activeZone),
      );
    }
  }

  void _openLayers() {
    _selectionIntent++;
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (context) => Padding(
        padding: EdgeInsets.only(
          bottom: MediaQuery.viewInsetsOf(context).bottom,
        ),
        child: SafeArea(child: LayersSheet(controller: _c)),
      ),
    );
  }

  Future<void> _locate() async {
    final intent = ++_selectionIntent;
    final p = await _position();
    if (p != null && mounted && intent == _selectionIntent) {
      _cameraIntent++;
      _map.move(p, 17);
    }
  }

  /// Posición opcional y única, pedida a demanda (sin seguimiento continuo):
  /// sin permiso el mapa sigue funcionando.
  Future<LatLng?> _position({bool warnOutside = true}) async {
    if (_locating) return null;
    setState(() => _locating = true);
    try {
      if (!await Geolocator.isLocationServiceEnabled()) {
        _snack('Activa el GPS del celular para ver tu ubicación.');
        return null;
      }
      var permission = await Geolocator.checkPermission();
      if (permission == LocationPermission.denied) {
        permission = await Geolocator.requestPermission();
      }
      if (permission == LocationPermission.deniedForever) {
        _snack(
          'El permiso de ubicación está bloqueado. Puedes habilitarlo en Ajustes.',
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
      final zone = _c.activeZone;
      if (warnOutside && zone != null) {
        // Aviso sin mover ni recortar el marcador: la posición real nunca se corrige
        if (zoneProximityNotice(zoneProximity(_user!, zone))
            case final notice?) {
          _snack(notice);
        }
      }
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
      bottomNavigationBar: CampusActions(
        onPointing:
            _c.status == LoadStatus.ready && widget.pointingBuilder != null
            ? _openPointing
            : null,
        onRoute: _routing ? null : _openRouting,
        onLayers: _openLayers,
        onTable: _openList,
        onLocate: _locating ? null : _locate,
        locating: _locating,
      ),
      body: LayoutBuilder(
        builder: (context, constraints) {
          final panelHeight = constraints.maxHeight * .43;
          return Column(
            children: [
              Expanded(
                child: Stack(
                  fit: StackFit.expand,
                  children: [
                    _mapView(),
                    if (_needsCampusChoice) _campusChoice(),
                    SafeArea(bottom: false, child: _topBar()),
                  ],
                ),
              ),
              if (_routing)
                _routeCard(panelHeight)
              else if (_c.selection != null)
                _infoCard(panelHeight),
            ],
          );
        },
      ),
    );
  }

  /// Al elegir puntos los toques van al mapa, no a la selección de capas.
  VoidCallback? _layerTap(LayerHitNotifier<Object> hits) =>
      _routing && _r.isPicking ? null : () => _onLayerTap(hits);

  Widget _mapView() {
    final catalog = _c.view;
    final selected = _c.selection;
    final zoneStyle = layerStyles[MapLayer.zones]!;
    final infraStyle = layerStyles[MapLayer.infrastructure]!;
    final active = _c.activeZone;
    final bounds = _campusBounds(active);
    final located = [
      if (_c.isVisible(MapLayer.infrastructure))
        for (final e in _c.filteredElements)
          if (e.located) e,
    ];
    // La vista ya solo trae los senderos del campus activo
    final visiblePaths = catalog.paths.where(
      (path) => _c.isVisible(
        path.kind == PathKind.pedestrian
            ? MapLayer.pedestrianPaths
            : MapLayer.internalRoads,
      ),
    );
    final attributions = {
      for (final z in catalog.zones)
        if (z.provenance.attribution.isNotEmpty) z.provenance.attribution,
      for (final e in located)
        if (e.provenance.attribution.isNotEmpty) e.provenance.attribution,
      for (final p in visiblePaths)
        if (p.provenance.attribution.isNotEmpty) p.provenance.attribution,
    };
    return FlutterMap(
      key: ValueKey(_c.activeZoneCode),
      mapController: _map,
      options: MapOptions(
        initialCenter: bounds?.center ?? _initialCenter,
        initialZoom: _initialZoom,
        // Con campus activo el centro no sale de su entorno; sin campus la cámara es libre
        cameraConstraint: bounds == null
            ? const CameraConstraint.unconstrained()
            : CameraConstraint.containCenter(bounds: bounds),
        onMapReady: () {
          _mapReady = true;
          if (_deferredFit case (final intent, final points)?) {
            _deferredFit = null;
            if (intent == _cameraIntent) {
              // El encuadre pedido sustituye al del campus: un aviso posterior no debe pisarlo
              _initialFitDone = true;
              _fit(points);
              return;
            }
          }
          _fitCampus();
        },
        onTap: (_, point) {
          if (_routing && (!_r.isPicking || _acceptRoutePoint(point))) {
            _r.mapTapped(point);
          }
        },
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
                      // Los otros campus se atenúan y no se pueden tocar
                      color: zoneStyle.color.withValues(
                        alpha: z.code == active?.code ? 0.10 : 0.03,
                      ),
                      borderColor: identical(z, selected)
                          ? selectedColor
                          : zoneStyle.color.withValues(
                              alpha: active == null || z.code == active.code
                                  ? 1
                                  : 0.35,
                            ),
                      borderStrokeWidth: identical(z, selected)
                          ? 4
                          : zoneStyle.strokeWidth,
                      hitValue: z.code == active?.code ? z : null,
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
              for (final p in visiblePaths)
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
                    onTap: _routing && _r.isPicking
                        ? null
                        : () => _selectOnMap(e),
                    child: Icon(
                      Icons.place,
                      size: identical(e, selected) ? 40 : 32,
                      color: identical(e, selected)
                          ? selectedColor
                          : infraStyle.color,
                      semanticLabel: displayName(e, e.categoryName),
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
                    child: ConstrainedBox(
                      constraints: const BoxConstraints(minHeight: 48),
                      child: const Row(
                        children: [
                          Icon(Icons.search, size: 20),
                          SizedBox(width: 6),
                          Expanded(
                            child: Text(
                              'Buscar facultades, zonas, servicios…',
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
                if (widget.photoSearchBuilder != null)
                  IconButton(
                    tooltip: 'Buscar por foto',
                    icon: const Icon(Icons.image_search_outlined),
                    onPressed: _openPhotoSearch,
                  ),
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
          if (_c.activeZone case final zone?)
            Padding(
              padding: const EdgeInsets.only(top: 6),
              child: Material(
                elevation: 2,
                color: Theme.of(context).colorScheme.primaryContainer,
                borderRadius: BorderRadius.circular(16),
                child: Padding(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 12,
                    vertical: 4,
                  ),
                  child: Text(
                    'Campus: ${zone.name} (${zone.code})',
                    style: Theme.of(context).textTheme.labelLarge,
                  ),
                ),
              ),
            ),
          if (zones.isNotEmpty || _c.hasElementFilters)
            SizedBox(
              height: 48,
              child: ListView(
                scrollDirection: Axis.horizontal,
                padding: const EdgeInsets.only(top: 6),
                children: [
                  if (_c.hasElementFilters)
                    Padding(
                      padding: const EdgeInsets.only(right: 6),
                      child: ActionChip(
                        avatar: const Icon(Icons.filter_alt_outlined, size: 16),
                        label: Text(
                          'Filtros activos · ${_c.filteredElements.length}',
                        ),
                        onPressed: _openLayers,
                      ),
                    ),
                  for (final z in zones)
                    Padding(
                      padding: const EdgeInsets.only(right: 6),
                      child: ChoiceChip(
                        avatar: const Icon(Icons.crop_square, size: 16),
                        label: Text(z.name),
                        tooltip: 'Ver campus ${z.code}',
                        selected: z.code == _c.activeZoneCode,
                        onSelected: (_) => _chooseZone(z),
                      ),
                    ),
                ],
              ),
            ),
        ],
      ),
    );
  }

  /// Con varios campus y ninguno activo se pide elegir; nunca se adivina el primero.
  bool get _needsCampusChoice =>
      _c.status == LoadStatus.ready &&
      _c.activeZone == null &&
      _c.catalog.zones.length > 1;

  Widget _campusChoice() {
    return Center(
      child: Card(
        margin: const EdgeInsets.all(24),
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 360),
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(16),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(
                  'Elige un campus para comenzar',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(height: 12),
                for (final z in _c.catalog.zones)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: FilledButton.tonal(
                      key: ValueKey('campus-choice-${z.code}'),
                      onPressed: () => _chooseZone(z),
                      child: Text('${z.name} (${z.code})'),
                    ),
                  ),
              ],
            ),
          ),
        ),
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

  Widget _routeCard(double maxHeight) {
    return Card(
      margin: const EdgeInsets.all(12),
      child: ConstrainedBox(
        constraints: BoxConstraints(maxHeight: maxHeight),
        child: Padding(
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

  Widget _infoCard(double maxHeight) {
    final item = _c.selection!;
    final points = _c.view.focusPoints(item);
    return Card(
      margin: const EdgeInsets.all(12),
      child: ConstrainedBox(
        constraints: BoxConstraints(maxHeight: maxHeight),
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(16, 8, 8, 8),
          child: InfoPanel(
            item: item,
            catalog: _c.view,
            onClose: () => _selectOnMap(null),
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
            if (widget.photoSearchBuilder != null)
              ListTile(
                leading: const Icon(Icons.image_search_outlined),
                title: const Text('Buscar por foto'),
                onTap: () {
                  Navigator.pop(context);
                  _openPhotoSearch();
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
            if (widget.pointingBuilder != null)
              ListTile(
                leading: const Icon(Icons.explore),
                title: const Text('Apuntar'),
                subtitle: const Text('Orienta el teléfono hacia un edificio'),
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
            if (widget.placesBuilder case final builder?) ...[
              const Divider(),
              ListTile(
                leading: const Icon(Icons.account_balance_outlined),
                title: const Text('Lugares patrimoniales'),
                subtitle: const Text('Catálogo histórico del casco viejo'),
                onTap: () {
                  _selectionIntent++;
                  Navigator.pop(context);
                  Navigator.of(
                    context,
                  ).push(MaterialPageRoute(builder: builder));
                },
              ),
            ],
          ],
        ),
      ),
    );
  }
}
