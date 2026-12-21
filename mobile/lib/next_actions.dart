// "Next actions" under the farm map on Today, like the website's overview
// card (farmer_home.html renderOverview): what to do next on the farm, when,
// and how much — the next watering (day, mm, m³ for the farm, pump time),
// the next fertiliser (day, product, amount for the farm), the next step on
// the crop calendar, and an urgent field alert. A tap opens the tab with the
// details.
import 'package:material_ui/material_ui.dart';

import 'api.dart';
import 'format.dart';
import 'i18n.dart';

/// Tabs of the home screen a row can open.
enum ActionTab { water, crop, weather }

class NextActions extends StatefulWidget {
  const NextActions({super.key, required this.farm, required this.onOpen});
  final Map<String, dynamic> farm;
  final ValueChanged<ActionTab> onOpen;

  @override
  State<NextActions> createState() => _NextActionsState();
}

class _NextActionsState extends State<NextActions> {
  late final Future<List<dynamic>> _load = _fetch();

  Future<List<dynamic>> _fetch() {
    final id = widget.farm['id'];
    final hasCrop = widget.farm['crop'] != null;
    Future<dynamic> get(String path) => Api.I.get(path).then<dynamic>((v) => v).catchError((Object _) => null);
    return Future.wait([
      hasCrop ? get('/farmer/api/farms/$id/irrigation/') : Future<dynamic>.value(null),
      hasCrop ? get('/farmer/api/farms/$id/crop-plan/') : Future<dynamic>.value(null),
      get('/farmer/api/farms/$id/weather/'),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<List<dynamic>>(
      future: _load,
      builder: (context, snap) {
        if (!snap.hasData) {
          return const Padding(
            padding: EdgeInsets.symmetric(vertical: 18),
            child: Center(child: SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2))),
          );
        }
        final rows = _rows(snap.data![0] as Map?, snap.data![1] as Map?, snap.data![2] as Map?);
        if (rows.isEmpty) return const SizedBox.shrink();
        return Padding(
          padding: const EdgeInsets.only(bottom: 14),
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            // The website's .section-h: icon and title in dark green.
            Padding(
              padding: const EdgeInsets.fromLTRB(2, 2, 2, 10),
              child: Row(children: [
                const Icon(Icons.checklist, size: 20, color: kLeaf),
                const SizedBox(width: 8),
                Text(t('nextActions'), style: hl(16, weight: FontWeight.w700)),
              ]),
            ),
            for (final r in rows) r,
          ]),
        );
      },
    );
  }

  List<Widget> _rows(Map? ir, Map? plan, Map? wx) {
    final rows = <Widget>[];

    // 1. Water: the next watering of the plan, or that none is needed.
    if (ir != null && ir['available'] == true) {
      final next = ir['next'] as Map?;
      if (next != null) {
        final date = '${next['date']}';
        rows.add(_ActionRow(
          icon: Icons.water_drop,
          tone: _Tone.blue,
          label: t('nextWatering'),
          value: '${relDay(date)} · ${fmtNum(next['gross_mm'], 1)} ${t('mm')}',
          sub: [
            fmtDate(date),
            '${t('wholeFarm')} ${fmtNum(next['m3_farm'])} ${t('m3')}',
            if (next['hours'] != null) '${t('pumpTime')} ${fmtNum(next['hours'], 1)} ${t('h')}',
          ].join(' · '),
          onTap: () => widget.onOpen(ActionTab.water),
        ));
      } else {
        rows.add(_ActionRow(
          icon: Icons.water_drop_outlined,
          tone: _Tone.green,
          label: t('nextWatering'),
          value: t('noWateringShort'),
          onTap: () => widget.onOpen(ActionTab.water),
        ));
      }
    }

    // 2. Fertiliser, and 3. the next other step of the crop calendar.
    final events = ((plan?['calendar'] as Map?)?['events'] as List? ?? const [])
        .cast<Map>()
        .where((e) => dayDiff('${e['date']}') >= 0)
        .toList()
      ..sort((a, b) => '${a['date']}'.compareTo('${b['date']}'));
    final fert = events.where((e) => e['kind'] == 'fertilizer').firstOrNull;
    if (fert != null) {
      final date = '${fert['date']}';
      // The same application in the fertiliser plan carries the farm's amount.
      final schedule = ((plan?['fertilizer'] as Map?)?['schedule'] as List? ?? const []).cast<Map>();
      final item = schedule.where((s) => '${s['stage']}' == '${fert['title']}').firstOrNull;
      final farm = (item?['details'] as Map?)?['farm'] as Map?;
      rows.add(_ActionRow(
        icon: Icons.science_outlined,
        tone: _Tone.purple,
        label: t('nextFertilizer'),
        value: '${relDay(date)} · ${item != null ? item['product'] : fert['title']}',
        sub: farm != null
            ? t('forFarm', {
                'ha': fmtNum(farm['area_ha'], 2),
                'kg': farm['kg'],
                'bags': farm['bags'],
                'bag': fmtNum(farm['bag_kg']),
              })
            : [fmtDate(date), if ('${fert['detail'] ?? ''}' != '') '${fert['detail']}'].join(' · '),
        onTap: () => widget.onOpen(ActionTab.crop),
      ));
    }
    final step = events.where((e) => e['kind'] != 'fertilizer').firstOrNull;
    if (step != null) {
      final date = '${step['date']}';
      rows.add(_ActionRow(
        icon: step['kind'] == 'protection' ? Icons.bug_report_outlined : Icons.eco_outlined,
        tone: step['kind'] == 'protection' ? _Tone.amber : _Tone.green,
        label: t('nextCropStep'),
        value: '${relDay(date)} · ${step['title']}',
        sub: [fmtDate(date), if ('${step['detail'] ?? ''}' != '') '${step['detail']}'].join(' · '),
        onTap: () => widget.onOpen(ActionTab.crop),
      ));
    }

    // 4. The first urgent field alert (heat, frost, wind, heavy rain...).
    final alerts = ((wx?['alerts'] as List?) ?? const []).cast<Map>();
    final urgent = alerts.where((a) => a['level'] != 'info').firstOrNull;
    if (urgent != null) {
      rows.add(_ActionRow(
        icon: Icons.warning_amber_rounded,
        tone: _Tone.amber,
        label: t('alerts'),
        value: '${urgent['title']}',
        onTap: () => widget.onOpen(ActionTab.weather),
      ));
    }
    return rows;
  }
}

/// Icon colours of the website's cards: blue for water, purple for
/// fertiliser, amber for warnings, green for the rest.
enum _Tone {
  blue(Color(0xFFE7EFFF), Color(0xFF1D4ED8)),
  purple(Color(0xFFEDE9FE), Color(0xFF6D28D9)),
  amber(kWarnBg, kWarn),
  green(kMint, kLeaf);

  const _Tone(this.bg, this.fg);
  final Color bg;
  final Color fg;
}

/// One action, the website's .ov-pri card: round icon, small label, the
/// action in bold green, a line of details, a chevron.
class _ActionRow extends StatelessWidget {
  const _ActionRow({
    required this.icon,
    required this.tone,
    required this.label,
    required this.value,
    this.sub,
    required this.onTap,
  });
  final IconData icon;
  final _Tone tone;
  final String label;
  final String value;
  final String? sub;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(bottom: 10),
        child: Material(
          color: Colors.white,
          shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(18), side: const BorderSide(color: kOutlineSoft)),
          child: InkWell(
            borderRadius: BorderRadius.circular(18),
            onTap: onTap,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(14, 14, 8, 14),
              child: Row(children: [
                Container(
                  width: 44,
                  height: 44,
                  decoration: BoxDecoration(color: tone.bg, shape: BoxShape.circle),
                  child: Icon(icon, color: tone.fg, size: 24),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text(label, style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: kSubtle)),
                    const SizedBox(height: 2),
                    Text(value, style: hl(17, weight: FontWeight.w800)),
                    if (sub != null && sub!.isNotEmpty) ...[
                      const SizedBox(height: 2),
                      Text(sub!, style: const TextStyle(fontSize: 13, color: kMuted, height: 1.35)),
                    ],
                  ]),
                ),
                const Icon(Icons.chevron_right, color: kSubtle),
              ]),
            ),
          ),
        ),
      );
}
