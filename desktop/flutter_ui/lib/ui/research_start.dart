import 'dart:math' as math;
import 'package:flutter/material.dart';

/// Empty project library. All lesson links create synthetic teaching samples.
class ResearchStart extends StatelessWidget {
  const ResearchStart(
      {super.key,
      required this.english,
      required this.create,
      required this.learn,
      required this.tutorial});
  final bool english;
  final VoidCallback create;
  final VoidCallback? learn;
  final ValueChanged<String> tutorial;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final c = theme.colorScheme;
    String tr(String zh, String en) => english ? en : zh;
    final cards = [
      (
        'raman',
        tr('拉曼光谱', 'Raman spectroscopy'),
        tr('扣除基线，核对 464 与 608 cm⁻¹ 双峰。',
            'Correct the baseline and inspect the peaks near 464 and 608 cm⁻¹.')
      ),
      (
        'xrd',
        tr('晶体与衍射', 'Crystal diffraction'),
        tr('从 CIF 模拟衍射谱，检查 2θ 的零点偏移。',
            'Simulate a pattern from CIF and inspect the 2θ offset.')
      ),
      (
        'gem',
        tr('宝石观察', 'Gem observations'),
        tr('记录同一测点的三次读数，比较相对密度。',
            'Compare three relative density readings at one point.')
      ),
    ];
    Widget lesson((String, String, String) card) => Material(
        color: c.surface,
        shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(12),
            side: BorderSide(color: c.outlineVariant)),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
            onTap: () => tutorial(card.$1),
            child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      CustomPaint(
                          painter: _LessonDiagram(card.$1, c.primary),
                          size: const Size(double.infinity, 78)),
                      const SizedBox(height: 12),
                      Row(children: [
                        Expanded(
                            child: Text(card.$2,
                                style: theme.textTheme.titleMedium
                                    ?.copyWith(fontWeight: FontWeight.w600))),
                        Icon(Icons.arrow_forward_rounded,
                            color: c.primary, size: 18)
                      ]),
                      const SizedBox(height: 6),
                      Text(card.$3,
                          style: theme.textTheme.bodyMedium?.copyWith(
                              height: 1.5, color: c.onSurfaceVariant))
                    ]))));

    return Padding(
        padding: const EdgeInsets.symmetric(vertical: 20, horizontal: 12),
        child: Align(
            alignment: Alignment.topCenter,
            child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 960),
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      DecoratedBox(
                          decoration: BoxDecoration(
                              color: c.surface,
                              borderRadius: BorderRadius.circular(16),
                              border: Border.all(color: c.outlineVariant)),
                          child: Padding(
                              padding: const EdgeInsets.all(24),
                              child: Row(children: [
                                if (MediaQuery.sizeOf(context).width >=
                                    740) ...[
                                  Image.asset('assets/logo.png',
                                      key: const Key('workspace-logo'),
                                      width: 92,
                                      height: 92),
                                  const SizedBox(width: 24),
                                ],
                                Expanded(
                                    child: Column(
                                        crossAxisAlignment:
                                            CrossAxisAlignment.start,
                                        children: [
                                      if (MediaQuery.sizeOf(context).width <
                                          740)
                                        Image.asset('assets/logo.png',
                                            key: const Key('workspace-logo'),
                                            width: 48,
                                            height: 48),
                                      Text(tr('从一份样品开始', 'Start with a sample'),
                                          style: theme.textTheme.headlineSmall
                                              ?.copyWith(
                                                  fontWeight: FontWeight.w700)),
                                      const SizedBox(height: 8),
                                      Text(tr(
                                          '导入光谱、CIF 或数据表，按测点和测次保存分析记录。原件保持只读。',
                                          'Import spectra, CIF or tables. Organize results by point and run. Originals stay read-only.')),
                                      const SizedBox(height: 18),
                                      Wrap(
                                          spacing: 12,
                                          runSpacing: 8,
                                          children: [
                                            FilledButton.icon(
                                                onPressed: create,
                                                icon: const Icon(Icons.add),
                                                label: Text(tr(
                                                    '新建并导入', 'Import sample'))),
                                            OutlinedButton.icon(
                                                onPressed: learn,
                                                icon: const Icon(
                                                    Icons.school_outlined),
                                                label: Text(tr('学习中心 · 互动课程',
                                                    'Interactive courses'))),
                                          ]),
                                    ]))
                              ]))),
                      const SizedBox(height: 24),
                      Text(tr('合成样品练习', 'Practice with synthetic samples'),
                          style: theme.textTheme.titleMedium
                              ?.copyWith(fontWeight: FontWeight.w600)),
                      const SizedBox(height: 12),
                      LayoutBuilder(builder: (context, box) {
                        if (box.maxWidth < 690) {
                          return Column(
                              spacing: 14,
                              children: cards.map(lesson).toList());
                        }
                        return IntrinsicHeight(
                            child: Row(
                                crossAxisAlignment: CrossAxisAlignment.stretch,
                                spacing: 14,
                                children: [
                              for (final card in cards)
                                Expanded(child: lesson(card))
                            ]));
                      }),
                      const SizedBox(height: 18),
                      Text(
                          tr('Ctrl+O  导入数据     ·     Ctrl+K  搜索工具',
                              'Ctrl+O  Import     ·     Ctrl+K  Search tools'),
                          style: theme.textTheme.bodySmall),
                    ]))));
  }
}

// Decorative schematics only. Numerical previews are computed in the lesson.
class _LessonDiagram extends CustomPainter {
  const _LessonDiagram(this.kind, this.color);
  final String kind;
  final Color color;
  @override
  void paint(Canvas canvas, Size size) {
    final pen = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.8
      ..color = color
      ..strokeJoin = StrokeJoin.round;
    final wash = Paint()..color = color.withValues(alpha: .08);
    final faint = Paint()
      ..color = color.withValues(alpha: .14)
      ..strokeWidth = 1;
    canvas.drawRRect(
        RRect.fromRectAndRadius(Offset.zero & size, const Radius.circular(8)),
        wash);
    final w = size.width;
    if (kind == 'raman') {
      for (int i = 1; i < 4; i++) {
        canvas.drawLine(Offset(10, 16.0 * i), Offset(w - 10, 16.0 * i), faint);
      }
      final curve = Path();
      for (int i = 0; i <= 220; i++) {
        final x = i / 220;
        double peak(double center, double width) =>
            math.exp(-math.pow((x - center) / width, 2));
        final px = 10 + x * (w - 20);
        final py = 65 -
            6 * x -
            47 * peak(.33, .035) -
            32 * peak(.66, .05) -
            .7 * math.sin(x * 95);
        if (i == 0) {
          curve.moveTo(px, py);
        } else {
          curve.lineTo(px, py);
        }
      }
      canvas.drawPath(curve, pen);
      canvas.drawPath(
          curve
            ..lineTo(w - 10, 66)
            ..lineTo(10, 66)
            ..close(),
          wash);
      return;
    }
    canvas.translate(w / 2, 39);
    if (kind == 'xrd') {
      final a = [
        const Offset(-28, -11),
        const Offset(8, -11),
        const Offset(8, 25),
        const Offset(-28, 25)
      ];
      final b = [for (final p in a) p + const Offset(20, -14)];
      for (final plane in [b, a]) {
        final path = Path()..addPolygon(plane, true);
        canvas.drawPath(path, wash);
        canvas.drawPath(path, pen);
      }
      for (int i = 0; i < 4; i++) {
        canvas.drawLine(a[i], b[i], pen);
      }
      for (final p in [...a, ...b]) {
        canvas.drawCircle(p, 3.1, Paint()..color = color);
      }
    } else {
      const ring = [
        Offset(-22, -23),
        Offset(22, -23),
        Offset(38, -5),
        Offset(0, 28),
        Offset(-38, -5)
      ];
      canvas.drawPath(Path()..addPolygon(ring, true), pen);
      canvas.drawLine(ring[2], ring[4], pen);
      for (final sign in [-1.0, 1.0]) {
        final a = Offset(14 * sign, -5);
        canvas.drawPath(
            Path()
              ..moveTo(22 * sign, -23)
              ..lineTo(a.dx, a.dy)
              ..lineTo(0, 28),
            pen);
        canvas.drawLine(a, const Offset(0, -23), pen);
      }
      canvas.drawPath(
          Path()
            ..addPolygon(
                [const Offset(-14, -5), ring[3], const Offset(14, -5)], true),
          wash);
    }
  }

  @override
  bool shouldRepaint(_LessonDiagram old) =>
      kind != old.kind || color != old.color;
}
