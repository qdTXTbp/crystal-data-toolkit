import 'dart:io';

import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/main.dart' show HomePage;
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/data_recovery.dart';
import 'package:crystal_ui/ui/projects.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'research_home_test.dart' show BootApi;

const source = r'E:\研究数据\样品与原件';
const target = r'G:\迁移副本';
const issue = <String, dynamic>{
  'path': source,
  'override': false,
  'can_change': true,
  'available': false,
  'reason': '原数据盘未连接',
  'code': 'missing',
};

class _DriveApi extends BootApi {
  _DriveApi(super.directory);
  Map<String, dynamic>? problem = issue;
  bool cancel = false, deny = false, offline = false;
  final writes = <Map>[];

  @override
  Future<dynamic> getJson(String path) async {
    if (path == '/api/desktop/data') {
      calls.add(path);
      return problem ?? <String, dynamic>{'path': source, 'available': true};
    }
    if (path == '/api/pick?kind=dir') {
      calls.add(path);
      return {
        'paths': [if (!cancel) target]
      };
    }
    if (path == '/api/state') {
      calls.add(path);
      if (offline) throw ApiError('无法连接本机服务');
      return <String, dynamic>{
        'files': [],
        'theme': 'light',
        if (problem != null) 'data_issue': problem,
      };
    }
    return super.getJson(path);
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path == '/api/desktop/data') {
      calls.add(path);
      writes.add(body);
      if (deny) throw ApiError('缺少写入权限', 400);
      problem = null;
      return {'available': true, 'path': target};
    }
    return super.postJson(path, body);
  }
}

Future<void> _press(WidgetTester t, String label) async {
  final text = find.text(label);
  await t.ensureVisible(text);
  await t.pumpAndSettle();
  await t.tap(text);
  await t.pumpAndSettle();
}

Future<_DriveApi> _start(WidgetTester t, {bool working = false}) async {
  await t.binding.setSurfaceSize(const Size(1366, 768));
  addTearDown(() => t.binding.setSurfaceSize(null));
  final temp = Directory('build').createTempSync('data-recovery-');
  addTearDown(() => temp.deleteSync(recursive: true));
  final api = _DriveApi(temp.path);
  if (working) api.problem = null;
  await t.pumpWidget(MaterialApp(
      theme: buildTheme(Tok.light, Brightness.light),
      home: HomePage(tok: Tok.light, onSetTheme: (_) {}, service: api)));
  await t.pumpAndSettle();
  return api;
}

void main() {
  testWidgets('断盘启动不进入项目、引导或保护，反复重连只启动一次', (t) async {
    final api = await _start(t);
    expect(find.text(source), findsOneWidget);
    expect(find.text('原数据盘未连接'), findsOneWidget);
    expect(find.text('关闭'), findsNothing);
    await t.sendKeyEvent(LogicalKeyboardKey.escape);
    await _press(t, '重试');
    expect(find.textContaining('仍不可用'), findsOneWidget);
    expect(find.byType(ProjectsDialog), findsNothing);
    expect(api.calls, ['/api/state', '/api/state']);
    api.problem = null;
    await _press(t, '重试');
    expect(find.byType(DataRecovery), findsNothing);
    expect(find.byType(ProjectsDialog), findsOneWidget);
    expect(api.calls.where((p) => p.endsWith('/setup')), hasLength(1));
    expect(api.calls.where((p) => p.endsWith('/protection')), hasLength(1));
    expect(api.calls.where((p) => p == '/api/state'), hasLength(3));
    expect(api.writes, isEmpty);
    await t.pumpWidget(const SizedBox.shrink());
    await t.pumpAndSettle();
  });

  testWidgets('取消不改目录，拒绝写入可重试；切换后需成功读取状态且不重复提交', (t) async {
    final api = await _start(t);
    api.cancel = true;
    await _press(t, '选择已有数据目录');
    expect(find.text('确认切换'), findsNothing);
    api.cancel = false;
    await _press(t, '选择已有数据目录');
    expect(find.text(target), findsOneWidget);
    expect(find.textContaining('不会搬移或删除'), findsOneWidget);
    await _press(t, '取消');
    expect(api.writes, isEmpty);
    await _press(t, '选择已有数据目录');
    api.deny = true;
    await _press(t, '确认切换');
    expect(find.textContaining('缺少写入权限'), findsOneWidget);
    api.deny = false;
    api.offline = true;
    await _press(t, '确认切换');
    expect(find.textContaining('无法连接本机服务'), findsOneWidget);
    expect(find.text('确认切换'), findsNothing);
    expect(find.text('选择已有数据目录'), findsNothing);
    expect(find.text(target), findsOneWidget);
    expect(find.byType(ProjectsDialog), findsNothing);
    api.offline = false;
    await _press(t, '重试');
    expect(api.writes, [
      {'path': target},
      {'path': target}
    ]);
    expect(find.byType(ProjectsDialog), findsOneWidget);
    await t.pumpWidget(const SizedBox.shrink());
    await t.pumpAndSettle();
  });

  testWidgets('运行中断盘可切换，更新工作台和保护会话', (t) async {
    final api = await _start(t, working: true);
    final old = t.state<ProjectsState>(find.byType(ProjectsDialog));
    api.problem = issue;
    await t.tap(find.byTooltip('工具与设置'));
    await t.pumpAndSettle();
    await _press(t, '数据目录');
    await _press(t, '选择已有数据目录');
    await _press(t, '确认切换');
    expect(api.writes, [
      {'path': target}
    ]);
    expect(api.calls.where((p) => p.endsWith('/protection')), hasLength(2));
    expect(
        t.state<ProjectsState>(find.byType(ProjectsDialog)), isNot(same(old)));
    await t.pumpWidget(const SizedBox.shrink());
    await t.pumpAndSettle();
  });

  testWidgets('深色窄屏可滚动、切换语言，环境指定、禁改和未授权均只允许重试', (t) async {
    await t.binding.setSurfaceSize(const Size(310, 238));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = _DriveApi('unused');
    addTearDown(api.close);
    for (final details in [
      {...issue, 'override': true},
      {...issue, 'can_change': false, 'code': 'settings'},
      {...issue}..remove('can_change'),
    ]) {
      await t.pumpWidget(MaterialApp(
          theme: buildTheme(Tok.dark, Brightness.dark),
          home: Scaffold(
              body: DataRecovery(
                  key: UniqueKey(),
                  api: api,
                  directory: details,
                  onReady: (_) => fail('unexpected recovery')))));
      await t.pumpAndSettle();
      expect(find.text('选择已有数据目录'), findsNothing);
      await _press(t, 'English');
      expect(find.text('Data folder unavailable'), findsOneWidget);
      if (details['override'] == true) {
        expect(find.textContaining('CRYSTAL_DATA_ROOT'), findsOneWidget);
      }
      api.problem = details;
      await _press(t, 'Retry');
      expect(find.text('Select existing folder'), findsNothing);
      expect(t.takeException(), isNull);
    }
  });
}
