import '../api.dart';

/// One cancellation handle per in-flight volume operation. An HTTP request
/// returning "cancelling" is not completion. Always await the original reply.
class VolumeRun {
  VolumeRun(this.api, this.target, this.intent, {this.result});
  final Api api;
  final Map<String, dynamic> target;
  final String intent;
  final String? result;
  static const endpoint = '/api/desktop/research';
  static bool supports(Object? operation) =>
      operation == 'spectral_volume' || operation == 'reciprocal_volume';

  String? _token;
  bool _started = false;
  bool stopping = false;
  bool get started => _started;
  bool _completed = false;

  Future<void> cancel() async {
    if (_completed || stopping) return;
    stopping = true;
    if (_token == null) return;
    await _notify();
  }

  Future<void> _notify() async {
    try {
      await api.postJson(
          endpoint, {...target, 'action': 'cancel', 'run_id': _token});
    } catch (_) {
      // A window can close its client while the server is finishing. Preserve
      // the original request's outcome, including a successful late commit.
    }
  }

  Future<dynamic> post(String path, Map<String, dynamic> body,
      {void Function()? onStart}) async {
    if (_started) throw StateError('Volume run already used');
    _started = true;
    try {
      onStart?.call();
      final handle = await api.postJson(endpoint, {
        ...target,
        'action': 'reserve',
        'intent': intent,
        if (result != null) 'result': result,
      });
      _token = handle['run_id'] as String;
      if (stopping) {
        await _notify();
        throw const VolumeStopped();
      }
      try {
        return await api.postJson(path, {...body, 'run_id': _token});
      } catch (e) {
        if (stopping &&
            (e.toString().contains('体数据任务已取消') ||
                e.toString().contains('体数据任务已结束或与当前对象不符'))) {
          throw const VolumeStopped();
        }
        rethrow;
      }
    } finally {
      _completed = true;
    }
  }
}

class VolumeStopped implements Exception {
  const VolumeStopped();
  @override
  String toString() => '体数据任务已取消。';
}
