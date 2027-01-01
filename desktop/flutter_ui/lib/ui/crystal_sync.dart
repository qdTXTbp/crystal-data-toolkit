import 'dart:io' show Platform;
import 'dart:math' as math;
import 'crystal_window.dart';
import 'drag_guard.dart';
import 'lattice.dart' show crystalIndices;
import 'package:flutter/material.dart';
import '../theme.dart' show Dim;
import 'package:flutter/gestures.dart';
import 'package:flutter/rendering.dart' show RenderRepaintBoundary;

typedef OrbitRequest = Future<Map<String, dynamic>> Function(
    Map<String, dynamic>);

class CrystalSync extends StatefulWidget {
  const CrystalSync(
      {super.key,
      required this.data,
      this.english = false,
      this.reload,
      this.save,
      this.remoteCamera,
      this.onMotion,
      this.onClose,
      this.palette = 'accessible'});
  final Map data;
  final bool english;
  final Map? remoteCamera;
  final ValueChanged<Map>? onMotion;
  final VoidCallback? onClose;
  final String palette;
  final OrbitRequest? reload, save;
  @override
  State<CrystalSync> createState() => _CrystalSyncState();
}

class CrystalPose {
  const CrystalPose(
      {this.yaw = 0, this.pitch = 0, this.roll = 0, this.zoom = 1});
  factory CrystalPose.read(Map? m) => CrystalPose(
      yaw: (m?['yaw'] ?? 0).toDouble(),
      pitch: (m?['pitch'] ?? 0).toDouble(),
      roll: (m?['roll'] ?? 0).toDouble(),
      zoom: (m?['zoom'] ?? 1).toDouble());
  final double yaw, pitch, roll, zoom;
  Map<String, double> get json =>
      {'yaw': yaw, 'pitch': pitch, 'roll': roll, 'zoom': zoom};
  CrystalPose change({double? y, double? p, double? r, double? z}) =>
      CrystalPose(
          yaw: y ?? yaw, pitch: p ?? pitch, roll: r ?? roll, zoom: z ?? zoom);
  (double, double, double) Function(List) transform() {
    final a = math.cos(yaw * math.pi / 180),
        b = math.sin(yaw * math.pi / 180),
        c = math.cos(pitch * math.pi / 180),
        d = math.sin(pitch * math.pi / 180),
        e = math.cos(roll * math.pi / 180),
        f = math.sin(roll * math.pi / 180);
    return (List v) {
      final double x = v[0] * a + v[2] * b,
          z = v[2] * a - v[0] * b,
          y = v[1] * c - z * d;
      return (x * e - y * f, x * f + y * e, z * c + v[1] * d);
    };
  }
}

class _CrystalSyncState extends State<CrystalSync> {
  late Map data = widget.data;
  Map get view => data['projection'];
  // Route layout, labels, panel headers and legends stay stable during a
  // drag. Each panel and the numeric controls listen to the same pose.
  late final _motion =
      ValueNotifier(CrystalPose.read(widget.remoteCamera ?? view['camera']));
  CrystalPose get pose => _motion.value;
  late final _zoom = ValueNotifier<double>(pose.zoom);
  final _bar = _ScaleBar();
  final _drag = DragGuard();
  int? _movingPanel;
  int _revision = 0;
  set pose(CrystalPose next) {
    _motion.value = next;
    _zoom.value = next.zoom;
  }

  late final windows = CrystalWindows((failed) {
    if (!mounted) return;
    setState(() {
      if (failed) error = tr('独立窗口未能连接。可继续在此对照，或重试打开。',
          'Window unavailable. Continue here or try opening it again.');
    });
  }, (camera) {
    if (mounted) {
      _drag.end();
      pose = CrystalPose.read(camera);
    }
  });
  bool get english => widget.english;
  String tr(String zh, String en) => english ? en : zh;
  bool get dark => Theme.of(context).brightness == Brightness.dark;

  @override
  void didUpdateWidget(CrystalSync oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.data != widget.data) {
      _revision++;
      _drag.end();
      windows.dispose();
      windows.frozen = null;
      busy = false;
      error = '';
      data = widget.data;
      palette = widget.palette;
      pose = CrystalPose.read(widget.remoteCamera ?? view['camera']);
    } else if (widget.remoteCamera != null &&
        oldWidget.remoteCamera != widget.remoteCamera) {
      _drag.end();
      pose = CrystalPose.read(widget.remoteCamera);
    }
  }

  @override
  void dispose() {
    _drag.end();
    windows.dispose();
    _zoom.dispose();
    _motion.dispose();
    _bar.dispose();
    super.dispose();
  }

  void move(CrystalPose next) {
    pose = next;
    if (windows.active) windows.move(next.json);
    widget.onMotion?.call(next.json);
  }

  void _beginRotation(int panel) {
    if (busy || _drag.active) return;
    final previous = pose;
    _movingPanel = panel;
    _drag.begin(context, () {
      if (mounted) move(previous);
    });
  }

  void _rotate(int panel, Offset delta) {
    if (!_drag.active || panel != _movingPanel || busy) return;
    move(pose.change(
        y: wrap(pose.yaw + delta.dx * .55),
        p: wrap(pose.pitch + delta.dy * .55)));
  }

  Widget header(int i) {
    final opened = windows.contains(i);
    final child = widget.onMotion != null;
    return Row(children: [
      Expanded(
          child: Text(
              '${child ? "" : "${i + 1} · "}${data["rows"][i]["样品"]} · ${data["rows"][i]["文件"]}',
              maxLines: 1,
              textAlign: TextAlign.center,
              overflow: TextOverflow.ellipsis)),
      if (!child && Platform.isWindows)
        IconButton(
            key: ValueKey('window-$i'),
            visualDensity: VisualDensity.compact,
            iconSize: 18,
            tooltip:
                opened ? (windows.ready(i) ? tr('关闭独立窗口', 'Close separate window')
                    : tr('取消打开窗口', 'Cancel opening'))
                    : tr('在独立窗口同步查看', 'Open in a synchronized window'),
            onPressed: busy
                ? null
                : () {
                    error = '';
                    windows.toggle(i, data, pose.json, dark, english: english);
                  },
            icon: Icon(!opened
                ? Icons.open_in_new
                : windows.ready(i)
                    ? Icons.close_fullscreen
                    : Icons.hourglass_top))
    ]);
  }

  late String palette = widget.palette;
  String error = '';
  bool busy = false;
  double get baseSpan => view['span'] * CrystalPose.read(view['camera']).zoom;
  double wrap(double x) => (x + 180) % 360 - 180;
  double radius() {
    final transform = pose.transform();
    double extent = 0;
    for (final panel in view['panels']) {
      for (final v in panel['corners']) {
        final xy = transform(v);
        extent = math.max(extent, math.max(xy.$1.abs(), xy.$2.abs()));
      }
    }
    return extent;
  }

  Future<void> persist(bool publish) async {
    if (busy || _drag.active) return;
    final revision = _revision;
    windows.frozen = pose.json;
    setState(() {
      busy = true;
      error = '';
    });
    try {
      final record = await widget.save!({
        'direction': view['direction'],
        'palette': palette,
        'camera': pose.json
      });
      if (mounted && revision == _revision) {
        Navigator.pop(context, (record, publish));
      }
    } catch (e) {
      if (!mounted || revision != _revision) return;
      windows.frozen = null;
      setState(() {
        error = e.toString();
        busy = false;
      });
    }
  }

  Future<void> edit() async {
    if (busy || _drag.active) return;
    final revision = _revision;
    windows.frozen = pose.json;
    try {
      await editCamera();
    } finally {
      if (revision == _revision) windows.frozen = null;
    }
  }

  Future<void> editCamera() async {
    final revision = _revision;
    final request = await showDialog<Map<String, dynamic>>(
        context: context,
        builder: (_) => _CameraFields(
            pose: pose, direction: view['direction'], palette: palette, english: english));
    if (!mounted || revision != _revision || request == null) return;
    setState(() {
      busy = true;
      error = '';
    });
    try {
      final result = await widget.reload!(request);
      if (!mounted || revision != _revision) return;
      setState(() {
        data = result['data'];
        palette = request['palette'];
        pose = CrystalPose.read(view['camera']);
        if (windows.active) windows.reload(data, pose.json, dark, english: english);
      });
    } catch (e) {
      if (mounted && revision == _revision) setState(() => error = e.toString());
    } finally {
      if (mounted && revision == _revision) setState(() => busy = false);
    }
  }

  // A rotation only changes the angle readout and clipping warning.
  // Keep the scroll position, button and slider widgets stable during a drag.
  Widget _controls(bool compact, ColorScheme cs) => RepaintBoundary(
      child: SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: Row(children: [
            TextButton(
                onPressed: busy ? null : () => move(const CrystalPose()),
                child: Text(tr('复位', 'Reset'))),
            TextButton(
                onPressed: busy
                    ? null
                    : () => move(pose.change(
                        z: (baseSpan / (2.5 * radius())).clamp(.1, 4.0))),
                child: Text(tr('适配全部', 'Fit all'))),
            ValueListenableBuilder<double>(
                valueListenable: _zoom,
                builder: (context, zoom, _) =>
                    Row(mainAxisSize: MainAxisSize.min, children: [
                      SizedBox(
                          width: compact ? 120 : 174,
                          child: Slider(
                              min: .1,
                              max: 4,
                              value: zoom,
                              onChanged: busy
                                  ? null
                                  : (v) => move(pose.change(z: v)))),
                      Text(
                          '${zoom.toStringAsFixed(2)}× · ${(baseSpan / zoom).toStringAsPrecision(5)} Å    ')
                    ])),
            RepaintBoundary(
                child: ValueListenableBuilder<CrystalPose>(
                    valueListenable: _motion,
                    builder: (context, current, _) =>
                        Row(mainAxisSize: MainAxisSize.min, children: [
                          if (radius() > baseSpan / current.zoom / 2)
                            Text(tr('晶胞有裁切    ', 'Unit cell cropped    '),
                                style: TextStyle(color: cs.error)),
                          for (final entry in current.json.entries.take(3))
                            Text('${const {
                              "yaw": "Y",
                              "pitch": "X",
                              "roll": "Z"
                            }[entry.key]} ${entry.value.toStringAsFixed(1)}°    ')
                        ])))
          ])));

  Widget _canvas(Map panel, Map legend, ColorScheme cs) {
    final styles = {
      for (final e in legend.entries)
        e.key: _MarkerStyle(_color(e.value[0]), e.value[1])
    };
    final sites = [for (final p in panel['atoms']) (p as List, styles[p[3]]!)];
    return Listener(
      onPointerCancel: (_) => _drag.cancel(),
      onPointerSignal: (event) {
        if (busy || _drag.active || event is! PointerScrollEvent ||
            event.scrollDelta.dy == 0 || !event.scrollDelta.dy.isFinite) return;
        GestureBinding.instance.pointerSignalResolver.register(event, (_) {
          if (!mounted || busy) return;
          final factor = event.scrollDelta.dy < 0 ? 1.12 : 1 / 1.12;
          move(pose.change(z: (pose.zoom * factor).clamp(.1, 4.0)));
        });
      },
      child: _OrbitBoundary(
        child: ValueListenableBuilder<CrystalPose>(
            valueListenable: _motion,
            builder: (context, frame, _) => CustomPaint(
                size: Size.infinite,
                painter: _Orbit(panel, sites, baseSpan / frame.zoom, frame,
                    cs.onSurface, cs.surfaceContainerLow, _bar,
                    view['depth_order'] == 'panel-index')))));
  }

  @override
  Widget build(BuildContext context) {
    final panels = view['panels'] as List;
    final legend = view['legend'] as Map;
    final cs = Theme.of(context).colorScheme;
    return Dialog(
        insetPadding: const EdgeInsets.all(16),
        child: Padding(
            padding: const EdgeInsets.all(12),
            child: LayoutBuilder(builder: (context, box) {
              final compact = box.maxWidth < 740 || box.maxHeight < 550;
              return Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Row(children: [
                      Icon(Icons.view_in_ar_outlined, color: cs.primary),
                      const SizedBox(width: 8),
                      Expanded(
                          child: Text(
                              '${panels.length == 1 ? tr("晶胞视角", "Unit cell") : tr("同步视角", "Linked views")} · ${tr("起始", "From")} [${view["direction"]}]',
                              style: Theme.of(context).textTheme.titleMedium,
                              overflow: TextOverflow.ellipsis)),
                      if (widget.reload != null)
                        TextButton(
                            onPressed: busy ? null : edit,
                            child: Text(tr('晶向与角度', 'Direction and angles'))),
                      TextButton(
                          onPressed: busy
                              ? null
                              : widget.onClose ?? () => Navigator.pop(context),
                          child: Text(tr('关闭', 'Close')))
                    ]),
                    if (busy) const LinearProgressIndicator(),
                    if (error.isNotEmpty)
                      Text(error,
                          style: TextStyle(color: cs.error),
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis),
                    _controls(compact, cs),
                    Expanded(child: LayoutBuilder(builder: (context, area) {
                      final columns = panels.length == 1 || area.maxWidth < 450
                          ? 1
                          : panels.length > 4 && area.maxWidth > 850
                              ? 3
                              : 2;
                      final height = math.max(
                          174.0,
                          (area.maxHeight - 1) /
                              (panels.length / columns).ceil());
                      return GridView.builder(
                          gridDelegate:
                              SliverGridDelegateWithFixedCrossAxisCount(
                                  crossAxisCount: columns,
                                  mainAxisExtent: height),
                          itemCount: panels.length,
                          itemBuilder: (_, i) => Container(
                              margin: const EdgeInsets.all(3),
                              decoration: BoxDecoration(
                                  borderRadius: BorderRadius.circular(10),
                                  border: Border.all(color: cs.outlineVariant)),
                              child: Column(children: [
                                header(i),
                                Expanded(
                                    child: GestureDetector(
                                        key: ValueKey('orbit-$i'),
                                        behavior: HitTestBehavior.opaque,
                                        dragStartBehavior:
                                            DragStartBehavior.down,
                                        onPanStart: busy ? null : (_) => _beginRotation(i),
                                        onPanUpdate: busy ? null : (d) => _rotate(i, d.delta),
                                        onPanCancel: () {
                                          if (_movingPanel == i) _drag.cancel();
                                        },
                                        onPanEnd: (_) {
                                          if (_movingPanel == i) _drag.end();
                                        },
                                        child: _canvas(panels[i], legend, cs)))
                              ])));
                    })),
                    SingleChildScrollView(
                        scrollDirection: Axis.horizontal,
                        child: Row(children: [
                          for (final e in legend.entries) ...[
                            CustomPaint(
                                size: const Size.square(22),
                                painter: _KeyMarker(e.value, cs.onSurface)),
                            Text('${e.key}   ')
                          ],
                          Text(widget.onMotion != null
                              ? tr('只读窗口 · 拖动旋转，滚轮缩放 · 请在主视图保存',
                                  'Linked view · Drag to rotate, scroll to zoom · Save in the main view')
                              : tr('拖动同步旋转，滚轮缩放 · 标记不代表占位率',
                                  'Drag to rotate all views, scroll to zoom · Markers do not show occupancy'))
                        ])),
                    if (widget.save != null)
                      Wrap(alignment: WrapAlignment.end, spacing: 8, children: [
                        OutlinedButton(
                            onPressed: busy ? null : () => persist(false),
                            child: Text(tr('保存视角版本', 'Save view version'))),
                        FilledButton.icon(
                            onPressed: busy ? null : () => persist(true),
                            icon: const Icon(Icons.ios_share),
                            label: Text(tr('保存并出版', 'Save and publish')))
                      ]),
                  ]);
            })));
  }
}

class _CameraFields extends StatefulWidget {
  const _CameraFields(
      {required this.pose, required this.direction, required this.palette, required this.english});
  final bool english;
  final CrystalPose pose;
  final String direction, palette;
  @override
  State<_CameraFields> createState() => _CameraFieldsState();
}

class _CameraFieldsState extends State<_CameraFields> {
  final form = GlobalKey<FormState>();
  late String palette = widget.palette;
  late String direction = widget.direction;
  late final values = widget.pose.json;
  String tr(String zh, String en) => widget.english ? en : zh;
  @override
  Widget build(BuildContext context) => AlertDialog(
          title: Text(tr('晶向与角度', 'Direction and angles')),
          content: SizedBox(
              width: 390,
              child: SingleChildScrollView(
                  child: Form(
                      key: form,
                      child: Column(
                          mainAxisSize: MainAxisSize.min,
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            Text(tr('从正晶向看向晶胞中心。先绕视图 Y 轴，再绕 X 轴，最后绕 Z 轴。',
                                'Look from +[u v w] toward the cell centre. Rotate about view Y, then X, then Z.')),
                            const SizedBox(height: 12),
                            TextFormField(
                                initialValue: direction,
                                autovalidateMode:
                                    AutovalidateMode.onUserInteraction,
                                decoration: InputDecoration(
                                    labelText: tr('起始晶向 [u v w]', 'Initial direction [u v w]'),
                                    helperText: tr('例 001、1 -1 0，三个整数不能全为零',
                                        'e.g. 001 or 1 -1 0. Three integers, at least one non-zero.'),
                                    helperMaxLines: 2),
                                validator: (v) =>
                                    crystalIndices(v!, direction: true) == null
                                        ? tr('请输入三个有效指数。', 'Enter three valid indices.')
                                        : null,
                                onSaved: (v) => direction =
                                    RegExp(r'^[0-9]{3}$').hasMatch(v!.trim())
                                        ? v.trim()
                                        : crystalIndices(v, direction: true)!
                                            .join(' ')),
                            DropdownButton<String>(
                                value: palette,
                                items: [
                                  for (final e in {
                                    'accessible': tr('色觉友好', 'Colour-blind friendly'),
                                    'mono': tr('黑白符号', 'Monochrome symbols'),
                                    'element': tr('元素配色', 'Element colours')
                                  }.entries)
                                    DropdownMenuItem(
                                        value: e.key, child: Text(e.value))
                                ],
                                onChanged: (v) => setState(() => palette = v!)),
                            for (final e in {
                              'yaw': tr('绕 Y 轴 (°)', 'About Y (°)'),
                              'pitch': tr('绕 X 轴 (°)', 'About X (°)'),
                              'roll': tr('绕 Z 轴 (°)', 'About Z (°)'),
                              'zoom': tr('缩放倍率', 'Zoom factor')
                            }.entries)
                              Padding(
                                  padding: const EdgeInsets.only(top: 10),
                                  child: TextFormField(
                                      initialValue: values[e.key].toString(),
                                      autovalidateMode:
                                          AutovalidateMode.onUserInteraction,
                                      decoration:
                                          InputDecoration(labelText: e.value),
                                      validator: (s) {
                                        final v = double.tryParse(
                                            s!.replaceAll('−', '-'));
                                        final z = e.key == 'zoom';
                                        if (v == null ||
                                            !v.isFinite ||
                                            v < (z ? .1 : -180) ||
                                            v > (z ? 4 : 180))
                                          return z
                                              ? tr('范围 0.1–4', 'Range 0.1–4')
                                              : tr('范围 −180° 至 180°', 'Range −180° to 180°');
                                        return null;
                                      },
                                      onSaved: (s) => values[e.key] =
                                          double.parse(
                                              s!.replaceAll('−', '-')))),
                          ])))),
          actions: [
            TextButton(
                onPressed: () => Navigator.pop(context),
                child: Text(tr('取消', 'Cancel'))),
            FilledButton(
                onPressed: () {
                  final invalid = form.currentState!.validateGranularly();
                  if (invalid.isNotEmpty) {
                    final field = invalid.first;
                    WidgetsBinding.instance.addPostFrameCallback((_) {
                      if (!field.mounted) return;
                      Scrollable.ensureVisible(field.context, alignment: .15);
                    });
                    return;
                  }
                  form.currentState!.save();
                  Navigator.pop(context, {
                    'direction': direction,
                    'palette': palette,
                    'camera': values
                  });
                },
                child: Text(tr('应用视角', 'Apply view')))
          ]);
}

Color _color(String hex) =>
    Color(0xff000000 | int.parse(hex.substring(1), radix: 16));

Path _symbol(String marker, double r) {
  if (marker == 'o')
    return Path()..addOval(Rect.fromCircle(center: Offset.zero, radius: r));
  if (marker == 's')
    return Path()
      ..addRect(Rect.fromCenter(
          center: Offset.zero, width: r * 1.8, height: r * 1.8));
  final n = const {
        '^': 3,
        'v': 3,
        '<': 3,
        '>': 3,
        'D': 4,
        'p': 5,
        'h': 6,
        'P': 12,
        'X': 12,
        '*': 10
      }[marker] ??
      4;
  final angle = math.pi *
      (const {'v': 1.0, '<': -.5, '>': .5, 'P': .25, 'X': .5}[marker] ?? 0.0);
  final vertices = <Offset>[];
  for (int i = 0; i < n; i++) {
    final a = angle + i * 2 * math.pi / n;
    final radius = r *
        (n == 10 && i.isOdd
            ? .45
            : n == 12 && i % 3 == 0
                ? .5
                : 1.0);
    vertices.add(Offset(math.sin(a) * radius, -math.cos(a) * radius));
  }
  return Path()..addPolygon(vertices, true);
}

class _KeyMarker extends CustomPainter {
  _KeyMarker(this.style, this.ink);
  final List style;
  final Color ink;
  @override
  void paint(Canvas canvas, Size size) {
    final path = _symbol(style[1], 7).shift(size.center(Offset.zero));
    canvas.drawPath(path, Paint()..color = _color(style[0]));
    canvas.drawPath(
        path,
        Paint()
          ..color = ink
          ..style = PaintingStyle.stroke
          ..strokeWidth = .7);
  }

  @override
  bool shouldRepaint(_KeyMarker old) => old.style != style || old.ink != ink;
}

Rect _square(Size size) => Rect.fromCenter(
    center: size.center(Offset.zero),
    width: size.shortestSide,
    height: size.shortestSide);

// A full-width gesture surface can be much wider than the projection. Keep
// the original layout, coordinate origin and hit targets. Only the estimated
// paint area changes, with a logical pixel of slack for antialiased edges.
class _OrbitBoundary extends RepaintBoundary {
  const _OrbitBoundary({required super.child});
  @override
  RenderRepaintBoundary createRenderObject(BuildContext context) =>
      _OrbitLayer();
}

class _OrbitLayer extends RenderRepaintBoundary {
  @override
  Rect get paintBounds =>
      _square(size).inflate(1).intersect(Offset.zero & size);
}

class _MarkerStyle {
  _MarkerStyle(this.color, this.marker);
  final Color color;
  final String marker;
  double? _radius;
  late Path _path;
  Path path(double radius) {
    if (_radius != radius) {
      _path = _symbol(marker, radius);
      _radius = radius;
    }
    return _path;
  }
}

// All synchronized views share the same physical span. Text geometry depends
// on that span and the theme, but its placement still uses each panel's size.
class _ScaleBar {
  (double, Color, Color)? _key;
  TextPainter? _title;
  late double _bar;

  void dispose() {
    _title?.dispose();
    _title = null;
  }

  void paint(Canvas canvas, Rect rect, double side, double span, Color ink,
      Color background) {
    final key = (span, ink, background);
    if (_title == null || _key != key) {
      dispose();
      final step =
          math.pow(10, (math.log(span / 4) / math.ln10).floor()).toDouble();
      _bar = [1, 2, 5]
          .map((n) => step * n)
          .lastWhere((v) => v <= span / 4, orElse: () => step);
      _title = TextPainter(
          text: TextSpan(
              text: '${double.parse(_bar.toStringAsPrecision(5))} Å',
              style: TextStyle(fontFamily: Dim.font, fontFamilyFallback: Dim.fallback,
                  fontSize: 12, color: ink, backgroundColor: background)),
          textDirection: TextDirection.ltr)
        ..layout();
      _key = key;
    }
    final title = _title!;
    final start =
        rect.bottomLeft + Offset(.04 * side, -math.max(12.0, .04 * side));
    final end = start + Offset(_bar * (side / span), 0);
    canvas.drawLine(
        start,
        end,
        Paint()
          ..color = ink
          ..strokeWidth = 2);
    title.paint(canvas, end + Offset(5, -title.height / 2));
  }
}

class _Orbit extends CustomPainter {
  _Orbit(this.panel, this.sites, this.span, this.pose, this.ink,
      this.background, this.bar, this.stableDepth);
  final bool stableDepth;
  final Map panel;
  final List<(List, _MarkerStyle)> sites;
  final _ScaleBar bar;
  final double span;
  final CrystalPose pose;
  final Color ink, background;
  @override
  void paint(Canvas canvas, Size size) {
    final side = size.shortestSide;
    if (side < 1) return;
    final rect = _square(size);
    canvas.clipRect(rect);
    final scale = side / span;
    final rotate = pose.transform();
    (Offset, double) project(List v) {
      final p = rotate(v);
      return (rect.center + Offset(p.$1 * scale, -p.$2 * scale), p.$3);
    }

    final paint = Paint()..color = background;
    canvas.drawRect(rect, paint);
    paint.color = ink.withValues(alpha: .6);
    final pts = [for (final p in panel['corners']) project(p).$1];
    for (int i = 0; i < pts.length; i++) {
      for (final bit in [1, 2, 4]) {
        if ((i & bit) == 0) canvas.drawLine(pts[i], pts[i | bit], paint);
      }
    }
    final radius = (scale * .14).clamp(2.0, 10.0);
    // The archived 5.2.2 renderer sorted by depth alone. New panel revisions
    // match the Python publication renderer's stable depth ties. Cull only
    // after sorting, including marker, stroke and antialiasing fringe.
    final visible = rect.inflate(radius + 4);
    final atoms = [for (final (i, site) in sites.indexed) (project(site.$1), site.$2, i)]
      ..sort((a, b) {
        final order = a.$1.$2.compareTo(b.$1.$2);
        return order != 0 || !stableDepth ? order : a.$3.compareTo(b.$3);
      });
    final edge = Paint()
      ..color = ink
      ..style = PaintingStyle.stroke
      ..strokeWidth = .65;
    for (final atom in atoms) {
      // Reuse one path per element and preserve the back-to-front draw order.
      final point = atom.$1.$1;
      if (!visible.contains(point)) continue;
      paint.color = atom.$2.color;
      switch (atom.$2.marker) {
        case 'o':
          canvas.drawCircle(point, radius, paint);
          canvas.drawCircle(point, radius, edge);
        case 's':
          final box = Rect.fromCenter(
              center: point, width: radius * 1.8, height: radius * 1.8);
          canvas.drawRect(box, paint);
          canvas.drawRect(box, edge);
        default:
          canvas.save();
          canvas.translate(point.dx, point.dy);
          final path = atom.$2.path(radius);
          canvas.drawPath(path, paint);
          canvas.drawPath(path, edge);
          canvas.restore();
      }
    }
    bar.paint(canvas, rect, side, span, ink, background);
  }

  @override
  bool shouldRepaint(_Orbit old) =>
      old.panel != panel ||
      old.stableDepth != stableDepth ||
      old.pose != pose ||
      old.span != span ||
      old.ink != ink ||
      old.background != background ||
      old.sites != sites;
}
