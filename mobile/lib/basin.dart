// The Ichkeul catchment drawn on the website's maps: its outline and the 29
// grid sections (static/dashboard/data/ichkeul_basin.geojson, bundled so the
// borders show without a connection).
import 'dart:convert';

import 'package:flutter/services.dart' show rootBundle;
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import 'package:material_ui/material_ui.dart';

import 'format.dart';

class Basin {
  const Basin({required this.outline, required this.sections, this.sectionIds = const []});
  final List<LatLng> outline;
  final List<List<LatLng>> sections;

  /// The grid id of each section (S01…), in the same order as [sections].
  final List<String> sectionIds;

  /// Centre and zoom that show the whole basin on a phone.
  static final centre = LatLng(37.0635, 9.4834);
  static const zoom = 9.6;
}

Future<Basin>? _basin;

/// The basin, read once.
Future<Basin> loadBasin() => _basin ??= _read();

Future<Basin> _read() async {
  final data = jsonDecode(await rootBundle.loadString('assets/data/ichkeul_basin.geojson')) as Map;
  List<LatLng> ring(Map feature) => [
        for (final p in ((feature['geometry'] as Map)['coordinates'] as List).first as List)
          LatLng(((p as List)[1] as num).toDouble(), (p[0] as num).toDouble()),
      ];
  var outline = <LatLng>[];
  final sections = <List<LatLng>>[];
  final ids = <String>[];
  for (final f in (data['features'] as List).cast<Map>()) {
    final kind = (f['properties'] as Map?)?['kind'];
    if (kind == 'outline') {
      outline = ring(f);
    } else if (kind == 'section') {
      sections.add(ring(f));
      ids.add('${(f['properties'] as Map)['id']}');
    }
  }
  return Basin(outline: outline, sections: sections, sectionIds: ids);
}

/// The basin as map layers, in the website's style: thin section lines, and
/// the catchment edge as a light line on a dark halo (on the street map,
/// dark lines instead).
List<Widget> basinLayers(Basin b, {required bool satellite}) => [
      PolylineLayer(polylines: [
        for (final s in b.sections)
          Polyline(
            points: s,
            strokeWidth: 0.8,
            color: satellite ? const Color(0x99FFFFFF) : const Color(0x80414844),
          ),
      ]),
      PolylineLayer(polylines: [
        Polyline(
            points: b.outline, strokeWidth: 5, color: satellite ? const Color(0xBF0B1A22) : const Color(0x40FFFFFF)),
        Polyline(points: b.outline, strokeWidth: 2, color: satellite ? Colors.white : kPrimary),
      ]),
    ];
