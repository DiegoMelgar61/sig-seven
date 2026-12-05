import 'package:flutter/material.dart';

import 'core/api_client.dart';
import 'features/campus/presentation/campus_map_screen.dart';
import 'features/campus/presentation/info_panel.dart';
import 'features/photo_search/data/photo_api.dart';
import 'features/photo_search/presentation/photo_search_screen.dart';
import 'features/places/presentation/map_screen.dart';
import 'features/pointing/presentation/campus_pointing_screen.dart';

void main() => runApp(const UagrmMapApp());

class UagrmMapApp extends StatefulWidget {
  const UagrmMapApp({super.key});

  @override
  State<UagrmMapApp> createState() => _UagrmMapAppState();
}

class _UagrmMapAppState extends State<UagrmMapApp> {
  final _client = ApiClient();
  late final _photoApi = PhotoApi(_client);

  @override
  void dispose() {
    _client.close();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Mapa UAGRM',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorSchemeSeed: const Color(0xFF0D47A1),
        useMaterial3: true,
      ),
      home: CampusMapScreen(
        apiClient: _client,
        photoSearchBuilder: (_, activeZoneCode, zoneNameOf) =>
            PhotoSearchScreen(
              api: _photoApi,
              activeZoneCode: activeZoneCode,
              zoneNameOf: zoneNameOf,
            ),
        pointingBuilder: (_, changes, catalog, zone) => CampusPointingScreen(
          changes: changes,
          catalog: catalog,
          zone: zone,
          infoBuilder: (_, item, catalog, {required onClose, onShowOnMap}) =>
              InfoPanel(
                item: item,
                catalog: catalog,
                onClose: onClose,
                onShowOnMap: onShowOnMap,
              ),
        ),
        placesBuilder: (_) => const MapScreen(),
      ),
    );
  }
}
