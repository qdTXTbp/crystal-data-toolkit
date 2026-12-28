import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:ui' as ui;

import 'package:crystal_ui/main.dart' show publicMcpControls;
import 'package:crystal_ui/ui/mcp_access.dart';
import 'package:crystal_ui/ui/mcp_link.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

import 'studio_workflow_test.dart' show StudioApi, start, click;

typedef Json = Map<String, dynamic>;

/// Real stdio relay and Dart loopback, in a directory containing no user files.
class _Relay {
  _Relay(this.proc)
      : lines = StreamIterator(proc.stdout
            .transform(utf8.decoder)
            .transform(const LineSplitter())),
        stderr = proc.stderr.transform(utf8.decoder).join();
  final Process proc;
  final StreamIterator<String> lines;
  final Future<String> stderr;
  int next = 0;

  static Future<_Relay> launch(Directory root) async {
    final bundled = Platform.environment['CRYSTAL_TEST_RELAY'];
    final command = bundled ??
        Platform.environment['CRYSTAL_TEST_PYTHON'] ??
        (Platform.isWindows ? 'python3.15.exe' : 'python3');
    final process = await Process.start(
        command,
        [
          if (bundled == null) ...[
            '-B',
            '-X',
            'utf8',
            File('../server_main.py').absolute.path
          ],
          '--mcp'
        ],
        workingDirectory: root.path,
        includeParentEnvironment: false,
        environment: {
          for (final key in [
            'SystemRoot',
            'PATH',
            'USERPROFILE',
            'PROGRAMFILES',
            'PROGRAMDATA',
            'WINDIR',
            'PATHEXT'
          ])
            if (Platform.environment[key] != null)
              key: Platform.environment[key]!,
          'LOCALAPPDATA': root.path,
          'APPDATA': root.path,
          'TEMP': root.path,
          'TMP': root.path,
          'CRYSTAL_DATA_ROOT': root.path,
          'CRYSTAL_PROJECT_DB': '${root.path}/locked.sqlite3'
        });
    final relay = _Relay(process);
    addTearDown(relay.shutdown);
    final hello = await relay.send('initialize', {
      'protocolVersion': '2025-11-25',
      'capabilities': {},
      'clientInfo': {'name': 'crystal-test', 'version': '1'}
    });
    expect(hello['protocolVersion'], '2025-11-25');
    relay.notify('notifications/initialized', {});
    return relay;
  }

  void notify(String method, Json params) {
    proc.stdin.writeln(
        jsonEncode({'jsonrpc': '2.0', 'method': method, 'params': params}));
  }

  Future<Json> send(String method, Json params) async {
    final id = ++next;
    proc.stdin.writeln(jsonEncode(
        {'id': id, 'jsonrpc': '2.0', 'method': method, 'params': params}));
    await proc.stdin.flush();
    if (!await lines.moveNext().timeout(const Duration(seconds: 20))) {
      throw StateError('stdio closed. ${await stderr}');
    }
    final response = jsonDecode(lines.current);
    expect(response['id'], id);
    return response['result'] as Json;
  }

  Future<Json> call(String name,
      [Json args = const {}, bool error = false]) async {
    final reply =
        await send('tools/call', {'name': 'crystal_$name', 'arguments': args});
    expect(reply['isError'], error, reason: '$name $reply');
    return jsonDecode(reply['content'][0]['text']) as Json;
  }

  Future<void> shutdown() async {
    await proc.stdin.close();
    final code =
        await proc.exitCode.timeout(const Duration(seconds: 6), onTimeout: () {
      proc.kill();
      return -1;
    });
    await lines.cancel();
    expect(await stderr, isEmpty);
    expect(code, 0);
  }
}

Directory _isolate() {
  final build = Directory('build').absolute..createSync(recursive: true);
  final temp = build.createTempSync('mcp-test-');
  addTearDown(() {
    expect(File('${temp.path}/locked.sqlite3').existsSync(), isFalse);
    if (temp.parent.path == build.path &&
        temp.path
            .startsWith('${build.path}${Platform.pathSeparator}mcp-test-')) {
      temp.deleteSync(recursive: true);
    }
  });
  return temp;
}

Directory _folder(Directory parent) =>
    Directory('${parent.path}/CrystalDataToolkit');
File _pointer(Directory parent) =>
    File('${_folder(parent).path}/mcp-$pid.json');

Future<int> _post(Directory root, Json fields,
    {String? origin, String? host, String? instance}) async {
  final address = jsonDecode(_pointer(root).readAsStringSync());
  final conn =
      await Socket.connect(InternetAddress.loopbackIPv4, address['port']);
  try {
    final body = utf8.encode(jsonEncode(fields));
    conn.add(ascii.encode([
      'POST /crystal/mcp HTTP/1.1',
      "Host: ${host ?? '127.0.0.1:${address['port']}'}",
      if (origin != null) 'Origin: $origin',
      'X-Crystal-Mcp: ${'a' * 64}',
      'X-Crystal-Instance: ${instance ?? address['instance']}',
      'Content-Type: application/json',
      'Content-Length: ${body.length}',
      'Connection: close',
      '',
      ''
    ].join('\r\n')));
    conn.add(body);
    await conn.flush();
    final reply = await utf8.decoder
        .bind(conn)
        .join()
        .timeout(const Duration(seconds: 4));
    return int.parse(reply.split(' ')[1]);
  } finally {
    conn.destroy();
  }
}

void main() {
  test(
      'Real stdio: one local grant, all four operation families, no silent reconnect',
      () async {
    final root = _isolate();
    final recorded = <String>[];
    int revoked = 0;
    final link = McpLink(_folder(root), (action, params, valid) async {
      expect(valid(), isTrue);
      recorded.add(action);
      return {'handled': action, 'payload': params};
    }, onRevoke: () => revoked++);
    addTearDown(link.dispose);
    final relay = await _Relay.launch(root);
    await relay.call('connect', {}, true);
    await link.enable();
    final marker = jsonDecode(_pointer(root).readAsStringSync()) as Json;
    expect(marker.keys, unorderedEquals(['schema', 'pid', 'port', 'instance']));
    final info = await relay.call('connect');
    expect(info['state'], 'pending');
    expect(info['pairingCode'], link.pairingCode);
    expect(link.clientPid, relay.proc.pid);
    link.approve('invalid', generation: link.generation);
    await relay.call('open', {'id': 'mcp'}, true);
    await relay.call('status', {}, true);
    expect(recorded, isEmpty);
    final other = await _Relay.launch(root);
    await other.call('connect', {}, true);
    link.approve(info['pairingCode'], generation: link.generation);
    expect(link.pairingCode, isNull);
    expect((await relay.call('connect'))['state'], 'connected');
    await other.call('status', {}, true);
    await McpLocalOnly.during(() async {
      final blocked = await relay.call('status');
      expect(blocked['localPrompt'], isTrue);
      await relay.call('ui', {'action': 'tap', 'x': 32, 'y': 65}, true);
      await McpLocalOnly.during(
          () async => expect(McpLocalOnly.active, isTrue));
      expect(McpLocalOnly.active, isTrue);
    });
    expect(McpLocalOnly.active, isFalse);
    expect(recorded, isEmpty);
    const private = '用户模拟数据。private';
    final ops = <String, Json>{
      'status': {},
      'open': {'id': 'mcp'},
      'ui': {'action': 'text', 'node': 'n2', 'value': private},
      'request': {
        'verb': 'POST',
        'route': 'project/create',
        'params': {'name': private},
        'reply': 'none'
      }
    };
    for (final item in ops.entries) {
      final reply = await relay.call(item.key, item.value);
      expect(reply['handled'], item.key);
      expect(reply['payload'], item.value);
    }
    expect(recorded, ops.keys);
    expect(link.history.join(), isNot(contains(private)));
    expect(link.history.join(), isNot(contains(info['pairingCode'])));
    link.revoke();
    await relay.call('ui', {'action': 'inspect'}, true);
    expect(revoked, 1);
    final again = await other.call('connect');
    link.approve(again['pairingCode'], generation: link.generation - 1);
    expect(link.waiting, isTrue);
    link.approve(again['pairingCode'], generation: link.generation);
    await relay.call('open', {'id': 'mcp'}, true);
    expect((await other.call('disconnect'))['state'], 'disconnected');
    expect(revoked, 2);
    link.disable();
    expect(_pointer(root).existsSync(), isFalse);
    await relay.call('status', {}, true);
    expect(recorded, ops.keys);
  });

  test(
      'cancelled stdio request revokes the pending review and rejects a late result',
      () async {
    final root = _isolate();
    final start = Completer<void>(), end = Completer<void>();
    var writes = 0;
    final link = McpLink(_folder(root), (operation, args, valid) async {
      start.complete();
      await end.future;
      if (valid()) writes++;
      return {'completed': valid()};
    }, onRevoke: () {
      if (!end.isCompleted) end.complete();
    });
    addTearDown(link.dispose);
    await link.enable();
    final relay = await _Relay.launch(root);
    link.approve((await relay.call('connect'))['pairingCode'],
        generation: link.generation);
    final request = ++relay.next;
    relay.proc.stdin.writeln(jsonEncode({
      'jsonrpc': '2.0',
      'id': request,
      'method': 'tools/call',
      'params': {
        'name': 'crystal_request',
        'arguments': {'route': 'project/create', 'verb': 'POST'}
      }
    }));
    await relay.proc.stdin.flush();
    await start.future.timeout(const Duration(seconds: 5));
    relay.notify('notifications/cancelled', {'requestId': request});
    await relay.proc.stdin.flush();
    await end.future.timeout(const Duration(seconds: 5));
    expect(await relay.send('ping', {}), isEmpty);
    expect(link.connected, isFalse);
    expect(writes, 0);
  });

  test('wrong origin, host and stale address cannot create a pairing',
      () async {
    final root = _isolate();
    final link = McpLink(_folder(root), (_, __, ___) async => {});
    addTearDown(link.dispose);
    await link.enable();
    const packet = {
      'action': 'connect',
      'params': {'pid': 42, 'code': '004829'}
    };
    final generation =
        jsonDecode(_pointer(root).readAsStringSync())['instance'];
    for (final response in [
      await _post(root, packet, origin: 'https://example.invalid'),
      await _post(root, packet, host: 'example.invalid'),
      await _post(root, packet, instance: 'b' * 32)
    ]) {
      expect(response, 403);
    }
    expect(link.waiting, isFalse);
    link.disable();
    await link.enable();
    expect(await _post(root, packet, instance: generation), 403);
    expect(await _post(root, packet), 200);
    expect(link.pairingCode, '004829');
    link.revoke();
    expect(link.waiting, isFalse);
  });

  test('do not replace unrecognized local files, even after a failed start',
      () async {
    final root = _isolate();
    _folder(root).createSync();
    _pointer(root).writeAsStringSync('{"test":true}');
    final link = McpLink(_folder(root), (_, __, ___) async => {});
    await expectLater(link.enable(), throwsA(isA<McpIssue>()));
    link.dispose();
    expect(_pointer(root).readAsStringSync(), '{"test":true}');
  });

  test('public inspection removes private text, values and input labels', () {
    final view = publicMcpControls({
      'width': 900,
      'height': 600,
      'nodes': [
        {'id': '1', 'role': 'button', 'label': '保存', 'source': 'private'},
        {
          'id': '2',
          'role': 'button',
          'label': 'private',
          'x': 42,
          'value': 'private'
        },
        {'id': '3', 'role': 'input', 'label': '保存', 'value': 'private'}
      ]
    });
    expect(view['nodes'][0]['label'], '保存');
    expect(view['nodes'][2].containsKey('label'), isFalse);
    expect(view.toString(), isNot(contains('private')));
  });

  testWidgets(
      'active workbench: Ctrl+K opens the settings entry, no bundled executable needed',
      (t) async {
    t.binding.handleAppLifecycleStateChanged(ui.AppLifecycleState.resumed);
    await start(t, StudioApi());
    await t.sendKeyDownEvent(LogicalKeyboardKey.controlLeft);
    await t.sendKeyEvent(LogicalKeyboardKey.keyK);
    await t.sendKeyUpEvent(LogicalKeyboardKey.controlLeft);
    await t.pumpAndSettle();
    await t.enterText(find.byType(TextField).hitTestable().first, 'MCP');
    await t.pumpAndSettle();
    await click(t, 'cmd-mcp');
    final panel = t.widget<McpAccess>(find.byType(McpAccess));
    expect(panel.link.enabled, isFalse);
    expect(McpLocalOnly.active, isTrue);
    if (!panel.available) {
      expect(
          t.widget<FilledButton>(find.byKey(const Key('mcp-enable'))).onPressed,
          isNull);
    }
    await t.tap(find.byTooltip('关闭').hitTestable().first);
    await t.pumpAndSettle();
    expect(McpLocalOnly.active, isFalse);
    Future<Json> execute(String operation, Json args) async {
      Json? response;
      Object? failure;
      panel.link.execute(operation, args, () => true).then<void>((r) {
        response = r;
      }, onError: (Object e) {
        failure = e;
      });
      for (int n = 0; n < 90 && response == null && failure == null; n++) {
        await t.pump(const Duration(milliseconds: 20));
      }
      if (failure != null) throw failure!;
      return response!;
    }

    final info = await execute('status', {});
    expect(info['windows'], [
      {'id': 'main', 'tool': 'workspace'}
    ]);
    final snapshot = await execute('ui', {'action': 'inspect'});
    expect(snapshot['nodes'], isNotEmpty);
    expect((await execute('open', {'id': 'mcp'}))['submitted'], isTrue);
    await t.pumpAndSettle();
    expect(find.byType(McpAccess), findsOneWidget);
    await t.sendKeyEvent(LogicalKeyboardKey.escape);
    await t.pumpAndSettle();
    expect(McpLocalOnly.active, isFalse);
  });

  for (final en in [true, false]) {
    testWidgets(
        'Compact pairing dialog, local-only mode and copy configuration · $en',
        (t) async {
      await t.binding.setSurfaceSize(const Size(604, 432));
      addTearDown(() => t.binding.setSurfaceSize(null));
      final link = McpLink(Directory('build'), (_, __, ___) async => {});
      addTearDown(link.dispose);
      const exe = r'F:\Crystal 工具\CrystalServer\CrystalServer.exe';
      String? text;
      final messenger =
          TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
      messenger.setMockMethodCallHandler(SystemChannels.platform, (c) async {
        if (c.method == 'Clipboard.setData') text = c.arguments['text'];
        return null;
      });
      addTearDown(() =>
          messenger.setMockMethodCallHandler(SystemChannels.platform, null));
      await t.pumpWidget(MaterialApp(
          home: Scaffold(
              body: McpAccess(
                  link: link, server: exe, available: true, english: en))));
      await t.pumpAndSettle();
      await click(t, 'mcp-copy');
      Json cfg() => jsonDecode(text!)['mcpServers']['crystal'] as Json;
      expect(cfg(), {
        'command': exe,
        'args': ['--mcp']
      });
      final option = find.text(en ? 'Public catalog only' : '仅查公开资料');
      await t.ensureVisible(option);
      await t.tap(option);
      await t.pumpAndSettle();
      expect(find.byKey(const Key('mcp-enable')), findsNothing);
      await click(t, 'mcp-copy');
      expect(cfg(), {
        'command': exe,
        'args': ['--mcp-readonly']
      });
      expect(link.enabled, isFalse);
      expect(t.takeException(), isNull);
    });
  }
}
