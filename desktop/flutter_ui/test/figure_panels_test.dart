import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/figure_panels.dart';
import 'package:crystal_ui/ui/preset_buttons.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class PlateApi extends Api {
  PlateApi() : super('http://localhost');
  final calls = <Map>[];
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    expect(path, '/api/desktop/figures');
    calls.add(body);
    return body['action'] == 'preview'
        ? {
            if (body['linked']?['x'] != null || body['linked'].containsKey('x'))
              'ranges': {
                'x': {
                  'full': [400.0, 800.0],
                  'view': [400.0, 800.0],
                  'quantity': '波长',
                  'unit': 'nm',
                  'basis': 'mixed',
                  'log': false
                }
              },
            'image':
                'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='
          }
        : {'path': 'test.zip'};
  }
}

void main() {
  testWidgets('Plate preview invalidation and stable version ordering',
      (tester) async {
    final api = PlateApi();
    String? path;
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Builder(
                builder: (ctx) => TextButton(
                    onPressed: () async {
                      path = await showDialog<String>(
                          context: ctx,
                          builder: (_) => FigurePanels(
                                  api: api,
                                  project: 'p',
                                  initial: 'first',
                                  records: [
                                    for (final id in ['first', 'second'])
                                      {
                                        'id': id,
                                        'operation': 'peaks',
                                        'asset': 'a'
                                      }
                                  ],
                                  assets: const [
                                    {'id': 'a', 'name': 's.csv'}
                                  ],
                                  methods: const {
                                    'peaks': '找峰'
                                  }));
                    },
                    child: const Text('open'))))));
    Future<void> tap(Finder finder) async {
      await tester.tap(finder);
      await tester.pumpAndSettle();
    }

    await tap(find.text('open'));
    final previewButton = find.widgetWithText(TextButton, '预览排版');
    final exportButton = find.widgetWithText(FilledButton, '导出多子图');
    expect(tester.widget<TextButton>(previewButton).onPressed, isNull);
    expect(tester.widget<FilledButton>(exportButton).onPressed, isNull);
    for (final hint in ['前移 · 此子图已在首位。', '后移 · 此子图已在末位。']) {
      final arrow =
          find.byWidgetPredicate((w) => w is IconButton && w.tooltip == hint);
      expect(tester.widget<IconButton>(arrow).onPressed, isNull);
    }
    await tap(find.byKey(const ValueKey('result-second')));
    expect(tester.widget<TextButton>(previewButton).onPressed, isNotNull);
    expect(tester.widget<FilledButton>(exportButton).onPressed, isNull);
    expect(api.calls, isEmpty);
    await tap(find.byTooltip('前移'));
    await tester.ensureVisible(find.text('共享 X'));
    await tap(find.text('共享 X'));
    await tap(find.text('预览排版'));
    expect(tester.widget<FilledButton>(exportButton).onPressed, isNotNull);
    expect(api.calls.first['project'], 'p');
    expect(api.calls.first['linked'], {'x': null});
    expect(find.text('波长 · nm'), findsOneWidget);
    expect(find.text('列物理量与表头'), findsOneWidget);
    await tester.ensureVisible(find.byType(RangeSlider));
    final slider = tester.widget<RangeSlider>(find.byType(RangeSlider));
    slider.onChanged!(const RangeValues(450, 700));
    slider.onChangeEnd!(const RangeValues(450, 700));
    await tester.pumpAndSettle();
    expect(api.calls.last['linked']['x'], [450, 700]);
    final precision = find.byKey(const ValueKey('type-x'));
    await tester.ensureVisible(precision);
    await tap(precision);
    final low = find.byKey(const ValueKey('limit-下限'));
    final high = find.byKey(const ValueKey('limit-上限'));
    await tester.enterText(low, '399');
    await tap(find.text('更新预览'));
    expect(find.text('范围超出全部子图的总范围。'), findsOneWidget);
    expect(api.calls.length, 2);
    await tester.enterText(low, 'NaN');
    await tap(find.text('更新预览'));
    expect(find.text('请输入两个从小到大的有限数值。'), findsOneWidget);
    await tester.enterText(low, '464.000001');
    await tester.enterText(high, '464.000002');
    await tap(find.text('更新预览'));
    expect(api.calls.last['linked']['x'], [464.000001, 464.000002]);
    expect(find.textContaining('464.000001 – 464.000002'), findsOneWidget);
    await tester.scrollUntilVisible(find.text('单栏'), -200,
        scrollable: find.byType(Scrollable).last);
    expect(api.calls.first['panels'][0]['result'], 'second');
    expect(api.calls.first['panels'][1]['result'], 'first');
    await tap(find.text('单栏'));
    expect(
        tester
            .widget<FilledButton>(find.widgetWithText(FilledButton, '导出多子图'))
            .onPressed,
        isNull);
    await tester.scrollUntilVisible(find.byType(PresetButtons), 250,
        scrollable: find.byType(Scrollable).last);
    final preset =
        tester.widget<PresetButtons>(find.byType(PresetButtons)).value!;
    expect(preset['panels'][0].containsKey('result'), false);
    expect(preset['linked'], {'x': null});
    await tap(find.text('预览排版'));
    expect(api.calls.last['width'], 85);
    expect(api.calls.last['panels'][1]['y'], 80);
    await tap(find.text('导出多子图'));
    expect(api.calls.last['action'], 'export');
    expect(api.calls.last['panels'], api.calls[3]['panels']);
    expect(path, 'test.zip');
  });
}
