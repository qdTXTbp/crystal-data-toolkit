import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/absorption_bands.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class BandApi extends Api {
  BandApi() : super('http://localhost');
  final calls = <Map>[];
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    calls.add({'path': path, ...body});
    if (path == bandPath)
      return {
        'params': body['options'],
        'data': {
          'summary': '预览已生成',
          'rows': [
            {'峰位': 450}
          ],
          'warnings': [],
          'windows': body['options']['auto']
              ? [
                  {'label': '候选 1', 'lo': 420, 'hi': 480, 'prominence': .8}
                ]
              : []
        }
      };
    return <String, dynamic>{'id': 'new'};
  }
}

void main() {
  testWidgets('move a detected optical band to a user window and save',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1100, 880));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = BandApi();
    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
        home: Scaffold(
            body: Builder(
                builder: (context) => TextButton(
                    onPressed: () => showDialog<Map<String, dynamic>>(
                        context: context,
                        builder: (_) => AbsorptionBandDialog(
                                api: api,
                                project: 'p',
                                record: const {
                                  'operation': 'absorption',
                                  'id': 'a',
                                  'asset': 's',
                                  'params': {'unit': 'percent'},
                                  'data': {
                                    'axis': '波长 (nm)',
                                    'rows': [
                                      {'x': 400},
                                      {'x': 500}
                                    ]
                                  }
                                })),
                    child: const Text('open'))))));
    Future<void> tap(String title) async {
      final f = find.textContaining(title).last;
      await t.ensureVisible(f);
      await t.pumpAndSettle();
      await t.tap(f);
      await t.pumpAndSettle();
    }

    await tap('open');
    await tap('预览吸收带');
    expect(api.calls.single['options']['auto'], isTrue);
    await tap('候选 1');
    expect(
        t
            .widget<FilledButton>(find.widgetWithText(FilledButton, '归档结果'))
            .onPressed,
        isNull);
    await t.enterText(find.byType(TextFormField).last, '475');
    await tap('预览吸收带');
    await tap('归档结果');
    expect(api.calls.last['parent'], 'a');
    expect(api.calls.last['operation'], bandOp);
    expect(api.calls.last['options']['auto'], isFalse);
    expect(api.calls.last['options']['windows'][0]['hi'], 475);
  });
}
