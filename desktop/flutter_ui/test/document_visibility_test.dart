import 'package:crystal_ui/ui/projects.dart';
import 'package:crystal_ui/ui/documents.dart';
import 'package:crystal_ui/ui/spectrum_view.dart';
import 'studio_workflow_test.dart' show StudioApi, click, start;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

DocumentLayout examples(int count) {
  final layout = DocumentLayout();
  for (var i = 0; i < count; i++) {
    layout.open(OpenDocument('scan-$i.csv', null, 'source'));
  }
  return layout;
}

void setViewport(WidgetTester tester, Size size) {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
}

void expectVisible(WidgetTester tester, DocumentLayout layout,
    {bool en = false, String? title}) {
  final tab = find.byKey(ValueKey('document-${layout.active}'));
  final viewport = tester.getRect(find.byType(ReorderableListView));
  final rect = tester.getRect(tab);
  expect(rect.right, lessThanOrEqualTo(viewport.right + .1));
  expect(rect.left, greaterThanOrEqualTo(viewport.left - .1));
  expect(
      find
          .descendant(of: tab, matching: find.text(title ?? layout.active!))
          .hitTestable(),
      findsOneWidget);
  expect(
      find
          .byTooltip(en ? 'Close document (Ctrl+W)' : '关闭文档 (Ctrl+W)')
          .hitTestable(),
      findsOneWidget);
  expect(tester.takeException(), isNull);
}

void main() {
  testWidgets('drag a whole tab title, cancel or undo without switching documents', (t) async {
    setViewport(t, const Size(1280,600));
    final layout = examples(3);
    await t.pumpWidget(MaterialApp(
        home: Scaffold(body: StatefulBuilder(
      builder: (_, change) => DocumentBar(
        layout: layout, label: (doc) => doc.id, busy: false, change: change,
        select: (_) => fail('A drag must not select'),
        close: (_) => fail('A drag must not close')),
    ))));
    await t.pumpAndSettle();
    final first = find.text('scan-0.csv'), last = find.text('scan-2.csv');
    Future<void> move(bool cancel) async {
      final start = t.getCenter(first), end = t.getCenter(last);
      final g = await t.startGesture(start);
      for (var step=1; step<=14; step++) {
        await g.moveTo(Offset.lerp(start,end,step/14)!);
        await t.pump(const Duration(milliseconds:24));
      }
      await t.pump(const Duration(milliseconds:360));
      if (cancel) await t.sendKeyEvent(LogicalKeyboardKey.escape);
      await g.up();
      await t.pumpAndSettle();
    }
    await move(true);
    expect(layout.tabs.first.id, 'scan-0.csv');
    await move(false);
    expect(layout.tabs.last.id, 'scan-0.csv');
    expect(layout.active, 'scan-2.csv');
    await t.sendKeyDownEvent(LogicalKeyboardKey.controlLeft);
    await t.sendKeyEvent(LogicalKeyboardKey.keyZ);
    await t.sendKeyUpEvent(LogicalKeyboardKey.controlLeft);
    await t.pumpAndSettle();
    expect(layout.tabs.first.id, 'scan-0.csv');
    expect(layout.active, 'scan-2.csv');
  });
  testWidgets(
      'resizing the workspace keeps the current tab and close button in view',
      (t) async {
    setViewport(t, const Size(1100, 600));
    final layout = examples(2);
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: StatefulBuilder(
                builder: (_, change) => DocumentBar(
                    layout: layout,
                    label: (doc) => doc.id,
                    busy: false,
                    change: change,
                    close: (doc) => change(() => layout.close(doc)),
                    select: (doc) => change(() => layout.open(doc)))))));
    await t.pumpAndSettle();
    expectVisible(t, layout);
    for (final width in [526.0, 621.0, 405.0, 319.0, 1100.0]) {
      t.view.physicalSize = Size(width, 600);
      await t.pumpAndSettle();
      expect(layout.active, 'scan-1.csv');
      expectVisible(t, layout);
    }
    await t.tap(find.byTooltip('关闭文档 (Ctrl+W)'));
    await t.pumpAndSettle();
    expect(layout.active, 'scan-0.csv');
    expectVisible(t, layout);
  });

  testWidgets(
      'ten documents: scrolled tab stays in view when reflowing and restoring',
      (t) async {
    setViewport(t, const Size(1100, 540));
    final layout = examples(10);
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: StatefulBuilder(
                builder: (_, change) => DocumentBar(
                    layout: layout,
                    english: true,
                    label: (doc) => doc.id,
                    busy: false,
                    change: change,
                    close: (doc) => change(() => layout.close(doc)),
                    select: (doc) => change(() => layout.open(doc)))))));
    await t.pumpAndSettle();
    expectVisible(t, layout, en: true);
    await t.tap(find.byTooltip('Pin current document for comparison'));
    await t.pumpAndSettle();
    expect(layout.pinned, 'scan-9.csv');
    for (final width in [635.0, 526.0, 446.0, 302.0, 251.0, 960.0, 318.0]) {
      t.view.physicalSize = Size(width, 540);
      await t.pumpAndSettle();
      expectVisible(t, layout, en: true);
    }
    await t.tap(find.byTooltip('Close document (Ctrl+W)'));
    await t.pumpAndSettle();
    expect(layout.pinned, isNull);
    expect(layout.active, 'scan-8.csv');
    expectVisible(t, layout, en: true);
    await t.tap(find.byTooltip('All documents (Ctrl+Tab / Ctrl+Shift+Tab)'));
    await t.pumpAndSettle();
    await t.tap(find.text('Restore closed document (Ctrl+Shift+T)'));
    await t.pumpAndSettle();
    expect(layout.active, 'scan-9.csv');
    expectVisible(t, layout, en: true);
  });

  for (final en in [false, true]) {
    testWidgets(
        'short studio window keeps document controls and exact source · en=$en',
        (t) async {
      final api = StudioApi()..language = en ? 'en' : 'zh';
      final name = '${'long-file' * 12}.csv';
      api.files[1]['name'] = name;
      await start(t, api, dark: en);
      await click(t, 'sample-source-b');
      final doc = t.widget<SpectrumView>(find.byType(SpectrumView)).doc;
      expect(doc.key, 'b');
      doc.setRange(520, 569);
      await t.pumpAndSettle();
      await t.binding.setSurfaceSize(const Size(683, 384));
      await t.pumpAndSettle();
      expect(find.byType(DocumentBar), findsNothing);
      final menu = find.byTooltip(en
          ? 'All documents (Ctrl+Tab / Ctrl+Shift+Tab)'
          : '全部文档 (Ctrl+Tab / Ctrl+Shift+Tab)');
      Future<void> pick(String v) async {
        await t.tap(menu);
        await t.pumpAndSettle();
        final item = find.text(v);
        await t.ensureVisible(item);
        await t.pumpAndSettle();
        await t.tap(item);
        await t.pumpAndSettle();
        expect(t.takeException(), isNull);
      }

      await click(t, 'source-details-open');
      final text = t
          .widget<SelectableText>(find.byKey(const Key('source-details')))
          .data!;
      expect(text, contains(name));
      expect(text, contains('520.0 – 569.0 cm⁻¹'));
      expect(text, contains('SHA-256  ${'b' * 64}'));
      expect(text, isNot(contains('a' * 64)));
      expect(text, contains(en ? 'Channel 1  ·  counts' : '通道 1  ·  counts'));
      expect(text, contains(en ? 'Raman · cm⁻¹' : '拉曼 · cm⁻¹'));
      await t.tap(find.widgetWithText(TextButton, en ? 'Close' : '关闭'));
      await t.pumpAndSettle();
      final layout = t.state<ProjectsState>(find.byType(ProjectsDialog)).layout;
      expect(layout.active, 'b');
      await pick(en ? 'Pin current document for comparison' : '固定当前文档作对照');
      expect(layout.pinned, 'b');
      await pick(en ? 'Close document (Ctrl+W)' : '关闭文档 (Ctrl+W)');
      expect(layout.active, 'a');
      expect(layout.pinned, isNull);
      await pick(en
          ? 'Restore closed document (Ctrl+Shift+T)'
          : '恢复关闭的文档 (Ctrl+Shift+T)');
      expect(layout.active, 'b');
      await t.binding.setSurfaceSize(const Size(1366, 768) / 1.25);
      await t.pumpAndSettle();
      expectVisible(t, layout, en: en, title: name);
    });
  }
}
