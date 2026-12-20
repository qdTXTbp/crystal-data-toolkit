import 'package:flutter/material.dart';
import '../api.dart';
export 'recovery_session.dart';

const protectionPath = '/api/desktop/project/protection';

class ProjectProtection extends StatefulWidget {
  const ProjectProtection(
      {super.key,
      required this.api,
      this.project,
      this.interrupted = false,
      this.onImported,
      this.initial});
  final ValueChanged<String>? onImported;
  final Api api;
  final String? project;
  final bool interrupted;
  final Map? initial;
  @override
  State<ProjectProtection> createState() => _ProtectionState();
}

class _ProtectionState extends State<ProjectProtection> {
  Map? status;
  bool busy = false, confirming = false;
  String? message, error, lastPackage;
  late bool all = widget.project == null;
  @override
  void initState() {
    super.initState();
    status = widget.initial;
    if (status == null) work(refresh);
  }

  Future<Map> call(String action,
          [Map<String, dynamic> data = const {}]) async =>
      await widget.api.postJson(protectionPath, {'action': action, ...data})
          as Map;
  Future<void> refresh() async {
    status = await call('catalog');
  }

  Future<void> work(Future<void> Function() run) async {
    if (busy) return;
    setState(() {
      busy = true;
      message = null;
      error = null;
    });
    try {
      await run();
    } catch (e) {
      if (mounted) setState(() => error = e.toString());
    } finally {
      if (mounted)
        setState(() {
          busy = false;
          confirming = false;
        });
    }
  }

  String size(num n) => n < 1024
      ? '$n B'
      : n < 1048576
          ? '${(n / 1024).toStringAsFixed(1)} KiB'
          : '${(n / 1048576).toStringAsFixed(2)} MiB';
  String counts(Map d) {
    final c = d['counts'];
    return "${c['projects']} 个样品 · ${c['assets']} 份原件 · ${c['results']} 个结果 · ${c['drafts']} 份草稿 · ${c['presets'] ?? 0} 份预设 · ${c['outputs']} 个导出记录";
  }

  Future<void> create() async {
    final point = await call('snapshot');
    message =
        "已保存快照 · 新增 ${size(point['added'])} · 复用 ${size(point['shared'])}。";
    if (point['unavailable'] != 0)
      message = "$message ${point['unavailable']} 个导出文件未收录。";
    await refresh();
  }

  Future<void> exportPackage() async {
    final args = {'project': all ? null : widget.project};
    final scope = await call('preview', args);
    if (!mounted) return;
    setState(() => confirming = true);
    final partial = scope['unavailable'] != 0;
    final ok = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
                title: const Text('核对项目包范围'),
                content: SizedBox(
                    width: 570,
                    child: SingleChildScrollView(
                        child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                          Text(counts(scope)),
                          const Divider(),
                          Text(all
                              ? '当前样品库的全部项目、共享模板、自建参考库和个人预设。'
                              : '选中样品及所有关联项目。每个列出的项目都将完整收录，包括其中的其他原件。'),
                          for (final p in scope['projects'])
                            SelectableText("• ${p['name']} · ${p['id']}"),
                          const SizedBox(height: 12),
                          const Text(
                              '包含照片、观察记录、实验条件、处理历史、布局、未提交的表格草稿及校验通过的导出件。请确认可以携带这些数据。'),
                          const Text('若项目包含 XLSX 原件，完整工作簿会随项目包导出，包括导入时未勾选的表和隐藏表。分享前请核对原件。'),
                          const Text('不包含插件授权、程序、外部参考库或原目录中的其他文件。'),
                          if (partial) ...[
                            const Divider(),
                            Text('以下文件仅保留历史记录',
                                style: TextStyle(
                                    color:
                                        Theme.of(context).colorScheme.error)),
                            for (final f in scope['files'])
                              if (f['status'] != 'verified')
                                SelectableText(
                                    "${f['filename']} · ${f['status'] == 'changed' ? '内容已变化' : '文件缺失'}")
                          ],
                        ]))),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(ctx, false),
                      child: const Text('取消')),
                  FilledButton(
                      onPressed: () => Navigator.pop(ctx, true),
                      child: Text(partial ? '确认排除并导出' : '确认导出'))
                ]));
    if (!mounted || ok != true) return;
    setState(() => confirming = false);
    final result = await call('export', {
      ...args,
      'review': scope['review'],
      'confirmed': true,
      'allow_missing': partial
    });
    lastPackage = result['path'];
    message = "已导出科研项目包 · ${result['path']}";
  }

  Future<void> restore([String? id, String? path]) async {
    Map result;
    if (path != null) {
      result = await call('import', {'path': path});
    } else if (id == null) {
      final picked = await widget.api.getJson('/api/pick?kind=project');
      final paths = picked['paths'] as List;
      if (paths.isEmpty || !mounted) return;
      if (paths.length != 1) throw const FormatException('一次请选择一个项目包。');
      result = await call('import', {'path': paths.first});
    } else {
      result = await call('recover', {'id': id});
    }
    if (!mounted) return;
    setState(() => confirming = true);
    if (id == null && result['copy'] is String)
      widget.onImported?.call(result['copy']);
    message = "已恢复至 ${result['path']}";
    await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
                title: const Text('已创建独立恢复副本'),
                content: SingleChildScrollView(
                    child: SelectableText(
                        "${result['path']}\n\n当前样品库未切换。通过「工具与设置 → 数据目录 → 选择已有数据目录」打开上面的目录。\n仅保留历史记录的导出文件共 ${result['unavailable']} 个。")),
                actions: [
                  FilledButton(
                      onPressed: () => Navigator.pop(ctx),
                      child: const Text('知道了'))
                ]));
  }

  Future<void> verifyPoint(String id) async {
    final result = await call('verify', {'id': id});
    if (result['verified'] != true || result['id'] != id) {
      throw const FormatException('未能确认恢复点，请刷新后重试。');
    }
    final n = result['unavailable'];
    message = "试恢复通过 · ${counts(result)}。临时副本已清理，当前库未切换。"
        "${n == 0 ? '' : '其中 $n 个导出文件仅保留历史记录。'}";
  }

  Widget point(Map p) {
    final created = DateTime.tryParse('${p['created']}');
    final time = created?.toLocal().toString().split('.').first ?? '时间未知';
    return Card(
        child: Padding(
            padding: const EdgeInsets.all(12),
            child:
                Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Wrap(
                  spacing: 10,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    Text("${p['automatic'] ? '自动' : '手动'} · $time",
                        style: Theme.of(context).textTheme.titleSmall),
                    Tooltip(
                        message: '在临时目录完整恢复并核验，完成后清理副本。请预留足够磁盘空间。',
                        child: TextButton.icon(
                            onPressed: busy
                                ? null
                                : () => work(() => verifyPoint(p['id'])),
                            icon: const Icon(Icons.verified_outlined),
                            label: const Text('试恢复校验'))),
                    TextButton.icon(
                        onPressed:
                            busy ? null : () => work(() => restore(p['id'])),
                        icon: const Icon(Icons.restore),
                        label: const Text('恢复至新目录'))
                  ]),
              if (p['summary_unreadable'] == true)
                const Text('此项摘要无法读取，仍可通过试恢复校验内容。')
              else ...[
                Text(counts(p)),
                Text("新增 ${size(p['added'])} · 复用 ${size(p['shared'])} · 压缩前"),
                if (p['unavailable'] != 0)
                  Text("有 ${p['unavailable']} 个已移动或变化的导出件仅保留记录。"),
              ],
            ])));
  }

  @override
  Widget build(BuildContext context) {
    final st = status;
    final recent = st?['recent'];
    final vaultError = st?['vault_unreadable'] == true;
    return PopScope(
        canPop: !busy,
        child: AlertDialog(
            title: Text(widget.interrupted ? '上次工作台未正常关闭' : '项目保护与迁移'),
            content: SizedBox(
                width: 720,
                height: 550,
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      if (busy && !confirming) const LinearProgressIndicator(),
                      if (error != null)
                        SelectableText(error!,
                            style: TextStyle(
                                color: Theme.of(context).colorScheme.error)),
                      if (message != null)
                        SelectableText(message!,
                            style: TextStyle(
                                color: Theme.of(context).colorScheme.primary)),
                      Expanded(
                          child: SingleChildScrollView(
                              child: Column(
                                  crossAxisAlignment:
                                      CrossAxisAlignment.stretch,
                                  children: [
                            if (st != null) ...[
                              if (vaultError)
                                SelectableText(
                                    "暂时无法读取增量备份库。请检查目录权限、磁盘空间和文件占用，保留原备份。仍可导入独立项目包。\n${st['folder']}",
                                    style: TextStyle(
                                        color: Theme.of(context)
                                            .colorScheme
                                            .error)),
                              if ((st['live_unreadable'] ?? st['unreadable']) ==
                                  true)
                                const Text('当前项目或附属文件无法读取。请从可用恢复点或项目包恢复到新目录。'),
                              if (widget.interrupted || st['drafts'] != 0)
                                Card(
                                    color: Theme.of(context)
                                        .colorScheme
                                        .primaryContainer,
                                    child: Padding(
                                        padding: const EdgeInsets.all(14),
                                        child: Column(
                                            crossAxisAlignment:
                                                CrossAxisAlignment.start,
                                            children: [
                                              Text(
                                                  "本机保留 ${st['drafts']} 份表格草稿。重新进入对应数据表时可继续编辑。"),
                                              if (recent != null &&
                                                  widget.project == null)
                                                TextButton.icon(
                                                    onPressed: busy
                                                        ? null
                                                        : () => Navigator.pop(
                                                            context, recent),
                                                    icon: const Icon(
                                                        Icons.open_in_new),
                                                    label: Text(recent[
                                                                'draft'] ==
                                                            null
                                                        ? "继续工作 · ${recent['name']}"
                                                        : "继续编辑草稿 · ${recent['name']}"))
                                            ]))),
                              if (!vaultError)
                                SwitchListTile(
                                    contentPadding: EdgeInsets.zero,
                                    title: const Text('自动增量快照'),
                                    subtitle: Text(
                                        "启动时及工作台打开期间每 10 分钟检查变化。保留最近 ${st['retention']} 份自动快照，手动快照单独保留。"),
                                    value: st['automatic'],
                                    onChanged: busy
                                        ? null
                                        : (on) => work(() async {
                                              await call(
                                                  'automatic', {'enabled': on});
                                              await refresh();
                                            })),
                              Wrap(spacing: 8, runSpacing: 8, children: [
                                if (!vaultError)
                                  FilledButton.icon(
                                      onPressed:
                                          busy ? null : () => work(create),
                                      icon: const Icon(
                                          Icons.add_moderator_outlined),
                                      label: const Text('立即备份全库')),
                                OutlinedButton.icon(
                                    onPressed:
                                        busy ? null : () => work(refresh),
                                    icon: const Icon(Icons.refresh),
                                    label: const Text('刷新'))
                              ]),
                              const Divider(height: 24),
                              Text('科研项目包',
                                  style:
                                      Theme.of(context).textTheme.titleMedium),
                              if (widget.project != null)
                                CheckboxListTile(
                                    contentPadding: EdgeInsets.zero,
                                    title: const Text('导出整个样品库'),
                                    subtitle: const Text('默认仅导出选中样品及其关联项目。'),
                                    value: all,
                                    onChanged: busy
                                        ? null
                                        : (v) => setState(() => all = v!)),
                              Wrap(spacing: 8, runSpacing: 8, children: [
                                OutlinedButton.icon(
                                    onPressed:
                                        busy ? null : () => work(exportPackage),
                                    icon:
                                        const Icon(Icons.inventory_2_outlined),
                                    label: Text(all ? '预览全库范围' : '预览项目范围')),
                                OutlinedButton.icon(
                                    onPressed: busy
                                        ? null
                                        : () => work(() => restore()),
                                    icon: const Icon(Icons.unarchive_outlined),
                                    label: const Text('导入项目包为副本')),
                                if (st['example'] is String)
                                  OutlinedButton.icon(
                                      onPressed: busy
                                          ? null
                                          : () => work(() =>
                                              restore(null, st['example'])),
                                      icon: const Icon(Icons.school_outlined),
                                      label: const Text('打开合成示例为副本')),
                                if (lastPackage != null)
                                  TextButton.icon(
                                      onPressed: busy
                                          ? null
                                          : () => work(
                                              () => restore(null, lastPackage)),
                                      icon: const Icon(Icons.verified_outlined),
                                      label: const Text('从刚导出的包恢复'))
                              ]),
                              if (!vaultError) ...[
                                const Divider(height: 24),
                                Text("本机恢复点 · ${st['points'].length}",
                                    style: Theme.of(context)
                                        .textTheme
                                        .titleMedium),
                                SelectableText(
                                    "压缩数据块合计 ${size(st['compressed'])} · ${st['folder']}"),
                                const Text('同一硬盘损坏会影响本机快照。建议另将项目包保存在其他介质。'),
                                for (final p in st['points']) point(p),
                              ],
                            ] else if (!busy)
                              TextButton(
                                  onPressed: () => work(refresh),
                                  child: const Text('重试')),
                          ])))
                    ])),
            actions: [
              TextButton(
                  onPressed: busy ? null : () => Navigator.pop(context),
                  child: Text(widget.interrupted ? '保留当前库' : '关闭'))
            ]));
  }
}
