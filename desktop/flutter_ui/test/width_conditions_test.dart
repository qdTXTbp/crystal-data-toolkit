import 'package:crystal_ui/ui/line_width.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'line_width_test.dart' show WidthApi;

Future<WidthApi> _show(WidgetTester t,
    {Map<String, dynamic>? params,
    Map<String, dynamic> metadata = const {},
    List standards = const []}) async {
  await t.binding.setSurfaceSize(const Size(1200, 960));
  addTearDown(() => t.binding.setSurfaceSize(null));
  final api = WidthApi();
  addTearDown(api.close);
  await t.pumpWidget(MaterialApp(
      home: Scaffold(
          body: WidthDialog(
    api: api,
    project: 'p',
    asset: {
      'id': 'a',
      'kind': 'table',
      'name': 'synthetic.csv',
      'metadata': metadata
    },
    operation: widthSample,
    fits: const [],
    standards: standards,
    parent: params == null
        ? null
        : {'id': 'stored', 'operation': widthSample, 'params': params},
  ))));
  await t.pumpAndSettle();
  return api;
}

Finder _issue(String field) => find.byKey(ValueKey('width-issue-$field'));
Finder _field(String field) => find.byKey(ValueKey((field, 0)));
Future<void> _tap(WidgetTester t, Finder target) async {
  await t.ensureVisible(target);
  await t.pumpAndSettle();
  await t.tap(target);
  await t.pumpAndSettle();
}

bool _canPreview(WidgetTester t) =>
    t
        .widget<OutlinedButton>(find.widgetWithText(OutlinedButton, '预览结果'))
        .onPressed !=
    null;
bool _canSave(WidgetTester t) =>
    t
        .widget<FilledButton>(find.widgetWithText(FilledButton, '归档结果'))
        .onPressed !=
    null;

const _valid = <String, dynamic>{
  'instrument': 'Lab A',
  'wavelength': 1.5406,
  'shape': 'gaussian',
  'unit': 'deg',
  'standard': 'Synthetic Si / optical path A',
  'mode': 'column',
  'columns': [1, 2, 3],
};

void main() {
  testWidgets('缺少仪器、标准样、峰形或单位时，勾选确认仍不得计算或归档', (t) async {
    final api = await _show(t);
    for (final field in [
      'instrument',
      'wavelength',
      'standard',
      'shape',
      'unit',
      'confirmed'
    ]) {
      expect(_issue(field), findsOneWidget);
    }
    await _tap(t, find.byKey(const Key('width-next-issue')));
    final target = find.descendant(
        of: _field('instrument'), matching: find.byType(EditableText));
    expect(t.widget<EditableText>(target).focusNode.hasFocus, isTrue);
    await _tap(t, find.textContaining('已确认测量条件一致'));
    expect(_issue('confirmed'), findsNothing);
    expect(_canPreview(t), isFalse);
    expect(_canSave(t), isFalse);
    expect(api.calls, isEmpty);
  });

  testWidgets('逐峰仪器宽度空白或列号重复均保持禁止，并指出行列', (t) async {
    final api = await _show(t, params: _valid, metadata: {
      'rows': [
        ['2θ', 'FWHM', 'cal'],
        ['40', '0.35', '']
      ],
    });
    expect(find.textContaining('第 2 行第 3 列 逐峰仪器 FWHM'), findsOneWidget);
    await _tap(t, _issue('columns'));
    await t.enterText(_field('columns'), '1 2 2');
    await t.pumpAndSettle();
    expect(find.textContaining('三个不同列号'), findsOneWidget);
    await _tap(t, find.textContaining('已确认测量条件一致'));
    expect(_canPreview(t), isFalse);
    expect(api.calls, isEmpty);
  });

  testWidgets('固定校准范围有效后才可预览，修改仪器宽度需重新确认', (t) async {
    final api = await _show(t, params: {
      ..._valid,
      'mode': 'fixed',
      'columns': [1, 2],
      'instrument_deg': 0.15,
      'lo': 80,
      'hi': 60
    });
    expect(_issue('hi'), findsOneWidget);
    await _tap(t, _issue('hi'));
    await t.enterText(_field('hi'), '100');
    await t.pumpAndSettle();
    expect(_canPreview(t), isFalse);
    await _tap(t, find.textContaining('已确认测量条件一致'));
    expect(_canPreview(t), isTrue);
    await _tap(t, find.text('预览结果'));
    expect(api.calls.single['options']['hi'], 100);
    expect(_canSave(t), isTrue);
    await t.ensureVisible(_field('instrument_deg'));
    await t.enterText(_field('instrument_deg'), '0.16');
    await t.pumpAndSettle();
    expect(_issue('confirmed'), findsOneWidget);
    expect(_canPreview(t), isFalse);
    expect(_canSave(t), isFalse);
    expect(find.text('synthetic'), findsNothing);
    expect(t.takeException(), isNull);
  });

  testWidgets('归档标准与原件仪器不一致时不能用新确认覆盖冲突', (t) async {
    final api = await _show(t, params: {
      ..._valid,
      'mode': 'reference',
      'columns': [1, 2],
      'reference': {'id': 'cal'}
    }, standards: [
      {
        'id': 'cal',
        'instrument': 'Lab B',
        'project': 'p',
        'wavelength': 1.5406,
        'shape': 'gaussian',
        'sample': 's',
        'name': 'std',
        'version': 1,
        'standard': 'Si',
        'lo': 10,
        'hi': 60
      }
    ]);
    expect(find.textContaining('请选择仪器及光路一致的标准样'), findsOneWidget);
    await _tap(t, find.textContaining('已确认测量条件一致'));
    expect(_canPreview(t), isFalse);
    expect(api.calls, isEmpty);
  });
}
