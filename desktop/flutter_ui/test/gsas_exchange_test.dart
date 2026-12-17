import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/gsas_exchange.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class ExchangeApi extends Api {
  ExchangeApi() : super('http://localhost');
  final calls = <Map>[];
  String? radiation = 'PXC';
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
          if (radiation != null)
            'instrument': {'Type': radiation, 'Lam': '1.540000'},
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

Future<ExchangeApi> _open(WidgetTester t,
    {Size size = const Size(1100, 850),
    String name = 'demo',
    List<String> channels = const ['counts']}) async {
  await t.binding.setSurfaceSize(size);
  addTearDown(() => t.binding.setSurfaceSize(null));
  final api = ExchangeApi();
  addTearDown(api.close);
  await t.pumpWidget(MaterialApp(
      theme: buildTheme(Tok.light, Brightness.light),
      home: Scaffold(
          body: Builder(
              builder: (context) => TextButton(
                  onPressed: () => showDialog<Map<String, dynamic>>(
                      context: context,
                      builder: (_) =>
                          GsasExchangeDialog(api: api, project: 'p', asset: {
                            'name': name,
                            'id': 'a',
                            'metadata': {
                              'channels': channels,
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
  await _tap(t, 'open');
  return api;
}

Future<void> _tap(WidgetTester t, String s) async {
  final finder = s == '强度权重来源' || s.startsWith('已归档的') || s.startsWith('可选的')
      ? find.widgetWithText(DropdownButtonFormField<String>, s)
      : find.textContaining(s).last;
  await t.ensureVisible(finder);
  await t.tap(finder);
  await t.pumpAndSettle();
}

void main() {
  testWidgets('GSAS export and import preview with explicit confirmation',
      (t) async {
    final api = await _open(t);
    Future<void> tap(String s) => _tap(t, s);
    await tap('强度权重来源');
    await tap('原始整数计数');
    await tap('已核对');
    await tap('保存 XYE');
    expect(api.calls.single['options']['weights'], 'counts');
    expect(api.calls.single['options'], isNot(contains('excluded_ranges')));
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
    expect(api.calls.last['options'], isNot(contains('excluded_ranges')));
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
    await tap('确认与本轮仪器配置一致后归档');
    await tap('归档结果');
    expect(api.calls.last['path'], '/api/desktop/project/analyze');
    expect(api.calls.last['options']['table_sha256'], 'checksum');
    expect(api.calls.last['options']['source_sha256'], 'source');
    expect(api.calls.last['options']['reflections_sha256'], 'hash-r');
    expect(api.calls.last['options']['reflections'], 'c');
    expect(api.calls.last['operation'], gsasProfile);
    expect(api.calls.last['options'], isNot(contains('excluded_ranges')));
  });

  test('Histogram 排除闭区间保留角度顺序，拒绝越界、重叠或非有限值', () {
    expect(parseGsasExcludedRanges(' \t\r\n '), isEmpty);
    expect(parseGsasExcludedRanges(' \r\n 30，32 \r74,76.5\n90,90\n'), [
      [30, 32],
      [74, 76.5],
      [90, 90]
    ]);
    for (final bad in [
      '1',
      ' ,3',
      '1,2,3',
      '0,1',
      '-1,1',
      '2,1',
      '1,180',
      '1,NaN',
      'Infinity,1',
      '1,1e999',
      '1,4\n4,6',
      '30,32\n31,35',
      '74,76\n30,32'
    ]) {
      expect(() => parseGsasExcludedRanges(bad), throwsFormatException,
          reason: bad);
    }
    final hundred =
        List.generate(100, (i) => [i + 1, i + 1].join(',')).join('\n');
    expect(parseGsasExcludedRanges(hundred), hasLength(100));
    expect(() => parseGsasExcludedRanges('$hundred\n101,101'),
        throwsFormatException);
  });

  final field = find.byKey(const ValueKey('gsas-exclusions'));
  Future<void> enter(WidgetTester t, String value) async {
    await t.ensureVisible(field);
    await t.enterText(field, value);
    await t.pumpAndSettle();
  }

  void unconfirmed(WidgetTester t) {
    expect(t.widget<CheckboxListTile>(find.byType(CheckboxListTile)).value,
        isFalse);
    expect(find.text('verified'), findsNothing);
    expect(
        t
            .widget<OutlinedButton>(
                find.widgetWithText(OutlinedButton, '核对并预览'))
            .onPressed,
        isNull);
    expect(
        t
            .widget<FilledButton>(find.widgetWithText(FilledButton, '归档结果'))
            .onPressed,
        isNull);
  }

  Future<void> chooseTable(WidgetTester t) async {
    await _tap(t, '读回精修谱');
    await _tap(t, '已归档的 Powder CSV');
    await _tap(t, 'GSAS.csv');
  }

  testWidgets('精修预览返回未知辐射类型时不允许归档', (t) async {
    final api = await _open(t);
    api.radiation = 'unknown';
    await chooseTable(t);
    await _tap(t, '已核对');
    await _tap(t, '核对并预览');
    expect(find.textContaining('不支持的辐射类型 unknown'), findsOneWidget);
    expect(
        t
            .widget<FilledButton>(find.widgetWithText(FilledButton, '归档结果'))
            .onPressed,
        isNull);
    expect(find.byKey(const ValueKey('gsas-radiation')), findsNothing);
  });

  testWidgets('普通多通道 XRD 文件仍可选择独立实测标准差', (t) async {
    final api = await _open(t,
        name: 'powder.raw.csv', channels: const ['counts', 'sigma']);
    expect(find.textContaining('σ = √(I/n)'), findsNothing);
    await _tap(t, '强度权重来源');
    await _tap(t, '有独立标准差');
    final selector =
        find.widgetWithText(DropdownButtonFormField<int>, '强度标准差 σ 通道');
    await t.ensureVisible(selector);
    await t.tap(selector);
    await t.pumpAndSettle();
    await _tap(t, '2 · sigma');
    await _tap(t, '已核对');
    await _tap(t, '保存 XYE');
    expect(api.calls.single['options']['weights'], 'sigma');
    expect(api.calls.single['options']['sigma_channel'], 1);
    expect(t.takeException(), isNull);
  });

  for (final name in ['powder.RAW', 'powder.gsa', 'powder.GsAs']) {
    testWidgets('$name 使用每点贡献数固定导出权重，不套用原始计数或实测标准差', (t) async {
      final api = await _open(t, name: name, size: const Size(480, 640));
      expect(find.text('强度权重来源'), findsNothing);
      expect(find.textContaining('σ = √(I/n)，零计数权重为零'), findsOneWidget);
      expect(find.textContaining('非实测标准差'), findsOneWidget);
      expect(
          t
              .widget<FilledButton>(find.widgetWithText(FilledButton, '保存 XYE'))
              .onPressed,
          isNull);
      await _tap(t, '已核对');
      await _tap(t, '保存 XYE');
      expect(api.calls.single['options'], {
        'channel': 0,
        'wavelength': 1.54,
        'confirmed': true,
        'weights': 'gsas_std'
      });
      await chooseTable(t);
      await _tap(t, '已核对');
      await _tap(t, '核对并预览');
      expect(api.calls.last['options'], isNot(contains('weights')));
      expect(t.takeException(), isNull);
    });
  }

  for (final type in ['PXC', 'PNC']) {
    testWidgets('读回 $type 复核仪器配置后才允许归档，每次预览重置确认', (t) async {
      final api = await _open(t);
      api.radiation = type;
      expect(find.textContaining('仪器配置中的辐射类型、波长 (Å)'), findsOneWidget);
      await chooseTable(t);
      await _tap(t, '已核对');
      await _tap(t, '核对并预览');
      final radiation = type == 'PNC' ? '恒波长中子' : '恒波长 X 射线';
      expect(
          find.text('读回 $type（$radiation） · λ = 1.540000 Å'), findsOneWidget);
      bool ready() =>
          t
              .widget<FilledButton>(find.widgetWithText(FilledButton, '归档结果'))
              .onPressed !=
          null;
      expect(ready(), isFalse);
      await _tap(t, '确认与本轮仪器配置一致后归档');
      expect(ready(), isTrue);
      await _tap(t, '核对并预览');
      expect(ready(), isFalse);
      await _tap(t, '确认与本轮仪器配置一致后归档');
      await _tap(t, '归档结果');
      expect(api.calls.last['operation'], gsasProfile);
      expect(api.calls.last['options']['wavelength'], 1.54);
      expect(api.calls.last['options']['confirmed'], isTrue);
      expect(t.takeException(), isNull);
    });
  }

  testWidgets('缺少辐射类型或类型未知均不能归档', (t) async {
    final api = await _open(t);
    await chooseTable(t);
    await _tap(t, '已核对');
    for (final value in [null, 'TOF']) {
      api.radiation = value;
      await _tap(t, '核对并预览');
      expect(find.byKey(const ValueKey('gsas-radiation')), findsNothing);
      expect(
          t
              .widget<FilledButton>(find.widgetWithText(FilledButton, '归档结果'))
              .onPressed,
          isNull);
    }
  });

  testWidgets('窄屏读回时排除区间编辑后需要重新确认，预览与归档传同一组数值', (t) async {
    final api = await _open(t, size: const Size(480, 640));
    await chooseTable(t);
    expect(find.textContaining('不计入 RMSE'), findsOneWidget);
    await enter(t, ' \n ');
    await _tap(t, '已核对');
    await _tap(t, '核对并预览');
    expect(api.calls.single['options'], isNot(contains('excluded_ranges')));
    expect(find.text('verified'), findsOneWidget);
    await enter(t, '30,32\n32,78');
    unconfirmed(t);
    expect(find.textContaining('不能共用端点'), findsOneWidget);
    expect(t.widget<CheckboxListTile>(find.byType(CheckboxListTile)).onChanged,
        isNull);
    expect(api.calls, hasLength(1));
    await enter(t, '30,32');
    await _tap(t, '已核对');
    await _tap(t, '核对并预览');
    expect(api.calls.last['options']['excluded_ranges'], [
      [30, 32]
    ]);
    await enter(t, ' 30.0 , 32 \n\n74，76\n');
    unconfirmed(t);
    await _tap(t, '已核对');
    await _tap(t, '核对并预览');
    final preview = api.calls.last;
    expect(preview['action'], 'preview');
    expect(preview['options']['excluded_ranges'], [
      [30, 32],
      [74, 76]
    ]);
    await _tap(t, '确认与本轮仪器配置一致后归档');
    await _tap(t, '归档结果');
    expect(api.calls.last['operation'], gsasProfile);
    expect(api.calls.last['options']['excluded_ranges'],
        preview['options']['excluded_ranges']);
    expect(t.takeException(), isNull);
  });

  testWidgets('切换 Powder、反射表或导出模式清空区间，导出不附带读回参数', (t) async {
    final api = await _open(t);
    await chooseTable(t);
    void cleared() {
      unconfirmed(t);
      expect(t.widget<TextField>(field).controller!.text, isEmpty);
    }

    await enter(t, '30,32');
    await _tap(t, '已核对');
    await _tap(t, '核对并预览');
    await _tap(t, '可选的反射表 · reflection list CSV file');
    await _tap(t, 'REFL.csv');
    cleared();
    await enter(t, '40,42');
    await _tap(t, '已归档的 Powder CSV');
    await _tap(t, 'REFL.csv');
    cleared();
    await enter(t, '60,62');
    await _tap(t, '导出 XYE');
    expect(field, findsNothing);
    await _tap(t, '强度权重来源');
    await _tap(t, '原始整数计数');
    await _tap(t, '已核对');
    await _tap(t, '保存 XYE');
    expect(api.calls.last['action'], 'export');
    expect(api.calls.last['options'], isNot(contains('excluded_ranges')));
    await _tap(t, '读回精修谱');
    cleared();
    expect(t.takeException(), isNull);
  });
}
