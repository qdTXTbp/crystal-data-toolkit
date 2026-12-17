import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/gem_report.dart';
import 'package:crystal_ui/ui/gem_library.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class MockGem extends Api {
  MockGem() : super('http://localhost');
  final calls = <Map>[];
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    calls.add({'path': path, ...body});
    if (path == gemRefsPath) {
      return {
        'total': 1,
        'items': [
          {
            'id': 'ref',
            'version': 2,
            'digest': 'hash',
            'retired': 0,
            'entry': {
              'title': 'Synthetic',
              'citation': 'test',
              'conditions': 'D',
              'ranges': {
                'ri': [1.55, 1.57]
              }
            }
          }
        ]
      };
    }
    if (path == gemReportPath) {
      return {
        'params': {...body['options'], 'canonical': true},
        'data': {
          'warnings': ['实验性'],
          'summary': 'P4 报告',
          'rows': [
            {'编号': 1, '技术': '拉曼'}
          ]
        }
      };
    }
    return <String, dynamic>{'id': 'saved'};
  }
}

void main() {
  testWidgets(
      'select reference, change mode, re-preview and archive exact payload',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1100, 940));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = MockGem();
    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
        home: Scaffold(
            body: Builder(
                builder: (context) => TextButton(
                    onPressed: () => showDialog(
                        context: context,
                        builder: (_) =>
                            GemReportDialog(api: api, project: 'P', assets: [
                              {
                                'id': 'g',
                                'name': '前',
                                'kind': 'gem',
                                'metadata': {
                                  'observation': {'测点': 'P4'}
                                }
                              },
                              {
                                'id': 's',
                                'name': '后',
                                'kind': 'raman',
                                'metadata': {
                                  'channels': ['R']
                                }
                              },
                              {
                                'id': 'x',
                                'name': 'unused',
                                'kind': 'xrd',
                                'metadata': {}
                              }
                            ])),
                    child: const Text('打开'))))));
    Future<void> tap(String label) async {
      final f = find.text(label);
      await t.ensureVisible(f);
      await t.pumpAndSettle();
      await t.tap(f);
      await t.pumpAndSettle();
    }

    await tap('打开');
    expect(find.byType(CheckboxListTile), findsNWidgets(2));
    await tap('前 · 宝石观察');
    await tap('后 · 拉曼');
    await tap('选择宝石参考');
    await tap('引用此版本');
    await tap('已逐项核对所选记录与参考条目的适用条件');
    await tap('预览对照');
    expect(find.text('P4 报告'), findsOneWidget);
    expect(api.calls.last['options']['confirmed'], true);
    expect(api.calls.last['options']['reference'],
        {'id': 'ref', 'version': 2, 'digest': 'hash'});
    await tap('处理状态');
    expect(find.text('P4 报告'), findsNothing);
    expect(
        t
            .widget<FilledButton>(find.widgetWithText(FilledButton, '保存联合报告'))
            .onPressed,
        isNull);
    await tap('预览对照');
    await tap('保存联合报告');
    expect(api.calls.last['options']['confirmed'], false);
    expect(api.calls.last['options']['canonical'], true);
    expect(api.calls.last['asset'], 'g');
    expect(api.calls.last['operation'], gemReportOp);
    expect(api.calls.last['options']['mode'], 'treatment');
  });
  testWidgets(
      'spectral windows use archived units, recheck inputs and save preview',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1024, 900));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = MockGem();
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: GemReportDialog(api: api, project: 'P', assets: [
      for (final id in ['A', 'B'])
        {
          'kind': 'ir',
          'id': id,
          'name': id,
          'metadata': {
            'range': [450, 500],
            'channels': ['IR']
          }
        },
    ]))));
    Future<void> tap(String label) async {
      final f = find.text(label);
      await t.ensureVisible(f);
      await t.pumpAndSettle();
      await t.tap(f);
      await t.pumpAndSettle();
    }

    await tap('处理状态');
    await tap('A · 红外');
    await tap('B · 红外');
    await tap('添加特征窗口');
    expect(find.textContaining('450 – 500 cm⁻¹'), findsOneWidget);
    await t.enterText(find.byType(TextFormField).at(0), 'IR1');
    await t.enterText(find.byType(TextFormField).at(1), '449');
    await t.enterText(find.byType(TextFormField).at(2), '468');
    await tap('应用窗口');
    expect(find.textContaining('请输入共同范围'), findsOneWidget);
    await t.enterText(find.byType(TextFormField).at(1), '460');
    await tap('负谷');
    await tap('应用窗口');
    await tap('已核对同技术的峰归属、通道和实验条件');
    await tap('预览对照');
    expect(api.calls.last['options']['bands_confirmed'], true);
    expect(api.calls.last['options']['windows'].single, {
      'name': 'IR1',
      'kind': 'ir',
      'polarity': 'negative',
      'lo': 460.0,
      'hi': 468.0
    });
    await tap('IR1 · 红外 · 负谷');
    await t.enterText(find.byType(TextFormField).at(2), '475');
    await tap('应用窗口');
    expect(find.text('P4 报告'), findsNothing);
    await tap('预览对照');
    expect(api.calls.last['options']['bands_confirmed'], false);
    await tap('保存联合报告');
    expect(api.calls.last['options']['canonical'], true);
    expect(api.calls.last['options']['windows'].single['hi'], 475);
  });
  testWidgets(
      'reference editing rejects incomplete interval and preserves version',
      (t) async {
    final api = MockGem();
    await t.pumpWidget(
        MaterialApp(home: Scaffold(body: GemLibraryDialog(api: api))));
    await t.pumpAndSettle();
    await t.tap(find.text('编辑'));
    await t.pumpAndSettle();
    await t.enterText(find.byType(TextFormField).at(3), '');
    await t.tap(find.text('保存条目'));
    await t.pumpAndSettle();
    expect(find.textContaining('两个有限端点'), findsOneWidget);
    expect(api.calls.length, 1);
    await t.enterText(find.byType(TextFormField).at(3), '1.56');
    await t.tap(find.text('保存条目'));
    await t.pumpAndSettle();
    final save = api.calls.singleWhere((c) => c['action'] == 'save');
    expect(save['version'], 2);
    expect(save['entry']['ranges']['ri'], [1.56, 1.57]);
  });
}
