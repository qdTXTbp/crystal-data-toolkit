import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/microscopy.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class MicroApi extends Api {
  MicroApi() : super('http://localhost');
  final calls = <Map>[];
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    calls.add({'path': path, ...body});
    if (body['action'] == 'preview')
      return {
        'params': body['options'],
        'data': {
          'warnings': ['test'],
          'rows': [
            {'数值': 40.0, '单位': 'μm'}
          ]
        }
      };
    return <String, dynamic>{'id': 'saved'};
  }
}

void main() {
  testWidgets('calibrate and measure in native pixels through a 2x zoom',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1180, 870));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = MicroApi();
    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
        home: Scaffold(
            body: Builder(
                builder: (context) => TextButton(
                    onPressed: () => showDialog<Map<String, dynamic>>(
                        context: context,
                        builder: (_) => MicroscopyDialog(
                                api: api,
                                project: 'p',
                                record: const {
                                  'id': 'r',
                                  'asset': 'a',
                                  'operation': 'gem'
                                },
                                source: const {
                                  'width': 200,
                                  'height': 150,
                                  'photo_sha256': 'demo',
                                  'image':
                                      'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='
                                })),
                    child: const Text('open'))))));
    Future<void> click(Finder f) async {
      await t.ensureVisible(f);
      await t.pumpAndSettle();
      await t.tap(f);
      await t.pumpAndSettle();
    }

    await click(find.text('open'));
    final canvas = find.byKey(const ValueKey('micro-photo'));
    final frame = t.getRect(canvas);
    Future<void> mark(double x, double y) async {
      await t.tapAt(
          frame.center + Offset(x * frame.width / 200, y * frame.height / 150));
      await t.pumpAndSettle();
    }

    await t.enterText(find.byType(TextField).first, '100');
    await t.enterText(find.byType(TextField).at(1), 'cal-1');
    await mark(-50, -20);
    await mark(0, -20);
    await click(find.text('设为标尺'));
    await click(find.textContaining('已确认同一平面'));
    await click(find.byTooltip('放大'));
    await mark(0, 0);
    await mark(48, 0);
    await click(find.byTooltip('撤回末点'));
    await mark(40, 0);
    await click(find.text('添加测量'));
    expect(
        t
            .widget<FilledButton>(find.widgetWithText(FilledButton, '归档测量'))
            .onPressed,
        isNull);
    await click(find.text('计算并复核'));
    final opts = api.calls.single['options'];
    expect(opts['photo_sha256'], 'demo');
    expect(opts['calibration']['points'][0][0], closeTo(50, 1e-5));
    expect(opts['items'][0]['points'][1][0], closeTo(120, 1e-5));
    expect(find.textContaining('40.0000'), findsOneWidget);
    await t.enterText(find.byType(TextField).first, '10');
    await t.pumpAndSettle();
    expect(
        t
            .widget<FilledButton>(find.widgetWithText(FilledButton, '归档测量'))
            .onPressed,
        isNull);
    await click(find.textContaining('已确认同一平面'));
    await click(find.text('计算并复核'));
    await click(find.text('归档测量'));
    expect(api.calls.last['path'], '/api/desktop/project/analyze');
    expect(api.calls.last['operation'], microOp);
    expect(api.calls.last['parent'], 'r');
    expect(api.calls.last['options']['calibration']['length'], 10);
  });
}
