import 'dart:io';

import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/crystal_snapshot.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

// Runs in the same writer isolate as the save. All competing operations have
// their own native handles. This is the window in which the old code reopened
// an empty file by name, allowing replacement or truncation.
void _contest(String path) {
  void mustFail(void Function() attempt) {
    try {
      attempt();
    } on FileSystemException {
      return;
    }
    throw StateError('A second handle changed the active snapshot');
  }

  final output = File(path);
  mustFail(() => output.renameSync('$path.moved'));
  mustFail(() => output.writeAsStringSync('competing writer'));
  mustFail(() => output.deleteSync());
}

void _interrupt(String path) {
  _contest(path);
  throw StateError('synthetic write interruption');
}

void main() {
  final binding = TestWidgetsFlutterBinding.ensureInitialized();
  final messenger = binding.defaultBinaryMessenger;
  const channel = MethodChannel('crystal/workspace');
  final block = Uint8List.fromList(List<int>.generate(131089, (i) => i % 251));
  late Directory dir;
  late File output;
  late int requests;
  String? selected;

  setUp(() {
    dir = Directory('build').createTempSync('crystal-snapshot-').absolute;
    output = File.fromUri(dir.uri.resolve('晶胞-视角 α 𫟷.PNG'));
    selected = output.path;
    requests = 0;
    messenger.setMockMethodCallHandler(channel, (call) async {
      expect(call.method, 'saveView');
      expect(call.arguments, isNull);
      requests++;
      return selected;
    });
  });

  tearDown(() {
    messenger.setMockMethodCallHandler(channel, null);
    dir.deleteSync(recursive: true);
  });

  test('cancel and name collisions never touch an existing file', () async {
    output.writeAsStringSync('keep');
    for (final choice in <String?>[null, '']) {
      selected = choice;
      await expectLater(chooseCrystalSnapshotDestination(block),
          throwsA(isA<ExportCancelled>()));
    }
    selected = output.path;
    await expectLater(
        chooseCrystalSnapshotDestination(block), throwsFormatException);
    selected = output.path + ':stream';
    await expectLater(
        chooseCrystalSnapshotDestination(block), throwsFormatException);
    expect(requests, 4);
    expect(output.readAsStringSync(), 'keep');
    expect(dir.listSync(), hasLength(1));
  }, skip: !Platform.isWindows);

  test('one exclusive handle covers every block, including Unicode targets',
      () async {
    final result = await chooseCrystalSnapshotDestination(block,
        afterFirstWrite: _contest);
    expect(result, output.path);
    expect(requests, 1);
    expect(output.readAsBytesSync(), orderedEquals(block));
    expect(dir.listSync(), hasLength(1));
  }, skip: !Platform.isWindows);

  test('on interruption remove only the unfinished file, then allow retry',
      () async {
    final other = File.fromUri(dir.uri.resolve('other.png'))
      ..writeAsStringSync('keep');
    selected = File.fromUri(dir.uri.resolve('retry')).path;
    await expectLater(
        chooseCrystalSnapshotDestination(block, afterFirstWrite: _interrupt),
        throwsA(isA<StateError>().having(
            (e) => e.message, 'cause', 'synthetic write interruption')));
    expect(dir.listSync().map((e) => e.path), [other.path]);
    expect(other.readAsStringSync(), 'keep');
    final saved = await chooseCrystalSnapshotDestination(block);
    expect(saved, '$selected.png');
    expect(File(saved).readAsBytesSync(), orderedEquals(block));
    expect(requests, 2);
  }, skip: !Platform.isWindows);

  test('two simultaneous save confirmations yield only one complete file',
      () async {
    Future<bool> save(Uint8List payload) async {
      try {
        await chooseCrystalSnapshotDestination(payload);
        return true;
      } on FormatException {
        return false;
      }
    }

    final second = Uint8List(204137)..fillRange(0, 204137, 37);
    final result = await Future.wait([save(block), save(second)]);
    expect(result.where((ok) => ok), hasLength(1));
    expect(requests, 2);
    expect(
        output.readAsBytesSync(), orderedEquals(result.first ? block : second));
    expect(dir.listSync(), hasLength(1));
  }, skip: !Platform.isWindows);
}
