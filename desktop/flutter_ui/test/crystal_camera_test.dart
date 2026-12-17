import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:crystal_ui/ui/crystal_sync.dart';

Map<String, dynamic> sample(int count,
        {Map? camera, String direction = '001'}) =>
    {
      'projection': {
        'direction': direction,
        'span': 10.0 / (camera?['zoom'] ?? 1.0),
        'camera': camera,
        'legend': {
          'Si': ['#555555', 'o'],
          'O': ['#555555', 's']
        },
        'panels': [
          for (int i = 0; i < count; i++)
            {
              'atoms': [
                [1.0, 1.0, 0.0, 'Si'],
                [-1.0, -1.0, 1.0, 'O']
              ],
              'corners': [
                for (int k = 0; k < 8; k++)
                  [
                    for (int b in [1, 2, 4]) (k & b) == 0 ? -3.0 : 3.0
                  ]
              ]
            }
        ]
      },
      'rows': [
        for (int i = 0; i < count; i++) {'样品': 'demo', '文件': 'cell$i.cif'}
      ]
    };

void main() {
  test('view transform matches saved rotation vectors', () {
    final vectors =
        jsonDecode(File('../tests/orbit_vectors.json').readAsStringSync())
            as List;
    expect(vectors, hasLength(10));
    for (final test in vectors) {
      final p = CrystalPose.read(test).transform()(test['p']);
      final q = test['expected'];
      expect(p.$1, closeTo(q[0], 1e-9));
      expect(p.$2, closeTo(q[1], 1e-9));
      expect(p.$3, closeTo(q[2], 1e-9));
    }
    final roll = const CrystalPose(roll: 90).transform()([1, 2, 3]);
    expect(roll.$1, closeTo(-2, 1e-9));
    expect(roll.$2, closeTo(1, 1e-9));
  });

  for (final count in [1, 6]) {
    testWidgets('Orbit $count, fit all, custom direction and save', (t) async {
      t.view.physicalSize = Size(count == 1 ? 480 : 1180, 760);
      t.view.devicePixelRatio = 1;
      addTearDown(t.view.resetPhysicalSize);
      addTearDown(t.view.resetDevicePixelRatio);
      final original = sample(count, camera: {'yaw': 55, 'zoom': 2});
      final before = jsonEncode(original);
      Map? request;
      bool? publish;
      await t.pumpWidget(MaterialApp(
          home: Scaffold(
              body: Builder(
                  builder: (ctx) => TextButton(
                      onPressed: () async {
                        final result =
                            await showDialog<(Map<String, dynamic>, bool)>(
                                context: ctx,
                                builder: (_) => CrystalSync(
                                    data: original,
                                    reload: (m) async => {
                                          'data': sample(count,
                                              camera: m['camera'],
                                              direction: m['direction'])
                                        },
                                    save: (m) async {
                                      request = m;
                                      return {'id': 'result'};
                                    }));
                        publish = result?.$2;
                      },
                      child: const Text('open'))))));
      Future<void> tap(String s) async {
        await t.ensureVisible(find.text(s));
        await t.pumpAndSettle();
        await t.tap(find.text(s));
        await t.pumpAndSettle();
      }

      await tap('open');
      expect(find.textContaining('晶胞有裁切'), findsOneWidget);
      await t.drag(find.byKey(const ValueKey('orbit-0')), const Offset(60, 20));
      await t.pumpAndSettle();
      await tap('适配全部');
      expect(find.textContaining('晶胞有裁切'), findsNothing);
      await tap('晶向与角度');
      await t.enterText(find.byType(TextFormField).first, '0 0 0');
      await tap('应用视角');
      expect(find.text('请输入三个有效指数。'), findsOneWidget);
      await t.enterText(find.byType(TextFormField).first, '1 -1 0');
      await t.enterText(find.byType(TextFormField).at(3), '30');
      await tap('应用视角');
      expect(find.textContaining('1 -1 0'), findsOneWidget);
      await tap(count == 1 ? '保存视角版本' : '保存并出版');
      expect(request?['direction'], '1 -1 0');
      expect(request?['camera']['roll'], 30);
      expect(request?['camera']['yaw'], isNot(55));
      expect(publish, count == 6);
      expect(jsonEncode(original), before);
      expect(t.takeException(), isNull);
    });
  }
}
