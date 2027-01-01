import 'dart:async';
import 'dart:io';
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/figure_panels.dart';
import 'package:crystal_ui/ui/print_proof.dart';
import 'package:crystal_ui/ui/publication.dart';
import 'package:crystal_ui/ui/studio_controls.dart';
import 'package:crystal_ui/ui/studio_report.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

const png =
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';
const savedPath = 'F:\\合成\\新图件.zip';

Map<String, dynamic> record(String id) => {
      'id': id,
      'project': 'p',
      'asset': 'a',
      'operation': 'peaks',
      'created': '2026-01-01',
      'data': {
        'axis': 'Wavelength',
        'summary': 'two peaks',
        'series': [
          {'label': 'source'}
        ]
      },
      'params': {
        'provenance': {
          'version': id == 'a' ? 1 : 2,
          'output_sha256': id * 64,
          'inputs': [
            {'name': 'same.csv'}
          ]
        }
      }
    };
Map get sample => {
      'id': 'p',
      'name': 'synthetic',
      'results': [record('a'), record('b')],
      'assets': [
        {'id': 'a', 'name': 'same.csv'}
      ]
    };

class _PaperApi extends Api {
  _PaperApi() : super('http://localhost');
  final List<Map> calls = [];
  Completer<void>? blocker;
  bool wrong = false, cancel = false, fail = false, embedded = false;
  bool objects = false;
  @override
  Future<dynamic> getJson(String path) async =>
      record(Uri.parse(path).queryParameters['result']!);
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> p) async {
    if (path != proofPath) throw StateError(path);
    calls.add(p);
    if (p['action'] == 'choose') {
      if (cancel) throw const ExportCancelled();
      return {'ticket': 'ticket', 'path': savedPath, 'revision': p['revision']};
    }
    if (p['action'] == 'discard') return {'discarded': true};
    if (p['action'] == 'save') {
      if (fail) throw ApiError('disk full');
      if (p['kind'] == 'workflow')
        return {'job': 'confirmed', 'status': 'queued'};
      return {
        'revision': p['revision'],
        'bytes': 321,
        'output': 'stored',
        'sha256': 'e' * 64,
        'path': savedPath
      };
    }
    if (blocker != null) await blocker!.future;
    final ids = p['results'] as List? ??
        [for (final panel in p['options']['panels']) panel['result']];
    return {
      'project': 'p',
      'kind': p['kind'],
      'revision': 'e' * 64,
      'name': 'synthetic',
      'samples': 1,
      'assets': 1,
      'options': p['options'],
      'formats': ['PNG', 'CSV'],
      'ranges': {},
      'image': png,
      if (objects) 'objects': {
        'legend': {'label':'legend','rect':[.2,.1,.6,.2],'bounds':[0,0,1,1]},
        'peak:4': {'label':'4','rect':[.5,.4,.55,.45],'bounds':[.1,.3,.9,.8]},
      },
      'layers': [
        {'label': 'same', 'key': '0', 'panel': 0, 'points': 201, 'errors': true}
      ],
      'results': [
        for (final id in ids)
          {
            'id': wrong ? 'other' : id,
            'project': 'p',
            'asset': 'a',
            'file': 'same.csv',
            'name': '找峰',
            'version': id == 'a' ? 1 : 2,
            'method': 'peaks',
            'points': 201,
            'range': [400, 600],
            'x': 'nm',
            'y': 'counts',
            'warnings': [],
            'sha256': '$id' * 64,
            if (embedded) 'figure': true,
          'summary': 'two peaks'
          }
      ]
    };
  }
}

class _VolumePaper extends _PaperApi {
  final stop = Completer<void>();
  int attempts = 0;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> p) async {
    if (p['action'] == 'reserve') {
      calls.add(p);
      return {'run_id': (++attempts).toString().padLeft(32,'0')};
    }
    if (p['action'] == 'cancel') {
      calls.add(p);
      stop.complete();
      return {'status':'cancelling'};
    }
    if (p['action'] == 'save' && !stop.isCompleted) {
      calls.add(p);
      await stop.future;
      throw ApiError('VolumeCancelled: 体数据任务已取消。');
    }
    return super.postJson(path,p);
  }
}

Future<void> start(WidgetTester t, _PaperApi api, Widget child,
    {bool dark = false}) async {
  addTearDown(() async {
    await t.pumpWidget(const SizedBox.shrink());
    await t.pump();
    api.close();
    await t.binding.setSurfaceSize(null);
  });
  await t.binding.setSurfaceSize(const Size(1450, 903));
  await t.pumpWidget(MaterialApp(
      theme: dark ? ThemeData.dark() : ThemeData.light(),
      home: Scaffold(
          body: Builder(
              builder: (ctx) => TextButton(
                  onPressed: () =>
                      showDialog<Object>(context: ctx, builder: (_) => child),
                  child: const Text('open'))))));
  await t.tap(find.text('open'));
  await t.pumpAndSettle();
}

Future<void> click(WidgetTester t, String key, {bool settle = true}) async {
  final button = find.byKey(ValueKey(key));
  expect(button, findsOneWidget, reason: key);
  await t.ensureVisible(button);
  await t.tap(button);
  await t.pump();
  if (settle) {
    await t.pump(const Duration(milliseconds: 250));
    await t.pumpAndSettle();
  }
}

PublicationDialog page(_PaperApi api, {bool en = false}) => PublicationDialog(
    api: api,
    studio: true,
    english: en,
    project: 'p',
    record: record('a'),
    records: [record('a'), record('b')]);

StudioAction _action(WidgetTester t, String key) =>
    t.widget<StudioAction>(find.byKey(ValueKey(key)));

// Keep the controls in view while isolating changes to the pane layout.
Future<void> _resizeProof(WidgetTester t, double width) async {
  await t.binding.setSurfaceSize(Size(width, 1200));
  await t.pumpAndSettle();
  expect(t.takeException(), isNull, reason: 'Window width $width');
}

void main() {
  testWidgets('直接拖动图例、精确定位峰号，版本切换时不继承位置', (t) async {
    final api = _PaperApi()..objects=true;
    await start(t,api,page(api));
    final legend=find.byKey(const ValueKey('proof-move-legend'));
    final g=await t.startGesture(t.getCenter(legend));
    await g.moveBy(const Offset(80,88));
    await t.pump();
    await t.sendKeyEvent(LogicalKeyboardKey.escape);
    await g.up();
    await t.pumpAndSettle();
    expect(api.calls,hasLength(1));
    await t.drag(legend,const Offset(80,88));
    await t.pump(const Duration(milliseconds:260));
    await t.pumpAndSettle();
    expect(api.calls.length,2);
    expect(api.calls.last['options']['appearance']['placements']['legend'][1],greaterThan(.15));
    await t.sendKeyDownEvent(LogicalKeyboardKey.controlLeft);
    await t.sendKeyEvent(LogicalKeyboardKey.keyZ);
    await t.sendKeyUpEvent(LogicalKeyboardKey.controlLeft);
    await t.pump(const Duration(milliseconds:260));
    await t.pumpAndSettle();
    expect(api.calls.last['options']['appearance'],isNull);
    final peak=find.byKey(const ValueKey('proof-move-peak:4'));
    await t.tap(peak);
    await t.pump(const Duration(milliseconds:80));
    await t.tap(peak);
    await t.pumpAndSettle();
    await t.enterText(find.byKey(const ValueKey('proof-position-0')),'44');
    await t.enterText(find.byKey(const ValueKey('proof-position-1')),'60');
    await t.tap(find.text('确定'));
    await t.pumpAndSettle();
    await t.pump(const Duration(milliseconds:280));
    await t.pumpAndSettle();
    expect(api.calls.last['options']['appearance']['placements'],{'peak:4':[.44,.60]});
    await click(t,'print-record-b');
    expect(api.calls.last['options']['appearance'],isNull);
    expect(api.calls.last['results'],['b']);
  });
  testWidgets(
      'Workflow freezes the reviewed scope, starts only after confirmation and consumes one ticket',
      (t) async {
    final api = _PaperApi();
    const token = 'a';
    final review = {
      'project': 'p',
      'kind': 'workflow',
      'revision': token * 64,
      'name': 'Experiment',
      'samples': 2,
      'assets': 3,
      'options': {},
      'formats': ['HTML', 'ZIP'],
      'ranges': {},
      'results': [],
      'skipped': 1,
      'window': [12, 14],
      'axis': 'nm',
    };
    final config = {
      'group': 'batch',
      'operation': 'peaks',
      'formats': ['html'],
      'token': token * 64
    };
    final handles = <Future<Map?>>[];
    await start(
        t,
        api,
        Builder(
            builder: (ctx) => AlertDialog(
                content: TextButton(
                    key: const Key('export-workflow'),
                    onPressed: () => handles.add(PrintProof.workflow(
                        ctx, api, false, 'p', review, config)),
                    child: const Text('select')))));
    await click(t, 'export-workflow');
    expect(find.textContaining('12 – 14 nm'), findsOneWidget);
    expect(find.textContaining('1 份输入尚未完成'), findsOneWidget);
    await click(t, 'proof-cancel');
    expect(await handles.first, isNull);
    await t.binding.setSurfaceSize(const Size(683, 384));
    await click(t, 'export-workflow');
    (config['formats'] as List)[0] = 'pdf';
    await click(t, 'proof-confirm');
    expect((await handles.last)?['job'], 'confirmed');
    expect(api.calls.map((p) => p['action']),
        ['choose', 'discard', 'choose', 'save']);
    expect(api.calls.last['options'], {
      'group': 'batch',
      'operation': 'peaks',
      'formats': ['html']
    });
    expect(api.calls.last['revision'], token * 64);
    expect(api.calls.last.containsKey('path'), isFalse);
    expect(t.takeException(), isNull);
  });

  testWidgets('Last preview wins and each result owns its own style and data',
      (t) async {
    final api = _PaperApi();
    await start(t, api, page(api));
    expect(find.byType(ProofImage), findsOneWidget);
    api.blocker = Completer();
    await click(t, 'print-preset-180', settle: false);
    await t.pump(const Duration(milliseconds: 250));
    expect(api.calls.length, 2);
    await click(t, 'print-preset-170', settle: false);
    await t.pump(const Duration(milliseconds: 250));
    expect(
        t.widget<StudioAction>(find.byKey(const Key('print-save'))).onPressed,
        isNull);
    expect(api.calls.length, 2);
    api.blocker!.complete();
    await t.pumpAndSettle();
    expect(api.calls.last['options']['width'], 170);
    final preview = t.widget<ProofImage>(find.byType(ProofImage));
    expect(preview.width, 170);
    await click(t, 'print-object-curve-0');
    await click(t, 'print-ink-#D55E00');
    expect(api.calls.last['options']['appearance']['series']['0']['color'],
        '#D55E00');
    await click(t, 'print-undo');
    expect(api.calls.last['options']['appearance'], isNull);
    await click(t, 'print-redo');
    await click(t, 'print-record-b');
    expect(api.calls.last['results'], ['b']);
    expect(api.calls.last['options']['appearance'], isNull);
    expect(
        t.widget<StudioAction>(find.byKey(const Key('print-undo'))).onPressed,
        isNull);
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Pick a destination, cancel, fail, retry and confirm the exact reviewed model',
      (t) async {
    final api = _PaperApi()..cancel = true;
    await start(t, api, page(api));
    await click(t, 'print-save');
    expect(api.calls.last['action'], 'choose');
    api.cancel = false;
    await click(t, 'print-save');
    expect(find.text(savedPath), findsOneWidget);
    expect(find.textContaining('400 – 600 nm'), findsWidgets);
    await click(t, 'proof-cancel');
    expect(api.calls.last['action'], 'discard');
    expect(api.calls.where((r) => r['action'] == 'save'), isEmpty);
    api.fail = true;
    await click(t, 'print-save');
    await click(t, 'proof-confirm');
    expect(find.textContaining('disk full'), findsOneWidget);
    api.fail = false;
    await click(t, 'print-save');
    await click(t, 'proof-confirm');
    expect(api.calls.last['options'], api.calls.first['options']);
    expect(api.calls.last['ticket'], 'ticket');
    expect(api.calls.last.containsKey('path'), isFalse);
    expect(find.byType(PublicationDialog), findsNothing);
  });

  testWidgets('volume export can be interrupted and retried from a verified proof', (t) async {
    final api = _VolumePaper();
    final item = {...record('a'), 'operation': 'reciprocal_volume'};
    await start(t, api, PublicationDialog(api: api, studio: true, english: true,
        project: 'p', record: item, records:[item]));
    expect(api.calls.first['intent'], 'proof');
    await click(t, 'print-save');
    await click(t, 'proof-confirm', settle:false);
    await t.pump(const Duration(milliseconds:390));
    await t.pump();
    expect(api.calls.last['action'], 'save');
    final id = api.calls.last['run_id'];
    await click(t, 'volume-stop');
    expect(api.calls.singleWhere((p)=>p['action']=='cancel')['run_id'], id);
    expect(find.textContaining('Export cancelled.'),findsOneWidget);
    expect(find.byType(PublicationDialog), findsOneWidget);
    await click(t, 'print-save');
    await click(t, 'proof-confirm');
    expect(api.calls.last['run_id'], isNot(id));
    expect(find.byType(PublicationDialog), findsNothing);
    expect(t.takeException(), isNull);
  });

  testWidgets('Invalid width or unexpected version prevents export', (t) async {
    final api = _PaperApi();
    await start(t, api, page(api));
    await t.enterText(
        find.descendant(
            of: find.byKey(const Key('print-width-0')),
            matching: find.byType(TextField)),
        '12');
    await t.pumpAndSettle();
    expect(
        t.widget<StudioAction>(find.byKey(const Key('print-save'))).onPressed,
        isNull);
    api.wrong = true;
    await click(t, 'print-preset-180');
    expect(find.textContaining('版本不匹配'), findsOneWidget);
    expect(
        t.widget<StudioAction>(find.byKey(const Key('print-save'))).onPressed,
        isNull);
    expect(find.byType(ProofImage), findsNothing);
  });

  testWidgets('Report previews a verified figure, retries and reuses the same version',
      (t) async {
    final api = _PaperApi()..embedded = true;
    await start(t, api, StudioReport(
      api: api, sample: sample, active: 'b', methods: const {}, english: false,
    ));
    await click(t, 'report-active');
    await click(t, 'report-preview');
    final tile = find.text('查看引用图件');
    expect(tile.hitTestable(), findsOneWidget);
    api.wrong = true;
    await t.tap(tile);
    await t.pumpAndSettle();
    expect(t.takeException(), isNull);
    expect(find.textContaining('版本不匹配'), findsOneWidget);
    expect(find.byType(Image), findsNothing);
    api.wrong = false;
    await t.tap(find.text('重新加载图件'));
    await t.pumpAndSettle();
    expect(t.takeException(), isNull);
    expect(find.byType(Image), findsOneWidget);
    expect(api.calls.last['kind'], 'publication');
    expect(api.calls.last['results'], ['b']);
    final count = api.calls.length;
    await t.tap(tile);
    await t.pumpAndSettle();
    await t.tap(tile);
    await t.pumpAndSettle();
    expect(api.calls, hasLength(count));
    expect(find.byType(Image), findsOneWidget);
  });

  testWidgets('Restored draft pins the selected result, never a new version',
      (t) async {
    final api = _PaperApi();
    final root = Directory.systemTemp.createTempSync('report-fixture-');
    addTearDown(() => root.deleteSync(recursive: true));
    final project = sample;
    await start(
        t,
        api,
        StudioReport(
            api: api,
            sample: project,
            active: 'b',
            directory: root,
            methods: const {},
            english: false));
    await click(t, 'report-active');
    await t.enterText(find.byKey(const Key('report-title')), 'Quartz');
    await t.pump(const Duration(milliseconds: 500));
    await click(t, 'report-preview');
    expect(api.calls.last['results'], ['b']);
    await click(t, 'print-close');
    project['results'].insert(0, record('c'));
    await t.tap(find.text('open'));
    await t.pumpAndSettle();
    await click(t, 'report-preview');
    expect(api.calls.last['results'], ['b']);
    expect(api.calls.last['options']['title'], 'Quartz');
    await t.enterText(find.byKey(const Key('report-note')), 'updated');
    await t.pumpAndSettle();
    expect(
        t.widget<StudioAction>(find.byKey(const Key('report-save'))).onPressed,
        isNull);
    await click(t, 'report-preview');
    await click(t, 'report-save');
    expect(find.text(savedPath), findsOneWidget);
    await click(t, 'proof-confirm');
    expect(api.calls.last['results'], ['b']);
    expect(api.calls.last['options']['note'], 'updated');
    expect(find.byType(StudioReport), findsNothing);
  });

  for (final en in [false, true]) {
    testWidgets('Publication navigation follows the visible panes · $en',
        (t) async {
      final api = _PaperApi();
      await start(t, api, page(api, en: en));
      final back = find.text(en ? 'View page' : '查看画布');
      final axes = find.text(en ? 'Axes' : '轴与图例');
      final files = find.text(en ? 'Files' : '格式');
      final layer = find.byKey(const Key('print-object-axes'));
      final reverse = find.byKey(const Key('print-check-reverse'));

      // A wide dialog already shows both the layer tree and the proof.
      expect(layer.hitTestable(), findsOneWidget);
      expect(axes, findsNothing);
      expect(files, findsNothing);
      expect(back, findsNothing);
      expect(_action(t, 'print-undo').tip, contains(en ? 'undo' : '撤销'));
      expect(_action(t, 'print-redo').tip, contains(en ? 'redo' : '重做'));

      // At medium width the tree and controls share a pane.
      await _resizeProof(t, 960);
      expect(axes.hitTestable(), findsOneWidget);
      expect(files.hitTestable(), findsOneWidget);
      expect(back, findsNothing);
      await click(t, 'print-pane-1');
      await click(t, 'print-object-axes');
      expect(reverse, findsOneWidget);
      expect(_action(t, 'print-pane-2').selected, isTrue);
      await t.tap(find.text(en ? 'Page' : '版面'));
      await t.pumpAndSettle();
      expect(find.byKey(const Key('print-preset-85')), findsOneWidget);

      // In a compact dialog the properties must lead back to the proof.
      await _resizeProof(t, 720);
      await click(t, 'print-pane-2');
      await t.tap(axes);
      await t.pumpAndSettle();
      expect(reverse, findsOneWidget);
      expect(back.hitTestable(), findsOneWidget);
      await t.tap(back);
      await t.pumpAndSettle();
      expect(_action(t, 'print-pane-0').selected, isTrue);
      await _resizeProof(t, 1450);
      expect(layer.hitTestable(), findsOneWidget);
      expect(axes, findsNothing);
      expect(files, findsNothing);
      expect(back, findsNothing);
      expect(api.calls.single['action'], 'preview');
    });

    testWidgets('Report navigation and review follow the current draft · $en',
        (t) async {
      final api = _PaperApi();
      await start(
          t,
          api,
          StudioReport(
              api: api,
              sample: sample,
              active: 'a',
              english: en,
              methods: const {}));
      final back = find.text(en ? 'Back to preview' : '返回预览');
      expect(back, findsNothing);
      expect(_action(t, 'report-save').onPressed, isNull);
      expect(_action(t, 'report-save').tip, contains(en ? 'Review' : '核对版本'));
      await t.tap(find.text(en ? 'None' : '清空'));
      await t.pumpAndSettle();
      for (final key in ['report-preview', 'report-save']) {
        expect(_action(t, key).onPressed, isNull);
        expect(_action(t, key).tip, contains(en ? 'at least one' : '至少一项'));
      }
      expect(api.calls, isEmpty);
      await click(t, 'report-active');
      await click(t, 'report-preview');
      expect(api.calls.single['results'], ['a']);
      expect(_action(t, 'report-save').onPressed, isNotNull);

      await _resizeProof(t, 960);
      await click(t, 'print-pane-2');
      expect(find.byKey(const Key('report-title')), findsOneWidget);
      expect(back, findsNothing);
      await _resizeProof(t, 720);
      await click(t, 'print-pane-2');
      await t.enterText(find.byKey(const Key('report-title')), 'New draft');
      await t.pump(const Duration(milliseconds: 400));
      expect(_action(t, 'report-save').onPressed, isNull);
      expect(back.hitTestable(), findsOneWidget);
      await t.tap(back);
      await t.pumpAndSettle();
      expect(_action(t, 'print-pane-0').selected, isTrue);
      expect(find.text('New draft'), findsWidgets);
      await click(t, 'report-preview');
      expect(api.calls.last['options']['title'], 'New draft');
      expect(_action(t, 'report-save').onPressed, isNotNull);
      await _resizeProof(t, 1450);
      expect(back, findsNothing);
      expect(api.calls.map((p) => p['action']), ['preview', 'preview']);
    });
  }

  testWidgets('Panel export requires two results and a current preview',
      (t) async {
    final api = _PaperApi();
    await start(
        t,
        api,
        FigurePanels(
            api: api,
            project: 'p',
            initial: 'a',
            studio: true,
            records: sample['results'],
            assets: sample['assets'],
            methods: const {'peaks': '找峰'}));
    expect(find.textContaining('至少选择 2 项归档结果才能预览'), findsOneWidget);
    for (final key in ['plate-preview', 'plate-export']) {
      expect(_action(t, key).onPressed, isNull);
      expect(_action(t, key).tip, contains('至少选择 2 项'));
    }
    await click(t, 'result-b');
    expect(_action(t, 'plate-preview').onPressed, isNotNull);
    expect(_action(t, 'plate-export').onPressed, isNull);
    expect(_action(t, 'plate-export').tip, contains('预览排版'));
    expect(api.calls, isEmpty);

    await click(t, 'plate-preview');
    expect(find.textContaining('修改版式后请重新预览'), findsOneWidget);
    expect(_action(t, 'plate-export').onPressed, isNotNull);
    expect(api.calls.single['options']['width'], 180);
    await t.tap(find.widgetWithText(ActionChip, '单栏'));
    await t.pumpAndSettle();
    expect(_action(t, 'plate-export').onPressed, isNull);
    expect(find.byType(ProofImage), findsNothing);
    expect(api.calls, hasLength(1));

    await click(t, 'plate-preview');
    expect(api.calls.last['options']['width'], 85);
    expect(_action(t, 'plate-export').onPressed, isNotNull);
    await click(t, 'plate-export');
    await click(t, 'proof-confirm');
    expect(api.calls.map((p) => p['action']),
        ['preview', 'preview', 'choose', 'save']);
    expect(api.calls.last['options'], api.calls[1]['options']);
    expect(t.takeException(), isNull);
  });

  for (final mode in ['single', 'plate', 'report']) {
    for (final en in [false, true]) {
      testWidgets('Proof $mode remains accessible at high DPI · $en',
          (t) async {
        final api = _PaperApi();
        final child = switch (mode) {
          'single' => page(api, en: en),
          'plate' => FigurePanels(
              api: api,
              project: 'p',
              initial: 'a',
              studio: true,
              english: en,
              records: sample['results'],
              assets: sample['assets'],
              methods: const {'peaks': 'Find peaks'}),
          _ => StudioReport(
              api: api,
              sample: sample,
              methods: const {},
              english: en,
              active: 'a')
        };
        await start(t, api, child, dark: en);
        if (mode == 'plate') {
          await click(t, 'result-b');
          await click(t, 'plate-preview');
        }
        if (mode == 'report') await click(t, 'report-preview');
        final action = {
          'single': 'print-save',
          'plate': 'plate-export',
          'report': 'report-save'
        }[mode]!;
        for (final display in [
          const Size(1366, 768),
          const Size(1920, 1080),
          const Size(2560, 1440)
        ]) {
          for (final scale in [1.0, 1.25, 1.5, 2.0]) {
            final size = display / scale;
            await t.binding.setSurfaceSize(size);
            await t.pumpAndSettle();
            expect(t.takeException(), isNull, reason: '$display at $scale');
            expect(find.byKey(ValueKey(action)).hitTestable(), findsOneWidget);
            if (size.width < 770) {
              await click(t, 'print-pane-1');
              await click(t, 'print-pane-2');
              await click(t, 'print-pane-0');
              await click(t, action);
              expect(find.byKey(const Key('proof-confirm')).hitTestable(),
                  findsOneWidget);
              await click(t, 'proof-cancel');
            }
          }
        }
      });
    }
  }
}
