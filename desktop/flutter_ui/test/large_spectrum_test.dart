import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/large_spectrum.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class WindowApi extends Api {
  WindowApi() : super('http://localhost');
  final calls = <Map>[];
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    expect(path, spectrumWindowPath);
    calls.add(body);
    if (body['action'] != 'preview') {
      return {
        'asset': 'derived',
        'record': <String, dynamic>{
          'project': 'p',
          'asset': 'a',
          'id': 'result'
        },
        'points': 3,
        'path': 'test.csv'
      };
    }
    final double lo = body['lo'] ?? 0.0, hi = body['hi'] ?? 100.0;
    return {
      'lo': lo,
      'hi': hi,
      'low': 0.0,
      'high': 100.0,
      'channel': body['channel'],
      'channels': ['A', 'B'],
      'axis': '拉曼位移',
      'total': 1000000,
      'sha256': 'hash',
      'count': hi - lo < 100 ? 3 : 1000000,
      'step': hi - lo < 100 ? 1 : 1024,
      'x': [lo, (lo + hi) / 2, hi],
      'y': [3.0, 5.0, 2.0],
      'stats': {
        'minimum': 2.0,
        'maximum': 5.0,
        'mean': 3.2,
        'peak_x': 1.0,
        'area': 6.0
      }
    };
  }
}

class SavingWindowApi extends WindowApi {
  Map? receipt;
  bool committing = false;

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (body['action'] == 'preview') return super.postJson(path, body);
    expect(body['project'], 'p');
    expect(body['asset'], 'a');
    const running = {'job': 'job', 'state': 'running', 'message': '正在导出'};
    if (body['action'] == 'export') {
      receipt = await super.postJson(path, body) as Map;
      return running;
    }
    calls.add(body);
    expect(body['job'], 'job');
    if (body['action'] == 'job_cancel') {
      committing = true;
      return {...running, 'state': 'committing', 'message': '正在保存'};
    }
    expect(body['action'], 'job_status');
    return committing
        ? <String, dynamic>{...running, 'state': 'done', 'result': receipt}
        : running;
  }
}

void main() {
  testWidgets('save blocks navigation and delivers a late commit once', (t) async {
    final api = SavingWindowApi();
    addTearDown(api.close);
    final records = <Map>[];
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SingleChildScrollView(
                child: LargeSpectrum(
                    api: api,
                    project: 'p',
                    asset: 'a',
                    sha: 'hash',
                    derived: (_) => fail('export is not derivation'),
                    saved: records.add)))));
    await t.pumpAndSettle();
    final exportButton = find.textContaining('保存统计并导出');
    await t.ensureVisible(exportButton);
    await t.tap(exportButton);
    await t.pump();
    await t.pump(const Duration(milliseconds: 350));
    await t.tapAt(const Offset(8, 8));
    await t.binding.handlePopRoute();
    await t.pump(const Duration(milliseconds: 350));
    expect(find.byType(AlertDialog), findsOneWidget);
    expect(records, isEmpty);
    await t.tap(find.text('取消谱图任务'));
    await t.pumpAndSettle();
    expect(records.single['id'], 'result');
    expect(find.textContaining('test.csv'), findsOneWidget);
    expect(api.calls.where((v) => v['action'] == 'export'), hasLength(1));
    expect(api.calls.where((v) => v['action'] == 'job_cancel'), hasLength(1));
    expect(t.takeException(), isNull);
  });

  for (final width in [390.0, 1024.0]) {
    testWidgets('Range, zoom, back, export guard at $width', (t) async {
      t.view.devicePixelRatio = 1;
      t.view.physicalSize = Size(width, 1050);
      addTearDown(t.view.resetPhysicalSize);
      addTearDown(t.view.resetDevicePixelRatio);
      final api = WindowApi();
      final records = <Map>[];
      String? derived;
      await t.pumpWidget(MaterialApp(
          home: Scaffold(
              body: SingleChildScrollView(
                  child: LargeSpectrum(
                      api: api,
                      project: 'p',
                      asset: 'a',
                      sha: 'hash',
                      derived: (id) => derived = id,
                      saved: records.add)))));
      await t.pumpAndSettle();
      expect(find.textContaining('显示 3 点'), findsOneWidget);
      final plot = find.byKey(const Key('large-plot'));
      await t.dragFrom(t.getCenter(plot), Offset(width * .25, 0));
      await t.pumpAndSettle();
      expect(api.calls.last['lo'], closeTo(50, 0.01));
      expect(api.calls.last['hi'], closeTo(75, 0.01));
      await t.tap(find.text('上一区间'));
      await t.pumpAndSettle();
      expect(api.calls.last['lo'], 0.0);
      await t.enterText(find.byType(TextField).first, '2');
      await t.tap(find.textContaining('保存统计并导出'));
      await t.pumpAndSettle();
      expect(find.textContaining('请先点击'), findsOneWidget);
      expect(records, isEmpty);
      await t.tap(find.text('查看区间'));
      await t.pumpAndSettle();
      await t.tap(find.textContaining('保存统计并导出'));
      await t.pumpAndSettle();
      expect(api.calls.last['action'], 'export');
      expect(api.calls.last['sha256'], 'hash');
      expect(api.calls.last['lo'], 2.0);
      expect(records.single['id'], 'result');
      expect(find.textContaining('test.csv'), findsOneWidget);
      await t.tap(find.text('派生分析曲线'));
      await t.pumpAndSettle();
      expect(api.calls.last['action'], 'derive');
      expect(derived, 'derived');
      expect(t.takeException(), isNull);
    });
  }
}
