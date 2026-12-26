import 'package:crystal_ui/ui/spectrum_document.dart';
import 'package:crystal_ui/ui/spectrum_view.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart' show RenderParagraph;
import 'package:flutter_test/flutter_test.dart';
import 'studio_workflow_test.dart' show StudioApi, click, start;

SpectrumDocument live(WidgetTester t) =>
    t.widget<SpectrumView>(find.byType(SpectrumView)).doc;
Finder input(String key) {
  final widget = find.byKey(Key(key));
  if (key.startsWith('scope-')) return widget;
  return find.descendant(of: widget, matching: find.byType(TextField));
}

String value(WidgetTester t, String key) =>
    t.widget<TextField>(input(key)).controller!.text;

void main() {
  testWidgets(
      'long decimal bounds fit without rounding or changing the selected rows',
      (t) async {
    await start(t, StudioApi());
    const a = 407.8426724246123;
    const b = 490.46336206982876;
    final d = live(t);
    d.setRange(a, b, fromText: true);
    await t.pumpAndSettle();
    for (final key in ['scope-low', 'scope-high']) {
      final text = value(t, key);
      expect(text, key == 'scope-low' ? '$a' : '$b');
      final style = t.widget<TextField>(input(key)).style!;
      final p = TextPainter(
          text: TextSpan(text: text, style: style),
          textDirection: TextDirection.ltr)
        ..layout();
      final width = p.width;
      p.dispose();
      expect(t.getSize(input(key)).width, greaterThan(width + 16));
    }
    await t.tap(find.byTooltip('确认范围'));
    await t.pumpAndSettle();
    expect(d.range, (a, b));
    expect(d.selectedCount, 83);
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'pending bounds are local to the tab, survive remount and cannot enter a calculation',
      (t) async {
    final api = StudioApi();
    await start(t, api);
    final first = live(t);
    await t.enterText(input('scope-low'), '411.234567891234');
    await t.enterText(input('scope-high'), '49x');
    await t.pumpAndSettle();
    expect(first.invalid, contains('range'));
    await click(t, 'sample-source-b');
    expect(live(t).invalid, isEmpty);
    expect(value(t, 'scope-low'), '400.0');
    await click(t, 'sample-source-a');
    expect(live(t), same(first));
    expect(value(t, 'scope-low'), '411.234567891234');
    expect(value(t, 'scope-high'), '49x');
    await click(t, 'run-preprocess');
    expect(value(t, 'scope-high'), '49x');
    expect(first.range, (400, 600));
    final before = api.calls.length;
    await first.calculate();
    await first.export('csv');
    expect(api.calls.length, before);
    expect(first.invalid, contains('range'));
    await t.enterText(input('scope-high'), '488.1');
    await t.testTextInput.receiveAction(TextInputAction.done);
    await t.pumpAndSettle();
    expect(first.range, (411.234567891234, 488.1));
    expect(first.invalid, isEmpty);
    await first.calculate();
    expect(api.calls.last['range'], [411.234567891234, 488.1]);
    await t.pumpAndSettle();
    expect(t.takeException(), isNull);
  });

  testWidgets('invalid peak parameter remains editable after folding the panel',
      (t) async {
    final api = StudioApi();
    await start(t, api);
    await click(t, 'run-peaks');
    final doc = live(t);
    final level = doc.options['threshold'];
    const id = 'spectrum-threshold';
    await t.enterText(input(id), 'not a number');
    await t.pumpAndSettle();
    expect(doc.invalid, contains('threshold'));
    await t.binding.setSurfaceSize(const Size(683, 384));
    await t.pumpAndSettle();
    expect(input(id), findsNothing);
    await t.binding.setSurfaceSize(const Size(1366, 768));
    await t.pumpAndSettle();
    expect(value(t, id), 'not a number');
    expect(t.widget<TextField>(input(id)).decoration!.errorText, isNotNull);
    expect(doc.options['threshold'], level);
    await t.enterText(input(id), '$level');
    await t.pumpAndSettle();
    expect(doc.invalid, isEmpty);
    await doc.calculate();
    expect(api.calls.last['options']['threshold'], level);
    await t.pumpAndSettle();
    expect(t.takeException(), isNull);
  });

  for (final en in [false, true]) {
    testWidgets(
        'short screen shows the real bounds, point count and actionable warnings · en=$en',
        (t) async {
      final api = StudioApi()..language = en ? 'en' : 'zh';
      await start(t, api, dark: en);
      final doc = live(t);
      doc.original!.raw['warnings'] = [
        'Check nominal units',
        'Review the scan',
        'Review the scan'
      ];
      doc.setRange(407.8426724246123, 490.46336206982876, fromText: true);
      await t.binding.setSurfaceSize(const Size(683, 384));
      await t.pumpAndSettle();
      final info = find.byKey(const Key('spectrum-visible-range'));
      final alerts = find.byKey(const Key('spectrum-alerts'));
      expect(info.hitTestable(), findsOneWidget);
      expect(t.widget<Text>(info).data, contains('407.8427 – 490.4634 cm⁻¹'));
      expect(t.widget<Text>(info).data, contains(en ? '83 pts' : '83 点'));
      expect(t.renderObject<RenderParagraph>(info).didExceedMaxLines, isFalse);
      expect(find.descendant(of: alerts, matching: find.text('2')),
          findsOneWidget);
      expect(t.getSize(find.byKey(const Key('studio-spectrum-canvas'))).height,
          greaterThan(100));
      await t.tap(alerts);
      await t.pumpAndSettle();
      expect(find.text('Check nominal units'), findsOneWidget);
      expect(find.text('Review the scan'), findsOneWidget);
      expect(find.textContaining('407.8426724246123'), findsOneWidget);
      await t.tap(find.widgetWithText(TextButton, en ? 'Close' : '关闭'));
      await t.pumpAndSettle();
      await t.tap(info);
      await t.pumpAndSettle();
      expect(value(t, 'scope-low'), '407.8426724246123');
      expect(t.takeException(), isNull);
    });
  }

  test('validation follows the real parameter, including slider replacements',
      () async {
    final api = StudioApi();
    addTearDown(api.close);
    final d = SpectrumDocument(api: api, project: 'p', asset: api.files.first);
    addTearDown(d.dispose);
    await d.open();
    d.choose('preprocess', overrides: {'smooth': 'sg', 'window': 7});
    d.fieldError('window', (text: '6', message: 'odd'));
    d.editBounds('420', 'invalid');
    d.configure({'normalize': 'area'}, resetControls: true);
    expect(d.invalid, {'window', 'range'});
    expect(d.options['window'], 7);
    expect(d.edit.toString(), isNot(contains('invalid')));
    expect(d.setRange(420, 490), isTrue);
    expect(d.invalid, {'window'});
    expect(d.issue('window')?.text, '6');
    d.configure({'window': 7});
    expect(d.invalid, isEmpty);
    d.fieldError('window', (text: '8', message: 'odd'));
    d.configure({'smooth': 'none'}, resetControls: true);
    expect(d.invalid, isEmpty);
    d.editBounds('490', '420');
    expect(d.setRange(490, 420, fromText: true), isTrue);
    expect(d.rangeInput, isNull);
    expect(d.range, (420, 490));
    d.editBounds('490', 'x');
    d.history(false);
    expect(d.rangeInput, isNull);
    expect(d.invalid, isEmpty);
  });

  testWidgets(
      'typing a long decimal keeps focus when the fields move onto separate lines',
      (t) async {
    final api = StudioApi();
    await start(t, api);
    await t.tap(input('scope-low'));
    final edit = find.descendant(
        of: input('scope-low'), matching: find.byType(EditableText));
    final field = t.state(edit);
    for (final text in ['41', '411.2', '411.234567891234', '419']) {
      t.testTextInput.enterText(text);
      await t.pumpAndSettle();
      expect(t.state(edit), same(field));
      expect(t.widget<EditableText>(edit).focusNode.hasFocus, isTrue);
      expect(value(t, 'scope-low'), text);
    }
    await t.testTextInput.receiveAction(TextInputAction.done);
    await t.pumpAndSettle();
    expect(live(t).range, (419, 600));
    expect(live(t).rangeInput, isNull);
    expect(t.takeException(), isNull);
  });
}
