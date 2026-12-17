import 'dart:ui' as ui;
import 'package:crystal_ui/ui/crystal_sync.dart';
import 'package:crystal_ui/ui/mol3d.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'windows_performance.dart' as perf;
import 'large_spectrum_test.dart' show WindowApi;

ui.FrameTiming timing(int i, int start) => ui.FrameTiming(
    vsyncStart: start,
    buildStart: start + 1000,
    buildFinish: start + 3000,
    rasterStart: start + 3500,
    rasterFinish: start + 6000,
    rasterFinishWallTime: DateTime.now().microsecondsSinceEpoch + 1000000,
    frameNumber: i);

class FakeSpectrum extends WindowApi {
  @override
  Future<dynamic> getJson(String path) async => {
        'assets': [
          {'id': 'synthetic'}
        ]
      };
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path.endsWith('/check')) return {'sha256': 'hash', 'mapping': {}};
    if (path.endsWith('/import'))
      return {
        'added': [
          {'id': 'synthetic'}
        ]
      };
    if (body['action'] == 'probe') {
      if ((body['target'] - 500000).abs() > .0001) throw StateError('坐标错误');
      return {
        'sha256': 'hash',
        'x': 500000.0,
        'sample': 500000,
        'values': [
          {'channel': 0, 'column': 2, 'label': 'A', 'y': 11.0}
        ]
      };
    }
    final reply = await super.postJson(path, body);
    reply['high'] = reply['hi'] = 999999.0;
    reply['x'] = [0.0, 500000.0, 999999.0];
    return reply;
  }
}

void main() {
  test('Only the unique raster timings for requested frames contribute', () {
    final requests = {for (int i = 0; i < 480; i++) i};
    final matched = [for (int i = 0; i < 360; i++) timing(i, i * 30000)];
    final result = perf.summarize(
        [...matched, ...matched, timing(-1, 0), timing(480, 0)], requests);
    expect(result['rasterized_frames'], 360);
    expect(result['fps'], 30);
    expect(result['build_ms_p95'], 2);
    expect(result['raster_ms_p95'], 2.5);
    expect(result['meets_30fps'], true);
    expect(perf.summarize(matched.take(359).toList(), requests)['meets_30fps'],
        false);
    expect(() => perf.summarize([], requests), throwsStateError);
  });
  testWidgets('Synthetic crystal redraws all sites and bonds on both paths',
      (t) async {
    final g = perf.specimen();
    expect(g.atoms.length, 1000);
    expect(g.bonds.length, 2700);
    final map = perf.orbitData(g);
    expect(map['projection']['panels'].single['atoms'].length, 1000);
    final camera = Camera3();
    for (int i = 0; i < 12; i++) {
      camera.drag(25.0, 3.0);
      final pts = projectGeometry(g, camera, 840, 680);
      expect(pts.map((p) => p.index).toSet().length, 1000);
      expect(pts.every((p) => p.x.isFinite && p.y.isFinite), true);
      await t.pumpWidget(
          MaterialApp(home: Struct3View(geometry: g, camera: camera)));
    }
    await t.pumpWidget(MaterialApp(home: CrystalSync(data: map)));
    await t.pumpAndSettle();
    final drag =
        (perf.findKey('orbit-0')!.widget as GestureDetector).onPanUpdate!;
    drag(DragUpdateDetails(
        globalPosition: Offset.zero, delta: const Offset(20, 0)));
    await t.pumpAndSettle();
    expect(find.textContaining('Y 11.0°'), findsOneWidget);
  });
  testWidgets(
      'Hit-test and read back first interactive viewport with a synthetic timing',
      (t) async {
    final api = FakeSpectrum();
    addTearDown(api.close);
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: ValueListenableBuilder<Widget>(
                valueListenable: perf.stage, builder: (_, v, c) => v))));
    perf.timings.add(timing(perf.frame, 0));
    Map? trial;
    Object? error;
    perf.spectrum(api, 'p', 'synthetic.csv').then((v) {
      trial = v;
    }, onError: (e) {
      error = e;
    });
    for (int i = 0; i < 15 && trial == null && error == null; i++) {
      perf.timings.add(timing(perf.frame, 0));
      await t.pump(const Duration(milliseconds: 110));
    }
    await t.pump();
    expect(error, isNull);
    expect(trial?['probe_x'], 500000,
        reason:
            '${perf.frame}, ${perf.timings.first.frameNumber}, ${find.byKey(const Key("large-plot"))}');
    expect(find.textContaining('Y = 11.0'), findsOneWidget);
    perf.timings.clear();
    perf.stage.value = const SizedBox();
    await t.pump();
  });
}
