import 'dart:math' as math;

import 'package:intl/intl.dart' show DateFormat;
import 'package:material_ui/material_ui.dart';

import 'format.dart';
import 'i18n.dart';

const _kRain = Color(0xFF0E9F9A);
const _kNeed = Color(0xFF15803D);

/// Colour of each growth stage on the strip under the bars.
const _stageColors = {
  'initial': Color(0xFFBBF7D0),
  'development': Color(0xFF86EFAC),
  'mid': Color(0xFF4ADE80),
  'late': Color(0xFFFDE68A),
  'perennial': Color(0xFF86EFAC),
};

/// What the crop needs in water, month by month over its season: the curve
/// is the crop's need (mm), the teal part of each bar what rain usually
/// covers, the blue part what is left to irrigate. A strip under the bars
/// shows the growth stage.
///
/// `months`: the irrigation API's `season_need` rows (month, year, stage,
/// etc_mm, rain_used_mm, net_mm, gross_mm, m3_farm, current).
class SeasonNeedChart extends StatefulWidget {
  const SeasonNeedChart({super.key, required this.months});
  final List<Map> months;

  @override
  State<SeasonNeedChart> createState() => _SeasonNeedChartState();
}

class _SeasonNeedChartState extends State<SeasonNeedChart> {
  int? _picked;

  String _monthName(Map m, {bool long = false}) {
    final d = DateTime((m['year'] as num).toInt(), (m['month'] as num).toInt());
    return (long ? DateFormat.yMMMM(appLang.value) : DateFormat.MMM(appLang.value)).format(d);
  }

  int _indexAt(double x, double width) {
    final n = widget.months.length;
    final step = (width - _NeedPainter.left - _NeedPainter.right) / n;
    return ((x - _NeedPainter.left) / step).floor().clamp(0, n - 1);
  }

  @override
  Widget build(BuildContext context) {
    final months = widget.months;
    if (months.isEmpty) return const SizedBox.shrink();
    final current = months.indexWhere((m) => m['current'] == true);
    final pick = (_picked ?? (current >= 0 ? current : 0)).clamp(0, months.length - 1);
    final m = months[pick];
    final stage = m['stage'] as String?;
    final perennial = months.every((x) => x['stage'] == 'perennial');

    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      // The month the farmer is pointing at (this month by default).
      Wrap(spacing: 10, runSpacing: 2, crossAxisAlignment: WrapCrossAlignment.center, children: [
        Text(_monthName(m, long: true), style: const TextStyle(fontWeight: FontWeight.w700, color: kPrimary)),
        if (m['current'] == true) Text(t('thisMonth'), style: const TextStyle(fontSize: 12, color: kSubtle)),
        if (stage != null && stage != 'perennial')
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
            decoration: BoxDecoration(color: _stageColors[stage] ?? kMint, borderRadius: BorderRadius.circular(10)),
            child: Text(t('stage_$stage'), style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600)),
          ),
      ]),
      const SizedBox(height: 6),
      Wrap(spacing: 16, runSpacing: 4, children: [
        _figure(t('needCrop'), m['etc_mm'], _kNeed),
        _figure(t('needRain'), m['rain_used_mm'], _kRain),
        _figure(t('needIrrigate'), m['net_mm'], kWater),
        _figure(t('needPump'), m['gross_mm'], kWaterDeep,
            extra: m['m3_farm'] != null ? ' · ${fmtNum(m['m3_farm'])} ${t('m3')}' : ''),
      ]),
      const SizedBox(height: 10),
      Directionality(
        textDirection: TextDirection.ltr,
        child: LayoutBuilder(builder: (context, box) {
          void select(Offset p) => setState(() => _picked = _indexAt(p.dx, box.maxWidth));
          return GestureDetector(
            onTapDown: (e) => select(e.localPosition),
            onHorizontalDragUpdate: (e) => select(e.localPosition),
            child: CustomPaint(
              size: Size(box.maxWidth, perennial ? 190 : 206),
              painter: _NeedPainter(
                months: months,
                labels: [for (final x in months) _monthName(x)],
                stageLabels: {for (final s in _stageColors.keys) s: t('stage_$s')},
                showStages: !perennial,
                picked: pick,
                current: current,
                lang: appLang.value,
              ),
            ),
          );
        }),
      ),
      const SizedBox(height: 8),
      Wrap(spacing: 14, runSpacing: 6, children: [
        _legend(Container(width: 14, height: 3, color: _kNeed), t('needCrop')),
        _legend(Container(width: 10, height: 10, color: _kRain.withValues(alpha: .7)), t('needRain')),
        _legend(Container(width: 10, height: 10, color: kWater.withValues(alpha: .55)), t('needIrrigate')),
      ]),
    ]);
  }

  Widget _figure(String label, Object? mm, Color color, {String extra = ''}) =>
      Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(label, style: const TextStyle(fontSize: 11.5, color: kSubtle)),
        Text('${fmtNum(mm)} ${t('mm')}$extra', style: hl(15, weight: FontWeight.w700, color: color)),
      ]);

  Widget _legend(Widget mark, String label) => Row(mainAxisSize: MainAxisSize.min, children: [
        mark,
        const SizedBox(width: 5),
        Text(label, style: const TextStyle(fontSize: 11.5, color: kMuted)),
      ]);
}

class _NeedPainter extends CustomPainter {
  _NeedPainter({
    required this.months,
    required this.labels,
    required this.stageLabels,
    required this.showStages,
    required this.picked,
    required this.current,
    required this.lang,
  });

  static const left = 34.0, right = 6.0, top = 12.0;

  final List<Map> months;
  final List<String> labels;
  final Map<String, String> stageLabels;
  final bool showStages;
  final int picked, current;
  final String lang;

  double _v(Map m, String k) => ((m[k] as num?) ?? 0).toDouble();

  @override
  void paint(Canvas canvas, Size size) {
    final n = months.length;
    final bottom = showStages ? 38.0 : 22.0;
    final w = size.width - left - right;
    final h = size.height - top - bottom;
    final step = w / n;
    double cx(int i) => left + step * (i + .5);

    // Scale: a round number above the largest need.
    final peak = months.map((m) => _v(m, 'etc_mm')).fold<double>(0, math.max);
    final tick = peak <= 40 ? 10.0 : peak <= 100 ? 25.0 : peak <= 200 ? 50.0 : 100.0;
    final top0 = math.max(tick, (peak * 1.1 / tick).ceil() * tick);
    double y(double mm) => top + h * (1 - (mm / top0).clamp(0, 1));

    // Grid and y labels (mm).
    final grid = Paint()
      ..color = kOutlineSoft
      ..strokeWidth = 1;
    for (double v = 0; v <= top0 + .1; v += tick) {
      canvas.drawLine(Offset(left, y(v)), Offset(left + w, y(v)), grid);
      _text(canvas, fmtNum(v), Offset(left - 4, y(v)), 9.5, kSubtle, align: _Align.right);
    }
    _text(canvas, 'mm', Offset(left - 4, top - 9), 9, kSubtle, align: _Align.right);

    // This month and the picked month, behind the bars.
    if (current >= 0) {
      canvas.drawRect(Rect.fromLTWH(left + step * current, top, step, h),
          Paint()..color = kSurfaceLow);
    }
    if (picked != current) {
      canvas.drawRect(Rect.fromLTWH(left + step * picked, top, step, h),
          Paint()..color = kOutlineSoft.withValues(alpha: .6));
    }

    // Bars: rain covers the bottom, the rest is to irrigate.
    final bw = math.min(step * .56, 28.0);
    for (var i = 0; i < n; i++) {
      final rain = _v(months[i], 'rain_used_mm'), net = _v(months[i], 'net_mm');
      final x0 = cx(i) - bw / 2;
      if (rain > 0) {
        canvas.drawRect(Rect.fromLTRB(x0, y(rain), x0 + bw, y(0)), Paint()..color = _kRain.withValues(alpha: .7));
      }
      if (net > 0) {
        canvas.drawRect(Rect.fromLTRB(x0, y(rain + net), x0 + bw, y(rain)),
            Paint()..color = kWater.withValues(alpha: i == picked ? .75 : .5));
      }
    }

    // The crop's need as a smooth curve through the month centres.
    final pts = [for (var i = 0; i < n; i++) Offset(cx(i), y(_v(months[i], 'etc_mm')))];
    final curve = Path()..moveTo(pts.first.dx, pts.first.dy);
    for (var i = 0; i < n - 1; i++) {
      final mid = Offset((pts[i].dx + pts[i + 1].dx) / 2, (pts[i].dy + pts[i + 1].dy) / 2);
      curve.quadraticBezierTo(pts[i].dx, pts[i].dy, mid.dx, mid.dy);
    }
    curve.lineTo(pts.last.dx, pts.last.dy);
    canvas.drawPath(
        curve,
        Paint()
          ..color = _kNeed
          ..strokeWidth = 2.4
          ..style = PaintingStyle.stroke
          ..strokeJoin = StrokeJoin.round);
    for (var i = 0; i < n; i++) {
      canvas.drawCircle(pts[i], i == picked ? 5 : 3.2, Paint()..color = Colors.white);
      canvas.drawCircle(pts[i], i == picked ? 3.6 : 2.2, Paint()..color = _kNeed);
    }

    // Month labels.
    final every = n > 9 ? 2 : 1;
    for (var i = 0; i < n; i++) {
      if (i % every != 0 && i != picked && i != current) continue;
      final strong = i == picked || i == current;
      _text(canvas, labels[i], Offset(cx(i), top + h + 4), 9.5, strong ? kPrimary : kSubtle,
          align: _Align.center, bold: strong, vCenter: false);
    }

    // Growth stages: a coloured strip, named where a stage starts.
    if (showStages) {
      final sy = top + h + 20;
      var i = 0;
      while (i < n) {
        final s = months[i]['stage'] as String?;
        var j = i;
        while (j + 1 < n && months[j + 1]['stage'] == s) {
          j++;
        }
        final rect = Rect.fromLTRB(left + step * i + 1, sy, left + step * (j + 1) - 1, sy + 14);
        canvas.drawRRect(RRect.fromRectAndRadius(rect, const Radius.circular(4)),
            Paint()..color = _stageColors[s] ?? kMint);
        final name = stageLabels[s] ?? '';
        final tp = _layout(name, 9, kText, bold: true);
        if (tp.width + 4 <= rect.width) tp.paint(canvas, Offset(rect.center.dx - tp.width / 2, sy + 7 - tp.height / 2));
        i = j + 1;
      }
    }
  }

  TextPainter _layout(String s, double size, Color color, {bool bold = false}) => TextPainter(
        text: TextSpan(
            text: s,
            style: TextStyle(fontSize: size, color: color, fontWeight: bold ? FontWeight.w700 : FontWeight.w500)),
        textDirection: lang == 'ar' ? TextDirection.rtl : TextDirection.ltr,
      )..layout();

  void _text(Canvas canvas, String s, Offset at, double size, Color color,
      {_Align align = _Align.left, bool bold = false, bool vCenter = true}) {
    final tp = _layout(s, size, color, bold: bold);
    final dx = switch (align) {
      _Align.left => at.dx,
      _Align.center => at.dx - tp.width / 2,
      _Align.right => at.dx - tp.width,
    };
    tp.paint(canvas, Offset(dx, vCenter ? at.dy - tp.height / 2 : at.dy));
  }

  @override
  bool shouldRepaint(_NeedPainter old) =>
      old.months != months || old.picked != picked || old.lang != lang || old.current != current;
}

enum _Align { left, center, right }
