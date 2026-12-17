import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/gsas_exchange.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class ExchangeApi extends Api {
  ExchangeApi() : super('http://localhost');
  final calls = <Map>[];
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    calls.add({'path': path, ...body});
    if (body['action'] == 'export')
      return {'points': 12, 'path': 'demo.xye', 'sha256': 'test'};
    if (body['action'] == 'preview')
      return {
        'summary': 'verified',
        'warnings': [],
        'params': {
          'table_sha256': 'checksum',
          'source_sha256': 'source',
          if (body['options']['reflections'] != null) ...{
            'reflections_sha256': 'hash-r',
            'phase_summary': [
              {'相号': 0, '相名': 'Example', '谱内反射数': 1, '反射数': 2}
            ]
          }
        }
      };
    return <String, dynamic>{'id': 'saved'};
  }
}

void main() {
  testWidgets('GSAS export and import preview with explicit confirmation',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1100, 850));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = ExchangeApi();
    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
        home: Scaffold(
            body: Builder(
                builder: (context) => TextButton(
                    onPressed: () => showDialog<Map<String, dynamic>>(
                        context: context,
                        builder: (_) =>
                            GsasExchangeDialog(api: api, project: 'p', asset: {
                              'name': 'demo',
                              'id': 'a',
                              'metadata': {
                                'channels': ['counts'],
                                'conditions': {'wavelength_angstrom': 1.54}
                              }
                            }, tables: const [
                              {
                                'id': 'b',
                                'name': 'GSAS.csv',
                                'sha256': 'abcdef123'
                              },
                              {
                                'id': 'c',
                                'name': 'REFL.csv',
                                'sha256': '123456789'
                              }
                            ])),
                    child: const Text('open'))))));
    Future<void> tap(String s) async {
      final finder =
          s == '强度权重来源' || s.startsWith('已归档的') || s.startsWith('可选的')
              ? find.widgetWithText(DropdownButtonFormField<String>, s)
              : find.textContaining(s).last;
      await t.ensureVisible(finder);
      await t.tap(finder);
      await t.pumpAndSettle();
    }

    await tap('open');
    await tap('强度权重来源');
    await tap('原始整数计数');
    await tap('已核对');
    await tap('保存 XYE');
    expect(api.calls.single['options']['weights'], 'counts');
    expect(find.textContaining('demo.xye'), findsOneWidget);
    await tap('读回精修谱');
    await tap('已归档的 Powder CSV');
    await tap('GSAS.csv');
    expect(
        t
            .widget<FilledButton>(find.widgetWithText(FilledButton, '归档结果'))
            .onPressed,
        isNull);
    await tap('已核对');
    await tap('核对并预览');
    expect(find.text('verified'), findsOneWidget);
    expect(api.calls.last['options'].containsKey('reflections'), isFalse);
    await tap('可选的反射表 · reflection list CSV file');
    await tap('REFL.csv');
    expect(find.text('verified'), findsNothing);
    expect(
        t
            .widget<OutlinedButton>(
                find.widgetWithText(OutlinedButton, '核对并预览'))
            .onPressed,
        isNull);
    await tap('已核对');
    await tap('核对并预览');
    expect(api.calls.last['options']['reflections'], 'c');
    expect(find.textContaining('Example · 谱内反射 1 / 2'), findsOneWidget);
    await tap('归档结果');
    expect(api.calls.last['path'], '/api/desktop/project/analyze');
    expect(api.calls.last['options']['table_sha256'], 'checksum');
    expect(api.calls.last['options']['source_sha256'], 'source');
    expect(api.calls.last['options']['reflections_sha256'], 'hash-r');
    expect(api.calls.last['options']['reflections'], 'c');
    expect(api.calls.last['operation'], gsasProfile);
  });
}
