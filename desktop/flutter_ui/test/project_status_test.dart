import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/project_status.dart';
import 'package:crystal_ui/ui/projects.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'sample_browser_test.dart' show SampleApi;

class _Library extends SampleApi {
  bool failNext = false;

  @override
  Future<dynamic> getJson(String path) async {
    if (path.endsWith('/projects') && failNext) {
      failNext = false;
      throw ApiError('目录暂时不可用');
    }
    final value = await super.getJson(path);
    if (path.contains('/project?id=')) {
      value['assets'][0]['metadata']['quality'] = {
        'points': 420,
        'corrections': [1, 3],
      };
    }
    return value;
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async =>
      source(body['asset'] ?? 'a');
}

void main() {
  test('工作台会话内按项目隔离最近 30 条消息，包括未选项目状态', () {
    final log = ProjectMessages();
    log.add(null, '启动');
    log.add('b', '样品乙');
    for (var i = 0; i < 32; i++) {
      log.add('a', '导出 $i');
    }
    log.add('a', '');
    expect(log.recent('a'), hasLength(30));
    expect(log.recent('a').first.text, '导出 31');
    expect(log.recent('a').last.text, '导出 2');
    expect(log.recent('b').single.text, '样品乙');
    expect(log.recent(null).single.text, '启动');
    expect(ProjectMessages().recent('a'), isEmpty);
  });

  testWidgets('默认工作台常驻质检和消息，刷新后仍可回看上次失败', (t) async {
    await t.binding.setSurfaceSize(const Size(1366, 768));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = _Library();
    addTearDown(api.close);
    final home = GlobalKey<ProjectsState>();
    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
        home: Scaffold(
            body: ProjectsDialog(
          key: home,
          api: api,
          onOpenTool: (_) async {},
        ))));
    await t.pumpAndSettle();
    final status = find.byKey(const Key('project-status'));
    expect(status.hitTestable(), findsOneWidget);
    expect(find.textContaining('质检 · 420 点 · 缺值处理 2 处'), findsOneWidget);
    api.failNext = true;
    await home.currentState!.reloadLibrary();
    await t.pumpAndSettle();
    expect(find.textContaining('目录暂时不可用'), findsOneWidget);
    await home.currentState!.reloadLibrary();
    await t.pumpAndSettle();
    expect(find.textContaining('目录暂时不可用'), findsNothing);
    await t.tap(status);
    await t.pumpAndSettle();
    expect(find.text('最近消息'), findsOneWidget);
    expect(find.text('目录暂时不可用'), findsOneWidget);
    expect(t.takeException(), isNull);
  });

  testWidgets('英文深色 200% 窄屏可查看完整消息及质检', (t) async {
    t.view.devicePixelRatio = 2;
    t.view.physicalSize = const Size(620, 480);
    addTearDown(t.view.resetPhysicalSize);
    addTearDown(t.view.resetDevicePixelRatio);
    final messages = ProjectMessages()..add('x', 'A long project message');
    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.dark, Brightness.dark),
        home: Scaffold(
            body: Align(
                alignment: Alignment.bottomCenter,
                child: ProjectStatus(
                  busy: false,
                  english: true,
                  project: 'Alpha',
                  files: 1,
                  results: 0,
                  quality: const {'points': 420, 'corrections': []},
                  messages: messages.recent('x'),
                  notice: 'A long project message',
                )))));
    await t.tap(find.byKey(const Key('project-status')));
    await t.pumpAndSettle();
    expect(find.text('Recent messages'), findsOneWidget);
    expect(find.textContaining('420 points'), findsOneWidget);
    expect(find.text('A long project message'), findsOneWidget);
    expect(t.takeException(), isNull);
  });
}
