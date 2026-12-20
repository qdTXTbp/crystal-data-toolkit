import 'dart:convert';

import 'package:flutter/material.dart';
import 'figure_panels.dart';
import '../api.dart';
import 'sample_browser.dart';

const reportPath = '/api/desktop/workflows/groups';
const reportTypes = {
  'experiment': '实验记录',
  'supplement': '论文附表',
  'comparison': '样品对照'
};
const reportOps = {
  'preprocess': '预处理',
  'absorption': '吸光度换算',
  'absorption_bands': '吸收带与特征窗口',
  'colorimetry': 'CIE 透射色度',
  'series_trend': '序列特征窗趋势',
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
const statisticsSources = {'peaks', 'fit', 'gem', 'cell'};
const statisticsLabels = {
  'project': '样品',
  'all': '全部原件',
  'point': '测点',
  'temperature_c': '温度 °C',
  'direction': '方向',
  'treatment': '处理状态',
};
const _formats = {'html': 'HTML', 'pdf': 'PDF', 'docx': 'Word', 'tex': 'LaTeX'};

class ReportDialog extends StatefulWidget {
  const ReportDialog(this.source, this.api,
      {super.key, this.setup = false, this.single = false, this.newStatistics = false, this.target});
  final Map source;
  final Api api;
  final bool setup, single, newStatistics;
  final String? target;
  @override
  State<ReportDialog> createState() => _ReportState();
}

class _ReportState extends State<ReportDialog> {
  late final Map spec = widget.source['flow']['spec'];
  late final List ops = [
    for (final n in spec['nodes'])
      if (n['op'] != 'quality') n['op']
  ];
  late final List? output = spec['output'];
  late final Map? stats = output?.first['op'] == 'statistics'
      ? output!.first['options']
      : null;
  late final List? branch = stats == null ? output : output!.sublist(1);
  late bool grouped = statisticsSources.contains(op) &&
      (widget.newStatistics || stats != null);
  late String groupBy = groups.contains(stats?['group_by'])
      ? stats!['group_by']
      : 'project';
  Set<String> get groups => {
        'project', 'all',
        if (op != 'cell') ...{'point', 'direction', 'treatment'},
        if (peaks) 'temperature_c',
      };
  late final bool fixed = !widget.setup && branch != null;
  late String op = widget.target ?? output?[0]['from'] ?? ops.last;
  late final Map old = branch?[0]['options'] ?? {};
  late final Map report = {...?branch?[1]['options'], ...?stats};
  late String kind =
      report['kind'] ?? (widget.single ? 'experiment' : 'comparison');
  late final Set<String> formats =
      Set<String>.from(branch?[2]['options']['formats'] ?? ['html']);
  late String field = report['field'] ?? '相对密度';
  late String lo = report['window']?[0]?.toString() ?? '',
      hi = report['window']?[1]?.toString() ?? '';
  late int width = old['width'] ?? 85, dpi = old['dpi'] ?? 300;
  late bool mono = old['mono'] ?? false, docx = old['docx'] ?? false;
  bool confirmed = false, busy = false, stopping = false;
  late Map? plate = old['plate'];
  Map? preview, job;
  String? error, path, cancelledExport;
  bool get peaks => op == 'peaks' || op == 'fit';
  bool get measure =>
      op == 'gem' || op == 'cell' || (peaks && lo.isNotEmpty && hi.isNotEmpty);
  Map get style => {
        for (final k in old.keys)
          if (k != 'plate') k: old[k],
        'width': width,
        'dpi': dpi,
        'mono': mono,
        'docx': docx,
        if (plate != null) 'plate': plate,
      };

  Future<void> editPlate() async {
    final List? items =
        widget.setup || widget.single ? null : widget.source['items'];
    final count = widget.setup ? 100 : items?.length ?? 1;
    final records = <Map>[];
    for (var i = 0; i < count; i++) {
      final item = items?[i];
      if (item != null && item['status'] != 'done') continue;
      final name = item == null ? '' : ' · ${item['sample']} · ${item['name']}';
      for (final k in ops) {
        records.add({
          'id': '${i + 1}:$k',
          'operation': k,
          'label': '第 ${i + 1} 项 · ${reportOps[k]}$name'
        });
      }
    }
    if (records.length < 2) {
      setState(() => error = '多子图至少需要两个已完成的分析结果，可使用不同节点或不同样品。');
      return;
    }
    final layout = await showDialog<Map>(
        context: context,
        builder: (_) => FigurePanels(
            api: widget.api,
            project: widget.source['project'] ?? '',
            initial: records.first['id'],
            records: records,
            assets: const [],
            methods: reportOps,
            workflowLayout: plate ?? const {}));
    if (mounted && layout != null) change(() => plate = layout);
  }

  Widget plateControl() =>
      Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        if (!fixed)
          Wrap(spacing: 8, children: [
            OutlinedButton.icon(
                onPressed: editPlate,
                icon: const Icon(Icons.dashboard_customize_outlined),
                label: Text(plate == null ? '添加多子图' : '编辑多子图')),
            if (plate != null)
              TextButton(
                  onPressed: () => change(() => plate = null),
                  child: const Text('移除多子图'))
          ]),
        if (plate != null) ...[
          Text(
              '图 1 · 多子图对照　${plate!['width']} × ${plate!['height']} mm · ${plate!['dpi']} dpi${plate!['mono'] ? ' · 黑白' : ''}'),
          for (final (i, p) in (plate!['panels'] as List).indexed)
            Text(
                '${String.fromCharCode(65 + i)} · 第 ${p['item']} 项 · ${reportOps[p['op']]}'),
          const Text('序号对应任务中的原件顺序。预览汇总时校验来源，完整多子图见 0000.zip。'),
        ],
      ]);
  void change(VoidCallback fn, {bool reset = false}) => setState(() {
        fn();
        preview = null;
        error = null;
        cancelledExport = null;
        path = null;
        job = null;
        if (reset) confirmed = false;
      });
  Map<String, dynamic> options() {
    final a = double.tryParse(lo), b = double.tryParse(hi);
    if (peaks &&
        (lo.isNotEmpty || hi.isNotEmpty) &&
        (a == null || b == null || !a.isFinite || !b.isFinite || a >= b)) {
      throw const FormatException('请填写递增的完整窗口，或同时留空。');
    }
    return {
      'kind': kind,
      if (peaks && lo.isNotEmpty) 'window': [a, b],
      if (op == 'gem') 'field': field
    };
  }

  Future<Map> call(String action, Map<String, dynamic> payload) async =>
      await widget.api.postJson(reportPath,
          {'action': action, 'project': widget.source['project'], ...payload});
  Future<void> submit(bool export, {bool statistics = false}) async {
    setState(() {
      busy = true;
      error = null;
      path = null;
      cancelledExport = null;
      stopping = false;
      job = null;
    });
    try {
      if (widget.setup) {
        final params = options();
        if (grouped && peaks && !params.containsKey('window')) {
          throw const FormatException('连接多样品统计时须指定峰位窗口。');
        }
        final result = await widget.api.postJson('/api/desktop/workflows', {
          'action': 'validate',
          'spec': {
            ...spec,
            'schema': 2,
            'output': [
              if (grouped)
                {
                  'op': 'statistics',
                  'from': op,
                  'options': {
                    'group_by': groupBy,
                    if (peaks) 'window': params['window'],
                    if (op == 'gem') 'field': field,
                  }
                },
              {'op': 'layout', 'from': grouped ? 'statistics' : op, 'options': style},
              {'op': 'report', 'from': 'layout', 'options': grouped ? {'kind': kind} : params},
              {
                'op': 'export',
                'from': 'report',
                'options': {'formats': formats.toList()}
              }
            ]
          }
        });
        if (mounted) Navigator.pop(context, result['spec']['output']);
        return;
      }
      final action = statistics ? 'statistics' : export ? 'export_start' : 'summary';
      final response = await call(action, {
        if (widget.single)
          'single': widget.source['id']
        else
          'group': widget.source['id'],
        if (!fixed) ...{
          'operation': op,
          ...options(),
          'style': style,
          'formats': formats.toList()
        },
        'confirmed': measure && confirmed,
        if (grouped && !statistics)
          'statistics_token': preview!['statistics_token'],
        if (export) 'token': preview!['token']
      });
      if (!export) {
        preview = response;
        return;
      }
      await follow(response);
    } on ExportCancelled catch (e) {
      // No job started. The user can retry with the same reviewed summary.
      cancelledExport = e.toString();
    } catch (e) {
      error = e.toString();
      if (job == null) preview = null;
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> follow(Map status) async {
    while (mounted) {
      setState(() => job = status);
      switch (status['status']) {
        case 'done':
          final result = status['result'];
          final reused = result['reused'] ?? 0;
          final note = reused > 0 ? '已校验并复用 $reused 份图表。' : '';
          path =
              '已导出 ${result['exported']} 份，跳过 ${result['skipped']} 份。$note\n${result['path']}';
          return;
        case 'failed':
          preview = null;
          error = status['message'];
          return;
        case 'cancelled':
          error = status['message'];
          return;
        case 'queued':
        case 'running':
        case 'cancelling':
        case 'committing':
          break;
        default:
          throw const FormatException('无法识别导出进度。');
      }
      await Future<void>.delayed(const Duration(milliseconds: 300));
      if (!mounted) return;
      status = await call('export_status', {'job': status['job']});
    }
  }

  bool get live => const {'queued', 'running', 'cancelling', 'committing'}
      .contains(job?['status']);
  Future<void> reconnect() async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      await follow(await call('export_status', {'job': job!['job']}));
    } catch (e) {
      error = e.toString();
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> cancel() async {
    setState(() => stopping = true);
    try {
      await call('export_cancel', {'job': job!['job']});
    } catch (e) {
      if (mounted)
        setState(() {
          error = e.toString();
          stopping = false;
        });
    }
  }

  Widget statisticsSettings() => Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        FilterChip(
            label: const Text('多样品统计节点'),
            selected: grouped,
            onSelected: (value) => change(() => grouped = value)),
        if (grouped) ...[
          const Text('先按原件分组，再排版与导出。保存模板后请通过“多样品工作流”执行。'),
          Wrap(spacing: 8, crossAxisAlignment: WrapCrossAlignment.center, children: [
            const Text('分组依据'),
            for (final key in groups)
              ChoiceChip(
                  selected: groupBy == key,
                  label: Text(statisticsLabels[key]!),
                  onSelected: (_) => change(() => groupBy = key)),
          ]),
          const Text('缺少分组条件的原件保留明细，不参与计算。每组分别列出有效数、均值、样本标准差、中位数和范围。'),
        ]
      ]);

  Widget chooser() =>
      Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        const Text('上游结果'),
        Wrap(spacing: 8, children: [
          for (final k in ops)
            ChoiceChip(
                label: Text(reportOps[k]!),
                selected: k == op,
                onSelected: (_) => change(() {
                      final wasGrouped = grouped;
                      op = k;
                      grouped = wasGrouped && statisticsSources.contains(k);
                      if (!groups.contains(groupBy)) groupBy = 'project';
                    }, reset: true))
        ]),
        if (widget.setup && statisticsSources.contains(op))
          statisticsSettings(),
        Wrap(
            spacing: 10,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Text('版宽 $width mm'),
              SizedBox(
                  width: 205,
                  child: Slider(
                      min: 70,
                      max: 220,
                      divisions: 150,
                      value: width.toDouble(),
                      onChanged: (v) => change(() => width = v.round()))),
              DropdownButton<int>(
                  value: dpi,
                  items: [
                    for (final k in [300, 600])
                      DropdownMenuItem(value: k, child: Text('$k dpi'))
                  ],
                  onChanged: (v) => change(() => dpi = v!)),
              FilterChip(
                  label: const Text('黑白打印'),
                  selected: mono,
                  onSelected: (v) => change(() => mono = v)),
              FilterChip(
                  label: const Text('子包附 Word 表格'),
                  selected: docx,
                  onSelected: (v) => change(() => docx = v))
            ]),
        const Divider(),
        Wrap(spacing: 8, children: [
          for (final t in reportTypes.entries)
            ChoiceChip(
                label: Text(t.value),
                selected: kind == t.key,
                onSelected: (_) => change(() => kind = t.key))
        ]),
        Text({
          'experiment': '先列实验方法及条件，附结果图、图注和来源。',
          'comparison': '先列样品与统计表，再列实验条件、结果图及来源。',
          'supplement': '优先展示表格与数据来源，单项图件保留在编号子包。'
        }[kind]!),
        if (op == 'sheet_plot') const Text('沿用每份派生表的坐标方向和出图范围，原始读数保留在图表子包。'),
        if (peaks) ...[
          Text(
              '统计窗口 · ${widget.single ? '原件横轴单位' : widget.source['items'][0]['axis']}。只统计完整覆盖且无警告的唯一峰。${grouped ? '统计节点必须填写窗口。' : '两端留空只汇总。'}'),
          Row(children: [
            for (final first in [true, false])
              Expanded(
                  child: TextFormField(
                      initialValue: first ? lo : hi,
                      decoration:
                          InputDecoration(labelText: first ? '窗口下限' : '窗口上限'),
                      onChanged: (v) => change(() {
                            if (first) {
                              lo = v.trim();
                            } else {
                              hi = v.trim();
                            }
                          }, reset: true)))
          ])
        ],
        if (op == 'gem')
          DropdownButton<String>(
              value: field,
              items: [
                for (final k in ['折射率下限', '折射率上限', '双折射实测值', '相对密度'])
                  DropdownMenuItem(value: k, child: Text(k))
              ],
              onChanged: (v) => change(() => field = v!, reset: true)),
        Wrap(
            spacing: 8,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              const Text('报告格式'),
              for (final pair in _formats.entries)
                FilterChip(
                    label: Text(pair.value),
                    selected: formats.contains(pair.key),
                    onSelected: pair.key == 'html'
                        ? null
                        : (v) => change(() {
                              if (v) {
                                formats.add(pair.key);
                              } else {
                                formats.remove(pair.key);
                              }
                            }))
            ]),
        if (formats.contains('tex'))
          const Text('解压后在报告目录中用 XeLaTeX 编译两次，需要 ctexart。'),
      ]);
  @override
  Widget build(BuildContext context) => PopScope(
      canPop: !busy,
      child: AlertDialog(
          title: Text(widget.setup ? '配置排版、报告与导出' : '对照统计与出版'),
          content: SizedBox(
              width: 840,
              child: SingleChildScrollView(
                  child: AbsorbPointer(
                      absorbing: busy || live,
                      child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            Text(widget.setup
                                ? '模板保存版式和格式。导出前仍需核对归档结果并点击导出。'
                                : '实验性功能，发表前请复核。出版包包含样品名、实验条件和完整结果。'),
                            if (fixed) ...[
                              Text(
                                  '${reportOps[op]} → $width mm · $dpi dpi → ${reportTypes[kind]} → ${formats.map((k) => _formats[k]).join(' / ')}'),
                              if (grouped) ...[
                                Text('多样品统计 · 按${statisticsLabels[groupBy]}分组'),
                                const Text('先执行统计，核对各组读数、排除原因和来源序号，再预览报告。更新上游结果后须重新执行。')
                              ],
                              if (peaks && lo.isNotEmpty)
                                Text('统计闭区间 [$lo, $hi]，使用原件横轴单位。'),
                              if (op == 'gem') Text('统计指标　$field'),
                              const Text('沿用已保存的输出节点。如需更改，请返回工作流保存新版本。')
                            ] else
                              chooser(),
                            if (!fixed || plate != null) plateControl(),
                            if (op == 'series_trend' ||
                                (plate?['panels'] as List? ?? const []).any((p) => p['op'] == 'series_trend'))
                              const Text('序列趋势按原始帧序绘制。缺值、分段或切面变化处不连线。多图使用独立坐标和图例。'),
                            if (op == 'colorimetry')
                              const Text(
                                  '逐件列出 XYZ、xy、CIELAB、参比白与透射条件。380–780 nm 为截断估算。色度读数不合并统计。'),
                            if (plate != null &&
                                (plate!['panels'] as List)
                                    .any((p) => p['op'] == 'colorimetry'))
                              const Text('色度子图包含 xy 图和透过谱，请为它留出足够高度并关闭共享坐标和共享图例。'),
                            if (op == 'sites')
                              const Text('逐份列出独立位点，保留 ?、. 和默认占位。报告摘录前 32 行，完整数据见各样品子包。'),
                            if (op == 'cell')
                              const Text('统计晶胞体积 Å³，需核对晶胞选取方式和测量条件。'),
                            if (measure && !widget.setup)
                              CheckboxListTile(
                                  value: confirmed,
                                  title: const Text('已核对样品分组、单位与测量条件，计算描述统计'),
                                  subtitle: const Text('按原件计数。重复测次不代表独立样品。'),
                                  onChanged: (v) =>
                                      change(() => confirmed = v!)),
                            if (preview != null) ...[
                              if (preview!['resume_candidates'] case final int count)
                                Text('上次导出中断，找到 $count 份已写入的图表。导出时将逐份校验，缺失或不一致的图表会重新生成。'),
                              if (preview!['report_title'] != null)
                                Text(preview!['report_title'],
                                    style: Theme.of(context)
                                        .textTheme
                                        .titleMedium),
                              if (preview!['sections'] != null)
                                Text(preview!['sections'].join('　')),
                              for (final q in preview!['quantitations'] as List? ?? const [])
                                ExpansionTile(
                                  key: ValueKey(q['result']),
                                  title: Text('${q["package"]} · ${q["analyte"]} · ${q["label"]} v${q["version"]}'),
                                  subtitle: Text(q['gates'].isEmpty
                                      ? '本批质控通过 · 逐件核对标定范围与状态'
                                      : '未知样浓度留空 · ${q["gates"].join("、")}'),
                                  children: [
                                    SelectableText('来源 v${q["source"]["version"]}　${q["source"]["result"]}\n模型 SHA-256　${q["model_sha256"]}'),
                                    RecordTable(rows: [
                                      for (final r in q['rows'])
                                        {
                                          '序号': r['item'],
                                          '原件': r['name'],
                                          '用途': r['role'] == 'qc' ? '质控' : '未知样',
                                          if (q['operation'] == 'pls') '实物组': r['group'],
                                          '参考 (${q["unit"]})': r['reference'],
                                          '预测 (${q["unit"]})': r['predicted'],
                                          '回收率 (%)': r['recovery_pct'],
                                          '状态': r['status'],
                                        }
                                    ]),
                                    for (final warning in q['warnings']) Text('• $warning'),
                                  ],
                                ),
                              Text(
                                  '完成 ${preview!['completed']}/${preview!['rows'].length} 份'),
                              if (grouped) ...[
                                Text('${preview!['measure']}　有效 n = ${preview!['n']} · 分组描述统计'),
                                RecordTable(
                                    key: ObjectKey(preview!['groups']),
                                    rows: preview!['groups']),
                                const Text('原件明细 · 按来源序号核对测量条件、实际参数、版本和 SHA-256'),
                              ] else if (measure)
                                SelectableText(
                                    '${preview!['measure']}　有效 n = ${preview!['n']}　均值 ${preview!['mean'] ?? '—'}　样本标准差 ${preview!['sd'] ?? '—'}'),
                              if (preview!['plate_image'] != null)
                                SizedBox(
                                    height: 320,
                                    child: InteractiveViewer(
                                        maxScale: 8,
                                        child: Image.memory(
                                            base64Decode(
                                                preview!['plate_image']),
                                            fit: BoxFit.contain))),
                              if (preview!['plate_caption'] case final String caption)
                                SelectableText(caption),
                              RecordTable(
                                  key: ObjectKey(preview),
                                  rows: preview!['rows']),
                              const Text(
                                  '导出时请选择保存位置。ZIP 包含报告、CSV、流程清单和编号图表包。')
                            ],
                            if (error != null)
                              Text(error!,
                                  style: TextStyle(
                                      color:
                                          Theme.of(context).colorScheme.error)),
                            if (cancelledExport != null) Text(cancelledExport!),
                            if (path != null) SelectableText(path!)
                          ])))),
          actions: [
            if (busy) ...[
              if (job != null)
                Text(
                    '${job!['message']}　${job!['completed']}/${job!['total']}'),
              LinearProgressIndicator(
                  value: (job?['total'] ?? 0) > 0
                      ? job!['completed'] / job!['total']
                      : null)
            ],
            if (live && busy)
              TextButton(
                  onPressed: stopping || job?['status'] == 'committing'
                      ? null
                      : cancel,
                  child: Text(stopping ? '正在停止' : '取消导出')),
            if (live && !busy)
              TextButton(onPressed: reconnect, child: const Text('重新查询进度')),
            TextButton(
                onPressed: busy ? null : () => Navigator.pop(context),
                child: const Text('关闭')),
            if (widget.setup)
              FilledButton(
                  onPressed: busy ? null : () => submit(false),
                  child: const Text('应用输出节点'))
            else if (!live) ...[
              if (grouped)
                OutlinedButton.icon(
                    onPressed: busy ? null : () => submit(false, statistics: true),
                    icon: const Icon(Icons.analytics_outlined),
                    label: const Text('执行统计')),
              OutlinedButton(
                  onPressed: busy || (grouped && preview?['statistics_token'] == null)
                      ? null
                      : () => submit(false),
                  child: const Text('预览汇总')),
              FilledButton(
                  onPressed: busy ||
                          preview?['token'] == null ||
                          preview!['completed'] == 0 ||
                          path != null
                      ? null
                      : () => submit(true),
                  child: const Text('导出对照包'))
            ]
          ]));
}
