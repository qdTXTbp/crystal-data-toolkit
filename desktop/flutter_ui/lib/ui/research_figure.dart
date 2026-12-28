import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/material.dart';

/// The hit area is the actual PNG, including its outer margins. The point is
/// already in child coordinates after InteractiveViewer inverts the transform.
Map<String, double>? researchVoxel(
    Map interaction, Rect image, Offset position) {
  if (!image.contains(position) || image.isEmpty) return null;
  final x = (position.dx - image.left) / image.width;
  final y = (position.dy - image.top) / image.height;
  for (final Map panel in interaction['panels']) {
    final b = (panel['bounds'] as List).cast<num>();
    if (x < b[0] ||
        x > b[2] ||
        y < b[1] ||
        y > b[3] ||
        b[2] <= b[0] ||
        b[3] <= b[1]) continue;
    final Map current = interaction['current'];
    final point = <String, double>{
      for (final k in ['x', 'y', 'z']) 'pick_$k': (current[k] as num).toDouble()
    };
    for (final key in ['x', 'y']) {
      final limits = (panel['${key}Limits'] as List).cast<num>();
      final axis = key == 'x' ? panel['horizontal'] : panel['vertical'];
      final fraction =
          key == 'x' ? (x - b[0]) / (b[2] - b[0]) : (b[3] - y) / (b[3] - b[1]);
      final value = limits.first + (limits.last - limits.first) * fraction;
      final choices = (panel['${key}Values'] as List).cast<num>();
      final coord = choices
          .reduce((a, b) => (a - value).abs() <= (b - value).abs() ? a : b);
      point['pick_$axis'] = coord.toDouble();
    }
    return point;
  }
  return null;
}

class ResearchFigure extends StatefulWidget {
  const ResearchFigure(
      {super.key,
      required this.reply,
      required this.viewer,
      required this.pick,
      required this.english});
  final Map reply;
  final TransformationController viewer;
  final ValueChanged<Map<String, double>> pick;
  final bool english;
  @override
  State<ResearchFigure> createState() => _ResearchFigureState();
}

class _ResearchFigureState extends State<ResearchFigure> {
  late Uint8List bytes;
  late Size size;
  void decode() {
    bytes = base64Decode(widget.reply['figure']);
    final data = ByteData.sublistView(bytes);
    size = Size(data.getUint32(16).toDouble(), data.getUint32(20).toDouble());
  }

  @override
  void initState() {
    super.initState();
    decode();
  }

  @override
  void didUpdateWidget(ResearchFigure oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.reply['figure'] != widget.reply['figure']) decode();
  }

  @override
  Widget build(BuildContext context) {
    final linked = widget.reply['interaction'];
    final active = linked?['kind'] == 'voxel';
    return ColoredBox(
        color: Colors.white,
        child: LayoutBuilder(builder: (context, box) {
          final frame = Alignment.center.inscribe(
              applyBoxFit(BoxFit.contain, size, box.biggest).destination,
              Offset.zero & box.biggest);
          final figure = Image.memory(bytes,
              fit: BoxFit.contain,
              semanticLabel: widget.reply['summary'],
              gaplessPlayback: false);
          return InteractiveViewer(
              transformationController: widget.viewer,
              minScale: 1,
              maxScale: 8,
              child: SizedBox.expand(
                  child: active
                      ? MouseRegion(
                          cursor: SystemMouseCursors.precise,
                          child: GestureDetector(
                              behavior: HitTestBehavior.opaque,
                              onTapUp: (tap) {
                                final coord = researchVoxel(
                                    linked, frame, tap.localPosition);
                                if (coord != null)
                                  widget.pick(coord);
                                else
                                  ScaffoldMessenger.maybeOf(context)
                                      ?.showSnackBar(SnackBar(
                                          duration: const Duration(seconds: 2),
                                          content: Text(widget.english
                                              ? 'Pick a point inside an orthogonal section.'
                                              : '请在正交切片内选点。')));
                              },
                              child: figure))
                      : figure));
        }));
  }
}
