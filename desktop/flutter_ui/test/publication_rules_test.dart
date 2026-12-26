import 'package:crystal_ui/ui/figure_panels.dart';
import 'package:crystal_ui/ui/publication.dart';
import 'package:crystal_ui/ui/publication_rules.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'batch_publication_test.dart' show StyleApi;

const _operations = [
  'quantitation',
  'instrument_method',
  'beam_correction',
  'vendor_comparison',
  'series_trend',
  'pls',
];

Map<String, dynamic> _record(String op, {int planes = 2}) => {
      'id': op,
      'project': 'p',
      'operation': op,
      'asset': 'sample-$op',
      'data': <String, dynamic>{
        'summary': 'test',
        'axes': {'xReverse': op == 'beam_correction'},
        op: {'valid': planes, 'metric': 'height'},
        'rows': [
          for (var i = 0; i < planes; i++)
            <String, dynamic>{'coordinate': i, 'height': i, 'plane': i}
        ],
      },
    };

class _InstrumentApi extends StyleApi {
  @override
  Future<dynamic> getJson(String path) async {
    final uri = Uri.parse(path);
    expect(uri.path, '/api/desktop/project/result');
    return _record(uri.queryParameters['result']!);
  }
}

void main() {
  final records = [for (final op in _operations) _record(op)];
  test('单图排除方法档案，拼版另外排除光束校正和厂商对照', () {
    expect(publicationRecords(records).map((r) => r['operation']),
        _operations.where((op) => op != 'instrument_method'));
    expect(publicationRecords(records, panels: true).map((r) => r['operation']),
        ['quantitation', 'series_trend', 'pls']);
  });

  test('图例按序列有效平面和专用绘图器的实际能力显示', () {
    for (final planes in [1, 2, 4, 5]) {
      final data = _record('series_trend', planes: planes)['data'];
      expect(PublicationControls.forData(data)!.legend,
          planes == 2 || planes == 4);
    }
    final data = _record('series_trend')['data'];
    data['rows'][0]['height'] = null;
    expect(PublicationControls.forData(data)!.legend, isFalse);
    expect(
        PublicationControls.forData(_record('series_trend', planes: 0)['data']),
        isNull);
    expect(
        PublicationControls.forData({
          'grid_plot': {'mode': 'waterfall'}
        })!
            .line,
        isTrue);
    expect(
        PublicationControls.forData({
          'grid_plot': {'mode': 'surface'}
        })!
            .line,
        isFalse);
    expect(PublicationControls.forData({'microscopy': {}})!.reverse, isFalse);
    expect(
        PublicationControls.forData({'absorption_bands': {}})!.legend, isFalse);
    expect(PublicationControls.forData({'paper_table': {}}), isNull);
  });

  testWidgets('切换五类仪器图时同步更新控件、横轴方向和预览参数', (t) async {
    t.view.physicalSize = const Size(1600, 1150);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.resetPhysicalSize);
    addTearDown(t.view.resetDevicePixelRatio);
    final api = _InstrumentApi();
    addTearDown(api.close);
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: PublicationDialog(
      api: api,
      project: 'p',
      record: records.first,
      records: records,
    ))));
    await t.pumpAndSettle();
    Future<Map> tap(String label) async {
      final item = const {'图例', '黑白线型', '横轴反向'}.contains(label)
          ? find.widgetWithText(FilterChip, label)
          : find.text(label);
      await t.ensureVisible(item);
      await t.tap(item);
      await t.pumpAndSettle();
      return Uri.parse(api.preview).queryParameters;
    }

    expect(find.text('sample-instrument_method'), findsNothing);
    for (final op in _operations.where((op) => op != 'instrument_method')) {
      final reply = await tap('sample-$op');
      expect(reply['result'], op);
      expect(reply['reverse'], op == 'beam_correction' ? '1' : '0');
      expect(find.text('线宽 (pt)'), findsOneWidget);
      expect(find.text('黑白线型'), findsOneWidget);
      expect(find.text('图例'), findsOneWidget);
      expect(find.text('横轴反向'), findsOneWidget);
    }
    expect((await tap('黑白线型'))['mono'], '1');
    expect((await tap('图例'))['legend'], '0');
    expect((await tap('横轴反向'))['reverse'], '1');
  });

  testWidgets('多子图不提供禁选结果或定量图的共享轴', (t) async {
    t.view.physicalSize = const Size(1500, 960);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.resetPhysicalSize);
    addTearDown(t.view.resetDevicePixelRatio);
    final api = _InstrumentApi();
    addTearDown(api.close);
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: FigurePanels(
      api: api,
      project: 'p',
      initial: 'quantitation',
      records: records,
      assets: const [],
      methods: const {},
    ))));
    await t.pumpAndSettle();
    for (final op in _operations) {
      expect(find.byKey(ValueKey('result-$op')),
          independentPlots.contains(op) ? findsOneWidget : findsNothing);
    }
    expect(find.text('共享 X'), findsNothing);
    expect(find.text('共享图例'), findsNothing);
  });
}
