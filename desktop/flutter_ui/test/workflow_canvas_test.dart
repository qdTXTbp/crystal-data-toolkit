import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/workflows.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

import 'workflows_test.dart' show FlowApi;

// Reuse the workflow fixture's JSON round trip, but expose the saved template
// to the real template picker after the dialog reloads its list.
class _CanvasApi extends FlowApi {
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    final reply = await super.postJson(path, body);
    if (body['action'] == 'list' && flow != null) {
      return {
        'runs': [],
        'templates': [flow!]
      };
    }
    return reply;
  }

  Map get saved => flow!['spec'] as Map;
  int get saves => calls.where((c) => c['action'] == 'save').length;
}

Finder _node(String op) => find.byKey(ValueKey('workflow-node-$op'));
Finder _handle(String op) => find.byKey(ValueKey('workflow-move-$op'));

Future<_CanvasApi> _open(WidgetTester t) async {
  await t.binding.setSurfaceSize(const Size(1440, 1200));
  addTearDown(() => t.binding.setSurfaceSize(null));
  final api = _CanvasApi();
  addTearDown(api.close);
  await t.pumpWidget(MaterialApp(
      theme: buildTheme(Tok.light, Brightness.light),
      home: Scaffold(
          body: WorkflowDialog(api: api, project: 'P', assets: const [
        {
          'id': 'r',
          'name': 'demo.csv',
          'kind': 'raman',
          'metadata': {
            'channels': ['counts']
          }
        }
      ]))));
  await t.pumpAndSettle();
  await t.enterText(find.byType(TextField).first, '合成画布');
  await t.pumpAndSettle();
  return api;
}

Future<void> _press(WidgetTester t, String label) async {
  final target = find.text(label).first;
  await t.ensureVisible(target);
  await t.pumpAndSettle();
  await t.tap(target);
  await t.pumpAndSettle();
  expect(t.takeException(), isNull);
}

Future<void> _save(WidgetTester t, _CanvasApi api) async {
  final before = api.saves;
  await _press(t, '保存模板');
  expect(api.saves, before + 1);
}

// Scene coordinates remain comparable across scrolling and fit-to-view.
Offset _position(WidgetTester t) {
  final card = t.widget<Positioned>(_node('quality'));
  return Offset(card.left!, card.top!);
}

Future<Offset> _move(WidgetTester t) async {
  final grip = _handle('quality');
  await t.ensureVisible(grip);
  await t.pumpAndSettle();
  final old = _position(t);
  // Keep clear of the adjacent preprocessing card in the Raman row.
  await t.drag(grip, const Offset(0, 72));
  await t.pumpAndSettle();
  final moved = _position(t);
  expect((moved - old).distance, greaterThan(1));
  expect(t.takeException(), isNull);
  return moved;
}

void main() {
  testWidgets('整张卡片移入空处可取消、撤销，Shift 拖动不能颠倒依赖', (t) async {
    final api = await _open(t);
    await _press(t, '自由画布');
    final before = _position(t);
    Finder title(String op, String label) =>
        find.descendant(of: _node(op), matching: find.text(label));
    final card = title('quality', '质量检查');
    await t.ensureVisible(card);
    await t.pumpAndSettle();
    final g = await t.startGesture(t.getCenter(card));
    await g.moveBy(const Offset(0, 66));
    await t.pump();
    await t.sendKeyEvent(LogicalKeyboardKey.escape);
    await g.up();
    await t.pumpAndSettle();
    expect(_position(t), before);
    await t.drag(card, const Offset(0, 70));
    await t.pumpAndSettle();
    expect(_position(t).dy, greaterThan(before.dy));
    await t.sendKeyDownEvent(LogicalKeyboardKey.controlLeft);
    await t.sendKeyEvent(LogicalKeyboardKey.keyZ);
    await t.sendKeyUpEvent(LogicalKeyboardKey.controlLeft);
    await t.pumpAndSettle();
    expect(_position(t), before);
    final peaks = title('peaks', '寻峰');
    await t.sendKeyDownEvent(LogicalKeyboardKey.shiftLeft);
    await t.drag(peaks, t.getCenter(_handle('preprocess')) + const Offset(0, 34) - t.getCenter(peaks));
    await t.sendKeyUpEvent(LogicalKeyboardKey.shiftLeft);
    await t.pumpAndSettle();
    expect(find.textContaining('上游步骤必须先执行'), findsOneWidget);
    await _save(t, api);
    expect(api.saved.containsKey('execution_order'), isFalse);
    expect(api.saved.containsKey('positions'), isFalse);
  });
  test('共享拼版还要追踪其他子图，移动节点不改变计算', () {
    Map spec(int threshold) => {
          'nodes': [
            {'op': 'quality', 'from': 'source', 'options': {}},
            {'op': 'peaks', 'from': 'quality', 'options': {}},
            {
              'op': 'fit',
              'from': 'quality',
              'options': {'threshold': threshold}
            },
          ],
          'output': [
            {
              'op': 'layout',
              'from': 'peaks',
              'options': {
                'plate': {
                  'panels': [
                    {'op': 'peaks'},
                    {'op': 'fit'}
                  ]
                }
              }
            },
            {'op': 'report', 'from': 'layout', 'options': {}},
            {'op': 'export', 'from': 'report', 'options': {}},
          ]
        };
    final saved = spec(10);
    expect(
        workflowAffected(saved, {
          ...spec(10),
          'positions': {
            'fit': [200, 100]
          }
        }),
        isEmpty);
    expect(workflowAffected(saved, spec(15)),
        {'fit', 'layout', 'report', 'export'});
  });
  testWidgets('缩小画布以后，拖动手柄按场景坐标保存位置', (t) async {
    final api = await _open(t);
    await t.binding.setSurfaceSize(const Size(740, 1000));
    await t.pumpAndSettle();
    await _press(t, '自由画布');
    final before = _position(t);
    final scale = t.getSize(_handle('quality')).width;
    final distance =
        (t.getCenter(_handle('quality')) - t.getCenter(_handle('source'))).dx;
    expect(distance, lessThan(170));
    expect(scale, greaterThan(0));
    final moved = await _move(t);
    expect((moved.dy - before.dy) * distance / 170, closeTo(72, 1));
    await _save(t, api);
    expect(api.saved['positions']['quality'],
        [moved.dx.round(), moved.dy.round()]);
  });

  testWidgets('紧凑模式和未移动的自由画布均不写入位置', (t) async {
    final api = await _open(t);
    expect(_handle('quality'), findsNothing);
    await _save(t, api);
    final original = api.saved;
    expect(original.containsKey('positions'), isFalse);
    await _press(t, '自由画布');
    expect(_handle('quality'), findsOneWidget);
    // A mode switch alone is not a scientific edit. Rename to enable saving.
    await t.enterText(find.byType(TextField).first, '未移动画布');
    await t.pumpAndSettle();
    await _save(t, api);
    expect(api.saved, original);
  });

  testWidgets('拖柄只移动卡片，模板重开恢复位置，自动排列清除位置', (t) async {
    final api = await _open(t);
    await _press(t, '自由画布');
    final original = _position(t);
    final moved = await _move(t);
    await _save(t, api);
    final saved = api.saved;
    final position = saved['positions']['quality'] as List;
    expect(position, hasLength(2));
    expect(position, everyElement(isA<int>()));
    expect(position, [moved.dx.round(), moved.dy.round()]);
    expect(saved['nodes'].last['from'], 'preprocess');

    await _press(t, '紧凑排列');
    expect(_handle('quality'), findsNothing);
    await _press(t, '自由画布');
    expect(_position(t), moved);
    await _press(t, '新建');
    expect(_handle('quality'), findsNothing);
    await _press(t, '加载模板 ▾');
    await _press(t, '合成画布 v1 · raman');
    expect(_handle('quality'), findsOneWidget);
    expect(_position(t), moved);
    await _press(t, '自动排列');
    expect(_position(t), original);
    await _save(t, api);
    expect(api.saved.containsKey('positions'), isFalse);
    expect(api.saved['nodes'], saved['nodes']);
  });

  testWidgets('拖柄覆盖另一节点时退回原位，不误改连线', (t) async {
    final api = await _open(t);
    await _press(t, '自由画布');
    final original = _position(t);
    final grip = _handle('quality');
    await t.drag(grip, t.getCenter(_handle('preprocess')) - t.getCenter(grip));
    await t.pumpAndSettle();
    expect(_position(t), original);
    expect(find.textContaining('节点位置重叠'), findsOneWidget);
    await _save(t, api);
    expect(api.saved.containsKey('positions'), isFalse);
    expect(api.saved['nodes'].last['from'], 'preprocess');
  });

  testWidgets('卡片本体从质量检查连到寻峰，保留已存位置和其他节点', (t) async {
    final api = await _open(t);
    await _press(t, '自由画布');
    final moved = await _move(t);
    await _save(t, api);
    final before = api.saved;
    expect(before['positions'], contains('quality'));
    final from =
        find.descendant(of: _node('quality'), matching: find.text('质量检查'));
    final to = find.descendant(of: _node('peaks'), matching: find.text('寻峰'));
    await t.ensureVisible(to);
    await t.pumpAndSettle();
    await t.drag(from, t.getCenter(to) - t.getCenter(from));
    await t.pumpAndSettle();
    expect(_position(t), moved);
    await _save(t, api);
    expect(api.saved['positions'], before['positions']);
    expect(api.saved['nodes'], [
      for (final node in before['nodes'])
        if (node['op'] == 'peaks') {...node as Map, 'from': 'quality'} else node
    ]);
  });
}
