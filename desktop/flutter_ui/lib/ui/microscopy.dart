import 'dart:convert';
import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../theme.dart' show Dim;
import '../api.dart';
import 'tool_drafts.dart';

const microPath = '/api/desktop/gemology/microscopy';
const microOp = 'microscopy';
const _names = {'scale': '标尺', 'length': '长度', 'angle': '夹角', 'area': '面积'};

const _englishNames = {
  'scale': 'Scale',
  'length': 'Length',
  'angle': 'Angle',
  'area': 'Area'
};
String microWarning(Object? warning, bool english) {
  if (!english) return '$warning';
  return switch (warning) {
    '实验性平面测量。标尺和测量对象须共面、等比例。照片上的夹角和投影面积不能推断三维形态。' =>
      'Experimental planar measurements require a common plane and scale. Angles and projected areas do not establish 3D shape.',
    '标尺短于 30 像素，端点误差影响较大，建议选择更长的同倍率标尺。' =>
      'A scale shorter than 30 px is sensitive to endpoint error. Choose a longer scale at the same magnification.',
    _ => '$warning',
  };
}

class MicroscopyDialog extends StatefulWidget {
  const MicroscopyDialog(
      {super.key,
      required this.api,
      required this.project,
      required this.record,
      this.english = false,
      required this.source});
  final bool english;
  final Api api;
  final String project;
  final Map record, source;
  @override
  State<MicroscopyDialog> createState() => _MicroscopyState();
}

class _MicroscopyState extends State<MicroscopyDialog> {
  String t(String zh, String en) => widget.english ? en : zh;
  Map<String, String> get names => widget.english ? _englishNames : _names;
  late final Map previous =
      widget.record['operation'] == microOp ? widget.record['params'] : {};
  late final Map cal = previous['calibration'] ?? {};
  late final image = base64Decode(widget.source['image']);
  late final native = Size((widget.source['width'] as num).toDouble(),
      (widget.source['height'] as num).toDouble());
  late final length =
      TextEditingController(text: cal['length']?.toString() ?? '');
  late final source = TextEditingController(text: cal['source'] ?? '');
  late final magnification =
      TextEditingController(text: cal['magnification'] ?? '');
  late final direction = TextEditingController(text: cal['direction'] ?? '');
  String? recordedAt;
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
        data['photo_sha256'] != widget.source['photo_sha256'] ||
        (data.containsKey('project') && data['project'] != widget.project) ||
        (data.containsKey('asset') &&
            data['asset'] != widget.record['asset']) ||
        (data.containsKey('parent') && data['parent'] != widget.record['id']) ||
        (data.containsKey('width') && data['width'] != native.width) ||
        (data.containsKey('height') && data['height'] != native.height) ||
        (data['asset_sha256'] != null && data['asset_sha256'] != _assetHash))
      return;
    final mode = data['mode'], items = data['items'], index = data['editing'];
    final scale = data['bar'];
    if (mode is! String ||
        !_names.containsKey(mode) ||
        !const ['μm', 'mm', 'nm'].contains(data['unit']) ||
        data['length'] is! String ||
        data['source'] is! String ||
        data['label'] is! String ||
        (data['magnification'] != null && data['magnification'] is! String) ||
        (data['direction'] != null && data['direction'] is! String) ||
        (data['recorded_at'] != null &&
            (data['recorded_at'] is! String ||
                DateTime.tryParse(data['recorded_at'])?.isUtc != true)) ||
        data['confirmed'] is! bool ||
        scale is! List ||
        scale.length == 1 ||
        !_validPoints(scale, 'scale') ||
        !_validPoints(data['points'], mode) ||
        items is! List ||
        items.length > 64 ||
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
    magnification.text = data['magnification'] ?? '';
    direction.text = data['direction'] ?? '';
    recordedAt = data['recorded_at'];
    label.text = data['label'];
    unit = data['unit'];
    tool = mode;
    bar = decode(scale);
    objects = List<Map>.from(items);
    points = decode(data['points']);
    editing = index;
    // Only an explicitly confirmed scale from this exact observation can
    // survive an independent-window restore. Always recompute its readings.
    confirmed = ready &&
        data['confirmed'] == true &&
        recordedAt != null &&
        data['project'] == widget.project &&
        data['asset'] == widget.record['asset'] &&
        data['parent'] == widget.record['id'] &&
        data['width'] == native.width &&
        data['height'] == native.height;
  }

  String? get _assetHash =>
      widget.source['asset_sha256'] ?? previous['asset_sha256'];

  void _publish() {
    ToolDraftScope.read(context)?.onChanged({
      'tool': 'micro',
      'version': 1,
      'project': widget.project,
      'asset': widget.record['asset'],
      'parent': widget.record['id'],
      'width': native.width,
      'height': native.height,
      if (_assetHash != null) 'asset_sha256': _assetHash,
      'magnification': magnification.text,
      'direction': direction.text,
      'recorded_at': recordedAt,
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
    for (final controller in [
      length,
      source,
      magnification,
      direction,
      label
    ]) {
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
      if (calibration) {
        confirmed = false;
        recordedAt = null;
      }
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
          error = t('标尺至少需要两个原图像素。',
              'Place the scale endpoints at least two native pixels apart.');
          return;
        }
        bar = points;
        confirmed = false;
        recordedAt = null;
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
                'points': encode(bar),
                if (magnification.text.trim().isNotEmpty)
                  'magnification': magnification.text.trim(),
                if (direction.text.trim().isNotEmpty)
                  'direction': direction.text.trim(),
                'recorded_at': recordedAt,
              },
              if (_assetHash != null) 'asset_sha256': _assetHash,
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
                                                                editing,
                                                                names)))
                                              ]))))))),
                  Positioned(
                      right: 8,
                      top: 4,
                      child: Material(
                          color: colors.surface.withValues(alpha: .94),
                          borderRadius: BorderRadius.circular(10),
                          child: Row(mainAxisSize: MainAxisSize.min, children: [
                            IconButton(
                                tooltip: t('缩小', 'Zoom out'),
                                onPressed: () => zoom(.5, size),
                                icon: const Icon(Icons.remove)),
                            AnimatedBuilder(
                                animation: transform,
                                builder: (_, __) => Text(
                                    '${transform.value.getMaxScaleOnAxis().toStringAsFixed(1)}×')),
                            IconButton(
                                tooltip: t('放大', 'Zoom in'),
                                onPressed: () => zoom(2, size),
                                icon: const Icon(Icons.add)),
                            IconButton(
                                tooltip: t('适应窗口', 'Fit window'),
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
          Text(t('1　校准比例', '1  Calibration'),
              style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 10),
          Row(children: [
            Expanded(
                child: TextField(
                    controller: length,
                    readOnly: busy,
                    decoration:
                        InputDecoration(labelText: t('标尺实际长度', 'Scale length')),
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
              decoration: InputDecoration(
                  labelText:
                      t('标尺来源和成像条件', 'Scale source and imaging conditions'),
                  hintText: t(
                      '例如 图内标尺，明场，20×', 'Image scale bar, bright field, 20×')),
              onChanged: (_) => edit(() {}, calibration: true)),
          const SizedBox(height: 8),
          Row(children: [
            Expanded(
                child: TextField(
                    key: const Key('micro-pro-magnification'),
                    controller: magnification,
                    readOnly: busy,
                    maxLength: 80,
                    decoration: InputDecoration(
                        labelText: t('适用倍率', 'Magnification'),
                        counterText: '',
                        isDense: true),
                    onChanged: (_) => edit(() {}, calibration: true))),
            const SizedBox(width: 8),
            Expanded(
                child: TextField(
                    key: const Key('micro-pro-direction'),
                    controller: direction,
                    readOnly: busy,
                    maxLength: 80,
                    decoration: InputDecoration(
                        labelText: t('拍摄方向', 'Orientation'),
                        counterText: '',
                        isDense: true),
                    onChanged: (_) => edit(() {}, calibration: true))),
          ]),
          const SizedBox(height: 8),
          Text(
              value == null
                  ? t('在照片上选标尺两端，点击「设为标尺」。',
                      'Click both endpoints, then choose Set scale.')
                  : t('标尺 ${(bar.last - bar.first).distance.toStringAsFixed(2)} px　${value.toStringAsPrecision(5)} $unit/px',
                      'Scale ${(bar.last - bar.first).distance.toStringAsFixed(2)} px · ${value.toStringAsPrecision(5)} $unit/px'),
              style: TextStyle(
                  color: colors.primary, fontWeight: FontWeight.w600)),
          CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              value: confirmed,
              title: Text(t('已确认同一平面、等距像素且图像未拉伸',
                  'Same plane, square pixels and no distortion verified')),
              onChanged: !ready
                  ? null
                  : (v) => edit(() {
                        confirmed = v == true;
                        recordedAt = confirmed
                            ? DateTime.now().toUtc().toIso8601String()
                            : null;
                      })),
          if (confirmed && recordedAt != null)
            Text(
                t('已核对 · ', 'Verified · ') +
                    DateTime.parse(recordedAt!).toLocal().toString(),
                style: Theme.of(context).textTheme.bodySmall),
          const Divider(),
          Text(t('2　测量对象', '2  Measurements'),
              style: Theme.of(context).textTheme.titleMedium),
          Wrap(spacing: 5, children: [
            for (final e in names.entries)
              ChoiceChip(
                  selected: tool == e.key,
                  label: Text(e.value),
                  showCheckmark: false,
                  onSelected: !clean || e.key != 'scale' && bar.length != 2
                      ? null
                      : (_) => edit(() => tool = e.key))
          ]),
          Text(switch (tool) {
            'scale' => t('取标尺两端，重新校准会更新全部测量。',
                'Set both scale endpoints. Recalibrate to update all readings.'),
            'length' => t('依次点选起点和终点。', 'Choose the start and end points.'),
            'angle' => t('按端点、顶点、端点的顺序选取三点。',
                'Choose an endpoint, the vertex, then the other endpoint.'),
            _ => t('沿轮廓依次选点。添加后自动闭合，不重复首点。',
                'Trace the outline. It closes automatically. Skip the first point at the end.')
          }),
          const SizedBox(height: 10),
          if (tool != 'scale')
            TextField(
                controller: label,
                readOnly: busy,
                onChanged: (_) => edit(() {}),
                decoration: InputDecoration(
                    labelText: editing == null
                        ? t('对象名称（可选）', 'Object label (optional)')
                        : t('正在编辑第 ${editing! + 1} 项',
                            'Editing object ${editing! + 1}'))),
          if (points.isNotEmpty)
            Text(t(
                '已选 ${points.length} 点　末点 (${points.last.dx.toStringAsFixed(2)}, ${points.last.dy.toStringAsFixed(2)}) px',
                '${points.length} points · Last (${points.last.dx.toStringAsFixed(2)}, ${points.last.dy.toStringAsFixed(2)}) px')),
          Wrap(crossAxisAlignment: WrapCrossAlignment.center, children: [
            IconButton(
                tooltip: t('撤回末点', 'Undo point'),
                onPressed: points.isEmpty
                    ? null
                    : () => edit(
                        () => points = points.sublist(0, points.length - 1)),
                icon: const Icon(Icons.undo)),
            TextButton(
                onPressed: clean ? null : () => edit(cancelDraft),
                child: Text(t('取消选点', 'Cancel points'))),
            FilledButton.tonal(
                onPressed: points.length < minimum ? null : applyDraft,
                child: Text(tool == 'scale'
                    ? t('设为标尺', 'Set scale')
                    : editing != null
                        ? t('更新测量', 'Update measurement')
                        : t('添加测量', 'Add measurement')))
          ]),
          for (final pair in objects.asMap().entries)
            ListTile(
                contentPadding: EdgeInsets.zero,
                dense: true,
                title: Text(
                    '${pair.key + 1}　${names[pair.value["kind"]]}  ${pair.value["label"]}'),
                subtitle: data == null
                    ? null
                    : Text(
                        '${(data["rows"][pair.key]["数值"] as num).toStringAsPrecision(6)} ${data["rows"][pair.key]["单位"]}',
                        style: TextStyle(
                            color: colors.primary,
                            fontWeight: FontWeight.bold)),
                trailing: Row(mainAxisSize: MainAxisSize.min, children: [
                  IconButton(
                      tooltip: t('编辑点位', 'Edit points'),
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
                      tooltip: t('移除测量', 'Remove measurement'),
                      onPressed: !clean
                          ? null
                          : () => edit(() => objects.removeAt(pair.key)),
                      icon: const Icon(Icons.delete_outline)),
                ])),
          if (data != null)
            for (final w in data['warnings'])
              Text(microWarning(w, widget.english),
                  style: TextStyle(color: colors.onSurfaceVariant))
        ]);
  }

  bool get canCheck =>
      ready &&
      confirmed &&
      recordedAt != null &&
      (cal['magnification'] == null || magnification.text.trim().isNotEmpty) &&
      (cal['direction'] == null || direction.text.trim().isNotEmpty) &&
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
                            Text(t('显微照片测量 · 实验性', 'Microscopy · Experimental'),
                                style: Theme.of(context).textTheme.titleLarge),
                            Text(t(
                                '${native.width.toInt()} × ${native.height.toInt()} px　滚轮缩放，拖动平移，单击选点',
                                '${native.width.toInt()} × ${native.height.toInt()} px · Scroll to zoom, drag to pan, click to mark')),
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
                            child: Text(t('关闭', 'Close'))),
                        OutlinedButton(
                            onPressed:
                                busy || !canCheck ? null : () => submit(false),
                            child: Text(t('计算并复核', 'Calculate'))),
                        FilledButton(
                            onPressed: busy || !canCheck || preview == null
                                ? null
                                : () => submit(true),
                            child: Text(t('归档测量', 'Archive')))
                      ])
                    ]))));
  }
}

/// Geometry shared by the main canvas and the separate measurement window.
/// All offsets are in display pixels. Measurement data remain in source pixels.
class MicroAnnotations {
  MicroAnnotations(this.size);
  final Size size;
  final _marks = <(Offset, String, Color, Offset)>[];
  final _angles = <Offset>[];

  void add(Path path, List<Offset> points, String title, Color color,
      {required String kind}) {
    final angle = kind == 'angle';
    var vertex = angle && points.length >= 2 ? points[1] : points.first;
    var side = const Offset(1, -1);
    if (kind == 'length' && points.length == 2) {
      // Endpoints often also carry angle markers. Label the middle of the line.
      final delta = points.last - points.first;
      final middle = points.first + delta / 2;
      if (size.contains(middle)) vertex = middle;
      if (delta.dx * delta.dy < 0) side = const Offset(1, 1);
    }
    if (angle && points.length == 3) {
      final a = points.first - vertex;
      final b = points.last - vertex;
      final start = a.direction;
      final sweep = (b.direction - start + math.pi) % (2 * math.pi) - math.pi;
      final rank = _angles.where((v) => (v - vertex).distance < 3).length;
      _angles.add(vertex);
      final radius = math.min(15.0, .27 * math.min(a.distance, b.distance)) *
          (1 + .45 * math.min(rank, 3));
      if (radius > 1) {
        path.addArc(
            Rect.fromCircle(center: vertex, radius: radius), start, sweep);
      }
      // Put the label on the outside of the smaller angle.
      side = -Offset.fromDirection(start + sweep / 2);
    }
    if (title.isNotEmpty && size.contains(vertex)) {
      _marks.add((vertex, title, color, side));
    }
  }

  Rect _place(Offset point, Size label, Offset side, List<Rect> used) {
    final x = side.dx < 0 ? -1.0 : 1.0;
    final y = side.dy < 0 ? -1.0 : 1.0;
    final frame = (Offset.zero & size).deflate(4);
    final first = point + Offset(7, -label.height - 7);
    final fallback = Offset(
        first.dx
            .clamp(4.0, math.max(4.0, frame.right - label.width))
            .toDouble(),
        first.dy
            .clamp(4.0, math.max(4.0, frame.bottom - label.height))
            .toDouble());
    for (var row = 0; row <= used.length; row++) {
      for (final sx in [x, -x]) {
        for (final sy in [y, -y]) {
          final box = Rect.fromLTWH(
              point.dx + sx * 7 - (sx < 0 ? label.width : 0),
              point.dy +
                  sy * (7 + row * (label.height + 8)) -
                  (sy < 0 ? label.height : 0),
              label.width,
              label.height);
          if (frame.contains(box.topLeft) &&
              frame.contains(box.bottomRight) &&
              !used.any(box.inflate(7).overlaps)) {
            return box;
          }
        }
      }
    }
    return fallback & label;
  }

  // Paint labels after all outlines so later traces cannot obscure the text.
  void paint(Canvas canvas) {
    final used = <Rect>[];
    for (final (point, title, color, side) in _marks) {
      final label = TextPainter(
          textDirection: TextDirection.ltr,
          maxLines: 1,
          ellipsis: '…',
          text: TextSpan(
              text: title,
              style: TextStyle(
                  fontFamily: Dim.font,
                  fontFamilyFallback: Dim.fallback,
                  fontSize: 12,
                  color: color,
                  fontWeight: FontWeight.w600)));
      label.layout(maxWidth: math.max(10, math.min(190, size.width - 20)));
      final box = _place(point, label.size, side, used);
      used.add(box);
      canvas.drawRRect(
          RRect.fromRectAndRadius(box.inflate(3), const Radius.circular(3)),
          Paint()..color = const Color(0xd30c1525));
      label.paint(canvas, box.topLeft);
      label.dispose();
    }
  }
}

class _Overlay extends CustomPainter {
  _Overlay(this.scale, this.zoom, this.bar, this.objects, this.pending,
      this.tool, this.editing, this.names);
  final Map<String, String> names;
  final double scale, zoom;
  final List<Offset> bar, pending;
  final List<Map> objects;
  final String tool;
  final int? editing;

  @override
  void paint(Canvas canvas, Size size) {
    canvas.save();
    canvas.scale(1 / zoom);
    final annotations = MicroAnnotations(size * zoom);
    void show(List<Offset> points, String title, Color color, String kind) {
      if (points.isEmpty) return;
      final ps = points.map((p) => p * (scale * zoom)).toList();
      final path = Path()..addPolygon(ps, kind == 'area' && ps.length >= 3);
      annotations.add(path, ps, title, color, kind: kind);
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
    }

    show(bar, names['scale']!, Colors.white, 'scale');
    for (final pair in objects.asMap().entries) {
      if (pair.key != editing) {
        show(_MicroscopyState.decode(pair.value['points']), '${pair.key + 1}',
            const Color(0xff65D9FF), pair.value['kind'] as String);
      }
    }
    show(pending, names[tool]!, const Color(0xffffdf75), tool);
    annotations.paint(canvas);
    canvas.restore();
  }

  @override
  bool shouldRepaint(_Overlay old) => true;
}
