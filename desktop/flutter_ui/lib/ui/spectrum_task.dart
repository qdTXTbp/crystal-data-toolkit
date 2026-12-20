import 'dart:async';
import 'package:flutter/material.dart';
import '../api.dart';

const _window = '/api/desktop/spectroscopy/window';

class SpectrumCancelled implements Exception {
  @override
  String toString() => '已取消谱图任务。';
}

/// One start request only. Subsequent requests refer to the same server job.
class SpectrumTask {
  SpectrumTask(this.api, this.project, {this.asset, this.changed});
  final Api api;
  final String project;
  final String? asset;
  final VoidCallback? changed;

  bool requested = false;
  String message = '', state = '';
  bool get canCancel => !requested && state == 'running';

  void cancel() {
    requested = true;
  }

  Future<Map> run(String path, Map<String, dynamic> body) async {
    final reply = await api.postJson(path, {
      ...body,
      'project': project,
      if (asset != null) 'asset': asset,
      'background': true,
    });
    return wait(reply as Map);
  }

  Future<Map> wait(Map initial) async {
    final job = initial['job'];
    if (job == null) return initial; // Small files and synchronous services.
    var reply = initial;
    var retries = 0;
    while (true) {
      if (reply['job'] != job) throw const FormatException('谱图任务不匹配。');
      final next = reply['state'];
      if (next == 'failed') throw FormatException(reply['message'] as String);
      if (next == 'cancelled' && reply['result'] == null) {
        throw SpectrumCancelled();
      }
      if (next == 'done' || next == 'cancelled') {
        return reply['result'] as Map;
      }
      if (!const {'running', 'committing', 'cancelling'}.contains(next)) {
        throw const FormatException('谱图任务状态无效，请重新打开项目核对。');
      }
      if (message != reply['message'] || state != next) {
        message = reply['message'] as String;
        state = next;
        changed?.call();
      }
      if (!requested || state != 'running' || retries > 0) {
        await Future<void>.delayed(Duration(milliseconds: retries > 0 ? 350 : 80));
      }
      try {
        reply = await api.postJson(_window, {
          'action': requested && state == 'running' ? 'job_cancel' : 'job_status',
          'job': job,
          'project': project,
          if (asset != null) 'asset': asset,
        }).timeout(const Duration(seconds: 8)) as Map;
        retries = 0;
      } catch (_) {
        if (++retries >= 3) {
          throw const FormatException('无法确认后台任务状态，请重新打开项目核对已有记录，避免重复保存。');
        }
      }
    }
  }
}

class SpectrumImportProgress extends StatefulWidget {
  const SpectrumImportProgress(this.api, this.project, this.initial, {super.key})
      : asset = null;
  const SpectrumImportProgress.save(
      this.api, this.project, String source, Map<String, dynamic> request,
      {super.key})
      : initial = request,
        asset = source;
  final Api api;
  final String project;
  final String? asset;
  final Map initial;
  @override
  State<SpectrumImportProgress> createState() => _ImportState();
}

class _ImportState extends State<SpectrumImportProgress> {
  late final SpectrumTask task;
  String? error;

  @override
  void initState() {
    super.initState();
    task = SpectrumTask(widget.api, widget.project, asset: widget.asset, changed: () {
      if (mounted) setState(() {});
    });
    final initial = widget.initial;
    WidgetsBinding.instance.addPostFrameCallback((_) async {
      try {
        // An import already has a job ID. Even if detached, send cancellation.
        if (!mounted && task.asset != null) return;
        final result = task.asset == null
            ? await task.wait(initial)
            : await task.run(_window, Map<String, dynamic>.from(initial));
        if (mounted) Navigator.pop(context, result);
      } on SpectrumCancelled {
        if (mounted) Navigator.pop(context);
      } catch (e) {
        if (mounted) setState(() => error = e.toString());
      }
    });
  }

  @override
  void dispose() {
    task.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => PopScope(
      canPop: false,
      child: AlertDialog(
        title: Text(widget.asset == null
            ? '导入谱图'
            : widget.initial['action'] == 'derive'
                ? '派生分析曲线'
                : '保存统计并导出'),
        scrollable: true,
        content: Column(mainAxisSize: MainAxisSize.min, children: [
          if (error == null) const LinearProgressIndicator(),
          const SizedBox(height: 12),
          Text(error ?? (task.requested && task.state != 'committing'
              ? '正在取消并清理'
              : task.message)),
          if (widget.asset == null)
            const Text('逐文件保存。取消后，已经归档的文件会保留。')
          else if (error == null)
            const Text('开始保存后请等待结果，避免重复提交。'),
        ]),
        actions: [
          if (error == null)
            TextButton(
              onPressed: task.canCancel ? () => setState(task.cancel) : null,
              child: Text(widget.asset == null ? '取消导入' : '取消谱图任务'),
            )
          else
            TextButton(onPressed: () => Navigator.pop(context), child: const Text('关闭')),
        ],
      ));
}
