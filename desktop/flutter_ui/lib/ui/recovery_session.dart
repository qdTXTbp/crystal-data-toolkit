import 'dart:async';
import 'dart:io';

/// The OS releases the lock even if the previous desktop process crashed.
/// A second live window cannot clear the first window's recovery marker.
class RecoverySession {
  RandomAccessFile? _guard;
  File? _marker;
  Timer? _timer;
  bool _running = false;
  bool get owner => _guard != null;
  bool begin(String directory, {required Future<void> Function() tick}) {
    close();
    final prefix = Directory(directory).path;
    final guard = File('$prefix/desktop.lock').openSync(mode: FileMode.append);
    try {
      guard.lockSync(FileLock.exclusive, 0, 1);
    } on FileSystemException {
      guard.closeSync();
      return false;
    }
    _guard = guard;
    final marker = File('$prefix/session.state');
    bool interrupted;
    try {
      interrupted = marker.existsSync() &&
          (marker.lengthSync() != 6 || marker.readAsStringSync() != 'closed');
      marker.writeAsStringSync('open', flush: true);
      _marker = marker;
    } catch (_) {
      close(clean: false);
      rethrow;
    }
    _timer = Timer.periodic(const Duration(minutes: 10), (_) async {
      if (_running) return;
      _running = true;
      try {
        await tick();
      } finally {
        _running = false;
      }
    });
    return interrupted;
  }

  void close({bool clean = true}) {
    _timer?.cancel();
    _timer = null;
    try {
      if (clean) _marker?.writeAsStringSync('closed', flush: true);
    } on FileSystemException {
      /* On failure, preserve the incomplete marker. */
    } finally {
      _marker = null;
      _guard?.closeSync();
      _guard = null;
    }
  }
}
