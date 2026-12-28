import 'dart:convert';
import 'dart:math' as math;
import 'dart:typed_data';

import 'package:flutter/material.dart';

const _tools = {
  'outline': ('轮廓', 'Outline', Icons.polyline_outlined),
  'hole': ('孔洞', 'Hole', Icons.donut_small_outlined),
  'plate': ('薄片', 'Plate', Icons.layers_outlined),
  'attached': ('附生晶体', 'Attached crystal', Icons.hexagon_outlined),
  'frame': ('取景框', 'Frame', Icons.crop_free_outlined),
  'axis': ('晶向', 'Direction', Icons.north_east),
  'pointer': ('指示箭头', 'Arrow', Icons.arrow_outward_rounded),
  'spot': ('测点', 'Spot', Icons.adjust_rounded),
  'face': ('晶面', 'Crystal face', Icons.horizontal_rule),
  'band': ('条带', 'Band', Icons.water_outlined),
};
const _polygon = {'outline', 'hole', 'plate', 'attached'};

/// All vertices remain in oriented source pixels even when the display zooms.
class ObservationLayers extends StatefulWidget {
  const ObservationLayers(
      {super.key,
      required this.photo,
      required this.initial,
      required this.insets,
      this.english = false});
  final Map photo;
  final List initial;
  final bool insets, english;
  @override
  State<ObservationLayers> createState() => _LayerState();
}

class _LayerState extends State<ObservationLayers> {
  String tr(String zh, String en) => widget.english ? en : zh;
  String toolName(String id) {
    final item = _tools[id];
    return item == null ? id : tr(item.$1, item.$2);
  }

  late List<Map> layers;
  late String tool;
  late Uint8List pixels;
  late Size imageSize;
  List<Offset> points = [];
  final label = TextEditingController();
  final view = TransformationController();
  int? index, grab;
  bool pan = false, showLabels = true;
  String? warning;

  @override
  void initState() {
    super.initState();
    layers = (jsonDecode(jsonEncode(widget.initial)) as List).cast<Map>();
    tool = widget.insets ? 'frame' : 'outline';
    imageSize = Size((widget.photo['width'] as num).toDouble(),
        (widget.photo['height'] as num).toDouble());
    pixels = base64Decode(widget.photo['image']);
  }

  @override
  void dispose() {
    label.dispose();
    view.dispose();
    super.dispose();
  }

  Offset _source(Offset p, Size display) => Offset(
        (p.dx / display.width).clamp(0, 1) * imageSize.width,
        (p.dy / display.height).clamp(0, 1) * imageSize.height,
      );

  void _add(Offset p, Size size) {
    if (pan) return;
    if (points.length >=
        (_polygon.contains(tool)
            ? 128
            : tool == 'spot'
                ? 1
                : 2)) return;
    final next = _source(p, size);
    if (points.any((old) => (old - next).distance < .25)) return;
    setState(() {
      points = [...points, next];
      warning = null;
    });
  }

  void _startMove(Offset p, Size size) {
    if (pan || points.isEmpty) return;
    final xy = _source(p, size);
    double best =
        16 * imageSize.width / size.width / view.value.getMaxScaleOnAxis();
    grab = null;
    for (var i = 0; i < points.length; i++) {
      final distance = (points[i] - xy).distance;
      if (distance <= best) {
        grab = i;
        best = distance;
      }
    }
  }

  void _move(Offset p, Size size) {
    if (grab == null || pan) return;
    setState(() {
      points = [...points]..[grab!] = _source(p, size);
    });
  }

  void _clear() {
    points = [];
    label.clear();
    index = null;
    grab = null;
    warning = null;
    pan = false;
  }

  bool _commit() {
    if (points.length <
        (_polygon.contains(tool)
            ? 3
            : tool == 'spot'
                ? 1
                : 2)) {
      setState(() => warning = _polygon.contains(tool)
          ? tr('请至少点选三个顶点。', 'Pick at least three vertices.')
          : tool == 'spot'
              ? tr('请点选测点中心。', 'Pick the center of the spot.')
              : tr('请点选两个端点。', 'Pick both endpoints.'));
      return false;
    }
    final value = {
      'type': tool,
      'points': [
        for (final p in points) [p.dx, p.dy]
      ],
      'label': label.text.trim()
    };
    setState(() {
      if (index != null) {
        layers[index!] = value;
      } else {
        layers.add(value);
      }
      _clear();
    });
    return true;
  }

  void _edit(int i) {
    if (index != null || points.isNotEmpty) {
      setState(() => warning =
          tr('请先完成或取消当前图层。', 'Finish or cancel the current layer first.'));
      return;
    }
    final layer = layers[i];
    setState(() {
      index = i;
      tool = layer['type'];
      label.text = layer['label'] ?? '';
      points = [
        for (final p in layer['points'])
          Offset((p[0] as num).toDouble(), (p[1] as num).toDouble())
      ];
      pan = false;
    });
  }

  void _finish() {
    if ((index != null || points.isNotEmpty) && !_commit()) return;
    if (layers.isEmpty) {
      setState(() => warning = tr('请至少完成一个图层。', 'Finish at least one layer.'));
      return;
    }
    Navigator.pop(context, layers);
  }

  Widget _canvas() => ColoredBox(
      color: Theme.of(context).colorScheme.surfaceContainerLow,
      child: ClipRect(child: LayoutBuilder(builder: (_, constraints) {
        final ratio = math.min(constraints.maxWidth / imageSize.width,
            constraints.maxHeight / imageSize.height);
        final size = imageSize * ratio;
        return Center(
            child: InteractiveViewer(
                transformationController: view,
                minScale: 1,
                maxScale: 12,
                panEnabled: pan,
                scaleEnabled: pan,
                child: GestureDetector(
                  behavior: HitTestBehavior.opaque,
                  onTapUp: pan ? null : (e) => _add(e.localPosition, size),
                  onPanStart:
                      pan ? null : (e) => _startMove(e.localPosition, size),
                  onPanUpdate: pan ? null : (e) => _move(e.localPosition, size),
                  onPanEnd: pan ? null : (_) => grab = null,
                  child: MouseRegion(
                      cursor: pan
                          ? SystemMouseCursors.grab
                          : SystemMouseCursors.precise,
                      child: SizedBox.fromSize(
                          size: size,
                          child: CustomPaint(
                              foregroundPainter: _Marks(
                                  [...layers],
                                  index,
                                  tool,
                                  points,
                                  ratio,
                                  showLabels,
                                  Theme.of(context).textTheme.labelMedium!),
                              child: Image.memory(pixels,
                                  fit: BoxFit.fill,
                                  semanticLabel: tr('原始观察图像',
                                      'Original observation image'))))),
                )));
      })));

  Widget _sidebar() => ListView(padding: const EdgeInsets.all(12), children: [
        Wrap(spacing: 4, runSpacing: 4, children: [
          for (final t in _tools.entries)
            ChoiceChip(
                selected: t.key == tool && !pan,
                label: Text(toolName(t.key)),
                avatar: Icon(t.value.$3, size: 16),
                onSelected: (_) {
                  if (t.key != tool && (index != null || points.isNotEmpty)) {
                    setState(() => warning = tr('请先完成或取消当前图层。',
                        'Finish or cancel the current layer first.'));
                    return;
                  }
                  setState(() {
                    tool = t.key;
                    pan = false;
                    warning = null;
                  });
                }),
        ]),
        const SizedBox(height: 8),
        Text(pan
            ? tr('拖动平移，滚轮缩放。再次点选绘图工具继续标注。',
                'Drag to pan and scroll to zoom. Select a drawing tool to resume.')
            : _polygon.contains(tool)
                ? tr('依次点选顶点，完成后自动闭合。拖动顶点可修正。',
                    'Click each vertex. The outline closes when you finish. Drag to adjust.')
                : tool == 'frame'
                    ? tr('依次点选取景框两个对角。',
                        'Pick two opposite corners of the frame.')
                    : tool == 'spot'
                        ? tr('点选测点中心。圆圈仅标位置，不表示束斑直径。',
                            'Pick the spot center. The circle indicates location only, not beam diameter.')
                        : tr('依次点选起点和终点。', 'Pick the start and end points.')),
        const SizedBox(height: 12),
        TextField(
            controller: label,
            maxLength: 18,
            decoration: InputDecoration(
                labelText: tool == 'axis'
                    ? tr('晶向标注 · 默认 c', 'Direction label (default c)')
                    : tr('短标注（可选）', 'Short label (optional)'))),
        if (warning != null)
          Text(warning!,
              style: TextStyle(color: Theme.of(context).colorScheme.error)),
        Wrap(spacing: 6, children: [
          IconButton(
              tooltip: tr('撤销上一个点', 'Undo last point'),
              onPressed: points.isEmpty
                  ? null
                  : () => setState(
                      () => points = points.sublist(0, points.length - 1)),
              icon: const Icon(Icons.undo)),
          TextButton(
              onPressed: () => setState(_clear),
              child: Text(tr('取消当前层', 'Cancel layer'))),
          FilledButton.tonal(
              onPressed: _commit,
              child: Text(tr('完成图层 · ${points.length} 点',
                  'Finish layer · ${points.length} pts'))),
        ]),
        const Divider(),
        for (var i = 0; i < layers.length; i++)
          ListTile(
              dense: true,
              selected: index == i,
              contentPadding: EdgeInsets.zero,
              title: Text(
                  '${i + 1} · ${toolName(layers[i]['type'])}  ${layers[i]['label'] ?? ''}'),
              onTap: () => _edit(i),
              trailing: Wrap(children: [
                if (i > 0)
                  IconButton(
                      tooltip: tr('向下移动一层', 'Move layer down'),
                      onPressed: index != null
                          ? null
                          : () => setState(() {
                                final v = layers.removeAt(i);
                                layers.insert(i - 1, v);
                              }),
                      icon: const Icon(Icons.arrow_upward, size: 17)),
                IconButton(
                    tooltip: tr('删除图层', 'Delete layer'),
                    onPressed: index != null
                        ? null
                        : () => setState(() => layers.removeAt(i)),
                    icon: const Icon(Icons.delete_outline, size: 17)),
              ])),
      ]);

  @override
  Widget build(BuildContext context) => Dialog(
      insetPadding: const EdgeInsets.all(12),
      clipBehavior: Clip.antiAlias,
      child: Column(children: [
        Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
            child: Row(children: [
              Expanded(
                  child: Text(
                      widget.insets
                          ? tr('跨尺度取景与标注', 'Multi-scale frames and labels')
                          : tr('晶习素描图层', 'Crystal habit layers'),
                      style: Theme.of(context).textTheme.titleMedium)),
              IconButton(
                  tooltip: showLabels
                      ? tr('隐藏图面文字', 'Hide labels')
                      : tr('显示图面文字', 'Show labels'),
                  onPressed: () => setState(() => showLabels = !showLabels),
                  icon: Icon(showLabels
                      ? Icons.label_outline
                      : Icons.label_off_outlined)),
              IconButton(
                  tooltip: tr('平移与缩放', 'Pan and zoom'),
                  isSelected: pan,
                  onPressed: () => setState(() => pan = !pan),
                  icon: const Icon(Icons.pan_tool_outlined)),
              IconButton(
                  tooltip: tr('适应窗口', 'Fit to window'),
                  onPressed: () => view.value = Matrix4.identity(),
                  icon: const Icon(Icons.fit_screen_outlined)),
              IconButton(
                  tooltip: tr('放弃编辑', 'Discard edits'),
                  onPressed: () => Navigator.pop(context),
                  icon: const Icon(Icons.close)),
              FilledButton(
                  onPressed: _finish, child: Text(tr('应用图层', 'Apply layers'))),
            ])),
        Expanded(
            child: LayoutBuilder(
                builder: (_, box) => box.maxWidth < 650
                    ? Column(children: [
                        Expanded(flex: 5, child: _canvas()),
                        Expanded(flex: 4, child: _sidebar())
                      ])
                    : Row(children: [
                        Expanded(child: _canvas()),
                        SizedBox(width: 300, child: _sidebar())
                      ]))),
      ]));
}

/// Place edit labels in the viewport without moving their source vertices.
/// The complete text always stays in the layer list at very small sizes.
Rect? observationLabelRect(
    Size size, Offset target, Size label, double radius, List<Rect> reserved) {
  const pad = 1.5;
  final right = size.width - label.width - pad,
      bottom = size.height - label.height - pad;
  if (right < pad || bottom < pad) return null;
  for (var i = 0; i <= math.min(reserved.length + 1, 16); i++) {
    final offset = radius + 3 + i * (label.height + 4) * .75;
    for (final (x, y) in const [
      (1, -1),
      (-1, -1),
      (1, 1),
      (-1, 1),
      (0, -1),
      (0, 1),
      (1, 0),
      (-1, 0)
    ]) {
      final left = target.dx - label.width / 2 + x * (offset + label.width / 2);
      final top =
          target.dy - label.height / 2 + y * (offset + label.height / 2);
      final rect = Offset(left.clamp(pad, right).toDouble(),
              top.clamp(pad, bottom).toDouble()) &
          label;
      if (!reserved.any(rect.inflate(pad).overlaps)) return rect;
    }
  }
  return null;
}

class _Marks extends CustomPainter {
  _Marks(this.layers, this.index, this.type, this.current, this.ratio,
      this.labels, this.font);
  final bool labels;
  final TextStyle font;
  final List<Map> layers;
  final int? index;
  final String type;
  final List<Offset> current;
  final double ratio;

  @override
  void paint(Canvas canvas, Size size) {
    canvas.save();
    canvas.clipRect(Offset.zero & size);
    final captions = <(Offset, String, double)>[];
    final reserved = <Rect>[];
    for (final vertex in current) {
      reserved.add(Rect.fromCircle(center: vertex * ratio, radius: 6));
    }
    void shape(String kind, List<Offset> points, bool editing, String title) {
      if (points.isEmpty) return;
      final pts = [for (final p in points) p * ratio];
      final line = Path();
      if (kind == 'spot') {
        line.addOval(Rect.fromCircle(center: pts.first, radius: 8));
      } else if (kind == 'frame' && pts.length == 2) {
        line.addRect(Rect.fromPoints(pts.first, pts.last));
      } else {
        line.addPolygon(pts, _polygon.contains(kind) && pts.length > 2);
        if ((kind == 'axis' || kind == 'pointer') && pts.length == 2) {
          final a = (pts[1] - pts[0]).direction;
          for (final sign in [-1, 1]) {
            final end = pts[1] - Offset.fromDirection(a + sign * .45, 11);
            line.moveTo(pts[1].dx, pts[1].dy);
            line.lineTo(end.dx, end.dy);
          }
        }
      }
      final p = Paint()
        ..strokeWidth = 3.5
        ..style = PaintingStyle.stroke
        ..color = Colors.white;
      canvas.drawPath(line, p);
      p
        ..strokeWidth = 1.8
        ..color = editing
            ? const Color(0xffc5370c)
            : kind == 'hole'
                ? const Color(0xff8035bf)
                : const Color(0xff1151ab);
      canvas.drawPath(line, p);
      if (editing) {
        for (final v in pts) {
          canvas.drawCircle(v, 4.5, Paint()..color = Colors.white);
          canvas.drawCircle(v, 3.2, Paint()..color = p.color);
        }
      } else if (labels) {
        final anchor = switch (kind) {
          'axis' || 'pointer' => pts.last,
          'frame' => Rect.fromPoints(pts.first, pts.last).topLeft,
          _ => pts.first,
        };
        final radius = kind == 'spot' ? 9.0 : 3.0;
        reserved.add(Rect.fromCircle(center: anchor, radius: radius));
        if (title.isNotEmpty) captions.add((anchor, title, radius));
      }
    }

    for (var i = 0; i < layers.length; i++) {
      if (i == index) continue;
      final v = layers[i];
      shape(
          v['type'],
          [
            for (final p in v['points'])
              Offset((p[0] as num).toDouble(), (p[1] as num).toDouble())
          ],
          false,
          v['label'] ?? '');
    }
    shape(type, current, true, '');
    for (final (anchor, title, radius) in captions) {
      final txt = TextPainter(
          text: TextSpan(
              text: title,
              style:
                  font.copyWith(fontSize: 12, color: const Color(0xff123365))),
          textDirection: TextDirection.ltr)
        ..layout(maxWidth: math.min(140.0, size.width));
      final rect =
          observationLabelRect(size, anchor, txt.size, radius, reserved);
      if (rect != null) {
        reserved.add(rect.inflate(1.5));
        final lineEnd = Offset(
            anchor.dx.clamp(rect.left, rect.right).toDouble(),
            anchor.dy.clamp(rect.top, rect.bottom).toDouble());
        final line = lineEnd - anchor;
        if (line.distance > radius + 6) {
          final from = anchor + Offset.fromDirection(line.direction, radius);
          canvas.drawLine(
              from,
              lineEnd,
              Paint()
                ..color = Colors.white
                ..strokeWidth = 2.5);
          canvas.drawLine(
              from,
              lineEnd,
              Paint()
                ..color = const Color(0xff123365)
                ..strokeWidth = 1);
        }
        canvas.drawRRect(
            RRect.fromRectAndRadius(rect.inflate(1), const Radius.circular(2)),
            Paint()..color = const Color(0xf5ffffff));
        txt.paint(canvas, rect.topLeft);
      }
      txt.dispose();
    }
    canvas.restore();
  }

  @override
  bool shouldRepaint(_Marks old) => true;
}
