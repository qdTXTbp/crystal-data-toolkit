import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/gem_library.dart';
import 'package:crystal_ui/ui/reference_dialog.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class _Api extends Api {
  _Api() : super('http://localhost');
  final saves = <Map>[];
  final lookups = <Map>[];
  String state = 'missing';

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path == gemRefsPath) {
      if (body['action'] == 'save') saves.add(body);
      return {'items': [], 'total': 0};
    }
    expect(path, '/api/desktop/project/reference');
    lookups.add(body);
    if (state == 'missing') throw Exception('缺少本地 RRUFF 拉曼数据包，请先在数据包管理中导入。');
    if (state == 'unknown') throw Exception('服务未响应');
    return {
      'conditions': {},
      'window': [100, 300],
      'warnings': [],
      'total': state == 'none' ? 0 : 1,
      'tolerance': body['tolerance'],
      'candidates': [
        if (state == 'zero')
          {
            'name': 'Quartz',
            'id': 'R1',
            'condition': '未知',
            'wavelength': '',
            'package': 'demo',
            'entry': 'demo.txt',
            'type': 'Processed',
            'reference_count': 1,
            'pairs': [],
            'unmatched': [141]
          }
      ]
    };
  }
}

void main() {
  testWidgets(
      'invalid gem bounds stay in the editor and keep the library query',
      (t) async {
    final api = _Api();
    addTearDown(api.close);
    await t.binding.setSurfaceSize(const Size(1040, 620));
    addTearDown(() => t.binding.setSurfaceSize(null));
    await t.pumpWidget(MaterialApp(
        home: Scaffold(body: GemLibraryDialog(api: api, select: true))));
    await t.pumpAndSettle();
    await t.enterText(find.byType(TextField).first, 'demo');
    await t.tap(find.text('查询'));
    await t.pumpAndSettle();
    await t.tap(find.text('新建条目'));
    await t.pumpAndSettle();
    final fields = find.byType(TextFormField);
    for (final (i, value)
        in ['demo', 'source', 'conditions', '1.8', '1.7', '0', '0'].indexed) {
      await t.enterText(fields.at(i), value);
    }
    await t.ensureVisible(fields.last);
    await t.pumpAndSettle();
    await t.tap(find.text('保存条目'));
    await t.pumpAndSettle();
    expect(find.text('折射率下限不能高于上限。').hitTestable(), findsOneWidget);
    expect(api.saves, isEmpty);
    await t.enterText(fields.at(4), '1.8');
    await t.pumpAndSettle();
    await t.tap(find.text('保存条目'));
    await t.pumpAndSettle();
    expect(api.saves.single['entry']['ranges'], {
      'ri': [1.8, 1.8],
      'biref': [0, 0]
    });
    expect(find.byType(GemLibraryDialog), findsOneWidget);
    expect(find.text('demo'), findsOneWidget);
  });

  testWidgets(
      'RRUFF validation, missing package, no candidates and zero pairs stay distinct',
      (t) async {
    final api = _Api();
    addTearDown(api.close);
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: ReferenceDialog(api: api, project: 'p', result: 'r'))));
    Future<void> search() async {
      await t.tap(find.text('检索本地库'));
      await t.pumpAndSettle();
    }

    await search();
    expect(find.textContaining('请输入矿物名'), findsOneWidget);
    await t.enterText(find.byType(TextField).first, 'Quartz');
    await t.enterText(find.byType(TextField).last, 'NaN');
    await search();
    expect(find.textContaining('容差范围'), findsOneWidget);
    expect(api.lookups, isEmpty);
    await t.enterText(find.byType(TextField).last, '1.5');
    for (final e in const {
      'missing': '本机缺少 RRUFF 拉曼数据包',
      'unknown': '服务未响应',
      'none': '没有可比候选',
      'zero': '峰位零命中'
    }.entries) {
      api.state = e.key;
      await search();
      expect(find.textContaining(e.value), findsOneWidget);
      expect(api.lookups.last['tolerance'], 1.5);
    }
    expect(find.textContaining('命中 0/1'), findsOneWidget);
  });
}
