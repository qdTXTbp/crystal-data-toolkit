import 'dart:io';
import 'package:crystal_ui/main.dart' show HomePage;
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/first_run.dart';
import 'package:crystal_ui/ui/studio_hub.dart' show CommandDirectory;
import 'package:crystal_ui/ui/studio_sources.dart' show StudioWelcome;
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'first_run_test.dart' show WizardApi;
import 'research_home_test.dart' show BootApi;

class FirstBoot extends BootApi {
  FirstBoot(super.directory);
  final wizard = WizardApi();
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) {
    if (path == setupPath || path.endsWith('/updates')) {
      return wizard.postJson(path, body);
    }
    return super.postJson(path, body);
  }
}

void main() {
  for (final scale in [1.0, 1.25, 1.5, 1.75, 2.0]) {
    testWidgets(
        'research home and first launch at ${scale * 100}% desktop scale',
        (t) async {
      t.view.devicePixelRatio = scale;
      t.view.physicalSize = const Size(1366, 768);
      addTearDown(t.view.resetPhysicalSize);
      addTearDown(t.view.resetDevicePixelRatio);
      final temp = Directory.systemTemp.createTempSync('workspace-scale-');
      final service = FirstBoot(temp.path);
      try {
        await t.pumpWidget(MaterialApp(
            theme: buildTheme(Tok.light, Brightness.light),
            home: HomePage(
                tok: Tok.light, onSetTheme: (_) {}, service: service)));
        await t.pumpAndSettle();
        expect(
            find.byKey(const Key('setup-logo')).hitTestable(), findsOneWidget);
        expect(find.text('跳过向导').hitTestable(), findsOneWidget);
        await t.tap(find.text('跳过向导'));
        await t.pumpAndSettle();
        expect(service.wizard.installed, isNull);
        expect(
            find.byKey(const Key('header-logo')).hitTestable(), findsOneWidget);
        expect(find.text('导入数据').hitTestable(), findsOneWidget);
        Future<void> reveal(Finder target) async {
          expect(target, findsOneWidget);
          await t.ensureVisible(target);
          await t.pumpAndSettle();
          expect(target.hitTestable(), findsOneWidget);
        }

        // Check both the new welcome card and the professional group that
        // replaced the old 宝石观察 category. The example alone is not the tool.
        final welcome = find.byType(StudioWelcome);
        await reveal(
            find.descendant(of: welcome, matching: find.text('宝石观察示例')));
        final tools = find.byKey(const ValueKey('area-tools'));
        if (tools.evaluate().isEmpty) {
          final collapsed = find.byTooltip('导航与样品');
          expect(collapsed.hitTestable(), findsOneWidget);
          await t.tap(collapsed);
          await t.pumpAndSettle();
        }
        await reveal(tools);
        await t.tap(tools);
        await t.pumpAndSettle();
        final directory = find.byType(CommandDirectory);
        final group =
            find.descendant(of: directory, matching: find.text('宝石与显微'));
        await reveal(group);
        await t.tap(group);
        await t.pumpAndSettle();
        final observation = find.byKey(const ValueKey('cmd-observe'));
        await reveal(observation);
        expect(
            find
                .descendant(of: observation, matching: find.text('观察记录'))
                .hitTestable(),
            findsOneWidget);
        await t.tap(observation);
        await t.pumpAndSettle();
        final details = find.byType(AlertDialog);
        final reason = find.descendant(
            of: details, matching: find.textContaining('请先新建或打开样品'));
        await reveal(reason);
        expect(
            t
                .widget<FilledButton>(find.descendant(
                    of: details,
                    matching: find.widgetWithText(FilledButton, '打开')))
                .onPressed,
            isNull);
        final back = find.descendant(of: details, matching: find.text('返回'));
        expect(back.hitTestable(), findsOneWidget);
        await t.tap(back);
        await t.pumpAndSettle();
        expect(details, findsNothing);
        expect(directory, findsOneWidget);
        // The original category name also remains a direct search alias.
        await t.enterText(find.byKey(const Key('directory-search')), '宝石观察');
        await t.pumpAndSettle();
        expect(observation.hitTestable(), findsOneWidget);
        await t.tap(
            find.descendant(of: directory, matching: find.byType(CloseButton)));
        await t.pumpAndSettle();
        expect(directory, findsNothing);
        expect(service.actions, isEmpty);
        expect(find.text('导入数据').hitTestable(), findsOneWidget);
        await t.tap(find.text('导入数据'));
        await t.pump();
        await t.pump(const Duration(milliseconds: 350));
        expect(find.text('导入前先建立样品').hitTestable(), findsOneWidget);
        await t.tap(find.text('取消'));
        await t.pumpAndSettle();
        expect(service.actions, isEmpty);
        expect(service.wizard.installed, isNull);
        expect(t.takeException(), isNull);
      } finally {
        // Unmount the workspace first so Windows releases the session marker
        // even when an assertion fails halfway through a scale case.
        await t.pumpWidget(const SizedBox.shrink());
        await t.pumpAndSettle();
        temp.deleteSync(recursive: true);
      }
    });
  }
}
