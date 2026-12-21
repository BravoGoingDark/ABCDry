// "Drought now" on the maps: the Combined Drought Indicator of the 29 Ichkeul
// cells, the same rule as the website's analysis map (server: services/cdi.py).
//
//   none     rain is not short
//   watch    SPI-3 < -1: rain is short
//   warning  watch and the soil is dry
//   alert    watch and plants are stressed
//
// The server works it out once a day; the app asks for it with the farmer's
// token (GET /farmer/api/drought-now/) and the answer also comes with the
// cell each of the farmer's farms lies in.
import 'package:flutter_map/flutter_map.dart';
import 'package:material_ui/material_ui.dart';

import 'api.dart';
import 'basin.dart';
import 'format.dart';
import 'i18n.dart';

const cdiOrder = ['alert', 'warning', 'watch', 'none'];
const cdiColors = {
  'none': Color(0xFF38A88A),
  'watch': Color(0xFFE7A83B),
  'warning': Color(0xFFEE8434),
  'alert': Color(0xFFD96565),
};

String cdiLabel(String cls) => t('cdi${cls[0].toUpperCase()}${cls.substring(1)}');
String cdiMeaning(String cls) => t('cdi${cls[0].toUpperCase()}${cls.substring(1)}M');

Future<Map<String, dynamic>?>? _cdi;
DateTime? _cdiAt;

/// The latest drought-now answer, asked at most every 30 minutes; null when the
/// server cannot give it (Earth Engine down, signed out, no connection).
Future<Map<String, dynamic>?> loadCdi({bool refresh = false}) {
  final stale = _cdiAt == null || DateTime.now().difference(_cdiAt!) > const Duration(minutes: 30);
  if (_cdi == null || refresh || stale) {
    _cdiAt = DateTime.now();
    _cdi = _fetch();
  }
  return _cdi!;
}

Future<Map<String, dynamic>?> _fetch() async {
  try {
    final data = await Api.I.get('/farmer/api/drought-now/');
    if (data is Map && data['cells'] is Map) return Map<String, dynamic>.from(data);
  } catch (_) {}
  _cdiAt = null; // try again next time
  return null;
}

/// This farm's cell: {cell, class, spi, soil, veg}, or null outside the grid.
Map? cdiForFarm(Map<String, dynamic>? cdi, Object? farmId) {
  final farms = cdi?['farms'];
  return farms is Map ? farms['$farmId'] as Map? : null;
}

/// The 29 sections filled with their drought-now colour, under the borders.
PolygonLayer cdiFill(Basin basin, Map<String, dynamic> cdi, {double opacity = 0.5}) {
  final cells = cdi['cells'] as Map;
  return PolygonLayer(polygons: [
    for (var i = 0; i < basin.sections.length && i < basin.sectionIds.length; i++)
      if (cdiColors[(cells[basin.sectionIds[i]] as Map?)?['class']] != null)
        Polygon(
          points: basin.sections[i],
          color: cdiColors[(cells[basin.sectionIds[i]] as Map)['class']]!.withValues(alpha: opacity),
        ),
  ]);
}

/// Colour key for the map.
class CdiLegend extends StatelessWidget {
  const CdiLegend({super.key});

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
        decoration: BoxDecoration(
          color: const Color(0xF2FFFFFF),
          borderRadius: BorderRadius.circular(12),
          boxShadow: const [BoxShadow(color: Color(0x2E000000), blurRadius: 8)],
        ),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
          Text(t('cdiNow'), style: hl(11)),
          const SizedBox(height: 4),
          for (final c in cdiOrder)
            Padding(
              padding: const EdgeInsets.only(top: 2),
              child: Row(mainAxisSize: MainAxisSize.min, children: [
                Container(
                    width: 14,
                    height: 10,
                    decoration: BoxDecoration(color: cdiColors[c], borderRadius: BorderRadius.circular(3))),
                const SizedBox(width: 6),
                Text(cdiLabel(c), style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600)),
              ]),
            ),
        ]),
      );
}

/// The farm's own level: a dot, the word, what it means and the three signals.
class CdiFarmChip extends StatelessWidget {
  const CdiFarmChip({super.key, required this.status, this.compact = false});
  final Map status;

  /// Only the dot and the word (on the small map).
  final bool compact;

  @override
  Widget build(BuildContext context) {
    final cls = status['class'] as String?;
    if (cls == null || !cdiColors.containsKey(cls)) return const SizedBox.shrink();
    Widget signal(String key, Object? v) {
      if (v is! num) return const SizedBox.shrink();
      final bad = v < -1;
      return Container(
        margin: const EdgeInsetsDirectional.only(end: 6, top: 6),
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
        decoration: BoxDecoration(
            color: bad ? const Color(0xFFFDE8E6) : const Color(0xFFF1F4F0), borderRadius: BorderRadius.circular(999)),
        child: Text('${t(key)} ${v > 0 ? '+' : ''}${v.toStringAsFixed(1)}',
            style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: bad ? const Color(0xFF9B1C1C) : null)),
      );
    }

    final dot = Container(
        width: 10,
        height: 10,
        decoration: BoxDecoration(color: cdiColors[cls], shape: BoxShape.circle));
    if (compact) {
      return Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
        decoration: BoxDecoration(color: const Color(0xE0012D1D), borderRadius: BorderRadius.circular(8)),
        child: Row(mainAxisSize: MainAxisSize.min, children: [
          dot,
          const SizedBox(width: 6),
          Text('${t('cdiNow')}: ${cdiLabel(cls)}',
              style: const TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.w600)),
        ]),
      );
    }
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        boxShadow: const [BoxShadow(color: Color(0x33000000), blurRadius: 8)],
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
        Text(t('cdiNow'), style: hl(11)),
        const SizedBox(height: 4),
        Row(children: [
          dot,
          const SizedBox(width: 8),
          Text(cdiLabel(cls), style: hl(17)),
          const SizedBox(width: 8),
          Flexible(child: Text(cdiMeaning(cls), style: const TextStyle(fontSize: 12))),
        ]),
        Wrap(children: [
          signal('cdiRain', status['spi']),
          signal('cdiSoil', status['soil']),
          signal('cdiVeg', status['veg']),
        ]),
      ]),
    );
  }
}
