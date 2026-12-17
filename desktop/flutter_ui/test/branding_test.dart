import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/projects.dart' show tutorialTitles;
import 'package:crystal_ui/ui/desktop_shell.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart' show rootBundle;
import 'package:flutter_test/flutter_test.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('welcome opens each synthetic tutorial', (tester) async {
    String? selected;
    await tester.pumpWidget(MaterialApp(home: Scaffold(body: DesktopWelcome(
        tok: Tok.light, actions: const [], tutorials: [
          for (final entry in tutorialTitles.entries)
            DesktopAction(entry.value, Icons.school_outlined, () => selected = entry.key),
        ]))));
    for (final key in ['raman', 'xrd', 'gem']) {
      await tester.tap(find.text(tutorialTitles[key]!));
      expect(selected, key);
    }
  });

  test('brand logo asset is bundled', () async {
    final data = await rootBundle.load('assets/logo.png');
    expect(data.lengthInBytes, greaterThan(1000));
  });

  testWidgets('desktop header and welcome show the brand logo', (tester) async {
    final action = DesktopAction('导入数据', Icons.note_add_outlined, () {});
    await tester.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
        home: Scaffold(
            body: Column(children: [
          DesktopHeader(
              tok: Tok.light,
              subtitle: '光谱、衍射与结构',
              compact: false,
              importFiles: action,
              commands: action,
              menu: [action]),
          Expanded(child: DesktopWelcome(tok: Tok.light, actions: [action])),
        ]))));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('header-logo')), findsOneWidget);
    expect(find.byKey(const Key('welcome-logo')), findsOneWidget);
    final assets = tester
        .widgetList<Image>(find.byType(Image))
        .map((widget) => widget.image)
        .whereType<AssetImage>()
        .map((image) => image.assetName)
        .where((name) => name == 'assets/logo.png')
        .length;
    expect(assets, 2);
    expect(tester.takeException(), isNull);
  });
}
