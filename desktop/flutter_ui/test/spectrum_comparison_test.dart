import 'dart:async';
import 'package:crystal_ui/ui/large_spectrum.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:crystal_ui/ui/documents.dart';
import 'large_spectrum_test.dart' show WindowApi;

class LinkedApi extends WindowApi {
  Completer<void>? waiting;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (body['action'] == 'probe') {
      calls.add(body);
      final pending = waiting;
      if (pending != null) await pending.future;
      final x =
          (body['target'] as double).roundToDouble() + (body['shift'] ?? 0);
      return {
        'sha256': body['sha256'],
        'x': x,
        'sample': x.toInt() + 1,
        'hasLower': x > body['lo'],
        'hasHigher': x < body['hi'],
        'values': [
          for (final key in [body['channel'], ...?body['compare']])
            {
              'channel': key,
              'label': key == 0 ? 'A' : 'B',
              'column': key + 2,
              'y': key == 0 ? 4.0 : 14.0
            }
        ]
      };
    }
    final v = await super.postJson(path, body) as Map;
    if (body['action'] == 'preview') {
      if (body['asset'] == 'new') v['sha256'] = 'new-hash';
      if (body['compare'] != null) {
        v['comparisons'] = [
          {
            'channel': body['compare'].single,
            'x': [v['lo'], v['hi']],
            'y': [12.0, 15.0],
            'stats': {
              'minimum': 12.0,
              'maximum': 15.0,
              'peak_x': 2.0,
              'mean': 13.5,
              'area': 200.0
            }
          }
        ];
      }
    }
    return v;
  }
}

void main() {
  Future<void> show(WidgetTester t, LinkedApi api,
      {String asset = 'a',
      double width = 960,
      Map? initial,
      ValueChanged<Map>? onViewport}) async {
    t.view.devicePixelRatio = 1;
    t.view.physicalSize = Size(width, 1650);
    addTearDown(t.view.resetPhysicalSize);
    addTearDown(t.view.resetDevicePixelRatio);
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SingleChildScrollView(
                child: LargeSpectrum(
                    api: api,
                    initial: initial,
                    onViewport: onViewport,
                    project: 'p',
                    asset: asset,
                    sha: asset == 'a' ? 'hash' : 'new-hash',
                    saved: (_) {},
                    derived: (_) {})))));
    await t.pumpAndSettle();
  }

  final primary = find.byKey(const Key('large-plot'));
  final other = find.byKey(const Key('large-plot-1'));
  final chip = find.byKey(const Key('compare-1'));
  Future<void> click(WidgetTester t, Finder selector) async {
    await t.tap(selector);
    await t.pump(const Duration(milliseconds: 420));
    await t.pumpAndSettle();
  }

  testWidgets('restore a closed source viewport and re-read its actual sample',
      (t) async {
    final api = LinkedApi();
    final layout = DocumentLayout();
    final doc = OpenDocument('a', null, 'source');
    layout.open(doc);
    await show(t, api, onViewport: (state) => doc.spectrum = state);
    await click(t, chip);
    await t.dragFrom(t.getCenter(other), const Offset(240, 0));
    await t.pumpAndSettle();
    await click(t, primary);
    expect(doc.spectrum, {
      'channel': 0,
      'compare': [1],
      'lo': 50.0,
      'hi': 75.0,
      'sha256': 'hash',
      'target': 63.0
    });
    layout.open(
        OpenDocument('a', 'result', 'source', spectrum: {'target': 20.0}));
    layout.close(doc);
    final next = DocumentLayout(layout.snapshot());
    next.open(OpenDocument('a', null, 'source'));
    expect(next.find('result')!.spectrum!['target'], 20.0);
    expect(next.find('a')!.spectrum, doc.spectrum);
    await t.pumpWidget(const SizedBox());
    api.calls.clear();
    await show(t, api,
        initial: next.find('a')!.spectrum, onViewport: (s) => doc.spectrum = s);
    expect(api.calls.map((e) => e['action']), ['preview', 'probe']);
    expect(api.calls.first['compare'], [1]);
    expect(api.calls.last['lo'], 50.0);
    expect(api.calls.last['target'], 63.0);
    expect(find.textContaining('原采集序号 64'), findsOneWidget);
    await click(t, find.text('清除定位'));
    expect(doc.spectrum!.containsKey('target'), false);
    await show(t, api, asset: 'new', initial: doc.spectrum);
    expect(api.calls.last.containsKey('lo'), false);
    expect(other, findsNothing);
  });

  testWidgets(
      'pinned spectrum clips only the requested samples and keeps physical X',
      (t) async {
    final api = LinkedApi();
    final reference = {
      'kind': 'raman',
      'id': 'ref',
      'sha256': 'hash',
      'metadata': {
        'large': true,
        'channels': ['A', 'B'],
        'range': [10.0, 90.0],
        'axis': '拉曼位移'
      }
    };
    Future<void> draw(double lo, double hi, double? target,
        {bool same = true}) async {
      await t.pumpWidget(MaterialApp(
          home: Scaffold(
              body: SingleChildScrollView(
                  child: SpectrumReference(
                      api: api,
                      project: 'p',
                      source: reference,
                      primary: {
                        ...reference,
                        'id': same ? 'main' : 'other',
                        'kind': same ? 'raman' : 'ir'
                      },
                      viewport: {'lo': lo, 'hi': hi, 'target': target},
                      initial: const {'lo': 30.0, 'hi': 60.0, 'channel': 0},
                      original: const Text('source'))))));
      await t.pump();
    }

    await draw(0, 80, 40.25);
    await t.pumpAndSettle();
    expect(api.calls.map((c) => c['action']), ['preview', 'probe']);
    expect(api.calls.every((c) => c['asset'] == 'ref'), true);
    expect(api.calls.first['lo'], 10.0);
    expect(api.calls.first['hi'], 80.0);
    expect(find.textContaining('只覆盖部分'), findsOneWidget);
    expect(find.textContaining('参考减主图 ΔX = -0.2500000'), findsOneWidget);
    await draw(0, 80, 5);
    expect(find.textContaining('未外推'), findsOneWidget);
    expect(find.textContaining('参考实测'), findsNothing);
    expect(api.calls.length, 2);
    await draw(94, 100, 97);
    expect(find.textContaining('重叠范围'), findsOneWidget);
    expect(find.byKey(const Key('reference-envelope')), findsNothing);
    await draw(22, 68, null);
    await t.pumpAndSettle();
    expect(api.calls.last['lo'], 22.0);
    await click(t, find.text('跟随主图横轴与定位'));
    expect(api.calls.last['lo'], 30.0);
    expect(api.calls.last['hi'], 60.0);
    await click(t, find.text('跟随主图横轴与定位'));
    await draw(25, 67, 42, same: false);
    await t.pumpAndSettle();
    expect(find.textContaining('打开同类大谱图'), findsOneWidget);
    expect(api.calls.last['lo'], 30.0);
    expect(find.textContaining('参考减主图'), findsNothing);
    expect(t.takeException(), isNull);
  });

  for (final width in [390.0, 960.0]) {
    testWidgets('lock, step and export synchronized channels at $width',
        (t) async {
      final api = LinkedApi();
      await show(t, api, width: width);
      await click(t, chip);
      expect(api.calls.last['compare'], [1]);
      expect(other, findsOneWidget);
      await click(t, other);
      expect(api.calls.last['action'], 'probe');
      expect(api.calls.last['target'], closeTo(50, .01));
      expect(api.calls.last['sha256'], 'hash');
      expect(find.textContaining('原采集序号 51'), findsOneWidget);
      expect(find.textContaining('（原列 3）  Y = 14.0'), findsOneWidget);
      await t.sendKeyEvent(LogicalKeyboardKey.arrowLeft);
      await t.pumpAndSettle();
      expect(api.calls.last['shift'], -1);
      expect(find.textContaining('实测 X = 49.0'), findsOneWidget);
      await click(t, find.text('后一实测点'));
      expect(api.calls.last['shift'], 1);
      await t.dragFrom(t.getCenter(other), Offset(width * .25, 0));
      await t.pumpAndSettle();
      expect(find.textContaining('原采集序号'), findsNothing);
      expect(api.calls.last['compare'], [1]);
      expect(api.calls.last['lo'], closeTo(50, 0.01));
      expect(api.calls.last['hi'], closeTo(75, 0.01));
      await click(t, find.textContaining('保存统计并导出'));
      expect(api.calls.last['action'], 'export');
      expect(api.calls.last['compare'], [1]);
      await click(t, find.text('派生分析曲线'));
      expect(api.calls.last['action'], 'derive');
      expect(api.calls.last['compare'], [1]);
      await click(t, chip);
      expect(other, findsNothing);
      expect(api.calls.last.containsKey('compare'), false);
      expect(t.takeException(), isNull);
    });
  }

  testWidgets('a late probe cannot overwrite a different source', (t) async {
    final api = LinkedApi();
    await show(t, api);
    api.waiting = Completer<void>();
    // Advance past the single-tap delay. The pending read keeps the progress
    // indicator animated until the source changes, so it cannot settle yet.
    await t.tap(primary);
    await t.pump(const Duration(milliseconds: 420));
    expect(find.byType(LinearProgressIndicator), findsOneWidget);
    expect(api.calls.last['action'], 'probe');
    await show(t, api, asset: 'new');
    expect(api.calls.last['asset'], 'new');
    api.waiting!.complete();
    await t.pumpAndSettle();
    expect(find.textContaining('原采集序号'), findsNothing);
    expect(find.textContaining('不一致'), findsNothing);
    await click(t, primary);
    expect(api.calls.last['sha256'], 'new-hash');
    expect(find.textContaining('原采集序号'), findsOneWidget);
  });

  testWidgets(
      'zoom on secondary plot and pan on primary keep common physical bounds',
      (t) async {
    final api = LinkedApi();
    await show(t, api);
    await click(t, chip);
    await t.sendKeyDownEvent(LogicalKeyboardKey.controlLeft);
    await t.sendEventToBinding(PointerScrollEvent(
        position: t.getCenter(other), scrollDelta: const Offset(0, -60)));
    await t.sendKeyUpEvent(LogicalKeyboardKey.controlLeft);
    await t.pumpAndSettle();
    expect(api.calls.last['lo'], closeTo(10, 1e-6));
    expect(api.calls.last['hi'], closeTo(90, 1e-6));
    await t.sendKeyDownEvent(LogicalKeyboardKey.shiftLeft);
    await t.dragFrom(t.getCenter(primary), const Offset(240, 0));
    await t.sendKeyUpEvent(LogicalKeyboardKey.shiftLeft);
    await t.pumpAndSettle();
    expect(api.calls.last['lo'], 0.0);
    expect(api.calls.last['hi'], closeTo(80, 1e-6));
    expect(api.calls.last['compare'], [1]);
    await click(t, find.text('上一区间'));
    expect(api.calls.last['lo'], closeTo(10, 1e-6));
    expect(api.calls.last['hi'], closeTo(90, 1e-6));
  });
}
