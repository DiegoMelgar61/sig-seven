import 'package:flutter/material.dart';

import 'features/campus/presentation/campus_map_screen.dart';

void main() => runApp(const UagrmMapApp());

class UagrmMapApp extends StatelessWidget {
  const UagrmMapApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Mapa UAGRM',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorSchemeSeed: const Color(0xFF0D47A1),
        useMaterial3: true,
      ),
      home: const CampusMapScreen(),
    );
  }
}
