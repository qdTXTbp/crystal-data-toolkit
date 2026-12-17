// tests/verify_sheet_wire.py supplies a temporary local server, project and synthetic asset.
import 'dart:io';
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/documents.dart';
import 'package:crystal_ui/ui/sheet_editor.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

class _Local extends HttpOverrides {
  @override
  HttpClient createHttpClient(SecurityContext? context) =>
      super.createHttpClient(context)..findProxy = (_) => 'DIRECT';
}

void main() {
  testWidgets(
      'edit 100000th data row, restore from the service and keep the same selection',
      (t) async {
    final env = Platform.environment;
    final port = int.parse(env['SHEET_TEST_PORT']!);
    final project = env['SHEET_TEST_PROJECT']!,
        asset = env['SHEET_TEST_ASSET']!;
    final api = HttpOverrides.runWithHttpOverrides(
        () => Api('http://127.0.0.1:$port', token: env['SHEET_TEST_SESSION']!),
        _Local());
    addTearDown(api.close);
    t.view.devicePixelRatio = 1;
    t.view.physicalSize = const Size(1220, 900);
    addTearDown(t.view.resetPhysicalSize);
    addTearDown(t.view.resetDevicePixelRatio);

    Future<void> waitFor(Finder f) async {
      for (int i = 0; i < 900; i++) {
        await t.pump(const Duration(milliseconds: 40));
        if (f.evaluate().isNotEmpty) return;
        await t.runAsync(
            () => Future<void>.delayed(const Duration(milliseconds: 10)));
      }
      fail('Timeout: $f');
    }

    Future<void> fill(String value) async {
      await t.pump();
      await t.pump(const Duration(milliseconds: 500));
      await t.enterText(find.byType(TextFormField), value);
      await t.tap(find.text('确定'));
      await t.pump();
      await t.pump(const Duration(milliseconds: 500));
    }

    late DocumentLayout layout;
    Future<void> open() async {
      final overview = await t.runAsync(() async =>
          await api.getJson('/api/desktop/project?id=$project') as Map);
      final source = overview!['assets'].firstWhere((a) => a['id'] == asset);
      layout = DocumentLayout(overview['documents']);
      if (layout.tabs.isEmpty) layout.open(OpenDocument(asset, null, 'source'));
      await t.pumpWidget(MaterialApp(
          home: Scaffold(
              body: Builder(
                  builder: (ctx) => TextButton(
                      child: const Text('open'),
                      onPressed: () => showDialog<void>(
                          context: ctx,
                          builder: (_) => SheetEditor(
                              project: project,
                              asset: source,
                              api: api,
                              initialView: layout.sheetViews[asset],
                              onViewport: (next) =>
                                  layout.rememberSheet(asset, next))))))));
      await t.tap(find.text('open'));
      await waitFor(find.textContaining('100001 行'));
      await t.pump(const Duration(milliseconds: 500));
    }

    await open();
    await t.sendKeyDownEvent(LogicalKeyboardKey.controlLeft);
    await t.sendKeyEvent(LogicalKeyboardKey.keyG);
    await t.sendKeyUpEvent(LogicalKeyboardKey.controlLeft);
    await fill('B100001:B100000');
    await t.pumpAndSettle();
    expect(find.textContaining('R100000C2 – R100001C2'), findsOneWidget);
    await t.sendKeyEvent(LogicalKeyboardKey.f2);
    await fill('9876.5');
    await waitFor(find.textContaining('已暂存'));
    await t.tap(find.textContaining('保留草稿关闭'));
    await t.pumpAndSettle();
    final expected = layout.sheetViews[asset]!;
    expect(expected['revision'], hasLength(64));
    expect(expected['r'], 100000);
    expect(expected['endR'], 99999);
    expect(expected['firstRow'], greaterThan(99000));
    await t.runAsync(() async {
      await api.postJson('/api/desktop/documents',
          {'project': project, 'state': layout.snapshot()});
    });
    expect(t.takeException(), isNull);
    await t.pumpWidget(const SizedBox());
    await open();
    expect(layout.sheetViews[asset], expected);
    expect(find.textContaining('已恢复本机草稿'), findsOneWidget);
    expect(find.textContaining('R100000C2 – R100001C2'), findsOneWidget);
    expect(find.text('9876.5').hitTestable(), findsNWidgets(2));
    await t.tap(find.textContaining('保留草稿关闭'));
    await t.pumpAndSettle();
    expect(t.takeException(), isNull);
  }, timeout: const Timeout(Duration(seconds: 100)));
}
