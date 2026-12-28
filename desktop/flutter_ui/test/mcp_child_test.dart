import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/crystal_sync.dart';
import 'package:crystal_ui/ui/crystal_window.dart';
import 'package:crystal_ui/ui/mcp_child.dart';
import 'package:crystal_ui/ui/tool_session.dart';
import 'package:crystal_ui/ui/tool_windows.dart';
import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';

import 'crystal_camera_test.dart' show sample;
import 'crystal_window_test.dart' show PanelProcess;

const _inspect = <String, dynamic>{'action': 'inspect'};
const _snapshot = <String, dynamic>{
  'width': 800,
  'height': 600,
  'nodes': [
    {
      'id': 'n-1',
      'label': '平移',
      'role': 'button',
      'enabled': true,
      'actions': ['tap'],
      'x': 140,
      'y': 51
    }
  ],
};

Map<String, dynamic> _reply(Map msg,
        [Map<String, dynamic> value = _snapshot]) =>
    {
      'type': 'mcpReply',
      'serial': msg['serial'],
      'window': msg['window'],
      'result': value
    };

class _Editor implements Process {
  final outgoing = StreamController<List<int>>();
  final incoming = StreamController<List<int>>();
  final done = Completer<int>();
  final frames = <Map>[];
  @override
  late final IOSink stdin = IOSink(incoming.sink);
  @override
  Stream<List<int>> get stdout => outgoing.stream;
  @override
  Stream<List<int>> get stderr => const Stream.empty();
  @override
  int get pid => 5;
  @override
  Future<int> get exitCode => done.future;
  _Editor() {
    toolPackets(incoming.stream).listen(frames.add);
  }
  void emit(Map msg) => outgoing.add(toolFrame(msg));
  @override
  bool kill([ProcessSignal signal = ProcessSignal.sigterm]) {
    if (done.isCompleted) return false;
    done.complete(0);
    outgoing.close();
    stdin.close();
    return true;
  }
}

String _control(Map<String, dynamic> result) {
  final node = (result['nodes'] as List).cast<Map>().firstWhere(
      (n) => n['label'] == '平移' && (n['actions'] as List).contains('tap'));
  expect(node['id'], matches(r'^[A-Za-z0-9-]{1,48}$'));
  expect(node['id'], isNot('n-1'));
  return node['id'];
}

void main() {
  testWidgets('真实控件转发需前台命中，显式激活后可使用最近检查且只能点一次', (t) async {
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    const channel = MethodChannel('crystal/workspace');
    var focuses = 0, taps = 0;
    t.binding.defaultBinaryMessenger.setMockMethodCallHandler(channel,
        (call) async {
      expect(call.method, 'focus');
      expect(call.arguments, isNull);
      focuses++;
      t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      return null;
    });
    addTearDown(() {
      t.binding.defaultBinaryMessenger.setMockMethodCallHandler(channel, null);
      t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    });
    await t.pumpWidget(Directionality(
        textDirection: TextDirection.ltr,
        child: Center(
            child: GestureDetector(
                behavior: HitTestBehavior.opaque,
                onTap: () => taps++,
                child: const SizedBox(
                    width: 140,
                    height: 60,
                    child: Center(child: Text('平移')))))));
    await t.pumpAndSettle();
    final link = McpWindowLink();
    final bridge = McpChildBridge.forWindow(() => true, link.accept);
    addTearDown(bridge.close);
    addTearDown(link.close);
    Future<Map<String, dynamic>> action(Map<String, dynamic> params) =>
        link.request(params, (frame) => unawaited(bridge.receive(frame)));
    Future<void> advance() async {
      for (var i = 0; i < 10; i++) {
        await t.pump(const Duration(milliseconds: 40));
      }
    }

    final read = action(_inspect);
    await advance();
    final button = _control(await read);
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    final focus = action({'action': 'focus'});
    await advance();
    expect(await focus, {'ok': true});
    expect(focuses, 1);
    final tap = action({'action': 'tap', 'node': button});
    await advance();
    expect(await tap, {'ok': true});
    expect(taps, 1);
    await expectLater(
        action({'action': 'tap', 'node': button}), throwsFormatException);
    final next = action(_inspect);
    await advance();
    final other = _control(await next);
    expect(other, isNot(button));
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    await expectLater(
        action({'action': 'tap', 'node': other}), throwsFormatException);
    expect(taps, 1);
    expect(focuses, 1);
  });

  test('两个子窗使用相同局部节点号时仍无法跨窗使用', () async {
    final a = McpWindowLink(), b = McpWindowLink();
    final first =
        _control(await a.request(_inspect, (msg) => a.accept(_reply(msg))));
    final second =
        _control(await b.request(_inspect, (msg) => b.accept(_reply(msg))));
    expect(first, isNot(second));
    final sent = <Map>[];
    await expectLater(b.request({'action': 'tap', 'node': first}, sent.add),
        throwsFormatException);
    expect(sent, isEmpty);
    final result = await a.request({'action': 'tap', 'node': first}, (msg) {
      sent.add(msg);
      a.accept(_reply(msg, {'ok': true}));
    });
    expect(sent.single['params']['node'], 'n-1');
    expect(result, {'ok': true});
    a.close();
    b.close();
  });
  testWidgets('同种工具两窗独立，未就绪、重开旧编号及关闭中请求均拒绝', (t) async {
    final editors = <_Editor>[];
    final hub = ToolWindows((_) {}, spawn: () async {
      final child = _Editor();
      editors.add(child);
      return child;
    })
      ..root = Directory('build');
    final api = Api('http://127.0.0.1:0', token: 'private-value');
    Future<void> launch(String asset) => hub.launch(
        api,
        ToolWindowKey('fit', 'project-secret', asset, 'record-secret'),
        'private-label',
        {'where': 'private-location'},
        (_) {});
    final first = launch('a');
    await t.pump();
    expect(hub.mcpWindows, isEmpty);
    editors.first.emit({'type': 'ready'});
    await t.pump();
    await first;
    final second = launch('b');
    await t.pump();
    expect(hub.mcpWindows, hasLength(1));
    editors.last.emit({'type': 'ready'});
    await t.pump();
    await second;
    final windows = hub.mcpWindows;
    expect(windows, hasLength(2));
    for (final w in windows) {
      expect(w.keys, unorderedEquals(['id', 'tool']));
      expect(w['tool'], 'fit');
      expect(w['id'], matches(r'^[a-f0-9]{32}$'));
    }
    final a = windows.first['id'] as String, b = windows.last['id'] as String;
    expect(a, isNot(b));
    final read = hub.mcpAction(a, _inspect);
    await t.pump();
    expect(hub.busy, isTrue);
    expect(editors.last.frames, hasLength(1));
    final req = editors.first.frames.last;
    expect(req['type'], 'mcp');
    expect(req['params'], _inspect);
    expect(jsonEncode(req), isNot(contains('private')));
    expect(jsonEncode(req), isNot(contains('secret')));
    await expectLater(hub.mcpAction(a, _inspect), throwsFormatException);
    editors.last.emit(_reply(req));
    editors.first.emit({..._reply(req), 'window': b});
    await t.pump();
    expect(hub.busy, isTrue);
    editors.first.emit(_reply(req));
    await t.pump();
    final node = _control(await read);
    expect(hub.busy, isFalse);
    hub.invalidateMcp();
    await t.pump();
    expect(editors.first.frames.last['type'], 'mcpClear');
    await expectLater(hub.mcpAction(a, {'action': 'tap', 'node': node}),
        throwsFormatException);
    final pending =
        expectLater(hub.mcpAction(b, _inspect), throwsFormatException);
    editors.last.emit({'type': 'finished'});
    editors.last.kill();
    await t.pump();
    await pending;
    expect(hub.mcpWindows, hasLength(1));
    final reopen = launch('b');
    await t.pump();
    editors.last.emit({'type': 'ready'});
    await t.pump();
    await reopen;
    expect(hub.mcpWindows.last['id'], isNot(b));
    await expectLater(hub.mcpAction(b, _inspect), throwsFormatException);
    for (final e in editors) {
      e.kill();
    }
    await t.pump();
    expect(hub.mcpWindows, isEmpty);
    hub.dispose();
  });

  testWidgets('两个对照组都打开图 1，按进程路由，冻结与关闭后拒绝', (t) async {
    final children = [PanelProcess(), PanelProcess()];
    final groups = [
      for (final p in children)
        CrystalWindows((_) {}, (_) {}, launch: (_) async => p)
    ];
    const pose = CrystalPose();
    for (var i = 0; i < 2; i++) {
      groups[i].toggle(0, sample(1), pose.json, false);
      children[i].emit('hello');
    }
    await t.pump();
    await t.pump(const Duration(milliseconds: 30));
    expect(CrystalWindows.mcpPanels, isEmpty);
    for (final p in children) {
      p.emit('ready');
    }
    await t.pump();
    final a = groups.first.mcpWindows.single['id'],
        b = groups.last.mcpWindows.single['id'];
    expect(
        CrystalWindows.mcpPanels.map((w) => w['id']), unorderedEquals([a, b]));
    expect(a, isNot(b));
    await expectLater(
        groups.first.mcpAction(b, _inspect), throwsFormatException);
    final operation = CrystalWindows.mcpPanelAction(b, _inspect);
    await t.pump();
    expect(children.first.received, hasLength(1));
    final req = children.last.received.last;
    expect(req['panel'], 1);
    expect(req.containsKey('scene'), isFalse);
    children.last.out
        .add(encodePacket({..._reply(req), 'panel': 2, 'result': {}}));
    children.last.out.add(encodePacket({..._reply(req), 'panel': 1}));
    await t.pump();
    final node = _control(await operation);
    CrystalWindows.invalidateMcpPanels();
    await t.pump();
    expect(children.last.received.last['type'], 'mcpClear');
    expect(children.last.received.last['panel'], 1);
    await expectLater(
        CrystalWindows.mcpPanelAction(b, {'action': 'tap', 'node': node}),
        throwsFormatException);
    groups.last.frozen = pose.json;
    expect(CrystalWindows.mcpPanels.single['id'], a);
    await expectLater(
        CrystalWindows.mcpPanelAction(b, _inspect), throwsFormatException);
    final waiting =
        expectLater(groups.first.mcpAction(a, _inspect), throwsFormatException);
    for (final group in groups) {
      group.dispose();
    }
    await t.pump();
    await waiting;
    expect(CrystalWindows.mcpPanels, isEmpty);
    await expectLater(
        CrystalWindows.mcpPanelAction(a, _inspect), throwsFormatException);
  });

  testWidgets('操作超时后迟到的回执不能完成下一次操作，通道错误不泄露细节', (t) async {
    final link = McpWindowLink(), frames = <Map>[];
    final pending =
        expectLater(link.request(_inspect, frames.add), throwsFormatException);
    await t.pump(const Duration(seconds: 20));
    await pending;
    final next = link.request(_inspect, frames.add);
    link.accept(_reply(frames.first, {}));
    link.accept(_reply(frames.last));
    _control(await next);
    await expectLater(
        link.request(_inspect, (_) => throw StateError('private-content')),
        throwsA(same(mcpWindowUnavailable)));
    link.close();
    await expectLater(
        link.request(_inspect, frames.add), throwsFormatException);
  });

  test('撤销授权立即清空节点与坐标，迟到的检查无法重新启用旧快照', () async {
    final link = McpWindowLink();
    int releases = 0, calls = 0;
    final bridge = McpChildBridge((params) async {
      calls++;
      return params['action'] == 'inspect' ? _snapshot : {'ok': true};
    }, () => true, link.accept, onClose: () => releases++);
    void deliver(Map<String, dynamic> p) => unawaited(bridge.receive(p));
    final first = _control(await link.request(_inspect, deliver));
    link.invalidate(deliver);
    expect(releases, 1);
    await expectLater(
        link.request({'action': 'tap', 'x': 140, 'y': 51}, deliver),
        throwsFormatException);
    await expectLater(link.request({'action': 'tap', 'node': first}, deliver),
        throwsFormatException);
    expect(calls, 1);
    final pending =
        expectLater(link.request(_inspect, deliver), throwsFormatException);
    link.invalidate(deliver);
    await pending;
    expect(releases, 2);
    await expectLater(
        link.request({'action': 'back'}, deliver), throwsFormatException);
    final old = expectLater(
        link.request(_inspect, (req) {
          link.accept(_reply(req));
          link.invalidate(deliver);
        }),
        throwsFormatException);
    await old;
    await expectLater(
        link.request({'action': 'tap', 'x': 140, 'y': 51}, deliver),
        throwsFormatException);
    final next = _control(await link.request(_inspect, deliver));
    expect(next, isNot(first));
    expect(await link.request({'action': 'tap', 'node': next}, deliver),
        {'ok': true});
    link.close();
    bridge.close();
  });

  test('双端仅转发合法手势，拒绝脚本、旧序号、过期指令与自定义回复', () async {
    final link = McpWindowLink(),
        requests = <Map>[],
        calls = <Map>[],
        replies = <Map>[];
    var ready = true;
    final bridge = McpChildBridge(
        (params) async {
          calls.add(params);
          if (params['action'] == 'tap') throw FormatException('private-value');
          if (params['action'] == 'hover')
            return {'ok': true, 'path': 'private-location'};
          return params['action'] == 'inspect' ? _snapshot : {'ok': true};
        },
        () => ready,
        (packet) {
          replies.add(packet);
          link.accept(packet);
        });
    void deliver(Map<String, dynamic> p) {
      requests.add(p);
      unawaited(bridge.receive(p));
    }

    for (final invalid in <Map<String, dynamic>>[
      {'action': 'quit'},
      {'action': 'request', 'method': 'post'},
      {'action': 'open'},
      {'action': 'focus', 'path': 'private-location'},
      {'action': 'shell'},
      {'action': 'tap', 'node': 'n-1', 'x': 1, 'y': 2},
      {'action': 'tap', 'x': double.nan, 'y': 2},
      {'action': 'text', 'node': 'n-1', 'value': 'x' * 4097},
      {'action': 'inspect', 'token': 'private-value'},
      {'action': 'drag', 'node': 'n-1'},
    ]) {
      await expectLater(link.request(invalid, deliver), throwsFormatException);
    }
    expect(requests, isEmpty);
    _control(await link.request(_inspect, deliver));
    await bridge.receive(requests.single);
    await bridge.receive({...requests.single, 'serial': 2, 'expires': 0});
    await bridge.receive({
      ...requests.single,
      'serial': 2,
      'params': {'action': 'quit'}
    });
    expect(calls, hasLength(1));
    ready = false;
    await expectLater(link.request(_inspect, deliver), throwsFormatException);
    ready = true;
    for (final a in ['tap', 'hover']) {
      final node = _control(await link.request(_inspect, deliver));
      await expectLater(link.request({'action': a, 'node': node}, deliver),
          throwsA(same(mcpWindowUnavailable)));
    }
    expect(jsonEncode(replies), isNot(contains('private')));
    _control(await link.request(_inspect, deliver));
    expect(
        await link.request(
            {'action': 'drag', 'x': 10, 'y': 20, 'toX': 30, 'toY': 40},
            deliver),
        {'ok': true});
    bridge.close();
    link.close();
  });
}
