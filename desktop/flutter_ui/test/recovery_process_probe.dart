// Run with the standalone Windows Dart executable, outside the widget test VM.
import 'dart:io';
import '../lib/ui/recovery_session.dart';

void check(bool value, String what) {
  if (!value) throw StateError(what);
}

Future<void> idle() async {}

void main(List<String> args) {
  final s = RecoverySession();
  if (args.isNotEmpty) {
    final unclean = s.begin(Directory.current.path, tick: idle);
    if (args.single == 'competing') {
      if (s.owner || unclean) exit(2);
      exit(0);
    }
    if (args.single == 'unclean' && s.owner && !unclean) exit(42);
    exit(1);
  }
  if (!Platform.isWindows) throw UnsupportedError('Requires Windows');
  final build = Directory.fromUri(Platform.script.resolve('../build/'));
  final dir = build.createTempSync('recovery-probe-');
  int child(String mode) => Process.runSync(
          Platform.resolvedExecutable, [Platform.script.toFilePath(), mode],
          workingDirectory: dir.path)
      .exitCode;
  try {
    check(!s.begin(dir.path, tick: idle) && s.owner, 'first session');
    check(child('competing') == 0, 'two owners');
    s.close();
    check(child('unclean') == 42, 'unexpected child state');
    check(s.begin(dir.path, tick: idle) && s.owner, 'abrupt exit not detected');
    s.close();
    check(
        !s.begin(dir.path, tick: idle) && s.owner, 'normal exit misidentified');
    stdout.writeln(
        'PASS: owner, concurrent instance, abrupt exit, recovery, clean exit');
  } finally {
    s.close();
    dir.deleteSync(recursive: true);
  }
}
