import 'dart:async';

import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/professional_components.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

const managed = {
  'id': 'inside',
  'version': 'v5.11.2 (5851)',
  'path': r'C:\Synthetic\Components\GSAS-II',
  'managed': true,
  'removable': true,
};
const external = {
  'id': 'outside',
  'version': 'v5.12.0 (5852)',
  'path': r'C:\Synthetic\External\GSAS-II',
  'managed': false,
  'removable': false,
};

class ComponentsFixture extends Api {
  ComponentsFixture() : super('http://localhost');
  final requests = <Map<String, dynamic>>[];
  final copies = <Map>[];
  Map? enabled, previous, running;
  Completer<Map>? lateProgress;
  bool failDetection = false;
  bool ready = true;
  bool failedCheck = false;
  List<String> get actions =>
      requests.map((r) => r['action'] as String).toList();

  Map status() => {
        'version': managed['version'],
        'publisher': 'Advanced Photon Source',
        'ready': enabled != null && ready,
        'available': true,
        'linked': enabled != null,
        'download_bytes': 128730757,
        'required_bytes': 1387021957,
        'install_root': r'C:\Synthetic\Components',
        'active': enabled,
        'previous': previous,
        'can_rollback': previous != null,
        'notice': '合成场景 · 不下载',
        'sources': [
          {
            'name': 'Sample kit',
            'url': 'https://example.invalid/version',
            'license': 'https://example.invalid/license',
            'license_name': 'Local sample terms',
          }
        ],
        'candidates': copies.toList(),
        if (running?['status'] == 'running') 'job': Map.of(running!),
      };

  void begin(String action) {
    running = {
      'id': 'fixture-job',
      'action': action,
      'status': 'running',
      'message': '校验组件',
      'percent': 40,
    };
  }

  void completeTask() {
    expect(running?['status'], 'running');
    switch (running!['action']) {
      case 'install':
        copies.add(managed);
        enabled = managed;
      case 'remove':
        copies.remove(managed);
        previous = null;
      default:
        fail('Expected an installation or a removal.');
    }
    running!.addAll({'status': 'done', 'message': '任务完成', 'percent': 100});
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> payload) async {
    expect(path, componentRoute);
    requests.add(Map.of(payload));
    final action = payload['action'] as String;
    switch (action) {
      case 'status':
        if (failDetection) throw ApiError('检测失败，请重试');
        return status();
      case 'progress':
        expect(payload['job'], running!['id']);
        if (lateProgress != null) return lateProgress!.future;
        return Map.of(running!);
      case 'cancel':
        expect(payload['job'], running!['id']);
        running = null;
        return {
          'id': 'fixture-job',
          'status': 'cancelled',
          'message': '组件任务已取消'
        };
      case 'install':
        expect(payload, {'action': 'install', 'confirmed': true});
        begin(action);
        return Map.of(running!);
      case 'remove':
        expect(payload,
            {'action': 'remove', 'candidate': 'inside', 'confirmed': true});
        begin(action);
        return Map.of(running!);
      case 'link':
        expect(payload['confirmed'], isTrue);
        previous = enabled;
        enabled = copies.singleWhere((v) => v['id'] == payload['candidate']);
        ready = true;
      case 'unlink':
        expect(payload['confirmed'], isTrue);
        enabled = previous = null;
      case 'rollback':
        expect(payload['confirmed'], isTrue);
        final old = enabled;
        enabled = previous;
        previous = old;
      case 'check':
        expect(payload, {'action': 'check'});
        if (failedCheck) {
          ready = false;
          return {'id': 'check-job', 'status': 'failed', 'message': '读取器自检失败'};
        }
        ready = true;
      default:
        throw StateError('Unexpected request');
    }
    return {'id': 'local-job', 'status': 'done', 'message': '操作完成'};
  }
}

Future<void> open(WidgetTester tester, ComponentsFixture api,
    {bool english = false,
    Size size = const Size(550, 350),
    double scale = 1}) async {
  tester.view.devicePixelRatio = 1;
  tester.view.physicalSize = size;
  addTearDown(tester.view.resetDevicePixelRatio);
  addTearDown(tester.view.resetPhysicalSize);
  await tester.pumpWidget(MaterialApp(
      builder: (context, child) => MediaQuery(
          data: MediaQuery.of(context)
              .copyWith(textScaler: TextScaler.linear(scale)),
          child: child!),
      home: Scaffold(
          body: Builder(
              builder: (context) => TextButton(
                  onPressed: () => showProfessionalComponents(context, api,
                      english: english),
                  child: const Text('Open'))))));
  await tester.tap(find.text('Open'));
  await tester.pumpAndSettle();
}

Future<void> press(WidgetTester tester, Finder finder,
    {bool upward = false}) async {
  if (finder.evaluate().isEmpty) {
    await tester.scrollUntilVisible(finder, upward ? -110 : 110,
        scrollable: find
            .descendant(
                of: find.byType(ListView).first,
                matching: find.byType(Scrollable))
            .first,
        maxScrolls: 18);
  }
  await tester.ensureVisible(finder);
  await tester.pumpAndSettle();
  await tester.tap(finder);
  await tester.pumpAndSettle();
}

Finder confirm(String text) => find.descendant(
    of: find.byType(AlertDialog),
    matching: find.widgetWithText(FilledButton, text));

void main() {
  testWidgets(
      'install is opt-in with space, destination, license and no source paths in request',
      (tester) async {
    final api = ComponentsFixture();
    await open(tester, api);
    await press(tester, find.text('一键安装并配置'));
    expect(find.text(r'C:\Synthetic\Components'), findsOneWidget);
    expect(find.textContaining('预留空间'), findsOneWidget);
    await press(
        tester,
        find.descendant(
            of: find.byType(AlertDialog), matching: find.text('来源与许可')));
    expect(find.textContaining('Local sample terms'), findsOneWidget);
    await press(tester, find.text('取消'));
    expect(api.actions, ['status']);
    await press(tester, find.text('一键安装并配置'));
    await press(tester, confirm('同意许可并安装'));
    expect(api.actions.where((a) => a == 'install'), hasLength(1));
    await press(tester, find.text('取消任务'));
    expect(api.actions, contains('cancel'));
    expect(find.text('组件任务已取消'), findsOneWidget);
    expect(api.copies, isEmpty);
    expect(tester.takeException(), isNull);
  });

  testWidgets(
      'finished installation is usable; unlink retains the managed copy until removal',
      (tester) async {
    final api = ComponentsFixture();
    await open(tester, api);
    await press(tester, find.text('一键安装并配置'));
    await press(tester, confirm('同意许可并安装'));
    api.completeTask();
    await tester.pump(const Duration(milliseconds: 700));
    await tester.pumpAndSettle();
    expect(find.text('已就绪 · 计算在本机完成'), findsOneWidget);
    expect(find.byTooltip('卸载停用副本'), findsNothing);
    await press(tester, find.text('解除关联'));
    await press(tester, confirm('解除关联'));
    expect(api.copies, [managed]);
    await press(tester, find.byTooltip('卸载停用副本'));
    await press(tester, confirm('卸载'));
    api.completeTask();
    await tester.pump(const Duration(milliseconds: 700));
    await tester.pumpAndSettle();
    expect(api.copies, isEmpty);
    expect(find.byTooltip('卸载停用副本'), findsNothing);
    expect(find.text('一键安装并配置'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets(
      'existing external runtime shows its real version; test, error, recover and unlink',
      (tester) async {
    final api = ComponentsFixture()..copies.add(external);
    await open(tester, api);
    await press(tester, find.text('关联'));
    expect(find.text('外部安装 · 仅关联'), findsOneWidget);
    await press(tester, confirm('关联并自检'));
    expect(api.requests.firstWhere((r) => r['action'] == 'link')['candidate'],
        'outside');
    expect(find.text('GSAS-II · v5.12.0 (5852)'), findsOneWidget);
    expect(find.byTooltip('卸载停用副本'), findsNothing);
    api.failedCheck = true;
    await press(tester, find.text('自检'));
    expect(find.text('读取器自检失败'), findsOneWidget);
    expect(find.text('自检未通过，请检查或切换版本。'), findsOneWidget);
    api.failedCheck = false;
    await press(tester, find.text('自检'));
    expect(find.text('已就绪 · 计算在本机完成'), findsOneWidget);
    await press(tester, find.text('解除关联'));
    await press(tester, confirm('解除关联'));
    expect(api.enabled, isNull);
    expect(api.copies, [external]);
    expect(api.actions, isNot(contains('install')));
    expect(tester.takeException(), isNull);
  });

  testWidgets(
      'remove only targets the inactive managed copy and can be cancelled',
      (tester) async {
    final api = ComponentsFixture()
      ..copies.addAll([managed, external])
      ..enabled = external
      ..previous = managed;
    await open(tester, api);
    final remove = find.byTooltip('卸载停用副本');
    await press(tester, remove);
    expect(find.textContaining('无法直接回退'), findsOneWidget);
    await press(tester, find.text('取消'));
    expect(api.actions, isNot(contains('remove')));
    await press(tester, remove);
    await press(tester, confirm('卸载'));
    await press(tester, find.text('取消任务'));
    expect(api.copies, [managed, external]);
    expect(api.enabled, external);
    await press(tester, find.text('回退'));
    await press(tester, confirm('切换'));
    expect(api.enabled, managed);
    expect(remove, findsNothing);
    expect(tester.takeException(), isNull);
  });

  testWidgets(
      'late progress cannot restore a cancelled job; detection errors offer recovery',
      (tester) async {
    final api = ComponentsFixture()..failDetection = true;
    await open(tester, api);
    expect(find.text('检测失败，请重试'), findsOneWidget);
    api.failDetection = false;
    api.begin('install');
    api.lateProgress = Completer<Map>();
    await press(tester, find.byTooltip('重新检测'));
    await tester.pump(const Duration(milliseconds: 700));
    expect(api.actions, contains('progress'));
    final stale = Map.of(api.running!);
    await press(tester, find.text('取消任务'));
    api.lateProgress!.complete(stale);
    await tester.pump(const Duration(milliseconds: 800));
    expect(find.text('组件任务已取消'), findsOneWidget);
    expect(find.text('取消任务'), findsNothing);
    expect(tester.takeException(), isNull);
  });

  testWidgets(
      'short narrow display and scaled English labels expose candidate actions',
      (tester) async {
    final api = ComponentsFixture()..copies.addAll([managed, external]);
    await open(tester, api,
        english: true, size: const Size(430, 315), scale: 1.25);
    await press(tester, find.byTooltip('Remove inactive copy'));
    await press(tester, find.text('Cancel'));
    await press(tester, find.text('Install and configure'), upward: true);
    await press(tester, find.text('Cancel'));
    expect(api.actions, ['status']);
    expect(tester.takeException(), isNull);
  });
}
