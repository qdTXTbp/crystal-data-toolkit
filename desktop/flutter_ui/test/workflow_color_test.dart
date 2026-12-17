import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/workflow_color.dart';
import 'package:crystal_ui/ui/workflow_groups.dart';
import 'package:crystal_ui/ui/workflows.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'workflow_groups_test.dart' show GroupApi;
import 'workflows_test.dart' show FlowApi;

const _settings = {
  'illuminant': 'D50',
  'observer': '10',
  'unit': 'percent',
  'range': 'visible'
};
const _spec = {
  'schema': 1,
  'kind': 'uvvis',
  'channel': 0,
  'nodes': [
    {'op': 'quality', 'from': 'source', 'options': {}},
    {'op': 'colorimetry', 'from': 'quality', 'options': _settings},
  ]
};
const _sample = {
  'id': 'a',
  'name': 'demo.csv',
  'kind': 'uvvis',
  'metadata': {
    'channels': ['%T'],
    'range': [360, 830]
  }
};

Map _pending(int index, {double? path}) => {
      ..._settings,
      'token': 'review-$index',
      'channel': 0,
      'channel_label': 'transmission %T',
      'source_sha256': 'synthetic-hash-$index',
      'path_mm': path,
    };

class _Single extends FlowApi {
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (body['action'] == 'step' &&
        done.containsKey('quality') &&
        body['color_confirmation'] == null) {
      if (calls.last['action'] == 'step') throw StateError('色度复核应暂停自动执行');
      calls.add(body);
      return {
        'id': 'run',
        'revision': calls.length,
        'state': {'done': done, 'reviewed': true, 'color_review': _pending(0)}
      };
    }
    return super.postJson(path, body);
  }
}

class _Group extends GroupApi {
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    final response = await super.postJson(path, body);
    if (body['action'] == 'start') {
      return {
        ...response as Map,
        'flow': {...flow, 'spec': _spec},
        'items': [
          for (int i = 0; i < 2; i++)
            {
              ...row(i, step: 1, review: true),
              'color_review': _pending(i, path: i == 0 ? 2.25 : null)
            }
        ]
      };
    }
    return response;
  }
}

Future<void> _launch(WidgetTester t, Widget child) async {
  await t.binding.setSurfaceSize(const Size(1400, 1240));
  addTearDown(() => t.binding.setSurfaceSize(null));
  await t.pumpWidget(MaterialApp(
      theme: buildTheme(Tok.light, Brightness.light),
      home: Scaffold(body: child)));
  await t.pumpAndSettle();
}

Future<void> _tap(WidgetTester t, Finder target) async {
  await t.ensureVisible(target);
  await t.pumpAndSettle();
  await t.tap(target);
  await t.pumpAndSettle();
  expect(t.takeException(), isNull);
}

Future<void> _click(WidgetTester t, String label) =>
    _tap(t, find.text(label).first);

Future<void> _choose(WidgetTester t, String key, String label) async {
  await _tap(t, find.byKey(ValueKey('color-option-$key')));
  await _tap(t, find.text(label).last);
}

Future<void> _configure(WidgetTester t) async {
  final save = find.widgetWithText(FilledButton, '应用参数');
  for (final key in _settings.keys) {
    expect(
        t
            .widget<DropdownButton<String>>(
                find.byKey(ValueKey('color-option-$key')))
            .value,
        isNull);
  }
  await _choose(t, 'illuminant', 'D50');
  await _choose(t, 'observer', 'CIE 1964 · 10°');
  await _choose(t, 'unit', '透过率 %T（0–100）');
  expect(t.widget<FilledButton>(save).onPressed, isNull);
  await _choose(t, 'range', '380–780 nm · 截断估算');
  await _click(t, '应用参数');
}

final _confirm = find.byKey(const Key('color-confirm'));
final _path = find.byKey(const Key('color-path-mm'));
Future<void> _checks(WidgetTester t) async {
  for (final name in ['nm', 'reference', 'emission', 'unit']) {
    final checkbox = find.byKey(ValueKey('color-check-$name'));
    expect(t.widget<CheckboxListTile>(checkbox).value, isFalse);
    expect(t.widget<FilledButton>(_confirm).onPressed, isNull);
    await _tap(t, checkbox);
  }
}

void main() {
  test('色度只接质检，模板拒绝逐样品条件和隐含默认值', () {
    expect(workflowEdge('quality', 'colorimetry'), isTrue);
    for (final source in [
      'source',
      'preprocess',
      'peaks',
      'fit',
      'absorption',
      'absorption_bands'
    ]) {
      expect(workflowEdge(source, 'colorimetry'), isFalse);
    }
    expect(colorTemplateReady(_settings), isTrue);
    for (final key in _settings.keys) {
      expect(colorTemplateReady({..._settings}..remove(key)), isFalse);
    }
    for (final invalid in [
      {'unit': 'absorbance'},
      {'observer': 2},
      {'range': 'auto'},
      {'illuminant': 'C'},
      {'path_mm': 1.0},
      {'confirmed': true},
      {'token': 'old'}
    ]) {
      expect(colorTemplateReady({..._settings, ...invalid}), isFalse);
    }
    expect(colorTemplateFields({..._settings, 'path_mm': 5, 'confirmed': true}),
        _settings);
    expect(
        colorConditions({
          'illuminant': 'A',
          'unit': 'fraction',
          'range': 'full',
          'observer': '2'
        }),
        contains('360–830 nm · 全波段'));
  });

  testWidgets('红外任务不提供透射色度节点或快捷入口', (t) async {
    final api = FlowApi();
    addTearDown(api.close);
    await _launch(
        t,
        WorkflowDialog(api: api, project: 'P', assets: const [
          {
            'id': 'a',
            'name': 'infrared.csv',
            'kind': 'ir',
            'metadata': {
              'channels': ['%T']
            }
          }
        ]));
    expect(find.text('CIE 透射色度'), findsNothing);
    expect(find.text('改用透射色度流程'), findsNothing);
  });

  testWidgets('UV 节点不预选，四项条件缺一不可，保存到质检分支', (t) async {
    final api = FlowApi();
    addTearDown(api.close);
    await _launch(
        t, WorkflowDialog(api: api, project: 'P', assets: const [_sample]));
    await t.enterText(find.byType(TextField).first, '透射');
    await _click(t, 'CIE 透射色度');
    expect(
        t
            .widget<OutlinedButton>(find.widgetWithText(OutlinedButton, '保存模板'))
            .onPressed,
        isNull);
    await _click(t, '节点参数');
    await _configure(t);
    await _click(t, '保存模板');
    expect(api.flow!['spec']['nodes'].last, (_spec['nodes'] as List).last);
  });

  testWidgets('逐次复核前停机，不提交取消或无效光程，模板不留确认', (t) async {
    final api = _Single();
    addTearDown(api.close);
    await _launch(
        t, WorkflowDialog(api: api, project: 'P', assets: const [_sample]));
    await t.enterText(find.byType(TextField).first, '透射');
    await _click(t, '改用透射色度流程');
    await _configure(t);
    await _click(t, '保存模板');
    expect(api.flow!['spec'], _spec);
    await _click(t, '运行全部');
    await _click(t, '确认复核并继续');
    expect(api.done.keys, ['quality']);
    expect(_confirm, findsNothing);
    final count = api.calls.length;
    await _click(t, '复核样品色度');
    expect(find.textContaining('P · demo.csv'), findsOneWidget);
    expect(find.textContaining('通道 1 · transmission %T'), findsOneWidget);
    expect(t.widget<TextField>(_path).enabled, isFalse);
    await _click(t, '稍后复核');
    expect(api.calls.length, count);
    await _click(t, '复核色度并单步');
    await _checks(t);
    for (final bad in ['', '0', '-1', 'NaN', 'Infinity', '100001']) {
      await t.enterText(_path, bad);
      await t.pumpAndSettle();
      expect(t.widget<FilledButton>(_confirm).onPressed, isNull);
    }
    await t.enterText(_path, '1.75');
    await t.pumpAndSettle();
    await _tap(t, _confirm);
    expect(api.calls.last['action'], 'step');
    expect(api.calls.last['color_confirmation'],
        {'token': 'review-0', 'confirmed': true, 'path_mm': 1.75});
    expect(api.done.keys, ['quality', 'colorimetry']);
    expect(api.flow!['spec'], _spec);
  });

  testWidgets('批量复核隔离任务，已有光程只读，下一份不继承勾选与光程', (t) async {
    final api = _Group();
    addTearDown(api.close);
    await _launch(
        t,
        WorkflowGroupsDialog(
            api: api,
            project: 'p0',
            anchor: 'a0',
            flow: {...api.flow, 'spec': _spec}));
    await _click(t, '选中可用项');
    await _click(t, '建立任务');
    final count = api.calls.length;
    await _click(t, '复核此样品色度');
    expect(find.text('S0 · p0.csv'), findsOneWidget);
    expect(_path, findsNothing);
    expect(find.textContaining('2.25 mm（只读）'), findsOneWidget);
    await _checks(t);
    await _click(t, '稍后复核');
    expect(api.calls.length, count);
    await _click(t, '复核此样品色度');
    await _checks(t);
    await _tap(t, _confirm);
    expect(api.calls.last['run'], 'r0');
    expect(api.calls.last['action'], 'step');
    expect(api.calls.last['color_confirmation'],
        {'token': 'review-0', 'confirmed': true, 'path_mm': 2.25});
    await _click(t, '复核此样品色度');
    expect(find.text('S1 · p1.csv'), findsOneWidget);
    expect(t.widget<TextField>(_path).enabled, isFalse);
    await _checks(t);
    expect(t.widget<FilledButton>(_confirm).onPressed, isNull);
    await t.enterText(_path, '3.25');
    await t.pumpAndSettle();
    await _tap(t, _confirm);
    expect(api.calls.last['run'], 'r1');
    expect(api.calls.last['color_confirmation'],
        {'token': 'review-1', 'confirmed': true, 'path_mm': 3.25});
  });
}
