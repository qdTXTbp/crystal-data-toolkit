// Use tests/verify_sheet_conversion.py for the temporary local fixture.
import 'dart:io';
import '../lib/api.dart';
import '../lib/ui/sheet_conversion.dart';
import '../lib/ui/sheet_transfer.dart';

Future<void> main(List<String> args) async {
  final api = Api('http://127.0.0.1:${args[0]}',
      token: Platform.environment['SHEET_TEST_SESSION']);
  Future<dynamic> send(String action, Map<String, dynamic> extra) =>
      api.postJson('/api/desktop/tables',
          {'project': args[1], 'asset': args[2], 'action': action, ...extra});
  try {
    final bridge = SheetTransfer(send, (_) {});
    final initial = await bridge.open();
    var rows = initial['rows'] as List<List<String>>;
    bridge.base = rows;
    final columns = <Map<String, dynamic>>[
      {'role': '标签'},
      {'role': '普通'},
      {
        'role': 'Y',
        'unit': 'mV',
        'uncertainty': {'digits': 2, 'mode': 'bracket'}
      },
      {'role': '误差', 'unit': 'mV'},
      {'role': '分组'},
      {'role': 'X', 'unit': 'nm'},
      {'role': '普通', 'live': true, 'formula': 'C6*2'}
    ];
    final targets = [
      SheetType.identifier,
      SheetType.date,
      SheetType.scientific,
      SheetType.decimal,
      SheetType.flag,
      SheetType.integer
    ];
    for (final (i, t) in targets.indexed) {
      final plan = await planSheetConversion(
          rows: rows,
          columns: columns,
          selection: (1, i, 1, i),
          full: true,
          header: true,
          target: t);
      if (plan == null || plan.changed == 0)
        throw StateError('Did not change column $i');
      rows = plan.rows;
    }
    await bridge.write('draft', rows, columns, true);
    final recovered = SheetTransfer(send, (_) {});
    final draft =
        (await recovered.open())['draft']['rows'] as List<List<String>>;
    if (draft[1][0] != 'S-0007' || double.parse(draft[2][6]) != 1100)
      throw StateError('Draft mismatch');
    recovered.base = draft;
    await recovered.write('save', draft, columns, true);
    if ((await recovered.open())['draft'] != null)
      throw StateError('Save did not clear draft');
  } finally {
    api.close();
  }
}
