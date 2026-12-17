import 'dart:io';
import 'package:crystal_ui/main.dart' show HomePage;
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/first_run.dart';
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
      addTearDown(() => temp.deleteSync(recursive: true));
      final service = FirstBoot(temp.path);
      await t.pumpWidget(MaterialApp(
          theme: buildTheme(Tok.light, Brightness.light),
          home:
              HomePage(tok: Tok.light, onSetTheme: (_) {}, service: service)));
      await t.pumpAndSettle();
      expect(find.byKey(const Key('setup-logo')).hitTestable(), findsOneWidget);
      expect(find.text('跳过向导').hitTestable(), findsOneWidget);
      await t.tap(find.text('跳过向导'));
      await t.pumpAndSettle();
      expect(service.wizard.installed, isNull);
      expect(
          find.byKey(const Key('header-logo')).hitTestable(), findsOneWidget);
      expect(find.text('导入数据').hitTestable(), findsOneWidget);
      final card = find.text('宝石观察');
      await t.ensureVisible(card);
      await t.pumpAndSettle();
      expect(card.hitTestable(), findsOneWidget);
      await t.tap(find.text('导入数据'));
      await t.pump();
      await t.pump(const Duration(milliseconds: 350));
      expect(find.text('导入前先建立样品').hitTestable(), findsOneWidget);
      await t.tap(find.text('取消'));
      await t.pumpAndSettle();
      expect(t.takeException(), isNull);
      await t.pumpWidget(const SizedBox.shrink());
      await t.pumpAndSettle();
    });
  }
}
