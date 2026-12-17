import 'dart:convert';

import 'package:crystal_ui/ui/documents.dart';
import 'package:crystal_ui/ui/projects.dart';
import 'package:crystal_ui/ui/sheet_editor.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

import 'documents_test.dart' show SessionApi;

/// Simulate only disk/API persistence. Use the same 2,048-row framing as
/// workbench/sheet_pages.py, with distinct originals sharing one filename.
class _Workspace extends SessionApi {
  static const count = 100000, page = 2048;
  final originals = {
    for (final id in ['a00', 'a03'])
      id: List.generate(count, (i) => ['${id}-${i + 1}', 'raw-${i + 1}'])
  };
  final drafts = <String, Map<String, dynamic>>{};
  final revision = <String, String>{};
  final stage = <String, Map<int, List<List<String>>>>{};
  final writes = <(String, List<int>)>[];
  final discarded = <String>[];
  String hash(String id) => (id == 'a00' ? 'a' : 'b') * 64;

  @override
  Future<dynamic> getJson(String path) async {
    final reply = await super.getJson(path);
    if (path.contains('/project?id=')) {
      for (final a in reply['assets']) {
        if (!originals.containsKey(a['id'])) continue;
        a['kind'] = 'table';
        a['sha256'] = hash(a['id']);
      }
      reply['documents'] = jsonDecode(jsonEncode(session));
    }
    return reply;
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path.endsWith('/documents')) {
      // Serialize eagerly so a live widget cannot mutate the persisted state.
      return super.postJson(path, jsonDecode(jsonEncode(body)));
    }
    if (!path.endsWith('/tables')) return super.postJson(path, body);
    final String id = body['asset'];
    final raw = originals[id]!;
    final saved = drafts[id];
    final offset = body['offset'] as int? ?? 0;
    final end = (offset + page).clamp(0, count);
    expect(body['project'], 'p');
    if (body['action'] != 'open') expect(body['sha256'], hash(id));
    Map<String, dynamic> start(String ticket, List rows) => {
          'rows': rows.take(page).toList(),
          'ticket': '$ticket-$id',
          'count': count,
        };
    switch (body['action']) {
      case 'open':
        expect(body['paged'], isTrue);
        return <String, dynamic>{
          'sha256': hash(id),
          'pageSize': page,
          'revision': revision[id] ?? '',
          ...start('raw', raw),
          if (saved != null)
            'draft': <String, dynamic>{
              ...saved,
              ...start('copy', saved['rows'])
            }
        };
      case 'page':
        expect(body['ticket'], anyOf('raw-$id', 'copy-$id'));
        final List rows = body['ticket'] == 'raw-$id' ? raw : saved!['rows'];
        return {'offset': offset, 'rows': rows.sublist(offset, end)};
      case 'stage':
        expect(body['ticket'], anyOf(isNull, 'stage-$id'));
        final rows = body['rows'] as List;
        expect(rows.length, end - offset);
        (stage[id] ??= {})[offset] = [
          for (final row in rows) List<String>.from(row)
        ];
        return {'ticket': 'stage-$id', 'offset': offset};
      case 'draft':
        expect(body['revision'], revision[id] ?? '');
        expect(body['ticket'], 'stage-$id');
        expect(body['count'], count);
        final pages = stage.remove(id)!;
        expect(body['changes'], pages.keys.toList());
        writes.add((id, pages.keys.toList()));
        final copy = List<List<String>>.of(saved?['rows'] ?? raw);
        pages.forEach((i, rows) => copy.setAll(i, rows));
        drafts[id] = {
          'rows': copy,
          'columns': body['columns'],
          'header': body['header']
        };
        revision[id] = writes.length.toRadixString(16).padLeft(64, '0');
        return {'revision': revision[id]};
      case 'discard':
        expect(body['revision'], revision.remove(id));
        discarded.add(id);
        drafts.remove(id);
        return {'discarded': true};
      default:
        throw StateError('Unexpected action ${body["action"]}');
    }
  }
}

void main() {
  testWidgets('12 同名文档与分屏下，两张十万行表的跨页草稿、自动恢复、撤销和重做相互隔离', (t) async {
    await t.binding.setSurfaceSize(const Size(1700, 1450));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = _Workspace();
    addTearDown(api.close);
    final order = DocumentLayout(api.session).tabs.map((d) => d.id).toList();

    // ProjectsDialog keeps an animated progress bar behind modal editors.
    // Advance the test clock through route animation and viewport debounce.
    Future<void> pump() async {
      await t.pump();
      await t.pump(const Duration(milliseconds: 450));
      await t.pump(const Duration(milliseconds: 450));
      await t.pump();
    }

    Future<void> start({String? recent}) async {
      await t.pumpWidget(MaterialApp(
          home: Scaffold(
              body: ProjectsDialog(
                  api: api,
                  recent:
                      recent == null ? null : {'id': 'p', 'draft': recent}))));
      await pump();
    }

    Future<void> tap(Finder f) async {
      await t.ensureVisible(f);
      await t.tap(f);
      await pump();
    }

    Future<void> key(LogicalKeyboardKey key, {bool ctrl = false}) async {
      if (ctrl) await t.sendKeyDownEvent(LogicalKeyboardKey.controlLeft);
      await t.sendKeyEvent(key);
      if (ctrl) await t.sendKeyUpEvent(LogicalKeyboardKey.controlLeft);
      await pump();
    }

    Future<void> enter(String value) async {
      await t.enterText(find.byType(TextFormField), value);
      await tap(find.text('确定'));
    }

    Future<void> edit(String range, String value) async {
      await tap(find.text('编辑数据表'));
      await key(LogicalKeyboardKey.keyG, ctrl: true);
      await enter(range);
      await key(LogicalKeyboardKey.f2);
      await enter(value);
      expect(find.textContaining('已暂存 · 保留草稿关闭'), findsOneWidget);
    }

    void checkCrossPageEdit() {
      final rows = api.drafts['a00']!['rows'] as List;
      expect(rows.sublist(98302, 98306).map((row) => row.last),
          ['raw-98303', 'sample-A', 'sample-A', 'raw-98306']);
      expect(find.text('sample-A').hitTestable(), findsWidgets);
    }

    void checkWorkspace(String id) {
      final state = DocumentLayout(api.session);
      expect(state.tabs.map((d) => d.id), order);
      expect(state.active, id);
      expect(state.pinned, 'ra02');
      expect(find.byType(ReferencePane), findsOneWidget);
      expect(find.text('row-a02'), findsOneWidget);
      expect(find.text('source-$id'), findsOneWidget);
    }

    await start();
    checkWorkspace('a00');
    await edit('B98304:B98305', 'sample-A');
    expect(api.writes.single.$2, [96256, 98304]);
    await tap(find.textContaining('保留草稿关闭'));
    await tap(find.byKey(const ValueKey('document-a03')));
    checkWorkspace('a03');
    await edit('B100000', 'sample-B');
    expect(api.writes.last.$2, [98304]);
    final revisionB = api.revision['a03'];
    // Tear down without clicking close or save on the second table.
    await t.pumpWidget(const SizedBox());
    await pump();
    final views = DocumentLayout(api.session).sheetViews;
    expect(views['a00']!['revision'], api.revision['a00']);
    expect(views['a03']!['revision'], revisionB);
    expect(views['a03']!['r'], 99999);
    await start(recent: 'a00');
    expect(find.byType(SheetEditor), findsOneWidget);
    expect(find.textContaining('已恢复本机草稿'), findsOneWidget);
    checkCrossPageEdit();
    expect(find.text('sample-B'), findsNothing);
    expect(find.textContaining('R98304C2 – R98305C2'), findsOneWidget);
    await key(LogicalKeyboardKey.keyZ, ctrl: true);
    expect(api.discarded, ['a00']);
    expect(find.text('raw-98305').hitTestable(), findsOneWidget);
    expect(api.revision['a03'], revisionB);
    await key(LogicalKeyboardKey.keyY, ctrl: true);
    checkCrossPageEdit();
    expect(api.writes.map((w) => w.$1), ['a00', 'a03', 'a00']);
    expect(api.writes.last.$2, [96256, 98304]);
    await tap(find.textContaining('保留草稿关闭'));
    checkWorkspace('a00');
    await tap(find.byKey(const ValueKey('document-a03')));
    await tap(find.text('编辑数据表'));
    expect(find.text('sample-B').hitTestable(), findsOneWidget);
    expect(find.text('a03-100000').hitTestable(), findsOneWidget);
    expect(find.text('sample-A'), findsNothing);
    await tap(find.textContaining('保留草稿关闭'));
    checkWorkspace('a03');
    expect(api.revision['a03'], revisionB);
    expect(api.originals['a00']![98303].last, 'raw-98304');
    expect(api.originals['a03']!.last.last, 'raw-100000');
    expect(t.takeException(), isNull);
  });
}
