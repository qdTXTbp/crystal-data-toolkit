import 'dart:async';
import 'dart:io';
import 'package:crystal_ui/ui/projects.dart';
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
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path.endsWith('/documents/inspect')) {
      final mode = body['mode'] as String;
      inspected.add(mode);
      return <String, dynamic>{
        'name': inputName(body['path']),
        'sha256': changed && mode == 'table' ? 'b' * 64 : _digest,
        'source_lines': [
          [1, '波数,强度'],
          [2, '370,']
        ],
        'rows': [
          [
            1,
            ['波数', '强度']
          ],
          [
            2,
            ['370', '']
          ]
        ],
        'size': 44,
        'encoding': 'UTF-8',
        'width': 2,
        'count': 3,
        'labels': ['波数', '强度'],
        'columns': [
          {'numeric': 2, 'blank': 0},
          {'numeric': 1, 'blank': 1}
        ],
        'blanks': 1,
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
      return {'added': [], 'errors': []};
    }
    return super.postJson(path, body);
  }
}

void main() {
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
