import 'dart:io';
import 'dart:ui' show PointerDeviceKind;

import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/mol3d.dart';
import 'package:crystal_ui/ui/tool_session.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

import 'isolated_tool_transport522.dart';

const _file = 'fixtures/铁 + 镁 & 配位 #7.cif';
final _view = 'd' * 64;
final _canvas = find.byKey(const Key('current-crystal-canvas'));
final _export = find.byKey(const Key('viewer-coordination'));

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
    if (reply == 'cancel') throw const ExportCancelled();
    final query = uri.queryParameters;
    return {
      'path': 'fixture.png',
      'centre': reply == 'mismatch' ? 0 : int.parse(query['centre']!),
      'element': query['element'],
      'panels': 2,
    };
  }
}

class _Scenario {
  _Scenario(this.t);
  final WidgetTester t;
  final sink = _Sink();
  final host = IsolatedToolTransport();
  late TestGesture mouse;

  Future<void> start(
      {bool centres = true,
      bool mark = true,
      bool narrow = false,
      String source = _file}) async {
    final dir = Directory('build').createTempSync('coordination-');
    addTearDown(() => dir.deleteSync(recursive: true));
    host.windows.root = dir;
    await t.binding
        .setSurfaceSize(narrow ? const Size(560, 680) : const Size(1120, 700));
    addTearDown(() => t.binding.setSurfaceSize(null));
    const channel = MethodChannel('crystal/workspace');
    final messenger =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(channel, (call) async => null);
    addTearDown(() => messenger.setMockMethodCallHandler(channel, null));
    await t.pumpWidget(host.stack(const SizedBox.shrink()));
    final opened = host.windows.launch(
        sink,
        ToolWindowKey('crystal', 'local', source, _view),
        '三维测量',
        {
          'name': '配位.cif',
          'geometry': _scene(centres, source),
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

  Future<void> close() async {
    await tap(find.byTooltip('关闭窗口'));
    if (find.text('放弃更改').evaluate().isNotEmpty) {
      await tap(find.text('放弃更改'));
    }
    await mouse.removePointer();
    expect(host.windows.active, isFalse);
    expect(t.takeException(), isNull);
  }
}

void main() {
  testWidgets(
      'Mouse-picked centre stays selected after cancellation, stale view, bad receipt and save',
      (t) async {
    final s = _Scenario(t);
    await s.start();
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
      expect(find.textContaining(notice), findsOneWidget);
      expect(find.text('选择配位中心'), findsNothing);
      expect(t.widget<Struct3View>(_canvas).order, [1]);
      expect(s.host.windows.active, isTrue);
      await t.pump(const Duration(seconds: 6));
      await t.pumpAndSettle();
    }
    final messages = s.host.frames.where((m) => m['method'] == 'coordination');
    expect(messages, hasLength(4));
    for (final m in messages) {
      expect(m['path'], isEmpty);
      expect(m['value'], {'centre': 1});
    }
    expect(s.sink.requests, hasLength(4));
    for (final request in s.sink.requests) {
      expect(request.path, '/api/structure/panels');
      expect(request.queryParameters, {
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
    expect(s.sink.requests, isEmpty);
    expect(t.widget<Struct3View>(_canvas).order, [2]);
    await s.close();
  });
}
