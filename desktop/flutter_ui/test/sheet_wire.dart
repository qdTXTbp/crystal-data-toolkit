// Run through tests/verify_sheet_wire.py with its temporary synthetic project.
import 'dart:io';
import '../lib/api.dart';
import '../lib/ui/sheet_transfer.dart';

void require(bool condition, String message) {
  if (!condition) throw StateError(message);
}

Future<void> main(List<String> args) async {
  final api = Api('http://127.0.0.1:${args[0]}',
      token: Platform.environment['SHEET_TEST_SESSION']);
  var staged = 0;
  Future<dynamic> send(String action, Map<String, dynamic> extra) {
    if (action == 'stage') staged++;
    return api.postJson('/api/desktop/tables',
        {'project': args[1], 'asset': args[2], 'action': action, ...extra});
  }

  try {
    final first = SheetTransfer(send, (_) {});
    final source = await first.open();
    final rows = source['rows'] as List<List<String>>;
    require(rows.length == 100001 && rows.last.first == '99999', 'open');
    first.base = rows;
    final edit = List<List<String>>.of(rows)..[2048] = ['42', '0'];
    final columns = <Map<String, dynamic>>[
      {'role': 'X', 'unit': 'nm'},
      {'role': 'Y', 'live': true, 'formula': 'C1*2'}
    ];
    final draft = await first.write('draft', edit, columns, true);
    final values = draft['updates']['1'] as List;
    require(
        staged == 1 &&
            values.length == 100000 &&
            double.parse(values[2047]) == 84 &&
            double.parse(values.last) == 199998,
        'computed');
    final second = SheetTransfer(send, (_) {});
    final saved = (await second.open())['draft'];
    final restored = saved['rows'] as List<List<String>>;
    require(restored[2048][0] == '42' && double.parse(restored[2048][1]) == 84,
        'recovery');
    second.base = restored;
    final result = await second.write('save', restored, columns, true);
    require(result['id'] != null && staged == 1, 'save');
    final original = await second.open();
    require(original['draft'] == null && original['rows'][2048][0] == '2047',
        'immutable source');
    stdout.writeln(
        'PASS 100000 rows, 1 staged page, formula, restore, derive, original');
  } finally {
    api.close();
  }
}
