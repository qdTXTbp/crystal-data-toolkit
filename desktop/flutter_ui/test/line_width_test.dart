import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/line_width.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class WidthApi extends Api {
  WidthApi() : super('http://localhost');
  final calls = <Map>[];
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    calls.add({'path': path, ...body});
    return <String, dynamic>{
      'id': 'new',
      'data': {
        'summary': 'synthetic',
        'warnings': ['experimental'],
        'rows': [],
        'metrics': {'N': 4},
        'line_width': body['operation'] == widthStandard
            ? {
                'mode': 'standard',
                'usable': true,
                'max_relative_error': .01,
                'lo': 10,
                'hi': 90
              }
            : {
                'mode': 'sample',
                'power': 2,
                'wh': {'size_nm': 80.0, 'strain': .002, 'dof': 4}
              }
      }
    };
  }
}

void main() {
  for (final kind in ['table', 'xrd', 'calibration']) {
    testWidgets('Width dialog $kind keeps archive in sync with preview',
        (t) async {
      await t.binding.setSurfaceSize(const Size(1300, 1050));
      addTearDown(() => t.binding.setSurfaceSize(null));
      final api = WidthApi();
      final anchor = {
        'id': 'a',
        'operation': 'fit',
        'params': {
          'shape': 'gaussian',
          'lo': 15,
          'hi': 30,
          'provenance': {'version': 1}
        }
      };
      final isStd = kind == 'calibration';
      await t.pumpWidget(MaterialApp(
          home: Scaffold(
              body: Builder(
                  builder: (context) => TextButton(
                      onPressed: () => showDialog<Map<String, dynamic>>(
                          context: context,
                          builder: (_) => WidthDialog(
                              api: api,
                              project: 'p',
                              asset: {
                                'id': 'asset',
                                'name': 'demo',
                                'kind': isStd ? 'table' : kind
                              },
                              operation: isStd ? widthStandard : widthSample,
                              fits: [anchor],
                              parent: kind == 'xrd'
                                  ? anchor
                                  : isStd
                                      ? {
                                          'operation': widthStandard,
                                          'params': {
                                            'instrument': 'A',
                                            'unit': 'deg',
                                            'standard': 'std',
                                            'wavelength': 1.5406,
                                            'shape': 'gaussian'
                                          }
                                        }
                                      : null,
                              standards: [
                                {
                                  'project': 'p2',
                                  'id': 'ref',
                                  'instrument': 'A',
                                  'shape': 'gaussian',
                                  'lo': 10,
                                  'hi': 90,
                                  'standard': 'std',
                                  'name': 'Demo',
                                  'sample': 'Lab',
                                  'version': 3,
                                  'wavelength': 1.5406
                                }
                              ])),
                      child: const Text('open'))))));
      Future<void> tap(Finder f) async {
        await t.ensureVisible(f);
        await t.pumpAndSettle();
        await t.tap(f);
        await t.pumpAndSettle();
      }

      await tap(find.text('open'));
      FilledButton save() =>
          t.widget<FilledButton>(find.widgetWithText(FilledButton, '归档结果'));
      expect(save().onPressed, isNull);
      if (!isStd) {
        await tap(find.text('选择已归档校准'));
        await tap(find.textContaining('Lab · Demo').last);
        if (kind == 'table') {
          await tap(find.text('表格内 FWHM 单位'));
          await tap(find.text('弧度 (rad)').last);
        }
        expect(
            t
                .widget<OutlinedButton>(
                    find.widgetWithText(OutlinedButton, '预览结果'))
                .onPressed,
            isNull);
        await tap(find.textContaining('已确认测量条件一致'));
      }
      await tap(find.text('预览结果'));
      expect(api.calls.single['path'], widthPath);
      expect(save().onPressed, isNotNull);
      expect(find.text('synthetic'), findsOneWidget);
      if (!isStd) {
        final options = api.calls.first['options'];
        expect(options['reference'], {'id': 'ref', 'project': 'p2'});
        if (kind == 'table') expect(options['unit'], 'rad');
        if (kind == 'xrd') expect(options['fits'], ['a']);
        expect(find.textContaining('80.0000'), findsOneWidget);
        await t.enterText(find.byType(TextFormField).last, '0.003');
        await t.pumpAndSettle();
        expect(save().onPressed, isNull);
        expect(find.text('synthetic'), findsNothing);
        await tap(find.textContaining('已确认测量条件一致'));
        await tap(find.text('预览结果'));
      }
      await tap(find.text('归档结果'));
      expect(api.calls.last['path'], '/api/desktop/project/analyze');
      expect(api.calls.last['options'],
          api.calls[api.calls.length - 2]['options']);
      expect(find.byType(WidthDialog), findsNothing);
    });
  }
}
