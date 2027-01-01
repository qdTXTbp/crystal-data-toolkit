import 'dart:convert';

import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/crystal_measure.dart';
import 'package:crystal_ui/ui/crystal_viewer.dart';
import 'package:crystal_ui/ui/fit_dialog.dart';
import 'package:crystal_ui/ui/microscopy.dart';
import 'package:crystal_ui/ui/mol3d.dart';
import 'package:crystal_ui/ui/tool_drafts.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'active_crystal_test.dart' show geometry;
import 'fit_dialog_test.dart' show FitApi;
import 'microscopy_test.dart' show MicroApi;

class _Session {
  Map<String, dynamic>? draft;
  Map<String, dynamic>? lastView;
  int closes = 0;
  final busy = <bool>[];

  Future<void> open(WidgetTester t, Widget child) async {
    lastView = null;
    await t.binding.setSurfaceSize(const Size(1280, 1100));
    addTearDown(() => t.binding.setSurfaceSize(null));
    await t.pumpWidget(MaterialApp(
      key: UniqueKey(),
      theme: buildTheme(Tok.light, Brightness.light),
      home: Scaffold(
          body: Builder(
              builder: (context) => TextButton(
                    onPressed: () => showDialog(
                      context: context,
                      builder: (_) => ToolDraftScope(
                        initial: draft ?? const {},
                        onViewChanged: (v) => lastView = v,
                        onClose: () {
                          draft = ToolDraftScope.crystalViewForKeep(draft, lastView) ?? draft;
                          closes++;
                        },
                        onBusy: busy.add,
                        onChanged: (next) =>
                            draft = jsonDecode(jsonEncode(next)),
                        child: child is CrystalViewer
                            ? Stack(children: [
                                Positioned.fill(child: child),
                                Positioned(right: 0, top: 0, child: Builder(
                                  builder: (host) => IconButton(
                                    tooltip: '关闭窗口',
                                    icon: const Icon(Icons.close),
                                    onPressed: () => ToolDraftScope.requestClose(host),
                                  ),
                                )),
                              ])
                            : child,
                      ),
                    ),
                    child: const Text('open'),
                  ))),
    ));
    await _click(t, find.text('open'));
  }
}

Future<void> _click(WidgetTester t, Finder target) async {
  await t.ensureVisible(target);
  await t.pumpAndSettle();
  await t.tap(target);
  await t.pumpAndSettle();
}

void main() {
  testWidgets('3D picks recompute only against the same ordered geometry',
      (t) async {
    final session = _Session();
    final data = geometry(), model = StructGeometry.fromJson(data);
    final calls = <String>[];
    final measure = CrystalMeasure((path) async {
      calls.add(path);
      return {'d12': 2.0};
    });
    addTearDown(measure.dispose);
    Future<void> open() => session.open(
        t,
        CrystalViewer(
          tok: Tok.light,
          name: 'demo',
          model: model,
          sites: (data['atoms'] as List).cast(),
          measure: measure,
          onPick: (i) => measure.pick(i, model),
          onClear: measure.reset,
          exeDir: '',
        ));
    await open();
    Struct3View canvas() =>
        t.widget(find.byKey(const Key('current-crystal-canvas')));
    canvas().onPick!(1);
    canvas().onPick!(0);
    await t.pumpAndSettle();
    final initialYaw = canvas().camera.yaw;
    await t.drag(find.byKey(const Key('current-crystal-canvas')), const Offset(38, 10));
    await t.pumpAndSettle();
    final yaw = canvas().camera.yaw;
    expect(yaw, isNot(initialYaw));
    expect(session.draft!['yaw'], initialYaw);
    expect(session.lastView!['yaw'], yaw);
    expect(find.byTooltip('关闭'), findsNothing);
    await _click(t, find.byTooltip('关闭窗口'));
    expect(session.closes, 1);
    expect(find.byType(CrystalViewer), findsOneWidget);
    expect(session.draft!['order'], [1, 0]);
    measure.reset(notify: false);
    await open();
    expect(measure.order, [1, 0]);
    expect(calls, hasLength(2));
    expect(canvas().camera.yaw, yaw);
    session.draft!['viewId'] = 'another model';
    measure.reset(notify: false);
    await open();
    expect(measure.order, isEmpty);
    expect(calls, hasLength(2));
  });

  testWidgets(
      'microscopy keeps unfinished points but does not cache approval to archive',
      (t) async {
    final session = _Session();
    final api = MicroApi();
    Future<void> open() => session.open(
        t,
        MicroscopyDialog(
          api: api,
          project: 'p',
          record: const {'id': 'r', 'asset': 'a', 'operation': 'gem'},
          source: const {
            'width': 200,
            'height': 150,
            'photo_sha256': 'demo',
            'image':
                'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='
          },
        ));
    await open();
    Future<void> mark(double x) async {
      final rect = t.getRect(find.byKey(const ValueKey('micro-photo')));
      await t.tapAt(rect.center + Offset(x * rect.width / 200, 0));
      await t.pumpAndSettle();
    }

    await t.enterText(find.byType(TextField).first, '100');
    await t.enterText(find.byType(TextField).at(1), 'cal-1');
    await mark(-50);
    await mark(0);
    await _click(t, find.text('设为标尺'));
    await _click(t, find.textContaining('已确认同一平面'));
    await mark(0);
    await t.enterText(find.byType(TextField).last, '内含物');
    await _click(t, find.text('关闭'));
    expect(session.closes, 1);
    expect(session.draft!.containsKey('image'), false);
    await open();
    expect(find.text('内含物'), findsOneWidget);
    expect(find.text('100'), findsOneWidget);
    await mark(20);
    await _click(t, find.text('添加测量'));
    await _click(t, find.text('计算并复核'));
    expect(api.calls.single['options']['items'][0]['points'][1][0],
        closeTo(120, 1e-5));
    await open();
    FilledButton archive() =>
        t.widget(find.widgetWithText(FilledButton, '归档测量'));
    expect(archive().onPressed, isNull);
    await _click(t, find.text('计算并复核'));
    await t.enterText(find.byType(TextField).first, '50');
    await t.pumpAndSettle();
    expect(archive().onPressed, isNull);
    await _click(t, find.textContaining('已确认同一平面'));
    await _click(t, find.text('计算并复核'));
    await _click(t, find.text('归档测量'));
    expect(session.busy, [true, false, true, false, true, false, true, false]);
    expect(session.draft, isNull);
  });

  testWidgets(
      'fit retains incomplete entries and bounds, then clears on successful archive only',
      (t) async {
    final api = FitApi();
    final session = _Session();
    Future<void> open() => session.open(
        t,
        FitDialog(
          api: api,
          project: 'p',
          asset: const {
            'id': 'a',
            'kind': 'raman',
            'metadata': {
              'channels': ['A'],
              'range': [0, 40]
            }
          },
        ));
    await open();
    await _click(t, find.text('添加初始峰'));
    await _click(t, find.text('峰型与约束'));
    await t.enterText(find.byKey(const ValueKey('center-0')), '24');
    await t.enterText(find.byKey(const ValueKey('center-1')), '18');
    await t.pumpAndSettle();
    expect(
        t
            .widget<FilledButton>(find.widgetWithText(FilledButton, '应用约束'))
            .onPressed,
        isNull);
    await t.enterText(find.byKey(const ValueKey('center-0')), '15');
    await t.enterText(find.byKey(const ValueKey('center-1')), '25');
    await _click(t, find.text('应用约束'));
    await t.enterText(find.byType(TextFormField).first, '2e-');
    await _click(t, find.text('取消'));
    expect(session.closes, 1);
    await open();
    expect(find.text('2e-'), findsOneWidget);
    expect(find.textContaining('15.0–25.0 2θ (°)'), findsOneWidget);
    await t.enterText(find.byType(TextFormField).first, '27');
    await t.pumpAndSettle();
    expect(find.textContaining('超出上下界'), findsOneWidget);
    expect(
        t
            .widget<FilledButton>(find.widgetWithText(FilledButton, '分析并保存'))
            .onPressed,
        isNull);
    await t.enterText(find.byType(TextFormField).first, '21');
    await _click(t, find.text('分析并保存'));
    expect(session.draft, isNotNull);
    await _click(t, find.text('分析并保存'));
    expect(session.draft, isNull);
    expect(session.busy, [true, false, true, false]);
    expect(api.saved.last['options']['initial_peaks'].single['center'], 21);
  });
}
