import 'dart:async';
import 'package:flutter/material.dart';
import '../api.dart';

Future<Map> updateRequest(Api api, String action,
        [Map<String, dynamic> extra = const {}]) async =>
    await api.postJson('/api/desktop/updates', {'action': action, ...extra})
        as Map;

class UpdateDialog extends StatefulWidget {
  const UpdateDialog({super.key, required this.api, this.onVersion});
  final Api api;
  final ValueChanged<String?>? onVersion;
  @override
  State<UpdateDialog> createState() => _UpdateDialogState();
}

class _UpdateDialogState extends State<UpdateDialog> {
  Timer? polling;
  Map info = {};
  bool busy = false;
  String source = 'auto';
  String? error;
  int pollFailures = 0;
  static String mb(num size) => '${(size / 1048576).toStringAsFixed(1)} MiB';
  @override
  void initState() {
    super.initState();
    unawaited(send('status', initial: true));
  }

  @override
  void dispose() {
    polling?.cancel();
    super.dispose();
  }

  Future<void> send(String action,
      {Map<String, dynamic> extra = const {}, bool initial = false}) async {
    if (busy) return;
    polling?.cancel();
    setState(() {
      busy = true;
      error = null;
    });
    bool check = false;
    try {
      final request = updateRequest(widget.api, action, extra);
      final next = action == 'status'
          ? await request.timeout(const Duration(seconds: 5))
          : await request;
      if (!mounted) return;
      pollFailures = 0;
      info = next;
      final transferring = info['task']['state'] == 'downloading';
      if (info['checking'] == true || transferring) {
        polling =
            Timer(const Duration(milliseconds: 450), () => send('status'));
      } else if (initial &&
          info['task']['state'] == 'idle' &&
          info['release'] == null) {
        check = true;
      }
      if (info['checking'] != true) {
        final tag = info['release']?['tag'];
        widget.onVersion?.call(info['available'] == true ? tag : null);
      }
    } catch (e) {
      if (!mounted) return;
      error = e.toString();
      if (action == 'folder' || action == 'verify') {
        // Invalidate the previous success indicator while the service confirms
        // whether the file is still safe. Never retry an open-folder command.
        info = {
          ...info,
          'task': {'state': 'unknown'}
        };
        try {
          info = await updateRequest(widget.api, 'status')
              .timeout(const Duration(seconds: 5));
        } catch (_) {
          // Keep the original error. The next action must be user initiated.
        }
        return;
      }
      // A lost reply does not mean the download stopped. Only repeat local
      // status reads, never replay a download, cancel or external check.
      if (info['checking'] == true ||
          info['task']?['state'] == 'downloading' ||
          action == 'download' && e is! ApiError ||
          action == 'status' && pollFailures > 0) {
        pollFailures++;
        if (pollFailures <= 3) {
          polling =
              Timer(Duration(seconds: pollFailures), () => send('status'));
        }
        error =
            polling?.isActive == true ? '更新进度暂时不可用，正在重新连接。' : '无法读取更新进度，请刷新状态。';
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
    if (mounted && check) await send('check');
  }

  @override
  Widget build(BuildContext context) {
    final task = info['task'] as Map? ?? {};
    final running = task['state'] == 'downloading';
    final release = info['release'];
    final packages = release?['packages'] as Map? ?? {};
    final waiting = busy || info['checking'] == true;
    final failure = error ?? info['error'] ?? task['error'];
    final theme = Theme.of(context);
    final last = info['last'] as int? ?? 0;
    return AlertDialog(
        title: const Text('软件更新'),
        content: SizedBox(
            width: 510,
            child: SingleChildScrollView(
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    mainAxisSize: MainAxisSize.min,
                    children: [
                  Text('晶体数据处理工具 · 当前版本 ${info["current"] ?? "…"}',
                      style: theme.textTheme.titleMedium),
                  const SizedBox(height: 6),
                  const Text('从 GitHub Releases 获取正式版，仅查询公开发布信息。下载后由你决定何时安装。'),
                  SwitchListTile(
                      contentPadding: EdgeInsets.zero,
                      title: const Text('启动时自动检查更新'),
                      subtitle: const Text('每天最多自动检查一次，不自动下载。'),
                      value: info['auto'] == true,
                      onChanged: waiting || info.isEmpty
                          ? null
                          : (v) => send('configure', extra: {'auto': v})),
                  const Divider(),
                  if (waiting && !running) const LinearProgressIndicator(),
                  if (last > 0)
                    Text(
                        '上次成功检查 · ${DateTime.fromMillisecondsSinceEpoch(last * 1000).toString().substring(0, 16)}'),
                  if (failure != null)
                    SelectableText(failure,
                        style: TextStyle(color: theme.colorScheme.error)),
                  if (pollFailures > 0)
                    TextButton.icon(
                        onPressed: busy ? null : () => send('status'),
                        icon: const Icon(Icons.refresh),
                        label: const Text('刷新状态')),
                  if (release != null && info['error'] == null) ...[
                    const SizedBox(height: 8),
                    Text(
                        info['available'] == true
                            ? '发现新版本 ${release["tag"]}'
                            : '无需更新 · 最新正式版 ${release["tag"]}',
                        style: theme.textTheme.titleMedium),
                    if (info['available'] == true &&
                        !running &&
                        pollFailures == 0) ...[
                      if (packages.isNotEmpty)
                        DropdownButton<String>(
                            value: source,
                            isExpanded: true,
                            items: const [
                              DropdownMenuItem(
                                  value: 'auto',
                                  child: Text('自动 · GitHub 连接失败后改用 CNB')),
                              DropdownMenuItem(
                                  value: 'github',
                                  child: Text('下载源 · GitHub Releases')),
                              DropdownMenuItem(
                                  value: 'cnb',
                                  child: Text('下载源 · CNB Releases')),
                            ],
                            onChanged: waiting
                                ? null
                                : (v) => setState(() => source = v!)),
                      if (packages.isEmpty)
                        const Text('此版本暂无可验证的 Windows 软件包。'),
                      for (final kind in const ['setup', 'portable'])
                        if (packages[kind] case final Map asset)
                          ListTile(
                              contentPadding: EdgeInsets.zero,
                              title: Text(
                                  kind == 'setup' ? '安装包 · EXE' : '绿色版 · ZIP'),
                              subtitle: Text(mb(asset['size'])),
                              trailing: FilledButton.tonalIcon(
                                  icon: const Icon(Icons.download_outlined),
                                  label: const Text('下载'),
                                  onPressed: waiting
                                      ? null
                                      : () => send('download', extra: {
                                            'kind': kind,
                                            'source': source,
                                            'tag': release['tag']
                                          }))),
                    ]
                  ],
                  if (running) ...[
                    const SizedBox(height: 16),
                    LinearProgressIndicator(
                        value: task['received'] / task['total']),
                    Text(
                        '${task["tag"]} · ${mb(task["received"])} / ${mb(task["total"])}'),
                    Text(task['verifying'] == true
                        ? '下载数据已接收，正在复核本地文件大小和 SHA-256。'
                        : '正在从 ${task["source"] == "cnb" ? "CNB" : "GitHub"} 下载。关闭此窗口后下载继续，退出程序会中断下载。'),
                    TextButton(
                        onPressed: busy || task['cancelling'] == true
                            ? null
                            : () => send('cancel'),
                        child: Text(
                            task['cancelling'] == true ? '正在取消并清理下载…' : '取消下载'))
                  ],
                  if (task['state'] == 'cancelled') const Text('已取消下载。'),
                  if (task['state'] == 'downloaded') ...[
                    const Divider(),
                    Text('${task["tag"]} · 下载完成 · 大小与 SHA-256 均已核对'),
                    SelectableText(task['path']),
                    SelectableText('SHA-256  ${task["sha256"]}',
                        style: theme.textTheme.bodySmall),
                    const Text('请先保存工作并退出程序。绿色版请解压到新目录，保留原工具数据。'),
                    if (task['rechecked'] case final int seconds)
                      Text(
                          '本地复核通过 · ${DateTime.fromMillisecondsSinceEpoch(seconds * 1000).toString().substring(0, 19)}'),
                    Wrap(spacing: 8, children: [
                      TextButton.icon(
                          onPressed: busy ? null : () => send('verify'),
                          icon: const Icon(Icons.verified_outlined),
                          label: const Text('重新校验文件')),
                      TextButton.icon(
                          onPressed: busy ? null : () => send('folder'),
                          icon: const Icon(Icons.folder_open),
                          label: const Text('打开下载目录'))
                    ])
                  ]
                ]))),
        actions: [
          OutlinedButton(
              onPressed: waiting || running ? null : () => send('check'),
              child: const Text('检查更新')),
          TextButton(
              onPressed: () => Navigator.pop(context), child: const Text('关闭'))
        ]);
  }
}
