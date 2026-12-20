import 'dart:io' show Platform;
import 'dart:math' as math;
import 'crystal_window.dart';
import 'lattice.dart' show crystalIndices;
import 'package:flutter/material.dart';
import 'package:flutter/gestures.dart';

typedef OrbitRequest = Future<Map<String, dynamic>> Function(
    Map<String, dynamic>);

class CrystalSync extends StatefulWidget {
  const CrystalSync(
      {super.key,
      required this.data,
      this.reload,
      this.save,
      this.remoteCamera,
      this.onMotion,
      this.onClose,
      this.palette = 'accessible'});
  final Map data;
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
  late CrystalPose pose =
      CrystalPose.read(widget.remoteCamera ?? view['camera']);
  late final windows = CrystalWindows((failed) {
    if (!mounted) return;
    setState(() {
      if (failed) error = '独立窗口未能连接。可继续在此对照，或重试打开。';
    });
  }, (camera) {
    if (mounted) setState(() => pose = CrystalPose.read(camera));
  });
  bool get dark => Theme.of(context).brightness == Brightness.dark;

  @override
  void didUpdateWidget(CrystalSync oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.data != widget.data) {
      windows.dispose();
      data = widget.data;
      palette = widget.palette;
      pose = CrystalPose.read(widget.remoteCamera ?? view['camera']);
    } else if (widget.remoteCamera != null &&
        oldWidget.remoteCamera != widget.remoteCamera) {
      pose = CrystalPose.read(widget.remoteCamera);
    }
  }

  @override
  void dispose() {
    windows.dispose();
    super.dispose();
  }

  void move(CrystalPose next) {
    setState(() => pose = next);
    if (windows.active) windows.move(next.json);
    widget.onMotion?.call(next.json);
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
                opened ? (windows.ready(i) ? '关闭独立窗口' : '取消打开窗口') : '在独立窗口同步查看',
            onPressed: busy
                ? null
                : () {
                    error = '';
                    windows.toggle(i, data, pose.json, dark);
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
      if (mounted) Navigator.pop(context, (record, publish));
    } catch (e) {
      windows.frozen = null;
      if (mounted)
        setState(() {
          error = e.toString();
          busy = false;
        });
    }
  }

  Future<void> edit() async {
    windows.frozen = pose.json;
    try {
      await editCamera();
    } finally {
      windows.frozen = null;
    }
  }

  Future<void> editCamera() async {
    final request = await showDialog<Map<String, dynamic>>(
        context: context,
        builder: (_) => _CameraFields(
            pose: pose, direction: view['direction'], palette: palette));
    if (!mounted || request == null) return;
    setState(() {
      busy = true;
      error = '';
    });
    try {
      final result = await widget.reload!(request);
      if (!mounted) return;
      setState(() {
        data = result['data'];
        palette = request['palette'];
        pose = CrystalPose.read(view['camera']);
        if (windows.active) windows.reload(data, pose.json, dark);
      });
    } catch (e) {
      if (mounted) setState(() => error = e.toString());
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final panels = view['panels'] as List;
    final legend = view['legend'] as Map;
    final extent = radius(), span = baseSpan / pose.zoom;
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
                              '${panels.length == 1 ? "晶胞视角" : "同步视角"} · 起始 [${view["direction"]}]',
                              style: Theme.of(context).textTheme.titleMedium,
                              overflow: TextOverflow.ellipsis)),
                      if (widget.reload != null)
                        TextButton(
                            onPressed: busy ? null : edit,
                            child: const Text('晶向与角度')),
                      TextButton(
                          onPressed: busy
                              ? null
                              : widget.onClose ?? () => Navigator.pop(context),
                          child: const Text('关闭'))
                    ]),
                    if (busy) const LinearProgressIndicator(),
                    if (error.isNotEmpty)
                      Text(error,
                          style: TextStyle(color: cs.error),
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis),
                    SingleChildScrollView(
                        scrollDirection: Axis.horizontal,
                        child: Row(children: [
                          TextButton(
                              onPressed:
                                  busy ? null : () => move(const CrystalPose()),
                              child: const Text('复位')),
                          TextButton(
                              onPressed: busy
                                  ? null
                                  : () => move(pose.change(
                                      z: (baseSpan / (2.5 * extent))
                                          .clamp(.1, 4.0))),
                              child: const Text('适配全部')),
                          SizedBox(
                              width: compact ? 120 : 174,
                              child: Slider(
                                  min: .1,
                                  max: 4,
                                  value: pose.zoom,
                                  onChanged: busy
                                      ? null
                                      : (v) => move(pose.change(z: v)))),
                          Text(
                              '${pose.zoom.toStringAsFixed(2)}× · ${span.toStringAsPrecision(5)} Å    '),
                          if (extent > span / 2)
                            Text('晶胞有裁切    ',
                                style: TextStyle(color: cs.error)),
                          for (final entry in pose.json.entries.take(3))
                            Text('${const {
                              "yaw": "Y",
                              "pitch": "X",
                              "roll": "Z"
                            }[entry.key]} ${entry.value.toStringAsFixed(1)}°    ')
                        ])),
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
                                        onPanUpdate: busy
                                            ? null
                                            : (d) => move(pose.change(
                                                y: wrap(pose.yaw +
                                                    d.delta.dx * .55),
                                                p: wrap(pose.pitch +
                                                    d.delta.dy * .55))),
                                        child: RepaintBoundary(
                                            child: CustomPaint(
                                                size: Size.infinite,
                                                painter: _Orbit(
                                                    panels[i],
                                                    legend,
                                                    span,
                                                    pose,
                                                    cs.onSurface,
                                                    cs.surfaceContainerLow)))))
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
                              ? '只读窗口 · 拖动同步旋转 · 请在主视图保存'
                              : '拖动任一晶胞同步旋转 · 标记不代表占位率')
                        ])),
                    if (widget.save != null)
                      Wrap(alignment: WrapAlignment.end, spacing: 8, children: [
                        OutlinedButton(
                            onPressed: busy ? null : () => persist(false),
                            child: const Text('保存视角版本')),
                        FilledButton.icon(
                            onPressed: busy ? null : () => persist(true),
                            icon: const Icon(Icons.ios_share),
                            label: const Text('保存并出版'))
                      ]),
                  ]);
            })));
  }
}

class _CameraFields extends StatefulWidget {
  const _CameraFields(
      {required this.pose, required this.direction, required this.palette});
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
  @override
  Widget build(BuildContext context) => AlertDialog(
          title: const Text('晶向与角度'),
          content: SizedBox(
              width: 390,
              child: SingleChildScrollView(
                  child: Form(
                      key: form,
                      child: Column(
                          mainAxisSize: MainAxisSize.min,
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            const Text('从正晶向看向晶胞中心。先绕视图 Y 轴，再绕 X 轴，最后绕 Z 轴。'),
                            const SizedBox(height: 12),
                            TextFormField(
                                initialValue: direction,
                                autovalidateMode:
                                    AutovalidateMode.onUserInteraction,
                                decoration: const InputDecoration(
                                    labelText: '起始晶向 [u v w]',
                                    helperText: '例 001、1 -1 0，三个整数不能全为零'),
                                validator: (v) =>
                                    crystalIndices(v!, direction: true) == null
                                        ? '请输入三个有效指数。'
                                        : null,
                                onSaved: (v) => direction =
                                    RegExp(r'^[0-9]{3}$').hasMatch(v!.trim())
                                        ? v.trim()
                                        : crystalIndices(v, direction: true)!
                                            .join(' ')),
                            DropdownButton<String>(
                                value: palette,
                                items: [
                                  for (final e in const {
                                    'accessible': '色觉友好',
                                    'mono': '黑白符号',
                                    'element': '元素配色'
                                  }.entries)
                                    DropdownMenuItem(
                                        value: e.key, child: Text(e.value))
                                ],
                                onChanged: (v) => setState(() => palette = v!)),
                            for (final e in const {
                              'yaw': '绕 Y 轴 (°)',
                              'pitch': '绕 X 轴 (°)',
                              'roll': '绕 Z 轴 (°)',
                              'zoom': '缩放倍率'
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
                                              ? '范围 0.1–4'
                                              : '范围 −180° 至 180°';
                                        return null;
                                      },
                                      onSaved: (s) => values[e.key] =
                                          double.parse(
                                              s!.replaceAll('−', '-')))),
                          ])))),
          actions: [
            TextButton(
                onPressed: () => Navigator.pop(context),
                child: const Text('取消')),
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
                child: const Text('应用视角'))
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

class _Orbit extends CustomPainter {
  _Orbit(
      this.panel, this.legend, this.span, this.pose, this.ink, this.background);
  final Map panel, legend;
  final double span;
  final CrystalPose pose;
  final Color ink, background;
  @override
  void paint(Canvas canvas, Size size) {
    final side = size.shortestSide;
    if (side < 1) return;
    final rect = Rect.fromCenter(
        center: size.center(Offset.zero), width: side, height: side);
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
    final styles = {
      for (final e in legend.entries)
        e.key: (_color(e.value[0]), e.value[1], _symbol(e.value[1], radius))
    };
    final atoms = [for (final p in panel['atoms']) (project(p), styles[p[3]]!)]
      ..sort((a, b) => a.$1.$2.compareTo(b.$1.$2));
    final edge = Paint()
      ..color = ink
      ..style = PaintingStyle.stroke
      ..strokeWidth = .65;
    for (final atom in atoms) {
      // Reuse one path per element and preserve the back-to-front draw order.
      final point = atom.$1.$1;
      paint.color = atom.$2.$1;
      switch (atom.$2.$2) {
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
          canvas.drawPath(atom.$2.$3, paint);
          canvas.drawPath(atom.$2.$3, edge);
          canvas.restore();
      }
    }
    final step =
        math.pow(10, (math.log(span / 4) / math.ln10).floor()).toDouble();
    final bar = [1, 2, 5]
        .map((n) => step * n)
        .lastWhere((v) => v <= span / 4, orElse: () => step);
    final start =
        rect.bottomLeft + Offset(.04 * side, -math.max(12.0, .04 * side));
    final end = start + Offset(bar * scale, 0);
    canvas.drawLine(
        start,
        end,
        paint
          ..color = ink
          ..strokeWidth = 2);
    final title = TextPainter(
        text: TextSpan(
            text: '${double.parse(bar.toStringAsPrecision(5))} Å',
            style: TextStyle(
                fontSize: 12, color: ink, backgroundColor: background)),
        textDirection: TextDirection.ltr)
      ..layout();
    title.paint(canvas, end + Offset(5, -title.height / 2));
    title.dispose();
  }

  @override
  bool shouldRepaint(_Orbit old) =>
      old.panel != panel ||
      old.pose != pose ||
      old.span != span ||
      old.ink != ink ||
      old.background != background ||
      old.legend != legend;
}
