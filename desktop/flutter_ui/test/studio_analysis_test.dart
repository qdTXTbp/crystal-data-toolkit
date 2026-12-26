import 'package:crystal_ui/ui/model_inputs.dart';
import 'package:crystal_ui/ui/quantitation.dart';
import 'package:crystal_ui/ui/pls.dart';
import 'package:crystal_ui/ui/phase_inputs.dart';
import 'package:crystal_ui/ui/xrd_phases.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'tutorial_test.dart' show DemoApi;

const _source = {
  'kind': 'xrd',
  'id': 'measured',
  'name': 'a.csv',
  'project': 'r',
  'sample': 's',
  'range': [10, 75],
  'points': 1000,
  'channels': ['I'],
  'conditions': {'wavelength_angstrom': 1.5406}
};
final _second = {
  ..._source,
  'id': 'narrow',
  'name': 'b.csv',
  'range': [15, 60]
};
const _phase = {
  'kind': 'structure',
  'project': 'p',
  'id': 'c',
  'name': 'Si.cif',
  'sample': 'demo',
  'sha256': 'aaaaaaaaaaaa99'
};

void main() {
  test('XRD scope separates channel, wavelength, point and interval failures',
      () {
    const check = AngleScope(10, 75, 0, 1.5406);
    expect(check.issue(_source, true), isNull);
    expect(check.issue(_second, false), '未覆盖所选范围');
    expect(check.issue({..._source, 'channels': []}, false), '缺少所选通道');
    expect(check.issue({..._source, 'points': 21}, false), '原件不足 30 个实测点');
    expect(check.issue({..._source, 'conditions': {}}, true),
        'Review missing wavelength');
    expect(
        check.issue({
          ..._source,
          'conditions': {'wavelength_angstrom': 1.7889}
        }, true),
        'Wavelength mismatch');
    expect(
        phaseIdentity({
          ..._phase,
          'cell': [5, 5, 5, 90, 90, 90],
          'space_group': 'Fd-3m'
        }),
        contains('Fd-3m'));
  });
  testWidgets(
      'Preview common range, correct wavelength, archive declared source',
      (t) async {
    await t.binding.setSurfaceSize(const Size(683, 384));
    addTearDown(() => t.binding.setSurfaceSize(null));
    Map? result;
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Builder(
                builder: (context) => TextButton(
                    child: const Text('open'),
                    onPressed: () async {
                      result = await showDialog<Map>(
                          context: context,
                          builder: (_) => PhasesDialog(
                                  api: DemoApi(),
                                  english: true,
                                  asset: const {
                                    'id': 'measured',
                                    'metadata': _source
                                  },
                                  catalog: [
                                    _source,
                                    _second,
                                    _phase
                                  ]));
                    })))));
    Future<void> press(String label) async {
      final item = find.text(label);
      await t.ensureVisible(item);
      await t.pumpAndSettle();
      await t.tap(item);
      await t.pumpAndSettle();
    }

    await press('open');
    await press('Batch range check');
    await press('s · b.csv');
    expect(find.textContaining('2 selected · 1 to review'), findsOneWidget);
    expect(find.textContaining('15 – 60°'), findsWidgets);
    await press('Close');
    expect(result, isNull);
    await press('demo · Si.cif');
    final wavelength = find.byKey(const ValueKey(('wavelength', 0)));
    await t.enterText(wavelength, '2');
    await t.pumpAndSettle();
    await press('Calculate and archive');
    expect(find.textContaining('Original wavelength'), findsOneWidget);
    expect(
        t
            .widget<EditableText>(find.descendant(
                of: wavelength, matching: find.byType(EditableText)))
            .focusNode
            .hasFocus,
        isTrue);
    await t.enterText(wavelength, '1.5406');
    await t.enterText(find.byKey(const ValueKey(('radiation', 0))), 'Cu test');
    await t.pumpAndSettle();
    await press('Calculate and archive');
    expect(result?['instrument']?['radiation'], 'Cu test');
    expect(result?['instrument']?['wavelength'], 1.5406);
    expect(result?['lo'], 10);
    expect(result?['hi'], 75);
  });

  test('shared roster warns about leakage, extrapolation and missing controls',
      () {
    final input = ModelChoice(english: true, channel: 0, files: [
      for (final id in ['a', 'b', 'c', 'd', 'e', 'f', 'g', 'x']) _file(id)
    ], roles: const {
      'a': 'standard',
      'b': 'standard',
      'c': 'standard',
      'd': 'standard',
      'e': 'test',
      'f': 'test',
      'g': 'unknown',
      'x': 'unknown'
    }, levels: const {
      'a': '1',
      'b': '2',
      'c': '3',
      'd': '4',
      'e': '1.5',
      'f': '8'
    }, settings: const {
      'lo': '410',
      'hi': '690',
      'unit': 'mg/L',
      'folds': '5'
    }, groups: const {
      'a': 'A',
      'b': 'B',
      'c': 'C',
      'd': 'D',
      'e': 'E',
      'f': 'F',
      'g': ' a ',
      'x': ''
    });
    expect(input.trainingGroups.length, 4);
    expect(input.tests.length, 2);
    expect(input.span, '1.0 – 4.0 mg/L');
    expect(input.issues['f']?.message, 'Outside calibration range');
    expect(input.issues['g']?.message, 'Group spans roles or levels');
    expect(input.issues['x']?.field, 'group-x');
    expect(input.warnings, contains('No independent QC. Predictions withheld'));
    expect(input.warnings, contains('Folds exceed training groups'));
    final repeated = ModelChoice(english: false, channel: 0, files: [
      _file('a'),
      {..._file('b'), 'sha256': 'a'}
    ], roles: const {
      'a': 'blank',
      'b': 'standard'
    }, levels: const {
      'b': '2'
    }, settings: const {});
    expect(repeated.issues['b']?.message, '同一原谱已入选');
  });

  for (final pls in [false, true]) {
    for (final size in const [Size(683, 384), Size(900, 680)]) {
      testWidgets(
          '${pls ? "PLS" : "external"} roster focuses a filtered invalid row · $size',
          (t) async {
        await t.binding.setSurfaceSize(size);
        addTearDown(() => t.binding.setSurfaceSize(null));
        final api = DemoApi();
        addTearDown(api.close);
        final parent = {
          'id': 'prior',
          'params': {
            'analyte': 'Fe',
            'signal': 'absorbance',
            'unit': 'mg/L',
            'max_rmsep': 1,
            'lo': 410,
            'hi': 650,
            'samples': [
              {'asset': 'x', 'role': 'unknown', 'group': 'X'},
              {
                'asset': 'a',
                'role': 'standard',
                'group': 'A',
                'concentration': 1
              },
              {
                'asset': 'b',
                'role': 'standard',
                'group': 'B',
                'concentration': 2
              },
              {
                'asset': 'c',
                'role': 'standard',
                'group': 'C',
                'concentration': 3
              },
              {
                'asset': 'd',
                'role': 'standard',
                'group': 'D',
                'concentration': 4
              },
              {'asset': 'q', 'role': 'qc', 'group': pls ? '' : 'Q'},
            ]
          }
        };
        final files = [
          for (final id in ['a', 'b', 'c', 'd', 'q']) _file(id)
        ];
        await t.pumpWidget(MaterialApp(
            home: Scaffold(
                body: pls
                    ? PlsDialog(
                        api: api,
                        asset: _file('x'),
                        assets: files,
                        project: 'p',
                        english: true,
                        parent: parent)
                    : QuantitationDialog(
                        api: api,
                        asset: _file('x'),
                        assets: files,
                        project: 'p',
                        english: true,
                        parent: parent))));
        await t.tap(find.byKey(ValueKey(pls ? 'pls-next' : 'quant-next')));
        await t.pumpAndSettle();
        expect(find.textContaining(pls ? 'Train 4' : 'Standards 4'),
            findsOneWidget);
        await t.enterText(find.byKey(const ValueKey('model-filter')), 'hidden');
        await t.pumpAndSettle();
        await t.tap(find.byKey(const ValueKey('model-checks')));
        await t.pumpAndSettle();
        await t.tap(find.text('QC  ·  q.csv'));
        await t.pumpAndSettle();
        final target = find
            .byKey(ValueKey(pls ? 'pls-group-q' : 'quant-concentration-q-qc'));
        final entry = t.widget<EditableText>(
            find.descendant(of: target, matching: find.byType(EditableText)));
        expect(entry.focusNode.hasFocus, isTrue);
        expect(t.takeException(), isNull);
      });
    }
    testWidgets(
        '${pls ? "PLS" : "external"} locates the missing method parameter',
        (t) async {
      await t.binding.setSurfaceSize(const Size(683, 384));
      addTearDown(() => t.binding.setSurfaceSize(null));
      final api = DemoApi();
      addTearDown(api.close);
      await t.pumpWidget(MaterialApp(
          home: Scaffold(
              body: pls
                  ? PlsDialog(
                      api: api,
                      asset: _file('x'),
                      assets: const [],
                      project: 'p',
                      english: false)
                  : QuantitationDialog(
                      api: api,
                      asset: _file('x'),
                      assets: const [],
                      project: 'p',
                      english: false))));
      await t.tap(find.byKey(ValueKey(pls ? 'pls-next' : 'quant-next')));
      await t.pumpAndSettle();
      final target =
          find.byKey(ValueKey(pls ? 'pls-analyte' : 'quant-analyte'));
      final entry = t.widget<EditableText>(
          find.descendant(of: target, matching: find.byType(EditableText)));
      expect(entry.focusNode.hasFocus, isTrue);
    });
  }
}

Map<String, dynamic> _file(String id) => {
      'id': id,
      'sha256': id,
      'name': '$id.csv',
      'kind': 'uvvis',
      'metadata': {
        'channels': ['A'],
        'range': [400, 700]
      }
    };
