import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/sheet_clipboard.dart';
import 'package:crystal_ui/ui/sheet_editor.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

const _note = '晶体\t"蓝"\r\nμm、Å、2θ、cm⁻¹ 🧪';
const _other = '  0001\nB / +−  ';

class _Paged extends Api {
  _Paged() : super('http://localhost');
  static const count = 100000, page = 2048;
  final original = List.generate(count, (i) => ['1', 'row-$i', '2'])
    ..[99998] = ['0007', _note, '14']
    ..[99999] = ['11', _other, '22'];
  final pending = <int, List<List<String>>>{};
  final batches = <List<int>>[];
  int discards = 0;
  String revision = '';
  List<List<String>>? draft;

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    expect(path, '/api/desktop/tables');
    expect(body['asset'], 'a');
    final offset = body['offset'] as int? ?? 0;
    final end = (offset + page).clamp(0, count);
    switch (body['action']) {
      case 'open':
        expect(body['paged'], isTrue);
        return <String, dynamic>{
          'sha256': 'hash',
          'revision': '',
          'pageSize': page,
          'count': count,
          'rows': original.sublist(0, page),
          'ticket': 'source',
          'sheet': {
            'header': false,
            'columns': [
              {'role': 'X'},
              {'role': '备注'},
              {'role': 'Y', 'live': true, 'formula': 'C1*2'},
            ]
          }
        };
      case 'page':
        expect(body['ticket'], 'source');
        return {'offset': offset, 'rows': original.sublist(offset, end)};
      case 'stage':
        pending[offset] = [
          for (final row in body['rows']) List<String>.from(row)
        ];
        return {'offset': offset, 'ticket': 'pending'};
      case 'draft':
        expect(body['revision'], revision);
        expect(body['ticket'], 'pending');
        expect(body['changes'], pending.keys.toList());
        expect(body['columns'][2]['formula'], 'C1*2');
        batches.add(pending.keys.toList());
        final copy = List<List<String>>.of(draft ?? original);
        for (final entry in pending.entries) {
          for (final row in entry.value) {
            expect(row[2], isEmpty);
            row[2] = (int.parse(row[0]) * 2).toString();
          }
          copy.setAll(entry.key, entry.value);
        }
        pending.clear();
        draft = copy;
        revision = 'a' * 64;
        return {
          'revision': revision,
          'updates': {
            '2': [for (final row in copy) row[2]]
          }
        };
      case 'discard':
        expect(body['revision'], revision);
        discards++;
        revision = '';
        draft = null;
        return {'discarded': true};
      default:
        throw StateError('Unexpected sheet request');
    }
  }
}

void main() {
  List<List<String>> parse(String s) =>
      decodeSheetTsv(s, maxRows: 150001, maxColumns: 128);
  test(
      'TSV round trip handles standalone blanks, embedded delimiters and literal quotes',
      () {
    for (final block in [
      [
        ['']
      ],
      [
        ['x'],
        [''],
        ['']
      ],
      [
        [''],
        ['x\ry'],
        ['a\tb'],
        ['"quoted"'],
        ['  +01.2300 '],
        ['']
      ],
      [
        ['"abc', _note, ''],
        ['=C1*3', _other, 'A"'],
        ['', '', '']
      ],
    ]) {
      expect(
          parse(encodeSheetTsv(
              block, 0, 0, block.length - 1, block.first.length - 1)),
          block);
    }
    expect(parse(''), [
      ['']
    ]);
    expect(parse('x\r\n\r\n'), [
      ['x'],
      ['']
    ]);
    for (final eol in ['\r\n', '\n', '\r']) {
      expect(parse('a\t"b""c"$eol"d\te"\t$eol'), [
        ['a', 'b"c'],
        ['d\te', '']
      ]);
    }
    expect(parse('A\t"B\r\nC"\t"D""E"\r\n'), [
      ['A', 'B\r\nC', 'D"E']
    ]);
  });
  test('TSV rejects malformed or oversized blocks before editing', () {
    for (final s in [
      '"unclosed',
      '"ok"x',
      'a\tb\r\nc',
      'x\x00y',
      'a' * 32769
    ]) {
      expect(() => parse(s), throwsFormatException);
    }
    expect(parse('🧪' * 32768).single.single.runes.length, 32768);
    expect(() => decodeSheetTsv('a\tb', maxRows: 1, maxColumns: 1),
        throwsFormatException);
    expect(() => decodeSheetTsv('a\rb', maxRows: 1, maxColumns: 1),
        throwsFormatException);
  });

  testWidgets('10 万行表 Ctrl+C/V 选区跨页、公式更新、撤销重做及越界保护', (t) async {
    String? clipboard;
    final messenger = t.binding.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(SystemChannels.platform, (call) async {
      switch (call.method) {
        case 'Clipboard.setData':
          clipboard = call.arguments['text'];
        case 'Clipboard.getData':
          return {'text': clipboard};
        case 'Clipboard.hasStrings':
          return {'value': clipboard?.isNotEmpty == true};
      }
      return null;
    });
    addTearDown(() =>
        messenger.setMockMethodCallHandler(SystemChannels.platform, null));
    final api = _Paged();
    addTearDown(api.close);
    await t.binding.setSurfaceSize(const Size(1480, 960));
    addTearDown(() => t.binding.setSurfaceSize(null));
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SheetEditor(api: api, project: 'p', asset: const {
      'id': 'a',
      'sha256': 'hash',
      'name': 'synthetic.csv'
    }))));
    await t.pumpAndSettle();
    Future<void> ctrl(LogicalKeyboardKey key) async {
      await t.sendKeyDownEvent(LogicalKeyboardKey.controlLeft);
      await t.sendKeyEvent(key);
      await t.sendKeyUpEvent(LogicalKeyboardKey.controlLeft);
      await t.pump();
      await t.pump(const Duration(milliseconds: 450));
      if (key != LogicalKeyboardKey.keyG) await t.pumpAndSettle();
    }

    Future<void> go(String range) async {
      await ctrl(LogicalKeyboardKey.keyG);
      await t.enterText(find.byType(TextFormField), range);
      await t.tap(find.text('确定'));
      await t.pumpAndSettle();
    }

    await go('B100000:A99999');
    await ctrl(LogicalKeyboardKey.keyC);
    final copied = clipboard!;
    expect(copied,
        '0007\t"晶体\t""蓝""\r\nμm、Å、2θ、cm⁻¹ 🧪"\r\n11\t"  0001\nB / +−  "');
    expect(api.batches, isEmpty);
    await go('A98304');
    await ctrl(LogicalKeyboardKey.keyV);
    expect(api.batches.single, [96256, 98304]);
    expect(api.draft!.sublist(98303, 98305), api.original.sublist(99998));
    expect(api.draft![98302], api.original[98302]);
    expect(api.draft![98305], api.original[98305]);
    await go('C98304:C98305');
    await ctrl(LogicalKeyboardKey.keyC);
    expect(clipboard, '14\r\n22');

    await go('B98304');
    clipboard = copied;
    await ctrl(LogicalKeyboardKey.keyV);
    expect(find.textContaining('C3 是公式列'), findsOneWidget);
    await go('A100000');
    await ctrl(LogicalKeyboardKey.keyV);
    expect(find.textContaining('超出表格范围'), findsOneWidget);
    clipboard = '"unterminated\tcell';
    await ctrl(LogicalKeyboardKey.keyV);
    expect(find.textContaining('引号不完整'), findsOneWidget);
    expect(api.batches, hasLength(1));
    expect(api.pending, isEmpty);
    await ctrl(LogicalKeyboardKey.keyZ);
    expect(api.discards, 1);
    expect(api.draft, isNull);
    await ctrl(LogicalKeyboardKey.keyY);
    expect(api.batches.last, [96256, 98304]);
    expect(api.draft!.sublist(98303, 98305), api.original.sublist(99998));
    expect(api.original[98303], ['1', 'row-98303', '2']);

    // Copy the entire calculated column into a writable column. Check every
    // page, including the short final page, and every pasted cell.
    await go('C1:C100000');
    await ctrl(LogicalKeyboardKey.keyC);
    await go('B1');
    await ctrl(LogicalKeyboardKey.keyV);
    expect(api.batches.last, [
      for (var start = 0; start < _Paged.count; start += _Paged.page) start,
    ]);
    expect(api.draft!.length, _Paged.count);
    expect(api.draft!.every((row) => row[1] == row[2]), isTrue);
    expect(api.draft!.last, ['11', '22', '22']);
    expect(api.original.last, ['11', _other, '22']);
    expect(t.takeException(), isNull);
  });
}
