import 'dart:async';
import 'package:flutter/material.dart';
import '../api.dart';
import 'batch_review.dart';
import 'batch_tools.dart';
import 'ordered_sources.dart';

const batchPath = '/api/desktop/project/batch';

class BatchDialog extends StatefulWidget {
  const BatchDialog(
      {super.key,
      required this.api,
      required this.project,
      this.openWorkflow,
      this.initialSelection,
      this.initialJob,
      this.english = false});
  final String? initialJob;
  final bool english;
  final Set<String>? initialSelection;
  final Future<void> Function()? openWorkflow;
  final Api api;
  final String project;
  @override
  State<BatchDialog> createState() => _BatchDialogState();
}

class _BatchDialogState extends State<BatchDialog> {
  List templates = [], jobs = [], files = [], extensions = [];
  Map? job, spec;
  List<double>? window;
  final selected = <String>{};
  String? template, error, activeFile;
  bool reviewed = false,
      running = false,
      loading = false,
      stop = false,
      cancelling = false;
  bool get en => widget.english;
  String t(String zh, String english) => en ? english : zh;
  List get items => job?['items'] as List? ?? const [];
  List get eligible => files.where((f) => f['reason'] == '').toList();
  List matches(String state) =>
      items.where((i) => i['status'] == state).toList();

  Future<Map> call(String action,
      [Map<String, dynamic> extra = const {}]) async {
    final data = await widget.api.postJson(
            batchPath, {'action': action, 'project': widget.project, ...extra})
        as Map;
    if (data['project'] != null && data['project'] != widget.project) {
      throw FormatException(
          t('批次不属于当前样品。', 'This batch belongs to a different sample.'));
    }
    return data;
  }

  @override
  void initState() {
    super.initState();
    work(() async {
      await _list();
      if (!mounted) return;
      if (widget.initialJob != null) {
        await _status(widget.initialJob!);
      } else if (templates.isNotEmpty) {
        await preview(templates.first['id'], seed: widget.initialSelection);
      }
    });
  }

  Future<void> _list() async {
    final data = await call('list');
    if (!mounted) return;
    // A backend advertising preflight must never be silently downgraded.
    if ((data['plan_protocol'] != null && data['plan_protocol'] != 1) ||
        (reviewed && data['plan_protocol'] != 1) ||
        (data['plan_protocol'] == 1 && data['project'] != widget.project)) {
      throw FormatException(t('批处理协议不兼容，请重新打开本机服务。',
          'Incompatible batch protocol. Restart the local service.'));
    }
    reviewed = data['plan_protocol'] == 1;
    templates = data['templates'];
    jobs = data['jobs'];
  }

  Future<void> _status(String id) async {
    final info = await call('status', {'job': id});
    if (info['id'] != id || reviewed && info['project'] != widget.project) {
      throw FormatException(
          t('任务已变化，请刷新。', 'This job changed. Refresh the list.'));
    }
    job = info;
    template = info['template'];
    window = null;
  }

  Future<void> _refresh() async {
    await _list();
    if (!mounted) return;
    if (job != null) {
      await _status(job!['id']);
    } else if (templates.isNotEmpty) {
      final same = templates.any((v) => v['id'] == template);
      await preview(same ? template! : templates.first['id'],
          seed: same ? {...selected} : widget.initialSelection);
    }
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
          activeFile = null;
          stop = false;
          cancelling = false;
        });
    }
  }

  Future<void> preview(String id, {Set<String>? seed}) async {
    final response = await call('preview', {'template': id});
    files = response['items'];
    spec = response['spec'];
    extensions = response['extensions'] ?? [];
    window = null;
    template = id;
    job = null;
    selected.clear();
    // No implicit "all files" in the current protocol.
    for (final file in eligible) {
      if (seed?.contains(file['id']) ?? !reviewed) selected.add(file['id']);
    }
  }

  Future<bool?>? cancelDecision;
  Future<void> cancelPending() async {
    if (cancelDecision != null) return;
    final id = job!['id'];
    final decision = showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
                title: Text(t('取消剩余项？', 'Cancel pending files?')),
                content: Text(t('当前文件会处理完毕。成功结果与失败原因保留，已取消项可在新任务中重试。',
                    'The current file will finish. Results and failure details are kept. Retry cancelled files in a new job.')),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(ctx, false),
                      child: Text(t('返回', 'Back'))),
                  FilledButton(
                      onPressed: () => Navigator.pop(ctx, true),
                      child: Text(t('确认取消', 'Confirm cancellation'))),
                ]));
    cancelDecision = decision;
    final confirmed = await decision;
    cancelDecision = null;
    if (!mounted || confirmed != true || job?['id'] != id) return;
    if (running) {
      setState(() {
        stop = true;
        cancelling = true;
      });
    } else if (matches('pending').isNotEmpty) {
      await work(() async {
        job = await call('cancel', {'job': id});
        await _list();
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
    await preview(template!, seed: imported);
    if (selected.length < imported.length)
      error = t('部分文件与模板不符，请核对原件列表。',
          'Some files do not match. Check the source list.');
  }

  Future<void> summary() async {
    Future<Map> read(List<double>? bounds) => call(
        'summary', {'job': job!['id'], if (bounds != null) 'window': bounds});
    final data = await read(window);
    if (!mounted) return;
    final choice = await showDialog<Map>(
        context: context,
        builder: (_) => BatchSummary(initial: data, read: read));
    if (choice != null)
      window = (choice['window'] as List?)
          ?.cast<num>()
          .map((n) => n.toDouble())
          .toList();
  }

  Future<void> exportCompleted() async {
    final result = await call(
        'export', {'job': job!['id'], if (window != null) 'window': window});
    if (!mounted || result['cancelled'] == true || result['path'] == null)
      return;
    final count = result['exported'], skipped = result['skipped'];
    unawaited(showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
                title: Text(
                    t('已导出 $count 份图表包', 'Exported $count figure packages')),
                content: SelectableText(t(
                    '跳过 $skipped 个未成功项。汇总 CSV、批次清单和图表包已保存至\n${result['path']}',
                    'Skipped $skipped unsuccessful items. Summary CSV, manifest and figures saved in\n${result['path']}')),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(ctx),
                      child: Text(t('关闭', 'Close')))
                ])));
  }

  void _verifyJob(Map value, {String? id}) {
    if (value['id'] is! String ||
        (id != null && value['id'] != id) ||
        value['template'] != template ||
        value['project'] != widget.project ||
        value['items'] is! List) {
      throw FormatException(t('任务版本与确认清单不符，请重新打开任务。',
          'Job and review do not match. Open the job again.'));
    }
  }

  Future<void> run({String intent = 'new', List? subset}) async {
    final source = job?['id'];
    final chosen = intent == 'new'
        ? files.where((f) => selected.contains(f['id'])).toList()
        : subset ?? (intent == 'resume' ? matches('pending') : items);
    final proofs = <String, String>{};
    final conditions = <String, String>{};
    if (chosen.isEmpty ||
        (intent == 'new' && chosen.length != selected.length)) {
      throw FormatException(t('请重新勾选原件。', 'Check your selection.'));
    }
    if (reviewed) {
      final ids = [
        for (final i in chosen) i[intent == 'new' ? 'id' : 'asset'] as String
      ];
      final request = <String, dynamic>{
        'template': template,
        'assets': ids,
        'intent': intent,
        if (intent != 'new') 'from_job': source
      };
      final plan = await call('plan', request);
      if (!mounted) return;
      final rows = plan['items'] as List;
      if (plan['protocol'] != 1 ||
          plan['project'] != widget.project ||
          plan['template'] != template ||
          plan['intent'] != intent ||
          plan['from_job'] != request['from_job'] ||
          plan['review_sha256'] is! String ||
          ids.toSet().length != ids.length ||
          rows.length != ids.length ||
          ids
              .asMap()
              .entries
              .any((pair) => rows[pair.key]['id'] != pair.value)) {
        throw FormatException(t('确认清单与选择不一致，请重新预检。',
            'Review differs from your selection. Refresh and try again.'));
      }
      for (final row in rows) {
        proofs[row['id']] = row['proof_sha256'] as String;
      }
      final confirm = await showDialog<bool>(
          context: context,
          barrierDismissible: false,
          builder: (_) => BatchReview(plan: plan, english: en));
      if (!mounted || confirm != true) return;
      for (final row in rows) {
        if (row['condition_review'] case final Map review) {
          conditions[row['id']] = review['sha256'] as String;
        }
      }
      final submitted = await call('submit', {
        ...request,
        'review_sha256': plan['review_sha256'],
        if (conditions.isNotEmpty) 'condition_reviews': conditions
      });
      _verifyJob(submitted, id: intent == 'resume' ? source : null);
      final pending = (submitted['items'] as List)
          .where((v) => v['status'] == 'pending')
          .toList();
      if (pending.length != ids.length ||
          ids.asMap().entries.any((p) => pending[p.key]['asset'] != p.value)) {
        throw FormatException(t('待处理项已改变，请重新打开任务。',
            'The pending files changed. Open the job again.'));
      }
      job = submitted;
      window = null;
    } else if (job == null) {
      if (widget.initialSelection != null) {
        final preview = {
          'items': chosen,
          'operation': spec!['operation'],
          'options': spec!['options'],
          'sample': widget.project,
          'title': templates.firstWhere((v) => v['id'] == template)['title'],
          'version':
              templates.firstWhere((v) => v['id'] == template)['version'],
          'publication': spec!['publication'],
          'expected_records': chosen.length *
              (spec?['workspace_method']?['preparation'] == null ? 1 : 2)
        };
        final ok = await showDialog<bool>(
            context: context,
            builder: (_) => BatchReview(plan: preview, english: en));
        if (!mounted || ok != true) return;
      }
      job = await call(
          'create', {'template': template, 'assets': [
            for (final row in chosen) row['id']
          ]});
    } else if (intent == 'retry') {
      job = await call('retry', {'job': source});
    }

    final id = job!['id'] as String;
    while (mounted && !stop && matches('pending').isNotEmpty) {
      final next = matches('pending').first;
      final key = next['asset'];
      if (reviewed && !proofs.containsKey(key)) {
        throw FormatException(t('此文件未确认，请重新预检。',
            'This file was not reviewed. Review the batch again.'));
      }
      setState(() {
        running = true;
        activeFile = next['name'];
      });
      final result = await call('step', {
        'job': id,
        if (reviewed) ...{
          'intent': intent,
          if (intent != 'new') 'from_job': source,
          'reviewed_item': {
            'id': key,
            'proof_sha256': proofs[key],
            if (conditions.containsKey(key)) 'condition_sha256': conditions[key]
          },
        }
      });
      if (reviewed) {
        _verifyJob(result, id: id);
        if (!(result['items'] as List)
            .any((i) => i['asset'] == key && i['status'] != 'pending')) {
          throw FormatException(t('文件尚未返回执行结果，请刷新任务。',
              'No outcome for this file. Refresh the job.'));
        }
        proofs.remove(key);
      }
      job = result;
      if (cancelDecision != null) await cancelDecision;
    }
    if (!mounted) return;
    if (cancelling && matches('pending').isNotEmpty)
      job = await call('cancel', {'job': id});
    if (mounted) setState(() => running = false);
    await _list();
  }

  Widget _empty() =>
      Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(t('还没有批量分析模板', 'No batch templates yet'),
            style: Theme.of(context).textTheme.titleMedium),
        const SizedBox(height: 8),
        Text(t('1　先完成一次找峰、拟合、吸光度或晶体结构分析。',
            '1　Run peak detection, fitting, absorbance or crystal structure analysis.')),
        Text(t('2　在样品页打开已归档结果，点击「保存模板」。',
            '2　Open the archived result and select Save template.')),
        Text(t('3　返回批量分析，核对模板条件后勾选匹配的原件。',
            '3　Return here to check the conditions and select matching sources.')),
        const SizedBox(height: 8),
        Text(t('多步处理可用「科研工作流 → 多样品工作流」。工作流模板与单项分析模板分别管理。',
            'Use Workflows for multiple steps or samples. Their templates are separate.')),
        Wrap(spacing: 8, children: [
          if (widget.openWorkflow != null)
            OutlinedButton.icon(
                onPressed: () => work(() async {
                      await widget.openWorkflow!();
                      if (mounted) await _refresh();
                    }),
                icon: const Icon(Icons.account_tree_outlined),
                label: Text(t('前往科研工作流', 'Open workflows'))),
          TextButton(
              onPressed: () => work(_refresh),
              child: Text(t('刷新批量模板', 'Refresh templates'))),
        ]),
      ]);

  Widget _setup() {
    final ready = eligible;
    final style = spec!['publication'] as Map?;
    final count = selected.length, n = ready.length;
    final output = spec?['workspace_method']?['preparation'] == null ? 1 : 2;
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text('${batchOperation(spec!['operation'], en)} · ${spec!['options']}',
          maxLines: 2, overflow: TextOverflow.ellipsis),
      if (style != null)
        Text(
            '${style['width']} mm · ${style['dpi']} dpi · ${style['font']} pt · '
            '${t('表格 ${style['decimals']} 位小数', '${style['decimals']} decimal places')} · ${style['mono'] == true ? t('黑白', 'Mono') : t('彩色', 'Color')}'),
      if (style?['footnote'] case final String note when note.isNotEmpty)
        Text('${t('脚注', 'Footnote')} · $note'),
      Text(t('已选 $count 份原件。每份预计生成 $output 条记录，可按成功项导出图表包。',
          '$count selected · $output result(s) per source. Export figures for successful files.')),
      if (widget.initialSelection != null &&
          !selected.containsAll(widget.initialSelection!))
        Text(t('部分原勾选项未选中，请核对兼容性与勾选数。',
            'Some original selections are missing. Check compatibility and the total.')),
      Wrap(spacing: 8, children: [
        TextButton.icon(
            onPressed: loading || ready.length == count
                ? null
                : () => setState(() {
                      selected.addAll(ready.map((f) => f['id'] as String));
                    }),
            icon: const Icon(Icons.select_all),
            label: Text(t('全选兼容项 ($n)', 'Select compatible ($n)'))),
        TextButton(
            onPressed:
                loading || count == 0 ? null : () => setState(selected.clear),
            child: Text(t('清空选择', 'Clear selection'))),
        if (extensions.isNotEmpty)
          TextButton(
              onPressed: loading ? null : () => work(folder),
              child: Text(t('从目录导入', 'Import folder'))),
      ])
    ]);
  }

  Widget _numbers() {
    final success = matches('done').length, pending = matches('pending').length;
    final failed = matches('failed').length,
        cancelled = matches('cancelled').length;
    final reviews = items
        .where((v) => (v['review'] as List? ?? const []).isNotEmpty)
        .length;
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(t('成功 $success · 待处理 $pending · 失败 $failed · 已取消 $cancelled',
          'Done $success · Pending $pending · Failed $failed · Cancelled $cancelled')),
      if (window != null)
        Text('${t('导出峰位统计窗', 'Export peak window')} · ${batchBounds(window)}'),
      if (reviews > 0)
        Text(t('成功项中有 $reviews 份需复核', '$reviews successful items need review'),
            style: TextStyle(color: Theme.of(context).colorScheme.error)),
      if (reviewed && !loading)
        Wrap(spacing: 8, children: [
          TextButton(
              onPressed: () =>
                  work(() => preview(template!, seed: widget.initialSelection)),
              child: Text(t('新建任务', 'New job'))),
          if (items.isNotEmpty)
            TextButton.icon(
                onPressed: () => work(() => run(intent: 'copy')),
                icon: const Icon(Icons.copy_all_outlined),
                label: Text(t(
                    '复用此集合 (${items.length})', 'Copy set (${items.length})'))),
          if (success > 0)
            TextButton(
                onPressed: () => work(summary),
                child: Text(t('批次汇总', 'Batch summary'))),
        ]),
    ]);
  }

  Widget _header() =>
      Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        if (templates.isEmpty && !loading && job == null) _empty(),
        if (templates.isNotEmpty)
          DropdownButton<String>(
              value:
                  templates.any((v) => v['id'] == template) ? template : null,
              isExpanded: true,
              hint: Text(t('选择模板', 'Choose a template')),
              items: [
                for (final method in templates)
                  DropdownMenuItem(
                      value: method['id'],
                      child: Text('${method["title"]} · v${method["version"]}',
                          overflow: TextOverflow.ellipsis))
              ],
              onChanged: loading
                  ? null
                  : (id) => work(() => preview(id!,
                      seed: job == null
                          ? {...selected}
                          : widget.initialSelection))),
        if (jobs.isNotEmpty)
          DropdownButton<String>(
              isExpanded: true,
              value: jobs.any((j) => j['id'] == job?['id']) ? job!['id'] : null,
              hint: Text(
                  t('打开历史任务或继续中断的任务', 'Open a job or resume pending files')),
              items: [
                for (final j in jobs)
                  DropdownMenuItem(
                      value: j['id'],
                      child: Text(
                          '${j["title"]} v${j["version"]} · ${j["done"]}/${j["total"]} · ${j["created"]} · ${batchShort(j["id"])}',
                          overflow: TextOverflow.ellipsis))
              ],
              onChanged: loading ? null : (id) => work(() => _status(id!))),
        if (job == null && spec != null) _setup(),
        if (job != null) _numbers(),
        const Divider(height: 12),
      ]);

  Widget _file(Map entry) {
    final id = entry['id'] as String;
    final message = [
      if (entry['reason'] != '') entry['reason'],
      if (entry['range'] != null)
        '${batchBounds(entry['range'])} ${entry['axis'] ?? ''}',
      if (entry['unit'] != null) entry['unit'],
      ...?entry['warnings'] as List?,
      if (reviewed) batchShort(id),
    ].join(' · ');
    return CheckboxListTile(
        value: selected.contains(id),
        title: Text(entry['name']),
        subtitle: message.isEmpty ? null : Text(message),
        onChanged: loading || entry['reason'] != ''
            ? null
            : (v) => setState(() {
                  if (v == true) {
                    selected.add(id);
                  } else {
                    selected.remove(id);
                  }
                }));
  }

  Widget _outcome(Map entry) {
    final flags = entry['review'] as List? ?? const [], state = entry['status'];
    final prior = entry['source'];
    final details = [
      [
        batchStatus(state, en),
        if (entry['asset'] != null) batchShort(entry['asset']),
        if (entry['result'] != null)
          'v${entry['result_version'] ?? '—'} · ${batchShort(entry['result'])}'
      ].join(' · '),
      if (prior != null)
        '${t('来源任务', 'Source job')} · ${batchShort(prior['job'])} · ${batchStatus(prior['status'], en)}',
      if (entry['error'] != null) entry['error'],
      ...flags,
    ].join('\n');
    return ListTile(
        dense: true,
        title: Text(entry['name']),
        subtitle: SelectableText(details),
        leading: flags.isNotEmpty
            ? Icon(Icons.warning_amber,
                color: Theme.of(context).colorScheme.error)
            : Icon(switch (state) {
                'done' => Icons.check_circle_outline,
                'failed' => Icons.error_outline,
                'cancelled' => Icons.cancel_outlined,
                _ => Icons.schedule
              }),
        trailing: reviewed && const {'failed', 'cancelled'}.contains(state)
            ? TextButton(
                onPressed: loading
                    ? null
                    : () => work(() => run(intent: 'retry', subset: [entry])),
                child: Text(t('单项重试', 'Retry')))
            : null,
        onTap: loading || entry['result'] == null
            ? null
            : () => Navigator.pop(context, entry['result']));
  }

  Widget _actions() {
    final pending = matches('pending').length,
        failed = matches('failed'),
        success = matches('done').length;
    return Wrap(
        spacing: 7,
        runSpacing: 4,
        alignment: WrapAlignment.end,
        children: [
          TextButton(
              onPressed: loading ? null : () => Navigator.pop(context),
              child: Text(t('关闭', 'Close'))),
          if (running) ...[
            TextButton(
                onPressed: stop ? null : cancelPending,
                child: Text(t('取消剩余项', 'Cancel pending'))),
            FilledButton(
                onPressed: stop ? null : () => setState(() => stop = true),
                child: Text(t('暂停', 'Pause'))),
          ] else ...[
            if (job != null && !reviewed)
              TextButton(
                  onPressed: loading
                      ? null
                      : () => work(() =>
                          preview(template!, seed: widget.initialSelection)),
                  child: Text(t('新建任务', 'New job'))),
            if (success > 0 && !reviewed)
              TextButton(
                  onPressed: loading ? null : () => work(summary),
                  child: Text(t('批次汇总', 'Batch summary'))),
            if (pending > 0)
              TextButton(
                  onPressed: loading ? null : cancelPending,
                  child: Text(t('取消剩余项', 'Cancel pending'))),
            if (success > 0)
              OutlinedButton(
                  onPressed: loading ? null : () => work(exportCompleted),
                  child: Text(
                      t('导出成功项 ($success)', 'Export successful ($success)'))),
            if (failed.isNotEmpty && pending == 0)
              OutlinedButton(
                  onPressed: loading
                      ? null
                      : () => work(() => run(intent: 'retry', subset: failed)),
                  child: Text(t('仅重试失败项', 'Retry failed'))),
            if (job == null || pending > 0)
              FilledButton(
                  onPressed: loading || (job == null && selected.isEmpty)
                      ? null
                      : () => work(
                          () => run(intent: job == null ? 'new' : 'resume')),
                  child: Text(job == null
                      ? t('开始批处理', 'Start batch')
                      : t('继续未完成项', 'Resume pending'))),
          ]
        ]);
  }

  @override
  Widget build(BuildContext context) {
    final rows = job == null ? files : items;
    final finished = rows.length - matches('pending').length;
    return PopScope(
        canPop: !loading,
        child: Dialog(
            insetPadding:
                const EdgeInsets.symmetric(horizontal: 14, vertical: 16),
            child: ConstrainedBox(
                constraints:
                    const BoxConstraints(maxWidth: 760, maxHeight: 655),
                child: Padding(
                    padding: const EdgeInsets.symmetric(
                        horizontal: 18, vertical: 10),
                    child: Column(children: [
                      Row(children: [
                        Expanded(
                            child: Text(
                                t('批量分析 · 模板与任务',
                                    'Batch analysis · Templates and jobs'),
                                style: Theme.of(context).textTheme.titleLarge)),
                        IconButton(
                            tooltip: t('刷新', 'Refresh'),
                            onPressed: loading ? null : () => work(_refresh),
                            icon: const Icon(Icons.refresh)),
                      ]),
                      if (loading && ModalRoute.isCurrentOf(context) != false)
                        LinearProgressIndicator(
                            value: running && rows.isNotEmpty
                                ? finished / rows.length
                                : null),
                      if (running && activeFile != null)
                        Text(
                            stop
                                ? (cancelling
                                    ? t('当前文件完成后取消剩余项。',
                                        'Cancelling pending files after the current one.')
                                    : t('当前文件处理完后暂停，已保存的结果将保留。',
                                        'Pausing after the current file. Previous results are kept.'))
                                : '${finished + 1}/${rows.length} · $activeFile',
                            maxLines: 2,
                            overflow: TextOverflow.ellipsis),
                      if (error != null)
                        ConstrainedBox(
                            constraints: const BoxConstraints(maxHeight: 84),
                            child: SingleChildScrollView(
                                child: SelectableText(error!,
                                    style: TextStyle(
                                        color: Theme.of(context)
                                            .colorScheme
                                            .error)))),
                      Expanded(
                          child: job == null ? OrderedSources(
                            key: ValueKey(template),
                            rows: files, visible: files, field: 'id',
                            enabled: !loading,
                            header: _header(),
                            buildRow: _file,
                            changed: (order) => setState(() => files = order),
                          ) : ListView.builder(
                        key: ValueKey(job?['id'] ?? template),
                        itemCount: rows.length + 1,
                        itemBuilder: (_, i) => i == 0
                            ? _header()
                            : _outcome(rows[i - 1]),
                      )),
                      const Divider(height: 12),
                      Align(
                          alignment: Alignment.centerRight, child: _actions()),
                    ])))));
  }
}
