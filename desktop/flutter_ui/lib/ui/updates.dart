import 'dart:async';
import 'package:flutter/material.dart';
import '../api.dart';

Future<Map> updateRequest(Api api, String action,
        [Map<String, dynamic> extra = const {}]) async =>
    await api.postJson('/api/desktop/updates', {'action': action, ...extra})
        as Map;

class UpdateDialog extends StatefulWidget {
  const UpdateDialog({
    super.key,
    required this.api,
    this.onVersion,
    this.english = false,
  });
  final bool english;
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
  String tr(String zh, String en) => widget.english ? en : zh;

  static String fileSize(num bytes) {
    if (bytes < 1024) return '$bytes B';
    if (bytes < 1048576) return '${(bytes / 1024).toStringAsFixed(1)} KiB';
    return '${(bytes / 1048576).toStringAsFixed(1)} MiB';
  }

  // The local service currently returns messages in Chinese. Keep HTTP
  // codes and distinguish a rejected package from a failed update check.
  String failureText(String value) {
    if (!widget.english || !RegExp(r'[\u4e00-\u9fff]').hasMatch(value)) {
      return value;
    }
    final http = RegExp(r'HTTP \d{3}').firstMatch(value)?.group(0);
    final cleanup = value.contains('未能清理临时文件');
    final message = switch (value) {
      _ when value.contains('Zone.Identifier') =>
        'The Windows download marker (Zone.Identifier) is missing or invalid. '
            'Check folder permissions and support for alternate data streams. Download again.',
      _ when value.contains('已丢弃') =>
        'The file size or SHA-256 did not match. The download was rejected.',
      _ when value.contains('SHA-256') =>
        'SHA-256 verification failed. Do not use this file. Download it again.',
      _ when value.contains('大小已改变') =>
        'The file size changed. Do not use this file. Download it again.',
      _ when value.contains('下载文件已移动') =>
        'The file moved or cannot be read. Download it again.',
      _ when value.contains('GitHub') =>
        'Cannot reach GitHub. Check your connection and try again.',
      _ when value.contains('发布信息') =>
        'Invalid release information. The latest version could not be confirmed.',
      _ when value.contains('上次更新检查') =>
        'The last check did not finish. Check for updates again.',
      _ when value.contains('下载失败') || value.contains('文件写入失败') =>
        'Download failed. Check your connection, folder permissions and free space, or try another source.',
      _ when value.contains('请先检查新版本') =>
        'Check for updates again and choose a package with verification details.',
      _ when value.contains('正在检查或下载') =>
        'An update check or download is in progress.',
      _ when value.contains('检查偏好') => 'Could not save your update preference.',
      _ when value.contains('下载任务已变化') =>
        'The download changed. Refresh the status and try again.',
      _ when value.contains('请先完成下载') => 'Finish the download first.',
      _ when value.contains('无效下载源') => 'Select a valid download source.',
      _ => 'Update action failed. Please try again.',
    };
    return [
      if (http != null) http,
      message,
      if (cleanup)
        'Could not remove temporary files. Check the download folder.',
    ].join(' ');
  }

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
        error = polling?.isActive == true
            ? tr('更新进度暂时不可用，正在重新连接。', 'Progress unavailable. Reconnecting…')
            : tr(
                '无法读取更新进度，请刷新状态。', 'Progress unavailable. Refresh the status.');
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
    if (mounted && check) await send('check');
  }

  Widget packageOption({
    required String kind,
    required Map asset,
    required String tag,
    required bool waiting,
  }) {
    final setup = kind == 'setup';
    final label = setup ? tr('安装包', 'installer') : tr('绿色版', 'portable ZIP');
    final verb = tr('下载', 'Download');
    final size = fileSize(asset['size']);
    return Padding(
      padding: const EdgeInsets.only(top: 10),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (asset['name'] case final String name) SelectableText(name),
          SizedBox(
            width: double.infinity,
            child: Wrap(
              alignment: WrapAlignment.spaceBetween,
              crossAxisAlignment: WrapCrossAlignment.center,
              spacing: 8,
              children: [
                Text('${setup ? "EXE" : "ZIP"} · $size'),
                FilledButton.tonalIcon(
                  icon: const Icon(Icons.download_outlined),
                  label: Semantics(
                    label: tr('$verb$label', '$verb $label'),
                    excludeSemantics: true,
                    child: Wrap(
                      spacing: widget.english ? 4 : 0,
                      children: [Text(verb), Text(label)],
                    ),
                  ),
                  onPressed: waiting
                      ? null
                      : () => send('download', extra: {
                            'kind': kind,
                            'source': source,
                            'tag': tag,
                          }),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget packageChoices(Map release, bool waiting) {
    final packages = release['packages'] as Map? ?? {};
    if (packages.isEmpty) {
      return Text(tr('此版本暂无可验证的 Windows 软件包。',
          'No verifiable Windows package is available for this release.'));
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Semantics(
          label: tr('下载源', 'Download source'),
          child: DropdownButton<String>(
            value: source,
            isExpanded: true,
            itemHeight: null,
            items: [
              DropdownMenuItem(
                  value: 'auto',
                  child: Text(tr('自动 · GitHub 连接失败后改用 CNB',
                      'Auto · CNB if GitHub fails'))),
              DropdownMenuItem(
                  value: 'github',
                  child: Text(
                      tr('下载源 · GitHub Releases', 'Source · GitHub Releases'))),
              DropdownMenuItem(
                  value: 'cnb',
                  child:
                      Text(tr('下载源 · CNB Releases', 'Source · CNB Releases'))),
            ],
            onChanged: waiting ? null : (v) => setState(() => source = v!),
          ),
        ),
        Text(tr('下载后自动核验文件大小和 SHA-256。',
            'File size and SHA-256 are checked after download.')),
        for (final kind in const ['setup', 'portable'])
          if (packages[kind] case final Map asset)
            packageOption(
              kind: kind,
              asset: asset,
              tag: release['tag'],
              waiting: waiting,
            ),
        if (packages.values.any((a) => a['sha256'] != null))
          ExpansionTile(
            tilePadding: EdgeInsets.zero,
            title: Text(tr('查看发布版 SHA-256', 'Published SHA-256 hashes')),
            expandedCrossAxisAlignment: CrossAxisAlignment.start,
            children: [
              for (final kind in const ['setup', 'portable'])
                if (packages[kind]?['sha256'] case final String digest)
                  SelectableText('${kind == "setup" ? "EXE" : "ZIP"}  $digest'),
            ],
          ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    final task = info['task'] as Map? ?? {};
    final running = task['state'] == 'downloading';
    final release = info['release'];
    final waiting = busy || info['checking'] == true;
    final failure = error ?? info['error'] ?? task['error'];
    final theme = Theme.of(context);
    final last = info['last'] as int? ?? 0;
    final narrow = MediaQuery.sizeOf(context).width < 560;
    final current = info['current'] ?? '…';
    final provider = task['source'] == 'cnb' ? 'CNB' : 'GitHub';
    final ready = task['state'] == 'downloaded';
    return AlertDialog(
      insetPadding:
          EdgeInsets.symmetric(horizontal: narrow ? 12 : 40, vertical: 20),
      title: Text(tr('软件更新', 'Software updates')),
      content: SizedBox(
        width: 510,
        child: SingleChildScrollView(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                  tr('晶体数据处理工具 · 当前版本 $current',
                      'Crystal Data Toolkit · Current version $current'),
                  style: theme.textTheme.titleMedium),
              const SizedBox(height: 6),
              Text(tr('仅查询 GitHub 公开正式版。下载和安装由你决定。',
                  'Checks public, stable releases on GitHub. You choose when to download and install.')),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: Text(tr('启动时自动检查更新', 'Check at startup')),
                subtitle: Text(tr('每天最多自动检查一次，不自动下载。',
                    'At most once a day. No automatic downloads.')),
                value: info['auto'] == true,
                onChanged: waiting || info.isEmpty
                    ? null
                    : (v) => send('configure', extra: {'auto': v}),
              ),
              const Divider(),
              if (waiting && !running) const LinearProgressIndicator(),
              if (last > 0)
                Text(
                    '${tr("上次成功检查", "Last successful check")} · ${DateTime.fromMillisecondsSinceEpoch(last * 1000).toString().substring(0, 16)}'),
              if (failure != null)
                SelectableText(failureText(failure.toString()),
                    style: TextStyle(color: theme.colorScheme.error)),
              if (pollFailures > 0)
                TextButton.icon(
                  onPressed: busy ? null : () => send('status'),
                  icon: const Icon(Icons.refresh),
                  label: Text(tr('刷新状态', 'Refresh status')),
                ),
              if (running) ...[
                const SizedBox(height: 16),
                LinearProgressIndicator(
                    value: task['received'] / task['total']),
                if (release?['tag'] == task['tag'])
                  if (release?['packages']?[task['kind']]?['name']
                      case final String name)
                    Text(name),
                Text(
                    '${task["tag"]} · ${fileSize(task["received"])} / ${fileSize(task["total"])}'),
                Text(task['verifying'] == true
                    ? tr('下载数据已接收，正在复核本地文件大小和 SHA-256。',
                        'Checking the downloaded file size and SHA-256.')
                    : tr('正在从 $provider 下载。关闭此窗口后下载继续，退出程序会中断下载。',
                        'Downloading from $provider. You can close this window. Quitting the app stops the download.')),
                TextButton(
                  onPressed: busy || task['cancelling'] == true
                      ? null
                      : () => send('cancel'),
                  child: Text(task['cancelling'] == true
                      ? tr('正在取消并清理下载…', 'Cancelling and cleaning up…')
                      : tr('取消下载', 'Cancel download')),
                ),
              ],
              if (task['state'] == 'cancelled')
                Text(tr('已取消下载。', 'Download cancelled.')),
              if (ready) ...[
                Text(
                    '${task["tag"]} · ${tr("下载完成 · 大小与 SHA-256 均已核对", "Download complete · File size and SHA-256 verified")}'),
                SelectableText(task['path']),
                if (task['total'] case final num total) Text(fileSize(total)),
                SelectableText('SHA-256  ${task["sha256"]}',
                    style: theme.textTheme.bodySmall),
                Text(task['kind'] == 'setup'
                    ? tr('请先保存工作并退出程序，再运行安装包。',
                        'Save your work and quit the app before running the installer.')
                    : tr('请先保存工作并退出程序。绿色版请解压到新目录，保留原工具数据。',
                        'Save your work and quit the app first. Extract the portable ZIP to a new folder to keep your existing data.')),
                if (task['rechecked'] case final int seconds)
                  Text(
                      '${tr("本地复核通过", "Local verification passed")} · ${DateTime.fromMillisecondsSinceEpoch(seconds * 1000).toString().substring(0, 19)}'),
                Wrap(spacing: 8, children: [
                  TextButton.icon(
                    onPressed: busy ? null : () => send('verify'),
                    icon: const Icon(Icons.verified_outlined),
                    label: Text(tr('重新校验文件', 'Verify again')),
                  ),
                  TextButton.icon(
                    onPressed: busy ? null : () => send('folder'),
                    icon: const Icon(Icons.folder_open),
                    label: Text(tr('打开下载目录', 'Open download folder')),
                  ),
                ]),
              ],
              if (!running && release != null && info['error'] == null) ...[
                const SizedBox(height: 8),
                if (ready &&
                    task['tag'] == release['tag'] &&
                    info['available'] == true &&
                    pollFailures == 0)
                  ExpansionTile(
                    tilePadding: EdgeInsets.zero,
                    title: Text(tr('重新下载或选择其他包',
                        'Download again or choose another package')),
                    children: [packageChoices(release, waiting)],
                  )
                else ...[
                  Text(
                      info['available'] == true
                          ? tr('发现新版本 ${release["tag"]}',
                              'New version ${release["tag"]}')
                          : tr('无需更新 · 最新正式版 ${release["tag"]}',
                              'Up to date · Latest release ${release["tag"]}'),
                      style: theme.textTheme.titleMedium),
                  if (info['available'] == true && pollFailures == 0)
                    packageChoices(release, waiting),
                ]
              ],
            ],
          ),
        ),
      ),
      actions: [
        OutlinedButton(
          onPressed: waiting || running ? null : () => send('check'),
          child: Text(tr('检查更新', 'Check for updates')),
        ),
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: Text(tr('关闭', 'Close')),
        ),
      ],
    );
  }
}
