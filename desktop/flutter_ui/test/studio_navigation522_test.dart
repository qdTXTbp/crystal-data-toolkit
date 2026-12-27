import 'package:crystal_ui/ui/command_icons.dart';
import 'package:crystal_ui/ui/command_registry.dart';
import 'package:crystal_ui/ui/studio_controls.dart';
import 'package:crystal_ui/ui/studio_hub.dart';
import 'package:crystal_ui/ui/studio_frame.dart';
import 'package:crystal_ui/ui/studio_sources.dart';
import 'package:crystal_ui/ui/spectrum_inspector.dart';
import 'package:crystal_ui/ui/spectrum_view.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

import 'studio_workflow_test.dart' show StudioApi, start, click;

Finder keyOf(String key) => find.byKey(ValueKey(key));

class _Nav {
  late BuildContext home;
  final calls = <String>[];
  bool english = false;
  late final hub = StudioHub(
      current: () => const CommandContext(),
      isEnglish: () => english,
      execute: (id) async { calls.add(id); },
      context: () => home,
      report: (reason) => fail(reason));

  Future<void> open(WidgetTester t, {bool compact = false}) async {
    await t.binding.setSurfaceSize(Size(compact ? 540 : 1366, 900));
    addTearDown(() async {
      await t.pumpWidget(const SizedBox());
      hub.dispose();
      await t.binding.setSurfaceSize(null);
    });
    await t.pumpWidget(MaterialApp(home: Builder(builder: (ctx) {
      home = ctx;
      return Scaffold(body: SizedBox(width: compact ? 52 : 235,
        child: StudioNavigation(
          hub: hub, tree: const SizedBox(), small: compact, selected: 'home',
          close: (){}, toggleTree: (){})));
    })));
    await t.pumpAndSettle();
  }

  Future<void> visit(WidgetTester t, String area) async {
    await click(t, 'area-$area');
    expect(keyOf('scope-$area'), findsOneWidget);
    final visible = t.widgetList<Material>(find.byType(Material))
        .map((m)=>m.key).whereType<ValueKey<String>>()
        .map((k)=>k.value).where((id)=>id.startsWith('cmd-'));
    expect(visible, isNotEmpty, reason: area);
    for (final key in visible) {
      expect(commandById(key.substring(4)).area, area, reason: key);
    }
  }
}

void main(){
  test('Every reachable command, section, category and intake kind has a distinct glyph', () {
    expect(commandIcons.keys.toSet(), commandRegistry.map((c)=>c.id).toSet());
    expect(areaIcons.keys.toSet(), commandAreas.keys.toSet());
    expect(groupIcons.keys.toSet(), commandRegistry.map((c)=>c.group).toSet());
    expect(areaIcons['home'], commandIcon('home'));
    final icons = [
      ...commandIcons.values, for (final a in areaIcons.entries) if(a.key!='home') a.value,
      ...groupIcons.values, ...sourceIcons.values, sciencePerspective, scienceObjectTree, scienceSeedPeak,
      scienceDistance, scienceAngle, scienceTorsion, scienceProjection, scienceSupercell,
      sciencePickAtom, scienceSectionPlane, scienceAtomicStyle,
    ];
    final unique = icons.map((v)=>(v.fontFamily, v.codePoint)).toSet();
    expect(unique, hasLength(icons.length));
    expect(()=>commandIcon('unknown'), throwsArgumentError);
  });

  test('Point/run summary does not fill the tree with missing-value placeholders', () {
    expect(sourceConditions({},false), isEmpty);
    expect(sourceConditions({'metadata':{'conditions':{'point':' P1 ','run':0}}},false), ['测点 P1','测次 0']);
    expect(sourceConditions({'metadata':{'observation':{'测点':'P2','测次':' '}}},true), ['Point P2']);
  });

  for(final compact in [false,true]) {
    testWidgets('Each area opens its own scoped page · compact $compact', (t) async {
      final nav=_Nav()..english = compact;
      await nav.open(t, compact:compact);
      await click(t,'area-home');
      expect(nav.calls, ['home']);
      for(final area in commandAreas.keys.where((k)=>k!='home')){
        await nav.visit(t,area);
        expect(find.descendant(of:keyOf('scope-$area'), matching:find.text(nav.hub.areaLabel(area))),findsOneWidget);
        await t.tap(find.byType(CloseButton).last);
        await t.pumpAndSettle();
        expect(find.byType(CommandDirectory), findsNothing);
      }
      expect(t.takeException(),isNull);
    });
  }

  testWidgets('Settings restricts search until requested, retains the query and dispatches each action once', (t) async {
    final nav=_Nav();
    await nav.open(t);
    await nav.visit(t,'settings');
    final field=keyOf('directory-search');
    await t.enterText(field,'物相对照');
    await t.pumpAndSettle();
    expect(keyOf('cmd-xrd'),findsNothing);
    await click(t,'directory-expand-search');
    expect(keyOf('scope-all'), findsOneWidget);
    expect(t.widget<TextField>(field).controller!.text,'物相对照');
    expect(keyOf('cmd-xrd'), findsOneWidget);
    await click(t,'directory-toggle-scope');
    expect(keyOf('scope-settings'), findsOneWidget);
    expect(keyOf('cmd-xrd'), findsNothing);
    expect(t.widget<TextField>(field).controller!.text,'物相对照');
    final ids=commandRegistry.where((c)=>c.area=='settings').map((c)=>c.id).toList();
    for(final id in ids){
      if(nav.calls.isNotEmpty) await nav.visit(t,'settings');
      await t.enterText(field,id);
      await t.pumpAndSettle();
      await click(t,'cmd-$id');
      expect(nav.calls.last,id);
    }
    expect(nav.calls,ids);
    expect(t.takeException(),isNull);
  });

  testWidgets('A direct XRD title is ahead of favorited general-purpose peak commands', (t) async {
    final nav=_Nav();
    await nav.open(t);
    nav.hub.pinned.add('peaks');
    nav.hub.favorites.add('fit');
    await nav.visit(t,'tools');
    await t.enterText(keyOf('directory-search'),'xRd');
    await t.pumpAndSettle();
    expect(keyOf('cmd-xrd.compare').hitTestable(),findsOneWidget);
    if(keyOf('cmd-peaks').evaluate().isNotEmpty) {
      expect(t.getTopLeft(keyOf('cmd-xrd.compare')).dy,lessThan(t.getTopLeft(keyOf('cmd-peaks')).dy));
    }
    await click(t,'directory-toggle-scope');
    expect(find.text('CIF 与实测 XRD 比对').hitTestable(),findsOneWidget);
  });

  testWidgets(
      'Icon-only controls have a name, visible keyboard hint, and disabled state',
      (t) async {
    int hits = 0;
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Row(children: [
      StudioAction('透视', sciencePerspective, () => hits++,
          iconOnly: true, tip: '近大远小'),
      const StudioAction('归档', Icons.archive_outlined, null,
          iconOnly: true, tip: '请先应用预览'),
      StudioAction('移动', Icons.pan_tool_outlined, () {}, iconOnly: true)
    ]))));
    await t.sendKeyEvent(LogicalKeyboardKey.tab);
    await t.pump(const Duration(milliseconds: 400));
    expect(find.text('透视\n近大远小'), findsOneWidget);
    expect(find.bySemanticsLabel('透视'), findsOneWidget);
    final semantics = t.getSemantics(find.bySemanticsLabel('透视'));
    expect(semantics.hint, '近大远小');
    expect(semantics.tooltip, isEmpty);
    final disabledSemantics = t.getSemantics(find.bySemanticsLabel('归档'));
    expect(disabledSemantics.hint, '请先应用预览');
    expect(disabledSemantics.tooltip, isEmpty);
    await t.sendKeyEvent(LogicalKeyboardKey.enter);
    await t.pumpAndSettle();
    expect(hits, 1);
    await t.sendKeyEvent(LogicalKeyboardKey.tab);
    await t.pumpAndSettle();
    expect(find.text('透视\n近大远小'), findsNothing);
    expect(find.text('移动'), findsOneWidget);
    await t.sendKeyDownEvent(LogicalKeyboardKey.shiftLeft);
    await t.sendKeyEvent(LogicalKeyboardKey.tab);
    await t.sendKeyUpEvent(LogicalKeyboardKey.shiftLeft);
    await t.pumpAndSettle();
    expect(find.text('移动'), findsNothing);
    expect(find.text('透视\n近大远小'), findsOneWidget);
    final btn = t.widget<TextButton>(find.byType(TextButton).at(1));
    expect(btn.onPressed, isNull);
    expect(btn.style!.foregroundColor!.resolve({WidgetState.disabled})!.a,
        lessThan(.7));
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Inspector jumps to the source, never duplicates when resized and opens the actual peak table',
      (t) async {
    final api = StudioApi();
    await start(t, api);
    await click(t, 'run-peaks');
    await click(t, 'run-spectrum.preview');
    final doc = t.widget<SpectrumView>(find.byType(SpectrumView)).doc;
    // A tall window opens the preview's peak table automatically.
    expect(doc.tableTab, 'peaks');
    expect(keyOf('trace-tab-peaks').hitTestable(), findsOneWidget);
    await click(t, 'trace-tab-data');
    expect(doc.tableTab, 'input');
    await click(t, 'trace-sheet');
    expect(keyOf('trace-tab-peaks'), findsNothing);
    await click(t, 'trace-peaks');
    expect(doc.tableTab, 'peaks');
    expect(t.widget<StudioAction>(keyOf('trace-tab-peaks')).selected, isTrue);
    expect(find.byType(SpectrumInspector), findsOneWidget);
    final showSource =
        find.byWidgetPredicate((w) => w is StudioAction && w.caption == '查看来源');
    expect(showSource.hitTestable(), findsOneWidget);
    expect(t.getSemantics(showSource).label, '查看来源');
    await t.tap(showSource);
    await t.pumpAndSettle();
    expect(doc.inspectTool, isNull);
    // At full height both headings fit, so use a shorter dock to verify scrolling.
    await t.binding.setSurfaceSize(const Size(1366, 470));
    await t.pumpAndSettle();
    final position =
        Scrollable.of(t.element(find.byType(SpectrumInspector))).position;
    expect(position.pixels, 0);
    await click(t, 'inspector-jump');
    expect(find.text('回到顶部'), findsOneWidget);
    final source = find.descendant(
        of: find.byType(PopupMenuItem<BuildContext>),
        matching: find.text('原件与选区'));
    await t.tap(source);
    await t.pumpAndSettle();
    expect(find.text('原件与选区').hitTestable(), findsOneWidget);
    expect(position.pixels, greaterThan(0));
    await click(t, 'inspector-jump');
    await t.tap(find.text('回到顶部'));
    await t.pumpAndSettle();
    expect(find.text('预览结果').hitTestable(), findsOneWidget);
    expect(position.pixels, 0);
    await t.binding.setSurfaceSize(const Size(770, 710));
    await t.pumpAndSettle();
    expect(find.byType(SpectrumInspector), findsNothing);
    final inspect =
        find.byWidgetPredicate((w) => w is StudioAction && w.caption == '检查器');
    expect(inspect.hitTestable(), findsOneWidget);
    expect(t.getSemantics(inspect).label, '检查器');
    await t.tap(inspect);
    await t.pumpAndSettle();
    expect(find.byType(SpectrumInspector), findsOneWidget);
    await t.binding.setSurfaceSize(const Size(1450, 900));
    await t.pumpAndSettle();
    expect(find.byType(SpectrumInspector), findsOneWidget);
    expect(keyOf('inspector-jump'), findsOneWidget);
    expect(t.widget<SpectrumView>(find.byType(SpectrumView)).doc, same(doc));
    expect(t.takeException(), isNull);
  });
}
