// Dedicated Windows Profile entry point. No benchmark is started by the app.
import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;
import 'dart:ui' as ui;

import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/crystal_sync.dart';
import 'package:crystal_ui/ui/large_spectrum.dart';
import 'package:crystal_ui/ui/spectrum_task.dart';
import 'package:crystal_ui/ui/mol3d.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/gestures.dart' show HitTestResult;
import 'package:flutter/material.dart';
import 'package:flutter/scheduler.dart';

const warmup = Duration(seconds: 2);
const measure = Duration(seconds: 12);

StructGeometry specimen() {
  final atoms = <Atom3>[];
  final bonds = <Bond3>[];
  for (int i = 0; i < 1000; i++) {
    final x = i % 10, y = i ~/ 10 % 10, z = i ~/ 100;
    final k = (x + y + z) % 3;
    atoms.add(Atom3(['Si', 'O', 'Al'][k], (x - 4.5) * 2, (y - 4.5) * 2,
        (z - 4.5) * 2, .41, [0xff0072b2, 0xffd55e00, 0xff008568][k]));
    if (x > 0) bonds.add(Bond3(i - 1, i));
    if (y > 0) bonds.add(Bond3(i - 10, i));
    if (z > 0) bonds.add(Bond3(i - 100, i));
  }
  return StructGeometry(atoms, bonds);
}

Map orbitData(StructGeometry geometry) => {
      'projection': {
        'direction': '001',
        'span': 36.0,
        'legend': {
          'Si': ['#0072b2', 'o'],
          'O': ['#d55e00', 's'],
          'Al': ['#008568', '^']
        },
        'panels': [
          {
            'atoms': [
              for (final a in geometry.atoms) [a.x, a.y, a.z, a.element]
            ],
            'corners': [
              for (int i = 0; i < 8; i++)
                [
                  for (final bit in [1, 2, 4]) (i & bit) == 0 ? -10.0 : 10.0
                ]
            ]
          }
        ]
      },
      'rows': [
        {'样品': '合成 1000 原子', '文件': '10 × 10 × 10'}
      ]
    };

Map summarize(List<ui.FrameTiming> timing, Set<int> requests) {
  final frames = {
    for (final t in timing)
      if (requests.contains(t.frameNumber)) t.frameNumber: t
  }.values.toList()
    ..sort((a, b) => a.frameNumber.compareTo(b.frameNumber));
  if (frames.length < 2) throw StateError('无法取得连续的 Raster 计时');
  final first = frames.first.timestampInMicroseconds(ui.FramePhase.vsyncStart);
  final last = frames.last.timestampInMicroseconds(ui.FramePhase.rasterFinish);
  if (last <= first) throw StateError('无效的渲染时钟');
  final elapsed = math.max(measure.inMicroseconds, last - first);
  double p95(Iterable<int> values) {
    final sorted = values.toList()..sort();
    return sorted[(sorted.length * .95).ceil() - 1] / 1000;
  }

  final fps = frames.length * 1e6 / elapsed;
  int finish(ui.FrameTiming f) =>
      f.timestampInMicroseconds(ui.FramePhase.rasterFinish);
  return {
    'atoms': 1000,
    'animation_callbacks': requests.length,
    'rasterized_frames': frames.length,
    'elapsed_us': elapsed,
    'fps': fps,
    'build_ms_p95': p95(frames.map((f) => f.buildDuration.inMicroseconds)),
    'raster_ms_p95': p95(frames.map((f) => f.rasterDuration.inMicroseconds)),
    // Include stalls between actually rasterized camera poses. The build and
    // raster percentiles alone cannot describe the visible frame cadence.
    'interval_ms_p95': p95([
      for (int i = 1; i < frames.length; i++)
        finish(frames[i]) - finish(frames[i - 1])
    ]),
    'meets_30fps': fps >= 30,
  };
}

final binding = WidgetsBinding.instance;
final timings = <ui.FrameTiming>[];
int get frame => binding.platformDispatcher.frameData.frameNumber;
Future<ui.FrameTiming> waitFrame(int n) async {
  for (var i = 0; i < 100; i++) {
    for (final t in timings.reversed) {
      if (t.frameNumber == n) return t;
    }
    await Future<void>.delayed(const Duration(milliseconds: 40));
  }
  throw StateError('未收到帧 $n 的真实 Raster 计时');
}

final stage = ValueNotifier<Widget>(const SizedBox());
Future<void> display(Widget content) async {
  stage.value = content;
  await binding.endOfFrame;
}

// Interact with the same handlers used by the application. Flutter test's
// synthetic pump clock never participates in the Windows profile measure.
Element? findKey(String name) {
  Element? result;
  void visit(Element e) {
    if (result != null) return;
    if (e.widget.key == Key(name)) {
      result = e;
    } else {
      e.visitChildren(visit);
    }
  }

  visit(binding.rootElement!);
  return result;
}

Future<Map> rotation(bool orbit) async {
  final geometry = specimen();
  final updates = ValueNotifier<int>(0);
  final cam = Camera3();
  await display(orbit
      ? CrystalSync(data: orbitData(geometry))
      : ValueListenableBuilder<int>(
          valueListenable: updates,
          builder: (_, n, child) => Struct3View(
              geometry: geometry, camera: cam, key: const Key('ball-stick'))));
  final scene = findKey(orbit ? 'orbit-0' : 'ball-stick')!;
  final drag = orbit ? (scene.widget as GestureDetector).onPanUpdate! : null;
  final drawSize = (scene.findRenderObject() as RenderBox).size;
  if (drawSize.shortestSide < 150) throw StateError('窗口过小');
  final frames = <int>{};
  final done = Completer<void>();
  var previous = 0.0;
  final ticker = Ticker((duration) {
    if (done.isCompleted) return;
    if (duration >= warmup + measure) {
      done.complete();
      return;
    }
    final t = duration.inMicroseconds / 1e6;
    final dx = (t - previous) * 65,
        dy = 25 * (math.sin(t) - math.sin(previous));
    previous = t;
    if (drag != null) {
      drag(DragUpdateDetails(
          globalPosition: Offset.zero, delta: Offset(dx, dy)));
    } else {
      cam.drag(dx, dy);
      updates.value++;
    }
    if (duration >= warmup) frames.add(frame);
  });
  try {
    ticker.start();
    await done.future.timeout(const Duration(seconds: 30));
    if (frames.isEmpty) throw StateError('无有效旋转帧');
    await waitFrame(frames.last);
    return {
      ...summarize(timings, frames),
      'bonds': orbit ? 0 : geometry.bonds.length,
      'logical_width': drawSize.width,
      'logical_height': drawSize.height
    };
  } finally {
    ticker.dispose();
    await display(const SizedBox());
    updates.dispose();
  }
}

class _Local extends HttpOverrides {
  @override
  HttpClient createHttpClient(SecurityContext? context) =>
      super.createHttpClient(context)..findProxy = (_) => 'DIRECT';
}

/// Attribute successful polls to the original request without changing the measured UI path.
class SpectrumCalls {
  final pending = <String, (String, Map<String, dynamic>)>{};

  (String, Map<String, dynamic>, dynamic)? completed(
      String path, Map<String, dynamic> body, dynamic response) {
    if (response is! Map || response['job'] is! String) return (path, body, response);
    final id = response['job'] as String;
    if (body['background'] == true) pending[id] = (path, body);
    if (!pending.containsKey(id)) return (path, body, response);
    if (response['state'] == 'failed' || response['state'] == 'cancelled') {
      throw StateError('谱图任务未完成');
    }
    if (response['state'] != 'done') return null;
    final start = pending.remove(id)!;
    return (start.$1, start.$2, response['result']);
  }
}

class _ProbeApi extends Api {
  final calls = SpectrumCalls();
  _ProbeApi(super.base, {super.token});
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> payload) async {
    final response = await super.postJson(path, payload);
    final done = calls.completed(path, payload, response);
    if (done == null) return response;
    final v = done.$3;
    payload = done.$2;
    if (done.$1 == spectrumWindowPath) {
      if (payload['action'] == 'preview' && v['total'] != 1000000)
        throw StateError('谱点数量不符');
      if (payload['action'] == 'probe' &&
          (v['x'] != 500000 || v['values'].first['y'] != 11)) {
        throw StateError('探针原始读数不符');
      }
    }
    return response;
  }
}

Future<Map> spectrum(Api api, String project, String path) async {
  final watch = Stopwatch()..start();
  final start = DateTime.now().microsecondsSinceEpoch;
  final check = await SpectrumTask(api, project)
      .run('/api/desktop/project/check', {'kind': 'raman', 'path': path});
  final checkedMs = watch.elapsedMicroseconds / 1000;
  final imported = await SpectrumTask(api, project).run('/api/desktop/project/import', {
    'project': project,
    'paths': [path],
    'checked_path': path,
    'kind': 'raman',
    'sha256': check['sha256'],
    'mapping': check['mapping'],
    'conditions': {'laser_nm': 532}
  });
  final importedMs = watch.elapsedMicroseconds / 1000;
  final String asset = imported['added'].single['id'];
  final overview = await api.getJson('/api/desktop/project?id=$project');
  if (overview['assets'].single['id'] != asset) throw StateError('原件归属核验失败');
  final overviewMs = watch.elapsedMicroseconds / 1000;
  final probe = Completer<void>();
  await display(SingleChildScrollView(
      child: LargeSpectrum(
          key: ValueKey(asset),
          api: api,
          project: project,
          asset: asset,
          sha: check['sha256'],
          onViewport: (s) {
            if (s['target'] == 500000 && !probe.isCompleted) probe.complete();
          },
          saved: (_) => throw StateError('出现意外写入'),
          derived: (_) => throw StateError('出现意外派生'))));
  Element? area;
  while (area == null) {
    await binding.endOfFrame;
    if (findKey(asset) != null) area = findKey('large-plot');
  }
  final widget = area.widget as GestureDetector;
  final box = area.findRenderObject() as RenderBox;
  if (widget.onTapUp == null ||
      widget.onHorizontalDragEnd == null ||
      box.size.isEmpty) {
    throw StateError('尚不能交互');
  }
  final n = frame;
  final timing = await waitFrame(n);
  final elapsed =
      timing.timestampInMicroseconds(ui.FramePhase.rasterFinishWallTime) -
          start;
  if (elapsed <= 0 || elapsed > 60000000) throw StateError('帧计时与系统时间不一致');
  final xy = Offset(box.size.width * (500000 / 999999), box.size.height / 2);
  final hit = HitTestResult();
  binding.hitTestInView(hit, box.localToGlobal(xy),
      binding.platformDispatcher.views.single.viewId);
  if (!hit.path.any((entry) => entry.target == box)) throw StateError('谱图未命中');
  widget.onTapUp!(TapUpDetails(
      globalPosition: box.localToGlobal(xy),
      localPosition: xy,
      kind: ui.PointerDeviceKind.mouse));
  await probe.future.timeout(const Duration(seconds: 5));
  return {
    'frame': n,
    'check_ms': checkedMs,
    'import_ms': importedMs - checkedMs,
    'overview_ms': overviewMs - importedMs,
    'interactive_ms': elapsed / 1000,
    'probe_x': 500000,
    'probe_y': 11
  };
}

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  if (!Platform.isWindows || !kProfileMode) exit(2);
  final env = Platform.environment;
  final cases = jsonDecode(env['CRYSTAL_PERF_INPUTS']!) as List;
  final result = File(env['CRYSTAL_PERF_OUTPUT']!);
  if (result.existsSync() || cases.length != 5) exit(3);
  final port = int.parse(env['CRYSTAL_PERF_PORT']!);
  final api = HttpOverrides.runWithHttpOverrides(
      () => _ProbeApi('http://127.0.0.1:$port',
          token: env['CRYSTAL_PERF_TOKEN']!),
      _Local());
  final window = binding.platformDispatcher.views.single;
  var phase = 'start';
  bool interrupted = false;
  final lifecycle = AppLifecycleListener(
      onHide: () => interrupted = true,
      onInactive: () => interrupted = true,
      onPause: () => interrupted = true);
  binding.addTimingsCallback(timings.addAll);
  try {
    runApp(MaterialApp(
        debugShowCheckedModeBanner: false,
        home: Scaffold(
            body: ValueListenableBuilder<Widget>(
                valueListenable: stage,
                builder: (_, content, child) => content))));
    await display(const Center(
        child: Text('性能测量准备中 · 请将此窗口置于前台，测量期间保持可见。')));
    final wait = Stopwatch()..start();
    while (binding.lifecycleState != AppLifecycleState.resumed &&
        wait.elapsed < const Duration(seconds: 70)) {
      await Future<void>.delayed(const Duration(milliseconds: 100));
    }
    if (binding.lifecycleState != AppLifecycleState.resumed) {
      throw StateError('窗口未进入前台，状态 ${binding.lifecycleState?.name}');
    }
    await display(const Center(child: Text('合成性能测量中，请保持窗口可见…')));
    await Future<void>.delayed(const Duration(seconds: 1));
    if (binding.lifecycleState != AppLifecycleState.resumed) {
      throw StateError('请保持窗口处于前台');
    }
    interrupted = false;
    final size = window.physicalSize;
    final ratio = window.devicePixelRatio;
    final trials = <Map>[];
    for (final c in cases) {
      phase = 'spectrum-${trials.length + 1}';
      trials.add(await spectrum(api, c['project'], c['file'])
          .timeout(const Duration(seconds: 60)));
    }
    final latency = trials.map((e) => e['interactive_ms'] as double).toList()
      ..sort();
    phase = 'crystal-sync';
    final orbit = await rotation(true);
    phase = 'ball-stick';
    final solid = await rotation(false);
    phase = 'verify-window';
    if (interrupted ||
        size != window.physicalSize ||
        ratio != window.devicePixelRatio) {
      throw StateError('测试时窗口状态变化，成绩无效');
    }
    await result.create(exclusive: true);
    await result.writeAsString(
        jsonEncode({
          'mode': 'profile',
          'physical_width': size.width,
          'physical_height': size.height,
          'device_pixel_ratio': ratio,
          'refresh_hz': window.display.refreshRate,
          'spectrum_trials': trials,
          'median_ms': latency[2],
          'meets_3s': latency[2] <= 3000,
          'crystal_sync': orbit,
          'ball_stick': solid,
          'flutter_peak_rss_bytes': ProcessInfo.maxRss,
        }),
        flush: true);
    exit(0);
  } catch (e) {
    final reason = e is StateError && e.message.length < 80
        ? e.message
        : e.runtimeType.toString();
    await File('${result.path}.failure').writeAsString(
        '测量未完成 · $phase · $reason',
        flush: true);
    exit(1);
  } finally {
    lifecycle.dispose();
    api.close();
  }
}
