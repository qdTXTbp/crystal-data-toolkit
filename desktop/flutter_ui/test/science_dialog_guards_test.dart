import 'package:crystal_ui/ui/beam_correction.dart';
import 'package:crystal_ui/ui/cif_index.dart';
import 'package:crystal_ui/ui/curve_import.dart';
import 'package:crystal_ui/ui/gem_dialog.dart';
import 'package:crystal_ui/ui/gsas_exchange.dart';
import 'package:crystal_ui/ui/jcamp_import.dart';
import 'package:crystal_ui/ui/opus_import.dart';
import 'package:crystal_ui/ui/spc_import.dart';
import 'package:crystal_ui/ui/xrd_difference_dialog.dart';
import 'package:crystal_ui/ui/xrd_phases.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'cif_index_test.dart' show IndexApi;
import 'tutorial_test.dart' show DemoApi;

class _PreviewApi extends DemoApi {
  final inspected = <String>[];
  bool replaceFile = false;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path.endsWith('/check')) {
      return {
        'mapping': {
          'header': ['X', 'I', 'I'],
          'x_column': 1,
          'y_columns': body['mapping']?['y_columns'] ?? [2, 3]
        },
        'sha256': 'a' * 64,
        'axis': 'Raman',
        'name': 'synthetic.csv',
        'quality': {'points': 3, 'direction': 'ascending'},
        'rows': [
          [
            2,
            ['1', '2', '3']
          ]
        ]
      };
    }
    inspected.add(body['kind']);
    return {
      'name': 'synthetic',
      'sha256': (replaceFile ? 'b' : 'a') * 64,
      'warnings': [],
      'traces': [
        for (int i = 0; i < 3; i++)
          {'index': i, 'grid': 'g', 'first': 10, 'last': 15, 'points': 6}
      ],
      'blocks': [
        for (final id in ['ir', 'raman'])
          {
            'id': id,
            'label': id,
            'title': id,
            'available': body['kind'] == id,
            'points': 15,
            'axis': '1/CM'
          }
      ]
    };
  }
}

Future<void> _open(WidgetTester t, Widget widget) async {
  await t.binding.setSurfaceSize(const Size(1480, 1100));
  addTearDown(() => t.binding.setSurfaceSize(null));
  await t.pumpWidget(MaterialApp(home: Scaffold(body: widget)));
  await t.pumpAndSettle();
}

Future<void> _tap(WidgetTester t, Finder finder) async {
  await t.ensureVisible(finder);
  await t.pumpAndSettle();
  await t.tap(finder);
  await t.pumpAndSettle();
}

Future<void> _switch(WidgetTester t) async {
  await _tap(t, find.byKey(const ValueKey('import-technique')));
  await _tap(t, find.text('拉曼').last);
}

void main() {
  testWidgets('CIF ranges reject reversed bounds and retain exact matches',
      (t) async {
    final api = IndexApi();
    addTearDown(api.close);
    await _open(t, CifIndex(api: api));
    await _tap(t, find.textContaining('晶胞参数范围'));
    await t.enterText(find.byKey(const ValueKey('b-min')), '7');
    await t.enterText(find.byKey(const ValueKey('b-max')), '6');
    await t.pumpAndSettle();
    final search = find.widgetWithText(FilledButton, '检索');
    expect(t.widget<FilledButton>(search).onPressed, isNull);
    expect(find.textContaining('b Å 下限不能高于上限'), findsOneWidget);
    await t.enterText(find.byKey(const ValueKey('b-max')), '7');
    await _tap(t, search);
    expect(api.last?['ranges']['b'], [7, 7]);
  });

  testWidgets('XRD displays prospective grid count before generating',
      (t) async {
    await _open(t, const XrdDifferenceDialog(lo: 5, hi: 175));
    await _tap(t, find.byKey(const Key('difference-grid')));
    await _tap(t, find.text('均匀网格').last);
    final input = find.byKey(const Key('difference-grid-step'));
    await t.enterText(input, '.005');
    await t.pumpAndSettle();
    expect(find.textContaining('已有 34001 点'), findsOneWidget);
    await _tap(t, find.byKey(const Key('difference-generate')));
    expect(find.byType(XrdDifferenceDialog), findsOneWidget);
    await t.enterText(input, '.02');
    await t.pumpAndSettle();
    expect(find.textContaining('候选网格 8501 点'), findsOneWidget);
  });

  testWidgets(
      'gem observations preserve zero birefringence and reject reversed indices',
      (t) async {
    final api = DemoApi();
    addTearDown(api.close);
    await _open(t, GemDialog(api: api, project: 'p', name: 'demo'));
    Finder field(String name) => find.byKey(ValueKey('gem-observation-$name'));
    await t.enterText(field('折射率下限'), '1.89');
    await t.enterText(field('折射率上限'), '1.80');
    await t.pumpAndSettle();
    final save = find.widgetWithText(FilledButton, '保存观察表');
    expect(t.widget<FilledButton>(save).onPressed, isNull);
    expect(find.textContaining('折射率下限不能高于上限'), findsOneWidget);
    await t.enterText(field('折射率上限'), '1.89');
    await t.enterText(field('双折射实测值'), '0');
    await t.pumpAndSettle();
    expect(t.widget<FilledButton>(save).onPressed, isNotNull);
  });

  testWidgets(
      'reference cannot reuse a physical sample channel across two asset IDs',
      (t) async {
    final api = DemoApi();
    addTearDown(api.close);
    final files = [
      for (final id in ['a', 'b'])
        {
          'id': id,
          'kind': 'raman',
          'name': '$id.csv',
          'sha256': 'same',
          'metadata': {
            'channels': ['I']
          }
        }
    ];
    await _open(
        t,
        BeamCorrectionDialog(
            api: api,
            project: 'p',
            asset: files.first,
            assets: files,
            english: false,
            parent: const {
              'params': {
                'channel': 0,
                'reference': {'asset': 'b', 'channel': 0}
              }
            }));
    expect(find.textContaining('同一原件的同一通道'), findsOneWidget);
    await _tap(t, find.byType(CheckboxListTile).last);
    expect(
        t
            .widget<FilledButton>(find.widgetWithText(FilledButton, '预览校正'))
            .onPressed,
        isNull);
  });

  testWidgets('phase selection compares original hashes, not names', (t) async {
    final api = DemoApi();
    addTearDown(api.close);
    await _open(
        t,
        PhasesDialog(api: api, asset: const {
          'metadata': {
            'range': [5, 80],
            'channels': ['I']
          }
        }, catalog: [
          for (final id in ['a', 'b', 'c'])
            {
              'id': id,
              'project': 'p',
              'kind': 'structure',
              'name': 'Si.cif',
              'sample': id,
              'sha256': id == 'c' ? 'different' : 'same'
            }
        ]));
    await _tap(t, find.text('a · Si.cif'));
    CheckboxListTile row(String id) => t.widget<CheckboxListTile>(
        find.widgetWithText(CheckboxListTile, '$id · Si.cif'));
    expect(row('b').onChanged, isNull);
    expect(row('c').onChanged, isNotNull);
    await _tap(t, find.text('a · Si.cif'));
    expect(row('b').onChanged, isNotNull);
  });

  testWidgets('GSAS checks valid wavelength against archived conditions',
      (t) async {
    final api = DemoApi();
    addTearDown(api.close);
    await _open(
        t,
        GsasExchangeDialog(api: api, project: 'p', asset: const {
          'id': 'a',
          'name': 'demo',
          'metadata': {
            'channels': ['I'],
            'conditions': {'wavelength_angstrom': 1.54}
          }
        }, tables: const []));
    final field = find.byType(TextFormField).first;
    await t.enterText(field, '12');
    await t.pumpAndSettle();
    expect(find.textContaining('0.01–10 Å'), findsOneWidget);
    await t.enterText(field, '1.25');
    await t.pumpAndSettle();
    expect(find.textContaining('归档波长 1.54 Å'), findsOneWidget);
  });

  testWidgets(
      'same-named columns retain click order with an explicit sort option',
      (t) async {
    final api = _PreviewApi();
    addTearDown(api.close);
    await _open(
        t,
        CurveImportDialog(
            api: api,
            path: 'synthetic.csv',
            kind: 'raman',
            count: 1,
            projectName: 'demo'));
    final column = find.widgetWithText(FilterChip, '第 2 列 · I');
    await _tap(t, column);
    await _tap(t, column);
    expect(find.textContaining('第 3 列 → 第 2 列'), findsOneWidget);
    await _tap(t, find.text('按原始列号排序'));
    expect(find.textContaining('第 2 列 → 第 3 列'), findsOneWidget);
  });

  testWidgets('SPC cancellation can retain selected order or discard it',
      (t) async {
    final api = _PreviewApi();
    addTearDown(api.close);
    Map? selected;
    await _open(
        t,
        Builder(
            builder: (context) => TextButton(
                onPressed: () async {
                  selected = await selectSpc(
                      context: context,
                      api: api,
                      path: 'demo.spc',
                      kind: 'ir',
                      english: false,
                      onKindChanged: (_) {});
                },
                child: const Text('打开'))));
    await _tap(t, find.text('打开'));
    await _tap(t, find.byType(CheckboxListTile).at(2));
    await _tap(t, find.byType(CheckboxListTile).first);
    await _tap(t, find.text('取消'));
    await _tap(t, find.text('保留并继续'));
    await _tap(t, find.text('确认选择'));
    expect(selected?['indices'], [2, 0]);
    await _tap(t, find.text('打开'));
    await _tap(t, find.byType(CheckboxListTile).first);
    await _tap(t, find.text('取消'));
    await _tap(t, find.text('放弃选择'));
    expect(selected, isNull);
  });

  for (final opus in [false, true]) {
    testWidgets(
        '${opus ? 'OPUS' : 'JCAMP'} resets the previous selection when technique changes',
        (t) async {
      final api = _PreviewApi();
      addTearDown(api.close);
      String? accepted;
      Map? result;
      await _open(
          t,
          Builder(
              builder: (context) => TextButton(
                  onPressed: () async {
                    if (opus) {
                      result = await showDialog<Map>(
                          context: context,
                          builder: (_) => OpusImportDialog(
                              api: api,
                              path: 'test.0',
                              kind: 'ir',
                              english: false,
                              index: 1,
                              count: 1,
                              onKindChanged: (kind) => accepted = kind));
                    } else {
                      result = await selectJcamp(
                          context: context,
                          api: api,
                          path: 'test.jdx',
                          kind: 'ir',
                          english: false,
                          onKindChanged: (kind) => accepted = kind);
                    }
                  },
                  child: const Text('打开'))));
      await _tap(t, find.text('打开'));
      final prefix = opus ? 'opus' : 'jcamp';
      await _tap(t, find.byKey(ValueKey('$prefix-block-ir')));
      await _switch(t);
      expect(api.inspected, ['ir', 'raman']);
      expect(accepted, isNull);
      expect(t.widget<FilledButton>(find.byType(FilledButton).last).onPressed,
          isNull);
      await _tap(t, find.byKey(ValueKey('$prefix-block-raman')));
      await _tap(t, find.byType(FilledButton).last);
      expect(accepted, 'raman');
      expect(result?['block'], 'raman');
    });
  }
}
