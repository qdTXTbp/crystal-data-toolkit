import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/paper_table.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class PaperApi extends Api {
  PaperApi({this.sheet = false}) : super('http://localhost');
  final bool sheet;
  Map? saved;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path == '/api/desktop/project/analyze') {
      saved = body;
      return {'id': 'table1'};
    }
    expect(path, '/api/desktop/tables/paper');
    final ids = body['sources'] as List;
    final separate = body['mode'] == 'separate';
    return {
      'count': ids.length,
      'headings': ['样品', '峰位', if (separate) '误差'],
      'fields': [
        {
          'key': 'center',
          'heading': '峰位',
          'error': 'center_err',
          if (sheet) 'uncertainty': {'digits': 1, 'mode': 'bracket'}
        },
        {'key': 'center_err', 'heading': '误差', 'error': null},
      ],
      'rows': [
        for (final id in ids)
          {
            '样品': id,
            '峰位': separate ? '1.23456' : '1.235(5)',
            if (separate) '误差': '0.005'
          }
      ],
      'labels': {for (final id in ids) id: 'sample-$id'},
      'warnings': [],
    };
  }
}

void main() {
  testWidgets(
      'sheet mode keeps source precision independent of global controls',
      (tester) async {
    final api = PaperApi(sheet: true);
    const record = {'id': 'a', 'asset': 's1', 'operation': 'sheet_table'};
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: PaperTableDialog(
                api: api,
                project: 'p',
                record: record,
                records: const [
          record
        ],
                assets: const [
          {'id': 's1', 'name': 'sample'}
        ]))));
    await tester.pumpAndSettle();
    for (final label in ['沿用数据表', '更新预览', '保存三线表']) {
      await tester.ensureVisible(find.text(label));
      await tester.tap(find.text(label));
      await tester.pumpAndSettle();
      if (label == '更新预览') {
        expect(find.text('误差 1 位有效数字'), findsNothing);
        expect(find.text('1.235(5)', findRichText: true), findsOneWidget);
        expect(find.text('并入估计值'), findsOneWidget);
      }
    }
    expect(api.saved!['options']['mode'], 'sheet');
    expect(api.saved!['options']['sources'], ['a']);
  });

  testWidgets(
      'preview invalidates on edit, compatible versions only, result saved by ID',
      (tester) async {
    final api = PaperApi();
    Map? result;
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Builder(
                builder: (ctx) => TextButton(
                    onPressed: () async {
                      result = await showDialog<Map<String, dynamic>>(
                          context: ctx,
                          builder: (_) => PaperTableDialog(
                                  api: api,
                                  project: 'p',
                                  record: const {
                                    'id': 'a',
                                    'asset': 's1',
                                    'operation': 'fit'
                                  },
                                  records: const [
                                    {
                                      'id': 'a',
                                      'asset': 's1',
                                      'operation': 'fit'
                                    },
                                    {
                                      'id': 'b',
                                      'asset': 's2',
                                      'operation': 'fit'
                                    },
                                    {
                                      'id': 'c',
                                      'asset': 's3',
                                      'operation': 'cell'
                                    }
                                  ],
                                  assets: const [
                                    {'id': 's1', 'name': 'first'},
                                    {'id': 's2', 'name': 'second'}
                                  ]));
                    },
                    child: const Text('open'))))));
    Future<void> tap(Finder f) async {
      await tester.ensureVisible(f);
      await tester.tap(f);
      await tester.pumpAndSettle();
    }

    await tap(find.text('open'));
    expect(find.byKey(const ValueKey('paper-source-c')), findsNothing);
    await tap(find.byKey(const ValueKey('paper-source-b')));
    await tap(find.text('括号'));
    expect(
        tester
            .widget<FilledButton>(find.widgetWithText(FilledButton, '保存三线表'))
            .onPressed,
        isNull);
    await tap(find.text('误差 1 位有效数字'));
    await tap(find.text('更新预览'));
    expect(find.text('1.235(5)', findRichText: true), findsNWidgets(2));
    await tap(find.text('保存三线表'));
    expect(result!['id'], 'table1');
    expect(api.saved!['options']['sources'], ['a', 'b']);
    expect(api.saved!['options']['mode'], 'bracket');
    expect(api.saved!['options']['digits'], 1);
    expect(api.saved!['options']['fields'].length, 2);
  });
}
