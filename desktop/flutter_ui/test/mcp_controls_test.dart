import 'dart:convert';
import 'dart:ui' as ui;

import 'package:crystal_ui/ui/mcp_controls.dart';
import 'package:crystal_ui/ui/studio_controls.dart' show StudioAction;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

class _Panel {
  _Panel(this.t) {
    t.binding.handleAppLifecycleStateChanged(ui.AppLifecycleState.resumed);
    addTearDown(controls.dispose);
  }
  final WidgetTester t;
  final controls = McpControls();

  Future<void> mount(Widget body) async {
    await t.pumpWidget(MaterialApp(home: Scaffold(body: body)));
    await t.pumpAndSettle();
  }

  Future<Map<String, dynamic>> run(String action,
      [Map<String, dynamic> args = const {}]) async {
    Map<String, dynamic>? result;
    Object? error;
    controls.execute({'action': action, ...args}).then((v) {
      result = v;
    }, onError: (Object e) {
      error = e;
    });
    for (int i = 0; result == null && error == null && i < 120; i++) {
      await t.pump(const Duration(milliseconds: 20));
    }
    if (error != null) throw error!;
    expect(result, isNotNull, reason: '${action} timed out');
    if (action != 'inspect') expect(result, {'ok': true});
    return result!;
  }

  Future<void> blocked(String action,
      [Map<String, dynamic> args = const {}]) async {
    try {
      await run(action, args);
      fail('Unexpectedly accepted $action');
    } on FormatException catch (e) {
      expect(e.source, isNull);
      expect(e.message, isNot(contains('test-secret')));
    }
  }

  Future<List<Map<String, dynamic>>> inspect() async {
    final result = await run('inspect');
    expect(result['width'], 800);
    expect(result['height'], 600);
    return (result['nodes'] as List).cast<Map<String, dynamic>>();
  }

  Future<Map<String, dynamic>> node(String label) async {
    final rows = await inspect();
    final filtered = rows.where((r) => r['label'] == label);
    expect(filtered, hasLength(1),
        reason: jsonEncode(rows)
            .substring(0, jsonEncode(rows).length.clamp(0, 1700)));
    return filtered.single;
  }

  Future<Map<String, dynamic>> ref(String label) async =>
      {'node': (await node(label))['id']};
}

void main() {
  testWidgets(
      'Visible buttons, real hit coordinates, disabled buttons and one-shot IDs',
      (t) async {
    final p = _Panel(t);
    int pressed = 0;
    await p.mount(Center(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
      FilledButton(
          onPressed: () => pressed++, child: const Text('Review preview')),
      IconButton(
          onPressed: () => pressed++,
          icon: const Icon(Icons.home),
          tooltip: 'Home'),
      const FilledButton(onPressed: null, child: Text('Unavailable')),
      const Offstage(child: Text('Invisible')),
      Opacity(
          opacity: 0,
          child: FilledButton(
              onPressed: () => pressed++, child: const Text('Transparent'))),
    ])));
    final label = await p.node('Review preview');
    expect(label['role'], 'button');
    expect(label['enabled'], true);
    expect(label['actions'], contains('tap'));
    final current = {'node': label['id']};
    await p.run('tap', current);
    expect(pressed, 1);
    await p.blocked('tap', current);
    final screen = await p.inspect();
    expect(screen.map((v) => v['label']), isNot(contains('Invisible')));
    expect(screen.map((v) => v['label']), isNot(contains('Transparent')));
    final home = screen.singleWhere((v) => v['label'] == 'Home');
    await p.run('tap', {'x': home['x'], 'y': home['y']});
    expect(pressed, 2);
    final disabled = await p.node('Unavailable');
    expect(disabled['enabled'], false);
    await p.blocked('tap', {'node': disabled['id']});
    await p.inspect();
    final at = t.getCenter(find.text('Unavailable'));
    await p.blocked('tap', {'x': at.dx, 'y': at.dy});
    expect(pressed, 2);
  });

  testWidgets(
      'Fresh inspection replaces IDs and a pending request cannot be retargeted',
      (t) async {
    final p = _Panel(t);
    final tapped = <String>[];
    await p.mount(Center(
        child: Row(mainAxisSize: MainAxisSize.min, children: [
      for (final name in ['First', 'Second'])
        TextButton(onPressed: () => tapped.add(name), child: Text(name)),
    ])));
    final obsolete = await p.ref('First');
    final current = await p.ref('Second');
    await p.blocked('tap', obsolete);
    await p.blocked('tap', current);
    final rows = await p.inspect();
    final request = <String, dynamic>{
      'action': 'tap',
      'node': rows.singleWhere((n) => n['label'] == 'First')['id'],
    };
    final pending = p.controls.execute(request);
    request['node'] = rows.singleWhere((n) => n['label'] == 'Second')['id'];
    for (var i = 0; i < 8; i++) {
      await t.pump(const Duration(milliseconds: 20));
    }
    expect(await pending, {'ok': true});
    expect(tapped, ['First']);
  });

  testWidgets(
      'A newly covering control cancels pointer down before tap is accepted',
      (t) async {
    final p = _Panel(t);
    int invoked = 0;
    bool covered = false;
    await p.mount(StatefulBuilder(
        builder: (context, setState) => Stack(children: [
              Center(
                  child: Listener(
                onPointerDown: (_) => setState(() => covered = true),
                child: TextButton(
                    onPressed: () => invoked++, child: const Text('Preview')),
              )),
              if (covered)
                Positioned.fill(
                    child: GestureDetector(
                  behavior: HitTestBehavior.opaque,
                  onTap: () => invoked++,
                  child: const Center(child: Text('New dialog')),
                )),
            ])));
    await p.blocked('tap', await p.ref('Preview'));
    expect(covered, isTrue);
    expect(invoked, 0);
  });

  testWidgets(
      'Typing uses the field formatter and callback, never exposes fields or changes protected inputs',
      (t) async {
    final p = _Panel(t);
    final a = TextEditingController(text: 'existing-value');
    final b = TextEditingController(text: 'test-secret');
    addTearDown(a.dispose);
    addTearDown(b.dispose);
    String? changed;
    await p.mount(Column(children: [
      TextField(
          controller: a,
          onChanged: (v) => changed = v,
          inputFormatters: [FilteringTextInputFormatter.digitsOnly],
          decoration: const InputDecoration(labelText: 'Radius')),
      TextField(
          controller: b,
          obscureText: true,
          decoration: const InputDecoration(labelText: 'Password')),
      const TextField(
          readOnly: true, decoration: InputDecoration(labelText: 'Result')),
      const TextField(
          enabled: false, decoration: InputDecoration(labelText: 'Locked')),
      Semantics(obscured: true, child: const Text('test-secret')),
    ]));
    final rows = await p.inspect();
    expect(jsonEncode(rows), isNot(contains('test-secret')));
    expect(jsonEncode(rows), isNot(contains('existing-value')));
    expect(rows.where((v) => v['protected'] == true), isNotEmpty);
    await p.run('text', {...await p.ref('Radius'), 'value': '12.6 Å'});
    expect(changed, '126');
    expect(a.text, '126');
    await p.blocked('text', {...await p.ref('Result'), 'value': '1'});
    for (final index in [1, 3]) {
      final c = t.getCenter(find.byType(TextField).at(index));
      await p.inspect();
      await p.blocked('text', {'x': c.dx, 'y': c.dy, 'value': 'test-secret'});
      await p.inspect();
      await p.blocked('tap', {'x': c.dx, 'y': c.dy});
    }
    expect(b.text, 'test-secret');
    expect(changed, '126');
    await t.pumpAndSettle();
  });

  testWidgets(
      'Gesture recognizers receive mouse hover, double tap, long press, drag and scroll',
      (t) async {
    final p = _Panel(t);
    int hover = 0, twice = 0, held = 0;
    double dx = 0;
    final controller = ScrollController();
    addTearDown(controller.dispose);
    await p.mount(Column(children: [
      MouseRegion(
          onHover: (_) => hover++,
          child: GestureDetector(
              behavior: HitTestBehavior.opaque,
              onDoubleTap: () => twice++,
              onLongPress: () => held++,
              onPanUpdate: (e) => dx += e.delta.dx,
              child: const SizedBox(
                  width: 380,
                  height: 150,
                  child: Center(child: Text('Plot'))))),
      Expanded(
          child: ListView.builder(
              controller: controller,
              itemCount: 100,
              itemExtent: 50,
              itemBuilder: (context, i) => Text('Entry $i')))
    ]));
    await p.run('hover', await p.ref('Plot'));
    expect(hover, greaterThan(0));
    await p.run('doubleTap', await p.ref('Plot'));
    expect(twice, 1);
    await p.run('longPress', await p.ref('Plot'));
    expect(held, 1);
    final canvas = await p.node('Plot');
    await p.run('drag',
        {'node': canvas['id'], 'toX': canvas['x'] + 80, 'toY': canvas['y']});
    expect(dx, greaterThan(30));
    final rows = await p.inspect();
    expect(rows.map((e) => e['label']), isNot(contains('Entry 15')));
    await p.run('scroll', {'x': 200, 'y': 350, 'dy': 500});
    await t.pumpAndSettle();
    expect(controller.offset, greaterThan(100));
    expect((await p.inspect()).map((e) => e['label']), contains('Entry 15'));
  });

  testWidgets(
      'A modal blocks old coordinates and back cannot exit the application',
      (t) async {
    final p = _Panel(t);
    int count = 0;
    await p.mount(Builder(
        builder: (context) => Column(children: [
              TextButton(
                  onPressed: () => count++, child: const Text('Background')),
              TextButton(
                  onPressed: () => showDialog<void>(
                      context: context,
                      builder: (_) =>
                          const AlertDialog(title: Text('Review changes'))),
                  child: const Text('Open modal')),
            ])));
    final old = await p.node('Background');
    await t.tap(find.text('Open modal'));
    await t.pumpAndSettle();
    await p.blocked('tap', {'node': old['id']});
    final visible = await p.inspect();
    expect(visible.map((e) => e['label']), isNot(contains('Background')));
    await p.blocked('tap', {'x': old['x'], 'y': old['y']});
    expect(count, 0);
    await p.inspect();
    await p.run('back');
    await t.pumpAndSettle();
    expect(find.text('Review changes'), findsNothing);
    await p.inspect();
    await p.blocked('back');
  });

  testWidgets(
      'Malformed targets, replacement labels, background windows and disposed sessions fail closed',
      (t) async {
    final p = _Panel(t);
    int count = 0;
    Widget page(String label) =>
        Center(child: TextButton(onPressed: () => count++, child: Text(label)));
    await p.mount(page('First'));
    final target = await p.ref('First');
    await p.mount(page('Second'));
    await p.blocked('tap', target);
    for (final a in [
      {'x': double.nan, 'y': 3},
      {'x': 800.0, 'y': 20.0},
      {'x': 20.0, 'y': -10.0},
      {'node': 'other', 'x': 2, 'y': 3},
      {'node': 2},
      {'x': 1, 'y': 1, 'path': 'test-secret'}
    ]) {
      await p.inspect();
      await p.blocked('tap', a);
    }
    await p.blocked('inspect', {'extra': 1});
    final ref = await p.ref('Second');
    t.binding.handleAppLifecycleStateChanged(ui.AppLifecycleState.inactive);
    try {
      await p.blocked('tap', ref);
      await p.blocked('inspect');
    } finally {
      t.binding.handleAppLifecycleStateChanged(ui.AppLifecycleState.resumed);
    }
    p.controls.dispose();
    await p.blocked('inspect');
    expect(count, 0);
  });

  testWidgets(
      'Switch, dropdown menu, and scrollable control labels stay distinct',
      (t) async {
    final p = _Panel(t);
    bool checked = false;
    int size = 1;
    await p.mount(StatefulBuilder(
        builder: (context, update) => Column(children: [
              Semantics(
                  label: 'Show axes',
                  child: Switch(
                      value: checked,
                      onChanged: (next) => update(() => checked = next))),
              DropdownButton<int>(
                  value: size,
                  items: const [
                    DropdownMenuItem(value: 1, child: Text('Small')),
                    DropdownMenuItem(value: 2, child: Text('Large')),
                  ],
                  onChanged: (next) => update(() => size = next!)),
              ListTile(
                  title: const Text('Output type'),
                  selected: true,
                  onTap: () => update(() => checked = !checked)),
            ])));
    final toggle = await p.node('Show axes');
    expect(toggle['checked'], false);
    await p.run('tap', {'node': toggle['id']});
    await t.pumpAndSettle();
    expect(checked, isTrue);
    expect((await p.node('Show axes'))['checked'], true);
    expect(
        (await p.inspect()).map((r) => r['label']), isNot(contains('Large')));
    await p.run('tap', await p.ref('Small'));
    await t.pumpAndSettle();
    await p.run('tap', await p.ref('Large'));
    await t.pumpAndSettle();
    expect(size, 2);
    final row = await p.node('Output type');
    expect(row['selected'], true);
    await p.run('tap', {'node': row['id']});
    expect(checked, isFalse);
  });

  testWidgets(
      'Visible controls must not leak a hidden route or a private field through coordinates',
      (t) async {
    final p = _Panel(t);
    int tapped = 0;
    await p.mount(Column(children: [
      IndexedStack(index: 1, children: [
        TextButton(onPressed: () => tapped++, child: const Text('Old panel')),
        const Text('Current panel'),
      ]),
      IgnorePointer(
          child: TextButton(
              onPressed: () => tapped++, child: const Text('Ignored'))),
      AbsorbPointer(
          child: TextButton(
              onPressed: () => tapped++, child: const Text('Blocked'))),
      Semantics(
          enabled: false,
          child: GestureDetector(
              onTap: () => tapped++, child: const Text('Disabled custom'))),
      const TextField(decoration: InputDecoration(labelText: 'API Key')),
      const TextField(
          obscureText: false,
          keyboardType: TextInputType.visiblePassword,
          decoration: InputDecoration(labelText: 'test-secret')),
      const TextField(
          autofillHints: [AutofillHints.oneTimeCode],
          decoration: InputDecoration(labelText: 'Verification')),
    ]));
    for (final label in [
      'Old panel',
      'Ignored',
      'Blocked',
      'Disabled custom'
    ]) {
      final c = t.getCenter(find.text(label, skipOffstage: false));
      final rows = await p.inspect();
      expect(rows.where((v) => v['label'] == label && v['enabled'] == true),
          isEmpty);
      await p.blocked('tap', {'x': c.dx, 'y': c.dy});
    }
    final rows = await p.inspect();
    expect(rows.where((r) => r['protected'] == true), hasLength(3));
    expect(jsonEncode(rows), isNot(contains('test-secret')));
    for (int i = 0; i < 3; i++) {
      final c = t.getCenter(find.byType(TextField).at(i));
      await p.inspect();
      await p.blocked('text', {'x': c.dx, 'y': c.dy, 'value': 'test-secret'});
    }
    expect(tapped, 0);
  });

  testWidgets(
      'Nested gestures keep their own hit rect and parent observers do not steal the screen',
      (t) async {
    final p = _Panel(t);
    int taps = 0, entered = 0;
    await p.mount(GestureDetector(
        onTap: () {},
        child: Column(children: [
          Semantics(
              label: 'Plot area',
              child: Listener(
                  onPointerSignal: (_) {},
                  child: GestureDetector(
                      onTap: () => taps++,
                      behavior: HitTestBehavior.opaque,
                      child: const SizedBox(width: 150, height: 80)))),
          MouseRegion(
              onHover: (_) => entered++, child: const Text('Hover details')),
          const Text('Static note')
        ])));
    final plot = await p.node('Plot area');
    expect(plot['width'], 150);
    expect(plot['actions'], containsAll(['tap', 'scroll']));
    await p.run('tap', {'node': plot['id']});
    expect(taps, 1);
    await p.run('hover', await p.ref('Hover details'));
    expect(entered, greaterThan(0));
    expect((await p.node('Static note'))['actions'], isEmpty);
  });

  testWidgets(
      'Losing focus cancels a pending long press and a busy or stale gesture cannot be replayed',
      (t) async {
    final p = _Panel(t);
    int fired = 0;
    await p.mount(Center(
        child: GestureDetector(
            onLongPress: () => fired++, child: const Text('Press and hold'))));
    final ref = await p.ref('Press and hold');
    final pending = p.controls.execute({'action': 'longPress', ...ref});
    final check = expectLater(pending, throwsFormatException);
    await t.pump(const Duration(milliseconds: 60));
    await t.pump(const Duration(milliseconds: 80));
    await p.blocked('inspect');
    void focus(ui.ViewFocusState state) =>
        t.binding.handleViewFocusChanged(ui.ViewFocusEvent(
            viewId: t.view.viewId,
            state: state,
            direction: ui.ViewFocusDirection.undefined));
    focus(ui.ViewFocusState.unfocused);
    await t.pump(const Duration(milliseconds: 700));
    await check;
    await p.blocked('inspect');
    focus(ui.ViewFocusState.focused);
    await p.blocked('longPress', ref);
    expect(fired, 0);
    final next = await p.ref('Press and hold');
    focus(ui.ViewFocusState.unfocused);
    focus(ui.ViewFocusState.focused);
    await p.run('longPress', next);
    expect(fired, 1);
  });

  testWidgets(
      'Workbench icon actions preserve semantic state and logical coordinates at 200% scale',
      (t) async {
    t.view.devicePixelRatio = 2;
    t.view.physicalSize = const Size(1600, 1200);
    addTearDown(t.view.resetPhysicalSize);
    addTearDown(t.view.resetDevicePixelRatio);
    final p = _Panel(t);
    int presses = 0;
    await p.mount(Center(
        child: Row(mainAxisSize: MainAxisSize.min, children: [
      StudioAction('Axes', Icons.architecture, () => presses++,
          tip: 'Toggle axes', selected: true, iconOnly: true),
      const StudioAction('Unavailable', Icons.add, null, iconOnly: true)
    ])));
    final button = await p.node('Axes');
    expect(button['selected'], true);
    final c = t.getCenter(find.byIcon(Icons.architecture));
    expect(button['x'], closeTo(c.dx, 1));
    expect(button['y'], closeTo(c.dy, 1));
    await p.run('tap', {'x': button['x'], 'y': button['y']});
    expect(presses, 1);
    final off = await p.node('Unavailable');
    expect(off['enabled'], false);
    expect(off['actions'], isEmpty);
  });

  testWidgets(
      'Back honors a non-dismissible dialog and can return from a normal route',
      (t) async {
    final p = _Panel(t);
    await p.mount(Builder(
        builder: (ctx) => Column(children: [
              TextButton(
                  onPressed: () => showDialog<void>(
                      context: ctx,
                      barrierDismissible: false,
                      builder: (d) => AlertDialog(
                              title: const Text('Required choice'),
                              actions: [
                                TextButton(
                                    onPressed: () => Navigator.pop(d),
                                    child: const Text('Cancel'))
                              ])),
                  child: const Text('Choose')),
              TextButton(
                  onPressed: () => Navigator.of(ctx).push(
                      MaterialPageRoute<void>(
                          builder: (_) => const Scaffold(
                              body: Center(child: Text('Subpage'))))),
                  child: const Text('Next')),
            ])));
    await p.run('tap', await p.ref('Choose'));
    await t.pumpAndSettle();
    await p.inspect();
    await p.blocked('back');
    expect(find.text('Required choice'), findsOneWidget);
    await p.run('tap', await p.ref('Cancel'));
    await t.pumpAndSettle();
    await p.run('tap', await p.ref('Next'));
    await t.pumpAndSettle();
    await p.inspect();
    await p.run('back');
    await t.pumpAndSettle();
    expect(find.text('Next'), findsOneWidget);
  });

  testWidgets(
      'Sensitive widget labels and clipped controls do not allow inferred actions',
      (t) async {
    final p = _Panel(t);
    int calls = 0;
    await p.mount(Column(children: [
      const TextField(decoration: InputDecoration(label: Text('API key'))),
      const TextField(decoration: InputDecoration(labelText: '普通参数')),
      Stack(children: [
        TextButton(onPressed: () => calls++, child: const Text('Underneath')),
        const Positioned.fill(child: ColoredBox(color: Colors.white)),
      ]),
      Semantics(
          hidden: true,
          child: TextButton(
              onPressed: () => calls++, child: const Text('Hidden'))),
      const Text('Label'),
    ]));
    final snapshot = await p.inspect();
    expect(snapshot.where((n) => n['protected'] == true), hasLength(1));
    expect(snapshot.map((r) => r['label']), isNot(contains('Underneath')));
    expect(snapshot.map((r) => r['label']), isNot(contains('Hidden')));
    final field = await p.ref('普通参数');
    await p.blocked('text', {...field, 'value': 'a' * 4097});
    await p.blocked('text', {...field, 'value': 'stale'});
    expect(calls, 0);
  });
}
