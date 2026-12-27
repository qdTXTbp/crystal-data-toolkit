// Optional evidence: flutter test --no-pub --dart-define=CAPTURE_SCALES522=true
// test/ui_scale522_test.dart. Normal runs never create screenshots.
import 'package:crystal_ui/ui/first_run.dart';
import 'package:crystal_ui/ui/quick_curve_export.dart';
import 'package:crystal_ui/ui/spectrum_document.dart';
import 'package:crystal_ui/ui/spectrum_sessions.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

import 'first_run_test.dart' show StudyApi;
import 'studio_workflow_test.dart' show StudioApi;
import 'ui_scale_fixture522.dart';

const _sample = '合成样品 · 石英';
const _file = '石英角度校验 · 合成拉曼光谱.csv';
const _lo = 407.84267241379314;
const _hi = 490.4633620689655;

Finder _button(String label) => find.ancestor(
    of: find.text(label),
    matching: find.byWidgetPredicate((widget) => widget is ButtonStyleButton));

bool _focused(Element control) {
  final current = FocusManager.instance.primaryFocus?.context;
  if (current == null) return false;
  if (identical(current, control)) return true;
  var inside = false;
  current.visitAncestorElements((ancestor) {
    inside = identical(ancestor, control);
    return !inside;
  });
  return inside;
}

// Check all intermediate keyboard stops as well as the target. The body
// scrolls independently of the fixed footer in the first-run dialog.
void _checkFocus(WidgetTester t) {
  final body = find.descendant(
      of: find.byType(FirstRunDialog),
      matching: find.byType(SingleChildScrollView));
  if (body.evaluate().isEmpty || !_focused(t.element(body))) return;
  final viewport = t.getRect(body).inflate(.5);
  final focus = FocusManager.instance.primaryFocus!;
  final rect = focus.rect;
  expect(viewport.contains(rect.center), isTrue,
      reason: 'Focused $focus at $rect outside $viewport');
}

// Traverse the real route. Do not request focus or scroll a control into view.
Future<void> _tabTo(WidgetTester t, Finder control,
    {bool reverse = false}) async {
  expect(control, findsOneWidget);
  final target = t.element(control);
  for (var i = 0; i < 24; i++) {
    if (_focused(target)) {
      if (control.hitTestable().evaluate().isEmpty) {
        final focus = FocusManager.instance.primaryFocus!;
        final ctx = focus.context!;
        final scroll = Scrollable.maybeOf(ctx)?.position;
        final name =
            'focus-${(t.view.devicePixelRatio * 100).round()}-${MediaQuery.textScalerOf(ctx).scale(100).round()}';
        await captureScaleFocus(t, name);
        fail('$name $control ${t.getRect(control)} focus=${focus.rect} '
            'scroll=${scroll?.pixels} max=${scroll?.maxScrollExtent} viewport=${scroll?.viewportDimension}');
      }
      return;
    }
    if (reverse) await t.sendKeyDownEvent(LogicalKeyboardKey.shiftLeft);
    try {
      await t.sendKeyEvent(LogicalKeyboardKey.tab);
    } finally {
      if (reverse) await t.sendKeyUpEvent(LogicalKeyboardKey.shiftLeft);
    }
    await t.pumpAndSettle();
    _checkFocus(t);
  }
  fail(
      'Tab did not reach $control. Current focus: ${FocusManager.instance.primaryFocus}');
}

Future<void> _key(WidgetTester t, LogicalKeyboardKey key) async {
  await t.sendKeyEvent(key);
  await t.pumpAndSettle();
  expect(t.takeException(), isNull);
}

Future<void> _activate(WidgetTester t, Finder target,
    [LogicalKeyboardKey key = LogicalKeyboardKey.enter]) async {
  await _tabTo(t, target);
  await _key(t, key);
}

Future<void> _wizard(WidgetTester t, DialogScale scale) async {
  final context = await scale.mount(t);
  await t.runAsync(
      () => precacheImage(const AssetImage('assets/logo.png'), context));
  final api = StudyApi();
  addTearDown(api.close);
  final languages = <bool>[];
  final result =
      openSetup(context, api, startup: true, applyEnglish: languages.add);
  final next = _button('下一步');
  final back = _button('上一步');
  await scale
      .check(t, 'setup-language', [_button('下次提醒'), _button('跳过向导'), next]);
  expect(find.byKey(const Key('setup-logo')).hitTestable(), findsOneWidget);
  expect(find.text('欢迎使用晶体数据处理工具'), findsOneWidget);
  await _activate(t, find.widgetWithText(ListTile, '简体中文'));
  await _activate(t, next);

  await scale.check(t, 'setup-course', [back, next]);
  const course = '晶体 · 从 CIF 读出晶胞';
  final track = find.widgetWithText(ListTile, course);
  await _activate(t, track);
  expect(t.widget<ListTile>(track).selected, isTrue);
  await _activate(t, next);

  await scale.check(t, 'setup-components', [back, next]);
  final guide = find.widgetWithText(CheckboxListTile, '离线手册与课程');
  final updates = find.widgetWithText(SwitchListTile, '自动检查新版本');
  // Exercise wraparound at the end of the scrollable list.
  await _tabTo(t, updates);
  await _tabTo(t, guide);
  await scale.check(t, 'setup-keyboard', [back, next]);
  await _key(t, LogicalKeyboardKey.space);
  expect(t.widget<CheckboxListTile>(guide).value, isTrue);
  await _activate(t, next);

  // Prove the installation decision is reachable, then go back without
  // activating it. The only completed path saves language in the test fake.
  final install = _button('确认离线安装');
  await scale.check(t, 'setup-review', [back, install]);
  expect(find.text('离线手册与课程').hitTestable(), findsOneWidget);
  await _tabTo(t, install);
  expect(api.installed, isNull);
  await _activate(t, back);
  await _tabTo(t, updates, reverse: true);
  await _activate(t, guide, LogicalKeyboardKey.space);
  expect(t.widget<CheckboxListTile>(guide).value, isFalse);
  await _activate(t, next);

  final finish = _button('完成并开始学习');
  await scale.check(t, 'setup-finish', [back, finish]);
  expect(find.text('不安装额外组件。').hitTestable(), findsOneWidget);
  expect(find.text(course).hitTestable(), findsOneWidget);
  await _activate(t, finish);
  expect(find.byType(FirstRunDialog), findsNothing);
  final saved = await result;
  expect(saved?['language'], 'zh');
  expect(saved?['track'], '晶体与衍射');
  expect(languages, [false, false]);
  expect(api.installed, isNull);
  expect(api.opened, 0);
  expect(api.auto, isFalse);
}

Future<void> _spectrum(WidgetTester t, DialogScale scale) async {
  final context = await scale.mount(t);
  // StudioApi creates an in-memory 400–600 integer grid. No draft folder,
  // native save chooser or real export endpoint is attached.
  final api = StudioApi();
  addTearDown(api.close);
  api.files.first['name'] = _file;
  final doc = SpectrumDocument(api: api, project: 'p', asset: api.files.first);
  addTearDown(doc.dispose);
  await doc.open(restoreDraft: false);
  expect(doc.setRange(_lo, _hi, fromText: true), isTrue);
  expect(doc.selectedCount, 83);
  final csv = find.byKey(const ValueKey('save-csv'));
  final svg = find.byKey(const ValueKey('save-svg'));
  final exports = api.calls.where((call) => call['action'] == 'export');
  for (final format in ['cancel', 'csv', 'svg']) {
    final count = exports.length;
    final pending = chooseSpectrumExport(context, doc, _sample, false);
    if (format == 'cancel') {
      await scale.check(t, 'spectrum-export', [_button('取消'), csv, svg]);
    } else {
      await t.pumpAndSettle();
    }
    expect(find.text('核对导出内容'), findsOneWidget);
    expect(find.text(_file), findsOneWidget);
    expect(find.text('$_lo – $_hi cm⁻¹'), findsOneWidget);
    expect(find.text('408 – 490 · 83 点'), findsOneWidget);
    expect(find.text('逐点 CSV'), findsOneWidget);
    expect(find.text('SVG 矢量图'), findsOneWidget);
    expect(exports, hasLength(count));
    if (format == 'cancel') {
      await _key(t, LogicalKeyboardKey.escape);
    } else {
      await _activate(t, format == 'csv' ? csv : svg);
    }
    expect(find.byType(AlertDialog), findsNothing);
    await pending;
    expect(exports, hasLength(count + (format == 'cancel' ? 0 : 1)));
    if (format != 'cancel') {
      expect(exports.last['format'], format);
      expect(exports.last['range'], [_lo, _hi]);
      expect(doc.error, isNull);
      expect(doc.task?.state, 'done');
    }
  }
}

Future<void> _quick(WidgetTester t, DialogScale scale) async {
  final context = await scale.mount(t);
  final request = Uri(path: '/api/export', queryParameters: {
    'expected': _file,
    'fmt': 'svg',
    'xmin': '$_lo',
    'xmax': '$_hi',
    'pthr': '7.0',
    'pdist': '12.0',
  });
  final summary = QuickCurveSummary.read(request, {
    'sources': [
      {'name': _file, 'sha256': 'a' * 64}
    ],
    'confirmation': 'b' * 64,
    'counts': [83],
    'window': [_lo, _hi],
    'x_unit': 'cm⁻¹',
  });
  for (final accept in [false, true]) {
    final pending = summary.confirm(context,
        english: false, workbench: false, selected: true, sample: _sample);
    final choose = _button('选择保存位置');
    if (accept) {
      await scale.check(t, 'quick-export', [_button('取消'), choose]);
    } else {
      await t.pumpAndSettle();
    }
    expect(find.text('确认导出'), findsOneWidget);
    expect(find.textContaining('选区优先 · $_lo – $_hi cm⁻¹'), findsOneWidget);
    expect(find.textContaining('1 个文件 · 1 条谱 · 83 点'), findsOneWidget);
    expect(find.text('$_file · aaaaaaaaaaaa'), findsOneWidget);
    await _activate(t, accept ? choose : _button('取消'));
    expect(find.byType(AlertDialog), findsNothing);
    expect(await pending, accept);
  }
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUpAll(loadDialogFonts);
  final windows = TargetPlatformVariant.only(TargetPlatform.windows);
  for (final percent in [100, 125, 150, 200]) {
    // Vary logical desktop space and accessibility text size independently.
    for (final textOnly in [false, if (percent > 100) true]) {
      final scale = DialogScale(percent, textOnly);
      testWidgets('首次向导和键盘确认 · ${scale.label}', (t) => _wizard(t, scale),
          variant: windows);
      testWidgets('光谱选区 CSV 与 SVG · ${scale.label}', (t) => _spectrum(t, scale),
          variant: windows);
      testWidgets('快速导出保存位置 · ${scale.label}', (t) => _quick(t, scale),
          variant: windows);
    }
  }
}
