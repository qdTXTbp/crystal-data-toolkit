import 'dart:convert';
import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../api.dart';
import 'tool_drafts.dart';

const microPath = '/api/desktop/gemology/microscopy';
const microOp = 'microscopy';
const _names = {'scale': '标尺', 'length': '长度', 'angle': '夹角', 'area': '面积'};

class MicroscopyDialog extends StatefulWidget {
  const MicroscopyDialog(
      {super.key,
      required this.api,
      required this.project,
      required this.record,
      required this.source});
  final Api api;
  final String project;
  final Map record, source;
  @override
  State<MicroscopyDialog> createState() => _MicroscopyState();
}

class _MicroscopyState extends State<MicroscopyDialog> {
  late final Map previous =
      widget.record['operation'] == microOp ? widget.record['params'] : {};
  late final Map cal = previous['calibration'] ?? {};
  late final image = base64Decode(widget.source['image']);
  late final native = Size((widget.source['width'] as num).toDouble(),
      (widget.source['height'] as num).toDouble());
  late final length =
      TextEditingController(text: cal['length']?.toString() ?? '');
  late final source = TextEditingController(text: cal['source'] ?? '');
  final label = TextEditingController();
  final transform = TransformationController();
  final scroll = ScrollController();
  late String unit = cal['unit'] ?? 'μm';
  late String tool = cal.isEmpty ? 'scale' : 'length';
  late List<Offset> bar = decode(cal['points'] ?? []);
  late List<Map> objects = List<Map>.from(previous['items'] ?? []);
  List<Offset> points = [];
  int? editing;
  bool confirmed = false, busy = false;
  int revision = 0;
  String? error;
  Map? preview;

  static List<Offset> decode(List pairs) =>
      [for (final p in pairs) Offset(p[0].toDouble(), p[1].toDouble())];
  static List<List<double>> encode(List<Offset> points) => [
        for (final p in points) [p.dx, p.dy]
      ];
  static int pointLimit(String kind) => switch (kind) {
        'angle' => 3,
        'area' => 128,
        _ => 2,
      };
  int get limit => pointLimit(tool);
  int get minimum => tool == 'area' ? 3 : limit;
  double? get reference => double.tryParse(length.text.trim());
  bool get ready =>
      bar.length == 2 &&
      (bar.last - bar.first).distance >= 2 &&
      (reference ?? 0) > 0 &&
      reference!.isFinite;
  bool get clean => points.isEmpty && editing == null;

  // Validate all points in original image pixels before adopting any of the
  // draft. Never store the image itself, calculated values or a preview.
  bool _validPoints(dynamic pairs, String kind, {bool complete = false}) {
    final max = pointLimit(kind);
    final min = kind == 'area' ? 3 : max;
    return pairs is List &&
        pairs.length <= max &&
        (!complete || pairs.length >= min) &&
        pairs.every((p) =>
            p is List &&
            p.length == 2 &&
            p[0] is num &&
            p[1] is num &&
            p[0] >= 0 &&
            p[0] <= native.width &&
            p[1] >= 0 &&
            p[1] <= native.height);
  }

  @override
  void initState() {
    super.initState();
    final data = ToolDraftScope.restore(context, 'micro') ??
        ToolDraftScope.restore(context, microOp);
    if (data == null ||
        widget.source['photo_sha256'] is! String ||
        data['photo_sha256'] != widget.source['photo_sha256']) return;
    final mode = data['mode'], items = data['items'], index = data['editing'];
    final scale = data['bar'];
    if (mode is! String ||
        !_names.containsKey(mode) ||
        !const ['μm', 'mm', 'nm'].contains(data['unit']) ||
        data['length'] is! String ||
        data['source'] is! String ||
        data['label'] is! String ||
        data['confirmed'] is! bool ||
        scale is! List ||
        scale.length == 1 ||
        !_validPoints(scale, 'scale') ||
        !_validPoints(data['points'], mode) ||
        items is! List ||
        items.any((item) =>
            item is! Map ||
            item['kind'] == 'scale' ||
            !_names.containsKey(item['kind']) ||
            item['label'] is! String ||
            !_validPoints(item['points'], item['kind'], complete: true)) ||
        (index != null &&
            (index is! int ||
                index < 0 ||
                index >= items.length ||
                items[index]['kind'] != mode))) return;

    length.text = data['length'];
    source.text = data['source'];
    label.text = data['label'];
    unit = data['unit'];
    tool = mode;
    bar = decode(scale);
    objects = List<Map>.from(items);
    points = decode(data['points']);
    editing = index;
    confirmed = ready && data['confirmed'] == true;
  }

  void _publish() {
    ToolDraftScope.read(context)?.onChanged({
      'tool': 'micro',
      'version': 1,
      'photo_sha256': widget.source['photo_sha256'],
      'length': length.text,
      'source': source.text,
      'unit': unit,
      'confirmed': confirmed,
      'bar': encode(bar),
      'mode': tool,
      'label': label.text,
      'points': encode(points),
      'editing': editing,
      'items': [
        for (final item in objects)
          {
            'kind': item['kind'],
            'points': item['points'],
            'label': item['label']
          }
      ],
    });
  }

  @override
  void dispose() {
    for (final controller in [length, source, label]) {
      controller.dispose();
    }
    transform.dispose();
    scroll.dispose();
    super.dispose();
  }

  void edit(VoidCallback fn, {bool calibration = false}) {
    setState(() {
      fn();
      revision++;
      if (calibration) confirmed = false;
      error = null;
      preview = null;
    });
    _publish();
  }

  void cancelDraft() {
    points = [];
    editing = null;
    label.clear();
  }

  void pick(Offset p) {
    if (busy || points.length >= limit) return;
    edit(() => points = [...points, p], calibration: tool == 'scale');
  }

  void applyDraft() {
    if (points.length < minimum) return;
    edit(() {
      if (tool == 'scale') {
        if ((points[1] - points[0]).distance < 2) {
          error = '标尺至少需要两个原图像素。';
          return;
        }
        bar = points;
        confirmed = false;
        tool = 'length';
      } else {
        final item = {
          'kind': tool,
          'points': encode(points),
          'label': label.text.trim()
        };
        if (editing != null) {
          objects[editing!] = item;
        } else {
          objects.add(item);
        }
      }
      cancelDraft();
    });
  }

  Future<void> submit(bool save) async {
    if (busy || !canCheck || (save && preview == null)) return;
    final requested = revision;
    FocusScope.of(context).unfocus();
    setState(() {
      if (!save) preview = null;
      busy = true;
      error = null;
    });
    try {
      final options = save
          ? preview!['params']
          : {
              'calibration': {
                'length': reference,
                'source': source.text.trim(),
                'unit': unit,
                'points': encode(bar)
              },
              'confirmed': confirmed,
              'photo_sha256': widget.source['photo_sha256'],
              'items': objects,
            };
      final result = await ToolDraftScope.whileBusy(
          context,
          () => widget.api
                  .postJson(save ? '/api/desktop/project/analyze' : microPath, {
                'project': widget.project,
                'asset': widget.record['asset'],
                'options': options,
                if (save) ...{
                  'parent': widget.record['id'],
                  'operation': microOp
                } else
                  'action': 'preview',
              }));
      if (!mounted) return;
      if (save) {
        ToolDraftScope.read(context)?.onChanged(null);
        Navigator.pop(context, result);
        return;
      }
      if (requested != revision) return;
      preview = result;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && scroll.hasClients) {
          scroll.jumpTo(scroll.position.maxScrollExtent);
        }
      });
    } catch (e) {
      if (requested == revision) error = e.toString();
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  void zoom(double ratio, Size size) {
    final matrix = transform.value.clone();
    final factor = matrix.getMaxScaleOnAxis();
    final target = (factor * ratio).clamp(1.0, 32.0);
    if (target == 1) {
      transform.value = Matrix4.identity();
      return;
    }
    final center = transform.toScene(size.center(Offset.zero));
    final dx = (size.width / 2 - center.dx * target)
        .clamp(size.width * (1 - target), 0.0);
    final dy = (size.height / 2 - center.dy * target)
        .clamp(size.height * (1 - target), 0.0);
    transform.value = Matrix4.identity()
      ..translateByDouble(dx, dy, 0, 1)
      ..scaleByDouble(target, target, 1, 1);
  }

  Widget canvas(BuildContext context) => LayoutBuilder(builder: (context, c) {
        final size = Size(c.maxWidth, math.max(1, c.maxHeight - 48));
        final scale =
            math.min(size.width / native.width, size.height / native.height);
        final rect = Size(native.width * scale, native.height * scale);
        final colors = Theme.of(context).colorScheme;
        return ClipRRect(
            borderRadius: BorderRadius.circular(12),
            child: ColoredBox(
                color: colors.surfaceContainerHigh,
                child: Stack(children: [
                  Positioned.fill(
                      top: 48,
                      child: InteractiveViewer(
                          transformationController: transform,
                          maxScale: 32,
                          minScale: 1,
                          child: Center(
                              child: SizedBox.fromSize(
                                  size: rect,
                                  child: MouseRegion(
                                      cursor: SystemMouseCursors.precise,
                                      child: GestureDetector(
                                          key: const ValueKey('micro-photo'),
                                          behavior: HitTestBehavior.opaque,
                                          onTapUp: (d) =>
                                              pick(d.localPosition / scale),
                                          child: Stack(
                                              fit: StackFit.expand,
                                              children: [
                                                Image.memory(image,
                                                    fit: BoxFit.fill,
                                                    filterQuality:
                                                        FilterQuality.medium),
                                                AnimatedBuilder(
                                                    animation: transform,
                                                    builder: (context, _) =>
                                                        CustomPaint(
                                                            painter: _Overlay(
                                                                scale,
                                                                transform.value
                                                                    .getMaxScaleOnAxis(),
                                                                bar,
                                                                objects,
                                                                points,
                                                                tool,
                                                                editing)))
                                              ]))))))),
                  Positioned(
                      right: 8,
                      top: 4,
                      child: Material(
                          color: colors.surface.withValues(alpha: .94),
                          borderRadius: BorderRadius.circular(10),
                          child: Row(mainAxisSize: MainAxisSize.min, children: [
                            IconButton(
                                tooltip: '缩小',
                                onPressed: () => zoom(.5, size),
                                icon: const Icon(Icons.remove)),
                            AnimatedBuilder(
                                animation: transform,
                                builder: (_, __) => Text(
                                    '${transform.value.getMaxScaleOnAxis().toStringAsFixed(1)}×')),
                            IconButton(
                                tooltip: '放大',
                                onPressed: () => zoom(2, size),
                                icon: const Icon(Icons.add)),
                            IconButton(
                                tooltip: '适应窗口',
                                onPressed: () =>
                                    transform.value = Matrix4.identity(),
                                icon: const Icon(Icons.fit_screen))
                          ]))),
                ])));
      });

  Widget settings(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    final data = preview?['data'];
    final value = ready ? reference! / (bar.last - bar.first).distance : null;
    return ListView(
        controller: scroll,
        padding: const EdgeInsets.fromLTRB(4, 4, 12, 8),
        children: [
          Text('1　校准比例', style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 10),
          Row(children: [
            Expanded(
                child: TextField(
                    controller: length,
                    readOnly: busy,
                    decoration: const InputDecoration(labelText: '标尺实际长度'),
                    onChanged: (_) => edit(() {}, calibration: true))),
            const SizedBox(width: 8),
            SizedBox(
                width: 96,
                child: DropdownButtonFormField<String>(
                    initialValue: unit,
                    items: [
                      for (final u in ['μm', 'mm', 'nm'])
                        DropdownMenuItem(value: u, child: Text(u))
                    ],
                    onChanged: (v) => edit(() => unit = v!, calibration: true)))
          ]),
          const SizedBox(height: 10),
          TextField(
              controller: source,
              readOnly: busy,
              decoration: const InputDecoration(
                  labelText: '标尺来源和成像条件', hintText: '例如 图内标尺，明场，20×'),
              onChanged: (_) => edit(() {}, calibration: true)),
          const SizedBox(height: 8),
          Text(
              value == null
                  ? '在照片上选标尺两端，点击「设为标尺」。'
                  : '标尺 ${(bar.last - bar.first).distance.toStringAsFixed(2)} px　${value.toStringAsPrecision(5)} $unit/px',
              style: TextStyle(
                  color: colors.primary, fontWeight: FontWeight.w600)),
          CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              value: confirmed,
              title: const Text('已确认同一平面、等距像素且图像未拉伸'),
              onChanged: !ready ? null : (v) => edit(() => confirmed = v!)),
          const Divider(),
          Text('2　测量对象', style: Theme.of(context).textTheme.titleMedium),
          Wrap(spacing: 5, children: [
            for (final e in _names.entries)
              ChoiceChip(
                  selected: tool == e.key,
                  label: Text(e.value),
                  showCheckmark: false,
                  onSelected: !clean || e.key != 'scale' && bar.length != 2
                      ? null
                      : (_) => edit(() => tool = e.key))
          ]),
          Text(switch (tool) {
            'scale' => '取标尺两端，重新校准会更新全部测量。',
            'length' => '依次点选起点和终点。',
            'angle' => '按端点、顶点、端点的顺序选取三点。',
            _ => '沿轮廓依次选点。添加后自动闭合，不重复首点。'
          }),
          const SizedBox(height: 10),
          if (tool != 'scale')
            TextField(
                controller: label,
                readOnly: busy,
                onChanged: (_) => edit(() {}),
                decoration: InputDecoration(
                    labelText: editing == null
                        ? '对象名称（可选）'
                        : '正在编辑第 ${editing! + 1} 项')),
          if (points.isNotEmpty)
            Text(
                '已选 ${points.length} 点　末点 (${points.last.dx.toStringAsFixed(2)}, ${points.last.dy.toStringAsFixed(2)}) px'),
          Wrap(crossAxisAlignment: WrapCrossAlignment.center, children: [
            IconButton(
                tooltip: '撤回末点',
                onPressed: points.isEmpty
                    ? null
                    : () => edit(
                        () => points = points.sublist(0, points.length - 1)),
                icon: const Icon(Icons.undo)),
            TextButton(
                onPressed: clean ? null : () => edit(cancelDraft),
                child: const Text('取消选点')),
            FilledButton.tonal(
                onPressed: points.length < minimum ? null : applyDraft,
                child: Text(tool == 'scale'
                    ? '设为标尺'
                    : editing != null
                        ? '更新测量'
                        : '添加测量'))
          ]),
          for (final pair in objects.asMap().entries)
            ListTile(
                contentPadding: EdgeInsets.zero,
                dense: true,
                title: Text(
                    '${pair.key + 1}　${_names[pair.value["kind"]]}  ${pair.value["label"]}'),
                subtitle: data == null
                    ? null
                    : Text(
                        '${(data["rows"][pair.key]["数值"] as num).toStringAsPrecision(6)} ${data["rows"][pair.key]["单位"]}',
                        style: TextStyle(
                            color: colors.primary,
                            fontWeight: FontWeight.bold)),
                trailing: Row(mainAxisSize: MainAxisSize.min, children: [
                  IconButton(
                      tooltip: '编辑点位',
                      onPressed: !clean
                          ? null
                          : () => edit(() {
                                editing = pair.key;
                                tool = pair.value['kind'];
                                label.text = pair.value['label'];
                                points = decode(pair.value['points']);
                              }),
                      icon: const Icon(Icons.edit_outlined)),
                  IconButton(
                      tooltip: '移除测量',
                      onPressed: !clean
                          ? null
                          : () => edit(() => objects.removeAt(pair.key)),
                      icon: const Icon(Icons.delete_outline)),
                ])),
          if (data != null)
            for (final w in data['warnings'])
              Text(w, style: TextStyle(color: colors.onSurfaceVariant))
        ]);
  }

  bool get canCheck =>
      ready &&
      confirmed &&
      source.text.trim().isNotEmpty &&
      objects.isNotEmpty &&
      clean;

  @override
  Widget build(BuildContext context) {
    return Dialog(
        insetPadding: const EdgeInsets.all(14),
        child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 1320, maxHeight: 920),
            child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Wrap(
                          alignment: WrapAlignment.spaceBetween,
                          crossAxisAlignment: WrapCrossAlignment.center,
                          children: [
                            Text('显微照片测量 · 实验性',
                                style: Theme.of(context).textTheme.titleLarge),
                            Text(
                                '${native.width.toInt()} × ${native.height.toInt()} px　滚轮缩放，拖动平移，单击选点'),
                          ]),
                      const SizedBox(height: 12),
                      Expanded(
                          child: AbsorbPointer(
                              absorbing: busy,
                              child: LayoutBuilder(builder: (context, c) {
                                final wide = c.maxWidth >= 820;
                                return Flex(
                                    direction:
                                        wide ? Axis.horizontal : Axis.vertical,
                                    children: [
                                      Expanded(child: canvas(context)),
                                      const SizedBox(width: 14, height: 12),
                                      if (wide)
                                        SizedBox(
                                            width: 360,
                                            child: settings(context))
                                      else
                                        Expanded(child: settings(context))
                                    ]);
                              }))),
                      if (error != null)
                        Text(error!,
                            style: TextStyle(
                                color: Theme.of(context).colorScheme.error)),
                      if (busy) const LinearProgressIndicator(),
                      const Divider(),
                      Wrap(alignment: WrapAlignment.end, spacing: 8, children: [
                        TextButton(
                            onPressed: busy
                                ? null
                                : () {
                                    if (!ToolDraftScope.requestClose(context)) {
                                      Navigator.pop(context);
                                    }
                                  },
                            child: const Text('关闭')),
                        OutlinedButton(
                            onPressed:
                                busy || !canCheck ? null : () => submit(false),
                            child: const Text('计算并复核')),
                        FilledButton(
                            onPressed: busy || !canCheck || preview == null
                                ? null
                                : () => submit(true),
                            child: const Text('归档测量'))
                      ])
                    ]))));
  }
}

class _Overlay extends CustomPainter {
  _Overlay(this.scale, this.zoom, this.bar, this.objects, this.pending,
      this.tool, this.editing);
  final double scale, zoom;
  final List<Offset> bar, pending;
  final List<Map> objects;
  final String tool;
  final int? editing;

  @override
  void paint(Canvas canvas, Size size) {
    canvas.scale(1 / zoom);
    void show(List<Offset> points, String title, Color color, bool closed) {
      if (points.isEmpty) return;
      final ps = points.map((p) => p * (scale * zoom)).toList();
      final path = Path()..addPolygon(ps, closed);
      final pen = Paint()
        ..style = PaintingStyle.stroke
        ..strokeCap = StrokeCap.round;
      canvas.drawPath(
          path,
          pen
            ..strokeWidth = 4
            ..color = Colors.black87);
      canvas.drawPath(
          path,
          pen
            ..strokeWidth = 2
            ..color = color);
      for (final p in ps) {
        canvas.drawCircle(p, 3.8, Paint()..color = Colors.black);
        canvas.drawCircle(p, 2.4, Paint()..color = color);
      }
      final tp = TextPainter(
          text: TextSpan(
              text: title,
              style: TextStyle(
                  fontSize: 13,
                  color: color,
                  fontWeight: FontWeight.bold,
                  backgroundColor: Colors.black87)),
          textDirection: TextDirection.ltr)
        ..layout();
      tp.paint(
          canvas,
          ps.first +
              Offset(ps.first.dx > size.width * zoom / 2 ? -tp.width - 6 : 6,
                  ps.first.dy > size.height * zoom / 2 ? -tp.height - 4 : 4));
      tp.dispose();
    }

    show(bar, ' 标尺 ', Colors.white, false);
    for (final pair in objects.asMap().entries) {
      if (pair.key != editing)
        show(_MicroscopyState.decode(pair.value['points']), ' ${pair.key + 1} ',
            const Color(0xff65D9FF), pair.value['kind'] == 'area');
    }
    show(pending, ' ${_names[tool]} ', const Color(0xffffdf75),
        tool == 'area' && pending.length >= 3);
  }

  @override
  bool shouldRepaint(_Overlay old) => true;
}
