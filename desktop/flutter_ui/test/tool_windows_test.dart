import 'dart:async';
import 'dart:io';
import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/tool_session.dart';
import 'package:crystal_ui/ui/tool_windows.dart';
import 'package:crystal_ui/ui/crystal_snapshot.dart';

class _Api extends Api {
  _Api() : super('http://127.0.0.1:0', token: 'private-test-only');
  int writes = 0;
  String hash = 'v1';
  @override
  Future<dynamic> getJson(String path) async {
    if (path.contains('/result?'))
      return {
        'project': 's',
        'id': 'r',
        'asset': 'a',
        'params': {
          'provenance': {'output_sha256': hash}
        }
      };
    return {
      'id': 's',
      'assets': [
        {'id': 'a', 'sha256': 'raw'}
      ]
    };
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    writes++;
    return {'project': 's', 'asset': 'a', 'id': 'next'};
  }
}

class _Window implements Process {
  final incoming = StreamController<List<int>>();
  final outgoing = StreamController<List<int>>();
  final received = <Map>[];
  final replies = StreamController<Map>();
  @override
  late final IOSink stdin = IOSink(incoming.sink);
  @override
  Stream<Uint8List> get stdout => outgoing.stream.map(Uint8List.fromList);
  @override
  Stream<Uint8List> get stderr => const Stream.empty();
  @override
  int get pid => 42;
  @override
  Future<int> get exitCode => Future.value(0);
  _Window() {
    toolPackets(incoming.stream).listen((m) {
      received.add(m);
      if (m['type'] == 'open') send({'type': 'ready'});
      if (m['type'] == 'reply') replies.add(m);
      if (m['type'] == 'freeze') send({'type': 'frozen', 'ok': true});
      if (m['type'] == 'quit') kill();
    });
  }
  void send(Map m) => outgoing.add(toolFrame(m));
  @override
  bool kill([ProcessSignal signal = ProcessSignal.sigterm]) {
    if (!outgoing.isClosed) outgoing.close();
    if (!incoming.isClosed) stdin.close();
    return true;
  }
}

const key = ToolWindowKey('fit', 's', 'a', 'r');
const payload = {
  'asset': {'id': 'a', 'sha256': 'raw'},
  'parent': {
    'id': 'r',
    'asset': 'a',
    'params': {
      'provenance': {'output_sha256': 'v1'}
    }
  }
};
void main() {
  test(
      'window delivery checks the parent version before posting, never shares credentials',
      () async {
    final dir = Directory('build').createTempSync('peer-');
    addTearDown(() => dir.deleteSync(recursive: true));
    final api = _Api();
    final children = <_Window>[];
    final hub = ToolWindows((_) {}, spawn: () async {
      final w = _Window();
      children.add(w);
      return w;
    })
      ..root = dir;
    await hub.launch(api, key, 'fit', payload, (_) {});
    await hub.launch(api, key, 'fit', payload, (_) {});
    expect(children, hasLength(1));
    final w = children.single;
    final results = StreamIterator(w.replies.stream);
    Future<Map> analyze(String project) async {
      w.send({
        'type': 'request',
        'method': 'post',
        'id': 123,
        'path': '/api/desktop/project/analyze',
        'value': {
          'project': project,
          'asset': 'a',
          'operation': 'fit',
          'parent': 'r'
        }
      });
      await results.moveNext();
      return results.current;
    }

    expect((await analyze('other'))['error'], isNotEmpty);
    api.hash = 'v2';
    expect((await analyze('s'))['error'], contains('来源结果'));
    expect(api.writes, 0);
    api.hash = 'v1';
    expect((await analyze('s'))['value']['id'], 'next');
    expect(api.writes, 1);
    expect(w.received.any((m) => m['type'] == 'focus'), isTrue);
    expect(w.received.toString(), isNot(contains(api.token!)));
    await results.cancel();
    w.kill();
  });
  testWidgets(
      'exit lists tasks, cancels after 6s, then completes a freeze handshake',
      (t) async {
    final dir = Directory('build').createTempSync('peers-');
    addTearDown(() => dir.deleteSync(recursive: true));
    final w = _Window();
    final hub = ToolWindows((_) {}, spawn: () async => w)..root = dir;
    await t.pumpWidget(const MaterialApp(home: Scaffold(body: Text('root'))));
    final c = t.element(find.text('root'));
    final open = hub.launch(_Api(), key, '拟合 A', payload, (_) {});
    await t.pump();
    await open;
    final cancel = hub.shutdown(c);
    await t.pumpAndSettle();
    await t.pump(const Duration(seconds: 6));
    await t.tap(find.text('继续工作'));
    await t.pumpAndSettle();
    expect(await cancel, isFalse);
    expect(hub.active, isTrue);
    final ok = hub.shutdown(c);
    await t.pumpAndSettle();
    await t.tap(find.text('保留草稿并退出'));
    await t.pumpAndSettle();
    expect(await ok, isTrue);
    expect(w.received.map((m) => m['type']),
        containsAllInOrder(['open', 'freeze', 'quit']));
    expect(hub.active, isFalse);
  });
  testWidgets('viewport export cancel and existing file never replace data',
      (t) async {
    final dir = Directory('build').createTempSync('view-test-');
    addTearDown(() => dir.deleteSync(recursive: true));
    final path = File.fromUri(dir.uri.resolve('view.png'));
    const channel = MethodChannel('crystal/workspace');
    final messenger = t.binding.defaultBinaryMessenger;
    final canvas = GlobalKey();
    await t.pumpWidget(Center(
        child: RepaintBoundary(
            key: canvas,
            child: const SizedBox(
                width: 200,
                height: 50,
                child: ColoredBox(color: Colors.blue)))));
    String? picked;
    messenger.setMockMethodCallHandler(channel, (call) async => picked);
    addTearDown(() => messenger.setMockMethodCallHandler(channel, null));
    await t.runAsync(() async {
      await expectLater(
          saveCrystalSnapshot(canvas), throwsA(isA<ExportCancelled>()));
      expect(dir.listSync(), isEmpty);
      picked = path.path;
      path.writeAsStringSync('original');
      await expectLater(saveCrystalSnapshot(canvas), throwsFormatException);
      expect(path.readAsStringSync(), 'original');
      path.deleteSync();
      expect(await saveCrystalSnapshot(canvas), path.path);
      final bytes = ByteData.sublistView(path.readAsBytesSync());
      expect(bytes.getUint32(16), 2400);
      expect(bytes.getUint32(20), 600);
    });
  });
}
