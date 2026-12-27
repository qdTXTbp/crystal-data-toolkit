import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../theme.dart' show Dim;

/// Closed-form teaching illustrations, independent of the user's data and the analysis engine.
class LearningExperiment extends StatefulWidget {
  const LearningExperiment({super.key, required this.kind});
  final String kind;
  @override
  State<LearningExperiment> createState() => _LearningExperimentState();
}

class _LearningExperimentState extends State<LearningExperiment> {
  late double value = widget.kind == 'xrd'
      ? 8
      : widget.kind == 'gem'
          ? 10
          : 55;
  @override
  Widget build(BuildContext context) {
    final xrd = widget.kind == 'xrd', gem = widget.kind == 'gem';
    final cs = Theme.of(context).colorScheme;
    final shift = value / 100;
    final spread = value / 1000;
    final angle =
        360 * math.asin(1.5406 * math.sqrt(3) / (2 * 5.431)) / math.pi;
    final title = xrd
        ? '移动零点，看模拟刻线如何对齐'
        : gem
            ? '改变三次读数的离散程度'
            : '降低阈值，找回弱峰';
    final label = xrd
        ? '零点 ${shift.toStringAsFixed(2)}°'
        : gem
            ? '间距 ${spread.toStringAsFixed(3)}'
            : '阈值 ${value.round()}%';
    final feedback = xrd
        ? '预测 ${(angle + shift).toStringAsFixed(3)}° · 合成观测 ${(angle + .08).toStringAsFixed(3)}°'
        : gem
            ? '均值 2.650 · 样本标准差 ${spread.toStringAsFixed(3)}'
            : '高于或等于阈值的峰 ${value <= 35 ? 2 : 1} / 2 · 35% 时弱峰刚好达标';
    return DecoratedBox(
        decoration: BoxDecoration(
            border: Border.all(color: cs.outlineVariant),
            borderRadius: BorderRadius.circular(12)),
        child: Padding(
            padding: const EdgeInsets.all(14),
            child:
                Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text('动手试一试　$title',
                  style: const TextStyle(fontWeight: FontWeight.w700)),
              const SizedBox(height: 10),
              SizedBox(
                  width: double.infinity,
                  height: 98,
                  child: CustomPaint(
                      painter: _TeachingPlot(widget.kind, value, cs))),
              Row(children: [
                Text(label),
                Expanded(
                    child: Slider(
                        min: xrd ? -25 : 1,
                        max: xrd
                            ? 25
                            : gem
                                ? 40
                                : 100,
                        divisions: xrd
                            ? 50
                            : gem
                                ? 39
                                : 99,
                        value: value,
                        label: label,
                        onChanged: (n) => setState(() => value = n))),
                IconButton(
                    onPressed: () => setState(() => value = xrd
                        ? 8
                        : gem
                            ? 10
                            : 7),
                    tooltip: '使用教学值',
                    icon: const Icon(Icons.restart_alt))
              ]),
              Text(feedback,
                  style: TextStyle(
                      color: cs.primary, fontWeight: FontWeight.bold)),
              const Text('概念演示，不改变实操参数或研究数据。', style: TextStyle(fontSize: 12))
            ])));
  }
}

class _TeachingPlot extends CustomPainter {
  _TeachingPlot(this.kind, this.value, this.colors);
  final String kind;
  final double value;
  final ColorScheme colors;
  @override
  void paint(Canvas canvas, Size size) {
    final w = size.width, base = size.height - 24;
    final line = Paint()
      ..strokeWidth = 2
      ..color = colors.primary
      ..style = PaintingStyle.stroke;
    void label(String text, double x, double y, Color color) {
      final p = TextPainter(
          text: TextSpan(
              text: text, style: TextStyle(fontFamily: Dim.font, fontFamilyFallback: Dim.fallback, color: color, fontSize: 12)),
          textDirection: TextDirection.ltr)
        ..layout();
      p.paint(canvas,
          Offset((x - p.width / 2).clamp(0.0, math.max(0.0, w - p.width)), y));
      p.dispose();
    }

    canvas.drawLine(
        Offset(0, base), Offset(w, base), line..color = colors.outlineVariant);
    if (kind == 'gem') {
      for (int i = -1; i <= 1; i++) {
        final dx = w * (.5 + i * value / 100);
        canvas.drawLine(Offset(dx, base), Offset(dx, base - 36),
            line..color = colors.primary);
        canvas.drawCircle(Offset(dx, base - 36), 5,
            Paint()..color = i == 0 ? colors.tertiary : colors.primary);
        label((2.65 + i * value / 1000).toStringAsFixed(3), w * (.5 + i * .35),
            base + 4, colors.onSurface);
        canvas.drawLine(Offset(dx, base), Offset(w * (.5 + i * .35), base + 4),
            line..color = colors.outline);
      }
      return;
    }
    final curve = Path();
    for (int i = 0; i <= 600; i++) {
      final t = i / 600;
      final y = kind == 'xrd'
          ? math.exp(-math.pow((t - .628) / .045, 2))
          : math.exp(-math.pow((t - .28) / .047, 2)) +
              .35 * math.exp(-math.pow((t - .74) / .08, 2));
      if (i == 0) {
        curve.moveTo(0, base);
      } else {
        curve.lineTo(w * t, base - 64 * y);
      }
    }
    canvas.drawPath(curve, line..color = colors.primary);
    if (kind == 'xrd') {
      final x = w * (.5 + value * .016);
      canvas.drawLine(
          Offset(x, 0), Offset(x, base), line..color = colors.error);
      label('(111) 预测刻线', x, base + 4, colors.onSurface);
    } else {
      final y = base - 64 * value / 100;
      for (double x = 0; x < w; x += 8) {
        canvas.drawLine(
            Offset(x, y), Offset(x + 4, y), line..color = colors.error);
      }
      label('464 cm⁻¹', w * .28, base + 4, colors.onSurface);
      label('608 cm⁻¹', w * .74, base + 4, colors.onSurface);
    }
  }

  @override
  bool shouldRepaint(_TeachingPlot old) =>
      value != old.value || kind != old.kind || colors != old.colors;
}
