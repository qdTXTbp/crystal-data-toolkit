import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/quantitation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class _Api extends Api {
  _Api() : super('http://127.0.0.1:1');
  final requests = <(String, Map<String, dynamic>)>[];
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> payload) async {
    requests.add((path, payload));
    if (path == '/api/desktop/project/analyze')
      return <String, dynamic>{'id': 'saved'};
    return <String, dynamic>{
      'summary': 'Synthetic calibration',
      'review_sha256': 'd' * 64,
      'warnings': ['Check calibration'],
      'quantitation': {
        if (payload['options']['source_result'] != null)
          'source': {'result': 'previous', 'version': 2, 'output_sha256': 'e' * 64, 'origin': 'previous'},
        'model_sha256': 'a' * 64,
        'range': [1, 3],
        'blank_count': 0,
        'response_unit': 'A'
      },
      'metrics': {'slope': 2.0, 'intercept': 0},
      'rows': [
        {'role': 'unknown', 'name': 'u.csv', 'status': 'QC missing'}
      ],
    };
  }
}

Map<String, dynamic> _file(String id) => {
      'id': id,
      'name': '$id.csv',
      'kind': id == 'other' ? 'raman' : 'uvvis',
      'metadata': {
        'channels': ['A'],
        'range': [400, 700]
      }
    };

Future<_Api> _start(WidgetTester t, {bool repeat = true, bool locked = false,
    bool qcAnchor = false}) async {
  await t.binding.setSurfaceSize(const Size(1200, 900));
  addTearDown(() => t.binding.setSurfaceSize(null));
  final api = _Api();
  addTearDown(api.close);
  await t.pumpWidget(MaterialApp(
      home: Scaffold(
          body: Builder(
              builder: (context) => TextButton(
                  onPressed: () => showDialog<Map<String, dynamic>>(
                      context: context,
                      builder: (_) => QuantitationDialog(
                          api: api,
                          project: 'p',
                          asset: _file('u'),
                          locked: locked,
                          english: true,
                          assets: [
                            for (final id in [
                              'u',
                              if (locked) ...['new', 'b', 'oldQc'],
                              'other',
                              's1',
                              's2',
                              's3',
                              'discard'
                            ])
                              _file(id)
                          ],
                          parent: repeat
                              ? {
                                  'id': 'previous',
                                  'asset': 'u',
                                  'data': {'quantitation': {'model_sha256': 'a' * 64}},
                                  'params': {
                                    'analyte': 'Fe',
                                    'unit': 'mg/L',
                                    'signal': 'absorbance',
                                    'feature': 'height',
                                    'baseline': 'linear',
                                    'channel': 0,
                                    'lo': 500,
                                    'hi': 520,
                                    'tolerance_pct': 5,
                                    'confirmed': true,
                                    'samples': [
                                      if (qcAnchor)
                                        {'asset': 'u', 'role': 'qc', 'concentration': 2}
                                      else
                                        {'asset': 'u', 'role': 'unknown'},
                                      if (locked) ...[
                                        {'asset': 'b', 'role': 'blank'},
                                        {'asset': 'oldQc', 'role': 'qc', 'concentration': 2},
                                      ],
                                      for (int i = 1; i <= 3; i++)
                                        {
                                          'asset': 's$i',
                                          'role': 'standard',
                                          'concentration': i
                                        }
                                    ]
                                  }
                                }
                              : null)),
                  child: const Text('Open'))))));
  await t.tap(find.text('Open'));
  await t.pumpAndSettle();
  return api;
}

Future<void> _advance(WidgetTester t) async {
  await t.tap(find.byKey(const ValueKey('quant-next')));
  await t.pumpAndSettle();
}

void main() {
  for (final qcAnchor in [true, false]) {
    testWidgets('Reuse fixed calibration, QC anchor = $qcAnchor', (t) async {
      final api = await _start(t, locked: true, qcAnchor: qcAnchor);
      expect(find.byKey(const ValueKey('quant-analyte')), findsNothing);
      expect(find.byKey(const ValueKey('quant-use-range')), findsNothing);
      await _advance(t);
      await _advance(t);
      expect(find.textContaining('Select at least one QC or unknown'), findsOneWidget);
      expect(api.requests, isEmpty);
      expect(find.byKey(const ValueKey('quant-role-b')), findsNothing);
      expect(find.byKey(const ValueKey('quant-role-oldQc')), findsNothing);
      expect(find.byKey(const ValueKey('quant-role-u')), qcAnchor ? findsNothing : findsOneWidget);
      final id = qcAnchor ? 'new' : 'u';
      final role = t.widget<DropdownButton<String>>(find.byKey(ValueKey('quant-role-$id')));
      expect(role.value, 'exclude');
      expect(role.items!.map((e) => e.value).toSet(),
          {'exclude', 'unknown', if (qcAnchor) 'qc'});
      role.onChanged!('unknown');
      await t.pumpAndSettle();
      await t.tap(find.byKey(const ValueKey('quant-confirm')));
      await t.pumpAndSettle();
      await _advance(t);
      final preview = api.requests.single.$2;
      expect(preview['asset'], qcAnchor ? 's1' : 'u');
      expect(preview['options']['source_result'], 'previous');
      expect(preview['options']['tolerance_pct'], 5);
      expect(preview['options']['samples'], [
        {'asset': 'b', 'role': 'blank'},
        for (int i = 1; i <= 3; i++)
          {'asset': 's$i', 'role': 'standard', 'concentration': i},
        {'asset': id, 'role': 'unknown'},
      ]);
      expect(find.textContaining('No new QC selected'), findsOneWidget);
      await _advance(t);
      expect(api.requests.last.$2, {
        ...preview,
        'operation': 'quantitation',
        'review_sha256': 'd' * 64,
        if (!qcAnchor) 'parent': 'previous',
      });
    });
  }
  testWidgets('Blank method does not invent units or signal', (t) async {
    final api = await _start(t, repeat: false);
    await _advance(t);
    expect(find.textContaining('Enter the analyte'), findsOneWidget);
    expect(api.requests, isEmpty);
  });
  testWidgets(
      'Recheck conditions and keep preview and version inputs identical',
      (t) async {
    final api = await _start(t);
    await _advance(t);
    expect(find.text('other.csv'), findsNothing);
    await _advance(t);
    expect(find.textContaining('Confirm signal'), findsOneWidget);
    expect(api.requests, isEmpty);
    await t.tap(find.byKey(const ValueKey('quant-confirm')));
    await t.pumpAndSettle();
    await _advance(t);
    expect(find.text('Check calibration'), findsOneWidget);
    expect(find.text('QC missing'), findsOneWidget);
    expect(api.requests.single.$1, '/api/desktop/spectroscopy/quantitation');
    final options = api.requests.single.$2['options'];
    expect((options['samples'] as List).length, 4);
    expect(options['samples'][0], {'asset': 'u', 'role': 'unknown'});
    await _advance(t);
    expect(api.requests.last.$1, '/api/desktop/project/analyze');
    expect(api.requests.last.$2, {
      'operation': 'quantitation',
      'review_sha256': 'd' * 64,
      'project': 'p',
      'asset': 'u',
      'parent': 'previous',
      'options': options
    });
    expect(find.byType(QuantitationDialog), findsNothing);
    expect(t.takeException(), isNull);
  });
  testWidgets('Replicates do not count as distinct levels', (t) async {
    final api = await _start(t);
    await _advance(t);
    await t.enterText(
        find.byKey(const ValueKey('quant-concentration-s2-standard')), '1');
    await _advance(t);
    expect(find.textContaining('three distinct'), findsOneWidget);
    expect(api.requests, isEmpty);
  });
  testWidgets('Copy the measured range only on request and keep manual edits',
      (t) async {
    final api = await _start(t);
    final lower = find.byKey(const ValueKey('quant-lo'));
    final upper = find.byKey(const ValueKey('quant-hi'));
    String contents(Finder target) => t.widget<EditableText>(
        find.descendant(of: target, matching: find.byType(EditableText))).controller.text;

    expect(contents(lower), '500');
    expect(contents(upper), '520');
    await t.tap(find.byKey(const ValueKey('quant-use-range')));
    await t.pumpAndSettle();
    expect(contents(lower), '400');
    expect(contents(upper), '700');
    await t.enterText(upper, '390');
    await _advance(t);
    expect(find.textContaining('lower limit must be less'), findsOneWidget);
    await t.enterText(upper, '640');
    await _advance(t);
    await t.tap(find.byKey(const ValueKey('quant-confirm')));
    await t.pumpAndSettle();
    await t.tap(find.text('Back'));
    await t.pumpAndSettle();
    expect(contents(upper), '640');
    await t.tap(find.byKey(const ValueKey('quant-use-range')));
    await t.pumpAndSettle();
    await _advance(t);
    expect(t.widget<CheckboxListTile>(
        find.byKey(const ValueKey('quant-confirm'))).value, isFalse);
    expect(api.requests, isEmpty);
    expect(t.takeException(), isNull);
  });

  testWidgets('Compact preview keeps residuals with samples and omits nulls',
      (t) async {
    const view = QuantitationTable(
      english: true,
      unit: 'mg/L',
      data: {
        'quantitation': {'response_unit': 'counts', 'inverse_stats': {}},
        'rows': [
          {
            'role': 'standard',
            'name': 'standard.csv',
            'status': 'Fit',
            'reference': 2.0,
            'response': 8.0,
            'residual': -0.15,
          },
          {
            'role': 'unknown',
            'name': 'sample.csv',
            'status': 'QC missing',
            'predicted': null,
            'uncertainty': null,
          },
        ],
      },
    );
    await t.pumpWidget(const MaterialApp(
      home: Scaffold(
        body: SizedBox(
          width: 410,
          child: SingleChildScrollView(child: view),
        ),
      ),
    ));
    final compact = find.byKey(const ValueKey('quant-compact-rows'));
    expect(compact, findsOneWidget);
    final residual = find.text('Residual (counts)  -0.150000');
    expect(residual, findsOneWidget);
    expect(t.getRect(find.text('standard.csv')).top, lessThan(t.getRect(residual).top));
    expect(t.getRect(residual).bottom, lessThan(t.getRect(find.text('sample.csv')).top));
    expect(find.text('QC missing'), findsOneWidget);
    expect(find.textContaining('Estimate (mg/L)'), findsNothing);
    expect(find.textContaining('null'), findsNothing);
    expect(t.takeException(), isNull);
  });
}
