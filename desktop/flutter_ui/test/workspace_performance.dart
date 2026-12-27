// Release integration test only. Never part of the shipping entry point.
import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:ui' as ui;

import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/main.dart' as app;
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/large_spectrum.dart';
import 'package:crystal_ui/ui/projects.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';

import 'windows_performance.dart' as perf;
import 'workspace_rotation.dart';

String phase = 'launch';

class _Client extends Api {
  _Client(super.base, {required super.token});
  String? selection, source, project;
  int? start;
  final elapsed = Stopwatch();
  final calls = perf.SpectrumCalls();
  final markers = <String, double>{};
  Map? preview, reading;
  @override
  Future<dynamic> getJson(String path) async {
    if (path.startsWith('/api/pick')) {
      if (!const {'/api/pick', '/api/pick?kind=spectroscopy'}.contains(path) ||
          selection == null) {
        throw StateError('picker');
      }
      final file = selection!;
      selection = null;
      return <String, dynamic>{
        'paths': [file]
      };
    }
    final v = await super.getJson(path);
    if (path == '/api/desktop/project?id=$project' && source != null) {
      if (v['assets'].single['id'] != source) throw StateError('asset');
      markers.putIfAbsent(
          'overview_ms', () => elapsed.elapsedMicroseconds / 1000);
    }
    return v;
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> payload) async {
    final check =
        path == '/api/desktop/project/check' && payload['kind'] == 'raman';
    if (check) {
      if (start != null) throw StateError('repeated check');
      elapsed
        ..reset()
        ..start();
      start = DateTime.now().microsecondsSinceEpoch;
    }
    final response = await super.postJson(path, payload);
    final done = calls.completed(path, payload, response);
    if (done == null) return response;
    path = done.$1;
    payload = done.$2;
    final v = done.$3;
    if (path == '/api/desktop/project/check' && payload['kind'] == 'raman') {
      markers['checked_ms'] = elapsed.elapsedMicroseconds / 1000;
    }
    if (path == '/api/desktop/project/import' &&
        payload['project'] == project) {
      source = v['added'].single['id'];
      markers['imported_ms'] = elapsed.elapsedMicroseconds / 1000;
    }
    if (path == spectrumWindowPath &&
        payload['project'] == project &&
        payload['asset'] == source) {
      if (payload['action'] == 'preview') preview = v;
      if (payload['action'] == 'probe') reading = v;
    }
    return response;
  }
}

Future<Element> until(String name, bool Function(Widget) matches) async {
  phase = name;
  Element? match;
  void visit(Element e) {
    if (match != null) return;
    if (matches(e.widget)) {
      match = e;
    } else {
      e.visitChildren(visit);
    }
  }

  final clock = Stopwatch()..start();
  while (clock.elapsed.inSeconds < 15) {
    await perf.binding.endOfFrame;
    visit(perf.binding.rootElement!);
    if (match != null) return match!;
  }
  throw StateError(name);
}

Future<Map> trial(_Client api, Map item) async {
  final project = item['project'] as String;
  final chooser = await until(
      'switch',
      (w) =>
          w is DropdownButton<String> &&
          w.items!.any((e) => e.value == project) &&
          w.onChanged != null);
  final dropdown = chooser.widget as DropdownButton<String>;
  if (dropdown.value != project) dropdown.onChanged!(project);
  await until(
      'selected',
      (w) =>
          w is DropdownButton<String> &&
          w.value == project &&
          w.onChanged != null);
  final root = await until('library', (w) => w is ProjectsDialog);
  final state = (root as StatefulElement).state as ProjectsState;
  if (state.id != project) throw StateError('sample');
  api
    ..selection = item['file']
    ..source = null
    ..project = project
    ..start = null
    ..preview = null
    ..reading = null;
  api.markers.clear();
  final action = state.importToSample();
  final option = await until(
      'raman',
      (w) =>
          w is SimpleDialogOption &&
          w.key == const ValueKey('import-kind-raman') &&
          w.onPressed != null);
  (option.widget as SimpleDialogOption).onPressed!();
  final accept = await until(
      'confirm',
      (w) =>
          w is FilledButton &&
          w.onPressed != null &&
          w.child is Text &&
          (w.child as Text).data == '确认单位并导入');
  (accept.widget as FilledButton).onPressed!();
  phase = 'import';
  await action.timeout(const Duration(seconds: 40));
  await until(
      'spectrum',
      (w) =>
          w is LargeSpectrum &&
          w.project == project &&
          w.asset == api.source &&
          w.sha == item['sha256']);
  final area = await until(
      'plot',
      (w) =>
          w is GestureDetector &&
          w.key == const Key('large-plot') &&
          w.onTapUp != null &&
          w.onHorizontalDragEnd != null);
  final box = area.findRenderObject() as RenderBox;
  final xy = Offset(box.size.width * (500000 / 999999), box.size.height / 2);
  bool visible() {
    final hit = HitTestResult();
    perf.binding.hitTestInView(hit, box.localToGlobal(xy),
        perf.binding.platformDispatcher.views.single.viewId);
    return hit.path.any((e) => e.target == box);
  }

  final scroll = !visible();
  if (scroll) await Scrollable.ensureVisible(area, alignment: 0.5);
  phase = 'hit-test';
  final budget = Stopwatch()..start();
  while (!visible() && budget.elapsedMilliseconds < 2200) {
    await perf.binding.endOfFrame;
  }
  if (!visible() || box.size.isEmpty) throw StateError('hit test');
  final n = perf.frame;
  final timing = await perf.waitFrame(n);
  final ms =
      (timing.timestampInMicroseconds(ui.FramePhase.rasterFinishWallTime) -
              api.start!) /
          1000;
  if (ms > api.elapsed.elapsedMicroseconds / 1000 + 2 ||
      ((DateTime.now().microsecondsSinceEpoch - api.start!) -
                  api.elapsed.elapsedMicroseconds)
              .abs() >
          10000) {
    throw StateError('unstable clock');
  }
  phase = 'readback';
  if (!visible()) throw StateError('target moved');
  final pt = box.localToGlobal(xy);
  perf.binding.handlePointerEvent(PointerDownEvent(
      pointer: n, position: pt, kind: ui.PointerDeviceKind.mouse));
  perf.binding.handlePointerEvent(PointerUpEvent(
      pointer: n, position: pt, kind: ui.PointerDeviceKind.mouse));
  final timer = Stopwatch()..start();
  dynamic target() =>
      state.layout.find(state.layout.active)?.spectrum?['target'];
  while (timer.elapsedMilliseconds < 5000 && target() != 500000) {
    await perf.binding.endOfFrame;
  }
  await state.flushLayout();
  final reading = api.reading!;
  if (target() != reading['x'] ||
      reading['sha256'] != item['sha256'] ||
      api.preview!['sha256'] != item['sha256']) {
    throw StateError('readback');
  }
  return {
    ...api.markers,
    'frame': n,
    'interactive_ms': ms,
    'scroll_required': scroll,
    'probe_x': reading['x'],
    'probe_y': reading['values'].first['y'],
    'points': api.preview!['total'],
    'channels': api.preview!['channels'].length,
    'sha256': item['sha256']
  };
}

class _WindowGuard with WidgetsBindingObserver {
  bool changed = false;
  @override
  void didChangeMetrics() {
    changed = true;
  }
}

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  if (!Platform.isWindows || !kReleaseMode) exit(2);
  final env = Platform.environment;
  final path = env['CRYSTAL_PERF_OUTPUT']!;
  final output = File(path);
  if (output.existsSync()) exit(3);
  final port = int.parse(env['CRYSTAL_PERF_PORT']!);
  final api =
      _Client('http://127.0.0.1:$port', token: env['CRYSTAL_PERF_TOKEN']!);
  perf.binding.addTimingsCallback(perf.timings.addAll);
  final failures = <String>[];
  FlutterError.onError = (d) {
    failures.add(d.exception.runtimeType.toString());
  };
  try {
    final items = jsonDecode(env['CRYSTAL_PERF_INPUTS']!) as List;
    runApp(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
        home: app.HomePage(tok: Tok.light, onSetTheme: (_) {}, service: api)));
    await until('workspace', (w) => w is ProjectsDialog);
    await Future<void>.delayed(const Duration(seconds: 1));
    final view = perf.binding.platformDispatcher.views.single;
    final guard = _WindowGuard();
    perf.binding.addObserver(guard);
    final size = view.physicalSize;
    final ratio = view.devicePixelRatio;
    final records = <Map>[];
    for (final item in items) {
      records.add(await trial(api, item));
    }
    final values = records.map((r) => r['interactive_ms'] as double).toList()
      ..sort();
    phase = 'rotations';
    final rotations = await workspaceRotations(api);
    if (guard.changed ||
        size != view.physicalSize ||
        ratio != view.devicePixelRatio ||
        failures.isNotEmpty) {
      throw StateError('frame errors or window change');
    }
    await output.create(exclusive: true);
    await output.writeAsString(
        jsonEncode({
          'mode': 'release-workspace-private',
          'spectrum_trials': records,
          'median_ms': values[2],
          'meets_3s': values[2] <= 3000,
          ...rotations,
          'physical_width': size.width,
          'physical_height': size.height,
          'device_pixel_ratio': ratio,
          'refresh_hz': view.display.refreshRate,
          'flutter_peak_rss_bytes': ProcessInfo.maxRss,
        }),
        flush: true);
    exit(0);
  } catch (e, trace) {
    final errors = failures.take(3);
    await File('$path.failure')
        .writeAsString('$phase / $e / $errors\n$trace', flush: true);
    exit(1);
  }
}
