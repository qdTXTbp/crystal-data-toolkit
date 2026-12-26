import 'package:crystal_ui/ui/command_registry.dart';
import 'package:crystal_ui/ui/studio_hub.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

const _empty = CommandContext();
final _ids = [
  for (final disabled in [false, true])
    for (final item in commandRegistry)
      if (item.id != 'command.search' &&
          (item.disabled(_empty) != null) == disabled)
        item.id,
];
final _query = find.byKey(const Key('directory-search'));
Finder _result(String id) => find.byKey(ValueKey('cmd-$id'));

class _Directory {
  _Directory({this.english = false});
  late BuildContext home;
  final called = <String>[];
  bool english;
  late final hub = StudioHub(
    context: () => home,
    current: () => _empty,
    isEnglish: () => english,
    report: (error) => fail(error),
    execute: (id) async {
      called.add(id);
    },
  );
  Future<void> open(WidgetTester t, Size size, {double scale = 1}) async {
    await t.binding.setSurfaceSize(size);
    addTearDown(() => t.binding.setSurfaceSize(null));
    addTearDown(hub.dispose);
    await t.pumpWidget(MaterialApp(
      home: Builder(builder: (context) {
        home = context;
        return const Scaffold();
      }),
      builder: (context, child) => MediaQuery(
          data: MediaQuery.of(context)
              .copyWith(textScaler: TextScaler.linear(scale)),
          child: child!),
    ));
    hub.run('command.search');
    await t.pumpAndSettle();
    expect(t.widget<TextField>(_query).focusNode!.hasFocus, isTrue);
  }
}

void _visible(WidgetTester t, String id) {
  final row = _result(id);
  expect(row, findsOneWidget, reason: id);
  final widget = t.widget<Material>(row);
  expect(widget.color, Theme.of(t.element(row)).colorScheme.primaryContainer,
      reason: 'Selected $id');
  final viewport = t.getRect(
      find.ancestor(of: row, matching: find.byType(CustomScrollView)).first);
  final bounds = t.getRect(row);
  expect(bounds.top, greaterThanOrEqualTo(viewport.top - .55), reason: id);
  if (bounds.height <= viewport.height) {
    expect(bounds.bottom, lessThanOrEqualTo(viewport.bottom + .55), reason: id);
  } else {
    expect(bounds.top, closeTo(viewport.top, .55), reason: id);
  }
  expect(t.takeException(), isNull);
}

Future<void> _step(WidgetTester t, {bool up = false}) async {
  await t.sendKeyEvent(
      up ? LogicalKeyboardKey.arrowUp : LogicalKeyboardKey.arrowDown);
  await t.pumpAndSettle();
}

void main() {
  testWidgets(
      'IME composition keeps Enter and arrows until the word is committed',
      (t) async {
    final app = _Directory();
    await app.open(t, const Size(683, 384));
    await t.showKeyboard(_query);
    t.testTextInput.updateEditingValue(const TextEditingValue(
        text: '显微测量',
        selection: TextSelection.collapsed(offset: 4),
        composing: TextRange(start: 0, end: 4)));
    await t.pumpAndSettle();
    _visible(t, 'micro');
    await _step(t);
    await t.sendKeyEvent(LogicalKeyboardKey.enter);
    await t.pumpAndSettle();
    expect(find.byType(AlertDialog), findsNothing);
    expect(app.called, isEmpty);
    _visible(t, 'micro');
  });

  for (final key in [
    LogicalKeyboardKey.enter,
    LogicalKeyboardKey.numpadEnter
  ]) {
    testWidgets('Hardware ${key.keyLabel} executes only the active row once',
        (t) async {
      final app = _Directory(english: true);
      await app.open(t, const Size(683, 384));
      await _step(t);
      _visible(t, _ids[1]);
      await t.sendKeyEvent(key);
      await t.pumpAndSettle();
      expect(app.called, [_ids[1]]);
    });
  }

  testWidgets(
      'Repeated keys across unbuilt rows still highlight the exact command',
      (t) async {
    final app = _Directory(english: true);
    await app.open(t, const Size(513, 350), scale: 1.45);
    await t.sendKeyDownEvent(LogicalKeyboardKey.arrowDown);
    for (int i = 1; i < 110; i++) {
      await t.sendKeyRepeatEvent(LogicalKeyboardKey.arrowDown);
    }
    await t.sendKeyUpEvent(LogicalKeyboardKey.arrowDown);
    await t.pumpAndSettle();
    _visible(t, _ids[110]);
    await t.sendKeyDownEvent(LogicalKeyboardKey.arrowUp);
    for (int i = 1; i < 102; i++) {
      await t.sendKeyRepeatEvent(LogicalKeyboardKey.arrowUp);
    }
    await t.sendKeyUpEvent(LogicalKeyboardKey.arrowUp);
    await t.pumpAndSettle();
    _visible(t, _ids[8]);
  });

  testWidgets(
      'Submitting a disabled command keeps the directory open and returns focus',
      (t) async {
    final app = _Directory();
    await app.open(t, const Size(683, 384));
    await t.enterText(_query, 'micro');
    await t.pumpAndSettle();
    _visible(t, 'micro');
    await t.sendKeyEvent(LogicalKeyboardKey.enter);
    await t.pumpAndSettle();
    expect(find.byType(AlertDialog), findsOneWidget);
    expect(app.called, isEmpty);
    await t.tap(find.text('返回'));
    await t.pumpAndSettle();
    _visible(t, 'micro');
  });

  for (final english in [false, true]) {
    testWidgets(
        'Actual row heights keep the active command visible in ${english ? "English" : "Chinese"}',
        (t) async {
      final app = _Directory(english: english);
      await app.open(t, english ? const Size(515, 372) : const Size(683, 384),
          scale: english ? 1.45 : 1.2);
      _visible(t, _ids.first);
      await _step(t, up: true);
      _visible(t, _ids.first);
      for (int i = 1; i <= 38; i++) {
        await _step(t);
        _visible(t, _ids[i]);
      }
      for (int i = 37; i >= 5; i--) {
        await _step(t, up: true);
        _visible(t, _ids[i]);
      }
      await t.testTextInput.receiveAction(TextInputAction.done);
      await t.pumpAndSettle();
      expect(app.called, [_ids[5]]);
    });
  }

  testWidgets(
      'Pinned and reordered results preserve ID through resize and locale change',
      (t) async {
    final app = _Directory();
    await app.open(t, const Size(1040, 706));
    for (int i = 0; i < 14; i++) {
      await _step(t);
    }
    final wanted = _ids[14];
    _visible(t, wanted);
    app.hub.toggle(app.hub.pinned, wanted);
    await t.pumpAndSettle();
    _visible(t, wanted);
    app.hub.change(() {
      app.english = true;
      app.hub.pinned.clear();
    });
    await t.binding.setSurfaceSize(const Size(486, 350));
    await t.pumpAndSettle();
    _visible(t, wanted);
    await t.testTextInput.receiveAction(TextInputAction.done);
    await t.pumpAndSettle();
    expect(app.called, [wanted]);
  });

  testWidgets(
      'Clearing a long search and finishing an empty one cannot dispatch a stale row',
      (t) async {
    final app = _Directory(english: true);
    await app.open(t, const Size(683, 384));
    await t.enterText(_query, 'quick');
    await t.pumpAndSettle();
    for (int i = 0; i < 14; i++) {
      await _step(t);
    }
    await t
        .tap(find.descendant(of: _query, matching: find.byIcon(Icons.clear)));
    await t.pumpAndSettle();
    _visible(t, _ids.first);
    await t.enterText(_query, 'no matching command 4387');
    await t.pumpAndSettle();
    await t.testTextInput.receiveAction(TextInputAction.done);
    await t.pumpAndSettle();
    expect(app.called, isEmpty);
    await t.enterText(_query, 'example.raman');
    await t.pumpAndSettle();
    _visible(t, 'example.raman');
    await t.testTextInput.receiveAction(TextInputAction.done);
    await t.pumpAndSettle();
    expect(app.called, ['example.raman']);
  });

  testWidgets(
      'Submitting an offscreen pointer reveals it before running anything',
      (t) async {
    final app = _Directory(english: true);
    await app.open(t, const Size(610, 380));
    await _step(t);
    final first = _ids[1];
    _visible(t, first);
    final results = find
        .ancestor(of: _result(first), matching: find.byType(CustomScrollView))
        .first;
    await t.drag(results, const Offset(0, -900));
    await t.pumpAndSettle();
    expect(_result(first).hitTestable(), findsNothing);
    await t.testTextInput.receiveAction(TextInputAction.done);
    await t.pumpAndSettle();
    expect(app.called, isEmpty);
    _visible(t, first);
    await t.testTextInput.receiveAction(TextInputAction.done);
    await t.pumpAndSettle();
    expect(app.called, [first]);
  });
}
