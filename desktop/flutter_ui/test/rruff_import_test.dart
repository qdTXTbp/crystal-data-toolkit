import 'dart:io';

import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/main.dart' show HomePage;
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/mcp_link.dart' show McpLocalOnly;
import 'package:crystal_ui/ui/rruff_import.dart';
import 'package:crystal_ui/ui/rruff_progress.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'research_home_test.dart' show BootApi;

const _pack = 'powder_DIF';
const _source = 'F:/合成示例/测试 文件夹/DIF.zip';
const _ok = <String, dynamic>{
  'state': 'finished',
  'stage': 'index',
  'key': _pack,
  'done': [_pack],
  'failed': [],
  'remaining': [],
};

Map<String, dynamic> _running(String stage) => {
      'state': 'running',
      'stage': stage,
      'key': _pack,
      'remaining': [_pack],
      'done': [],
      'failed': [],
    };

class _Local extends BootApi {
  _Local(super.directory);
  String state = 'missing';
  bool busy = false, indexed = true, reject = false;
  List paths = [_source];
  final requests = <Map>[];
  final checks = <bool>[];
  int picks = 0, lists = 0, polls = 0;
  final unexpected = <String>[];
  final queue = <Object>[];
  final labels = <String>[];

  @override
  Future<dynamic> getJson(String path) async {
    if (path == '/api/pick?kind=rruff') {
      picks++;
      checks.add(McpLocalOnly.active);
      return {'paths': paths};
    }
    if (path == '/api/rruff/packs?op=list') {
      lists++;
      return {
        'op': 'list',
        'packages': [
          {'key': 'fair_oriented', 'downloaded': true, 'indexed': true},
          {'key': _pack, 'downloaded': true, 'indexed': indexed},
        ]
      };
    }
    if (path.startsWith('/api/rruff') || path.startsWith('/api/pick')) {
      unexpected.add(path);
      throw StateError(path);
    }
    return super.getJson(path);
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path != rruffSetupPath || body['action'] == 'preferences') {
      return super.postJson(path, body);
    }
    checks.add(McpLocalOnly.active);
    labels.add(body['action'] as String);
    switch (body['action']) {
      case 'catalog':
        return {
          'items': [
            {
              'key': 'fair_oriented',
              'network': true,
              'filename': 'fair_oriented.zip',
              'state': 'missing'
            },
            {
              'key': _pack,
              'network': true,
              'filename': 'DIF.zip',
              'state': state,
              'repairable': state == 'partial'
            },
          ],
          'task': {'state': busy ? 'running' : 'idle'},
        };
      case 'install':
        requests.add(body);
        if (reject) throw ApiError('duplicate', 409);
        return _running('copy');
      case 'status':
        polls++;
        final next = queue.isEmpty ? _ok : queue.removeAt(0);
        if (next is Exception) throw next;
        return next;
      default:
        unexpected.add(body['action']);
        throw StateError(body.toString());
    }
  }
}

Future<void> _tap(WidgetTester t, Finder f) async {
  expect(f, findsOneWidget);
  await t.ensureVisible(f);
  await t.pumpAndSettle();
  expect(f.hitTestable(), findsOneWidget);
  await t.tap(f);
  await t.pumpAndSettle();
}

Future<_Local> _open(WidgetTester t, {bool english = false}) async {
  await t.binding
      .setSurfaceSize(english ? const Size(520, 410) : const Size(1120, 820));
  addTearDown(() => t.binding.setSurfaceSize(null));
  final dir = Directory('build').createTempSync('rruff-import523-');
  final api = _Local(dir.path);
  addTearDown(() {
    api.close();
    dir.deleteSync(recursive: true);
    expect(api.unexpected, isEmpty);
    expect(api.checks, isNotEmpty);
    expect(api.checks, everyElement(isTrue));
  });
  await t.pumpWidget(MaterialApp(
    theme: buildTheme(Tok.light, Brightness.light),
    home: english
        ? Scaffold(
            body: Builder(
                builder: (c) => TextButton(
                    onPressed: () =>
                        importRruffZip(c, api, pack: _pack, english: true),
                    child: const Text('Import ZIP'))))
        : HomePage(tok: Tok.light, onSetTheme: (_) {}, service: api),
  ));
  await t.pumpAndSettle();
  if (!english) {
    await _tap(t, find.byKey(const Key('area-references')));
    await t.enterText(find.byKey(const Key('directory-search')), '参考库检索');
    await t.pumpAndSettle();
    await _tap(t, find.byKey(const Key('cmd-library')));
    await t.enterText(find.widgetWithText(TextField, '数据包标识，可从清单点选'), _pack);
    await t.pumpAndSettle();
  }
  expect(McpLocalOnly.active, isFalse);
  return api;
}

Future<void> _tick(WidgetTester t) async {
  await t.pump(const Duration(milliseconds: 460));
  await t.pump();
}

Future<void> _start(WidgetTester t) async {
  await _tap(t, find.text('导入 ZIP'));
  expect(find.text(_source), findsOneWidget);
  expect(find.textContaining('不覆盖已有数据'), findsOneWidget);
  expect(McpLocalOnly.active, isTrue);
  await t.tap(find.text('确认导入'));
  await t.pump();
  await t.pump();
}

void main() {
  testWidgets('面板导入官方 DIF.zip，确认后只安装指定包并复查索引', (t) async {
    final api = await _open(t);
    api.queue.addAll([_running('verify'), _running('index')]);
    await _start(t);
    expect(api.requests, [
      {
        'action': 'install',
        'keys': [_pack],
        'local': {_pack: _source},
        'confirm': true,
        'online': false
      },
    ]);
    expect(find.text('复制文件'), findsOneWidget);
    await _tick(t);
    expect(find.text('核对压缩包'), findsOneWidget);
    await _tick(t);
    expect(find.text('建立索引'), findsOneWidget);
    expect(find.textContaining('MiB/s'), findsNothing);
    expect(api.lists, 0);
    await _tick(t);
    await t.pumpAndSettle();
    expect(api.lists, 1);
    expect(find.text('已离线导入并建索引 · $_pack'), findsWidgets);
    expect(find.text('fair_oriented'), findsOneWidget);
    expect(McpLocalOnly.active, isFalse);
    expect(api.labels, ['catalog', 'install', 'status', 'status', 'status']);
  });

  testWidgets('取消系统选择或取消确认无任何安装，关闭时恢复保护', (t) async {
    final api = await _open(t);
    api.paths = [];
    await _tap(t, find.text('导入 ZIP'));
    expect(find.text('确认导入'), findsNothing);
    expect(McpLocalOnly.active, isFalse);
    api.paths = [_source];
    await _tap(t, find.text('导入 ZIP'));
    expect(McpLocalOnly.active, isTrue);
    await _tap(t, find.text('取消'));
    expect(McpLocalOnly.active, isFalse);
    expect(api.labels, ['catalog', 'catalog']);
    expect(api.picks, 2);
    expect(api.requests, isEmpty);
  });

  testWidgets('文件校对须使用清单原名，拒绝错误包、多选、远程和相对路径，可重新选择', (t) async {
    final api = await _open(t);
    for (final files in [
      ['F:/合成示例/$_pack.zip'],
      ['F:/合成示例/fair_oriented.zip'],
      [_source, _source],
      ['//host/share/DIF.zip'],
      ['file:///C:/data/DIF.zip'],
      ['DIF.zip'],
      ['F:/../DIF.zip'],
    ]) {
      api.paths = files;
      await _tap(t, find.text(api.picks == 0 ? '导入 ZIP' : '重新选择'));
      expect(find.textContaining('保留官方原名的本机文件 · DIF.zip'), findsOneWidget);
      expect(find.text('确认导入'), findsNothing);
    }
    api.paths = [_source];
    await _tap(t, find.text('重新选择'));
    expect(find.text('确认导入'), findsOneWidget);
    await _tap(t, find.text('取消'));
    expect(api.requests, isEmpty);
  });

  testWidgets('已有包或索引、其他安装任务与无效标识均止于清单检查', (t) async {
    final api = await _open(t);
    api.busy = true;
    await _tap(t, find.text('导入 ZIP'));
    expect(find.textContaining('已有安装任务'), findsOneWidget);
    await _tap(t, find.text('关闭'));
    api.busy = false;
    for (final state in ['ready', 'partial']) {
      api.state = state;
      await _tap(t, find.text('导入 ZIP'));
      expect(find.textContaining('不能覆盖'), findsOneWidget);
      if (state == 'partial')
        expect(find.textContaining('可离线补建索引'), findsOneWidget);
      await _tap(t, find.text('关闭'));
    }
    await t.enterText(
        find.widgetWithText(TextField, '数据包标识，可从清单点选'), 'not_a_pack');
    await _tap(t, find.text('导入 ZIP'));
    expect(find.textContaining('选择有效的 RRUFF 标识'), findsOneWidget);
    await _tap(t, find.text('关闭'));
    expect(api.picks, 0);
    expect(api.requests, isEmpty);
  });

  testWidgets('校验失败或清单缺索引都不能显示导入成功', (t) async {
    final api = await _open(t);
    api.queue.add({
      ..._ok,
      'done': [],
      'failed': [
        {'key': _pack, 'stage': 'verify'}
      ]
    });
    await _start(t);
    await _tick(t);
    expect(find.textContaining('导入失败'), findsOneWidget);
    expect(api.lists, 0);
    await _tap(t, find.text('关闭'));
    api.indexed = false;
    await _start(t);
    await _tick(t);
    expect(find.textContaining('未确认本机 ZIP 和索引'), findsOneWidget);
    await _tap(t, find.text('关闭'));
    expect(find.textContaining('已离线导入并建索引'), findsNothing);
    expect(api.lists, 1);
  });

  testWidgets('清单检查后出现重名时，不重复尝试也不切到联网下载', (t) async {
    final api = await _open(t);
    api.reject = true;
    await _start(t);
    expect(find.textContaining('未确认导入'), findsOneWidget);
    await _tap(t, find.text('关闭'));
    expect(api.requests, hasLength(1));
    expect(api.polls, 0);
    expect(api.lists, 0);
  });

  testWidgets('进度可单独重连；其他任务不能误认成功，关闭不会取消全局任务', (t) async {
    final api = await _open(t);
    api.queue.addAll([
      const SocketException('offline'),
      {..._ok, 'key': 'fair_oriented'}
    ]);
    await _start(t);
    await _tick(t);
    expect(find.text('重新连接'), findsOneWidget);
    await _tap(t, find.text('重新连接'));
    expect(find.textContaining('无法核对当前安装任务'), findsOneWidget);
    expect(api.requests, hasLength(1));
    expect(api.lists, 0);
    await _tap(t, find.text('关闭'));
    await _start(t);
    await t.tap(find.text('关闭进度'));
    await t.pumpAndSettle();
    await _tick(t);
    expect(api.polls, 2);
    expect(api.labels, isNot(contains('cancel')));
    expect(McpLocalOnly.active, isFalse);
  });

  testWidgets(
      'short English review identifies the local file and permits cancellation',
      (t) async {
    final api = await _open(t, english: true);
    await _tap(t, find.text('Import ZIP'));
    expect(find.textContaining('Copy, verify and index this ZIP only'),
        findsOneWidget);
    expect(find.text('Confirm import').hitTestable(), findsOneWidget);
    await _tap(t, find.text('Cancel'));
    expect(api.requests, isEmpty);
    expect(t.takeException(), isNull);
    expect(McpLocalOnly.active, isFalse);
  });
}
