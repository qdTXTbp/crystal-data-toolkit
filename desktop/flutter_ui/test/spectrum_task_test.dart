import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/curve_import.dart';
import 'package:crystal_ui/ui/large_spectrum.dart';
import 'package:crystal_ui/ui/spectrum_task.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class _Server extends Api {
  _Server() : super('http://localhost');
  final calls = <Map>[];
  bool commit = false;
  bool partial = false;
  Map<String, dynamic> get running =>
      {'job': 's1', 'state': 'running', 'message': '正在后台处理'};

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    calls.add(body);
    expect(body['project'], 'project');
    if (body['background'] == true) return running;
    expect(path, spectrumWindowPath);
    expect(body['job'], 's1');
    if (body['action'] == 'job_cancel') {
      if (commit) return {...running, 'state': 'committing'};
      return {
        ...running,
        'state': 'cancelled',
        if (partial)
          'result': {
            'cancelled': true,
            'added': [{'id': 'preserved'}],
            'errors': []
          },
      };
    }
    expect(body['action'], 'job_status');
    if (commit) return {...running, 'state': 'done', 'result': {'saved': true}};
    return running;
  }
}

void main() {
  testWidgets('cancel restored preview without automatic retry', (tester) async {
    final api = _Server();
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: LargeSpectrum(
                api: api,
                project: 'project',
                asset: 'sample',
                sha: 'digest',
                initial: const {
                  'sha256': 'digest',
                  'lo': 1,
                  'hi': 20,
                  'channel': 0
                },
                saved: (_) => fail('cancelled task wrote a result'),
                derived: (_) => fail('cancelled task derived an asset')))));
    await tester.pump();
    await tester.tap(find.text('取消谱图任务'));
    await tester.pumpAndSettle();
    expect(find.text('重试谱图预览'), findsOneWidget);
    expect(api.calls.where((v) => v['action'] == 'preview'), hasLength(1));
    expect(api.calls.last['action'], 'job_cancel');
    expect(api.calls.every((v) => v['asset'] == 'sample'), isTrue);
  });

  testWidgets('closing the import checker cancels the scoped preflight', (tester) async {
    final api = _Server();
    await tester.pumpWidget(MaterialApp(
        home: CurveImportDialog(api: api, project: 'project', path: 'example.csv',
            kind: 'raman', count: 1, projectName: 'synthetic')));
    await tester.pump();
    await tester.pumpWidget(const SizedBox());
    await tester.pump(const Duration(milliseconds: 120));
    expect(api.calls.last['action'], 'job_cancel');
    expect(api.calls.last.containsKey('asset'), isFalse);
    expect(tester.takeException(), isNull);
  });

  testWidgets('cancel import returns files committed before cancellation', (tester) async {
    final api = _Server()..partial = true;
    Map? returned;
    await tester.pumpWidget(MaterialApp(home: Builder(builder: (context) =>
        TextButton(
            onPressed: () async {
              returned = await showDialog<Map>(context: context, builder: (_) =>
                  SpectrumImportProgress(api, 'project', api.running));
            },
            child: const Text('start')))));
    await tester.tap(find.text('start'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 350));
    await tester.tap(find.text('取消导入'));
    await tester.pumpAndSettle();
    expect(returned?['cancelled'], isTrue);
    expect(returned?['added'].single['id'], 'preserved');
  });

  test('late cancellation waits for the real commit outcome', () async {
    final api = _Server()..commit = true;
    addTearDown(api.close);
    final task = SpectrumTask(api, 'project', asset: 'sample')..cancel();
    final reply = await task.wait(api.running).timeout(const Duration(seconds: 2));
    expect(reply['saved'], isTrue);
    expect(api.calls.map((v) => v['action']), ['job_cancel', 'job_status']);
  });
}
