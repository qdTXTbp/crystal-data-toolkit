import 'package:crystal_ui/ui/sheet_transfer.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('single cell and undo each send one page; save reuses the draft',
      () async {
    final calls = <Map>[];
    final progress = <double?>[];
    const size = 2048;
    final raw = List.generate(100000, (i) => ['$i', '1']);
    var revision = '';
    final transport = SheetTransfer((action, body) async {
      if (action == 'open')
        return <String, dynamic>{
          'sha256': 'abc',
          'revision': '',
          'pageSize': size,
          'rows': raw.take(size).toList(),
          'ticket': 'read',
          'count': raw.length
        };
      expect(body['sha256'], 'abc');
      if (action == 'page') {
        final i = body['offset'] as int;
        return {'offset': i, 'rows': raw.skip(i).take(size).toList()};
      }
      calls.add({'action': action, ...body});
      if (action == 'stage') {
        expect(body['offset'], 4096);
        expect(body['rows'].length, size);
        return {'ticket': 'token', 'offset': body['offset']};
      }
      expect(body['revision'], revision);
      revision += 'v';
      return <String, dynamic>{'revision': revision};
    }, progress.add);
    final first = (await transport.open())['rows'] as List<List<String>>;
    expect(first.length, 100000);
    expect(first.last, raw.last);
    final edit = List<List<String>>.of(first)..[4100] = ['4100', '9'];
    transport.base = first;
    final cols = [
      <String, dynamic>{'role': 'X'},
      <String, dynamic>{'role': 'Y'}
    ];
    await transport.write('draft', edit, cols, false);
    transport.base = edit;
    await transport.write('draft', first, cols, false);
    transport.base = first;
    await transport.write('save', first, cols, false);
    expect(calls.map((c) => c['action']),
        ['stage', 'draft', 'stage', 'draft', 'save']);
    expect(calls.first['rows'][4][1], '9');
    expect(calls[2]['rows'][4][1], '1');
    expect(calls.last['changes'], isEmpty);
    expect(calls.last.containsKey('rows'), false);
    expect(progress.last, isNull);
  });
  test('a missing read page fails instead of opening a truncated table',
      () async {
    final transport = SheetTransfer(
        (action, body) async => action == 'open'
            ? {
                'sha256': 'abc',
                'revision': '',
                'pageSize': 2,
                'rows': [
                  ['1'],
                  ['2']
                ],
                'count': 3,
                'ticket': 'read'
              }
            : {'offset': 2, 'rows': []},
        (_) {});
    await expectLater(transport.open(), throwsFormatException);
  });
}
