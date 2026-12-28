import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'package:flutter/gestures.dart' show PointerScrollEvent;
import 'package:crystal_ui/ui/crystal_window.dart';
import 'package:crystal_ui/ui/crystal_sync.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'crystal_camera_test.dart' show sample;

class PanelProcess implements Process {
  final received = <Map>[];
  final out = StreamController<List<int>>();
  final incoming = StreamController<List<int>>();
  final result = Completer<int>();
  @override
  late final IOSink stdin = IOSink(incoming.sink);
  @override
  Stream<List<int>> get stdout => out.stream;
  @override
  Stream<List<int>> get stderr => const Stream.empty();
  @override
  int get pid => 10;
  @override
  Future<int> get exitCode => result.future;
  @override
  bool kill([ProcessSignal signal = ProcessSignal.sigterm]) {
    if (result.isCompleted) return false;
    result.complete(2);
    return true;
  }

  PanelProcess() {
    crystalPackets(incoming.stream).listen(received.add, onDone: () {
      out.close();
      if (!result.isCompleted) result.complete(0);
    });
  }
  void emit(String type, {int panel = 1, int revision = 1, Map? camera}) =>
      out.add(encodePacket({
        'type': type,
        'panel': panel,
        'revision': revision,
        'camera': camera
      }));
}

void main() {
  test('只向对应窗口传必要投影和等物理视野，不携带项目路径和其它面板', () async {
    final raw = jsonDecode(jsonEncode(sample(2, camera: {'zoom': 2})));
    raw['projection']['panels'][0]['atoms'].first[0] = 300;
    raw['projection']['panels'][1]['secret'] = 'hidden-id';
    final scene = crystalScene(raw, 1, true);
    expect(scene['projection']['span'], 10);
    expect(scene['projection']['panels'], hasLength(1));
    expect(scene['projection']['panels'].single['atoms'].first[0], 1);
    expect(jsonEncode(scene), isNot(contains('hidden-id')));
    expect(jsonEncode(scene), isNot(contains('demo')));
    expect(jsonEncode(scene), isNot(contains('.cif')));
    final bytes = encodePacket({'unit': 'Å'});
    final parsed = await crystalPackets(Stream.fromIterable([
      utf8.encode('diagnostic\n'),
      for (final b in bytes) [b]
    ])).single;
    expect(parsed['unit'], 'Å');
  });

  testWidgets('私有管道校验窗口、版本、数值，快速旋转合并，重载丢弃旧消息', (t) async {
    final child = PanelProcess(), changed = <bool>[], moves = <Map>[];
    final win =
        CrystalWindows(changed.add, moves.add, launch: (_) async => child);
    const pose = CrystalPose();
    win.toggle(0, sample(1), pose.json, false);
    child.emit('hello');
    await t.pump();
    await t.pump(const Duration(milliseconds: 25));
    expect(child.received.single['scene'], isNotNull);
    child.emit('ready');
    child.emit('motion', panel: 2, camera: pose.json);
    child.emit('motion', camera: {...pose.json, 'zoom': 0});
    child.emit('motion', camera: {...pose.json, 'roll': 200});
    child.emit('motion', camera: {...pose.json, 'yaw': '1'});
    child.emit('motion', camera: pose.change(y: 20).json);
    await t.pump();
    expect(win.ready(0), isTrue);
    expect(moves.single['yaw'], 20);
    expect(child.received.length, 1);
    for (int k = 1; k <= 50; k++) {
      win.move(pose.change(y: k.toDouble()).json);
    }
    await t.pump(const Duration(milliseconds: 30));
    expect(child.received.length, 2);
    expect(child.received.last['camera']['yaw'], 50);
    expect(child.received.last.containsKey('scene'), isFalse);
    final old = child.received.last['revision'];
    win.reload(sample(1, direction: '110'), pose.json, true);
    child.emit('motion', revision: old, camera: pose.change(y: 70).json);
    await t.pump(const Duration(milliseconds: 30));
    expect(moves.length, 1);
    expect(child.received.last['scene']['projection']['direction'], '110');
    win.frozen = pose.json;
    child.emit('motion', revision: old + 1, camera: pose.change(y: 90).json);
    await t.pump();
    await t.pump(const Duration(milliseconds: 30));
    expect(moves.length, 1);
    expect(child.received.last['camera'], pose.json);
    win.dispose();
    await t.pump();
    expect(win.active, isFalse);
    expect(changed, isNot(contains(true)));
    expect(child.result.isCompleted, isTrue);
  });

  testWidgets('打开异常、握手超时及中途关闭不会残留任务', (t) async {
    final changed = <bool>[];
    final pending = Completer<Process>();
    final child = PanelProcess();
    final win = CrystalWindows(changed.add, (_) {},
        launch: (i) => switch (i) {
              0 => Future.error(const ProcessException('panel', [])),
              1 => Future.value(child),
              _ => pending.future
            });
    for (final index in [0, 1, 2]) {
      win.toggle(index, sample(3), const CrystalPose().json, false);
    }
    await t.pump();
    expect(win.contains(0), isFalse);
    win.toggle(2, sample(3), const CrystalPose().json, false);
    final cancelled = PanelProcess();
    pending.complete(cancelled);
    await t.pump();
    expect(cancelled.result.isCompleted, isTrue);
    await t.pump(const Duration(seconds: 16));
    expect(changed.where((v) => v).length, 2);
    expect(win.active, isFalse);
    expect(child.result.isCompleted, isTrue);
    win.dispose();
  });

  testWidgets('只读子窗被动同步不回传，主动拖转和缩放才发出相机', (t) async {
    final data = sample(1), motions = <Map>[];
    Future<void> show(double yaw) async {
      await t.pumpWidget(MaterialApp(
          home: Scaffold(
              body: CrystalSync(
                  data: data,
                  remoteCamera: CrystalPose(yaw: yaw).json,
                  onMotion: motions.add,
                  onClose: () {}))));
      await t.pumpAndSettle();
    }

    await show(15);
    await show(67);
    expect(find.textContaining('Y 67.0°'), findsOneWidget);
    expect(motions, isEmpty);
    expect(find.byKey(const ValueKey('window-0')), findsNothing);
    expect(find.text('保存视角版本'), findsNothing);
    expect(find.text('保存并出版'), findsNothing);
    expect(find.text('晶向与角度'), findsNothing);
    await t.drag(find.byKey(const ValueKey('orbit-0')), const Offset(45, 18));
    await t.pumpAndSettle();
    expect(motions.last['yaw'], isNot(67));
    await t.tap(find.text('适配全部'));
    await t.pumpAndSettle();
    expect(motions.last['zoom'], isNot(1));
    expect(t.takeException(), isNull);
  });

  testWidgets('English child forwards wheel zoom without altering parent orientation', (t) async {
    final motions = <Map>[];
    await t.pumpWidget(MaterialApp(home: Scaffold(body: CrystalSync(
        data: sample(1), english: true,
        remoteCamera: const CrystalPose(yaw: 43, pitch: 24, roll: -19).json,
        onMotion: motions.add, onClose: () {}))));
    await t.pumpAndSettle();
    expect(find.text('Fit all'), findsOneWidget);
    expect(find.text('Close'), findsOneWidget);
    expect(find.textContaining('Unit cell'), findsOneWidget);
    await t.sendEventToBinding(PointerScrollEvent(
        position: t.getCenter(find.byKey(const ValueKey('orbit-0'))),
        scrollDelta: const Offset(0,-120)));
    await t.pumpAndSettle();
    expect(motions.single, {'yaw': 43, 'pitch': 24, 'roll': -19, 'zoom': 1.12});
    expect(t.takeException(), isNull);
  });
}
