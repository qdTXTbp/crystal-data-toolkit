// Run through tests/verify_spectrum_wire.py. The API is a real, isolated loopback server.
import 'dart:io';
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/large_spectrum.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class _Loopback extends HttpOverrides {
  @override
  HttpClient createHttpClient(SecurityContext? context) =>
      super.createHttpClient(context)..findProxy = (_) => 'DIRECT';
}

void main() {
  testWidgets('million-point spectrum through Flutter and Python', (t) async {
    final env = Platform.environment;
    final port = int.parse(env['SPECTRUM_WIRE_PORT']!);
    final project = env['SPECTRUM_WIRE_PROJECT']!,
        path = env['SPECTRUM_WIRE_FILE']!;
    final api = HttpOverrides.runWithHttpOverrides(
        () => Api('http://127.0.0.1:$port', token: env['SPECTRUM_WIRE_TOKEN']!),
        _Loopback());
    addTearDown(api.close);
    t.view.devicePixelRatio = 1;
    t.view.physicalSize = const Size(1000, 1300);
    addTearDown(t.view.resetPhysicalSize);
    addTearDown(t.view.resetDevicePixelRatio);
    late String sha, asset;
    Map? viewport;
    final clock = Stopwatch()..start();
    await t.runAsync(() async {
      final checked = await api.postJson(
          '/api/desktop/project/check', {'kind': 'raman', 'path': path});
      sha = checked['sha256'];
      final reply = await api.postJson('/api/desktop/project/import', {
        'project': project,
        'paths': [path],
        'kind': 'raman',
        'checked_path': path,
        'sha256': sha,
        'mapping': checked['mapping'],
        'conditions': {'laser_nm': 532}
      });
      expect(reply['errors'], isEmpty);
      asset = reply['added'].single['id'];
    });
    expect(t.takeException(), isNull);
    Future<void> render([Map? state]) => t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SingleChildScrollView(
                child: LargeSpectrum(
                    api: api,
                    project: project,
                    asset: asset,
                    sha: sha,
                    initial: state,
                    onViewport: (s) => viewport = s,
                    saved: (_) => fail('Unexpected write'),
                    derived: (_) => fail('Unexpected write'))))));
    Future<void> waitFor(Finder finder) async {
      for (int i = 0; i < 250; i++) {
        await t.pump(const Duration(milliseconds: 50));
        if (finder.evaluate().isNotEmpty) return;
        await t.runAsync(
            () => Future<void>.delayed(const Duration(milliseconds: 20)));
      }
      fail(
          'Waiting for $finder, visible messages ${t.widgetList<Text>(find.byType(Text)).map((w) => w.data)}');
    }

    await render();
    final plot = find.byKey(const Key('large-plot'));
    await waitFor(plot);
    clock.stop();
    debugPrint(
        'Synthetic preflight + import + first Flutter test frame: ${clock.elapsedMilliseconds} ms');
    expect(find.textContaining('1000000 点'), findsWidgets);
    await t.tap(find.byKey(const Key('compare-1')));
    final second = find.byKey(const Key('large-plot-1'));
    await waitFor(second);
    await t.tap(second);
    await waitFor(find.textContaining('原采集序号 500001'));
    expect(find.textContaining('实测 X = 499999.0'), findsOneWidget);
    expect(find.textContaining('Y = -33.0'), findsOneWidget);
    await t.tap(find.text('后一实测点'));
    await waitFor(find.textContaining('原采集序号 500000'));
    expect(find.textContaining('Y = 11.0'), findsOneWidget);
    final saved = viewport!;
    await t.runAsync(() async {
      await api.postJson('/api/desktop/documents', {
        'project': project,
        'state': {
          'active': asset,
          'tabs': [
            {'asset': asset, 'view': 'source', 'spectrum': saved}
          ]
        }
      });
    });
    expect(t.takeException(), isNull);
    await t.dragFrom(t.getCenter(second), const Offset(200, 0));
    await waitFor(find.textContaining('区间 200000 点'));
    expect(viewport!['lo'], 500000.0);
    expect(viewport!['hi'], 699999.0);
    await t.pumpWidget(const SizedBox());
    final restored = await t.runAsync(() async {
      final r = await api.getJson('/api/desktop/project?id=$project');
      return r['documents']['tabs'].single['spectrum'] as Map;
    });
    expect(restored, saved);
    await render(restored);
    await waitFor(find.textContaining('原采集序号 500000'));
    expect(second, findsOneWidget);
    expect(find.textContaining('Y = 11.0'), findsOneWidget);
    expect(t.takeException(), isNull);
    final overview = await t.runAsync(() async {
      final ref = env['SPECTRUM_WIRE_REFERENCE']!;
      final check = await api.postJson(
          '/api/desktop/project/check', {'kind': 'raman', 'path': ref});
      final reply = await api.postJson('/api/desktop/project/import', {
        'project': project,
        'paths': [ref],
        'kind': 'raman',
        'checked_path': ref,
        'sha256': check['sha256'],
        'mapping': check['mapping'],
        'conditions': {'laser_nm': 532}
      });
      expect(reply['errors'], isEmpty);
      return await api.getJson('/api/desktop/project?id=$project') as Map;
    });
    final sources = overview!['assets'] as List;
    Future<void> referenceWindow(Map? window) => t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SpectrumReference(
                api: api,
                project: project,
                source: sources.last,
                primary: sources.first,
                viewport: window,
                original: const SizedBox()))));
    await referenceWindow(restored);
    await waitFor(find.textContaining('参考实测 X = 500000.25'));
    expect(find.textContaining('Y = 71.0'), findsOneWidget);
    expect(find.textContaining('ΔX = 0.2500000'), findsOneWidget);
    expect(find.textContaining('只覆盖部分'), findsOneWidget);
    await referenceWindow({'lo': 450000, 'hi': 550000, 'target': 500000});
    await waitFor(find.textContaining('实际范围 450000.25 ～ 549996.25'));
    await waitFor(find.textContaining('参考实测 X = 500000.25'));
    expect(find.textContaining('幅谱图在当前区间没有'), findsNothing);
    await referenceWindow({'lo': 10, 'hi': 500, 'target': 400});
    await waitFor(find.textContaining('重叠范围'));
    expect(find.textContaining('参考实测'), findsNothing);
    expect(t.takeException(), isNull);
  });
}
