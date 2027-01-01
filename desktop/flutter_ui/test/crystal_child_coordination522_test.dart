import 'dart:io';
import 'dart:ui' show PointerDeviceKind;

import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/mol3d.dart';
import 'package:crystal_ui/ui/tool_session.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

import 'isolated_tool_transport522.dart';
import 'crystal_panel_fixture.dart';

const _file = 'fixtures/铁 + 镁 & 配位 #7.cif';
final _view = 'd' * 64;
final _canvas = find.byKey(const Key('current-crystal-canvas'));
final _export = find.byKey(const Key('viewer-coordination'));
final _save = find.byKey(const Key('coordination-save'));
final _cancel = find.byKey(const Key('coordination-cancel'));

Map<String, dynamic> _scene(bool centres, String source) {
  const points = [
    [-2, -1, 0],
    [0, 0, 0],
    [2, 0, 0],
    [0, 1, 1],
    [1, 1, -1]
  ];
  const elements = ['O', 'Mg', 'Fe', 'O', 'O'];
  return {
    'source_path': source,
    'view_id': _view,
    'cell': [8, 8, 8, 90, 90, 90],
    'cell_corners': [
      for (final x in [-4, 4])
        for (final y in [-4, 4])
          for (final z in [-4, 4]) [x, y, z]
    ],
    'atoms': [
      for (final (i, p) in points.indexed)
        {
          'index': i,
          'element': elements[i],
          'label': 'X$i',
          'x': p[0],
          'y': p[1],
          'z': p[2],
          'r': .22,
          'frac': [for (final v in p) .5 + v / 8],
          'occupancy': 1.0
        }
    ],
    'polys': [
      if (centres)
        for (final i in [2, 1])
          {
            'element': elements[i],
            'centre': i,
            'faces': [
              [points[0], points[3], points[4]]
            ]
          }
    ],
    'periodic_sites': [
      if (centres)
        {
          'index': points.length,
          'source_index': 0,
          'shift': [1, 0, 0],
          'frac': [1.25, .375, .5],
          'x': 6,
          'y': -1,
          'z': 0
        }
    ]
  };
}

class _Sink extends Api {
  _Sink() : super('');
  final requests = <Uri>[];
  String reply = 'ok';

  // Record only the owner-side request resulting from a visible button click.
  // No renderer, network connection or direct export call is used in this test.
  @override
  Future<dynamic> getJson(String path) async {
    final uri = Uri.parse(path);
    requests.add(uri);
    if (reply == 'stale') throw ApiError('当前晶体已更改，请重新载入结构。', 400);
    if (reply == 'cancel' && uri.queryParameters['preview'] != '1') {
      throw const ExportCancelled();
    }
    return panelReply(uri, mismatch: reply == 'mismatch');
  }
}

class _Scenario {
  _Scenario(this.t);
  final WidgetTester t;
  final sink = _Sink();
  final host = IsolatedToolTransport();
  late TestGesture mouse;
  late bool _english;

  Future<void> start(
      {bool centres = true,
      bool mark = true,
      bool mixed = false,
      bool english = false,
      bool reopen = false,
      Map<String,dynamic>? initial,
      bool narrow = false,
      String source = _file}) async {
    _english = english;
    if (!reopen) {
      final dir = Directory('build').createTempSync('coordination-');
      addTearDown(() => dir.deleteSync(recursive: true));
      host.windows.root = dir;
    }
    await t.binding
        .setSurfaceSize(narrow ? const Size(560, 680) : const Size(1120, 700));
    addTearDown(() => t.binding.setSurfaceSize(null));
    const channel = MethodChannel('crystal/workspace');
    final messenger =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(channel, (call) async => null);
    addTearDown(() => messenger.setMockMethodCallHandler(channel, null));
    await t.pumpWidget(host.stack(const SizedBox.shrink()));
    final data = _scene(centres, source);
    if (mixed) {
      final atoms = data['atoms'] as List;
      atoms[1]['occupancy'] = .6;
      atoms[1]['alternatives'] = [['Mn', .4]];
      for (final k in ['x','y','z','frac']) { atoms[3][k] = atoms[4][k]; }
      atoms[3]['occupancy'] = atoms[4]['occupancy'] = .5;
    }
    final opened = host.windows.launch(
        sink,
        ToolWindowKey('crystal', 'local', source, _view),
        '三维测量',
        {
          'name': '配位.cif',
          'geometry': data,
          'english': english,
          if (initial != null) 'initialView': initial,
          'markImageExport': mark,
        },
        (_) => fail('The child should not replace the main selection'));
    await t.pumpAndSettle();
    await opened;
    mouse = await t.createGesture(kind: PointerDeviceKind.mouse);
    await mouse.addPointer(location: const Offset(2, 2));
    expect(_canvas, findsOneWidget);
    expect(_export.hitTestable(), findsOneWidget);
  }

  Future<void> click(Offset at) async {
    await mouse.moveTo(at);
    await t.pump(const Duration(milliseconds: 60));
    await mouse.down(at);
    await t.pump(const Duration(milliseconds: 60));
    await mouse.up();
    await t.pumpAndSettle();
    expect(t.takeException(), isNull);
  }

  Future<void> tap(Finder target) => click(t.getCenter(target.hitTestable()));

  Future<void> pick(int i) async {
    final box = t.getRect(_canvas);
    final w = t.widget<Struct3View>(_canvas);
    final p = projectGeometry(w.geometry, w.camera, box.width, box.height,
            radiusScale: w.style.radiusScale)
        .singleWhere((p) => p.index == i);
    await click(box.topLeft + Offset(p.x, p.y));
  }

  Future<void> close({bool keep = false}) async {
    await tap(find.byTooltip(_english ? 'Close window' : '关闭窗口'));
    final discard = find.text(_english ? 'Discard changes' : '放弃更改');
    if (keep || discard.evaluate().isNotEmpty) {
      expect(find.text(_english ? 'Keep the crystal view draft?' : '保留晶体视图草稿？'),
          findsOneWidget);
      await tap(keep ? find.text(_english ? 'Keep draft' : '保留草稿') : discard);
    }
    await mouse.removePointer();
    expect(host.windows.active, isFalse);
    expect(t.takeException(), isNull);
  }
}

void main() {
  testWidgets('5.3 undo returns to the opening picks without leaving an empty draft',
      (t) async {
    final s = _Scenario(t);
    await s.start();
    final file = ToolDraftFile(s.host.windows.root!,
        ToolWindowKey('crystal', 'local', _file, _view)).file;
    await s.pick(1);
    await t.pump(const Duration(milliseconds: 650));
    await t.pumpAndSettle();
    expect(file.existsSync(), isTrue);
    for (final key in [LogicalKeyboardKey.keyZ, LogicalKeyboardKey.keyY]) {
      await t.sendKeyDownEvent(LogicalKeyboardKey.controlLeft);
      await t.sendKeyEvent(key);
      await t.sendKeyUpEvent(LogicalKeyboardKey.controlLeft);
      await t.pumpAndSettle();
      expect(t.widget<Struct3View>(_canvas).order,
          key == LogicalKeyboardKey.keyZ ? <int>[] : [1]);
    }
    await s.tap(find.byTooltip('撤回最后一个测量点'));
    await s.tap(find.byKey(const Key('viewer-axis-1')));
    await s.tap(find.byKey(const Key('viewer-perspective')));
    await s.tap(find.byKey(const Key('viewer-site-table')));
    await s.tap(find.byKey(const Key('crystal-row-close')));
    await t.pump(const Duration(milliseconds: 650));
    await t.pumpAndSettle();
    expect(file.existsSync(), isFalse);
    await s.tap(find.byTooltip('关闭窗口'));
    expect(find.text('保留晶体视图草稿？'), findsNothing);
    expect(s.host.windows.active, isFalse);
    await s.mouse.removePointer();
    expect(file.existsSync(), isFalse);
    expect(t.takeException(), isNull);
  });

  testWidgets('Keep attaches the last released camera only to an edited measurement', (t) async {
    final s = _Scenario(t);
    await s.start();
    final saved = ToolDraftFile(s.host.windows.root!,
        ToolWindowKey('crystal', 'local', _file, _view));
    await s.pick(1);
    await t.pump(const Duration(milliseconds: 650));
    await t.pumpAndSettle();
    final measured = saved.file.readAsBytesSync();
    final before = t.widget<Struct3View>(_canvas).camera.yaw;
    await t.drag(_canvas, const Offset(57, -14));
    await t.pump(const Duration(milliseconds: 650));
    await t.pumpAndSettle();
    final after = t.widget<Struct3View>(_canvas).camera.yaw;
    expect(after, isNot(before));
    expect(saved.file.readAsBytesSync(), measured);
    await s.close(keep: true);
    await s.start(reopen: true);
    expect(t.widget<Struct3View>(_canvas).order, [1]);
    expect(t.widget<Struct3View>(_canvas).camera.yaw, after);
    final prior = saved.file.readAsBytesSync();
    await s.tap(find.byKey(const Key('viewer-perspective')));
    await s.close(keep: true);
    expect(saved.file.readAsBytesSync(), prior);
  });

  for (final english in [false, true]) {
    testWidgets('Crystal draft hints follow validated recovery and available actions (${english ? "en" : "zh"})',
        (t) async {
      final s = _Scenario(t);
      await s.start(english: english, narrow: true);
      expect(t.widget<Struct3View>(_canvas).camera.perspective, isTrue);
      expect(find.textContaining(english ? 'Read-only source' : '原件只读'),
          findsOneWidget);
      await s.pick(1);
      await s.tap(find.byTooltip(english ? 'Close window' : '关闭窗口'));
      await s.tap(find.text(english ? 'Continue editing' : '继续编辑'));
      expect(t.widget<Struct3View>(_canvas).order, [1]);
      await s.close(keep: true);

      await s.start(english: english, narrow: true, reopen: true);
      final restored = find.text(english
          ? 'View restored · Continue measuring or save an image'
          : '已恢复晶体视图 · 可继续测量或另存图片');
      expect(restored, findsOneWidget);
      expect(find.textContaining('归档'), findsNothing);
      expect(find.textContaining('archive'), findsNothing);
      expect(t.widget<Struct3View>(_canvas).camera.perspective, isTrue);
      expect(t.widget<Struct3View>(_canvas).order, [1]);
      await s.close(keep: true);

      final draft = ToolDraftFile(s.host.windows.root!,
          ToolWindowKey('crystal', 'local', _file, _view));
      draft.update({...draft.open(), 'viewId': 'stale'});
      await s.start(english: english, narrow: true, reopen: true);
      expect(restored, findsNothing);
      expect(find.textContaining(english ? 'View not restored' : '视图草稿无法恢复'),
          findsOneWidget);
      expect(t.widget<Struct3View>(_canvas).order, isEmpty);
      await s.close(keep: true);
      expect(draft.open()['viewId'], 'stale');
    });
  }

  testWidgets('Filtered atom table keeps image identity, order and distance in the separate tool', (t) async {
    final s = _Scenario(t);
    await s.start(narrow: true);
    await s.tap(find.text('多面体'));
    await s.tap(find.byKey(const Key('viewer-site-table')));
    final filter = find.byKey(const Key('crystal-row-filter'));
    await s.tap(filter);
    t.testTextInput.enterText('#1');
    await t.pumpAndSettle();
    expect(find.byKey(const Key('crystal-row-5')), findsNothing);
    await s.tap(find.text('X0'));
    await s.tap(filter);
    t.testTextInput.enterText('[1 0 0]');
    await t.pumpAndSettle();
    expect(find.byKey(const Key('crystal-row-0')), findsNothing);
    expect(find.byKey(const Key('crystal-row-5')), findsOneWidget);
    expect(find.text('#1'), findsOneWidget);
    await s.tap(find.text('X0'));
    expect(find.textContaining('8.000 Å').hitTestable(), findsOneWidget);
    expect(find.textContaining('#1 O  →  #6 O [1 0 0]'), findsOneWidget);
    await s.tap(find.byKey(const Key('crystal-row-close')));
    expect(t.widget<Struct3View>(_canvas).order, [0,5]);
    await s.tap(find.text('球棍'));
    final changed = t.widget<Struct3View>(_canvas);
    expect(changed.order, [0, 5]);
    expect(Projection3(changed.geometry, changed.camera, 640, 480)
        .atoms(changed.geometry, changed.style.radiusScale, measured: changed.order)
        .any((p) => p.index == 5), isTrue);
    expect(find.textContaining('8.000 Å'), findsWidgets);
    expect(s.sink.requests, isEmpty);
    await s.close();
  });

  testWidgets('Overlapping sites and shared chemistry are independently discoverable', (t) async {
    final s = _Scenario(t);
    await s.start(mixed: true, english: true);
    await s.tap(find.text('Atom table'));
    await s.tap(find.byTooltip('Filter sites'));
    await s.tap(find.text('Overlap / Mix').last);
    expect(find.text('3 / 5'), findsOneWidget);
    expect(find.text('Also #5'), findsOneWidget);
    expect(find.text('Also #4'), findsOneWidget);
    expect(find.text('Mix Mn 0.4'), findsOneWidget);
    await s.tap(find.text('X4'));
    await s.tap(find.text('X3'));
    expect(find.textContaining('0.000 Å').hitTestable(), findsOneWidget);
    await s.tap(find.text('X4'));
    final filter = find.byKey(const Key('crystal-row-filter'));
    await s.tap(filter);
    t.testTextInput.enterText('Mn');
    await t.pumpAndSettle();
    expect(find.text('1 / 5'), findsOneWidget);
    await s.tap(find.text('X1'));
    await s.tap(find.byKey(const Key('crystal-row-close')));
    expect(t.widget<Struct3View>(_canvas).order, [3,1]);
    expect(s.sink.requests, isEmpty);
    await s.close();
  });

  testWidgets('Legacy child view stays orthographic until reset and keeps the selected distance',
      (t) async {
    final s = _Scenario(t);
    await s.start(initial: {
      'viewId': _view, 'atomCount': 5,
      'yaw': .42, 'pitch': -.33, 'zoom': 1.5,
      'style': 'ballStick', 'cell': true, 'axes': true,
      'compactDetails': false, 'order': [0, 1]
    });
    void check(bool perspective) {
      final view = t.widget<Struct3View>(_canvas);
      expect(view.camera.perspective, perspective);
      expect(view.order, [0, 1]);
      expect(find.textContaining('2.236 Å'), findsWidgets);
    }

    check(false);
    await s.tap(find.byKey(const Key('viewer-reset')));
    check(true);
    await s.tap(find.byKey(const Key('viewer-axis-0')));
    check(false);
    await s.tap(find.byKey(const Key('viewer-reset')));
    check(true);
    expect(s.sink.requests, isEmpty);
    await s.close();
  });

  testWidgets('Opening an identified model keeps the pick, pose and style for A/B', (t) async {
    final s = _Scenario(t);
    await s.start(initial: {
      'viewId': _view, 'atomCount': 5,
      'yaw': .42, 'pitch': -.33, 'roll': 1.125, 'zoom': 1.5,
      'panX': -.12, 'panY': .08, 'style': 'polyhedra', 'perspective': true,
      'cell': false, 'axes': true, 'compactDetails': false, 'order': [1]
    });
    final w = t.widget<Struct3View>(_canvas);
    expect(w.camera.yaw, .42);
    expect(w.camera.panX, -.12);
    expect(w.camera.perspective, isTrue);
    expect(w.style, StructStyle.polyhedra);
    expect(w.showCell, isFalse);
    expect(w.order, [1]);
    await s.tap(_export);
    final parameters = s.sink.requests.single.queryParameters;
    expect(parameters['centre'], '1');
    expect(parameters['preview'], '1');
    expect(double.parse(parameters['yaw']!), closeTo(24.06422739549, 1e-8));
    expect(double.parse(parameters['pitch']!), closeTo(-18.90760723932, 1e-8));
    expect(double.parse(parameters['roll']!), closeTo(64.45775195222, 1e-8));
    expect(parameters.containsKey('perspective'), isFalse);
    expect(parameters.containsKey('panX'), isFalse);
    await s.tap(_cancel);
    expect(s.sink.requests, hasLength(1));
    await s.close();
  });

  testWidgets(
      'Mouse-picked centre stays selected after cancellation, stale view, bad receipt and save',
      (t) async {
    final s = _Scenario(t);
    await s.start();
    expect(t.widget<Struct3View>(_canvas).camera.perspective, isTrue);
    await s.pick(1);
    expect(t.widget<Struct3View>(_canvas).order, [1]);
    for (final (reply, notice) in [
      ('cancel', '已取消导出'),
      ('stale', '当前晶体已更改'),
      ('mismatch', '无法核对配位中心'),
      ('ok', '配位对照图已保存')
    ]) {
      s.sink.reply = reply;
      await s.tap(_export);
      expect(s.sink.requests.last.queryParameters['preview'], '1');
      expect(s.sink.requests.last.queryParameters.containsKey('perspective'), isFalse);
      if (reply == 'ok' || reply == 'cancel') {
        await s.tap(_save);
        expect(
            s.sink.requests.last.queryParameters['review_sha256'], reviewHash);
      } else {
        expect(t.widget<FilledButton>(_save).onPressed, isNull);
      }
      expect(find.textContaining(notice), findsOneWidget);
      if (_cancel.evaluate().isNotEmpty) await s.tap(_cancel);
      expect(find.text('选择配位中心'), findsNothing);
      expect(t.widget<Struct3View>(_canvas).order, [1]);
      expect(s.host.windows.active, isTrue);
      await t.pump(const Duration(seconds: 6));
      await t.pumpAndSettle();
    }
    final messages = s.host.frames.where((m) => m['method'] == 'coordination');
    expect(messages, hasLength(6));
    for (final m in messages) {
      expect(m['path'], isEmpty);
      expect(m['value']['centre'], 1);
      expect(
          m['value'].keys,
          unorderedEquals([
            'centre',
            'yaw',
            'pitch',
            'roll',
            m['value']['preview'] == true ? 'preview' : 'review_sha256',
          ]));
    }
    expect(s.sink.requests, hasLength(6));
    for (final request in s.sink.requests) {
      expect(request.path, '/api/structure/panels');
      final params = Map.of(request.queryParameters);
      for (final angle in ['yaw', 'pitch', 'roll']) {
        expect(
            double.parse(params.remove(angle)!).abs(), lessThanOrEqualTo(180));
      }
      expect(params.remove('preview') ?? params.remove('review_sha256'),
          anyOf('1', reviewHash));
      expect(params, {
        'expected_cif': _file,
        'view': _view,
        'centre': '1',
        'element': 'Mg',
        'w': '1600',
        'h': '800',
        'context': 'cell',
        'cols': '2',
        'language': 'zh',
        'periodic': 'zh',
      });
    }
    await s.close();
  });

  testWidgets(
      'Compact toolbar allows no-selection search and choice without changing measurement order',
      (t) async {
    final s = _Scenario(t);
    await s.start(narrow: true, mark: false);
    expect(t.widget<IconButton>(_export).tooltip, contains('不标示周期像'));
    await s.tap(_export);
    await s.tap(find.text('取消'));
    expect(s.sink.requests, isEmpty);
    await s.tap(_export);
    final filter = find.byType(TextField);
    await s.tap(filter);
    t.testTextInput.enterText('X2');
    await t.pumpAndSettle();
    expect(find.text('Mg #2 · X1'), findsNothing);
    await s.tap(find.text('Fe #3 · X2'));
    final query = s.sink.requests.single.queryParameters;
    expect(query['centre'], '2');
    expect(query['element'], 'Fe');
    expect(query.containsKey('periodic'), isFalse);
    expect(query['preview'], '1');
    await s.tap(_cancel);
    expect(s.sink.requests, hasLength(1));
    expect(t.widget<Struct3View>(_canvas).order, isEmpty);
    await s.close();
  });

  testWidgets('No polyhedron disables the command and explains why', (t) async {
    final s = _Scenario(t);
    await s.start(centres: false);
    expect(t.widget<TextButton>(_export).onPressed, isNull);
    expect(find.byTooltip('没有配位多面体。请核对成键或另存当前视角。'), findsOneWidget);
    expect(s.sink.requests, isEmpty);
    await s.close();
  });

  testWidgets('Missing source cannot export against the active CIF', (t) async {
    final s = _Scenario(t);
    await s.start(source: '');
    await s.pick(2);
    await s.tap(_export);
    expect(find.textContaining('无法核对结构来源'), findsOneWidget);
    await s.tap(_cancel);
    expect(s.sink.requests, isEmpty);
    expect(t.widget<Struct3View>(_canvas).order, [2]);
    await s.close();
  });
}
