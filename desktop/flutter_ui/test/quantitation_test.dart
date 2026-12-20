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
      'warnings': ['Check calibration'],
      'quantitation': {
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

Future<_Api> _start(WidgetTester t, {bool repeat = true}) async {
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
                          english: true,
                          assets: [
                            for (final id in [
                              'u',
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
                                      {'asset': 'u', 'role': 'unknown'},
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
}
