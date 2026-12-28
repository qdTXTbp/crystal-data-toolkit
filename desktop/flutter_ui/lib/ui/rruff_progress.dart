import 'dart:async';

import 'package:flutter/material.dart';

import '../api.dart';

const rruffSetupPath = '/api/desktop/setup';
const _interval = Duration(milliseconds: 450);

// The first-run dialog may open while a request from the reference panel is
// still in flight. Skip one tick instead of racing or reusing an old reply.
final _readingStatus = Expando<bool>();

Future<Map?> readRruffTask(Api api) async {
  if (_readingStatus[api] == true) return null;
  _readingStatus[api] = true;
  try {
    return await api.postJson(rruffSetupPath, {'action': 'status'}) as Map;
  } finally {
    _readingStatus[api] = null;
  }
}

num _positive(Object? value) =>
    value is num && value.isFinite && value > 0 ? value : 0;

String _size(num bytes) => (bytes / 1048576).toStringAsFixed(2);

String _rate(num bytes) {
  if (bytes >= 1048576) return '${_size(bytes)} MiB/s';
  if (bytes >= 1024) return '${(bytes / 1024).toStringAsFixed(1)} KiB/s';
  return '${bytes.round()} B/s';
}

String _eta(int seconds, bool en) {
  final h = seconds ~/ 3600;
  final m = seconds ~/ 60 % 60;
  final s = seconds % 60;
  final parts = [
    if (h > 0) en ? '$h h' : '$h 小时',
    if (m > 0) en ? '$m min' : '$m 分',
    if (h == 0 && s > 0) en ? '$s s' : '$s 秒',
  ].join(' ');
  return en ? 'About $parts left' : '剩余约 $parts';
}

/// Both installers use the same units and stage semantics. The task retains
/// the last byte counters when the ZIP is being verified or indexed.
class RruffProgress extends StatelessWidget {
  const RruffProgress({super.key, required this.task, required this.english});
  final Map task;
  final bool english;
  String tr(String zh, String en) => english ? en : zh;

  @override
  Widget build(BuildContext context) {
    if (task['state'] != 'running') return const SizedBox.shrink();
    final stage = task['stage'];
    final label = switch (stage) {
      'prepare' => tr('准备', 'Preparing'),
      'download' => tr('正在下载', 'Downloading'),
      'verify' => tr('核对压缩包', 'Verifying ZIP'),
      'index' => tr('建立索引', 'Building index'),
      'copy' => tr('复制文件', 'Copying file'),
      _ => tr('处理中', 'Processing'),
    };
    final download = stage == 'download';
    final received = _positive(task['received']);
    final total = _positive(task['total']);
    final ratio = download && total > 0
        ? (received / total).clamp(0.0, 1.0).toDouble()
        : null;
    final rate = _positive(task['rate_bps']);
    final eta = _positive(task['eta_seconds']).ceil();
    final streams = task['streams'];
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Wrap(
          spacing: 12,
          runSpacing: 2,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            Text(label, style: Theme.of(context).textTheme.titleSmall),
            if (ratio != null) Text('${(100 * ratio).floor()}%'),
            if (download)
              Text(total > 0
                  ? '${_size(received)} / ${_size(total)} MiB'
                  : '${_size(received)} MiB'),
          ]),
      Padding(
          padding: const EdgeInsets.symmetric(vertical: 8),
          child: LinearProgressIndicator(value: ratio, semanticsLabel: label)),
      if (download)
        Wrap(spacing: 12, runSpacing: 4, children: [
          if (rate > 0) Text(_rate(rate)),
          if (rate > 0 && eta > 0 && ratio != null && ratio < 1)
            Text(_eta(eta, english)),
          if (streams == 1) Text(tr('单路', '1 stream')),
          if (streams == 2) Text(tr('双路', '2 streams')),
          if (task['resumed'] == true) Text(tr('断点续传', 'Resumed')),
        ]),
    ]);
  }
}

/// A progress observer, never the owner of the download. Only the original
/// request can declare success or failure, including a local-index repair.
class RruffDownloadWatch extends StatefulWidget {
  const RruffDownloadWatch(
      {super.key,
      required this.api,
      required this.pack,
      required this.english,
      required this.active});
  final Api api;
  final String pack;
  final bool english;
  final bool Function() active;

  @override
  State<RruffDownloadWatch> createState() => _RruffDownloadWatchState();
}

class _RruffDownloadWatchState extends State<RruffDownloadWatch> {
  Timer? _timer;
  Map? _task;
  bool _unavailable = false;

  @override
  void initState() {
    super.initState();
    _schedule();
  }

  void _schedule() => _timer = Timer(_interval, _read);
  bool get _active => mounted && widget.active();

  Future<void> _read() async {
    if (!_active) return;
    if (ModalRoute.of(context)?.isCurrent == false) {
      _schedule();
      return;
    }
    try {
      final status = await readRruffTask(widget.api);
      if (!_active || status == null) return;
      setState(() {
        _unavailable = false;
        _task = status['state'] == 'running' && status['key'] == widget.pack
            ? status
            : null;
      });
    } catch (_) {
      if (_active)
        setState(() {
          _task = null;
          _unavailable = true;
        });
    } finally {
      if (_active) _schedule();
    }
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final task = _task;
    return SingleChildScrollView(
        padding: const EdgeInsets.all(12),
        child: task != null
            ? RruffProgress(task: task, english: widget.english)
            : Text(_unavailable
                ? (widget.english
                    ? 'Progress unavailable. Reconnecting…'
                    : '暂时无法获取进度，正在重新连接…')
                : (widget.english
                    ? 'Checking local package and index…'
                    : '正在核对本机数据包和索引…')));
  }
}
