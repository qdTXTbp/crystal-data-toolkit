import 'dart:async';
import 'package:flutter/material.dart';
import '../api.dart';
import 'batch_tools.dart';

const batchPath = '/api/desktop/project/batch';

class BatchDialog extends StatefulWidget {
  const BatchDialog(
      {super.key, required this.api, required this.project, this.openWorkflow});
  final Future<void> Function()? openWorkflow;
  final Api api;
  final String project;
  @override
  State<BatchDialog> createState() => _BatchDialogState();
}

class _BatchDialogState extends State<BatchDialog> {
  List templates = [], jobs = [], files = [];
  Map? job, spec;
  List extensions = [];
  List<double>? window;
  final selected = <String>{};
  String? template, error;
  bool running = false, loading = false, stop = false;

  Future<Map> call(String action,
          [Map<String, dynamic> extra = const {}]) async =>
      await widget.api.postJson(batchPath,
          {'action': action, 'project': widget.project, ...extra}) as Map;
  @override
  void initState() {
    super.initState();
    work(_refresh);
  }

  Future<void> _refresh() async {
    final data = await call('list');
    if (!mounted) return;
    templates = data['templates'];
    jobs = data['jobs'];
    if (templates.isNotEmpty && job == null)
      await preview(templates.first['id']);
  }

  Future<void> _openWorkflow() async {
    await widget.openWorkflow!();
    if (mounted) await _refresh();
  }

  Future<void> work(Future<void> Function() task) async {
    if (loading) return;
    setState(() {
      loading = true;
      error = null;
    });
    try {
      await task();
    } catch (e) {
      error = e.toString();
    } finally {
      if (mounted)
        setState(() {
          loading = false;
          running = false;
        });
    }
  }

  Future<void> preview(String id) async {
    final response = await call('preview', {'template': id});
    files = response['items'];
    spec = response['spec'];
    extensions = response['extensions'] ?? [];
    window = null;
    template = id;
    job = null;
    selected.clear();
    for (final item in files) {
      if (item['reason'] == '') selected.add(item['id']);
    }
  }

  Future<void> cancelPending() async {
    final confirmed = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
                title: const Text('取消剩余项？'),
                content: const Text('已完成的结果和失败记录都会保留。已取消项需要新建任务才能再次运行。'),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(ctx, false),
                      child: const Text('返回')),
                  FilledButton(
                      onPressed: () => Navigator.pop(ctx, true),
                      child: const Text('确认取消')),
                ]));
    if (confirmed == true && mounted) {
      await work(() async {
        job = await call('cancel', {'job': job!['id']});
      });
    }
  }

  Future<void> folder() async {
    final paths =
        (await widget.api.getJson('/api/pick?kind=dir'))['paths'] as List;
    if (!mounted || paths.isEmpty) return;
    final candidates = await batchPaths(paths.single, extensions);
    if (!mounted) return;
    final imported = await showDialog<Set<String>>(
        context: context,
        barrierDismissible: false,
        builder: (_) => BatchFolder(
            api: widget.api,
            paths: candidates,
            project: widget.project,
            spec: spec!));
    if (!mounted || imported == null) return;
    await preview(template!);
    selected.retainAll(imported);
    if (selected.length < imported.length) error = '部分导入文件与模板不符，请检查文件列表中的原因。';
  }

  Future<void> summary() async {
    Future<Map> read(List<double>? bounds) => call(
        'summary', {'job': job!['id'], if (bounds != null) 'window': bounds});
    final data = await read(window);
    if (!mounted) return;
    final chosen = await showDialog<Map>(
        context: context,
        builder: (_) => BatchSummary(initial: data, read: read));
    if (chosen != null)
      window = (chosen['window'] as List?)
          ?.cast<num>()
          .map((v) => v.toDouble())
          .toList();
  }

  Future<void> exportCompleted() async {
    final result = await call(
        'export', {'job': job!['id'], if (window != null) 'window': window});
    if (!mounted) return;
    unawaited(showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
                title: Text('已导出 ${result["exported"]} 份图表包'),
                content: SelectableText(
                    '跳过 ${result["skipped"]} 个未成功项。汇总 CSV、批次清单和图表包已保存至\n${result["path"]}'),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(ctx),
                      child: const Text('关闭'))
                ])));
  }

  Future<void> run({bool retry = false}) async {
    stop = false;
    setState(() => running = true);
    if (job == null) {
      job = await call(
          'create', {'template': template, 'assets': selected.toList()});
    } else if (retry) {
      job = await call('retry', {'job': job!['id']});
    }
    while (mounted &&
        !stop &&
        (job!['items'] as List).any((v) => v['status'] == 'pending')) {
      setState(() {});
      job = await call('step', {'job': job!['id']});
    }
    if (mounted) jobs = (await call('list'))['jobs'];
  }

  @override
  Widget build(BuildContext context) {
    final items = job?['items'] as List? ?? [];
    final reviews =
        items.where((v) => (v['review'] as List? ?? []).isNotEmpty).length;
    int count(String status) =>
        items.where((v) => v['status'] == status).length;
    return PopScope(
        canPop: !loading,
        child: AlertDialog(
            title: const Text('批量分析 · 模板与任务'),
            content: SizedBox(
                width: 710,
                height: 500,
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      if (loading) const LinearProgressIndicator(),
                      if (templates.isEmpty && !loading && job == null)
                        Flexible(
                            child: SingleChildScrollView(
                                child: Column(
                                    mainAxisSize: MainAxisSize.min,
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                              Text('还没有批量分析模板',
                                  style:
                                      Theme.of(context).textTheme.titleMedium),
                              const SizedBox(height: 8),
                              const Text('1　先完成一次找峰、拟合、吸光度或晶体结构分析。'),
                              const Text('2　在样品页打开已归档结果，点击「保存模板」。'),
                              const Text('3　返回批量分析，核对模板条件后勾选匹配的原件。'),
                              const SizedBox(height: 8),
                              const Text(
                                  '多步处理可用「科研工作流 → 多样品工作流」。工作流模板与单项分析模板分别管理。'),
                              Wrap(spacing: 8, children: [
                                if (widget.openWorkflow != null)
                                  OutlinedButton.icon(
                                      onPressed: () => work(_openWorkflow),
                                      icon: const Icon(
                                          Icons.account_tree_outlined),
                                      label: const Text('前往科研工作流')),
                                TextButton(
                                    onPressed: () => work(_refresh),
                                    child: const Text('刷新批量模板')),
                              ]),
                            ]))),
                      if (templates.isNotEmpty)
                        DropdownButton<String>(
                            value: template,
                            isExpanded: true,
                            items: [
                              for (final t in templates)
                                DropdownMenuItem(
                                    value: t['id'],
                                    child: Text(
                                        '${t["title"]} · v${t["version"]}'))
                            ],
                            onChanged: loading
                                ? null
                                : (id) => work(() => preview(id!))),
                      if (jobs.isNotEmpty)
                        DropdownButton<String>(
                            isExpanded: true,
                            value: job != null &&
                                    jobs.any((j) => j['id'] == job!['id'])
                                ? job!['id']
                                : null,
                            hint: const Text('打开历史任务或继续中断的任务'),
                            items: [
                              for (final j in jobs)
                                DropdownMenuItem(
                                    value: j['id'],
                                    child: Text(
                                        '${j["title"]} v${j["version"]} · ${j["done"]}/${j["total"]} · ${j["created"]}',
                                        overflow: TextOverflow.ellipsis))
                            ],
                            onChanged: loading
                                ? null
                                : (id) => work(() async {
                                      job = await call('status', {'job': id});
                                      template = job!['template'];
                                      window = null;
                                    })),
                      if (job == null && spec != null) ...[
                        Text('${spec!["operation"]} · ${spec!["options"]}',
                            maxLines: 2, overflow: TextOverflow.ellipsis),
                        if (spec!['publication'] case final Map style)
                          Text(
                              '${style["width"]} mm · ${style["dpi"]} dpi · ${style["font"]} pt · 表格 ${style["decimals"]} 位小数 · ${style["mono"] ? "黑白" : "彩色"}'),
                        if (spec!['publication']?['footnote']
                            case final String note)
                          Text('脚注 · $note'),
                        Text('预计生成 ${selected.length} 条分析记录。完成后可按成功项导出图表包。'),
                      ],
                      if (job != null) ...[
                        Text(
                            '成功 ${count("done")} · 待处理 ${count("pending")} · 失败 ${count("failed")} · 已取消 ${count("cancelled")}'),
                        if (window != null)
                          Text('导出峰位统计窗 · ${window!.first} – ${window!.last}'),
                        if (reviews > 0)
                          Text('成功项中有 $reviews 份需复核',
                              style: TextStyle(
                                  color: Theme.of(context).colorScheme.error)),
                        if (stop && running)
                          const Text('当前文件处理完后暂停，已保存的结果将保留。'),
                      ],
                      if (error != null)
                        SelectableText(error!,
                            style: TextStyle(
                                color: Theme.of(context).colorScheme.error)),
                      Expanded(
                          child: job == null
                              ? ListView.builder(
                                  itemCount: files.length,
                                  itemBuilder: (_, i) {
                                    final f = files[i];
                                    return CheckboxListTile(
                                        value: selected.contains(f['id']),
                                        title: Text(f['name']),
                                        subtitle: f['reason'] == ''
                                            ? null
                                            : Text(f['reason']),
                                        onChanged: loading || f['reason'] != ''
                                            ? null
                                            : (v) => setState(() {
                                                  if (v == true) {
                                                    selected.add(f['id']);
                                                  } else {
                                                    selected.remove(f['id']);
                                                  }
                                                }));
                                  })
                              : ListView.builder(
                                  itemCount: items.length,
                                  itemBuilder: (_, i) {
                                    final item = items[i];
                                    final flags = item['review'] as List? ?? [];
                                    return ListTile(
                                        dense: true,
                                        title: Text(item['name']),
                                        subtitle: flags.isNotEmpty
                                            ? SelectableText(flags.join(' · '))
                                            : item['error'] == null
                                                ? null
                                                : SelectableText(item['error']),
                                        leading: flags.isNotEmpty
                                            ? Icon(Icons.warning_amber,
                                                color: Theme.of(context)
                                                    .colorScheme
                                                    .error)
                                            : Icon(switch (item['status']) {
                                                'done' =>
                                                  Icons.check_circle_outline,
                                                'failed' => Icons.error_outline,
                                                'cancelled' =>
                                                  Icons.cancel_outlined,
                                                _ => Icons.schedule
                                              }),
                                        onTap: loading || item['result'] == null
                                            ? null
                                            : () => Navigator.pop(
                                                context, item['result']));
                                  })),
                    ])),
            actions: [
              TextButton(
                  onPressed: loading ? null : () => Navigator.pop(context),
                  child: const Text('关闭')),
              if (running)
                FilledButton(
                    onPressed: () => setState(() => stop = true),
                    child: const Text('暂停'))
              else ...[
                if (job == null && extensions.isNotEmpty)
                  TextButton(
                      onPressed: loading ? null : () => work(folder),
                      child: const Text('从目录导入')),
                if (count('done') > 0)
                  TextButton(
                      onPressed: loading ? null : () => work(summary),
                      child: const Text('批次汇总')),
                if (job != null)
                  TextButton(
                      onPressed:
                          loading ? null : () => work(() => preview(template!)),
                      child: const Text('新建任务')),
                if (count('pending') > 0)
                  TextButton(
                      onPressed: loading ? null : cancelPending,
                      child: const Text('取消剩余项')),
                if (count('done') > 0)
                  OutlinedButton(
                      onPressed: loading ? null : () => work(exportCompleted),
                      child: Text('导出成功项 (${count("done")})')),
                if (count('failed') > 0 && count('pending') == 0)
                  OutlinedButton(
                      onPressed:
                          loading ? null : () => work(() => run(retry: true)),
                      child: const Text('仅重试失败项')),
                if (job == null || count('pending') > 0)
                  FilledButton(
                      onPressed: loading || (job == null && selected.isEmpty)
                          ? null
                          : () => work(() => run()),
                      child: Text(job == null ? '开始批处理' : '继续未完成项')),
              ]
            ]));
  }
}
