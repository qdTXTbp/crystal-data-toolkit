import 'package:crystal_ui/ui/xrd_phases.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'tutorial_test.dart' show DemoApi;

void main() {
  testWidgets('instrument and selected phase are submitted together',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1440, 1000));
    addTearDown(() => t.binding.setSurfaceSize(null));
    Map? result;
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Builder(
                builder: (ctx) => TextButton(
                    onPressed: () async {
                      result = await showDialog<Map>(
                          context: ctx,
                          builder: (_) =>
                              PhasesDialog(api: DemoApi(), asset: const {
                                'metadata': {
                                  'range': [10, 75],
                                  'channels': ['I']
                                }
                              }, catalog: const [
                                {
                                  'kind': 'structure',
                                  'project': 'p',
                                  'id': 'c',
                                  'sample': 'demo',
                                  'name': 'Si.cif'
                                }
                              ]));
                    },
                    child: const Text('打开'))))));
    await t.tap(find.text('打开'));
    await t.pumpAndSettle();
    await t.tap(find.text('demo · Si.cif'));
    await t.pumpAndSettle();
    await t.tap(find.text('计算并归档'));
    await t.pumpAndSettle();
    expect(result!['phases'].single['id'], 'c');
    expect(result!['instrument']['wavelength'], 1.5406);
  });
  testWidgets('unmatched peaks link to the four curve readout', (t) async {
    await t.pumpWidget(const MaterialApp(
        home: Scaffold(
            body: SingleChildScrollView(
                child: PhaseReadout(view: {
      'x': [20, 21, 22, 23],
      'measured': [2, 1, 2, 4],
      'background': [1, 1, 1, 1],
      'calculated': [2, 1, 1, 1],
      'residual': [0, 0, 1, 3],
      'phases': [
        {
          'name': 'Si',
          'ticks': [
            {'x': 20.12}
          ]
        }
      ],
      'peaks': [
        {'x': 23, 'y': 3, 'status': '实测未解释'}
      ]
    })))));
    await t.tap(find.text('未解释实测峰 · 1'));
    await t.pumpAndSettle();
    final target = find.textContaining('扣背景强度');
    await t.ensureVisible(target);
    await t.tap(target);
    await t.pumpAndSettle();
    expect(find.textContaining('2θ 23.00000°'), findsOneWidget);
  });
}
