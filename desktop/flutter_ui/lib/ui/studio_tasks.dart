import 'dart:async';
import 'dart:convert';
import 'package:flutter/material.dart';
import 'batch_dialog.dart' show batchPath;
import 'batch_review.dart';
import 'command_icons.dart';
import 'task_compare.dart';
import 'spectrum_document.dart';
import 'spectrum_sessions.dart';
import 'studio_controls.dart';
import 'studio_hub.dart';
import 'studio_sources.dart';
import 'project_status.dart' show ProjectMessage;

class StudioTasks extends StatefulWidget {
  const StudioTasks(
      {super.key,
      required this.hub,
      required this.sessions,
      required this.names,
      this.sampleNames = const {},
      required this.history,
      required this.messages,
      required this.project});
  final StudioHub hub;
  final SpectrumSessions sessions;
  final Map<String, String> names;
  final Map<String, String> sampleNames;
  final List history;
  final List<ProjectMessage> messages;
  final String? project;
  @override
  State<StudioTasks> createState() => _TasksState();
}

class _TasksState extends State<StudioTasks> {
  late final Timer timer;
  final filter = TextEditingController();
  final selected = <String, TaskSnapshot>{};
  final messages = <String>[];
  List<Map> batches = [], runs = [];
  late List<Map> history = widget.history
      .whereType<Map>()
      .where((r) => r['project'] == null || r['project'] == widget.project)
      .toList();
  String group = 'all', query = '';
  bool refreshing = false;

  @override
  void initState() {
    super.initState();
    timer = Timer.periodic(const Duration(seconds: 1), (_) {
      if (mounted && widget.sessions.activity.any((a) => a.running))
        setState(() {});
    });
    if (widget.project != null) unawaited(_reload(includeHistory: false));
  }

  @override
  void dispose() {
    timer.cancel();
    filter.dispose();
    super.dispose();
  }

  String t(String zh, String en) => widget.hub.tr(zh, en);
  String operation(Object? key) =>
      resultOperationLabel(key, widget.names, widget.hub.en);

  String _sample(String id) {
    final name = widget.sampleNames[id]?.trim();
    return name == null || name.isEmpty ? id : '$name · ${shortId(id)}';
  }

  Future<void> _reload({bool includeHistory = true}) async {
    if (refreshing || widget.project == null) return;
    final project = widget.project!;
    setState(() {
      refreshing = true;
      messages.clear();
    });
    Future<List<Map>> read(String endpoint, String key, String label) async {
      try {
        final data = await widget.sessions.api
            .postJson(endpoint, {'action': 'list', 'project': project});
        if (data['project'] != null && data['project'] != project)
          throw FormatException(t('样品已切换。', 'Sample changed.'));
        return (data[key] as List)
            .whereType<Map>()
            .where((v) =>
                v['id'] is String &&
                (v['project'] == null || v['project'] == project))
            .toList();
      } catch (e) {
        messages.add('$label · $e');
        return [];
      }
    }

    Future<List<Map>> readHistory() async {
      try {
        final data = await widget.sessions.api.getJson(
            '/api/desktop/project?id=${Uri.encodeQueryComponent(project)}');
        if (data is! Map || data['id'] != project || data['results'] is! List)
          throw FormatException(t('归档来源不符。', 'Archive source mismatch.'));
        final rows = data['results'] as List;
        if (rows.any((row) =>
            row is! Map ||
            row['id'] is! String ||
            (row['project'] != null && row['project'] != project)))
          throw FormatException(t('归档来源不符。', 'Archive source mismatch.'));
        return rows.cast<Map>();
      } catch (e) {
        messages.add('${t('归档', 'Archives')} · $e');
        return history;
      }
    }

    final responses = await Future.wait([
      read(batchPath, 'jobs', t('批次', 'Batches')),
      read('/api/desktop/workflows', 'runs', t('工作流', 'Workflows')),
      if (includeHistory) readHistory(),
    ]);
    if (mounted && widget.project == project)
      setState(() {
        batches = responses.first;
        runs = responses[1];
        if (includeHistory) history = responses[2];
        refreshing = false;
      });
  }

  bool _include(String area, String text, {bool attention = false}) {
    if (group != 'all' && group != area && !(group == 'attention' && attention))
      return false;
    return query.isEmpty || text.toLowerCase().contains(query);
  }

  bool comparing = false;

  static bool _isJob(TaskSnapshot item) => item.id.startsWith('batch/');
  Future<TaskSnapshot> _resolve(TaskSnapshot item) async {
    if (!_isJob(item)) return item;
    final id = item.id.substring('batch/'.length);
    final value = await widget.sessions.api.postJson(batchPath, {
      'project': widget.project,
      'action': 'status',
      'job': id,
      'details': true
    }) as Map;
    if (value['id'] != id ||
        value['project'] != widget.project ||
        value['template'] != item.fields['template']) {
      throw FormatException(
          t('任务发生变化，请先刷新。', 'Job changed. Refresh the list first.'));
    }
    final rows = (value['items'] as List).cast<Map>();
    return (
      id: id,
      title: item.title,
      fields: {
        'template': value['template'],
        'version': value['version'],
        if (value['spec'] != null) 'parameters': value['spec'],
        if (value['origin'] != null) 'origin': value['origin'],
        'order': [for (final row in rows) row['asset']],
        'files': {for (final row in rows) row['asset']: row},
      }
    );
  }

  Future<void> _showComparison() async {
    if (selected.length != 2 || comparing) return;
    final en = widget.hub.en;
    setState(() {
      comparing = true;
    });
    try {
      final both = await Future.wait(selected.values.map(_resolve));
      if (!mounted) return;
      await showDialog<void>(
          context: context,
          builder: (_) =>
              TaskCompare(left: both.first, right: both.last, english: en));
    } catch (e) {
      if (mounted) setState(() => messages.add('${t('比较', 'Compare')} · $e'));
    } finally {
      if (mounted) setState(() => comparing = false);
    }
  }

  Widget _compare(TaskSnapshot snapshot) {
    final active = selected.containsKey(snapshot.id);
    final mixed = selected.isNotEmpty &&
        _isJob(selected.values.first) != _isJob(snapshot);
    final label = mixed
        ? t('请先清空另一类勾选', 'Clear the other selection first')
        : t('加入比较', 'Compare');
    return Tooltip(
        message: '$label · ${snapshot.title}',
        child: Checkbox(
            semanticLabel: '$label · ${snapshot.title}',
            value: active,
            onChanged: comparing || mixed || (!active && selected.length >= 2)
                ? null
                : (v) => setState(() {
                      if (v == true) {
                        selected[snapshot.id] = snapshot;
                      } else {
                        selected.remove(snapshot.id);
                      }
                    })));
  }

  Widget _job(Map row, bool workflow) {
    final count = workflow ? row['completed'] : row['done'];
    final error = row['failed'];
    final failed = workflow ? error != null : (error ?? 0) > 0;
    final title = '${row['title']} v${row['version']}';
    final labels = [
      '$count/${row['total']}',
      if (workflow && row['asset'] != null) shortId(row['asset']),
      if (workflow && row['paused'] == 1) t('暂停', 'Paused'),
      if (workflow && row['cancelled'] == 1) t('已取消', 'Cancelled'),
      if (!workflow && (row['pending'] ?? 0) > 0)
        '${t('待处理', 'Pending')} ${row['pending']}',
      if (!workflow && (row['cancelled'] ?? 0) > 0)
        '${t('已取消', 'Cancelled')} ${row['cancelled']}',
      if (failed) '${t('失败', 'Failed')} ${workflow ? operation(error) : error}',
      row['updated'] ?? row['created'],
      shortId(row['id'])
    ];
    return ListTile(
        dense: true,
        leading: workflow
            ? Icon(commandIcon('workflow'),
                color: failed ? Theme.of(context).colorScheme.error : null)
            : _compare((
                id: 'batch/${row['id']}',
                title: title,
                fields: {'template': row['template']}
              )),
        subtitleTextStyle: failed
            ? Theme.of(context)
                .textTheme
                .bodySmall
                ?.copyWith(color: Theme.of(context).colorScheme.error)
            : null,
        title: Text(title),
        subtitle: Text(labels.join(' · ')),
        trailing: const Icon(Icons.chevron_right),
        onTap: () => Navigator.pop(
            context, (workflow ? 'workflow' : 'batch', row['id'] as String)));
  }

  Widget _record(Map r) {
    final params = r['params'] as Map? ?? const {};
    final trace = params['provenance'] as Map? ?? const {};
    final scope = params['workspace'] as Map?;
    final title = '${operation(r['operation'])}  v${trace['version'] ?? '—'}';
    final labels = [
      '${shortId(r['asset'])} › ${shortId(r['id'])}',
      if (scope != null)
        '${batchBounds(scope['range'])} ${scope['source']?['x_unit'] ?? ''}',
      if (r['created'] != null) r['created'],
      if ((trace['review'] as List? ?? const []).isNotEmpty) t('待复核', 'Review'),
    ];
    return ListTile(
        dense: true,
        leading: _compare((
          title: title,
          id: r['id'] as String,
          fields: {
            'asset': r['asset'],
            'operation': r['operation'],
            for (final e in params.entries)
              if (e.key != 'provenance') e.key: e.value,
            'provenance': {
              for (final k in [
                'inputs',
                'method',
                'parent',
                'revision',
                'reference_library',
                'review',
                'batch'
              ])
                if (trace[k] != null) k: trace[k]
            },
          }
        )),
        title: Text(title),
        subtitle: Text(labels.join(' · ')),
        trailing: const Icon(Icons.chevron_right),
        onTap: () => Navigator.pop(context, ('record', r['id'] as String)));
  }

  Future<void> _openActivity(SpectrumActivity a, {bool copy = false}) async {
    final current = widget.project;
    if (a.project != current) {
      final accepted = await studioConfirm(context,
          title: t('切换样品？', 'Switch sample?'),
          body: Text([
            if (current != null)
              '${t('当前样品', 'Current sample')} · ${_sample(current)}',
            '${t('目标样品', 'Target sample')} · ${_sample(a.project)}',
            '${t('原件', 'Source')} · ${a.name} · ${shortId(a.asset)}',
            if (copy)
              t('确认后将尝试把方法复制到目标样品的原件草稿。',
                  'The method will be copied into the source draft in the target sample if compatible.'),
          ].join('\n')),
          accept: copy
              ? t('切换并复制', 'Switch and copy')
              : t('切换并定位', 'Switch and locate'),
          cancel: t('取消', 'Cancel'));
      if (!mounted || !accepted || current != widget.project) return;
    }
    Navigator.pop<Object>(context, copy ? ('copy', a) : a);
  }

  Widget _activity(SpectrumActivity a) {
    final current =
        widget.sessions.items.values.where((e) => e.task == a).firstOrNull;
    final action = switch (a.action) {
      'read' => t('读取', 'Read'),
      'archive' => t('归档', 'Archive'),
      'export' => t('导出', 'Export'),
      'preview' => t('预览', 'Preview'),
      'restore' => t('回放', 'Restore'),
      _ => t('方法', 'Method')
    };
    final status = switch (a.state) {
      'done' => t('完成', 'Done'),
      'running' => t('运行中', 'Running'),
      'cancelled' => t('已取消', 'Cancelled'),
      'cancelling' => t('取消中', 'Cancelling'),
      _ => t('未完成', 'Failed')
    };
    final name = const {'read', 'restore'}.contains(a.action)
        ? ''
        : ' · ${operation(a.operation)}';
    final range =
        a.range == null ? '' : ' · ${a.range!.$1} – ${a.range!.$2} ${a.unit}';
    final source = '${_sample(a.project)} › ${a.name}';
    return ExpansionTile(
        key: PageStorageKey(a.request),
        title: Text('$action$name  /  $source',
            style: const TextStyle(fontSize: 14)),
        subtitle: Text(
            '$status · ${(a.elapsed.inMilliseconds / 1000).toStringAsFixed(2)} s$range'),
        leading: Icon(a.running
            ? Icons.hourglass_top
            : a.state == 'done'
                ? Icons.check_circle_outline
                : Icons.info_outline),
        trailing: const {'preview', 'archive'}.contains(a.action)
            ? _compare((
                title: '$action$name · $source',
                id: a.request,
                fields: {
                  'project': a.project,
                  'asset': a.asset,
                  'x_unit': a.unit,
                  ...a.parameters
                }
              ))
            : null,
        childrenPadding: const EdgeInsets.only(left: 12, right: 12, bottom: 10),
        expandedCrossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // ExpansionTile stores a bool. Give each SelectableText its own
          // scroll-offset key below the task key so offsets never read that bool.
          if (a.message.isNotEmpty)
            SelectableText(a.message, key: const PageStorageKey('message')),
          SelectableText(
              '${a.request} · ${a.project} › ${a.asset}${a.result != null ? ' › ${a.result}' : ''}',
              key: const PageStorageKey('source')),
          if (!const {'read', 'restore'}.contains(a.action))
            SelectableText(
                const JsonEncoder.withIndent('  ').convert(a.parameters),
                key: const PageStorageKey('parameters'),
                style: const TextStyle(fontSize: 12)),
          Wrap(children: [
            if (a.running && current?.cancellable == true)
              StudioAction(
                  t('取消', 'Cancel'), Icons.cancel_outlined, current!.cancel),
            if (!a.running)
              StudioAction(t('定位来源', 'Locate'), Icons.my_location,
                  () => _openActivity(a)),
            if (!a.running && a.action == 'preview')
              StudioAction(
                  t('复制方法到草稿', 'Copy into draft'),
                  commandIcon('spectrum.recipe'),
                  () => _openActivity(a, copy: true))
          ])
        ]);
  }

  List<WidgetBuilder> _rows() {
    final builders = <WidgetBuilder>[];
    void section(String label, List<WidgetBuilder> children) {
      if (children.isEmpty) return;
      builders.add((_) => StudioHeading('$label · ${children.length}'));
      builders.addAll(children);
    }

    final windows = widget.hub.windows;
    if (windows != null && windows.active) {
      section(t('独立窗口', 'Independent windows'), [
        for (final e in windows.titles.entries)
          if (_include('session', e.value))
            (_) => ListTile(
                leading: Icon(commandIcon(e.key.tool)),
                title: Text(e.value),
                trailing: const Icon(Icons.open_in_new),
                onTap: () {
                  Navigator.pop(context);
                  windows.focus(e.key);
                }),
      ]);
    }
    section(t('本次会话 · 光谱任务', 'Spectrum jobs in this session'), [
      for (final a in widget.sessions.activity)
        if (_include('session',
            '${_sample(a.project)} ${a.name} ${a.project} ${a.asset} ${a.operation} ${operation(a.operation)} ${a.message} ${a.request}',
            attention:
                a.running || !const {'done', 'cancelled'}.contains(a.state)))
          (_) => _activity(a),
    ]);
    section(t('本样品 · 批次', 'Sample batches'), [
      for (final row in batches)
        if (_include('batch',
            '${row['id']} ${row['title']} ${row['template']} ${row['operation']} ${operation(row['operation'])}',
            attention: (row['failed'] ?? 0) > 0 || (row['pending'] ?? 0) > 0))
          (_) => _job(row, false),
    ]);
    section(t('本样品 · 单样品工作流', 'Sample workflows'), [
      for (final row in runs)
        if (_include('workflow',
            '${row['id']} ${row['title']} ${row['template']} ${row['asset']} ${row['failed']}',
            attention: row['failed'] != null ||
                row['paused'] == 1 ||
                (row['cancelled'] != 1 &&
                    (row['completed'] ?? 0) < (row['total'] ?? 0))))
          (_) => _job(row, true),
    ]);
    section(t('本样品 · 归档版本', 'Sample archives'), [
      for (final r in history)
        if (_include('archive',
            '${resultSearchTerms(r, widget.names)} ${r['asset']} ${r['created']}',
            attention:
                (r['params']?['provenance']?['review'] as List? ?? const [])
                    .isNotEmpty))
          (_) => _record(r),
    ]);
    section(t('通知与警告', 'Notices and warnings'), [
      for (final item in widget.messages)
        if (_include('session', item.text))
          (_) => ListTile(
              title: SelectableText(item.text),
              subtitle: Text(item.time.toLocal().toString())),
    ]);
    return builders;
  }

  Widget _filters() {
    final filters = {
      'all': (t('全部', 'All'), Icons.view_list),
      'attention': (t('待处理', 'Attention'), Icons.pending_actions),
      'session': (t('会话', 'Session'), Icons.timelapse),
      'batch': (t('批次', 'Batches'), commandIcon('batch')),
      'workflow': (t('工作流任务', 'Workflow runs'), commandIcon('workflow')),
      'archive': (t('归档', 'Archives'), Icons.archive_outlined),
    };
    return Row(children: [
      SizedBox(
          width: widget.hub.en ? 177 : 136,
          child: DropdownButton<String>(
              isExpanded: true,
              value: group,
              items: [
                for (final e in filters.entries)
                  DropdownMenuItem(
                      value: e.key,
                      child: Row(children: [
                        Icon(e.value.$2, size: 16),
                        const SizedBox(width: 6),
                        Expanded(
                            child: Text(e.value.$1,
                                overflow: TextOverflow.ellipsis)),
                      ]))
              ],
              onChanged: (v) => setState(() => group = v ?? 'all'))),
      const SizedBox(width: 10),
      Expanded(
          child: TextField(
              controller: filter,
              decoration: InputDecoration(
                  isDense: true,
                  hintText: t('名称、方法或编号', 'Name, method or ID'),
                  prefixIcon: const Icon(Icons.search),
                  suffixIcon: query.isEmpty
                      ? null
                      : IconButton(
                          tooltip: t('清除', 'Clear'),
                          onPressed: () => setState(() {
                                filter.clear();
                                query = '';
                              }),
                          icon: const Icon(Icons.clear))),
              onChanged: (v) =>
                  setState(() => query = v.toLowerCase().trim()))),
      IconButton(
          tooltip: t('刷新任务', 'Refresh jobs'),
          onPressed: refreshing || widget.project == null ? null : _reload,
          icon: const Icon(Icons.refresh))
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final h = widget.hub;
    return Dialog(
        insetPadding: const EdgeInsets.all(14),
        child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 780, maxHeight: 675),
            child: Padding(
                padding:
                    const EdgeInsets.symmetric(horizontal: 15, vertical: 8),
                child: ListenableBuilder(
                    listenable: Listenable.merge(
                        [widget.sessions, if (h.windows != null) h.windows!]),
                    builder: (context, _) {
                      final rows = _rows();
                      return Column(children: [
                        StudioHeading(t('任务中心', 'Tasks'),
                            icon: commandIcon('sample.tasks'),
                            action: const CloseButton()),
                        Wrap(children: [
                          StudioAction(
                              t('批量与重试', 'Batch and retry'),
                              commandIcon('batch'),
                              () => Navigator.pop(context, 'batch')),
                          StudioAction(
                              t('工作流', 'Workflows'),
                              commandIcon('workflow'),
                              () => Navigator.pop(context, 'workflow')),
                          StudioAction(
                              t('导出记录', 'Export history'),
                              commandIcon('outputs'),
                              () => Navigator.pop(context, 'outputs')),
                          StudioAction(
                              t('比较 (${selected.length}/2)',
                                  'Compare (${selected.length}/2)'),
                              Icons.compare_arrows_rounded,
                              selected.length != 2 || comparing
                                  ? null
                                  : _showComparison,
                              primary: selected.length == 2),
                          if (selected.isNotEmpty)
                            StudioAction(
                                t('清空勾选', 'Clear selection'),
                                Icons.clear_all,
                                comparing
                                    ? null
                                    : () => setState(selected.clear)),
                        ]),
                        _filters(),
                        if (refreshing ||
                            comparing &&
                                ModalRoute.isCurrentOf(context) != false)
                          const LinearProgressIndicator(),
                        if (!refreshing && messages.isNotEmpty)
                          ConstrainedBox(
                              constraints: const BoxConstraints(maxHeight: 92),
                              child: SingleChildScrollView(
                                  child: StudioNotice(messages.join('\n'),
                                      warning: true))),
                        Expanded(
                            child: rows.isEmpty
                                ? Center(
                                    child: Text(refreshing
                                        ? t('正在读取任务…', 'Loading jobs…')
                                        : t('暂无匹配任务', 'No matching jobs')))
                                : ListView.builder(
                                    key: ValueKey((group, query)),
                                    itemCount: rows.length,
                                    itemBuilder: (ctx, i) => rows[i](ctx))),
                      ]);
                    }))));
  }
}
