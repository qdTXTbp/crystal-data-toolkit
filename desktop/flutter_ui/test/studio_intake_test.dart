import 'dart:async';
import 'dart:io';
import 'package:crystal_ui/ui/projects.dart';
import 'package:crystal_ui/ui/research_dialog.dart';
import 'package:crystal_ui/ui/studio_intake.dart';
import 'package:crystal_ui/ui/studio_sources.dart' show sourceIcon;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'studio_workflow_test.dart' show StudioApi, start, click;

const _digest =
    '0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef';

class _Intake extends StudioApi {
  final submissions = <Map>[];
  bool changed = false, irregular = false;
  final inspected = <String>[];
  final choices = <String, Map<String, dynamic>>{};
  final photos = <Map>[];
  final research = <Map>[];
  int automaticPicks = 0;

  String _hash(String path) =>
      choices.keys.toList().indexOf(path) > 0 ? 'f' * 64 : _digest;

  @override
  Future<dynamic> getJson(String path) async {
    if (path == '/api/pick?kind=project_auto') {
      automaticPicks++;
      return {'paths': choices.keys.toList()};
    }
    return super.getJson(path);
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path.endsWith('/gemology/microscopy')) {
      photos.add(body);
      return {
        'photo_sha256': changed ? 'b' * 64 : _digest,
        'photo_name': inputName(body['photo']),
        'image':
            'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=',
        'width': 1,
        'height': 1,
      };
    }
    if (path.endsWith('/research')) {
      research.add(body);
      return {
        'sha256': _digest,
        'manual': true,
        'columns': ['Fe', 'Ga']
      };
    }
    if (path.endsWith('/documents/inspect')) {
      final mode = body['mode'] as String;
      inspected.add(mode);
      final filename = body['path'] as String;
      final hint = choices[filename];
      final columns = switch (hint?['reason']) {
        'scientific_table'
            when hint?['charts']?.contains('sample_map') == true =>
          ['编号', '经度', '纬度', 'E_m', 'N_m', '层位', '浓度_ppm'],
        'scientific_table' => ['Fe', 'Ga'],
        'inverse_cm' => ['波数(cm⁻¹)', '强度'],
        'conflict' => ['拉曼位移(nm)', '强度'],
        'raman' => ['拉曼位移(cm⁻¹)', '强度'],
        'infrared' => ['红外波数(cm⁻¹)', '吸光度'],
        _ => ['波数', '强度']
      };
      final row = columns.length > 2
          ? ['T01', '102', '25', '0', '0', '表层', '10']
          : ['370', hint == null ? '' : '20'];
      return <String, dynamic>{
        if (mode == 'identify') 'advice': hint,
        'name': inputName(filename),
        'sha256': changed && mode == 'table' ? 'b' * 64 : _hash(filename),
        'source_lines': [
          [1, columns.join(',')],
          [2, row.join(',')]
        ],
        'rows': [
          [1, columns],
          [2, row]
        ],
        'size': 44,
        'encoding': 'UTF-8',
        'width': columns.length,
        'count': 3,
        'labels': columns,
        'columns': [
          for (final value in row)
            {
              'numeric': double.tryParse(value) == null ? 0 : 2,
              'blank': value.isEmpty ? 1 : 0
            }
        ],
        'blanks': row.where((value) => value.isEmpty).length,
        'nonfinite': 0,
        'irregular': irregular
            ? [
                {'line': 2, 'columns': 1}
              ]
            : []
      };
    }
    if (path.endsWith('/project/import')) {
      submissions.add(body);
      final added = <Map<String, dynamic>>[];
      if (choices.isNotEmpty) {
        for (final name in body['paths']) {
          added.add({
            'id': 'table-${files.length + added.length}',
            'name': inputName(name),
            'kind': body['kind'],
            'sha256': _hash(name),
            'project': body['project'],
            'metadata': <String, dynamic>{
              'columns': ['Fe', 'Ga']
            },
          });
        }
        files.addAll(added);
      }
      return {'added': added, 'errors': []};
    }
    return super.postJson(path, body);
  }
}

const _elements = {
  'kind': 'table',
  'reason': 'scientific_table',
  'header': true,
  'charts': ['element_screen'],
  'options': ['table', 'ir', 'raman', 'uvvis', 'xrd'],
};
const _photo = {
  'kind': 'photo',
  'reason': 'image',
  'options': ['photo']
};

// The project progress bar remains active behind the modal during review.
Future<void> _press(WidgetTester t, Finder target) async {
  expect(target, findsOneWidget);
  await t.ensureVisible(target);
  await t.pump();
  await t.tap(target);
  await t.pump();
  await t.pump(const Duration(milliseconds: 450));
  await t.pump(const Duration(milliseconds: 450));
}

Finder _key(String key) => find.byKey(ValueKey(key));
bool _selected(WidgetTester t, String key) =>
    t.widget<ChoiceChip>(_key(key)).selected;
bool _hasHeader(WidgetTester t) =>
    t.widget<CheckboxListTile>(_key('import-header')).value == true;
bool _canAccept(WidgetTester t) =>
    t.widget<FilledButton>(_key('confirm-drop')).onPressed != null;

Future<void> _auto(WidgetTester t, _Intake api) async {
  final before = api.automaticPicks;
  await _press(t, find.text('导入数据').hitTestable().first);
  await _press(t, _key('import-kind-auto'));
  expect(api.automaticPicks, before + 1);
  expect(find.byType(DropReview),
      api.choices.isEmpty ? findsNothing : findsOneWidget);
}

void main() {
  testWidgets(
      'Automatic import opens the selected chart for the reviewed asset',
      (t) async {
    const path = r'F:\合成\成分.csv';
    final api = _Intake()..choices[path] = _elements;
    await start(t, api);
    await _auto(t, api);
    expect(api.inspected, ['identify']);
    expect(_selected(t, 'drop-table'), isTrue);
    expect(_selected(t, 'suggest-chart-element_screen'), isTrue);
    expect(api.submissions, isEmpty);
    await _press(t, _key('confirm-drop'));
    expect(_hasHeader(t), isTrue);
    expect(find.textContaining('Fe  │  Ga'), findsOneWidget);
    expect(api.research, isEmpty);
    await _press(t, _key('import-table-accept'));
    expect(api.inspected, ['identify', 'table']);
    final request = api.submissions.single;
    expect(request['reviewed_files'], {path: _digest});
    expect(request['table_selections'][path]['header'], isTrue);
    expect(api.research.single, {
      'action': 'fields',
      'project': 'p',
      'asset': api.files.last['id'],
      'operation': 'element_screen',
    });
    final dialog = find.byType(ResearchDialog);
    expect(dialog, findsOneWidget);
    await _press(
        t, find.descendant(of: dialog, matching: find.byIcon(Icons.close)));
    expect(dialog, findsNothing);
    expect(t.takeException(), isNull);
  });

  for (final override in ['switch', 'header', 'only']) {
    testWidgets('Manual $override suppresses automatic plotting', (t) async {
      const path = 'elements.csv';
      final api = _Intake()..choices[path] = _elements;
      await start(t, api);
      await _auto(t, api);
      if (override == 'switch') {
        await _press(t, _key('drop-ir'));
        expect(_selected(t, 'drop-ir'), isTrue);
        expect(_key('suggest-chart-element_screen'), findsNothing);
        await _press(t, _key('drop-table'));
        expect(_selected(t, 'suggest-chart-element_screen'), isFalse);
      } else if (override == 'only') {
        await _press(t, find.text('仅导入'));
        expect(_selected(t, 'suggest-chart-element_screen'), isFalse);
      }
      await _press(t, _key('confirm-drop'));
      expect(_hasHeader(t), isTrue);
      if (override == 'header') await _press(t, _key('import-header'));
      await _press(t, _key('import-table-accept'));
      final request = api.submissions.single;
      expect(request['kind'], 'table');
      expect(request['table_selections'][path]['header'], override != 'header');
      expect(api.research, isEmpty);
      expect(find.byType(ResearchDialog), findsNothing);
      expect(t.takeException(), isNull);
    });
  }

  testWidgets('Shared units and conflicting headers require a manual choice',
      (t) async {
    final api = _Intake();
    await start(t, api);
    for (final ambiguous in [true, false]) {
      api.choices['unknown.csv'] = {
        'kind': null,
        'reason': ambiguous ? 'inverse_cm' : 'conflict',
        'options': [
          'raman',
          'ir',
          'table',
          if (!ambiguous) ...['xrd', 'uvvis']
        ],
        'header': ambiguous,
      };
      await _auto(t, api);
      expect(find.textContaining(ambiguous ? '请确认测量技术' : '表头和单位冲突'),
          findsOneWidget);
      expect(_canAccept(t), isFalse);
      expect(_key('drop-xrd'), ambiguous ? findsNothing : findsOneWidget);
      for (final kind in ['ir', 'raman', 'table']) {
        expect(_selected(t, 'drop-$kind'), isFalse);
      }
      await _press(t, _key('drop-table'));
      expect(_canAccept(t), isTrue);
      await _press(t, _key('confirm-drop'));
      expect(_hasHeader(t), ambiguous);
      await _press(t, find.text('取消').last);
      expect(api.submissions, isEmpty);
    }
    expect(api.inspected, ['identify', 'table', 'identify', 'table']);
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Identical chart matches across files still require per-table review',
      (t) async {
    final api = _Intake()
      ..choices['a.csv'] = _elements
      ..choices['b.csv'] = _elements;
    await start(t, api);
    await _auto(t, api);
    expect(_selected(t, 'drop-table'), isTrue);
    expect(_key('suggest-chart-element_screen'), findsNothing);
    expect(find.text('导入后打开'), findsNothing);
    await _press(t, _key('confirm-drop'));
    expect(_hasHeader(t), isFalse);
    await _press(t, _key('import-header'));
    await _press(t, _key('import-table-accept'));
    expect(api.submissions, isEmpty);
    expect(_hasHeader(t), isFalse);
    await _press(t, _key('import-table-accept'));
    final request = api.submissions.single;
    expect(request['paths'], ['a.csv', 'b.csv']);
    expect(request['reviewed_files'], {'a.csv': _digest, 'b.csv': 'f' * 64});
    expect(request['table_selections']['a.csv']['header'], isTrue);
    expect(request['table_selections']['b.csv']['header'], isFalse);
    expect(api.inspected, ['identify', 'identify', 'table', 'table']);
    expect(api.research, isEmpty);
    expect(t.takeException(), isNull);
  });

  testWidgets('Multiple plausible figures require an explicit method selection',
      (t) async {
    final api = _Intake()
      ..choices['分层采样.csv'] = {
        ..._elements,
        'charts': ['sample_map', 'kriging', 'sample_map', 'unknown'],
      };
    await start(t, api);
    await _auto(t, api);
    expect(_selected(t, 'drop-table'), isTrue);
    expect(_selected(t, 'suggest-chart-sample_map'), isFalse);
    expect(_selected(t, 'suggest-chart-kriging'), isFalse);
    expect(_key('suggest-chart-unknown'), findsNothing);
    await _press(t, _key('suggest-chart-kriging'));
    expect(_selected(t, 'suggest-chart-kriging'), isTrue);
    await _press(t, _key('suggest-chart-sample_map'));
    expect(_selected(t, 'suggest-chart-kriging'), isFalse);
    await _press(t, _key('confirm-drop'));
    expect(_hasHeader(t), isTrue);
    await _press(t, _key('import-table-accept'));
    expect(api.research.single['operation'], 'sample_map');
    expect(api.research.single['asset'], api.files.last['id']);
    expect(find.byType(ResearchDialog), findsOneWidget);
    expect(t.takeException(), isNull);
  });

  testWidgets('Cancelling the picker or a mixed selection imports nothing',
      (t) async {
    final api = _Intake();
    await start(t, api);
    await _auto(t, api);
    expect(api.inspected, isEmpty);
    api.choices['first.csv'] = {'kind': 'raman', 'reason': 'raman'};
    api.choices['last.csv'] = {'kind': 'ir', 'reason': 'infrared'};
    await _auto(t, api);
    expect(api.inspected, ['identify', 'identify']);
    expect(_canAccept(t), isFalse);
    expect(find.textContaining('请分批导入'), findsOneWidget);
    await _press(t, find.text('取消').last);
    expect(api.submissions, isEmpty);
    expect(t.takeException(), isNull);
  });

  testWidgets('Photograph opens a separate preview and never saves on close',
      (t) async {
    const path = 'microscope.png';
    final api = _Intake()..choices[path] = _photo;
    await start(t, api);
    await _auto(t, api);
    expect(find.text('预览照片'), findsOneWidget);
    expect(_key('drop-table'), findsNothing);
    expect(api.photos, isEmpty);
    await _press(t, _key('confirm-drop'));
    expect(find.textContaining('microscope.png · 1 × 1 px'), findsOneWidget);
    expect(_key('micro-import-save'), findsOneWidget);
    await _press(t, _key('micro-import-close'));
    expect(api.photos.single, {'action': 'inspect', 'photo': path});
    expect(api.submissions, isEmpty);
    api.changed = true;
    await _auto(t, api);
    await _press(t, _key('confirm-drop'));
    expect(find.textContaining('照片已变化'), findsWidgets);
    expect(_key('micro-import-save'), findsNothing);
    expect(api.photos.map((p) => p['action']), ['inspect', 'inspect']);
    expect(api.submissions, isEmpty);
    expect(t.takeException(), isNull);
  });

  for (final role in ['Z', '误差']) {
    testWidgets('Three-column preset keeps explicit units and header · $role',
        (t) async {
      await t.binding.setSurfaceSize(const Size(1024, 760));
      addTearDown(() => t.binding.setSurfaceSize(null));
      Map? result;
      await t.pumpWidget(MaterialApp(
          home: Scaffold(
              body: Builder(
                  builder: (ctx) => TextButton(
                      onPressed: () async {
                        result = await showDialog<Map>(
                            context: ctx,
                            builder: (_) => TableLayoutReview({
                                  'name': 'points.csv',
                                  'sha256': _digest,
                                  'irregular': [],
                                  'columns': List.filled(
                                      3, {'numeric': 2, 'blank': 0}),
                                  'labels': ['x', 'y', 'value'],
                                  'count': 3,
                                  'width': 3,
                                  'encoding': 'UTF-8',
                                  'blanks': 0,
                                  'nonfinite': 0
                                }, english: false));
                      },
                      child: const Text('Open'))))));
      await t.tap(find.text('Open'));
      await t.pumpAndSettle();
      expect(find.textContaining('x  │  y  │  value'), findsOneWidget);
      await click(t, 'import-header');
      await t.enterText(find.byKey(const ValueKey('import-unit-0')), 'μm');
      await click(t, 'import-layout-$role');
      expect(find.byKey(const ValueKey('import-layout-误差')), findsNothing);
      expect(find.byKey(const ValueKey('import-layout-Z')), findsNothing);
      await click(t, 'import-table-accept');
      expect(result!['header'], isTrue);
      expect(result!['columns'], [
        {'role': 'X', 'unit': 'μm'},
        {'role': 'Y', 'unit': ''},
        {'role': role, 'unit': ''}
      ]);
    });
  }

  test('Suffix limits the available readers without choosing physical units',
      () {
    expect(compatibleInputs('β.000001'), containsAll(['raman', 'ir', 'uvvis']));
    expect(compatibleInputs('β.0000001'), isEmpty);
    expect(compatibleInputs('s.CIF2'), {'structure'});
    expect(compatibleInputs('s.RAW'), {'xrd'});
    expect(compatibleInputs('s.csv.exe'), isEmpty);
    expect(compatibleInputs('S.DPT'), containsAll(['raman', 'ir', 'table']));
    expect(compatibleInputs('S.unknown'), isEmpty);
  });
  testWidgets(
      'A Windows drop routes one real local path to review only; Cancel is non-destructive',
      (t) async {
    final api = _Intake();
    final root = await start(t, api);
    final path = File('${root.path}/测试.csv')..writeAsStringSync('波数,强度\n370,');
    const codec = StandardMethodCodec();
    bool replied = false;
    await t.runAsync(() async {
      unawaited(t.binding.defaultBinaryMessenger.handlePlatformMessage(
          'crystal/workspace',
          codec.encodeMethodCall(MethodCall('dropFiles', {
            'count': 1,
            'paths': [path.path]
          })), (r) {
        codec.decodeEnvelope(r!);
        replied = true;
      }));
      // Wait for the file-type check and packet to reach Flutter.
      for (int i = 0;
          i < 50 && t.binding.hasScheduledFrame == false && !replied;
          i++) {
        await Future<void>.delayed(const Duration(milliseconds: 10));
      }
    });
    await t.pumpAndSettle();
    expect(find.byType(DropReview), findsOneWidget);
    expect(api.submissions, isEmpty);
    await t.tap(find.text('取消').last);
    await t.pumpAndSettle();
    await t.runAsync(() async {
      await Future<void>.delayed(Duration.zero);
    });
    expect(api.submissions, isEmpty);
    expect(replied, isTrue);
    expect(path.readAsStringSync(), '波数,强度\n370,');
  });
  testWidgets('Compact English import keeps the format notes reachable',
      (t) async {
    final api = _Intake()..language = 'en';
    await start(t, api, size: const Size(683, 384), dark: true);
    final work = t.state<ProjectsState>(find.byType(ProjectsDialog));
    final task = work.importToSample();
    await t.pump();
    await t.pump(const Duration(milliseconds: 400));
    final dialog = find.byType(SimpleDialog);
    Finder text(String label) =>
        find.descendant(of: dialog, matching: find.text(label));
    Future<void> tapLabel(String label) async {
      final target = text(label);
      await t.ensureVisible(target);
      await t.pump();
      await t.tap(target);
      await t.pump();
      await t.pump(const Duration(milliseconds: 400));
    }

    expect(text('Raman · cm⁻¹'), findsOneWidget);
    expect(text('Powder XRD · 2θ (°)'), findsOneWidget);
    expect(text('粉末 XRD · 2θ (°)'), findsNothing);
    expect(text('格式与限制'), findsNothing);
    await tapLabel('Formats and limits');
    expect(
        find.descendant(
            of: dialog, matching: find.textContaining('Binary vendor RAW')),
        findsOneWidget);
    await tapLabel('Cancel');
    await task;
    expect(dialog, findsNothing);
    expect(api.submissions, isEmpty);
    expect(t.takeException(), isNull);
  });

  for (final lang in ['zh', 'en']) {
    testWidgets(
        'Table roles, hash, raw and parsed values are reviewed before import · $lang',
        (t) async {
      final api = _Intake()..language = lang;
      await start(t, api, size: const Size(683, 384), dark: lang == 'en');
      final work = t.state<ProjectsState>(find.byType(ProjectsDialog));
      const path = r'F:\合成\样品一.CSV';
      final response = work.reviewDrop([path]);
      await t.pumpAndSettle();
      expect(find.byType(DropReview), findsOneWidget);
      expect(
          t
              .widget<FilledButton>(find.byKey(const Key('confirm-drop')))
              .onPressed,
          isNull);
      for (final kind in compatibleInputs(path)) {
        final chip = t.widget<ChoiceChip>(find.byKey(ValueKey('drop-$kind')));
        expect((chip.avatar as Icon).icon, sourceIcon(kind));
      }
      await click(t, 'drop-table');
      await click(t, 'confirm-drop');
      expect(api.inspected, ['text', 'table']);
      expect(find.byType(TableLayoutReview), findsOneWidget);
      expect(api.submissions, isEmpty);
      await click(t, 'import-header');
      final first = find.byKey(const Key('import-role-0'));
      await t.ensureVisible(first);
      await t.pumpAndSettle();
      await t.tap(find.descendant(
          of: first, matching: find.byType(DropdownButton<String>)));
      await t.pumpAndSettle();
      await t.tap(find.text('X').last);
      await t.pumpAndSettle();
      await t.enterText(find.byKey(const Key('import-unit-0')), 'cm⁻¹');
      await t.pumpAndSettle();
      await click(t, 'import-table-accept');
      await response;
      final request = api.submissions.single;
      expect(request['paths'], [path]);
      expect(request['kind'], 'table');
      expect(request['project'], 'p');
      expect(request['reviewed_files'], {path: _digest});
      final layout = request['table_selections'][path];
      expect(layout['sha256'], _digest);
      expect(layout['header'], isTrue);
      expect(layout['columns'][0], {'role': 'X', 'unit': 'cm⁻¹'});
      expect(t.takeException(), isNull);
    });
  }
  testWidgets('A saved reference must retain the preview digest through intake',
      (t) async {
    final api = _Intake();
    await start(t, api);
    final work = t.state<ProjectsState>(find.byType(ProjectsDialog));
    for (final hash in ['b' * 64, _digest]) {
      final review = work.reviewDrop(['record.csv'], expectedSha256: hash);
      await t.pumpAndSettle();
      expect(find.text('文件识别与制图'), findsOneWidget);
      final error = find.textContaining('文件与参考库预览不一致');
      if (hash != _digest) {
        expect(error, findsOneWidget);
        expect(
            t
                .widget<FilledButton>(find.byKey(const Key('confirm-drop')))
                .onPressed,
            isNull);
      } else {
        expect(error, findsNothing);
        expect(find.byKey(const Key('drop-table')), findsOneWidget);
      }
      await t.tap(find.text('取消').last);
      await t.pumpAndSettle();
      await review;
      expect(api.submissions, isEmpty);
    }
  });

  testWidgets('No inference, partial drop or commit on changed content',
      (t) async {
    final api = _Intake();
    await start(t, api);
    final work = t.state<ProjectsState>(find.byType(ProjectsDialog));
    for (final names in [
      ['t.jpg', 't.csv'],
      ['test.opus', 't.exe'],
      ['A.jpg', 'B.jpg']
    ]) {
      final review = work.reviewDrop(names);
      await t.pumpAndSettle();
      expect(
          t
              .widget<FilledButton>(find.byKey(const Key('confirm-drop')))
              .onPressed,
          isNull);
      await t.tap(find.text('取消').last);
      await t.pumpAndSettle();
      await review;
    }
    api.changed = true;
    final review = work.reviewDrop(['new.csv']);
    await t.pumpAndSettle();
    await click(t, 'drop-table');
    await click(t, 'confirm-drop');
    await review;
    expect(api.submissions, isEmpty);
    expect(find.textContaining('文件内容已改变'), findsWidgets);
  });
}
