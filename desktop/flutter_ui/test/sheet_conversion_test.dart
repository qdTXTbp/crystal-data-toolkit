import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/sheet_conversion.dart';
import 'package:crystal_ui/ui/sheet_conversion_dialog.dart';
import 'package:crystal_ui/ui/sheet_editor.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

const plain = {'role': '普通', 'unit': ''};

Future<List<String>> convertCells(SheetType type, List<String> values,
    {Map col = plain, bool removeZeros = false, String prefix = 'S-'}) async {
  final plan = await planSheetConversion(
      rows: [
        for (final v in values) [v]
      ],
      columns: [
        col
      ],
      selection: (
        0,
        0,
        0,
        0
      ),
      header: false,
      target: type,
      full: true,
      removeZeros: removeZeros,
      prefix: prefix);
  return [for (final row in plan!.rows) row.first];
}

class ConversionApi extends Api {
  ConversionApi() : super('http://localhost');
  final calls = <String>[];
  Map? draft, save;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    final action = body['action'];
    calls.add(action);
    switch (action) {
      case 'open':
        return <String, dynamic>{
          'rows': [
            ['编号', '日期'],
            ['0007', '2024/2/29'],
            ['0010', '2025.6.1'],
            ['', 'NA']
          ],
          'sheet': {
            'header': true,
            'columns': [plain, plain]
          },
          'sha256': 'hash'
        };
      case 'draft':
        draft = body;
        return {'updates': {}};
      case 'discard':
        draft = null;
        return {};
      case 'save':
        save = body;
        return {'id': 'derived'};
      default:
        throw StateError('Unexpected call');
    }
  }
}

void main() {
  test(
      'exact decimal expansion and scientific notation preserve signed digits beyond 53 bits',
      () async {
    final decimal = await convertCells(SheetType.decimal, [
      '+9.007199254740993e15',
      '1.230e-2',
      '-.50',
      '-0.000',
      '1.23450000000000000001'
    ]);
    expect(decimal, [
      '9007199254740993',
      '0.01230',
      '-0.50',
      '-0.000',
      '1.23450000000000000001'
    ]);
    final scientific = await convertCells(SheetType.scientific, decimal);
    expect(scientific, [
      '9.007199254740993e+15',
      '1.230e-2',
      '-5.0e-1',
      '-0e-3',
      '1.23450000000000000001e+0'
    ]);
    expect(await convertCells(SheetType.decimal, scientific), decimal);
  });
  test(
      'integer is exact or rejected; numeric overflow and ambiguous tokens are not coerced',
      () async {
    expect(
        await convertCells(
            SheetType.integer, ['12.00', '1.205e3', '-0.0', '-200e-2']),
        ['12', '1205', '-0', '-2']);
    for (final rejected in [
      '3.01',
      '.4',
      '1e-4',
      'NaN',
      'Infinity',
      '1e-999',
      '1e500',
      '1e130',
      '0xFF',
      '1,000',
      '1+1',
      '=2',
      '3.142(2)'
    ]) {
      await expectLater(
          convertCells(SheetType.integer, [rejected]), throwsFormatException,
          reason: rejected);
    }
  });
  test(
      'date verifies the Gregorian calendar and requires a four digit year first',
      () async {
    expect(
        await convertCells(
            SheetType.date, ['2024/2/29', '2000.02.29', ' 2020-1-5 ']),
        ['2024-02-29', '2000-02-29', '2020-01-05']);
    for (final rejected in [
      '1900/2/29',
      '2026-02-30',
      '2025/13/1',
      '2020/1-3',
      '01/02/03',
      '0000/1/1',
      '45678',
      '2020-01-01T00:00'
    ]) {
      await expectLater(
          convertCells(SheetType.date, [rejected]), throwsFormatException,
          reason: rejected);
    }
  });
  test(
      'explicit flags and text IDs retain declared missing values and protect zeros',
      () async {
    expect(
        await convertCells(SheetType.flag, [
          'Yes',
          'NO',
          '是',
          '假',
          'true',
          'FALSE',
          '1',
          '0',
          '  ',
          '—',
          'NA',
          'n/a'
        ]),
        ['1', '0', '1', '0', '1', '0', '1', '0', '  ', '—', 'NA', 'n/a']);
    await expectLater(
        convertCells(SheetType.flag, ['未知']), throwsFormatException);
    await expectLater(
        convertCells(SheetType.decimal, ['0007']), throwsFormatException);
    expect(await convertCells(SheetType.decimal, ['0007'], removeZeros: true),
        ['7']);
    expect(await convertCells(SheetType.identifier, ['0007'], prefix: '样品-'),
        ['样品-0007']);
    for (final prefix in ['', '=', '+', '@', '\t', '0']) {
      await expectLater(
          convertCells(SheetType.identifier, ['0007'], prefix: prefix),
          throwsFormatException);
    }
  });
  test(
      'reject live targets, formula dependencies, numeric bindings and negative errors',
      () async {
    await expectLater(
        convertCells(SheetType.integer, ['5'],
            col: {'live': true, 'formula': 'C2'}),
        throwsFormatException);
    await expectLater(
        convertCells(SheetType.date, ['2020/1/1'], col: {'role': 'X'}),
        throwsFormatException);
    await expectLater(
        convertCells(SheetType.identifier, ['22'],
            col: {'role': '普通', 'unit': 'nm'}),
        throwsFormatException);
    await expectLater(
        convertCells(SheetType.decimal, ['-1.0'], col: {'role': '误差'}),
        throwsFormatException);
    Future<SheetConversionPlan?> check(String formula) =>
        planSheetConversion(rows: const [
          ['7', '7']
        ], columns: [
          plain,
          {'live': true, 'formula': formula}
        ], selection: (
          0,
          0,
          0,
          0
        ), header: false, target: SheetType.identifier);
    await expectLater(check('mean(C1) + C1'), throwsFormatException);
    expect((await check('C10'))!.rows.first, ['S-7', '7']);
  });
  test(
      'reversed rectangle skips header and a late invalid value leaves all original cells intact',
      () async {
    final rows = [
      ['X', 'a', 'b'],
      ['first', '1.0', '2.00'],
      ['last', '3.0', '4.5']
    ];
    Future<SheetConversionPlan?> run() => planSheetConversion(
        rows: rows,
        columns: const [plain, plain, plain],
        selection: (2, 2, 0, 1),
        header: true,
        target: SheetType.integer);
    await expectLater(
        run(),
        throwsA(isA<FormatException>()
            .having((e) => e.message, 'message', contains('R3C3'))));
    expect(rows[1], ['first', '1.0', '2.00']);
    rows[2][2] = '4.0';
    final plan = (await run())!;
    expect(plan.changed, 4);
    expect(plan.rows, [
      ['X', 'a', 'b'],
      ['first', '1', '2'],
      ['last', '3', '4']
    ]);
    expect(rows[1], ['first', '1.0', '2.00']);
  });
  test('large whole column can be canceled and applies only to requested cells',
      () async {
    final rows = [
      ['kind', 'code'],
      for (int i = 0; i < 100000; i++) ['x', '${i.toString().padLeft(6, "0")}']
    ];
    Future<SheetConversionPlan?> run(bool cancel) => planSheetConversion(
        rows: rows,
        columns: const [plain, plain],
        selection: (10, 1, 1, 1),
        header: true,
        target: SheetType.identifier,
        full: true,
        cancelled: () => cancel);
    expect(await run(true), isNull);
    expect(rows[1], ['x', '000000']);
    final plan = (await run(false))!;
    expect(plan.changed, 100000);
    expect(plan.rows.last, ['x', 'S-099999']);
    expect(rows.last, ['x', '099999']);
    expect(plan.samples.length, 4);
  });
  testWidgets(
      'menu preview is read-only, scope invalidates it, apply undo redo and save use actual rows',
      (t) async {
    t.view.devicePixelRatio = 1;
    t.view.physicalSize = const Size(1450, 1080);
    addTearDown(t.view.resetDevicePixelRatio);
    addTearDown(t.view.resetPhysicalSize);
    final api = ConversionApi();
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Builder(
                builder: (context) => TextButton(
                    onPressed: () => showDialog<String>(
                        context: context,
                        builder: (_) => SheetEditor(
                                api: api,
                                project: 'p',
                                asset: const {
                                  'sha256': 'hash',
                                  'id': 'a',
                                  'name': 'rows.csv'
                                })),
                    child: const Text('open'))))));
    Future<void> tap(String label) async {
      final target = find.text(label).last;
      await t.ensureVisible(target);
      await t.tap(target);
      await t.pump();
      await t.pump(const Duration(milliseconds: 450));
      await t.pump(const Duration(milliseconds: 450));
      if (find.byType(SheetConversionDialog).evaluate().isEmpty)
        await t.pumpAndSettle();
    }

    await tap('open');
    await t.tap(find.byKey(const ValueKey('cell-1-1')));
    await t.pumpAndSettle();
    await tap('行列操作 ▾');
    await tap('类型转换');
    await tap('日期');
    await tap('检查转换');
    expect(find.textContaining('将改写 1 格'), findsOneWidget);
    expect(api.calls, ['open']);
    await tap('扩展到所选整列');
    expect(
        t
            .widget<FilledButton>(find.widgetWithText(FilledButton, '应用转换'))
            .onPressed,
        isNull);
    await tap('检查转换');
    expect(find.textContaining('将改写 2 格 · 跳过 1'), findsOneWidget);
    await tap('应用转换');
    final expected = [
      ['编号', '日期'],
      ['0007', '2024-02-29'],
      ['0010', '2025-06-01'],
      ['', 'NA']
    ];
    expect(api.draft!['rows'], expected);
    await tap('撤销');
    expect(api.draft, isNull);
    expect(find.text('2024/2/29'), findsOneWidget);
    await tap('重做');
    expect(api.draft!['rows'], expected);
    await tap('保存派生版本');
    expect(api.save!['rows'], expected);
    expect(api.calls, ['open', 'draft', 'discard', 'draft', 'save']);
  });
}
