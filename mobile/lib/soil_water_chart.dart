import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import 'format.dart';
import 'i18n.dart';

const _kRain = Color(0xFF0E9F9A);
const _kDryZone = Color(0xFFFEE2E2);

/// Water in the soil, day by day: the last week (what happened) and the
/// next 16 days (forecast with the planned waterings), as a share of the
/// water the roots can use. The dashed line is where watering is due.
///
/// `days`: the irrigation API's `days` rows (date, past, today,
/// available_pct, threshold_pct, rain, irrigation_mm).
class SoilWaterChart extends StatefulWidget {
  const SoilWaterChart({super.key, required this.days, this.stressPct});
  final List<Map> days;

  /// Below this share the crop suffers (the API's now.stress_pct).
  final num? stressPct;

  @override
  State<SoilWaterChart> createState() => _SoilWaterChartState();
}

class _SoilWaterChartState extends State<SoilWaterChart> {
  int? _picked;

  List<Map> get _days => widget.days.where((d) => d['available_pct'] != null).toList();

  int _indexAt(double x, double width) {
    final n = _days.length;
    final plotW = width - _ChartPainter.left - _ChartPainter.right;
    final i = ((x - _ChartPainter.left) / plotW * (n - 1)).round();
    return i.clamp(0, n - 1);
  }

  @override
  Widget build(BuildContext context) {
    final days = _days;
    if (days.length < 2) return const SizedBox.shrink();
    final todayIdx = days.indexWhere((d) => d['today'] == true);
    final pick = _picked ?? (todayIdx >= 0 ? todayIdx : 0);
    final d = days[pick];

    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      // What the farmer is pointing at (today by default).
      Wrap(spacing: 14, runSpacing: 2, crossAxisAlignment: WrapCrossAlignment.center, children: [
        Text(d['today'] == true ? t('today') : shortDay(d['date'] as String),
            style: const TextStyle(fontWeight: FontWeight.w700, color: kPrimary)),
        Text('${fmtNum(d['available_pct'])}%', style: hl(16, color: kWaterDeep)),
        if (((d['rain'] as num?) ?? 0) > 0)
          Text('${t('legendRain')} ${fmtNum(d['rain'], 1)} ${t('mm')}',
              style: const TextStyle(fontSize: 12.5, color: _kRain)),
        if (((d['irrigation_mm'] as num?) ?? 0) > 0)
          Text('${t('legendWatering')} ${fmtNum(d['irrigation_mm'], 1)} ${t('mm')}',
              style: const TextStyle(fontSize: 12.5, color: kWater, fontWeight: FontWeight.w600)),
        if (d['past'] != true && d['today'] != true)
          Text(t('legendForecast'), style: const TextStyle(fontSize: 12, color: kSubtle)),
      ]),
      const SizedBox(height: 8),
      Directionality(
        textDirection: TextDirection.ltr,
        child: LayoutBuilder(builder: (context, box) {
          void select(Offset p) => setState(() => _picked = _indexAt(p.dx, box.maxWidth));
          return GestureDetector(
            onTapDown: (e) => select(e.localPosition),
            onHorizontalDragUpdate: (e) => select(e.localPosition),
            child: CustomPaint(
              size: Size(box.maxWidth, 190),
              painter: _ChartPainter(
                days: days,
                stressPct: widget.stressPct?.toDouble(),
                picked: pick,
                todayIdx: todayIdx,
                lang: appLang.value,
                labels: (t('waterAt'), t('today')),
              ),
            ),
          );
        }),
      ),
      const SizedBox(height: 8),
      Wrap(spacing: 14, runSpacing: 6, children: [
        _legend(Container(width: 14, height: 3, color: kWater), t('legendSoil')),
        _legend(CustomPaint(size: const Size(14, 3), painter: _DashPainter(kWaterDeep)), t('waterAt')),
        _legend(Container(width: 10, height: 10, color: _kRain.withValues(alpha: .55)), t('legendRain')),
        _legend(const Icon(Icons.water_drop, size: 13, color: kWater), t('legendWatering')),
        _legend(Container(width: 12, height: 10, color: _kDryZone), t('suffers')),
      ]),
    ]);
  }

  Widget _legend(Widget mark, String label) => Row(mainAxisSize: MainAxisSize.min, children: [
        mark,
        const SizedBox(width: 5),
        Text(label, style: const TextStyle(fontSize: 11.5, color: kMuted)),
      ]);
}

class _DashPainter extends CustomPainter {
  _DashPainter(this.color);
  final Color color;
  @override
  void paint(Canvas canvas, Size size) {
    final p = Paint()
      ..color = color
      ..strokeWidth = size.height;
    for (double x = 0; x < size.width; x += 5) {
      canvas.drawLine(Offset(x, size.height / 2), Offset(math.min(x + 3, size.width), size.height / 2), p);
    }
  }

  @override
  bool shouldRepaint(_DashPainter old) => old.color != color;
}

class _ChartPainter extends CustomPainter {
  _ChartPainter({
    required this.days,
    required this.stressPct,
    required this.picked,
    required this.todayIdx,
    required this.lang,
    required this.labels,
  });

  static const left = 30.0, right = 6.0, top = 10.0, bottom = 22.0;

  final List<Map> days;
  final double? stressPct;
  final int picked, todayIdx;
  final String lang;
  final (String, String) labels;

  @override
  void paint(Canvas canvas, Size size) {
    final n = days.length;
    final w = size.width - left - right;
    final h = size.height - top - bottom;
    double x(int i) => left + w * i / (n - 1);
    double y(num pct) => top + h * (1 - pct.clamp(0, 100) / 100);
    final step = w / (n - 1);

    // Zone where the crop suffers.
    if (stressPct != null) {
      canvas.drawRect(Rect.fromLTRB(left, y(stressPct!), left + w, top + h), Paint()..color = _kDryZone);
    }

    // Grid and y labels.
    final grid = Paint()
      ..color = kOutlineSoft
      ..strokeWidth = 1;
    for (final v in [0, 25, 50, 75, 100]) {
      canvas.drawLine(Offset(left, y(v)), Offset(left + w, y(v)), grid);
      _text(canvas, '$v%', Offset(left - 4, y(v)), 9.5, kSubtle, align: _Align.right);
    }

    // Rain bars (bottom, 0-30 mm scale over a quarter of the height).
    final rainPaint = Paint()..color = _kRain.withValues(alpha: .55);
    for (var i = 0; i < n; i++) {
      final r = ((days[i]['rain'] as num?) ?? 0).toDouble();
      if (r <= 0) continue;
      final bh = math.max(2.0, math.min(r / 30, 1) * h * .25);
      final bw = math.max(2.0, step * .55);
      canvas.drawRect(Rect.fromLTWH(x(i) - bw / 2, top + h - bh, bw, bh), rainPaint);
    }

    // Future half shaded lightly.
    if (todayIdx >= 0 && todayIdx < n - 1) {
      canvas.drawRect(Rect.fromLTRB(x(todayIdx), top, left + w, top + h),
          Paint()..color = kSurfaceLow.withValues(alpha: .6));
    }

    // Watering threshold (dashed, follows the crop's stage).
    final thr = Paint()
      ..color = kWaterDeep
      ..strokeWidth = 1.4;
    for (var i = 0; i < n - 1; i++) {
      final a = days[i]['threshold_pct'] as num?, b = days[i + 1]['threshold_pct'] as num?;
      if (a == null || b == null) continue;
      final p0 = Offset(x(i), y(a)), p1 = Offset(x(i + 1), y(b));
      final len = (p1 - p0).distance;
      for (double s = 0; s < len; s += 6) {
        final e = math.min(s + 3.5, len);
        canvas.drawLine(Offset.lerp(p0, p1, s / len)!, Offset.lerp(p0, p1, e / len)!, thr);
      }
    }
    final firstThr = days.firstWhere((d) => d['threshold_pct'] != null, orElse: () => const {})['threshold_pct'];
    if (firstThr is num) {
      _text(canvas, labels.$1, Offset(left + 3, y(firstThr) - 7), 9.5, kWaterDeep);
    }

    // Soil water curve: area + line, solid in the past, dashed ahead.
    final pts = [for (var i = 0; i < n; i++) Offset(x(i), y(days[i]['available_pct'] as num))];
    final area = Path()..moveTo(pts.first.dx, top + h);
    for (final p in pts) {
      area.lineTo(p.dx, p.dy);
    }
    area
      ..lineTo(pts.last.dx, top + h)
      ..close();
    canvas.drawPath(
        area,
        Paint()
          ..shader = LinearGradient(
            begin: Alignment.topCenter,
            end: Alignment.bottomCenter,
            colors: [kWater.withValues(alpha: .28), kWater.withValues(alpha: .04)],
          ).createShader(Rect.fromLTWH(left, top, w, h)));
    final line = Paint()
      ..color = kWater
      ..strokeWidth = 2.4
      ..style = PaintingStyle.stroke
      ..strokeJoin = StrokeJoin.round;
    final split = todayIdx >= 0 ? todayIdx : n - 1;
    final past = Path()..moveTo(pts.first.dx, pts.first.dy);
    for (var i = 1; i <= split; i++) {
      past.lineTo(pts[i].dx, pts[i].dy);
    }
    canvas.drawPath(past, line);
    final ahead = line..color = kWater.withValues(alpha: .75);
    for (var i = split; i < n - 1; i++) {
      final len = (pts[i + 1] - pts[i]).distance;
      for (double s = 0; s < len; s += 7) {
        canvas.drawLine(Offset.lerp(pts[i], pts[i + 1], s / len)!,
            Offset.lerp(pts[i], pts[i + 1], math.min(s + 4.5, len) / len)!, ahead);
      }
    }

    // Waterings: a drop above the refilled point.
    for (var i = 0; i < n; i++) {
      if (((days[i]['irrigation_mm'] as num?) ?? 0) <= 0) continue;
      final p = Offset(x(i), y(days[i]['available_pct'] as num));
      canvas.drawCircle(p, 4, Paint()..color = kWater);
      canvas.drawCircle(p, 2, Paint()..color = Colors.white);
      _drop(canvas, Offset(p.dx, math.max(top + 2, p.dy - 16)));
    }

    // Today line.
    if (todayIdx >= 0) {
      final tx = x(todayIdx);
      canvas.drawLine(Offset(tx, top), Offset(tx, top + h),
          Paint()
            ..color = kPrimary.withValues(alpha: .55)
            ..strokeWidth = 1.2);
    }

    // Picked day.
    final px = x(picked);
    canvas.drawLine(Offset(px, top), Offset(px, top + h),
        Paint()
          ..color = kMuted.withValues(alpha: .35)
          ..strokeWidth = 1);
    canvas.drawCircle(pts[picked], 5.5, Paint()..color = Colors.white);
    canvas.drawCircle(pts[picked], 4, Paint()..color = kWaterDeep);

    // X labels: today and about every 4-5 days.
    final every = math.max(1, (n / 5).ceil());
    for (var i = 0; i < n; i++) {
      final isToday = i == todayIdx;
      if (!isToday && (i % every != 0 || (todayIdx >= 0 && (i - todayIdx).abs() < every ~/ 2 + 1))) continue;
      final label = isToday ? labels.$2 : shortDay(days[i]['date'] as String);
      _text(canvas, label, Offset(x(i), top + h + 5), 9.5, isToday ? kPrimary : kSubtle,
          align: i == 0 ? _Align.left : (i == n - 1 ? _Align.right : _Align.center),
          bold: isToday, vCenter: false);
    }
  }

  void _drop(Canvas canvas, Offset c) {
    final path = Path()
      ..moveTo(c.dx, c.dy - 6)
      ..quadraticBezierTo(c.dx + 5, c.dy, c.dx + 4, c.dy + 2.5)
      ..arcToPoint(Offset(c.dx - 4, c.dy + 2.5), radius: const Radius.circular(4.2), clockwise: true)
      ..quadraticBezierTo(c.dx - 5, c.dy, c.dx, c.dy - 6)
      ..close();
    canvas.drawPath(path, Paint()..color = kWater);
  }

  void _text(Canvas canvas, String s, Offset at, double size, Color color,
      {_Align align = _Align.left, bool bold = false, bool vCenter = true}) {
    final tp = TextPainter(
      text: TextSpan(
          text: s,
          style: TextStyle(fontSize: size, color: color, fontWeight: bold ? FontWeight.w700 : FontWeight.w500)),
      textDirection: lang == 'ar' ? TextDirection.rtl : TextDirection.ltr,
    )..layout();
    final dx = switch (align) {
      _Align.left => at.dx,
      _Align.center => at.dx - tp.width / 2,
      _Align.right => at.dx - tp.width,
    };
    tp.paint(canvas, Offset(dx, vCenter ? at.dy - tp.height / 2 : at.dy));
  }

  @override
  bool shouldRepaint(_ChartPainter old) =>
      old.days != days || old.picked != picked || old.stressPct != stressPct || old.lang != lang;
}

enum _Align { left, center, right }
