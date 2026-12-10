import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';

import 'api.dart';
import 'format.dart';
import 'i18n.dart';
import 'screens/crop_tab.dart' show cropName, monthName;

/// Watering calendar for a plant the farmer picks (the farm's crop first).
/// Same parcel, soil, weather and irrigation method: the next 16 days are
/// the forecast plan, the months after are estimated from the climate.
class IrrigationCalendar extends StatefulWidget {
  const IrrigationCalendar({super.key, required this.farmId, required this.farmPlan});
  final int farmId;

  /// The farm's own irrigation answer (already loaded by the Water tab).
  final Map<String, dynamic> farmPlan;

  @override
  State<IrrigationCalendar> createState() => _IrrigationCalendarState();
}

class _IrrigationCalendarState extends State<IrrigationCalendar> {
  static List<Map>? _cropsCache;

  List<Map>? _crops;
  String? _crop;
  String? _sowing; // chosen by the farmer for another crop
  Future<dynamic>? _load;
  late DateTime _month;

  String? get _farmCrop => widget.farmPlan['crop'] as String?;

  @override
  void initState() {
    super.initState();
    final now = DateTime.now();
    _month = DateTime(now.year, now.month);
    _crop = _farmCrop;
    _crops = _cropsCache;
    if (_crops == null) {
      Api.I.get('/farmer/api/crops/').then((r) {
        final list = ((r['crops'] as List?) ?? const []).cast<Map>().toList()
          ..sort((a, b) => cropName(a['names']).compareTo(cropName(b['names'])));
        _cropsCache = list;
        if (mounted) setState(() => _crops = list);
      }).catchError((_) {});
    }
  }

  @override
  void didUpdateWidget(IrrigationCalendar old) {
    super.didUpdateWidget(old);
    if (old.farmId != widget.farmId) {
      _crop = _farmCrop;
      _sowing = null;
      _load = null;
    }
  }

  void _fetch() {
    if (_crop == _farmCrop && _sowing == null) {
      _load = null;
      return;
    }
    final q = {'crop': _crop!, if (_sowing != null) 'sowing_date': _sowing!};
    _load = Api.I.get('/farmer/api/farms/${widget.farmId}/irrigation/?${Uri(queryParameters: q).query}');
  }

  void _choose(String crop) => setState(() {
        _crop = crop;
        _sowing = null;
        _fetch();
      });

  Future<void> _pickSowing(String? current) async {
    final now = DateTime.now();
    final picked = await showDatePicker(
      context: context,
      initialDate: current != null ? parseDay(current) : now,
      firstDate: DateTime(now.year - 1),
      lastDate: DateTime(now.year + 1, 12, 31),
    );
    if (picked == null || !mounted) return;
    setState(() {
      _sowing = isoDay(picked);
      _fetch();
    });
  }

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            const Icon(Icons.calendar_month, color: kWater),
            const SizedBox(width: 8),
            Expanded(child: Text(t('irrCalendar'), style: hl(15, weight: FontWeight.w700))),
          ]),
          const SizedBox(height: 10),
          _picker(),
          const SizedBox(height: 6),
          _load == null
              ? _body(widget.farmPlan)
              : FutureBuilder<dynamic>(
                  future: _load,
                  builder: (context, snap) {
                    if (snap.connectionState != ConnectionState.done) {
                      return const Padding(
                          padding: EdgeInsets.all(24), child: Center(child: CircularProgressIndicator()));
                    }
                    if (snap.hasError) {
                      return Padding(
                        padding: const EdgeInsets.symmetric(vertical: 12),
                        child: Row(children: [
                          Expanded(child: Text(t('weatherDown'), style: const TextStyle(color: kDanger))),
                          TextButton(onPressed: () => setState(_fetch), child: Text(t('retry'))),
                        ]),
                      );
                    }
                    return _body(Map<String, dynamic>.from(snap.data as Map));
                  },
                ),
        ]),
      ),
    );
  }

  Widget _picker() {
    final crops = _crops;
    if (crops == null) {
      return Text(cropName(widget.farmPlan['crop_names'], _crop ?? ''),
          style: const TextStyle(fontWeight: FontWeight.w600));
    }
    return DropdownButtonFormField<String>(
      key: ValueKey('cal-crop-$_crop'),
      initialValue: crops.any((c) => c['key'] == _crop) ? _crop : null,
      isExpanded: true,
      decoration: InputDecoration(
        labelText: t('plantLabel'),
        isDense: true,
        border: const OutlineInputBorder(),
        prefixIcon: const Icon(Icons.eco, color: kLeaf, size: 20),
      ),
      items: [
        for (final c in crops)
          DropdownMenuItem(
            value: c['key'] as String,
            child: Text(
              c['key'] == _farmCrop
                  ? '${cropName(c['names'], '${c['key']}')} · ${t('yourCrop')}'
                  : cropName(c['names'], '${c['key']}'),
              overflow: TextOverflow.ellipsis,
            ),
          ),
      ],
      onChanged: (v) {
        if (v != null && v != _crop) _choose(v);
      },
    );
  }

  Widget _body(Map<String, dynamic> d) {
    if (d['available'] != true) {
      return Padding(
        padding: const EdgeInsets.symmetric(vertical: 10),
        child: Text(t(d['reason'] == 'no_crop' ? 'noCropSet' : 'weatherDown')),
      );
    }
    final cal = ((d['calendar'] as List?) ?? const []).cast<Map>();
    final byDay = {for (final e in cal) e['date'] as String: e};
    final season = (d['season'] as Map?) ?? const {};
    final perennial = season['perennial'] == true;
    final sowing = season['sowing_date'] as String?;
    final harvest = season['harvest_date'] as String?;

    final now = DateTime.now();
    final first = DateTime(now.year, now.month);
    final last = DateTime(now.year, now.month + 3);
    final monthEvents = cal.where((e) {
      final dd = parseDay(e['date'] as String);
      return dd.year == _month.year && dd.month == _month.month;
    }).toList();
    final monthMm = monthEvents.fold<double>(0, (s, e) => s + ((e['gross_mm'] as num?) ?? 0).toDouble());
    final area = (d['area_ha'] as num?)?.toDouble() ?? 1;

    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      if (!perennial && sowing != null)
        Padding(
          padding: const EdgeInsets.only(top: 2, bottom: 4),
          child: Row(children: [
            Expanded(
              child: Text(
                [
                  '${t(d['sowing_assumed'] == true ? 'sowingAssumed' : 'sowingDate')}: ${fmtDate(sowing)}',
                  if (harvest != null) '${t('harvestOn')} ${fmtDate(harvest)}',
                ].join(' · '),
                style: const TextStyle(fontSize: 12.5, color: kSubtle),
              ),
            ),
            if (d['crop'] != d['farm_crop'])
              TextButton(onPressed: () => _pickSowing(sowing), child: Text(t('change'))),
          ]),
        ),
      // Month switcher.
      Row(children: [
        IconButton(
          icon: const Icon(Icons.chevron_left),
          onPressed: _month.isAfter(first) ? () => setState(() => _month = DateTime(_month.year, _month.month - 1)) : null,
        ),
        Expanded(
          child: Text('${monthName(_month.month)} ${_month.year}',
              textAlign: TextAlign.center, style: hl(15, weight: FontWeight.w700)),
        ),
        IconButton(
          icon: const Icon(Icons.chevron_right),
          onPressed: _month.isBefore(last) ? () => setState(() => _month = DateTime(_month.year, _month.month + 1)) : null,
        ),
      ]),
      _grid(byDay),
      const SizedBox(height: 10),
      Wrap(spacing: 14, runSpacing: 4, children: [
        _legend(true, false, t('calPlanned')),
        _legend(true, true, t('calEstimated')),
      ]),
      const SizedBox(height: 10),
      if (monthEvents.isEmpty)
        Text(t('calNone'), style: const TextStyle(color: kSubtle))
      else ...[
        Text(
            t('calMonthTotal', {
              'n': monthEvents.length,
              'mm': fmtNum(monthMm),
              'm3': fmtNum(monthMm * 10 * area),
            }),
            style: const TextStyle(fontWeight: FontWeight.w600, color: kPrimary)),
        const SizedBox(height: 4),
        for (final e in monthEvents)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 3),
            child: Row(children: [
              Icon(e['estimated'] == true ? Icons.water_drop_outlined : Icons.water_drop,
                  size: 16, color: kWater.withValues(alpha: e['estimated'] == true ? .6 : 1)),
              const SizedBox(width: 8),
              Expanded(child: Text(fmtDate(e['date'] as String))),
              Text('${e['estimated'] == true ? '≈ ' : ''}${fmtNum(e['gross_mm'], 1)} ${t('mm')}',
                  style: const TextStyle(fontWeight: FontWeight.w600, color: kWater)),
            ]),
          ),
      ],
    ]);
  }

  Widget _legend(bool filled, bool estimated, String label) => Row(mainAxisSize: MainAxisSize.min, children: [
        Container(
          width: 14,
          height: 14,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            color: estimated ? kWater.withValues(alpha: .15) : kWater,
            border: estimated ? Border.all(color: kWater.withValues(alpha: .6)) : null,
          ),
        ),
        const SizedBox(width: 5),
        Text(label, style: const TextStyle(fontSize: 11.5, color: kMuted)),
      ]);

  Widget _grid(Map<String, Map> byDay) {
    final lang = appLang.value;
    final firstDay = DateTime(_month.year, _month.month, 1);
    final daysInMonth = DateTime(_month.year, _month.month + 1, 0).day;
    final lead = (firstDay.weekday - DateTime.monday) % 7; // weeks start on Monday
    final today = todayIso();
    final cells = <Widget>[
      for (var k = 0; k < 7; k++)
        Center(
          child: Text(DateFormat.E(lang).format(DateTime(2024, 1, 1 + k)), // 1 Jan 2024 = Monday
              style: const TextStyle(fontSize: 11, color: kSubtle, fontWeight: FontWeight.w600)),
        ),
      for (var k = 0; k < lead; k++) const SizedBox.shrink(),
      for (var day = 1; day <= daysInMonth; day++) _cell(DateTime(_month.year, _month.month, day), byDay, today),
    ];
    return GridView.count(
      crossAxisCount: 7,
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      childAspectRatio: .82,
      children: cells,
    );
  }

  Widget _cell(DateTime date, Map<String, Map> byDay, String today) {
    final iso = isoDay(date);
    final e = byDay[iso];
    final isToday = iso == today;
    final past = iso.compareTo(today) < 0;
    final estimated = e?['estimated'] == true;
    final circle = Container(
      width: 30,
      height: 30,
      alignment: Alignment.center,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        color: e == null ? null : (estimated ? kWater.withValues(alpha: .15) : kWater),
        border: isToday
            ? Border.all(color: kPrimary, width: 2)
            : (estimated ? Border.all(color: kWater.withValues(alpha: .6)) : null),
      ),
      child: Text('${date.day}',
          style: TextStyle(
            fontSize: 13,
            fontWeight: e != null || isToday ? FontWeight.w700 : FontWeight.w500,
            color: e != null && !estimated ? Colors.white : (past ? kOutline : kText),
          )),
    );
    return Tooltip(
      message: e == null ? fmtDate(iso) : '${fmtDate(iso)} · ${fmtNum(e['gross_mm'], 1)} ${t('mm')}',
      child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
        circle,
        SizedBox(
          height: 13,
          child: e == null
              ? null
              : Text(fmtNum(e['gross_mm']),
                  style: TextStyle(fontSize: 9.5, color: kWater.withValues(alpha: estimated ? .7 : 1))),
        ),
      ]),
    );
  }
}
