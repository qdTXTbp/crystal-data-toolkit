import 'dart:io';
import 'dart:convert';
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/documents.dart';
import 'package:crystal_ui/ui/sheet_editor.dart';
import 'package:crystal_ui/ui/sheet_range.dart';
import 'package:flutter/material.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

class TableApi extends Api {
  TableApi() : super('http://localhost');
  Map? draft;
  String revision = '';
  final requests = <String>[];
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    requests.add(body['action']);
    switch (body['action']) {
      case 'open':
        final row = List.generate(28, (i) => 'col-$i');
        return <String, dynamic>{
          'sha256': 'hash',
          'revision': revision,
          'rows': List.filled(100000, row),
          'draft': draft == null ? null : {...draft!}
        };
      case 'draft':
        expect(body['revision'], revision);
        draft = body;
        revision = 'a' * 64;
        return {'revision': revision};
      case 'discard':
        revision = '';
        draft = null;
        return {'discarded': true};
      default:
        throw Exception('Unexpected action');
    }
  }
}

class _StableRows extends TableApi {
  @override
  Future<dynamic> postJson(String path, Map<String,dynamic> body) async {
    if(body['action']!='open')return super.postJson(path,body);
    requests.add('open');
    return <String,dynamic>{
      'sha256':'hash','revision':'',
      'rows':[
        ['3','A','3.1415926535'],['1','B','hidden'],['2','A','0.25'],['2','A','0.33']
      ]
    };
  }
}

void main() {
  test('A1 and R1C1 use inclusive endpoints and preserve selection direction',
      () {
    final data =
        jsonDecode(File('../tests/sheet_range_cases.json').readAsStringSync())
            as List;
    expect(data.length, 16);
    for (final entry in data) {
      final result = parseSheetRange(entry['input'], 100000, 28);
      expect(
          result == null ? null : [result.$1, result.$2, result.$3, result.$4],
          entry['expected'],
          reason: entry['input']);
    }
    expect(
        parseSheetRange('DX150001', 150001, 128), (150000, 127, 150000, 127));
    for (final bad in [
      'R1C0',
      'A1:',
      ':A2',
      'A1:A2:B3',
      'A1::B3',
      'A01',
      'Z0',
      'A9.0',
      'Ａ1',
      'A1\nA2',
      'C999999999'
    ]) {
      expect(parseSheetRange(bad, 100000, 28), isNull, reason: bad);
    }
  });

  test('viewport is bound to original, shape and draft revision', () {
    const p = SheetLocation((12, 3, 3, 1), 9, 1, true);
    final v = p.encode('sha', 'v1', 20, 5);
    expect(SheetLocation.read(v, 'sha', 'v1', 20, 5)!.selection, p.selection);
    expect(SheetLocation.read(v, 'sha', 'v2', 20, 5), isNull);
    expect(SheetLocation.read(v, 'other', 'v1', 20, 5), isNull);
    expect(SheetLocation.read(v, 'sha', 'v1', 21, 5), isNull);
    final layout = DocumentLayout();
    for (int i = 0; i < 257; i++) layout.rememberSheet('file-$i', v);
    expect(layout.sheetViews.containsKey('file-0'), false);
    final saved = layout.snapshot();
    layout.rememberSheet('file-3', null);
    expect(DocumentLayout(saved).sheetViews['file-3'], v);
    expect(layout.sheetViews.containsKey('file-3'), false);
  });

  Future<void> open(WidgetTester t, TableApi api, DocumentLayout state) async {
    t.view.devicePixelRatio = 1;
    t.view.physicalSize = const Size(1150, 840);
    addTearDown(t.view.resetPhysicalSize);
    addTearDown(t.view.resetDevicePixelRatio);
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Builder(
                builder: (ctx) => TextButton(
                    onPressed: () => showDialog<void>(
                        context: ctx,
                        builder: (_) => SheetEditor(
                            api: api,
                            project: 'p',
                            asset: const {
                              'id': 'a',
                              'name': 'test',
                              'sha256': 'hash'
                            },
                            initialView: state.sheetViews['a'],
                            onViewport: (v) => state.rememberSheet('a', v))),
                    child: const Text('open'))))));
    await t.tap(find.text('open'));
    await t.pumpAndSettle();
  }

  Future<void> key(WidgetTester t, LogicalKeyboardKey key,
      {bool ctrl = false, bool shift = false}) async {
    if (ctrl) await t.sendKeyDownEvent(LogicalKeyboardKey.controlLeft);
    if (shift) await t.sendKeyDownEvent(LogicalKeyboardKey.shiftLeft);
    await t.sendKeyEvent(key);
    if (shift) await t.sendKeyUpEvent(LogicalKeyboardKey.shiftLeft);
    if (ctrl) await t.sendKeyUpEvent(LogicalKeyboardKey.controlLeft);
    await t.pump();
    await t.pump(const Duration(milliseconds: 450));
    if (find.byType(TextFormField).evaluate().isEmpty) await t.pumpAndSettle();
  }

  Future<void> submit(WidgetTester t, String value) async {
    await t.enterText(find.byType(TextFormField), value);
    await t.tap(find.text('确定'));
    await t.pumpAndSettle();
    await t.pump(const Duration(milliseconds: 500));
  }

  Finder cell(int i, int j) => find.byKey(ValueKey('cell-$i-$j'));

  testWidgets('Column sort and filter are visual. Tab, paste and undo use source IDs', (t)async{
    final api=_StableRows(),state=DocumentLayout();
    addTearDown(api.close);
    await open(t,api,state);
    Future<void> menu(int col,String label) async {
      final at=find.byKey(ValueKey('sheet-heading-$col'));
      await t.tap(at,buttons:kSecondaryMouseButton,kind:PointerDeviceKind.mouse);
      await t.pumpAndSettle();
      await t.tap(find.text(label).last);
      await t.pumpAndSettle();
    }
    await menu(0,'升序');
    await menu(1,'筛选显示');
    await submit(t,'A');
    expect(api.requests,['open']);
    expect(find.text('hidden'),findsNothing);
    expect(find.descendant(of:cell(0,2),matching:find.text('0.25')),findsOneWidget);
    expect(find.descendant(of:cell(1,2),matching:find.text('0.33')),findsOneWidget);
    expect(find.descendant(of:cell(2,2),matching:find.text('3.1415926535')),findsOneWidget);
    await t.tap(cell(0,2));
    await t.pump();
    await key(t,LogicalKeyboardKey.enter);
    await t.enterText(find.byType(TextFormField),'0.123456789');
    await key(t,LogicalKeyboardKey.tab);
    expect(api.draft!['rows'][2][2],'0.123456789');
    expect(api.draft!['rows'][1][2],'hidden');
    expect(state.sheetViews['a']!['r'],3);
    expect(state.sheetViews['a']!['c'],0);
    await key(t,LogicalKeyboardKey.keyZ,ctrl:true);
    expect(api.draft,isNull);
    await t.tap(cell(0,2));
    await t.pump();
    await key(t,LogicalKeyboardKey.arrowDown,shift:true);
    final messenger=t.binding.defaultBinaryMessenger;
    String clip='';
    messenger.setMockMethodCallHandler(SystemChannels.platform,(call)async{
      if(call.method=='Clipboard.setData')clip=call.arguments['text'];
      if(call.method=='Clipboard.getData')return {'text':clip};
      return null;
    });
    addTearDown(()=>messenger.setMockMethodCallHandler(SystemChannels.platform,null));
    await key(t,LogicalKeyboardKey.keyC,ctrl:true);
    expect(clip.trim().replaceAll('\r',''),'0.25\n0.33');
    clip='aa\nbb';
    await key(t,LogicalKeyboardKey.keyV,ctrl:true);
    expect(api.draft!['rows'].map((v)=>v[2]),['3.1415926535','hidden','aa','bb']);
    await menu(0,'冻结至 C1');
    await menu(0,'冻结首行');
    await menu(0,'设置列宽');
    await submit(t,'176');
    final display=state.sheetViews['a']!['display'];
    expect(display['widths']['0'],176);
    expect(display['pinned'],1);
    expect(display['first'],true);
    expect(display['order'],[0,false]);
    expect(display.containsKey('filter'),isFalse);
    expect(t.takeException(),isNull);
    await t.pumpWidget(const SizedBox.shrink());
  });

  testWidgets('large table navigation stores location without creating a draft',
      (t) async {
    final api = TableApi(), state = DocumentLayout();
    await open(t, api, state);
    expect(cell(0, 0), findsOneWidget);
    expect(cell(0, 27), findsNothing);
    await key(t, LogicalKeyboardKey.keyG, ctrl: true);
    await submit(t, 'AB100000:AA99999');
    expect(cell(99999, 27).hitTestable(), findsOneWidget);
    expect(cell(99999, 0), findsNothing);
    expect(find.text('100000').hitTestable(), findsOneWidget);
    expect(find.textContaining('R99999C27 – R100000C28'), findsOneWidget);
    await key(t, LogicalKeyboardKey.arrowLeft, shift: true);
    expect(find.textContaining('R99999C26 – R100000C28'), findsOneWidget);
    await t.tap(find.text('关闭'));
    await t.pumpAndSettle();
    final v = state.sheetViews['a']!;
    expect([v['r'], v['c'], v['endR'], v['endC']], [99999, 27, 99998, 25]);
    expect(v['firstCol'], greaterThan(0));
    expect(api.requests, ['open']);
    await open(t, api, DocumentLayout(state.snapshot()));
    expect(cell(99999, 27).hitTestable(), findsOneWidget);
    await key(t, LogicalKeyboardKey.home, ctrl: true);
    expect(cell(0, 0).hitTestable(), findsOneWidget);
    await key(t, LogicalKeyboardKey.end, ctrl: true);
    expect(cell(99999, 27).hitTestable(), findsOneWidget);
    expect(t.takeException(), isNull);
  });

  testWidgets('mouse rectangle and edited draft survive close and restore',
      (t) async {
    final api = TableApi(), state = DocumentLayout();
    await open(t, api, state);
    final from = t.getCenter(cell(1, 1)), to = t.getCenter(cell(3, 3));
    final gesture = await t.startGesture(from, kind: PointerDeviceKind.mouse);
    await gesture.moveTo(to);
    await t.pump();
    await gesture.up();
    await t.pumpAndSettle();
    expect(find.textContaining('R2C2 – R4C4'), findsOneWidget);
    await key(t, LogicalKeyboardKey.f2);
    await submit(t, 'abc');
    expect(api.draft!['rows'][3][3], 'abc');
    expect(api.draft!['rows'][4][3], 'col-3');
    await t.tap(find.text('联动图'));
    await t.pumpAndSettle();
    await t.tap(find.textContaining('保留草稿关闭'));
    await t.pumpAndSettle();
    expect(state.sheetViews['a']!['revision'], api.revision);
    expect(state.sheetViews['a']!['chart'], true);
    await open(t, api, DocumentLayout(state.snapshot()));
    expect(find.textContaining('R2C2 – R4C4'), findsOneWidget);
    expect(find.text('abc'), findsNWidgets(9));
    await key(t, LogicalKeyboardKey.keyZ, ctrl: true);
    expect(api.draft, isNull);
    await key(t, LogicalKeyboardKey.keyY, ctrl: true);
    expect(api.draft!['rows'][3][3], 'abc');
    await t.tap(find.text('关闭'));
    await t.pump();
    await t.pump(const Duration(milliseconds: 400));
    await t.tap(find.text('放弃'));
    await t.pumpAndSettle();
    expect(api.draft, isNull);
    expect(t.takeException(), isNull);
  });
}
