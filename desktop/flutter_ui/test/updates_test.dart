import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/updates.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class ReleaseApi extends Api {
  ReleaseApi() : super('http://localhost');
  List<Map> calls = [];
  String state = 'idle';
  bool auto = false;
  bool newer = true;
  bool offline = false;
  bool lostReply = false;
  bool cancelPending = false;
  bool replaced = false;
  bool rechecked = false;
  int brokenPolls = 0;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    expect(path, '/api/desktop/updates');
    calls.add(body);
    if (body['action'] == 'configure') auto = body['auto'];
    if (body['action'] == 'verify' || body['action'] == 'folder') {
      if (replaced) {
        state = 'failed';
        throw ApiError('下载文件 SHA-256 复核失败，请勿使用。', 400);
      }
      rechecked = true;
    }
    if (body['action'] == 'download') state = 'downloading';
    if (body['action'] == 'download' && lostReply) {
      throw StateError('connection lost');
    }
    if (body['action'] == 'status' && brokenPolls > 0) {
      brokenPolls--;
      throw StateError('connection lost');
    }
    if (body['action'] == 'cancel' && !cancelPending) state = 'cancelled';
    return {
      'current': '4.1.0',
      'error': offline ? '无法连接 GitHub' : null,
      'available': newer && !offline,
      'auto': auto,
      'release': calls.length == 1 || offline
          ? null
          : {
              'tag': newer ? 'v5.0' : 'v4.1',
              'packages': {
                'setup': {'size': 1024},
                'portable': {'size': 2048}
              }
            },
      'task': {
        'state': state,
        if (rechecked) 'rechecked': 1797515000,
        'cancelling': cancelPending && calls.last['action'] == 'cancel',
        'received': 300,
        'total': 2048,
        'tag': 'v5.0',
        'path': 'verified.zip',
        'sha256': 'digest'
      }
    };
  }
}

void main() {
  testWidgets('manual check, opt-in, choose mirror, cancel and re-download',
      (tester) async {
    await tester.binding.setSurfaceSize(const Size(1120, 900));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    final api = ReleaseApi();
    await tester
        .pumpWidget(MaterialApp(home: Scaffold(body: UpdateDialog(api: api))));
    await tester.pumpAndSettle();
    expect(find.text('发现新版本 v5.0'), findsOneWidget);
    expect(api.calls.map((m) => m['action']), ['status', 'check']);
    await tester.tap(find.byType(Switch));
    await tester.pumpAndSettle();
    expect(api.auto, true);
    await tester.tap(find.text('自动 · GitHub 连接失败后改用 CNB'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('下载源 · CNB Releases').last);
    await tester.pumpAndSettle();
    await tester.tap(find.text('下载').last);
    await tester.pump();
    await tester.pump();
    expect(api.calls.last, {
      'action': 'download',
      'source': 'cnb',
      'kind': 'portable',
      'tag': 'v5.0'
    });
    await tester.tap(find.text('取消下载'));
    await tester.pumpAndSettle();
    expect(find.text('已取消下载。'), findsOneWidget);
    await tester.tap(find.text('下载').last);
    await tester.pump();
    api.state = 'downloaded';
    await tester.pump(const Duration(milliseconds: 600));
    await tester.pumpAndSettle();
    expect(find.text('打开下载目录'), findsOneWidget);
  });
  testWidgets('lost download reply recovers without replaying the command',
      (tester) async {
    await tester.binding.setSurfaceSize(const Size(1120, 900));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    final api = ReleaseApi()..lostReply = true;
    await tester
        .pumpWidget(MaterialApp(home: Scaffold(body: UpdateDialog(api: api))));
    await tester.pumpAndSettle();
    await tester.tap(find.text('下载').last);
    await tester.pumpAndSettle();
    expect(find.textContaining('正在重新连接'), findsOneWidget);
    expect(find.text('下载'), findsNothing);
    api.state = 'downloaded';
    await tester.pump(const Duration(seconds: 1));
    await tester.pumpAndSettle();
    expect(find.text('打开下载目录'), findsOneWidget);
    expect(api.calls.map((m) => m['action']),
        ['status', 'check', 'download', 'status']);
  });

  testWidgets('poll recovery is bounded and status refresh can cancel',
      (tester) async {
    await tester.binding.setSurfaceSize(const Size(1120, 900));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    final api = ReleaseApi();
    await tester
        .pumpWidget(MaterialApp(home: Scaffold(body: UpdateDialog(api: api))));
    await tester.pumpAndSettle();
    await tester.tap(find.text('下载').last);
    await tester.pump();
    api.brokenPolls = 4;
    for (final delay in [500, 1000, 2000, 3000, 5000]) {
      await tester.pump(Duration(milliseconds: delay));
      await tester.pump();
    }
    expect(api.calls.length, 7);
    expect(find.textContaining('请刷新状态'), findsOneWidget);
    await tester.tap(find.text('刷新状态'));
    await tester.pump();
    await tester.pump();
    expect(find.text('刷新状态'), findsNothing);
    api.cancelPending = true;
    await tester.tap(find.text('取消下载'));
    await tester.pump();
    await tester.pump();
    expect(find.textContaining('正在取消并清理'), findsOneWidget);
    api.state = 'cancelled';
    await tester.pump(const Duration(milliseconds: 500));
    await tester.pumpAndSettle();
    expect(find.text('已取消下载。'), findsOneWidget);
    expect(api.calls.where((c) => c['action'] == 'download'), hasLength(1));
  });

  testWidgets('offline recheck removes a stale badge and allows retry',
      (tester) async {
    final api = ReleaseApi();
    String? badge;
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: UpdateDialog(api: api, onVersion: (tag) => badge = tag))));
    await tester.pumpAndSettle();
    expect(badge, 'v5.0');
    api.offline = true;
    await tester.tap(find.text('检查更新'));
    await tester.pumpAndSettle();
    expect(badge, isNull);
    expect(find.text('下载'), findsNothing);
    expect(find.textContaining('无法连接'), findsOneWidget);
    api.offline = false;
    await tester.tap(find.text('检查更新'));
    await tester.pumpAndSettle();
    expect(badge, 'v5.0');
  });

  testWidgets('local recheck and stale download rejection', (tester) async {
    final api = ReleaseApi()..state = 'downloaded';
    await tester
        .pumpWidget(MaterialApp(home: Scaffold(body: UpdateDialog(api: api))));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('重新校验文件'));
    await tester.tap(find.text('重新校验文件'));
    await tester.pumpAndSettle();
    expect(find.textContaining('本地复核通过'), findsOneWidget);
    api.replaced = true;
    await tester.ensureVisible(find.text('打开下载目录'));
    await tester.tap(find.text('打开下载目录'));
    await tester.pumpAndSettle();
    expect(find.textContaining('复核失败'), findsOneWidget);
    expect(find.textContaining('本地复核通过'), findsNothing);
    expect(find.text('打开下载目录'), findsNothing);
    expect(api.calls.map((c) => c['action']),
        ['status', 'verify', 'folder', 'status']);
  });
  testWidgets('same version never offers a package', (tester) async {
    final api = ReleaseApi()..newer = false;
    await tester
        .pumpWidget(MaterialApp(home: Scaffold(body: UpdateDialog(api: api))));
    await tester.pumpAndSettle();
    expect(find.textContaining('无需更新'), findsOneWidget);
    expect(find.text('下载'), findsNothing);
  });
}
