import 'package:flutter/material.dart';

import '../api.dart';

typedef ReconnectedData = ({Map<String, dynamic> state, String? switchedTo});

/// The startup page and the in-session directory picker share the same checks.
/// A path selected in the native picker is only a proposal until confirmed.
class DataRecovery extends StatefulWidget {
  const DataRecovery(
      {super.key,
      required this.api,
      required this.directory,
      required this.onReady,
      this.english = false,
      this.onClose});

  final Api api;
  final Map directory;
  final bool english;
  final ValueChanged<ReconnectedData> onReady;
  final VoidCallback? onClose;

  @override
  State<DataRecovery> createState() => _DataRecoveryState();
}

class _DataRecoveryState extends State<DataRecovery> {
  late Map directory = widget.directory;
  late bool english = widget.english;
  String? candidate, switchedTo, error;
  bool busy = false;
  bool get unavailable => directory['available'] == false;
  bool get canChange =>
      directory['override'] != true &&
      (directory['can_change'] == true ||
          (!unavailable && directory['can_change'] == null));
  String tr(String zh, String en) => english ? en : zh;

  String get instruction => switch (directory['code']) {
        'checking' => tr('目录已切换，请重试以载入新目录。',
            'Folder switched. Retry to load the new workspace.'),
        'unwritable' => tr('请检查文件夹的读写权限和磁盘剩余空间，然后重试。',
            'Check folder permissions and free disk space, then retry.'),
        'settings' => tr('请检查数据目录设置文件及其访问权限，然后重试。',
            'Check the data directory settings file and its permissions, then retry.'),
        'invalid' => tr('请确认配置的路径指向已有文件夹，然后重试。',
            'Check that the configured path points to an existing folder, then retry.'),
        _ => tr('请重新连接数据盘，确认原盘符和文件夹可用，然后重试。',
            'Reconnect the drive, check its drive letter and folder, then retry.'),
      };

  Future<void> work(Future<void> Function() action) async {
    if (busy) return;
    setState(() {
      busy = true;
      error = null;
    });
    try {
      await action();
    } catch (e) {
      if (mounted) setState(() => error = e.toString());
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> choose() async {
    final result = await widget.api.getJson('/api/pick?kind=dir');
    final paths = result['paths'] as List?;
    if (!mounted || paths == null || paths.isEmpty) return;
    final path = paths.first as String;
    if (path.trim().isNotEmpty) setState(() => candidate = path);
  }

  Future<void> confirm() async {
    final path = candidate;
    if (!canChange || path == null) return;
    final reply =
        await widget.api.postJson('/api/desktop/data', {'path': path}) as Map;
    if (!mounted) return;
    if (reply['available'] == false || reply['error'] != null) {
      throw ApiError((reply['error'] ??
              reply['reason'] ??
              tr('无法切换数据目录。', 'Could not switch folders.'))
          .toString());
    }
    // A committed switch must not be repeated if refreshing state fails.
    switchedTo = reply['path'] as String? ?? path;
    candidate = null;
    directory = {
      'path': switchedTo,
      'available': false,
      'can_change': false,
      'code': 'checking'
    };
    await retry();
  }

  Future<void> retry() async {
    final state = await widget.api
        .getJson('/api/state')
        .timeout(const Duration(seconds: 12)) as Map<String, dynamic>;
    if (!mounted) return;
    if (state['data_issue'] != null) {
      setState(() {
        directory = state['data_issue'] as Map;
        error = tr('目录仍不可用，请检查后重试。',
            'Folder still unavailable. Check the path and retry.');
      });
      return;
    }
    if (state['files'] is! List) {
      throw ApiError(
          tr('无法读取工作台状态，请重试。', 'Could not load the workspace. Please retry.'));
    }
    widget.onReady((state: state, switchedTo: switchedTo));
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    final canClose = widget.onClose != null &&
        !busy &&
        switchedTo == null &&
        candidate == null;
    final reason = directory['reason']?.toString() ?? '';
    final path = directory['path']?.toString() ?? '';
    Widget folder(String label, String value) => Container(
        margin: const EdgeInsets.symmetric(vertical: 10),
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
            color: colors.primaryContainer,
            borderRadius: BorderRadius.circular(12)),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(label,
              style: theme.textTheme.labelLarge
                  ?.copyWith(color: colors.onPrimaryContainer)),
          const SizedBox(height: 4),
          SelectableText(value,
              style: TextStyle(color: colors.onPrimaryContainer)),
        ]));

    return PopScope(
        canPop: canClose,
        child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 560),
            child: SingleChildScrollView(
                padding: const EdgeInsets.all(20),
                child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Row(children: [
                        Icon(Icons.storage_outlined, color: colors.primary),
                        const SizedBox(width: 10),
                        Expanded(
                            child: Text(
                                unavailable
                                    ? tr('数据目录不可用', 'Data folder unavailable')
                                    : tr('数据目录', 'Data directory'),
                                style: theme.textTheme.titleLarge)),
                        TextButton(
                            onPressed: busy
                                ? null
                                : () => setState(() => english = !english),
                            child: Text(tr('English', '中文'))),
                      ]),
                      if (path.isNotEmpty)
                        folder(tr('当前目录', 'Current folder'), path),
                      if (candidate != null) ...[
                        folder(tr('将切换至', 'Switch to'), candidate!),
                        Text(tr('只切换工作台使用的数据目录，不会搬移或删除文件。新目录中的样品和项目将取代当前列表。',
                            'This only changes the active folder. No files are moved or deleted. The workspace will show the samples and projects in the selected folder.')),
                      ] else ...[
                        if (unavailable) ...[
                          if (reason.isNotEmpty && !english) Text(reason),
                          Text(instruction),
                        ],
                        if (directory['override'] == true)
                          Text(tr(
                              '目录由 CRYSTAL_DATA_ROOT 指定。若需更改，请修改该环境变量后重新启动。',
                              'CRYSTAL_DATA_ROOT sets this folder. To change it, edit the environment variable and restart the app.')),
                      ],
                      if (error != null)
                        Padding(
                            padding: const EdgeInsets.only(top: 12),
                            child: Text(error!,
                                style: TextStyle(color: colors.error))),
                      const SizedBox(height: 16),
                      if (busy) const LinearProgressIndicator(),
                      Wrap(
                          alignment: WrapAlignment.end,
                          spacing: 8,
                          runSpacing: 8,
                          children: [
                            if (candidate != null) ...[
                              TextButton(
                                  onPressed: busy
                                      ? null
                                      : () => setState(() {
                                            candidate = null;
                                            error = null;
                                          }),
                                  child: Text(tr('取消', 'Cancel'))),
                              FilledButton(
                                  onPressed: busy ? null : () => work(confirm),
                                  child: Text(tr('确认切换', 'Confirm switch'))),
                            ] else ...[
                              if (widget.onClose != null && switchedTo == null)
                                TextButton(
                                    onPressed: canClose ? widget.onClose : null,
                                    child: Text(tr('关闭', 'Close'))),
                              if (canChange)
                                OutlinedButton.icon(
                                    onPressed: busy ? null : () => work(choose),
                                    icon:
                                        const Icon(Icons.folder_open_outlined),
                                    label: Text(tr(
                                        '选择已有数据目录', 'Select existing folder'))),
                              if (unavailable)
                                FilledButton.icon(
                                    onPressed: busy ? null : () => work(retry),
                                    icon: const Icon(Icons.refresh),
                                    label: Text(tr('重试', 'Retry'))),
                            ],
                          ]),
                    ]))));
  }
}
