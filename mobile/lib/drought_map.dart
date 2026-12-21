// The Ichkeul drought forecast map, as on the website's "Forecast map": the 29
// grid cells coloured by SPEI (or by the chance of drought), with the index
// (SPEI-3 / 6 / 12 / 24) and the month to look at chosen above the map.
//
// Only months the server verified as skilful can be picked, like the website;
// the others stay greyed out. Tapping a cell shows its own numbers.
import 'package:flutter_map/flutter_map.dart';
import 'package:intl/intl.dart';
import 'package:latlong2/latlong.dart';
import 'package:material_ui/material_ui.dart';

import 'api.dart';
import 'basin.dart';
import 'format.dart';
import 'i18n.dart';

// [from, to, colour, label] — the website's SPEI classes.
const _speiBreaks = <(double, double, Color, String)>[
  (-1e9, -2, Color(0xFF7F2704), '≤ −2'),
  (-2, -1.5, Color(0xFFD94801), '−2 … −1.5'),
  (-1.5, -1, Color(0xFFFD8D3C), '−1.5 … −1'),
  (-1, -0.5, Color(0xFFFDD0A2), '−1 … −0.5'),
  (-0.5, 0.5, Color(0xFFF2F2F2), '−0.5 … 0.5'),
  (0.5, 1, Color(0xFF9ECAE1), '0.5 … 1'),
  (1, 1.5, Color(0xFF4292C6), '1 … 1.5'),
  (1.5, 1e9, Color(0xFF08519C), '≥ 1.5'),
];
const _probBreaks = <(double, double, Color, String)>[
  (0, 0.1, Color(0xFFFFF5EB), '< 10 %'),
  (0.1, 0.25, Color(0xFFFDD0A2), '10–25 %'),
  (0.25, 0.5, Color(0xFFFD8D3C), '25–50 %'),
  (0.5, 0.75, Color(0xFFD94801), '50–75 %'),
  (0.75, 1.01, Color(0xFF7F2704), '> 75 %'),
];

Color _pick(List<(double, double, Color, String)> breaks, double v) {
  for (final b in breaks) {
    if (v > b.$1 - 1e-9 && v < b.$2) return b.$3;
  }
  return breaks.last.$3;
}

String _classOf(double spei) {
  if (spei <= -2) return 'extreme';
  if (spei <= -1.5) return 'severe';
  if (spei <= -1) return 'moderate';
  if (spei <= -0.5) return 'mild';
  if (spei < 0.5) return 'normal';
  if (spei < 1) return 'wet';
  return 'very_wet';
}

String _sgn(num? v, [int d = 2]) => v == null ? '—' : '${v > 0 ? '+' : ''}${v.toStringAsFixed(d)}';
String _pct(num? v) => v == null ? '—' : '${(v * 100).round()} %';

String _month(Object? iso, {bool long = false}) {
  final d = DateTime.tryParse('$iso');
  if (d == null) return '';
  return (long ? DateFormat.yMMMM(appLang.value) : DateFormat.yMMM(appLang.value)).format(d);
}

// ---- The same forecast, as a layer for the home page's small map -------------

Future<Map?>? _grid;
DateTime? _gridAt;

/// The latest grid forecast, asked at most every 30 minutes; null when the
/// server has none (not built yet, no connection).
Future<Map?> loadDroughtGrid({bool refresh = false}) {
  final stale = _gridAt == null || DateTime.now().difference(_gridAt!) > const Duration(minutes: 30);
  if (_grid == null || refresh || stale) {
    _gridAt = DateTime.now();
    _grid = () async {
      try {
        final d = await Api.I.get('/farmer/api/drought-grid/');
        if (d is Map && d['cells'] is Map) return d;
      } catch (_) {}
      _gridAt = null; // try again next time
      return null;
    }();
  }
  return _grid!;
}

/// The index and month the website opens on.
(String, int) _headlineOf(Map d) {
  final h = d['headline'];
  if (h is Map && (d['scales'] as Map).containsKey('${h['scale']}')) return ('${h['scale']}', (h['lead'] as num).toInt());
  return ((d['scales'] as Map).keys.first as String, 0);
}

num? _speiAt(Map d, String id, String k, int h) {
  final c = (d['cells'] as Map)[id];
  if (c is! Map) return null;
  Object? v;
  if (h == 0) {
    final obs = c['observed'];
    v = obs is Map ? obs['spei$k'] : null;
  } else {
    final byScale = c['forecast'];
    final byLead = byScale is Map ? byScale[k] : null;
    final row = byLead is Map ? byLead['$h'] : null;
    v = row is Map ? row['spei'] : null;
  }
  return v is num ? v : null;
}

/// The 29 cells filled with the headline forecast colours, under the borders.
PolygonLayer droughtFill(Basin basin, Map d, {double opacity = 0.55}) {
  final (k, h) = _headlineOf(d);
  return PolygonLayer(polygons: [
    for (var i = 0; i < basin.sections.length && i < basin.sectionIds.length; i++)
      if (_speiAt(d, basin.sectionIds[i], k, h) != null)
        Polygon(
          points: basin.sections[i],
          color: _pick(_speiBreaks, _speiAt(d, basin.sectionIds[i], k, h)!.toDouble()).withValues(alpha: opacity),
        ),
  ]);
}

/// The farm's cell on the forecast: {spei, class, month, scale}, or null outside the grid.
Map<String, Object?>? droughtForPoint(Basin basin, Map d, LatLng p) {
  final (k, h) = _headlineOf(d);
  for (var i = 0; i < basin.sections.length && i < basin.sectionIds.length; i++) {
    if (!_inRing(p, basin.sections[i])) continue;
    final spei = _speiAt(d, basin.sectionIds[i], k, h);
    if (spei == null) return null;
    final iso = h == 0 ? d['issue_month'] : (d['target_months'] as Map)['$h'];
    return {
      'spei': spei,
      'class': _classOf(spei.toDouble()),
      'color': _pick(_speiBreaks, spei.toDouble()),
      'month': _month(iso),
      'scale': ((d['scales'] as Map)[k] as Map)['label'] ?? 'SPEI-$k',
    };
  }
  return null;
}

/// Small dark chip for the home map: the farm's forecast level.
class DroughtForecastChip extends StatelessWidget {
  const DroughtForecastChip({super.key, required this.info});
  final Map<String, Object?> info;

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
        decoration: BoxDecoration(color: const Color(0xE0012D1D), borderRadius: BorderRadius.circular(8)),
        child: Row(mainAxisSize: MainAxisSize.min, children: [
          Container(
              width: 10,
              height: 10,
              decoration: BoxDecoration(
                  color: info['color'] as Color, shape: BoxShape.circle, border: Border.all(color: Colors.white, width: 1))),
          const SizedBox(width: 6),
          Flexible(
            child: Text('${t('dgTitle')} ${info['month']}: ${t('dgCls_${info['class']}')}',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.w600)),
          ),
        ]),
      );
}

bool _inRing(LatLng p, List<LatLng> ring) {
  var inside = false;
  for (var i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    final a = ring[i], b = ring[j];
    if ((a.latitude > p.latitude) != (b.latitude > p.latitude) &&
        p.longitude < (b.longitude - a.longitude) * (p.latitude - a.latitude) / (b.latitude - a.latitude) + a.longitude) {
      inside = !inside;
    }
  }
  return inside;
}

class DroughtMapScreen extends StatefulWidget {
  const DroughtMapScreen({super.key});

  @override
  State<DroughtMapScreen> createState() => _DroughtMapScreenState();
}

class _DroughtMapScreenState extends State<DroughtMapScreen> {
  Map? _data;
  Basin? _basin;
  String? _error;
  String _k = '6';
  int _h = 1;
  bool _prob = false;
  String? _cell;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _error = null);
    try {
      final results = await Future.wait([loadBasin(), Api.I.get('/farmer/api/drought-grid/')]);
      final data = results[1];
      if (data is! Map || data['cells'] is! Map) throw ApiException(t('dgNone'));
      if (!mounted) return;
      final head = data['headline'];
      setState(() {
        _basin = results[0] as Basin;
        _data = data;
        // Open on the server's headline view, as the website does.
        if (head is Map && (data['scales'] as Map).containsKey('${head['scale']}')) {
          _k = '${head['scale']}';
          _h = (head['lead'] as num).toInt();
        } else {
          _h = _skilful(_k, 1) ? 1 : 0;
        }
        _cell = _worstCell();
      });
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } catch (_) {
      if (mounted) setState(() => _error = t('dgNone'));
    }
  }

  Map get _cells => _data!['cells'] as Map;
  List<int> get _leads => [for (final h in (_data!['leads'] as List)) (h as num).toInt()];

  bool _skilful(String k, int h) {
    if (h == 0) return true;
    final s = (_data!['skill'] as Map?)?['${k}_$h'];
    return s is Map && s['skilful'] == true;
  }

  int _maxLead(String k) => _leads.where((h) => _skilful(k, h)).fold(0, (a, b) => a > b ? a : b);

  /// {spei, p_drought, lo, hi, class} of a cell for the chosen index and month.
  Map? _value(String id) {
    final c = _cells[id];
    if (c is! Map) return null;
    if (_h == 0) {
      final v = (c['observed'] as Map?)?['spei$_k'];
      return v is num ? {'spei': v} : null;
    }
    final f = ((c['forecast'] as Map?)?[_k] as Map?)?['$_h'];
    return f is Map ? f : null;
  }

  String? _worstCell() {
    String? worst;
    var low = double.infinity;
    for (final id in _cells.keys) {
      final v = _value('$id');
      final s = v?['spei'];
      if (s is num && s < low) {
        low = s.toDouble();
        worst = '$id';
      }
    }
    return worst;
  }

  Color _colour(Map? v) {
    if (v == null) return const Color(0xFF555555);
    return _prob && _h > 0 ? _pick(_probBreaks, (v['p_drought'] as num).toDouble()) : _pick(_speiBreaks, (v['spei'] as num).toDouble());
  }

  void _tap(LatLng p) {
    final b = _basin;
    if (b == null) return;
    for (var i = 0; i < b.sections.length && i < b.sectionIds.length; i++) {
      if (_inRing(p, b.sections[i]) && _cells.containsKey(b.sectionIds[i])) {
        setState(() => _cell = b.sectionIds[i]);
        return;
      }
    }
  }

  void _setScale(String k) => setState(() {
        _k = k;
        if (!_skilful(k, _h)) _h = _maxLead(k);
      });

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(t('dgTitle'))),
      body: _body(),
    );
  }

  Widget _body() {
    if (_error != null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            Text(_error!, textAlign: TextAlign.center),
            const SizedBox(height: 12),
            FilledButton(onPressed: _load, child: Text(t('retry'))),
          ]),
        ),
      );
    }
    if (_data == null || _basin == null) return const Center(child: CircularProgressIndicator());

    final basin = _basin!;
    final polys = <Polygon>[];
    Polygon? selected;
    for (var i = 0; i < basin.sections.length && i < basin.sectionIds.length; i++) {
      final id = basin.sectionIds[i];
      final sel = id == _cell;
      final poly = Polygon(
        points: basin.sections[i],
        color: _colour(_value(id)).withValues(alpha: 0.78),
        borderColor: sel ? kPrimary : Colors.white,
        borderStrokeWidth: sel ? 3 : 1,
      );
      if (sel) {
        selected = poly;
      } else {
        polys.add(poly);
      }
    }
    if (selected != null) polys.add(selected); // drawn last so its border is on top

    return Stack(children: [
      Positioned.fill(
        child: FlutterMap(
          options: MapOptions(
            initialCameraFit: CameraFit.bounds(
                bounds: LatLngBounds.fromPoints(basin.outline), padding: const EdgeInsets.fromLTRB(16, 190, 16, 230)),
            minZoom: 7,
            maxZoom: 14,
            backgroundColor: const Color(0xFFE8EDE6),
            interactionOptions: const InteractionOptions(flags: InteractiveFlag.all & ~InteractiveFlag.rotate),
            onTap: (_, p) => _tap(p),
          ),
          children: [
            TileLayer(
              urlTemplate: '${Api.I.base}/api/tiles/{z}/{x}/{y}.png?layer=satellite',
              userAgentPackageName: 'tn.apwrs.apwrs_farmer',
              maxNativeZoom: 19,
              maxZoom: 20,
            ),
            PolygonLayer(polygons: polys),
            PolylineLayer(polylines: [
              Polyline(points: basin.outline, strokeWidth: 3, color: const Color(0xFF0B1A22)),
            ]),
            const SimpleAttributionWidget(source: Text('Esri, Maxar, Earthstar Geographics')),
          ],
        ),
      ),
      PositionedDirectional(start: 8, end: 8, top: 8, child: _controls()),
      PositionedDirectional(start: 8, end: 8, bottom: 8, child: _info()),
    ]);
  }

  Widget _card({required Widget child}) => Container(
        padding: const EdgeInsets.all(10),
        decoration: BoxDecoration(
          color: const Color(0xF2FFFFFF),
          borderRadius: BorderRadius.circular(14),
          boxShadow: const [BoxShadow(color: Color(0x33000000), blurRadius: 8)],
        ),
        child: child,
      );

  Widget _chip(String label, bool on, VoidCallback? onTap, {String? sub}) => Padding(
        padding: const EdgeInsetsDirectional.only(end: 6),
        child: Opacity(
          opacity: onTap == null ? 0.4 : 1,
          child: Material(
            color: on ? kPrimary : const Color(0xFFF1F4F0),
            borderRadius: BorderRadius.circular(10),
            child: InkWell(
              borderRadius: BorderRadius.circular(10),
              onTap: onTap,
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                child: Column(mainAxisSize: MainAxisSize.min, children: [
                  Text(label,
                      style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: on ? Colors.white : kPrimary)),
                  if (sub != null)
                    Text(sub, style: TextStyle(fontSize: 10, color: on ? Colors.white70 : const Color(0xFF6B7570))),
                ]),
              ),
            ),
          ),
        ),
      );

  Widget _controls() {
    final scales = (_data!['scales'] as Map).keys.map((k) => '$k').toList()
      ..sort((a, b) => (int.tryParse(a) ?? 0).compareTo(int.tryParse(b) ?? 0));
    final targets = _data!['target_months'] as Map;
    return _card(
      child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: Row(children: [
            for (final k in scales)
              _chip(((_data!['scales'] as Map)[k] as Map)['label'] as String? ?? 'SPEI-$k', k == _k, () => _setScale(k)),
          ]),
        ),
        const SizedBox(height: 6),
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: Row(children: [
            for (final h in [0, ..._leads])
              _chip(
                h == 0 ? t('dgObserved') : '+$h',
                h == _h,
                _skilful(_k, h) ? () => setState(() => _h = h) : null,
                sub: _month(h == 0 ? _data!['issue_month'] : targets['$h']),
              ),
          ]),
        ),
        const SizedBox(height: 6),
        Row(children: [
          _chip('SPEI', !(_prob && _h > 0), () => setState(() => _prob = false)),
          _chip(t('dgChance'), _prob && _h > 0, _h == 0 ? null : () => setState(() => _prob = true)),
        ]),
      ]),
    );
  }

  Widget _info() {
    final probMode = _prob && _h > 0;
    final breaks = probMode ? _probBreaks : _speiBreaks;
    final basinRow = _h == 0 ? null : (((_data!['basin'] as Map?)?[_k] as Map?)?['$_h']) as Map?;
    final score = (((_data!['basin_scores'] as Map?)?[_k] as Map?)?['$_h']) as Map?;
    final c = _cell == null ? null : _cells[_cell] as Map?;
    final v = _cell == null ? null : _value(_cell!);

    Widget basinLine() {
      num? spei = basinRow?['spei'] as num?;
      if (_h == 0) {
        final hist = ((_data!['history'] as Map?)?[_k] as List?) ?? const [];
        if (hist.isNotEmpty) spei = (hist.last as Map)['spei'] as num?;
      }
      if (spei == null) return const SizedBox.shrink();
      return Row(crossAxisAlignment: CrossAxisAlignment.baseline, textBaseline: TextBaseline.alphabetic, children: [
        Text(t('dgBasin'), style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
        const SizedBox(width: 8),
        Text(_sgn(spei), style: hl(20, color: _pick(_speiBreaks, spei.toDouble()) == const Color(0xFFF2F2F2) ? kPrimary : _pick(_speiBreaks, spei.toDouble()))),
        const SizedBox(width: 8),
        Flexible(child: Text(t('dgCls_${_classOf(spei.toDouble())}'), style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600))),
        if (basinRow?['p_drought'] is num) ...[
          const Spacer(),
          Text('${_pct(basinRow!['p_drought'] as num)} ${t('dgDrought')}', style: const TextStyle(fontSize: 11)),
        ],
      ]);
    }

    return ConstrainedBox(
      constraints: BoxConstraints(maxHeight: MediaQuery.of(context).size.height * 0.36),
      child: _card(
        child: SingleChildScrollView(
          child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
            basinLine(),
            if (score != null && score['score'] != null)
              Padding(
                padding: const EdgeInsets.only(top: 2),
                child: Text('${t('dgRisk')}: ${score['level_label'] ?? score['level']} · ${score['score']}/100',
                    style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700)),
              ),
            if (_cell != null && c != null) ...[
              const Divider(height: 14),
              Row(children: [
                Text('${t('dgCell')} $_cell', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w800)),
                const Spacer(),
                if (c['km2'] != null) Text('${c['km2']} km²', style: const TextStyle(fontSize: 11)),
              ]),
              const SizedBox(height: 2),
              if (v == null)
                const Text('—')
              else if (_h == 0)
                Wrap(spacing: 10, children: [
                  for (final k in ['1', '3', '6', '12', '24'])
                    if ((c['observed'] as Map?)?['spei$k'] is num)
                      Text('SPEI-$k ${_sgn((c['observed'] as Map)['spei$k'] as num)}',
                          style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600)),
                ])
              else ...[
                Row(crossAxisAlignment: CrossAxisAlignment.baseline, textBaseline: TextBaseline.alphabetic, children: [
                  Text(_sgn(v['spei'] as num?), style: hl(18)),
                  const SizedBox(width: 8),
                  Flexible(
                      child: Text(t('dgCls_${v['class'] ?? _classOf((v['spei'] as num).toDouble())}'),
                          style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600))),
                ]),
                Text(
                    '${t('dgRange')}: ${_sgn(v['lo'] as num?)} … ${_sgn(v['hi'] as num?)} · ${t('dgChance')}: ${_pct(v['p_drought'] as num?)}',
                    style: const TextStyle(fontSize: 11)),
              ],
            ],
            const SizedBox(height: 8),
            Text(probMode ? t('dgChance') : '${((_data!['scales'] as Map)[_k] as Map)['label'] ?? 'SPEI-$_k'}',
                style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w800)),
            const SizedBox(height: 3),
            Wrap(spacing: 8, runSpacing: 3, children: [
              for (final b in breaks.reversed)
                Row(mainAxisSize: MainAxisSize.min, children: [
                  Container(
                      width: 14,
                      height: 10,
                      decoration: BoxDecoration(
                          color: b.$3, borderRadius: BorderRadius.circular(2), border: Border.all(color: const Color(0x33000000), width: 0.5))),
                  const SizedBox(width: 4),
                  Text(b.$4, style: const TextStyle(fontSize: 10)),
                ]),
            ]),
            const SizedBox(height: 4),
            Text(_h == 0 ? t('dgObsNote') : t('dgForecastNote', {'month': _month((_data!['target_months'] as Map)['$_h'], long: true)}),
                style: const TextStyle(fontSize: 10, color: Color(0xFF6B7570))),
          ]),
        ),
      ),
    );
  }
}
