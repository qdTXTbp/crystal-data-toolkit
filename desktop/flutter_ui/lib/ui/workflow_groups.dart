import 'package:flutter/material.dart';
import '../api.dart';
import 'report_dialog.dart';
import 'workflow_peak_review.dart';
import 'workflow_color.dart';
import 'workflow_series.dart';
import 'workflow_quantitation.dart';
import 'series_trend.dart';

const groupPath = '/api/desktop/workflows/groups';
const _titles = {
  'preprocess': '预处理',
  'absorption': '吸光度换算',
  'absorption_bands': '吸收带与特征窗口',
  workflowColorOp: workflowColorTitle,
  seriesTrendOp: workflowTrendTitle,
  'peaks': '寻峰',
  'fit': '峰型拟合',
  'cell': '晶胞参数',
  'sites': '分数坐标及占位',
  'simulate': '模拟衍射',
  'gem': '宝石观察',
  'sheet_table': '派生三线表',
  'sheet_grid': '网格制图',
  'sheet_plot': '数据表联动图',
  'paper_table': '论文三线表'
};
const _status = {
  'pending': '未完成',
  'review': '待复核',
  'failed': '失败',
  'done': '已完成'
};

class WorkflowGroupsDialog extends StatefulWidget {
  const WorkflowGroupsDialog(
      {super.key,
      required this.api,
      required this.project,
      required this.anchor,
      required this.flow,
      this.onConfigure});
  final VoidCallback? onConfigure;
  final Api api;
  final String project, anchor;
  final Map? flow;
  @override
  State<WorkflowGroupsDialog> createState() => _GroupState();
}

class _GroupState extends State<WorkflowGroupsDialog> {
  List history = [], catalog = [];
  late final chosen = <String>{widget.anchor};
  String filter = '';
  String? error;
  Map? group;
  bool busy = false, running = false, stop = false, cancelAtBoundary = false;
  bool get cancelled => group?['cancelled'] == true;
  List get items => group?['items'] ?? [];
  int get steps => group?['flow']['spec']['nodes'].length ?? 0;
  int count(String status) => items.where((v) => v['status'] == status).length;
  @override
  void initState() {
    super.initState();
    work(refresh);
  }

  Future<Map> call(String action, [Map<String, dynamic>? extra]) async =>
      await widget.api.postJson(groupPath, {
        'action': action,
        'project': widget.project,
        if (group != null) 'group': group!['id'],
        ...?extra
      });
  Future<void> work(Future<void> Function() fn) async {
    if (busy) return;
    setState(() {
      busy = true;
      error = null;
    });
    try {
      await fn();
    } catch (e) {
      error = e.toString();
    } finally {
      if (mounted)
        setState(() {
          busy = false;
          reviewingSample = false;
          running = false;
        });
    }
  }

  Future<void> refresh() async {
    history = (await call('list'))['groups'];
    if (widget.flow != null)
      catalog = (await call('catalog',
          {'template': widget.flow!['id'], 'asset': widget.anchor}))['items'];
  }

  Future<void> start() async {
    group = await call('start', {
      'asset': widget.anchor,
      'template': widget.flow!['id'],
      'items': [
        for (final row in catalog)
          if (chosen.contains(row['asset']))
            {'project': row['project'], 'asset': row['asset']}
      ]
    });
    history = (await call('list'))['groups'];
  }

  Future<void> restore(String key) async {
    group = await call('status', {'group': key});
  }

  Map<String, dynamic> target(Map row) =>
      {'run': row['run'], 'revision': row['revision']};
  bool reviewingSample = false;
  Future<void> advance(int i, String action) async {
    final selected = items[i];
    final args = target(selected);
    if (action == 'review' && selected['status'] == 'review' &&
        selected['trend_review'] is Map) {
      final preview = await call('trend_preview', args);
      if (!mounted) return;
      setState(() => reviewingSample = true);
      final token = await confirmWorkflowTrend(context, selected['trend_review'], preview,
          '${selected["sample"]} · ${selected["name"]}');
      if (mounted) setState(() => reviewingSample = false);
      if (token == null || !mounted || items[i]['run'] != args['run'] ||
          items[i]['revision'] != args['revision']) return;
      args['trend_confirmation'] = token;
      action = 'step';
    } else if (action == 'review' && selected['status'] == 'review' &&
        selected['color_review'] is Map) {
      setState(() => reviewingSample = true);
      final decision = await confirmWorkflowColor(context, selected['color_review'],
          '${selected["sample"]} · ${selected["name"]}');
      if (mounted) setState(() => reviewingSample = false);
      if (decision == null || !mounted) return;
      args['color_confirmation'] = decision;
      action = 'step';
    } else if (action == 'review' && selected['needs_peaks'] == true) {
      final pending = await call('peak_candidates', args);
      if (!mounted) return;
      setState(() => reviewingSample = true);
      final decision = await chooseWorkflowPeaks(context, pending,
          '${selected["sample"]} · ${selected["name"]}');
      if (mounted) setState(() => reviewingSample = false);
      if (decision == null || !mounted) return;
      args['peak_selection'] = decision;
      action = 'step';
    }
    final row = await call(action, args);
    if (mounted) setState(() => items[i] = row);
  }

  bool get canQuantify =>
      !cancelled &&
      const {'raman', 'ir', 'uvvis'}.contains(group?['flow']['spec']['kind']) &&
      items.length >= 2 &&
      items.every((row) =>
          row['status'] == 'done' && row['project'] == widget.project);

  Future<void> quantify() async {
    final key = group!['id'] as String;
    final catalog = await call('quant_catalog');
    if (!mounted || group?['id'] != key || !canQuantify) return;
    setState(() => reviewingSample = true);
    await showDialog<void>(
        context: context,
        barrierDismissible: false,
        builder: (_) => WorkflowQuantitationDialog(
            catalog: catalog,
            items: items.cast<Map>(),
            submit: (action, body) => call(action, {...body, 'group': key})));
    if (mounted && group?['id'] == key) await restore(key);
  }

  Future<void> setCancelled(bool cancel) async {
    group = await call(cancel ? 'cancel' : 'resume', {
      'members': [for (final item in items) target(item)]
    });
  }

  Future<void> execute(
      {bool retry = false, int? only, bool single = false}) async {
    stop = cancelAtBoundary = false;
    setState(() => running = true);
    for (int i = 0; i < items.length; i++) {
      if (!mounted || stop) break;
      if (only != null && i != only) continue;
      if (retry) {
        if (items[i]['status'] != 'failed') continue;
        await advance(i, 'retry');
      }
      while (mounted && !stop && items[i]['status'] == 'pending' && items[i]['trend_review'] == null) {
        await advance(i, 'step');
        if (single) break;
      }
      if (single) break;
    }
    if (cancelAtBoundary && count('done') < items.length) {
      await setCancelled(true);
    }
  }

  Future<void> replace(Map row) async {
    final alternatives =
        (await call('alternatives', target(row)))['items'] as List;
    if (!mounted) return;
    if (alternatives.isEmpty)
      throw const FormatException('请在失败项所属样品下先导入修正原件，再从恢复任务进入。');
    final asset = await showDialog<String>(
        context: context,
        builder: (c) => AlertDialog(
                title: const Text('换用修正原件'),
                content: SizedBox(
                    width: 500,
                    child: ListView(shrinkWrap: true, children: [
                      Text(
                          '原件「${row['name']}」和失败记录将保留。请选择同一样品下的新输入，后续从质检重新开始。'),
                      for (final v in alternatives)
                        ListTile(
                            title: Text(v['name']),
                            subtitle: Text(description(v)),
                            onTap: () => Navigator.pop(c, v['asset']))
                    ])),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(c),
                      child: const Text('取消'))
                ]));
    if (asset != null && mounted)
      group = await call('replace', {...target(row), 'asset': asset});
  }

  String description(Map v) => [
        if (v['point'] != null) '测点 ${v['point']}',
        if (v['channel'] != null) '通道 ${v['channel']}',
        if (v['axis'] != null)
          '${v['axis']} · ${v['limits'].join(' – ')} · ${v['unit'] ?? '强度单位未记'}',
        if ((v['conditions'] ?? '').isNotEmpty) v['conditions'],
        if (v['reason'] != '') v['reason'].toString()
      ].join('　');
  Widget selection() {
    if (widget.flow == null)
      return Center(child: SingleChildScrollView(child: Column(
          mainAxisSize: MainAxisSize.min, children: [
            const Icon(Icons.account_tree_outlined, size: 36),
            const SizedBox(height: 12),
            const Text('新建任务前，请先在科研工作流中保存模板。也可从上方恢复已有任务。'),
            if (widget.onConfigure != null) ...[
              const SizedBox(height: 8),
              const Text('选择原件和通道，核对节点参数并保存模板，再返回此处勾选同类样品。'),
              const SizedBox(height: 12),
              FilledButton.icon(
                onPressed: busy ? null : () {
                  widget.onConfigure!();
                  Navigator.pop(context);
                },
                icon: const Icon(Icons.arrow_back),
                label: const Text('返回科研工作流设置模板')),
            ],
          ])));
    final trend = (widget.flow!['spec']?['nodes'] as List? ?? const [])
        .where((n) => n['op'] == seriesTrendOp).firstOrNull;
    final visible = catalog
        .where((v) => '${v['sample']} ${v['name']} ${v['point']}'
            .toLowerCase()
            .contains(filter))
        .toList();
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Text(
          '${widget.flow!['title']} v${widget.flow!['version']} · 已选 ${chosen.length}/100 份。首项为当前原件。实验性功能，请核对通道、单位和实验条件。'),
      if (trend != null)
        Text('序列趋势 · ${trendConditions(trend["options"])}。按原始帧序处理，逐样品复核，质检通道不限制帧范围。'),
      Row(children: [
        Expanded(
            child: TextField(
                onChanged: (s) =>
                    setState(() => filter = s.toLowerCase().trim()),
                decoration: const InputDecoration(
                    labelText: '筛选样品、原件或测点', prefixIcon: Icon(Icons.search)))),
        TextButton(
            onPressed: () => setState(() {
                  for (final v in visible) {
                    if (chosen.length >= 100) break;
                    if (v['reason'] == '') chosen.add(v['asset']);
                  }
                }),
            child: const Text('选中可用项')),
        TextButton(
            onPressed: () => setState(() => chosen
              ..clear()
              ..add(widget.anchor)),
            child: const Text('清除选择'))
      ]),
      Expanded(
          child: ListView.builder(
              itemCount: visible.length,
              itemBuilder: (_, i) {
                final row = visible[i], id = row['asset'];
                final selected = chosen.contains(id);
                return CheckboxListTile(
                    value: selected,
                    title: Text(
                        '${row['sample']} · ${row['name']}${id == widget.anchor ? ' （基准）' : ''}'),
                    subtitle: Text(description(row)),
                    onChanged: row['reason'] != '' ||
                            id == widget.anchor ||
                            (!selected && chosen.length >= 100)
                        ? null
                        : (on) => setState(() {
                              if (on == true) {
                                chosen.add(id);
                              } else {
                                chosen.remove(id);
                              }
                            }));
              }))
    ]);
  }

  Widget progress() {
    final done = items.fold<int>(0, (n, v) => n + (v['steps'] as int));
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Text(
          '${group!['flow']['title']} v${group!['flow']['version']}　完成 ${count('done')}/${items.length}　待复核 ${count('review')}　失败 ${count('failed')}'),
      const SizedBox(height: 8),
      LinearProgressIndicator(value: done / (steps * items.length)),
      const SizedBox(height: 8),
      Text(cancelled
          ? '任务已取消，已存结果与失败记录保留。恢复后再选择要执行的步骤。'
          : '每步自动保存。待复核与失败项会暂停，其他原件可以继续。确认复核后警告仍随报告保留。'),
      Expanded(
          child: ListView.builder(
              itemCount: items.length,
              itemBuilder: (_, i) {
                final row = items[i], status = row['status'];
                return Card(
                    child: Padding(
                        padding: const EdgeInsets.all(12),
                        child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                  '${i + 1}　${row['sample']} · ${row['name']}　${_status[status]} ${row['steps']}/$steps',
                                  style:
                                      Theme.of(context).textTheme.titleSmall),
                              Text(description(row)),
                              for (final warning in row['warnings'])
                                Text(warning),
                              if ((row['replaced'] as List).isNotEmpty)
                                Text(
                                    '已替换的原件　${row['replaced'].map((e) => e['name']).join('、')}'),
                              if (row['trend_review'] case final Map pending)
                                PendingTrend(pending: pending),
                              if (!cancelled && status == 'review')
                                OutlinedButton(
                                    onPressed: () =>
                                        work(() => advance(i, 'review')),
                                    child: Text(row['trend_review'] is Map
                                        ? '预览并复核此样品趋势'
                                        : row['color_review'] is Map
                                        ? '复核此样品色度'
                                        : row['needs_peaks'] == true ? '复核此样品峰表并拟合' : '已核对此样品，允许继续')),
                              if (status == 'failed') ...[
                                Text(
                                    '${_titles[row['error']['op']]} · ${row['error']['message']}',
                                    style: TextStyle(
                                        color: Theme.of(context)
                                            .colorScheme
                                            .error)),
                                if (!cancelled)
                                Wrap(children: [
                                  TextButton(
                                      onPressed: () => work(
                                          () => execute(retry: true, only: i)),
                                      child: const Text('重试此项')),
                                  TextButton(
                                      onPressed: () => work(() => replace(row)),
                                      child: const Text('换用修正原件'))
                                ])
                              ],
                              if (!cancelled && status == 'pending')
                                TextButton(
                                    onPressed: () => work(
                                        () => execute(single: true, only: i)),
                                    child: const Text('执行下一步'))
                            ])));
              }))
    ]);
  }

  @override
  Widget build(BuildContext context) => PopScope(
      canPop: !busy,
      child: AlertDialog(
          title: const Text('多样品工作流'),
          content: SizedBox(
              width: 860,
              height: 560,
              child: AbsorbPointer(
                  absorbing: busy,
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Row(children: [
                          Expanded(
                              child: DropdownButton<String>(
                                  isExpanded: true,
                                  hint: const Text('恢复多样品任务'),
                                  value: history
                                          .any((h) => h['id'] == group?['id'])
                                      ? (group?['id'])
                                      : null,
                                  items: [
                                    for (final h in history)
                                      DropdownMenuItem(
                                          value: h['id'],
                                          child: Text(
                                              '${h['title']} v${h['version']} · ${h['total']} 份 · ${h['created']}',
                                              overflow: TextOverflow.ellipsis))
                                  ],
                                  onChanged: (key) =>
                                      work(() => restore(key!)))),
                          IconButton(
                              tooltip: '刷新进度',
                              onPressed: () => work(() async {
                                    if (group != null)
                                      await restore(group!['id']);
                                    await refresh();
                                  }),
                              icon: const Icon(Icons.refresh)),
                          if (group != null)
                            TextButton(
                                onPressed: () => setState(() {
                                      group = null;
                                      filter = '';
                                      error = null;
                                    }),
                                child: const Text('返回选择'))
                        ]),
                        if (busy && !running && !reviewingSample) const LinearProgressIndicator(),
                        if (error != null)
                          Text(error!,
                              style: TextStyle(
                                  color: Theme.of(context).colorScheme.error)),
                        Expanded(
                            child: group == null ? selection() : progress())
                      ]))),
          actions: [
            TextButton(
                onPressed: busy ? null : () => Navigator.pop(context),
                child: const Text('关闭')),
            if (group == null)
              FilledButton(
                  onPressed:
                      busy || widget.flow == null || chosen.length < 2 ? null : () => work(start),
                  child: const Text('建立任务')),
            if (running)
              OutlinedButton(
                  onPressed: stop
                      ? null
                      : () => setState(() => stop = cancelAtBoundary = true),
                  child: const Text('当前步后取消')),
            if (running)
              FilledButton(
                  onPressed: stop ? null : () => setState(() => stop = true),
                  child: Text(stop ? '正在收尾' : '当前步后暂停')),
            if (group != null && !running) ...[
              if (cancelled)
                FilledButton(
                    onPressed: busy ? null : () => work(() => setCancelled(false)),
                    child: const Text('恢复已取消任务'))
              else if (count('done') < items.length)
                TextButton(
                    onPressed: busy ? null : () => work(() => setCancelled(true)),
                    child: const Text('取消任务')),
              if (!cancelled && count('failed') > 0)
                OutlinedButton(
                    onPressed:
                        busy ? null : () => work(() => execute(retry: true)),
                    child: const Text('只重试失败项')),
              if (!cancelled && count('pending') > 0)
                FilledButton(
                    onPressed: busy ? null : () => work(() => execute()),
                    child: const Text('运行待处理项')),
              if (items.isNotEmpty && items.first['status'] == 'done')
                TextButton(
                    onPressed: busy
                        ? null
                        : () => Navigator.pop(
                            context,
                            items.first['results']
                                [group!['flow']['spec']['nodes'].last['op']]),
                    child: const Text('打开基准末步结果')),
              if (canQuantify)
                OutlinedButton.icon(
                    icon: const Icon(Icons.science_outlined),
                    onPressed: busy ? null : () => work(quantify),
                    label: const Text('整批定量与质控')),
              if (count('done') > 0)
                OutlinedButton.icon(
                    icon: const Icon(Icons.summarize_outlined),
                    onPressed: busy
                        ? null
                        : () => showDialog<void>(
                            context: context,
                            barrierDismissible: false,
                            builder: (_) => ReportDialog(group!, widget.api)),
                    label: const Text('对照统计与出版'))
            ]
          ]));
}
