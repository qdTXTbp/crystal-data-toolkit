import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/projects.dart';
import 'package:crystal_ui/ui/document_panels.dart';
import 'package:crystal_ui/ui/documents.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'documents_test.dart' show SessionApi;

class PanelsApi extends SessionApi {
  int writes = 0;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) {
    if (path.endsWith('/documents')) writes++;
    return super.postJson(path, body);
  }
}

Finder key(String name) => find.byKey(ValueKey(name));
final tree = key('panel-tree'),
    info = key('panel-info'),
    editor = key('document-editor');
Future<void> start(WidgetTester t, PanelsApi api, {bool dark = false}) async {
  await t.binding.setSurfaceSize(const Size(1540, 1250));
  addTearDown(() => t.binding.setSurfaceSize(null));
  await t.pumpWidget(MaterialApp(
      theme: buildTheme(dark ? Tok.dark : Tok.light,
          dark ? Brightness.dark : Brightness.light),
      home: Scaffold(body: ProjectsDialog(api: api))));
  await t.pumpAndSettle();
}

Future<void> click(WidgetTester t, Finder target) async {
  await t.tap(target);
  await t.pumpAndSettle();
}

Future<TestGesture> movement(WidgetTester t, String part, Offset to) async {
  final gesture = await t.startGesture(t.getCenter(key('panel-handle-$part')),
      kind: PointerDeviceKind.mouse);
  await gesture.moveTo(to);
  await t.pump();
  return gesture;
}

void main() {
  test(
      'legacy layout defaults keep tree left and invalid preferences do not flip it',
      () {
    expect(DocumentLayout({'left': 310, 'right': 255}).treeRight, false);
    expect(DocumentLayout({'treeRight': 'true'}).treeRight, false);
    final layout = DocumentLayout()..swapPanels();
    final queued = layout.snapshot();
    layout.resetPanels();
    expect(DocumentLayout(queued).treeRight, true);
    expect(layout.treeRight, false);
  });
  for (final dark in [false, true]) {
    testWidgets(
        'drag swaps both panels without replacing active source or reference, dark=$dark',
        (t) async {
      final api = PanelsApi();
      api.session
          .addAll({'hideTree': false, 'left': 275, 'right': 219, 'ratio': .45});
      await start(t, api, dark: dark);
      expect(t.getCenter(tree).dx, lessThan(t.getCenter(editor).dx));
      final ref = t.element(find.byType(ReferencePane));
      final current = t.element(editor);
      final title = t.element(tree);
      final gesture = await movement(t, 'tree', t.getCenter(info));
      expect(find.text('松开换位'), findsOneWidget);
      expect(api.writes, 0);
      await gesture.up();
      await t.pumpAndSettle();
      expect(api.writes, 1);
      expect(api.session['treeRight'], true);
      expect(t.getCenter(tree).dx, greaterThan(t.getCenter(editor).dx));
      expect(t.getCenter(info).dx, lessThan(t.getCenter(editor).dx));
      expect(t.element(tree), same(title));
      expect(t.element(editor), same(current));
      expect(t.element(find.byType(ReferencePane)), same(ref));
      expect(find.text('source-a00'), findsOneWidget);
      expect(t.getSize(tree).width, 275);
      expect(t.getSize(info).width, 219);
      await t.drag(key('panel-width-tree'), const Offset(-36, 0));
      await t.pumpAndSettle();
      await t.drag(key('panel-width-info'), const Offset(42, 0));
      await t.pumpAndSettle();
      expect(api.session['left'], greaterThan(275));
      expect(api.session['right'], greaterThan(219));
      final treeWidth = api.session['left'], infoWidth = api.session['right'];
      await t.pumpWidget(const SizedBox());
      await start(t, api, dark: dark);
      expect(t.getSize(tree).width, treeWidth);
      expect(t.getSize(info).width, infoWidth);
      expect(t.getCenter(tree).dx, greaterThan(t.getCenter(info).dx));
      expect(api.session['ratio'], .45);
      expect(api.session['active'], 'a00');
      expect(api.session['pinned'], 'ra02');
      final back = await movement(t, 'info', t.getCenter(tree));
      await back.up();
      await t.pumpAndSettle();
      expect(api.session['treeRight'], false);
    });
  }
  testWidgets(
      'cancel, center or outside release never persists, title button works on a single sidebar',
      (t) async {
    final api = PanelsApi();
    api.session['hideTree'] = false;
    await start(t, api);
    final g = await movement(t, 'info', t.getCenter(tree));
    await g.cancel();
    await t.pumpAndSettle();
    expect(find.byKey(const Key('panel-drop-zone')), findsNothing);
    for (final point in [
      t.getCenter(find.byType(DocumentPanels)),
      const Offset(1, 1)
    ]) {
      final miss = await movement(t, 'tree', point);
      await miss.up();
      await t.pumpAndSettle();
    }
    expect(api.writes, 0);
    await click(t, find.byTooltip('显示或收起属性'));
    expect(info, findsNothing);
    await click(t, key('panel-swap-tree'));
    expect(t.getCenter(tree).dx, greaterThan(t.getCenter(editor).dx));
    expect(api.session['hideInfo'], true);
    expect(api.session['treeRight'], true);
    await click(t, find.byTooltip('显示或收起属性'));
    expect(t.getCenter(info).dx, lessThan(t.getCenter(tree).dx));
  });
  testWidgets(
      'narrow inline controls preserve orientation and reset only layout preferences',
      (t) async {
    final api = PanelsApi();
    api.session.addAll({
      'treeRight': true,
      'hideTree': false,
      'ratio': .4,
      'left': 300,
      'right': 230
    });
    await start(t, api);
    await t.binding.setSurfaceSize(const Size(820, 1100));
    await t.pumpAndSettle();
    expect(tree, findsNothing);
    expect(info, findsNothing);
    expect(find.text('新建样品'), findsOneWidget);
    expect(api.writes, 0);
    await click(t, find.byTooltip('显示或收起样品树'));
    expect(find.text('新建样品'), findsNothing);
    await click(t, find.byTooltip('显示或收起样品树'));
    expect(find.text('新建样品'), findsOneWidget);
    await t.binding.setSurfaceSize(const Size(1540, 1250));
    await t.pumpAndSettle();
    expect(t.getCenter(tree).dx, greaterThan(t.getCenter(info).dx));
    await click(t, find.byTooltip('侧栏布局'));
    await click(t, find.text('恢复默认侧栏与分屏比例'));
    expect(t.getCenter(tree).dx, lessThan(t.getCenter(info).dx));
    expect(t.getSize(tree).width, 248);
    expect(t.getSize(info).width, 218);
    expect(api.session['ratio'], .5);
    expect(api.session['tabs'].length, 12);
    expect(api.session['active'], 'a00');
    expect(api.session['pinned'], 'ra02');
  });
  testWidgets(
      'high density window preserves the pin, hidden state and orientation',
      (t) async {
    final api = PanelsApi();
    api.session.addAll({'treeRight': true, 'hideTree': false});
    t.view.devicePixelRatio = 2;
    t.view.physicalSize = const Size(1366, 768);
    addTearDown(t.view.resetDevicePixelRatio);
    addTearDown(t.view.resetPhysicalSize);
    await t.pumpWidget(
        MaterialApp(home: Scaffold(body: ProjectsDialog(api: api))));
    await t.pumpAndSettle();
    expect(tree, findsNothing);
    expect(info, findsNothing);
    expect(t.getSize(editor).height, greaterThan(0));
    expect(find.byType(ReferencePane), findsOneWidget);
    expect(api.writes, 0);
    t.view.physicalSize = const Size(3200, 2200);
    await t.pumpAndSettle();
    expect(t.getCenter(tree).dx, greaterThan(t.getCenter(info).dx));
    expect(api.session['pinned'], 'ra02');
  });
  testWidgets(
      'compact menu changes future docking while maintaining side visibility',
      (t) async {
    final model = DocumentLayout()..open(OpenDocument('a', null, 'source'));
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SizedBox(
                width: 350,
                child: StatefulBuilder(
                    builder: (_, change) => DocumentBar(
                        layout: model,
                        label: (d) => d.id,
                        select: (_) {},
                        close: (_) {},
                        change: change,
                        busy: false))))));
    await click(t, find.byTooltip('侧栏布局'));
    await click(t, find.text('宽屏时样品树移至右侧'));
    expect(model.treeRight, true);
    await click(t, find.byTooltip('侧栏布局'));
    await click(t, find.text('收起样品树'));
    expect(model.hideTree, true);
  });
}
