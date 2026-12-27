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

class PublishedReleaseApi extends ReleaseApi {
  static const tag = 'v5.2.2';
  static const installer = 'CrystalDataToolkit-$tag-windows-setup.exe';
  static const portable = 'CrystalDataToolkit-$tag-windows-portable.zip';
  static final installerHash = 'a1' * 32;
  static final portableHash = 'b2' * 32;
  bool verifying = false;
  bool hasPackages = true;
  String? kind;
  String? source;
  String? packageError;

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (body['action'] == 'download') {
      kind = body['kind'];
      source = body['source'];
    }
    final response = await super.postJson(path, body) as Map;
    final setup = kind == 'setup';
    final packages = {
      'setup': {'name': installer, 'size': 10485760, 'sha256': installerHash},
      'portable': {'name': portable, 'size': 13107200, 'sha256': portableHash},
    };
    return {
      ...response,
      'current': '5.2.1',
      'last': 1797515000,
      if (response['release'] != null)
        'release': {
          'tag': tag,
          'packages': hasPackages ? packages : {},
        },
      'task': {
        ...response['task'],
        'tag': tag,
        'source': source,
        'kind': kind,
        'total': setup ? 10485760 : 13107200,
        'path': setup ? installer : portable,
        'sha256': setup ? installerHash : portableHash,
        'verifying': verifying,
        if (packageError != null) 'error': packageError,
      },
    };
  }
}

Future<void> showRelease(
  WidgetTester tester,
  PublishedReleaseApi api, {
  bool english = true,
  Size size = const Size(1120, 900),
  double scale = 1,
}) async {
  await tester.binding.setSurfaceSize(size);
  addTearDown(() => tester.binding.setSurfaceSize(null));
  await tester.pumpWidget(MaterialApp(
    home: MediaQuery(
      data: MediaQueryData(size: size, textScaler: TextScaler.linear(scale)),
      child: Scaffold(body: UpdateDialog(api: api, english: english)),
    ),
  ));
  await tester.pumpAndSettle();
}

Future<void> tapVisible(WidgetTester tester, Finder target) async {
  await tester.ensureVisible(target);
  await tester.pumpAndSettle();
  expect(target.hitTestable(), findsOneWidget);
  await tester.tap(target);
  await tester.pumpAndSettle();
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

  testWidgets(
      'English release details and explicit downloads through the selected source',
      (tester) async {
    final api = PublishedReleaseApi();
    await showRelease(tester, api);
    expect(find.text('Software updates'), findsOneWidget);
    expect(find.text('New version v5.2.2'), findsOneWidget);
    expect(find.textContaining('Last successful check'), findsOneWidget);
    expect(find.text(PublishedReleaseApi.installer), findsOneWidget);
    expect(find.text(PublishedReleaseApi.portable), findsOneWidget);
    expect(find.text('EXE · 10.0 MiB'), findsOneWidget);
    expect(find.text('ZIP · 12.5 MiB'), findsOneWidget);
    expect(find.textContaining('SHA-256'), findsWidgets);
    expect(api.calls.map((entry) => entry['action']), ['status', 'check']);
    await tapVisible(tester, find.byType(Switch));
    expect(api.calls.last, {'action': 'configure', 'auto': true});
    await tapVisible(tester, find.text('Auto · CNB if GitHub fails'));
    await tester.tap(find.text('Source · CNB Releases').last);
    await tester.pumpAndSettle();
    expect(api.calls.where((call) => call['action'] == 'download'), isEmpty);
    await tapVisible(tester, find.bySemanticsLabel('Download installer'));
    expect(api.calls.last, {
      'action': 'download',
      'source': 'cnb',
      'kind': 'setup',
      'tag': PublishedReleaseApi.tag,
    });
    expect(find.textContaining('Downloading from CNB'), findsOneWidget);
    expect(find.text(PublishedReleaseApi.installer), findsOneWidget);
    expect(find.text(PublishedReleaseApi.portable), findsNothing);
    await tapVisible(tester, find.text('Cancel download'));
    expect(find.text('Download cancelled.'), findsOneWidget);
    await tapVisible(tester, find.bySemanticsLabel('Download portable ZIP'));
    expect(api.kind, 'portable');
    api.verifying = true;
    await tester.pump(const Duration(milliseconds: 500));
    await tester.pumpAndSettle();
    expect(find.textContaining('Checking the downloaded file size and SHA-256'),
        findsOneWidget);
    api.state = 'downloaded';
    api.verifying = false;
    await tester.pump(const Duration(milliseconds: 500));
    await tester.pumpAndSettle();
    expect(
        find.textContaining('File size and SHA-256 verified'), findsOneWidget);
    expect(
        find.textContaining(PublishedReleaseApi.portableHash), findsOneWidget);
    expect(find.bySemanticsLabel('Download portable ZIP'), findsNothing);
    await tapVisible(tester, find.text('Verify again'));
    expect(find.textContaining('Local verification passed'), findsOneWidget);
    api.replaced = true;
    await tapVisible(tester, find.text('Open download folder'));
    expect(find.textContaining('SHA-256 verification failed'), findsOneWidget);
    expect(find.textContaining('Local verification passed'), findsNothing);
    expect(find.text('Open download folder'), findsNothing);
    expect(api.calls.where((call) => call['action'] == 'folder'), hasLength(1));
    expect(
        api.calls.where((call) => call['action'] == 'download'), hasLength(2));
  });

  for (final english in [false, true]) {
    testWidgets('Narrow release dialog with enlarged text (english=$english)',
        (tester) async {
      final api = PublishedReleaseApi();
      await showRelease(tester, api,
          english: english, size: const Size(340, 640), scale: 1.35);
      await tapVisible(
          tester,
          find.text(english
              ? 'Auto · CNB if GitHub fails'
              : '自动 · GitHub 连接失败后改用 CNB'));
      await tester.tap(find
          .text(english ? 'Source · GitHub Releases' : '下载源 · GitHub Releases')
          .last);
      await tester.pumpAndSettle();
      final hashes =
          find.text(english ? 'Published SHA-256 hashes' : '查看发布版 SHA-256');
      await tapVisible(tester, hashes);
      for (final digest in [
        PublishedReleaseApi.installerHash,
        PublishedReleaseApi.portableHash
      ]) {
        final hash = find.textContaining(digest);
        expect(hash, findsOneWidget);
        await tester.ensureVisible(hash);
        await tester.pumpAndSettle();
        expect(tester.getRect(hash).right, lessThanOrEqualTo(340));
      }
      await tapVisible(tester, hashes);
      expect(api.calls.map((entry) => entry['action']), ['status', 'check']);
      await tapVisible(tester,
          find.bySemanticsLabel(english ? 'Download portable ZIP' : '下载绿色版'));
      expect(api.kind, 'portable');
      expect(api.source, 'github');
      await tapVisible(tester, find.text(english ? 'Cancel download' : '取消下载'));
      expect(api.state, 'cancelled');
      expect(find.text(english ? 'Close' : '关闭').hitTestable(), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  }

  testWidgets(
      'English check errors and no verifiable package allow a manual retry',
      (tester) async {
    final api = PublishedReleaseApi()..offline = true;
    await showRelease(tester, api);
    expect(find.textContaining('Cannot reach GitHub'), findsOneWidget);
    expect(find.textContaining('无法连接'), findsNothing);
    api.offline = false;
    api.hasPackages = false;
    await tapVisible(tester, find.text('Check for updates'));
    expect(
        find.textContaining('No verifiable Windows package'), findsOneWidget);
    expect(find.byIcon(Icons.download_outlined), findsNothing);
    api.hasPackages = true;
    await tapVisible(tester, find.text('Check for updates'));
    expect(find.bySemanticsLabel('Download installer'), findsOneWidget);
    expect(api.calls.map((entry) => entry['action']),
        ['status', 'check', 'check', 'check']);
  });

  testWidgets(
      'English progress recovers via local status only and warns on rejection',
      (tester) async {
    final api = PublishedReleaseApi()..lostReply = true;
    await showRelease(tester, api);
    await tapVisible(tester, find.bySemanticsLabel('Download installer'));
    expect(find.textContaining('Reconnecting'), findsOneWidget);
    expect(find.byIcon(Icons.download_outlined), findsNothing);
    api.state = 'failed';
    api.packageError = '文件大小或 SHA-256 校验失败，已丢弃下载。';
    await tester.pump(const Duration(seconds: 1));
    await tester.pumpAndSettle();
    expect(find.textContaining('The download was rejected.'), findsOneWidget);
    expect(find.text('Open download folder'), findsNothing);
    expect(api.calls.map((entry) => entry['action']),
        ['status', 'check', 'download', 'status']);
  });

  testWidgets('English installer completion keeps repeat downloads explicit',
      (tester) async {
    final api = PublishedReleaseApi();
    await showRelease(tester, api, size: const Size(340, 640), scale: 1.35);
    await tapVisible(tester, find.bySemanticsLabel('Download installer'));
    api.state = 'downloaded';
    await tester.pump(const Duration(milliseconds: 500));
    await tester.pumpAndSettle();
    expect(find.textContaining('before running the installer'), findsOneWidget);
    expect(find.textContaining('Extract the portable ZIP'), findsNothing);
    expect(find.byIcon(Icons.download_outlined), findsNothing);
    await tapVisible(tester, find.text('Verify again'));
    expect(find.textContaining('Local verification passed'), findsOneWidget);
    await tapVisible(tester, find.text('Open download folder'));
    await tapVisible(
        tester, find.text('Download again or choose another package'));
    expect(find.bySemanticsLabel('Download installer'), findsOneWidget);
    expect(find.bySemanticsLabel('Download portable ZIP'), findsOneWidget);
    expect(api.calls.where((c) => c['action'] == 'download'), hasLength(1));
    expect(api.calls.where((c) => c['action'] == 'folder'), hasLength(1));
  });

  testWidgets('Windows source marker error is distinct from a digest mismatch',
      (tester) async {
    final api = PublishedReleaseApi()
      ..state = 'failed'
      ..packageError =
          '文件大小和 SHA-256 已核对，但 Windows 下载来源标记（Zone.Identifier）已变化或格式异常，请重新下载。';
    await showRelease(tester, api);
    expect(find.textContaining('Windows download marker (Zone.Identifier)'),
        findsOneWidget);
    expect(find.textContaining('SHA-256 verification failed'), findsNothing);
    expect(find.text('Open download folder'), findsNothing);
    expect(api.calls.map((entry) => entry['action']), ['status']);
  });
}
