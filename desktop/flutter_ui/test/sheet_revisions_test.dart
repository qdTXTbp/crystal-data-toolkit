import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:crystal_ui/ui/sheet_revisions.dart';

void main() {
  const heat = {
    'asset': 'a',
    'target': 'b',
    'result': 'old',
    'operation': 'sheet_grid',
    'version': 2,
    'mode': 'heatmap',
    'columns': true,
    'values': false
  };
  const other = {
    'asset': 'c',
    'target': 'd',
    'result': 'other',
    'operation': 'sheet_plot',
    'version': 1,
    'mode': null,
    'columns': false,
    'values': true
  };

  testWidgets(
      'show pending recipes on target, old result and linked paper only',
      (t) async {
    Map? chosen;
    String? opened;
    Future<void> render(String id, {Map? record, bool busy = false}) async {
      await t.pumpWidget(MaterialApp(
          home: Scaffold(
              body: SheetRevisions(
                  project: const {
            'assets': [
              {'id': 'a', 'name': 'source'},
              {'id': 'b', 'name': 'derived'},
              {'id': 'c', 'name': 'branch'},
              {'id': 'd', 'name': 'other'}
            ],
            'sheetRecalculations': [heat, other]
          },
                  active: id,
                  record: record,
                  busy: busy,
                  recalculate: (v) => chosen = v,
                  openResult: (key) => opened = key))));
      await t.pumpAndSettle();
    }

    await render('b');
    expect(find.text('列设置变化'), findsOneWidget);
    expect(find.text('重算数据表联动图'), findsNothing);
    await t.tap(find.text('重算热力图'));
    expect(chosen, heat);
    await render('a', record: {'id': 'old'});
    await t.tap(find.text('查看来源 v2'));
    expect(opened, 'old');
    await render('a', record: {'id': 'unrelated'});
    expect(find.text('重算热力图'), findsNothing);
    await render('c',
        record: {
          'id': 'paper',
          'operation': 'paper_table',
          'params': {
            'sources': ['old']
          }
        },
        busy: true);
    expect(find.text('source → derived'), findsOneWidget);
    expect(find.text('重算数据表联动图'), findsNothing);
    expect(
        t
            .widget<FilledButton>(find.widgetWithText(FilledButton, '重算热力图'))
            .onPressed,
        isNull);
  });
}
