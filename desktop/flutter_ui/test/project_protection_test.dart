import 'dart:io';
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/project_protection.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

const counts = {
  'projects': 2,
  'assets': 4,
  'results': 5,
  'outputs': 1,
  'drafts': 1,
  'presets': 0
};

class ProtectionApi extends Api {
  ProtectionApi() : super('http://localhost');
  final calls = <Map>[];
  bool automatic = true;
  bool saved = false;
  bool vaultError = false;
  bool badSummary = false;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    expect(path, protectionPath);
    calls.add(body);
    final point = {
      'created': '2026-12-17T10:00:00Z',
      'id': 'demo',
      if (!badSummary) 'counts': counts,
      'summary_unreadable': badSummary,
      'automatic': false,
      'added': 125,
      'shared': 2048,
      'unavailable': 0
    };
    switch (body['action']) {
      case 'catalog':
        return {
          'points': [if (saved && !vaultError) point],
          'vault_unreadable': vaultError,
          'live_unreadable': false,
          'unreadable': vaultError,
          'retention': 12,
          'automatic': automatic,
          'drafts': 1,
          'recent': {'name': '合成', 'id': 'A', 'draft': 'T'},
          'compressed': 394,
          'example': 'practice.crystalproject',
          'folder': 'local'
        };
      case 'automatic':
        automatic = body['enabled'];
        return {};
      case 'preview':
        return {
          'projects': [
            {'id': 'A', 'name': 'a'},
            {'id': 'B', 'name': 'b'}
          ],
          'files': [
            {'filename': 'sample.zip', 'status': 'missing'}
          ],
          'review': 'hash',
          'counts': counts,
          'unavailable': 1
        };
      case 'export':
        return {'path': 'example.crystalproject'};
      case 'snapshot':
        saved = true;
        return point;
      case 'verify':
        return {
          'id': body['id'],
          'verified': true,
          'counts': counts,
          'unavailable': 1
        };
      case 'import':
      case 'recover':
        return {'path': 'new directory', 'unavailable': 0};
      default:
        throw StateError('unexpected action');
    }
  }
}

Future<void> tap(WidgetTester t, Finder target) async {
  await t.ensureVisible(target);
  await t.pumpAndSettle();
  await t.tap(target);
  await t.pumpAndSettle();
}

Future<void> show(WidgetTester t, ProtectionApi api,
    {bool recovery = false}) async {
  await t.binding.setSurfaceSize(const Size(980, 840));
  addTearDown(() => t.binding.setSurfaceSize(null));
  await t.pumpWidget(MaterialApp(
      theme: buildTheme(Tok.light, Brightness.light),
      home: Scaffold(
          body: Builder(
              builder: (ctx) => TextButton(
                  onPressed: () async {
                    final item = await showDialog<Map>(
                        context: ctx,
                        builder: (_) => ProjectProtection(
                            api: api,
                            project: recovery ? null : 'A',
                            interrupted: recovery));
                    if (item != null)
                      expect(item, {'id': 'A', 'draft': 'T', 'name': '合成'});
                  },
                  child: const Text('open'))))));
  await tap(t, find.text('open'));
}

void main() {
  test('unclean marker is retained until a normal exit', () {
    final dir = Directory('build').createTempSync('protection-');
    final session = RecoverySession();
    addTearDown(() {
      session.close();
      dir.deleteSync(recursive: true);
    });
    expect(session.begin(dir.path, tick: () async {}), isFalse);
    session.close(clean: false);
    expect(session.begin(dir.path, tick: () async {}), isTrue);
    session.close();
    expect(session.begin(dir.path, tick: () async {}), isFalse);
  });
  testWidgets('resume saved draft without restoring a snapshot', (t) async {
    final api = ProtectionApi();
    await show(t, api, recovery: true);
    expect(find.text('上次工作台未正常关闭'), findsOneWidget);
    await tap(t, find.text('继续编辑草稿 · 合成'));
    expect(api.calls.single['action'], 'catalog');
    expect(find.byType(ProjectProtection), findsNothing);
  });
  testWidgets('trial restore checks damaged summary without switching library',
      (t) async {
    final api = ProtectionApi()
      ..saved = true
      ..badSummary = true;
    await show(t, api);
    expect(find.textContaining('摘要无法读取'), findsOneWidget);
    await tap(t, find.text('试恢复校验'));
    expect(api.calls.last, {'action': 'verify', 'id': 'demo'});
    expect(find.textContaining('试恢复通过'), findsOneWidget);
    expect(find.textContaining('1 个导出文件仅保留历史记录'), findsOneWidget);
    expect(api.calls.where((v) => v['action'] == 'recover'), isEmpty);
    expect(find.text('恢复至新目录'), findsOneWidget);
  });
  testWidgets('unavailable vault still allows an independent project import',
      (t) async {
    final api = ProtectionApi()..vaultError = true;
    await show(t, api, recovery: true);
    expect(find.textContaining('无法读取增量备份库'), findsOneWidget);
    expect(find.text('自动增量快照'), findsNothing);
    expect(find.text('立即备份全库'), findsNothing);
    expect(find.text('导入项目包为副本'), findsOneWidget);
    await tap(t, find.text('打开合成示例为副本'));
    expect(api.calls.last,
        {'action': 'import', 'path': 'practice.crystalproject'});
    expect(find.text('已创建独立恢复副本'), findsOneWidget);
    await tap(t, find.text('知道了'));
    api.vaultError = false;
    await tap(t, find.text('刷新'));
    expect(find.text('立即备份全库'), findsOneWidget);
  });
  testWidgets('review connected projects and missing files before export',
      (t) async {
    final api = ProtectionApi();
    await show(t, api);
    await tap(t, find.text('预览项目范围'));
    expect(find.textContaining('sample.zip'), findsOneWidget);
    expect(find.textContaining('b · B'), findsOneWidget);
    await tap(t, find.text('取消'));
    expect(api.calls.where((c) => c['action'] == 'export'), isEmpty);
    await tap(t, find.text('预览项目范围'));
    await tap(t, find.text('确认排除并导出'));
    expect(api.calls.last, {
      'action': 'export',
      'project': 'A',
      'review': 'hash',
      'confirmed': true,
      'allow_missing': true
    });
    expect(find.textContaining('example.crystalproject'), findsOneWidget);
    await tap(t, find.text('从刚导出的包恢复'));
    expect(
        api.calls.last, {'action': 'import', 'path': 'example.crystalproject'});
    expect(find.textContaining('new directory'), findsWidgets);
    await tap(t, find.text('知道了'));
  });
  testWidgets('example only opens an independent copy', (t) async {
    final api = ProtectionApi();
    await show(t, api);
    await tap(t, find.text('打开合成示例为副本'));
    expect(api.calls.last,
        {'action': 'import', 'path': 'practice.crystalproject'});
    expect(find.textContaining('当前样品库未切换'), findsOneWidget);
    await tap(t, find.text('知道了'));
  });
  testWidgets('manual snapshot and independent restore', (t) async {
    final api = ProtectionApi();
    await show(t, api);
    await tap(t, find.byType(Switch));
    expect(api.automatic, isFalse);
    await tap(t, find.text('立即备份全库'));
    await tap(t, find.text('恢复至新目录'));
    expect(api.calls.last, {'action': 'recover', 'id': 'demo'});
    expect(find.textContaining('new directory'), findsWidgets);
    await tap(t, find.text('知道了'));
    expect(api.calls.where((v) => v['action'] == 'switch'), isEmpty);
  });
}
