import 'dart:convert';
import 'dart:typed_data';

import 'package:crystal_ui/ui/comparison.dart';
import 'package:crystal_ui/ui/spectral_options.dart';
import 'package:crystal_ui/ui/spectral_stats.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'spectral_comparison_test.dart' show SpectralApi;

List<Map<String, dynamic>> _files(int count) => [
      for (var i = 0; i < count; i++)
        {
          'id': 'c$i',
          'project': 'p',
          'name': '$i.csv',
          'sample': i < 2 ? '甲' : '乙',
          'kind': 'raman',
          'channels': ['Counts'],
          'conditions': {'intensity_unit': 'counts'},
          'observation': <String, String>{},
        }
    ];

Finder _field(String label) => find.byWidgetPredicate((w) =>
    w is TextField &&
    (w.decoration?.labelText == label || w.decoration?.hintText == label));

Future<void> _tap(WidgetTester t, String label) async {
  final f = find.text(label).last;
  await t.ensureVisible(f);
  await t.pumpAndSettle();
  await t.tap(f);
  await t.pumpAndSettle();
}

Future<void> _input(WidgetTester t, Finder f, String value) async {
  await t.ensureVisible(f);
  await t.pumpAndSettle();
  await t.enterText(f, value);
  await t.pumpAndSettle();
}

bool _enabled(WidgetTester t, String label) =>
    t
        .widget<FilledButton>(find.widgetWithText(FilledButton, label))
        .onPressed !=
    null;

class _ThumbnailApi extends SpectralApi {
  @override
  Future<Uint8List> getBytes(String path) async => base64Decode(
      'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=');
}

void main() {
  Future<void> show(WidgetTester t, Widget widget,
      {Size size = const Size(1060, 910)}) async {
    await t.binding.setSurfaceSize(size);
    addTearDown(() => t.binding.setSurfaceSize(null));
    await t.pumpWidget(MaterialApp(home: Scaffold(body: widget)));
    await t.pumpAndSettle();
  }

  testWidgets('select all scopes additions and removals to the current filter',
      (t) async {
    final api = SpectralApi();
    await show(t, ComparisonDialog(api: api, project: 'p', items: _files(4)));
    await _input(t, _field('筛选样品或文件名'), '甲');
    await _tap(t, '全选 · 2');
    expect(find.text('保存对照 · 2 / 32'), findsOneWidget);
    expect(_field('排除原因'), findsNothing);
    await _tap(t, '标记排除');
    expect(_enabled(t, '确认排除'), isFalse);
    await _input(t, _field('排除原因'), '信号饱和');
    await _tap(t, '确认排除');
    expect(find.text('计入 1 条 · 已排除 1 条'), findsOneWidget);
    await _input(t, _field('筛选样品或文件名'), '');
    await _tap(t, '全选 · 4');
    expect(find.text('计入 3 条 · 已排除 1 条'), findsOneWidget);
    await _input(t, _field('筛选样品或文件名'), '乙');
    await _tap(t, '取消全选 · 2');
    await _input(t, _field('筛选样品或文件名'), '');
    expect(find.textContaining('已排除 · 信号饱和'), findsOneWidget);
    await _tap(t, '修改排除');
    await _tap(t, '恢复计入');
    expect(find.textContaining('已排除 ·'), findsNothing);
    await _tap(t, '光谱统计');
    await _tap(t, 'PCA 与聚类');
    await _tap(t, '计算并归档');
    expect(api.sent?['options']['items'].map((item) => item['id']).toList(),
        ['c0', 'c1']);
    expect(api.sent?['options']['items'].first.containsKey('exclude'), false);
    expect(t.takeException(), isNull);
  });

  testWidgets('stack preview follows manual order and signed offsets', (t) async {
    final api = SpectralApi();
    addTearDown(api.close);
    await show(t, ComparisonDialog(api: api, project: 'p', items: _files(4)));
    await _tap(t, '全选 · 4');
    await _tap(t, '堆叠与偏移');
    final step = find.byKey(const ValueKey('contrast-stack-step'));
    await _input(t, step, '0');
    await _tap(t, '应用堆叠');
    expect(find.textContaining('请输入非零'), findsOneWidget);
    expect(api.sent, isNull);
    await _input(t, step, '-1.1');
    expect(find.textContaining('向下累加偏移'), findsOneWidget);
    await _tap(t, '反转列表顺序');

    Finder amount(String id, String value) => find.descendant(
          of: find.byKey(ValueKey(id)),
          matching: find.text('ΔY $value'),
        );
    expect(amount('c3', '0'), findsOneWidget);
    expect(amount('c2', '-1.1'), findsOneWidget);
    expect(amount('c0', '-3.3'), findsOneWidget);
    await _tap(t, '应用堆叠');
    expect(find.textContaining('点「保存对照」生成堆叠图'), findsOneWidget);
    await _tap(t, '保存对照 · 4 / 32');
    final options = api.sent!['options'];
    expect(options['stack'], {
      'step': -1.1,
      'order': [4, 3, 2, 1],
    });
    expect(options['items'].map((e) => e['id']).toList(),
        ['c0', 'c1', 'c2', 'c3']);
    expect(options['normalize'], isTrue);
    expect(t.takeException(), isNull);
  });

  testWidgets('bulk selection never silently truncates a large set', (t) async {
    await show(t,
        ComparisonDialog(api: SpectralApi(), project: 'p', items: _files(33)),
        size: const Size(620, 540));
    await _tap(t, '全选 · 33');
    expect(find.textContaining('最多选择 32 条光谱'), findsOneWidget);
    expect(find.text('保存对照 · 0 / 32'), findsOneWidget);
    await _input(t, _field('筛选样品或文件名'), '甲');
    await _tap(t, '全选 · 2');
    expect(find.text('保存对照 · 2 / 32'), findsOneWidget);
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'angle sequence requires explicit direction and review, preserving excluded positions',
      (t) async {
    final api = SpectralApi();
    await show(
        t,
        SpectralStatsDialog(
          api: api,
          catalog: _files(4),
          kind: 'raman',
          group: 'project',
          items: [
            for (var i = 0; i < 4; i++)
              {
                'project': 'p',
                'id': 'c$i',
                'channel': 0,
                if (i == 1) 'exclude': '信号饱和'
              }
          ],
        ));
    await _tap(t, '偏振拉曼');
    await _input(t, _field('积分窗起点 (cm⁻¹)'), '445');
    await _input(t, _field('积分窗终点 (cm⁻¹)'), '482');
    await _tap(t, '等步长填角度');
    await _input(t, _field('起始角 (°)'), '330');
    await _input(t, _field('角度步长 (°)'), '30');
    expect(_enabled(t, '应用角度'), false);
    await _tap(t, '递增');
    expect(find.textContaining('超出 0–360°'), findsOneWidget);
    await _tap(t, '递减');
    expect(find.text('已排除'), findsOneWidget);
    expect(find.text('270°'), findsOneWidget);
    expect(find.text('300°'), findsNothing);
    await _tap(t, '我已核对文件顺序和角度方向');
    expect(_enabled(t, '应用角度'), true);
    await _input(t, _field('角度步长 (°)'), '15');
    expect(_enabled(t, '应用角度'), false);
    await _tap(t, '我已核对文件顺序和角度方向');
    await _tap(t, '应用角度');
    await _input(t, _field('实测偏振角 °').last, '275');
    await _tap(t, '计算并归档');
    final rows = api.sent!['options']['items'] as List;
    expect(rows.map((r) => r['angle']), [330, null, 300, 275]);
    expect(rows[1]['exclude'], '信号饱和');
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'invalid window and duplicate columns keep the scan values editable',
      (t) async {
    Map? next;
    await show(
        t,
        Builder(
            builder: (ctx) => TextButton(
                  onPressed: () async {
                    next = await showDialog<Map>(
                        context: ctx,
                        builder: (_) => const ScanDialog(asset: {
                              'metadata': {
                                'mapping': {
                                  'table': {'header': false}
                                }
                              }
                            }));
                  },
                  child: const Text('打开面扫描'),
                )));
    await _tap(t, '打开面扫描');
    expect(
        t.widget<CheckboxListTile>(find.byType(CheckboxListTile)).value, false);
    await _tap(t, '长表 · 每行一个读数');
    await _tap(t, '宽表 · 每行一条谱');
    await _tap(t, '宽表 · 每行一条谱');
    await _tap(t, '长表 · 每行一个读数');
    expect(
        t.widget<CheckboxListTile>(find.byType(CheckboxListTile)).value, false);
    await _input(t, _field('强度单位（如 counts、a.u.、%T）'), 'counts');
    await _input(t, _field('积分窗起点 (cm⁻¹)'), '108');
    await _input(t, _field('积分窗终点 (cm⁻¹)'), '108');
    await _tap(t, '积分面积分布');
    await _tap(t, '生成面扫描图');
    expect(next, isNull);
    expect(find.text('积分窗终点须大于起点。'), findsOneWidget);
    await _input(t, _field('积分窗起点 (cm⁻¹)'), '100');
    expect(find.text('积分窗终点须大于起点。'), findsNothing);
    await _input(t, _field('强度列'), '3');
    await _tap(t, '生成面扫描图');
    expect(find.textContaining('第 3 列重复'), findsOneWidget);
    await _input(t, _field('强度列'), '4');
    await _tap(t, '生成面扫描图');
    expect(next?['metric'], 'area');
    expect(next?['columns'], [1, 2, 3, 4]);
    expect(next?['unit'], 'counts');
    expect(next?['lo'], 100);
    expect(next?['hi'], 108);
    expect(next?['header'], false);
    expect(t.takeException(), isNull);
  });

  testWidgets('publication thumbnail stays centered as the workspace resizes',
      (t) async {
    await show(
        t,
        SingleChildScrollView(
            child:
                Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          ComparisonPreview(
              api: _ThumbnailApi(),
              project: 'p',
              result: 'r',
              description: 'PCA')
        ])));
    final thumb = find.byType(InteractiveViewer);
    expect(t.getCenter(thumb).dx, closeTo(530, .5));
    expect(t.widget<InteractiveViewer>(thumb).maxScale, 6);
    await t.binding.setSurfaceSize(const Size(600, 480));
    await t.pumpAndSettle();
    expect(t.getCenter(thumb).dx, closeTo(300, .5));
    expect(t.getSize(thumb).height, lessThanOrEqualTo(336));
    expect(t.takeException(), isNull);
  });
}
