import 'package:crystal_ui/ui/analysis_plot.dart';
import 'package:crystal_ui/ui/calibration_review.dart';
import 'package:crystal_ui/ui/diffraction_review.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

const sample = {'name': 'Si.csv', 'kind': 'xrd', 'id': 'file', 'project': 'p'};
const common = {
  'operation': 'multiphase',
  'id': 'xrd-id',
  'project': 'p',
  'params': {
    'lo': 20,
    'hi': 23,
    'tolerance': 0.15,
    'background': 'none',
    'instrument': {
      'wavelength': 1.5406,
      'name': 'custom',
      'radiation': 'Cu Kα'
    },
    'phases': [
      {'id': 'ref1', 'weight': 1},
      {'id': 'ref2', 'weight': 2}
    ],
    'provenance': {
      'inputs': [
        {
          'kind': 'xrd',
          'name': 'Si.csv',
          'conditions': {'instrument': 'Rig 1'}
        },
        {
          'kind': 'structure',
          'id': 'ref1',
          'project': 's1',
          'name': 'Si.cif',
          'sha256': 'digest-a'
        },
        {
          'kind': 'structure',
          'id': 'ref2',
          'project': 's2',
          'name': 'Si.cif',
          'sha256': 'digest-b'
        }
      ]
    }
  },
  'data': {
    'multiphase': {
      'x': [20, 21, 22, 23],
      'measured': [2, 8, 4, 9],
      'calculated': [1, 8, 6, 1],
      'residual': [1, 0, -2, 8],
      'background': [0, 0, 0, 0],
      'phases': [
        {
          'name': 'Si.cif',
          'cell': [5.43, 5.43, 5.43, 90, 90, 90],
          'ticks': [
            {'x': 21, 'rel': 100}
          ]
        },
        {
          'name': 'Si.cif',
          'cell': [5.40, 5.42, 5.43, 90, 90, 90],
          'ticks': [
            {'x': 22, 'rel': 80}
          ]
        }
      ]
    },
    'rows': [
      {
        '相号': 1,
        'hkl': '1 1 1',
        '预测 2θ (°)': 21,
        '实测 2θ (°)': 21,
        '实测 − 预测 (°)': 0,
        '状态': '候选'
      },
      {
        '相号': 2,
        'hkl': '0 2 2',
        '预测 2θ (°)': 22,
        '实测 2θ (°)': null,
        '实测 − 预测 (°)': null,
        '状态': '参考未检出'
      },
      {'实测 2θ (°)': 23, '状态': '实测未解释'},
    ]
  }
};

Map model(
    {bool pls = true,
    String qc = 'pass',
    String validation = 'pass',
    double q2 = .9,
    double distance = .3,
    double predicted = 2.35,
    bool failedRebuild = false}) {
  final op = pls ? 'pls' : 'quantitation';
  return {
    'id': 'r',
    'operation': op,
    'params': {
      'provenance': {'version': 2}
    },
    'data': {
      op: {
        'analyte': 'Sample',
        'unit': 'mg/L',
        'response_unit': 'AU',
        'range': [1, 4],
        'qc_status': qc,
        'test_status': validation,
        if (failedRebuild) 'reconstruction': {'status': 'fail'},
        if (pls)
          'validation': [
            {
              'fold': 1,
              'train_groups': 3,
              'held_out': ['A'],
              'rmse': .2
            }
          ]
      },
      'metrics': {
        'slope': 2,
        'intercept': .3,
        'q2': q2,
        'r2': .95,
        'rmsep': .4,
        'groups': 4,
        'folds': 4
      },
      'rows': [
        for (int i = 1; i <= 4; i++)
          {
            'role': 'standard',
            'name': 'S$i',
            'group': 'G$i',
            'reference': i,
            'predicted': i - .01,
            'response': i * 2 + .32,
            'residual': .02,
            'fold': i,
            'cv_predicted': i + .02
          },
        if (pls)
          for (int i = 1; i <= 2; i++)
            {
              'role': 'test',
              'name': 'T$i',
              'reference': i + .5,
              'predicted': i + .6,
              'residual': .1,
              'group': 'H$i'
            },
        {
          'role': 'qc',
          'name': 'QC 1',
          'reference': 1.8,
          'predicted': 1.75,
          'response': 3.93,
          'recovery_pct': 97.2
        },
        {
          'role': 'unknown',
          'name': 'unknown sample',
          'predicted': predicted,
          'distance': distance,
          'response': 4.9
        }
      ]
    }
  };
}

Future<void> render(WidgetTester t, Widget child,
    {double width = 720, double height = 550}) async {
  await t.pumpWidget(MaterialApp(
      home: Scaffold(
          body: SizedBox(width: width, height: height, child: child))));
  await t.pumpAndSettle();
  expect(t.takeException(), isNull);
}

void main() {
  test(
      'decimal grids retain actual domains, small residuals and exact endpoints',
      () {
    expect(reviewTicks(.8, 6.2, 7), [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]);
    expect(reviewTicks(.76, 7.24, 7), [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0]);
    expect(reviewTicks(10, 120, 7), [20.0, 40.0, 60.0, 80.0, 100.0, 120.0]);
    expect(reviewTicks(-.3, .3, 6), hasLength(7));
    final tiny = reviewTicks(-2.08e-15, 2.08e-15, 3);
    expect(tiny, hasLength(3));
    expect(tiny[1], 0);
    expect(tiny.first, -tiny.last);
    expect(tiny.last, closeTo(2e-15, 1e-30));
    final close = reviewTicks(41.10001, 41.10006, 5);
    expect(
        close.map((v) => reviewTick(v, close, 4)).toSet().length, close.length);
    expect(reviewTicks(1, 1, 8), isEmpty);
    expect(reviewTicks(0, double.infinity, 8), isEmpty);
    expect(reviewTicks(0, double.minPositive, 8), [0.0, double.minPositive]);
    expect(reviewTicks(1e15, 1e15 + .25, 8), [1e15, 1e15 + .125, 1e15 + .25]);
  });
  test('zero, null, long integers and scientific exponents remain distinct',
      () {
    expect(reading(null), '—');
    expect(reading(double.nan), '—');
    expect(reading(0), '0');
    expect(reading(10000), '10000');
    expect(reading(2.030), '2.03');
    expect(reading(1.0e-10), '1e-10');
    final unavailable = Reflection({'pred': 4, 'obs': null, 'delta': 0}, false);
    expect(unavailable.offset, isNull);
    expect(unavailable.unmatched, isTrue);
    expect(Reflection({'pred': 4, 'obs': 4, 'delta': 0}, false).offset, 0);
    expect(Reflection({'two_theta': 21.1}, true).unmatched, isFalse);
  });
  testWidgets(
      'separate tick lanes, missing observations, table and chart selection',
      (t) async {
    final commands = <String>[];
    await render(
        t,
        DiffractionReview(
            asset: sample,
            result: common,
            english: false,
            expert: true,
            run: commands.add));
    final plot = find.byKey(const Key('xrd-profile'));
    AnalysisPlot getPlot() => t.widget<AnalysisPlot>(plot);
    expect(getPlot().sticks.map((s) => s.lane), [0, 1]);
    expect(getPlot().difference!.y, [1, 0, -2, 8]);
    await t.tap(find.byKey(const ValueKey('diffraction-xrd')));
    expect(commands, ['xrd']);
    final filter = find.byKey(const ValueKey('reflection-missing'));
    await t.ensureVisible(filter);
    await t.tap(filter);
    await t.pumpAndSettle();
    expect(find.text('未匹配'), findsOneWidget);
    expect(find.text('实测未解释'), findsOneWidget);
    expect(find.text('候选'), findsNothing);
    final row = find.byKey(const ValueKey(('reflection', 'missing', 0)));
    await t.ensureVisible(row);
    await t.tap(row);
    await t.pumpAndSettle();
    expect(getPlot().at, 22);
    expect(find.textContaining('0 2 2'), findsWidgets);
    expect(t.takeException(), isNull);
  });
  testWidgets('inspector distinguishes two same-name phase identities',
      (t) async {
    await render(
        t,
        const SingleChildScrollView(
            child: DiffractionInspector(
                asset: sample,
                result: common,
                english: true,
                metadata: SizedBox.shrink())),
        width: 250);
    for (final v in [
      'digest-a',
      'digest-b',
      'ref1',
      'ref2',
      'Rig 1',
      'Cu Kα'
    ]) {
      expect(find.text(v), findsWidgets);
    }
  });
  test('validation, independent tests and extrapolation gate unknown estimates',
      () {
    for (final record in [
      model(qc: 'missing'),
      model(qc: 'fail', pls: false),
      model(q2: 0),
      model(validation: 'fail'),
      model(validation: 'missing'),
      model(distance: 1.01),
      model(predicted: 4.9),
      model(failedRebuild: true, pls: false)
    ]) {
      final view = CalibrationRecord(record);
      expect(view.estimate(view.rows.last), isNull);
    }
    final valid = CalibrationRecord(model());
    expect(valid.estimate(valid.rows.last), 2.35);
  });
  testWidgets(
      'training and fold points are selectable without revealing failed unknowns',
      (t) async {
    await render(
        t,
        CalibrationReview(
            asset: sample,
            result: model(qc: 'fail', predicted: 3.872),
            english: true,
            expert: false,
            run: (_) {}),
        height: 575);
    expect(find.textContaining('Unknown estimates withheld'), findsOneWidget);
    expect(find.textContaining('3.872'), findsNothing);
    final chart = find.byKey(const Key('calibration-chart'));
    expect(t.widget<AnalysisPlot>(chart).points.where((v) => v.symbol == 3),
        hasLength(4));
    await t.tap(find.byKey(const Key('calibration-cv')));
    await t.pumpAndSettle();
    expect(t.widget<AnalysisPlot>(chart).points.where((v) => v.symbol == 3),
        isEmpty);
    await t.drag(find.byType(ListView).first, const Offset(0, -320));
    await t.pumpAndSettle();
    final filter = find.byKey(const ValueKey('model-unknown'));
    await t.ensureVisible(filter);
    await t.tap(filter);
    await t.pumpAndSettle();
    expect(find.textContaining('3.872'), findsNothing);
    expect(t.takeException(), isNull);
  });
  testWidgets('compact panes preserve full tables and never overflow',
      (t) async {
    for (final en in [true, false]) {
      for (final w in [
        DiffractionReview(
            asset: sample,
            result: common,
            english: en,
            expert: true,
            run: (_) {}),
        for (final isPls in [true, false])
          CalibrationReview(
              asset: sample,
              result: model(pls: isPls),
              english: en,
              expert: true,
              run: (_) {}),
      ]) {
        await render(t, w, width: 272, height: 330);
        final body = find.byType(ListView).first;
        await t.drag(body, const Offset(0, -580));
        await t.pumpAndSettle();
        expect(t.takeException(), isNull);
      }
    }
  });
}
