import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/paper_table.dart';
import 'package:crystal_ui/ui/sheet_editor.dart';
import 'package:crystal_ui/ui/sheet_issues.dart';
import 'package:crystal_ui/ui/xlsx_import.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'result_diff_test.dart' show DiffApi, open;

class _Tables extends Api {
  _Tables() : super('http://localhost');
  Map? draft;

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path == '/api/desktop/project/xlsx') {
      return <String, dynamic>{
        'name': 'synthetic.xlsx',
        'sha256': 'a' * 64,
        'items': [
          {'sheet': 'alpha', 'index': 1, 'state': 'visible'},
          {'sheet': 'beta', 'index': 2, 'state': 'hidden'},
          {'sheet': 'gamma', 'index': 3, 'state': 'visible'},
        ],
      };
    }
    if (path != '/api/desktop/tables') throw ArgumentError(path);
    switch (body['action']) {
      case 'open':
        return <String, dynamic>{
          'sha256': 'abc',
          'revision': '',
          'sheet': <String, dynamic>{
            'header': true,
            'columns': [
              {'role': 'X', 'unit': 'nm'},
              {'role': 'Y', 'unit': 'mV'},
              {'role': '误差', 'unit': 'mV'},
            ],
          },
          'rows': [
            ['λ', 'signal', 'sigma'],
            ['420', '3.25', '.015'],
            ['430', '3.88', '-.010'],
          ],
        };
      case 'draft':
        draft = body;
        return {'revision': 'a' * 64, 'issues': {}};
      case 'discard':
        draft = null;
        return {'discarded': true};
      default:
        throw ArgumentError(body['action']);
    }
  }
}

void main() {
  test('三线表列名沿用单位，避免重复，即使数值列单位含括号', () {
    expect(
        paperFieldCaption({'alias': '波长', 'heading': 'C1 λ (nm)'}), '波长 (nm)');
    expect(
        paperFieldCaption({
          'alias': '信号 [mV]',
          'heading': 'C2 signal (mV)',
          'unit_suffix': '(mV)'
        }),
        '信号 [mV]');
    expect(
        paperFieldCaption(
            {'alias': '归一化强度', 'unit_suffix': '(counts / (s·mW))'}),
        '归一化强度 (counts / (s·mW))');
    expect(paperFieldCaption({'alias': '', 'heading': '温度 (K)'}), '温度 (K)');
  });

  test('首错定位包含表头，区分公式整列和可直接定位的行', () async {
    expect(sheetDiagnostic('第 3 行 C2 需要有效的估计值。', 3, 2)?.address, 'R3C2');
    expect(sheetDiagnostic('R4C2 错误', 3, 2), isNull);
    expect(sheetDiagnostic('C3 有错误', 3, 2), isNull);
    expect(formulaIssue({'2': '第 4 行计算失败', '1': '第 2 行计算失败'}, 4, 3)?.address,
        'R2C2');
    expect(formulaIssue({'2': '存在循环引用'}, 4, 3)?.address, 'C3');
    const columns = [
      {'role': '备注'},
      {'role': 'X'},
      {'role': '误差'}
    ];
    final rows = [
      ['note', 'x', 'u'],
      ['字', '1', '.1'],
      ['字', 'NaN', '-1']
    ];
    expect((await firstNumericIssue(rows, columns, true))?.address, 'R3C2');
    rows.last[1] = '';
    expect((await firstNumericIssue(rows, columns, true))?.address, 'R3C3');
    rows.last[2] = '0';
    expect(await firstNumericIssue(rows, columns, true), isNull);
  });

  testWidgets('版本差异持续说明按行序比较，并未匹配峰位', (t) async {
    final api = DiffApi();
    addTearDown(api.close);
    await open(t, api);
    expect(find.byKey(const Key('peak-order-notice')), findsOneWidget);
    await t.tap(find.text('仅看差异'));
    await t.pumpAndSettle();
    expect(find.textContaining('请勿据此判断峰位漂移'), findsOneWidget);
  });

  testWidgets('派生表按行列定位首个无效误差，编辑后重新检查并可撤销', (t) async {
    await t.binding.setSurfaceSize(const Size(1440, 960));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = _Tables();
    addTearDown(api.close);
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SheetEditor(
      api: api,
      project: 'p',
      asset: const {'name': 'input.csv', 'id': 'file', 'sha256': 'abc'},
    ))));
    await t.pumpAndSettle();
    final dynamic state = t.state(find.byType(SheetEditor));
    await state.run('检查输入');
    await t.pumpAndSettle();
    expect(state.selection, (2, 2, 2, 2));
    expect(find.textContaining('R3C3 · 误差应为非负有限数'), findsOneWidget);
    await t.tap(find.text('更正此格'));
    await t.pumpAndSettle();
    await t.enterText(find.byType(TextFormField).last, '.010');
    await t.tap(find.text('确定'));
    await t.pumpAndSettle();
    expect(api.draft!['rows'][2][2], '.010');
    expect(find.textContaining('数值与误差列检查通过'), findsOneWidget);
    await state.run('撤销');
    await t.pumpAndSettle();
    expect(state.rows[2][2], '-.010');
    expect(t.takeException(), isNull);
  });

  testWidgets('XLSX 按勾选顺序归档，核对隐藏范围，取消后可返回', (t) async {
    await t.binding.setSurfaceSize(const Size(1200, 920));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = _Tables();
    addTearDown(api.close);
    Map? result;
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Builder(
                builder: (context) => TextButton(
                    onPressed: () async {
                      result = await selectWorkbookSheets(
                          context: context,
                          api: api,
                          path: 'synthetic.xlsx',
                          english: false,
                          index: 1,
                          count: 1);
                    },
                    child: const Text('导入'))))));
    Future<void> tap(String label) async {
      final target = find.text(label);
      await t.ensureVisible(target);
      await t.tap(target);
      await t.pumpAndSettle();
    }

    await tap('导入');
    await tap('#3 · gamma');
    await tap('勾选匹配的可见表（1）');
    expect(find.textContaining('未选 1 张和隐藏 1 张'), findsOneWidget);
    await tap('取消');
    expect(find.text('放弃本次工作表选择？'), findsOneWidget);
    await tap('保留并返回');
    expect(result, isNull);
    await tap('核对全部已选');
    expect(find.text('#2 · beta'), findsNothing);
    expect(t.getTopLeft(find.text('#3 · gamma')).dy,
        lessThan(t.getTopLeft(find.text('#1 · alpha')).dy));
    await tap('确认选择');
    expect(result!['sheets'], ['gamma', 'alpha']);
    expect(result!['sha256'], 'a' * 64);
    expect(t.takeException(), isNull);
  });
}
