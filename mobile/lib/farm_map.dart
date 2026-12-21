// The farm map, as on the website's farmer page: satellite view, the farm in
// yellow with its name, the farmer's other farms as dashed white outlines,
// and here also the Ichkeul catchment borders and its grid sections.
//
// FarmMapCard is the small overview at the top of Today (the whole basin and
// a pin on the farm); tapping it opens FarmMapScreen, a full-screen map that
// starts on the farm's field.
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import 'package:material_ui/material_ui.dart';

import 'api.dart';
import 'basin.dart';
import 'cdi.dart';
import 'drought_map.dart';
import 'format.dart';
import 'geo.dart';
import 'i18n.dart';

const _yellow = Color(0xFFFACC15);

/// The farm's field, or a tiny square around its centre when it has no border.
List<LatLng> _field(Map farm) {
  final pts = fromGeoJson(farm['boundary']);
  if (pts.isNotEmpty) return pts;
  final c = farm['centroid'] as List?;
  if (c == null || c.length < 2) return const [];
  final p = LatLng((c[0] as num).toDouble(), (c[1] as num).toDouble());
  return [p];
}

LatLng? _centre(Map farm) {
  final c = farm['centroid'] as List?;
  if (c != null && c.length >= 2) return LatLng((c[0] as num).toDouble(), (c[1] as num).toDouble());
  final pts = _field(farm);
  return pts.isEmpty ? null : LatLngBounds.fromPoints(pts).center;
}

TileLayer _tiles(bool satellite) => TileLayer(
      // Same server tile proxy as the website (cached Esri basemaps).
      urlTemplate:
          '${Api.I.base}/api/tiles/{z}/{x}/{y}.png?layer=${satellite ? 'satellite' : 'map'}',
      userAgentPackageName: 'tn.apwrs.apwrs_farmer',
      maxNativeZoom: 19,
      maxZoom: 20,
    );

/// The farms, the website's way: the chosen one yellow, the others dashed white.
PolygonLayer _farmsLayer(List<Map> farms, int selectedId) =>
    PolygonLayer(polygons: [
      for (final f in farms.where((f) => f['id'] != selectedId))
        if (_field(f).length >= 3)
          Polygon(
            points: _field(f),
            color: const Color(0x1F4ADE80),
            borderColor: Colors.white,
            borderStrokeWidth: 2,
            pattern: StrokePattern.dashed(segments: const [6, 4]),
          ),
      for (final f in farms.where((f) => f['id'] == selectedId))
        if (_field(f).length >= 3)
          Polygon(
              points: _field(f),
              color: const Color(0x38FACC15),
              borderColor: _yellow,
              borderStrokeWidth: 3),
    ]);

/// The website's farm label: dark green, white text, name and area.
Widget _label(Map farm) => Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
      decoration: BoxDecoration(
          color: const Color(0xE0012D1D),
          borderRadius: BorderRadius.circular(8)),
      child: Text(
        '${farm['name']} · ${fmtNum(farm['area_ha'], 2)} ${t('ha')}',
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
        style: const TextStyle(
            color: Colors.white, fontSize: 12, fontWeight: FontWeight.w600),
      ),
    );

/// Overview at the top of Today: the basin with its borders and a pin on the
/// farm. Not draggable (the page scrolls over it); a tap opens the full map.
class FarmMapCard extends StatefulWidget {
  const FarmMapCard({super.key, required this.farms, required this.farm});
  final List<Map> farms;
  final Map<String, dynamic> farm;

  @override
  State<FarmMapCard> createState() => _FarmMapCardState();
}

class _FarmMapCardState extends State<FarmMapCard> {
  Map<String, dynamic>? _cdi;
  Map? _grid;

  @override
  void initState() {
    super.initState();
    loadCdi().then((c) {
      if (mounted) setState(() => _cdi = c);
    });
    // The website's drought forecast map colours the home map when it is built.
    loadDroughtGrid().then((g) {
      if (mounted) setState(() => _grid = g);
    });
  }

  @override
  Widget build(BuildContext context) {
    final farms = widget.farms, farm = widget.farm;
    final cdiStatus = cdiForFarm(_cdi, farm['id']);
    final centre = _centre(farm);
    void open() => Navigator.push(
        context,
        MaterialPageRoute(
            builder: (_) =>
                FarmMapScreen(farms: farms, selectedId: farm['id'] as int)));
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(18),
        child: Container(
          height: 210,
          decoration: BoxDecoration(
            color: const Color(0xFFE8EDE6),
            borderRadius: BorderRadius.circular(18),
            border: Border.all(color: kOutlineSoft),
          ),
          child: FutureBuilder<Basin>(
            future: loadBasin(),
            builder: (context, snap) {
              if (!snap.hasData) return const SizedBox.expand();
              final basin = snap.data!;
              final forecast = _grid != null && centre != null
                  ? droughtForPoint(basin, _grid!, centre)
                  : null;
              return Stack(children: [
                Positioned.fill(
                  child: IgnorePointer(
                    child: FlutterMap(
                      options: MapOptions(
                        initialCameraFit: CameraFit.bounds(
                            bounds: LatLngBounds.fromPoints(basin.outline),
                            padding: const EdgeInsets.all(14)),
                        interactionOptions: const InteractionOptions(
                            flags: InteractiveFlag.none),
                        backgroundColor: const Color(0xFFE8EDE6),
                      ),
                      children: [
                        _tiles(true),
                        if (_grid != null)
                          droughtFill(basin, _grid!)
                        else if (_cdi != null)
                          cdiFill(basin, _cdi!),
                        ...basinLayers(basin, satellite: true),
                        _farmsLayer(farms, farm['id'] as int),
                        if (centre != null)
                          MarkerLayer(markers: [
                            Marker(
                                point: centre,
                                width: 18,
                                height: 18,
                                child: const _FarmDot()),
                          ]),
                      ],
                    ),
                  ),
                ),
                // Title and the farm, top start; "open" top end.
                PositionedDirectional(
                  start: 10,
                  top: 10,
                  end: 60,
                  child: Align(
                      alignment: AlignmentDirectional.centerStart,
                      child: _label(farm)),
                ),
                PositionedDirectional(
                  end: 8,
                  top: 8,
                  child: Material(
                    color: Colors.white,
                    shape: const CircleBorder(),
                    elevation: 2,
                    child: IconButton(
                      tooltip: t('openMap'),
                      icon: const Icon(Icons.open_in_full,
                          size: 20, color: kPrimary),
                      onPressed: open,
                    ),
                  ),
                ),
                if (forecast != null)
                  PositionedDirectional(
                      start: 10,
                      bottom: 10,
                      end: 10,
                      child: Align(
                          alignment: AlignmentDirectional.centerStart,
                          child: DroughtForecastChip(info: forecast)))
                else if (cdiStatus != null)
                  PositionedDirectional(
                      start: 10,
                      bottom: 10,
                      child: CdiFarmChip(status: cdiStatus, compact: true)),
                // The whole card opens the map too.
                Positioned.fill(
                    child: Material(
                        type: MaterialType.transparency,
                        child: InkWell(onTap: open))),
              ]);
            },
          ),
        ),
      ),
    );
  }
}

/// Full-screen farm map: starts on the field; buttons to switch satellite /
/// street map, show the farm or the whole basin.
class FarmMapScreen extends StatefulWidget {
  const FarmMapScreen(
      {super.key, required this.farms, required this.selectedId});
  final List<Map> farms;
  final int selectedId;

  @override
  State<FarmMapScreen> createState() => _FarmMapScreenState();
}

class _FarmMapScreenState extends State<FarmMapScreen> {
  final _map = MapController();
  bool _satellite = true;
  bool _cdiOn = true;
  Basin? _basin;
  Map<String, dynamic>? _cdi;

  Map get _farm => widget.farms.firstWhere((f) => f['id'] == widget.selectedId,
      orElse: () => widget.farms.first);

  @override
  void initState() {
    super.initState();
    loadBasin().then((b) {
      if (mounted) setState(() => _basin = b);
    });
    loadCdi().then((c) {
      if (mounted) setState(() => _cdi = c);
    });
  }

  Future<void> _toggleCdi() async {
    if (_cdiOn) return setState(() => _cdiOn = false);
    setState(() => _cdiOn = true);
    if (_cdi != null) return;
    final c = await loadCdi(refresh: true);
    if (!mounted) return;
    setState(() => _cdi = c);
    if (c == null) {
      setState(() => _cdiOn = false);
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(t('cdiFail'))));
    }
  }

  CameraFit _farmFit() {
    final pts = _field(_farm);
    if (pts.length >= 2) {
      return CameraFit.bounds(
          bounds: LatLngBounds.fromPoints(pts),
          padding: const EdgeInsets.all(60),
          maxZoom: 17);
    }
    final c = _centre(_farm) ?? Basin.centre;
    return CameraFit.coordinates(coordinates: [c], maxZoom: 15);
  }

  void _showFarm() => _map.fitCamera(_farmFit());

  void _showBasin() {
    final b = _basin;
    if (b == null) return;
    _map.fitCamera(CameraFit.bounds(
        bounds: LatLngBounds.fromPoints(b.outline),
        padding: const EdgeInsets.all(24)));
  }

  @override
  Widget build(BuildContext context) {
    final centre = _centre(_farm);
    Widget tool(IconData icon, String tip, VoidCallback onTap) => Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: Material(
            color: Colors.white,
            elevation: 3,
            borderRadius: BorderRadius.circular(12),
            child: IconButton(
                tooltip: tip,
                icon: Icon(icon, color: kPrimary),
                onPressed: onTap),
          ),
        );
    return Scaffold(
      appBar: AppBar(title: Text(t('farmMap'))),
      body: Stack(children: [
        Positioned.fill(
          child: FlutterMap(
            mapController: _map,
            options: MapOptions(
              initialCameraFit: _farmFit(),
              maxZoom: 20,
              backgroundColor: const Color(0xFFE8EDE6),
              interactionOptions: const InteractionOptions(
                  flags: InteractiveFlag.all & ~InteractiveFlag.rotate),
            ),
            children: [
              _tiles(_satellite),
              if (_basin != null && _cdiOn && _cdi != null)
                cdiFill(_basin!, _cdi!, opacity: 0.38),
              if (_basin != null)
                ...basinLayers(_basin!, satellite: _satellite),
              _farmsLayer(widget.farms, widget.selectedId),
              if (centre != null)
                MarkerLayer(markers: [
                  Marker(
                      point: centre,
                      width: 220,
                      height: 30,
                      child: Center(child: _label(_farm))),
                ]),
              const SimpleAttributionWidget(
                  source: Text('Esri, Maxar, Earthstar Geographics')),
            ],
          ),
        ),
        PositionedDirectional(
          top: 12,
          end: 12,
          child: Column(children: [
            tool(
                _satellite ? Icons.map_outlined : Icons.satellite_alt_outlined,
                t('switchLayer'),
                () => setState(() => _satellite = !_satellite)),
            tool(Icons.agriculture, t('zoomFarm'), _showFarm),
            tool(Icons.zoom_out_map, t('zoomBasin'), _showBasin),
            tool(
                Icons.query_stats,
                t('dgOpen'),
                () => Navigator.push(
                    context,
                    MaterialPageRoute(
                        builder: (_) => const DroughtMapScreen()))),
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Material(
                color: _cdiOn ? kPrimary : Colors.white,
                elevation: 3,
                borderRadius: BorderRadius.circular(12),
                child: IconButton(
                  tooltip: t('cdiToggle'),
                  icon: Icon(Icons.water_drop_outlined,
                      color: _cdiOn ? Colors.white : kPrimary),
                  onPressed: _toggleCdi,
                ),
              ),
            ),
          ]),
        ),
        if (_cdiOn && _cdi != null)
          PositionedDirectional(
            start: 12,
            bottom: 12,
            end: 76,
            child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (cdiForFarm(_cdi, _farm['id']) != null)
                    CdiFarmChip(status: cdiForFarm(_cdi, _farm['id'])!),
                  const SizedBox(height: 8),
                  const CdiLegend(),
                ]),
          ),
      ]),
    );
  }
}

/// The farm as a point on the basin overview: a yellow dot with a white ring.
class _FarmDot extends StatelessWidget {
  const _FarmDot();

  @override
  Widget build(BuildContext context) => Container(
        decoration: BoxDecoration(
          color: _yellow,
          shape: BoxShape.circle,
          border: Border.all(color: Colors.white, width: 3),
          boxShadow: const [BoxShadow(color: Color(0x66000000), blurRadius: 6)],
        ),
      );
}
