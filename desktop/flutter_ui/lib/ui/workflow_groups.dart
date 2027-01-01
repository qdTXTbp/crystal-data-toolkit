import 'package:flutter/material.dart';
import '../api.dart';
import 'report_dialog.dart';
import 'workflow_nodes.dart';
import 'report_frame.dart';
import 'workflow_peak_review.dart';
import 'workflow_color.dart';
import 'workflow_conditions.dart';
import 'workflow_series.dart';
import 'workflow_quantitation.dart';
import 'ordered_sources.dart';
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
  'sites': '分数坐标与占位率',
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
      this.onConfigure,this.english=false});
  final bool english;
  final VoidCallback? onConfigure;
  final Api api;
  final String project, anchor;
  final Map? flow;
  @override
  State<WorkflowGroupsDialog> createState() => _GroupState();
}

class _GroupState extends State<WorkflowGroupsDialog> {
  List history = [], catalog = [];
  String t(String zh,String en)=>widget.english?en:zh;
  String? reviewMode;
  num? freeBytes;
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
    if (widget.flow != null){
      final data=await call('catalog',{'template':widget.flow!['id'],'asset':widget.anchor});
      if(!mounted)return;
      if(data['review']!=null&&(data['review']!='source-v1'||data['template']!=widget.flow!['id'])){
        throw FormatException(t('模板版本已变化，请重新打开。','Template version changed. Reopen this workflow.'));
      }
      reviewMode=data['review'];freeBytes=data['free_bytes'];
      catalog=data['items'];
    }
  }

  String _name(String op)=>widget.english?reportOperation(op,true):
       (_titles[op]??const {'source':'原件','quality':'质量检查','layout':'排版','statistics':'统计',
        'report':'报告','export':'导出'}[op]??reportOperation(op,false));
  Future<bool> confirmSources(List<Map> picked)async{
    final flow=widget.flow!,spec=flow['spec'];
    final nodes=spec['nodes'] as List;
    final output=spec['output'] as List? ?? [];
    final available=freeBytes==null?'—':'${(freeBytes!/1073741824).toStringAsFixed(2)} GiB';
    final expected= picked.length*(nodes.length-1);
    setState(()=>reviewingSample=true);
    try{
      return await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
        title:Text(t('核对 ${picked.length} 份原件','Review ${picked.length} sources')),
        content:SizedBox(width:630,child:SingleChildScrollView(child:Column(
          crossAxisAlignment:CrossAxisAlignment.stretch,children:[
            Text('${flow['title']} · v${flow['version']}',
              style:Theme.of(ctx).textTheme.titleMedium),
            for(final n in [...nodes,...output])
              Text('${_name(n['from'])} → ${_name(workflowNodeId(n))}  ${n['options']??''}'),
            Text(t('预计最多归档 $expected 个结果版本。建立任务后按需执行，报告导出另选位置。',
              'Up to $expected archived results. Run steps after creation. Choose a destination separately for reports.')),
            Text(t('样品库可用空间 $available。请预留计算和导出空间。','Available sample storage $available. Allow space for results and exports.')),
            const Divider(),
            Text(t('包含已被筛选条件隐藏的勾选项。','Includes selected items hidden by the current filter.')),
            for(final (i,row) in picked.indexed)
              Padding(key:ValueKey('workflow-selected-${row['asset']}'),padding:const EdgeInsets.symmetric(vertical:7),
                child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
                  Text('${i+1} · ${row['sample']} · ${row['name']}',
                    style:Theme.of(ctx).textTheme.titleSmall),
                  Text(description(row)),
                  SelectableText('SHA-256 ${row['sha256']}',style:Theme.of(ctx).textTheme.bodySmall),
                ])),
          ]))),
         actions:[
           TextButton(onPressed:()=>Navigator.pop(ctx,false),child:Text(t('返回选择','Back to selection'))),
           FilledButton(key:const Key('workflow-confirm-group'),onPressed:()=>Navigator.pop(ctx,true),
             child:Text(t('确认建立','Create group'))),
         ]))??false;
    }finally{
      if(mounted)setState(()=>reviewingSample=false);
    }
  }

  Future<void> start() async {
    final picked=catalog.whereType<Map>().where((r)=>chosen.contains(r['asset'])).toList();
    if(picked.length!=chosen.length||picked.isEmpty||picked.first['asset']!=widget.anchor||
      picked.any((r)=>r['reason']!=''||reviewMode!=null&&r['review'] is! String)){
      throw FormatException(t('勾选项已变化，请刷新列表并重新选择。','Selection changed. Refresh and select sources again.'));
    }
    if(reviewMode!=null&&(!await confirmSources(picked)||!mounted))return;
    final next=await call('start', {
      'asset': widget.anchor,
      'template': widget.flow!['id'],
      if(reviewMode!=null)'review':reviewMode,
      'items': [
        for (final row in picked)
            {'project': row['project'], 'asset': row['asset'],
              if(reviewMode!=null)'review':row['review']}
      ]
    });
    if(!mounted)return;
    if(reviewMode!=null&&(next['project']!=widget.project||next['flow']?['id']!=widget.flow!['id']||
      next['items'] is! List||next['items'].length!=picked.length||
      picked.indexed.any((entry){
        final (i,r)=entry;
        final current=next['items'][i];
        return current['asset']!=r['asset']||current['project']!=r['project']||current['sha256']!=r['sha256'];
      }))){
        throw FormatException(t('任务回执与已核对清单不一致，请先检查任务历史。','Returned sources differ. Check the group history before continuing.'));
    }
    group=next;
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
    if (action == 'review' && selected['status']=='review' && selected['research_review'] is Map) {
      final pending=selected['research_review'];
      setState(()=>reviewingSample=true);
      final decision=await confirmResearchConditions(context,pending,
        sample:'${selected["sample"]} · ${selected["name"]}',node:_name(pending['node_id']),
        sourceHash:selected['sha256'],english:widget.english);
      if(mounted)setState(()=>reviewingSample=false);
      if(decision==null||!mounted||items[i]['run']!=args['run']||items[i]['revision']!=args['revision'])return;
      args['research_confirmation']=decision;
      args['node']=pending['node_id'];
      action='step';
    } else if (action == 'review' && selected['status'] == 'review' &&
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
    if(!mounted)return;
    if(row['run']!=selected['run']||row['asset']!=selected['asset']||
       row['project']!=selected['project']||
       (selected['sha256']!=null&&row['sha256']!=selected['sha256'])){
       throw FormatException(t('返回进度与原件不符，请刷新任务。','Returned step belongs to another source. Refresh the group.'));
    }
    setState(() => items[i] = row);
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
      throw FormatException(t('请先在失败项所属样品下导入修正后的原件，再从「恢复多样品任务」中选择原任务。','Import a corrected file into this sample, then reopen the group.'));
    final asset = await showDialog<String>(
        context: context,
        builder: (c) => AlertDialog(
                title: Text(t('换用修正原件','Replace source')),
                content: SizedBox(
                    width: 500,
                    child: ListView(shrinkWrap: true, children: [
                      Text(
                          t('原件「${row['name']}」和失败记录将保留。请选择同一样品下的新输入，后续从质检重新开始。',
                            'Keep ${row['name']} and its failure history. Choose another source in this sample and restart at quality review.')),
                      for (final v in alternatives)
                        ListTile(
                            title: Text(v['name']),
                            subtitle: Text(description(v)),
                            onTap: () => Navigator.pop(c, v['asset']))
                    ])),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(c),
                      child: Text(t('取消','Cancel')))
                ]));
    if (asset != null && mounted)
      group = await call('replace', {...target(row), 'asset': asset});
  }

  String description(Map v) => [
        if (v['point'] != null) t('测点 ${v['point']}','Point ${v['point']}'),
        if (v['channel'] != null) t('通道 ${v['channel']}','Channel ${v['channel']}'),
        if (v['axis'] != null)
          '${v['axis']} · ${v['limits'].join(' – ')} · ${v['unit'] ?? t('强度单位未记','Signal unit unspecified')}',
        if ((v['conditions'] ?? '').isNotEmpty) v['conditions'],
        if (v['reason'] != '') v['reason'].toString()
      ].join('　');
  // Scroll the explanation and filters with the rows so short windows can
  // still reach the last source. Keep large catalogs lazily built.
  Widget _rows(String key, List<Widget> header, int count, IndexedWidgetBuilder builder) {
    return CustomScrollView(
      key: ValueKey(key),
      slivers: [
        SliverToBoxAdapter(
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children:header)),
        SliverList.builder(itemCount:count,itemBuilder:builder),
      ],
    );
  }

  Widget selection() {
    if (widget.flow == null)
      return Center(child: SingleChildScrollView(child: Column(
          mainAxisSize: MainAxisSize.min, children: [
            const Icon(Icons.account_tree_outlined, size: 36),
            const SizedBox(height: 12),
            Text(t('新建任务前，请先在科研工作流中保存模板。也可从上方恢复已有任务。','Save a workflow template first, or resume a group above.')),
            if (widget.onConfigure != null) ...[
              const SizedBox(height: 8),
              Text(t('选择原件和通道，核对节点参数并保存模板，再返回此处勾选同类样品。','Select a source and channel, check the nodes, save a template and return here.')),
              const SizedBox(height: 12),
              FilledButton.icon(
                onPressed: busy ? null : () {
                  widget.onConfigure!();
                  Navigator.pop(context);
                },
                icon: const Icon(Icons.arrow_back),
                label: Text(t('返回科研工作流设置模板','Configure a workflow template'))),
            ],
          ])));
    final trends = (widget.flow!['spec']?['nodes'] as List? ?? const [])
        .where((n) => n['op'] == seriesTrendOp);
    final visible = catalog
        .where((v) => '${v['sample']} ${v['name']} ${v['point']}'
            .toLowerCase()
            .contains(filter))
        .toList();
    return OrderedSources(
      key: const ValueKey('workflow-group-sources'),
      rows: catalog, visible: visible, field: 'asset',
      anchor: widget.anchor, enabled: !busy,
      changed: (order) => setState(() => catalog = order),
      header: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Text(
          t('${widget.flow!['title']} v${widget.flow!['version']} · 已选 ${chosen.length}/100 份。当前原件为基准。「选中可用项」会追加筛选结果中的可用原件。实验性功能，请核对通道、单位和实验条件。',
            '${widget.flow!['title']} v${widget.flow!['version']} · ${chosen.length}/100 selected. The current source is the reference. “Select eligible” adds matching sources to your current selection. Check units, channels and acquisition conditions.')),
      for (final trend in trends)
        Text(t('${_name(workflowNodeId(trend))} · ${trendConditions(trend["options"])}。按原始帧序处理，逐样品复核，质检通道不限制帧范围。',
           '${_name(workflowNodeId(trend))} · ${trend['options']}. Review frame order and range separately for each sample.')),
      Row(children: [
        Expanded(
            child: TextField(
                onChanged: (s) =>
                    setState(() => filter = s.toLowerCase().trim()),
                decoration: InputDecoration(
                    labelText: t('筛选样品、原件或测点','Filter sample, file or point'), prefixIcon: const Icon(Icons.search)))),
        TextButton(
            onPressed: () => setState(() {
                  for (final v in visible) {
                    if (chosen.length >= 100) break;
                    if (v['reason'] == '') chosen.add(v['asset']);
                  }
                }),
            child: Text(t('选中可用项','Select eligible'))),
        TextButton(
            onPressed: () => setState(() => chosen
              ..clear()
              ..add(widget.anchor)),
            child: Text(t('仅保留基准','Keep reference only')))
      ]),
    ]), buildRow: (row) {
      final id = row['asset'];
      final selected = chosen.contains(id);
      return CheckboxListTile(
          value: selected,
          title: Text(
              '${row['sample']} · ${row['name']}${id == widget.anchor ? t(' （基准）',' (reference)') : ''}'),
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
    });
  }

  Widget progress() {
    final done = items.fold<int>(0, (n, v) => n + (v['steps'] as int));
    return _rows('workflow-group-progress', [
      Text(
          t('${group!['flow']['title']} v${group!['flow']['version']}　完成 ${count('done')}/${items.length}　待复核 ${count('review')}　失败 ${count('failed')}',
            '${group!['flow']['title']} v${group!['flow']['version']} · Done ${count('done')}/${items.length} · Review ${count('review')} · Failed ${count('failed')}')),
      const SizedBox(height: 8),
      LinearProgressIndicator(value: done / (steps * items.length)),
      const SizedBox(height: 8),
      Text(cancelled
          ? t('任务已取消，已存结果与失败记录保留。恢复后再选择要执行的步骤。','Cancelled. Results and failures are retained. Resume to choose the next step.')
          : t('每步自动保存。待复核与失败项会暂停，其他原件可以继续。确认复核后警告仍随报告保留。','Each step is saved. Failed and flagged items pause independently. Reports retain warnings after review.')),
    ], items.length, (_, i) {
      final row = items[i], status = row['status'];
      return Card(
          child: Padding(
              padding: const EdgeInsets.all(12),
              child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                        '${i + 1}　${row['sample']} · ${row['name']}　${widget.english?status:_status[status]} ${row['steps']}/$steps',
                        style:
                            Theme.of(context).textTheme.titleSmall),
                    Text(description(row)),
                    for (final warning in row['warnings'])
                      Text(warning),
                    if ((row['failures'] as List? ?? []).isNotEmpty)
                      ExpansionTile(title:Text(t('失败记录与保留版本','Failures and retained versions')),
                        tilePadding:EdgeInsets.zero,children:[
                          for(final entry in row['failures'])
                            ListTile(title:Text('r${entry['revision']} · ${_name(entry['op'])} · ${entry['message']}'),
                              subtitle:SelectableText('${entry['updated']} · ${entry['upstream']}')),
                        ]),
                    if ((row['replaced'] as List).isNotEmpty)
                      Text(
                          t('已替换的原件　','Replaced sources · ')+row['replaced'].map((e) => e['name']).join(' / ')),
                    if (row['trend_review'] case final Map pending)
                      PendingTrend(pending: pending),
                    if (!cancelled && status == 'review')
                      OutlinedButton(
                          onPressed: () =>
                              work(() => advance(i, 'review')),
                          child: Text(row['research_review'] is Map
                              ? t('复核样品条件','Review sample conditions')+' · '+_name(row['research_review']['node_id'])
                              : row['trend_review'] is Map
                              ? t('预览并复核此样品趋势','Review series trend')
                              : row['color_review'] is Map
                              ? t('复核此样品色度','Review color')
                              : row['needs_peaks'] == true ? t('复核此样品峰表并拟合','Review peaks and fit') : t('已核对此样品，允许继续','Confirm this sample'))),
                    if (status == 'failed') ...[
                      Text(
                          '${_name(row['error']['op'])} · ${row['error']['message']}',
                          style: TextStyle(
                              color: Theme.of(context)
                                  .colorScheme
                                  .error)),
                      if (!cancelled)
                      Wrap(children: [
                        TextButton(
                            onPressed: () => work(
                                () => execute(retry: true, only: i)),
                            child: Text(t('重试此项','Retry item'))),
                        TextButton(
                            onPressed: () => work(() => replace(row)),
                            child: Text(t('换用修正原件','Replace source')))
                      ])
                    ],
                    if (!cancelled && status == 'pending')
                      TextButton(
                          onPressed: () => work(
                              () => execute(single: true, only: i)),
                          child: Text(t('执行下一步','Run next step')))
                  ])));
    });
  }

  @override
  Widget build(BuildContext context) => WorkflowReportFrame(
          title: t('多样品工作流','Multi-sample workflow'),
          english:widget.english,busy:busy,scrollBody:false,
          icon:Icons.account_tree_outlined,
          body: AbsorbPointer(
                  absorbing: busy,
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Row(children: [
                          Expanded(
                              child: DropdownButton<String>(
                                  isExpanded: true,
                                  hint: Text(t('恢复多样品任务','Resume group')),
                                  value: history
                                          .any((h) => h['id'] == group?['id'])
                                      ? (group?['id'])
                                      : null,
                                  items: [
                                    for (final h in history)
                                      DropdownMenuItem(
                                          value: h['id'],
                                          child: Text(
                                              '${h['title']} v${h['version']} · ${h['total']} ${t('份','sources')} · ${h['created']}',
                                              overflow: TextOverflow.ellipsis))
                                  ],
                                  onChanged: (key) =>
                                      work(() => restore(key!)))),
                          IconButton(
                              tooltip: t('刷新进度','Refresh progress'),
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
                                child: Text(t('返回选择','Back to selection')))
                        ]),
                        if (busy && !running && !reviewingSample) const LinearProgressIndicator(),
                        if (error != null)
                          ConstrainedBox(
                            constraints:BoxConstraints(maxHeight:MediaQuery.sizeOf(context).height*.15),
                            child:SingleChildScrollView(primary:false,child:Text(error!,
                              style: TextStyle(
                                  color: Theme.of(context).colorScheme.error)))),
                        Expanded(
                            child: group == null ? selection() : progress())
                      ])),
          actions: [
            if (group == null)
              FilledButton(
                  onPressed:
                      busy || widget.flow == null || chosen.length < 2 ? null : () => work(start),
                  child: Text(t('建立任务','Create task'))),
            if (running)
              OutlinedButton(
                  onPressed: stop
                      ? null
                      : () => setState(() => stop = cancelAtBoundary = true),
                  child: Text(t('当前步后取消','Cancel after step'))),
            if (running)
              FilledButton(
                  onPressed: stop ? null : () => setState(() => stop = true),
                  child: Text(stop ? t('正在收尾','Finishing') : t('当前步后暂停','Pause after step'))),
            if (group != null && !running) ...[
              if (cancelled)
                FilledButton(
                    onPressed: busy ? null : () => work(() => setCancelled(false)),
                    child: Text(t('恢复已取消任务','Resume cancelled run')))
              else if (count('done') < items.length)
                TextButton(
                    onPressed: busy ? null : () => work(() => setCancelled(true)),
                    child: Text(t('取消任务','Cancel run'))),
              if (!cancelled && count('failed') > 0)
                OutlinedButton(
                    onPressed:
                        busy ? null : () => work(() => execute(retry: true)),
                    child: Text(t('只重试失败项','Retry failed items only'))),
              if (!cancelled && count('pending') > 0)
                FilledButton(
                    onPressed: busy ? null : () => work(() => execute()),
                    child: Text(t('运行待处理项','Run pending items'))),
              if (items.isNotEmpty && items.first['status'] == 'done')
                TextButton(
                    onPressed: busy
                        ? null
                        : () => Navigator.pop(
                            context,
                            items.first['results']
                                [workflowNodeId(group!['flow']['spec']['nodes'].last)]),
                    child: Text(t('打开基准末步结果','Open reference output'))),
              if (canQuantify)
                OutlinedButton.icon(
                    icon: const Icon(Icons.science_outlined),
                    onPressed: busy ? null : () => work(quantify),
                    label: Text(t('整批定量与质控','Group quantitation and QC'))),
              if (count('done') > 0)
                OutlinedButton.icon(
                    icon: const Icon(Icons.summarize_outlined),
                    onPressed: busy
                        ? null
                        : () => showDialog<void>(
                            context: context,
                            barrierDismissible: false,
                            builder: (_) => ReportDialog(group!, widget.api, english: widget.english)),
                    label: Text(t('对照统计与出版','Statistics and publication')))
            ]
          ]);
}
