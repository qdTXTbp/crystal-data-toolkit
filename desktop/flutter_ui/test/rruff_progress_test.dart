import 'dart:async';
import 'dart:io';

import 'package:crystal_ui/main.dart' show HomePage;
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/first_run.dart' show setupPath;
import 'package:crystal_ui/ui/mcp_link.dart' show McpLocalOnly;
import 'package:crystal_ui/ui/rruff_progress.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'first_run_test.dart' as setup show WizardApi, click, open;
import 'research_home_test.dart' show BootApi;

const _key = 'fair_oriented';
const _progress = <String, dynamic>{
  'key': _key,
  'state': 'running',
  'stage': 'download',
  'received': 4 * 1048576,
  'total': 16 * 1048576,
  'rate_bps': 2 * 1048576,
  'eta_seconds': 6,
  'streams': 2,
  'resumed': false,
};
const _success = <String, dynamic>{
  'op': 'download',
  'key': _key,
  'indexed': true,
  'count': 19,
  'outcome': 'installed',
  'saved': 'synthetic.zip',
};

class _ReferenceApi extends BootApi {
  _ReferenceApi(super.directory);
  final result = Completer<Map<String, dynamic>>();
  final polls = <Completer<Map>>[];
  int downloads = 0;
  @override
  Future<dynamic> getJson(String path) async {
    if (path == '/api/rruff/packs?op=download&key=$_key') {
      downloads++;
      return result.future;
    }
    if (path.startsWith('/api/rruff?')) {
      return <String, dynamic>{'packages': [], 'rows': [], 'count': 0};
    }
    return super.getJson(path);
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path == '/api/desktop/references' && body['action'] == 'rruff') {
      expect(body, {'action': 'rruff', 'op': 'quick', 'query': 'quartz'});
      return <String, dynamic>{
        'rows': [
          {'name': 'Quartz', 'id': 'R000001', 'type': 'Raman'}
        ],
        'more': false,
        'unindexed': 0,
      };
    }
    if (path == setupPath && body['action'] == 'status') {
      final reply = Completer<Map>();
      polls.add(reply);
      return reply.future;
    }
    return super.postJson(path, body);
  }
}

class _Wizard extends setup.WizardApi {
  Map state = {..._progress, 'key': 'demo', 'done': [], 'failed': []};
  bool disconnected = false;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path == setupPath && body['action'] == 'status') {
      if (disconnected) throw const SocketException('offline');
      return state;
    }
    return super.postJson(path, body);
  }
}

Future<void> _tap(WidgetTester t, Finder f) async {
  await t.ensureVisible(f);
  await t.pumpAndSettle();
  expect(f.hitTestable(), findsOneWidget);
  await t.tap(f);
  await t.pumpAndSettle();
}

Future<_ReferenceApi> _open(WidgetTester t) async {
  await t.binding.setSurfaceSize(const Size(1120, 820));
  addTearDown(() => t.binding.setSurfaceSize(null));
  final folder = Directory('build').createTempSync('rruff-progress523-');
  addTearDown(() => folder.deleteSync(recursive: true));
  final api = _ReferenceApi(folder.path);
  addTearDown(api.close);
  await t.pumpWidget(MaterialApp(
    theme: buildTheme(Tok.light, Brightness.light),
    home: HomePage(tok: Tok.light, onSetTheme: (_) {}, service: api),
  ));
  await t.pumpAndSettle();
  await _tap(t, find.byKey(const Key('area-references')));
  await t.enterText(find.byKey(const Key('directory-search')), '参考库检索');
  await t.pumpAndSettle();
  await _tap(t, find.byKey(const Key('cmd-library')));
  await t.enterText(find.widgetWithText(TextField, '数据包标识，可从清单点选'), _key);
  await t.pumpAndSettle();
  expect(McpLocalOnly.active, isFalse);
  expect(api.polls, isEmpty);
  return api;
}

Future<void> _start(WidgetTester t, _ReferenceApi api) async {
  await _tap(t, find.text('下载数据包'));
  expect(McpLocalOnly.active, isTrue);
  expect(api.downloads, 0);
  await _tap(t, find.text('确认获取'));
  expect(McpLocalOnly.active, isFalse);
  expect(api.downloads, 1);
  expect(find.byType(RruffDownloadWatch), findsOneWidget);
  await t.pump(const Duration(milliseconds: 500));
  expect(api.polls, hasLength(1));
}

Future<void> _tick(WidgetTester t) async {
  await t.pump(const Duration(milliseconds: 500));
  await t.pump();
}

void main() {
  testWidgets('short English lane, unknown size and resume stay legible',
      (t) async {
    Future<void> show(Map overrides) => t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SizedBox(
                width: 195,
                child: RruffProgress(
                    english: true, task: {..._progress, ...overrides})))));
    await show(
        {'streams': 1, 'resumed': true, 'rate_bps': 1536, 'eta_seconds': 84});
    expect(find.text('Resumed'), findsOneWidget);
    expect(find.text('1 stream'), findsOneWidget);
    expect(find.text('1.5 KiB/s'), findsOneWidget);
    expect(find.text('About 1 min 24 s left'), findsOneWidget);
    expect(t.takeException(), isNull);
    await show({'total': 0, 'streams': 1});
    expect(find.text('4.00 MiB'), findsOneWidget);
    expect(find.textContaining('left'), findsNothing);
    expect(
        t
            .widget<LinearProgressIndicator>(
                find.byType(LinearProgressIndicator))
            .value,
        isNull);
    await show({'rate_bps': 0, 'eta_seconds': null});
    expect(find.textContaining('/s'), findsNothing);
    expect(find.textContaining('left'), findsNothing);
    await show({'stage': 'verify'});
    expect(find.text('Verifying ZIP'), findsOneWidget);
    expect(find.textContaining('MiB'), findsNothing);
    expect(find.textContaining('stream'), findsNothing);
    await show({'state': 'finished'});
    expect(find.byType(LinearProgressIndicator), findsNothing);
  });

  testWidgets(
      'reference panel authorizes locally, ignores stale replies, and serializes reads',
      (t) async {
    final api = await _open(t);
    await _tap(t, find.text('下载数据包'));
    expect(McpLocalOnly.active, isTrue);
    await _tap(t, find.text('取消'));
    await _tick(t);
    expect(McpLocalOnly.active, isFalse);
    expect(api.polls, isEmpty);
    await _start(t, api);
    await t.pump(const Duration(seconds: 4));
    expect(api.polls, hasLength(1));
    expect(await readRruffTask(api), isNull);
    expect(api.polls, hasLength(1));
    for (final invalid in [
      {..._progress, 'key': 'other'},
      {..._progress, 'state': 'finished'},
    ]) {
      api.polls.last.complete(invalid);
      await t.pump();
      await _tick(t);
      expect(find.byType(RruffProgress), findsNothing);
    }
    api.polls.last.complete(_progress);
    await t.pump();
    await _tick(t);
    for (final label in [
      '25%',
      '4.00 / 16.00 MiB',
      '2.00 MiB/s',
      '剩余约 6 秒',
      '双路'
    ]) {
      expect(find.text(label), findsOneWidget);
    }
    api.polls.last.completeError(const SocketException('offline'));
    await t.pump();
    await _tick(t);
    expect(find.textContaining('正在重新连接'), findsOneWidget);
    expect(find.textContaining('MiB/s'), findsNothing);
    api.polls.last.complete({..._progress, 'resumed': true, 'streams': 1});
    await t.pump();
    await _tick(t);
    expect(find.text('断点续传'), findsOneWidget);
    final last = api.polls.length;
    api.result.complete(_success);
    await t.pumpAndSettle();
    expect(find.text('已下载并建索引 · 19 条'), findsWidgets);
    api.polls.last.complete(_progress);
    await _tick(t);
    expect(api.polls, hasLength(last));
    expect(find.byType(RruffProgress), findsNothing);
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'offline indexing does not masquerade as a transfer or premature success',
      (t) async {
    final api = await _open(t);
    await _start(t, api);
    api.polls.last
        .complete({..._progress, 'stage': 'index', 'action': 'repair_index'});
    await t.pump();
    await _tick(t);
    expect(find.text('建立索引'), findsOneWidget);
    expect(find.textContaining('MiB'), findsNothing);
    expect(find.textContaining('已下载并建索引'), findsNothing);
    api.result.complete({..._success, 'outcome': 'repaired'});
    await t.pumpAndSettle();
    expect(find.text('已离线补建索引 · 19 条'), findsWidgets);
    api.polls.last.complete(_progress);
    await _tick(t);
    expect(find.byType(RruffDownloadWatch), findsNothing);
  });

  testWidgets('connection failure offers local ZIP; a late poll cannot hide it',
      (t) async {
    final api = await _open(t);
    await _start(t, api);
    api.result.completeError(const SocketException('offline'));
    await t.pumpAndSettle();
    api.polls.single.complete(_progress);
    await _tick(t);
    expect(find.textContaining('点「导入 ZIP」使用本机文件'), findsWidgets);
    expect(find.byType(RruffDownloadWatch), findsNothing);
    expect(api.polls, hasLength(1));
  });

  testWidgets(
      'switching tools drops the observer without waiting for the download',
      (t) async {
    final api = await _open(t);
    await _start(t, api);
    await _tap(t, find.text('RRUFF 检索'));
    expect(find.byType(RruffDownloadWatch), findsNothing);
    api.polls.single.complete(_progress);
    api.result.complete(_success);
    await _tick(t);
    expect(find.textContaining('本机 1 条，点击预览'), findsWidgets);
    expect(find.text('R000001'), findsOneWidget);
    expect(find.textContaining('已下载并建索引'), findsNothing);
    expect(api.polls, hasLength(1));
  });

  testWidgets('disposing the reference panel stops pending and future updates',
      (t) async {
    final api = await _open(t);
    await _start(t, api);
    await t.pumpWidget(const SizedBox.shrink());
    api.polls.single.completeError(const SocketException('offline'));
    api.result.complete(_success);
    await _tick(t);
    expect(api.polls, hasLength(1));
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'wizard protects only the online confirmation and reuses the stage display',
      (t) async {
    final api = _Wizard();
    addTearDown(api.close);
    await setup.open(t, source: api);
    for (final label in ['下一步', '下一步', 'RRUFF 矿物参考库', '测试包']) {
      await setup.click(t, label);
      expect(McpLocalOnly.active, isFalse);
    }
    await setup.click(t, '下一步');
    expect(McpLocalOnly.active, isTrue);
    await setup.click(t, '上一步');
    expect(McpLocalOnly.active, isFalse);
    await setup.click(t, '下一步');
    expect(McpLocalOnly.active, isTrue);
    await t.tap(find.text('确认联网并安装'));
    await t.pump();
    await _tick(t);
    expect(McpLocalOnly.active, isFalse);
    expect(api.installed?['online'], isTrue);
    expect(find.text('2.00 MiB/s'), findsOneWidget);
    expect(find.text('剩余约 6 秒'), findsOneWidget);
    api.disconnected = true;
    await _tick(t);
    expect(find.textContaining('暂时无法获取进度'), findsOneWidget);
    expect(find.textContaining('MiB'), findsNothing);
    expect(find.textContaining('SocketException'), findsNothing);
    api.disconnected = false;
    api.state = {...api.state, 'stage': 'verify'};
    await t.tap(find.text('重新连接'));
    await _tick(t);
    expect(find.text('核对压缩包'), findsOneWidget);
    expect(find.textContaining('MiB'), findsNothing);
    api.state = {
      'state': 'finished',
      'done': ['demo'],
      'failed': [],
      'remaining': []
    };
    await _tick(t);
    await t.pumpAndSettle();
    expect(find.text('安装结果'), findsOneWidget);
    expect(find.byType(RruffProgress), findsNothing);
  });

  testWidgets('a local ZIP review is always available without a web guard',
      (t) async {
    final api = await setup.open(t);
    addTearDown(api.close);
    for (final label in ['下一步', '下一步', 'RRUFF 矿物参考库', '选择本机 ZIP', '下一步']) {
      await setup.click(t, label);
      expect(McpLocalOnly.active, isFalse);
    }
    expect(find.text('确认离线安装'), findsOneWidget);
  });
}
