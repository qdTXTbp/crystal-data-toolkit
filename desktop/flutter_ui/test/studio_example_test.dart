import 'dart:convert';
import 'package:flutter/widgets.dart' show Key;
import 'package:crystal_ui/ui/spectrum_document.dart'
    show JsonMap, SpectrumDocument;
import 'package:crystal_ui/ui/projects.dart';
import 'package:crystal_ui/ui/spectrum_view.dart';
import 'package:flutter_test/flutter_test.dart';
import 'studio_workflow_test.dart' show StudioApi, start, click;

class _ExampleApi extends StudioApi {
  bool opened = false;

  @override
  Future<dynamic> getJson(String path) async {
    final response = await super.getJson(path);
    if (opened && Uri.parse(path).path == '/api/desktop/project') {
      response['tutorial'] = {
        'kind': 'raman',
        'step': 1,
        'asset': 'a',
        'result': 'example-answer'
      };
    }
    return response;
  }

  @override
  Future<dynamic> postJson(String path, JsonMap request) async {
    if (path.endsWith('/project/tutorial')) {
      expect(request, {'kind': 'raman', 'action': 'start'});
      opened = true;
      empty = false;
      return {'project': 'p'};
    }
    return super.postJson(path, request);
  }
}

void main() {
  test(
      'Copying a preview is atomic and never merges an unrelated seed or channel',
      () async {
    final api = StudioApi();
    final doc =
        SpectrumDocument(api: api, project: 'p', asset: api.files.first);
    addTearDown(() {
      doc.dispose();
      api.close();
    });
    await doc.open();
    doc.choose('fit');
    doc.setRange(420, 490);
    await doc.calculate();
    final earlier = doc.task!;
    final before = jsonEncode(doc.options);
    doc.setRange(405, 555);
    doc.configure({
      'initial_peaks': [
        {'center': 466, 'fixed': true}
      ],
      'share_eta': true
    });
    final changed = jsonEncode(doc.options);
    expect(doc.copyPreview(earlier), isTrue);
    expect(jsonEncode(doc.options), before);
    expect(doc.range, (420, 490));
    expect(doc.preview, isNull);
    doc.history(false);
    expect(jsonEncode(doc.options), changed);
    expect(doc.range, (405, 555));
    earlier.parameters['source']['sha256'] = 'b' * 64;
    expect(doc.copyPreview(earlier), isFalse);
    expect(doc.original!.source['sha256'], 'a' * 64);
    expect(jsonEncode(doc.options), changed);
    earlier.parameters['source']['sha256'] = 'a' * 64;
    earlier.parameters['source']['parent_sha256'] = 'x' * 64;
    expect(doc.copyPreview(earlier), isFalse);
    expect(doc.range, (405, 555));
  });

  testWidgets('Unwritable off-screen drafts are named before a library switch',
      (t) async {
    final api = StudioApi();
    await start(t, api);
    final doc = t.widget<SpectrumView>(find.byType(SpectrumView)).doc;
    doc.draftFile = null;
    doc.setRange(411, 489);
    await click(t, 'sample-source-b');
    await t.tap(find.byTooltip('工具与设置'));
    await t.pumpAndSettle();
    await t.tap(find.text('数据目录').last);
    await t.pumpAndSettle();
    expect(find.textContaining('p / signal.csv · a'), findsOneWidget);
    await t.tap(find.text('返回工作台').last);
    await t.pumpAndSettle();
    await click(t, 'sample-source-a');
    expect(doc.range, (411, 489));
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'The lesson points to the actual preview, apply and archive buttons',
      (t) async {
    final api = _ExampleApi()..empty = true;
    await start(t, api);
    final state = t.state<ProjectsState>(find.byType(ProjectsDialog));
    await state.runStudio('example.raman');
    await t.pumpAndSettle();
    final doc = t.widget<SpectrumView>(find.byType(SpectrumView)).doc;
    expect(doc.asset['id'], 'a');
    await click(t, 'example-next');
    expect(doc.options['baseline'], 'linear');
    expect(find.byKey(const Key('example-next')), findsNothing);
    expect(find.text('底栏 · 预览'), findsOneWidget);
    await click(t, 'run-spectrum.preview');
    expect(api.calls.last['action'], 'preview');
    expect(api.calls.last['options'], isNot(contains('anchors')));
    expect(doc.canApply, isTrue);
    await click(t, 'run-spectrum.apply');
    expect(doc.canArchive, isTrue);
    await click(t, 'run-peaks');
    expect(doc.preparation, isNotNull);
    await click(t, 'run-spectrum.preview');
    expect(api.calls.last['operation'], 'peaks');
    expect(
        api.calls.last['preparation']['options'], isNot(contains('anchors')));
    await click(t, 'run-spectrum.apply');
    expect(api.results, isEmpty);
    await click(t, 'run-spectrum.archive');
    expect(api.results.single['id'], 'result-1');
    expect(api.results.single['operation'], 'peaks');
    expect(find.text('8 / 8'), findsOneWidget);
    expect(find.text('已建立自己的峰表'), findsOneWidget);
    expect(t.takeException(), isNull);
  });

  testWidgets('The Raman lesson never suggests changing baselines during a fit', (t) async {
    final api = _ExampleApi()..empty = true;
    await start(t, api);
    final state = t.state<ProjectsState>(find.byType(ProjectsDialog));
    await state.runStudio('example.raman');
    await t.pumpAndSettle();
    final doc = t.widget<SpectrumView>(find.byType(SpectrumView)).doc;
    await click(t, 'run-fit');
    expect(doc.operation, 'fit');
    expect(find.text('分峰拟合中 · 引导已暂停'), findsOneWidget);
    expect(find.byKey(const Key('example-next')), findsNothing);
    expect(find.text('设置端点基线'), findsNothing);
    await click(t, 'lesson-open');
    expect(find.textContaining('切回预处理'), findsOneWidget);
    expect(find.byKey(const Key('lesson-continue')), findsNothing);
    expect(doc.operation, 'fit');
    await t.tap(find.text('返回工作台'));
    await t.pumpAndSettle();
    await click(t, 'run-preprocess');
    expect(find.text('底栏 · 预览'), findsOneWidget);
  });

  testWidgets(
      'Switch back to endpoint baseline after editing anchors and undo without losing points',
      (t) async {
    final api = StudioApi();
    await start(t, api);
    final state = t.state<ProjectsState>(find.byType(ProjectsDialog));
    final doc = t.widget<SpectrumView>(find.byType(SpectrumView)).doc;
    const anchors = [
      [400, 1],
      [500, 2],
      [600, 1]
    ];
    doc.choose('preprocess',
        overrides: {'baseline': 'anchors', 'anchors': anchors});
    await t.pumpAndSettle();
    await state.runStudio('spectrum.baseline');
    await t.pumpAndSettle();
    expect(doc.options, isNot(contains('anchors')));
    expect(doc.options['baseline'], 'linear');
    await state.runStudio('spectrum.undo');
    await t.pumpAndSettle();
    expect(doc.options['anchors'], anchors);
    expect(doc.options['baseline'], 'anchors');
    await state.runStudio('spectrum.redo');
    await t.pumpAndSettle();
    expect(doc.options, isNot(contains('anchors')));
    expect(t.takeException(), isNull);
  });
}
