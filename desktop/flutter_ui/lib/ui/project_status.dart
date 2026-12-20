import 'package:flutter/material.dart';

typedef ProjectMessage = ({DateTime time, String text});

/// The workspace owns this session history. A directory switch creates a new
/// workspace, so paths from another library cannot leak into this list.
class ProjectMessages {
  final _recent = <String?, List<ProjectMessage>>{};

  void add(String? id, String text) {
    if (text.trim().isEmpty) return;
    final entries = _recent.putIfAbsent(id, () => []);
    entries.insert(0, (time: DateTime.now(), text: text));
    if (entries.length > 30) entries.removeLast();
  }

  List<ProjectMessage> recent(String? id) =>
      List.unmodifiable(_recent[id] ?? const <ProjectMessage>[]);
}

class ProjectStatus extends StatelessWidget {
  const ProjectStatus(
      {super.key,
      required this.busy,
      required this.english,
      required this.quality,
      required this.files,
      required this.results,
      required this.messages,
      required this.notice,
      this.project});

  final bool busy, english;
  final Map? quality;
  final String? project;
  final int files, results;
  final String notice;
  final List<ProjectMessage> messages;

  String tr(String zh, String en) => english ? en : zh;
  String get title => tr('最近消息', 'Recent messages');
  String get state => busy ? tr('处理中', 'Working') : tr('就绪', 'Ready');

  String get details {
    final points = quality?['points'];
    if (points == null)
      return tr('原件 $files · 结果 $results', 'Files $files · Results $results');
    final fixed = (quality?['corrections'] as List?)?.length ?? 0;
    return tr('质检 · $points 点 · 缺值处理 $fixed 处',
        'Quality · $points points · $fixed missing values handled');
  }

  Future<void> showHistory(BuildContext context) => showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
            insetPadding: const EdgeInsets.all(12),
            scrollable: true,
            title: Text(title),
            content: SizedBox(
                width: 520,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    if (project != null) SelectableText(project!),
                    Text('$state · $details'),
                    const Divider(),
                    if (messages.isEmpty)
                      Text(tr('本次会话暂无消息。', 'No messages in this session.')),
                    for (final item in messages)
                      Padding(
                          padding: const EdgeInsets.only(bottom: 12),
                          child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                    item.time
                                        .toLocal()
                                        .toString()
                                        .substring(11, 19),
                                    style:
                                        Theme.of(context).textTheme.labelSmall),
                                SelectableText(item.text),
                              ])),
                  ],
                )),
            actions: [
              TextButton(
                  onPressed: () => Navigator.pop(ctx),
                  child: Text(tr('关闭', 'Close')))
            ],
          ));

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    return Material(
        color: colors.surfaceContainerLow,
        child: Tooltip(
            message: '$title · $details',
            child: InkWell(
                key: const Key('project-status'),
                onTap: () => showHistory(context),
                child: Padding(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
                  child: DefaultTextStyle(
                      style: theme.textTheme.bodySmall!,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      child: LayoutBuilder(
                          builder: (_, box) => Row(children: [
                                Icon(
                                    busy
                                        ? Icons.hourglass_top_outlined
                                        : Icons.info_outline,
                                    color: colors.primary,
                                    size: 16),
                                const SizedBox(width: 6),
                                Expanded(
                                    child: Text(
                                        '$state · ${notice.isEmpty ? details : notice}')),
                                const SizedBox(width: 8),
                                Icon(Icons.history_outlined,
                                    size: 16, color: colors.primary),
                                const SizedBox(width: 4),
                                Text(box.maxWidth < 360
                                    ? '${messages.length}'
                                    : '$title (${messages.length})'),
                              ]))),
                ))));
  }
}
