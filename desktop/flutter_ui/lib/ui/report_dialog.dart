import 'dart:convert';

import 'package:flutter/material.dart';
import 'scientific_labels.dart';
import 'research_labels.dart';
import 'workflow_nodes.dart';
import 'figure_panels.dart';
import 'print_proof.dart';
import 'report_frame.dart';
import '../api.dart';
import 'sample_browser.dart';

const reportPath = '/api/desktop/workflows/groups';
const reportTypes = {
  'experiment': '实验记录',
  'supplement': '论文附表',
  'comparison': '样品对照'
};
const reportOps = {
  ...researchLabels,
  'gsas_refine': 'GSAS-II 多相精修',
  'preprocess': '预处理',
  'absorption': '吸光度换算',
  'absorption_bands': '吸收带与特征窗口',
  'colorimetry': 'CIE 透射色度',
  'series_trend': '序列特征窗趋势',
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

const _operationsEn = {
  ...researchLabelsEn,
  'gsas_refine': 'GSAS-II refinement',
  'preprocess': 'Preprocessing',
  'absorption': 'Absorbance',
  'absorption_bands': 'Bands and feature windows',
  'colorimetry': 'CIE transmission colorimetry',
  'series_trend': 'Series trends',
  'peaks': 'Peak finding',
  'fit': 'Peak fitting',
  'cell': 'Unit cell',
  'sites': 'Sites and occupancy',
  'simulate': 'Simulated diffraction',
  'gem': 'Gem observation',
  'sheet_table': 'Derived table',
  'sheet_grid': 'Grid plot',
  'sheet_plot': 'Sheet plot',
  'paper_table': 'Publication table',
};
const _gemEn = {
  '折射率下限': 'Lower refractive index',
  '折射率上限': 'Upper refractive index',
  '双折射实测值': 'Measured birefringence',
  '相对密度': 'Specific gravity',
};
const _groupsEn = {
  'project': 'Sample',
  'all': 'All sources',
  'point': 'Measurement point',
  'temperature_c': 'Temperature (°C)',
  'direction': 'Direction',
  'treatment': 'Treatment',
};
const _typesEn = {
  'experiment': 'Experiment record',
  'supplement': 'Supplementary table',
  'comparison': 'Sample comparison',
};

// Only localize controls. The workflow schema uses stable IDs, and gem
// measurements specifically require the original Chinese field keys.
String reportOperation(String op, bool en) =>
    workflowNodeLabel(op,en ? _operationsEn : reportOps);
String reportKind(String kind, bool en) =>
    (en ? _typesEn : reportTypes)[kind] ?? kind;
String reportGroup(String key, bool en) =>
    (en ? _groupsEn : statisticsLabels)[key] ?? key;

class ReportDialog extends StatefulWidget {
  const ReportDialog(this.source, this.api,
      {super.key,
      this.setup = false,
      this.single = false,
      this.newStatistics = false,
      this.target,
      this.english = false});
  final Map source;
  final Api api;
  final bool setup, single, newStatistics, english;
  final String? target;
  @override
  State<ReportDialog> createState() => _ReportState();
}

class _ReportState extends State<ReportDialog> {
  bool get en => widget.english;
  String t(String cn, String english) => en ? english : cn;
  String gemLabel(String key) => en ? _gemEn[key] ?? key : gemFieldName(key);
  String get axis {
    final items = widget.source['items'];
    if (!widget.single &&
        items is List &&
        items.isNotEmpty &&
        items.first is Map) {
      final value = items.first['axis'];
      if (value != null && value.toString().isNotEmpty) return value.toString();
    }
    return t('原件横轴单位', 'source X-axis units');
  }

  final _summaryKey = GlobalKey(), _messageKey = GlobalKey();

  void showResponse() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted || busy) return;
      final anchor = error != null || path != null || cancelledExport != null
          ? _messageKey
          : _summaryKey;
      final target = anchor.currentContext;
      if (target != null) {
        Scrollable.ensureVisible(target, alignment: .05);
      }
    });
  }

  String issue(Object e) {
    if (e is! FormatException) return e.toString();
    // Validation raised by the client. Backend responses retain their text.
    if (!en) return e.message;
    return switch (e.message) {
      '报告版本或来源不匹配，请重新核对。' =>
        'Report version or source mismatch. Preview again.',
      '保存位置与当前预览不匹配，请重新选择。' =>
        'The destination does not match the preview. Choose it again.',
      '报告任务未确认。' =>
        'The export job was not confirmed. Check task history before retrying.',
      _ => e.message,
    };
  }

  late final Map spec = widget.source['flow']['spec'];
  late final List ops = [
    for (final n in spec['nodes'])
      if (n['op'] != 'quality') workflowNodeId(n)
  ];
  late final List? output = spec['output'];
  late final Map? stats =
      output?.first['op'] == 'statistics' ? output!.first['options'] : null;
  late final List? branch = stats == null ? output : output!.sublist(1);
  late bool grouped =
      statisticsSources.contains(method) && (widget.newStatistics || stats != null);
  late String groupBy =
      groups.contains(stats?['group_by']) ? stats!['group_by'] : 'project';
  Set<String> get groups => {
        'project',
        'all',
        if (method != 'cell') ...{'point', 'direction', 'treatment'},
        if (peaks) 'temperature_c',
      };
  late final bool fixed = !widget.setup && branch != null;
  late String op = widget.target ?? output?[0]['from'] ?? ops.last;
  String get method => workflowMethod(op);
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
  bool get peaks => method == 'peaks' || method == 'fit';
  bool get measure =>
      method == 'gem' || method == 'cell' || (peaks && lo.isNotEmpty && hi.isNotEmpty);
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
          'label':
              '${t('第 ${i + 1} 项', 'Item ${i + 1}')} · ${reportOperation(k, en)}$name'
        });
      }
    }
    if (records.length < 2) {
      setState(() => error = t('多子图至少需要两个已完成的分析结果，可使用不同节点或不同样品。',
          'Select at least two completed results from different nodes or samples.'));
      showResponse();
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
            english: en,
            methods: {for(final k in ops) k:reportOperation(k,en)},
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
                label: Text(plate == null
                    ? t('添加多子图', 'Add panels')
                    : t('编辑多子图', 'Edit panels'))),
            if (plate != null)
              TextButton(
                  onPressed: () => change(() => plate = null),
                  child: Text(t('移除多子图', 'Remove panels')))
          ]),
        if (plate != null) ...[
          Text(
              '${t('图 1 · 多子图对照', 'Figure 1 · Panels')}　${plate!['width']} × ${plate!['height']} mm · ${plate!['dpi']} dpi${plate!['mono'] ? t(' · 黑白', ' · Monochrome') : ''}'),
          for (final (i, p) in (plate!['panels'] as List).indexed)
            Text(
                '${String.fromCharCode(65 + i)} · ${t('第 ${p['item']} 项', 'Item ${p['item']}')} · ${reportOperation(p['op'], en)}'),
          Text(t('序号对应任务中的原件顺序。预览汇总时校验来源，完整多子图见 0000.zip。',
              'Numbers follow the task input order. Preview checks sources. See 0000.zip for the full figure.')),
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
      throw FormatException(t('请填写递增的完整窗口，或同时留空。',
          'Enter both limits in increasing order, or leave both empty.'));
    }
    return {
      'kind': kind,
      if (peaks && lo.isNotEmpty) 'window': [a, b],
      if (method == 'gem') 'field': field
    };
  }

  Future<Map> call(String action, Map<String, dynamic> payload) async =>
      await widget.api.postJson(reportPath,
          {'action': action, 'project': widget.source['project'], ...payload});
  Future<void> submit(bool export, {bool statistics = false}) async {
    if (busy || live) return;
    FocusScope.of(context).unfocus();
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
          throw FormatException(t('连接多样品统计时须指定峰位窗口。',
              'Enter a peak window before adding multi-sample statistics.'));
        }
        final result = await widget.api.postJson('/api/desktop/workflows', {
          'action': 'validate',
          'spec': {
            ...spec,
            'schema': spec['schema']==3 ? 3 : 2,
            'output': [
              if (grouped)
                {
                  'op': 'statistics',
                  'from': op,
                  'options': {
                    'group_by': groupBy,
                    if (peaks) 'window': params['window'],
                    if (method == 'gem') 'field': field,
                  }
                },
              {
                'op': 'layout',
                'from': grouped ? 'statistics' : op,
                'options': style
              },
              {
                'op': 'report',
                'from': 'layout',
                'options': grouped ? {'kind': kind} : params
              },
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
      final action = statistics
          ? 'statistics'
          : export
              ? 'export_start'
              : 'summary';
      final config = <String, dynamic>{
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
      };
      if (export && preview?['delivery_review'] is Map) {
        final status = await PrintProof.workflow(
            context,
            widget.api,
            widget.english,
            widget.source['project'],
            preview!['delivery_review'],
            config);
        if (mounted && status != null) await follow(status);
        return;
      }
      final response = await call(action,
          {...config, if (action == 'summary') 'review_delivery': true});
      if (!export) {
        preview = response;
        return;
      }
      await follow(response);
    } on ExportCancelled catch (e) {
      // No job started. The user can retry with the same reviewed summary.
      cancelledExport = t(e.toString(), 'Export cancelled');
    } catch (e) {
      error = issue(e);
      if (job == null) preview = null;
    } finally {
      if (mounted) {
        setState(() => busy = false);
        if (!widget.setup || error != null) showResponse();
      }
    }
  }

  Future<void> follow(Map status) async {
    while (mounted) {
      setState(() => job = status);
      switch (status['status']) {
        case 'done':
          final result = status['result'];
          final reused = result['reused'] ?? 0;
          final note = reused > 0
              ? t('已校验并复用 $reused 份图表。',
                  ' Verified and reused $reused figures.')
              : '';
          path = t(
              '已导出 ${result['exported']} 份，跳过 ${result['skipped']} 份。$note\n${result['path']}',
              'Exported ${result['exported']}, skipped ${result['skipped']}.$note\n${result['path']}');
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
          throw FormatException(
              t('无法识别导出进度。', 'Unknown export status. Check the task history.'));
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
      error = issue(e);
    } finally {
      if (mounted) {
        setState(() => busy = false);
        showResponse();
      }
    }
  }

  Future<void> cancel() async {
    setState(() => stopping = true);
    try {
      await call('export_cancel', {'job': job!['job']});
    } catch (e) {
      if (mounted)
        setState(() {
          error = issue(e);
          stopping = false;
        });
    }
  }

  Widget statisticsSettings() =>
      Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        FilterChip(
            label: Text(t('多样品统计节点', 'Multi-sample statistics')),
            selected: grouped,
            onSelected: (value) => change(() => grouped = value)),
        if (grouped) ...[
          Text(t('先按原件分组，再排版与导出。保存模板后请通过“多样品工作流”执行。',
              'Group sources before layout and export. Save the template and run it in multi-sample mode.')),
          Wrap(
              spacing: 8,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                Text(t('分组依据', 'Group by')),
                for (final key in groups)
                  ChoiceChip(
                      selected: groupBy == key,
                      label: Text(reportGroup(key, en)),
                      onSelected: (_) => change(() => groupBy = key)),
              ]),
          Text(t('缺少分组条件的原件保留明细，不参与计算。每组分别列出有效数、均值、样本标准差、中位数和范围。',
              'Sources missing a group value remain in the details and are excluded from calculations. Each group lists n, mean, sample standard deviation, median and range.')),
        ]
      ]);

  Widget chooser() =>
      Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(t('上游结果', 'Input result')),
        Wrap(spacing: 8, children: [
          for (final k in ops)
            ChoiceChip(
                label: Text(reportOperation(k, en)),
                selected: k == op,
                onSelected: (_) => change(() {
                      final wasGrouped = grouped;
                      op = k;
                      grouped = wasGrouped && statisticsSources.contains(workflowMethod(k));
                      if (!groups.contains(groupBy)) groupBy = 'project';
                    }, reset: true))
        ]),
        if (widget.setup && statisticsSources.contains(method))
          statisticsSettings(),
        Wrap(
            spacing: 10,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Text(t('版宽 $width mm', 'Width $width mm')),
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
                  label: Text(t('黑白打印', 'Monochrome')),
                  selected: mono,
                  onSelected: (v) => change(() => mono = v)),
              FilterChip(
                  label: Text(t('子包附 Word 表格', 'Include Word tables')),
                  selected: docx,
                  onSelected: (v) => change(() => docx = v))
            ]),
        const Divider(),
        Wrap(spacing: 8, children: [
          for (final t in reportTypes.entries)
            ChoiceChip(
                label: Text(reportKind(t.key, en)),
                selected: kind == t.key,
                onSelected: (_) => change(() => kind = t.key))
        ]),
        Text({
          'experiment': t('先列实验方法及条件，附结果图、图注和来源。',
              'Start with methods and conditions, followed by figures, captions and sources.'),
          'comparison': t('先列样品与统计表，再列实验条件、结果图及来源。',
              'Start with samples and statistics, followed by experimental conditions, figures and sources.'),
          'supplement': t('优先展示表格与数据来源，单项图件保留在编号子包。',
              'Show tables and sources first. Individual figures stay in the numbered packages.')
        }[kind]!),
        if (method == 'sheet_plot')
          Text(t('沿用每份派生表的坐标方向和出图范围，原始读数保留在图表子包。',
              'Keep the axis direction and plot range of each derived table. Original readings stay in the figure package.')),
        if (peaks) ...[
          Text(t(
              '统计窗口 · $axis。只统计完整覆盖且无警告的唯一峰。${grouped ? '统计节点必须填写窗口。' : '两端留空只汇总。'}',
              'Peak window · $axis. Count only a single peak with full coverage and no warnings. ${grouped ? 'A window is required for statistics.' : 'Leave both limits empty for a summary only.'}')),
          Row(children: [
            for (final first in [true, false])
              Expanded(
                  child: TextFormField(
                      initialValue: first ? lo : hi,
                      decoration: InputDecoration(
                          labelText: first
                              ? t('窗口下限', 'Lower limit')
                              : t('窗口上限', 'Upper limit')),
                      onChanged: (v) => change(() {
                            if (first) {
                              lo = v.trim();
                            } else {
                              hi = v.trim();
                            }
                          }, reset: true)))
          ])
        ],
        if (method == 'gem')
          DropdownButton<String>(
              key: const ValueKey('report-gem-field'),
              isExpanded: true,
              value: field,
              items: [
                for (final k in _gemEn.keys)
                  DropdownMenuItem(value: k, child: Text(gemLabel(k)))
              ],
              onChanged: (v) => change(() => field = v!, reset: true)),
        Wrap(
            spacing: 8,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Text(t('报告格式', 'Report formats')),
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
          Text(t('解压后在报告目录中用 XeLaTeX 编译两次，需要 ctexart。',
              'Extract the ZIP and run XeLaTeX twice in the report directory. Requires ctexart.')),
      ]);
  Widget progress() {
    final total = job?['total'];
    final completed = job?['completed'];
    final value = total is num && total > 0 && completed is num
        ? (completed / total).clamp(0.0, 1.0)
        : null;
    final state = switch (job?['status']) {
      'queued' => t('等待导出', 'Queued'),
      'running' => t('正在导出', 'Exporting'),
      'cancelling' => t('正在停止', 'Stopping'),
      'committing' => t('正在写入文件', 'Saving files'),
      _ => t('请稍候', 'Please wait')
    };
    return Semantics(
        liveRegion: true,
        child:
            Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          if (job != null)
            Text('$state · ${job!['message']}  $completed/$total',
                maxLines: 2, overflow: TextOverflow.ellipsis),
          LinearProgressIndicator(value: value, semanticsLabel: state),
        ]));
  }

  @override
  Widget build(BuildContext context) => WorkflowReportFrame(
        english: en,
        busy: busy,
        title: widget.setup
            ? t('配置排版、报告与导出', 'Layout, report and export')
            : t('对照统计与出版', 'Statistics and publication'),
        progress: busy && ModalRoute.isCurrentOf(context) != false
            ? progress()
            : null,
        body: ExcludeFocus(
            excluding: busy || live,
            child: AbsorbPointer(
                absorbing: busy || live,
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Text(widget.setup
                          ? t('模板保存版式和格式。导出前仍需核对归档结果并点击导出。',
                              'The template stores layout and formats. Verify archived results and start export separately.')
                          : t('实验性功能，发表前请复核。出版包包含样品名、实验条件和完整结果。',
                              'Experimental. Check the package before publication. It includes sample names, conditions and complete results.')),
                      if (fixed) ...[
                        Text(
                            '${reportOperation(op, en)} → $width mm · $dpi dpi → ${reportKind(kind, en)} → ${formats.map((k) => _formats[k]).join(' / ')}'),
                        if (grouped) ...[
                          Text(t('多样品统计 · 按${statisticsLabels[groupBy]}分组',
                              'Multi-sample statistics · Group by ${reportGroup(groupBy, en)}')),
                          Text(t('先执行统计，核对各组读数、排除原因和来源序号，再预览报告。更新上游结果后须重新执行。',
                              'Run statistics first. Review each group, exclusions and source numbers before previewing. Rerun if input results change.'))
                        ],
                        if (peaks && lo.isNotEmpty)
                          Text(t('统计闭区间 [$lo, $hi]，使用原件横轴单位。',
                              'Closed interval [$lo, $hi] in source X-axis units.')),
                        if (method == 'gem')
                          Text(
                              t('统计指标　${gemFieldName(field)}', 'Measure · ${gemLabel(field)}')),
                        Text(t('沿用已保存的输出节点。如需更改，请返回工作流保存新版本。',
                            'Using saved output nodes. To change settings, return to the workflow and save a new version.'))
                      ] else
                        chooser(),
                      if (!fixed || plate != null) plateControl(),
                      if (method == 'series_trend' ||
                          (plate?['panels'] as List? ?? const [])
                              .any((p) => workflowMethod(p['op']) == 'series_trend'))
                        Text(t('序列趋势按原始帧序绘制。缺值、分段或切面变化处不连线。多图使用独立坐标和图例。',
                            'Series follow the original frame order. Missing values and changes in segment or section break the line. Panels use separate axes and legends.')),
                      if (method == 'colorimetry')
                        Text(t(
                            '逐件列出 XYZ、xy、CIELAB、参比白与透射条件。380–780 nm 为截断估算。色度读数不合并统计。',
                            'Each source lists XYZ, xy, CIELAB, reference white and transmission conditions. Values over 380–780 nm are truncated estimates. Color readings are not pooled.')),
                      if (plate != null &&
                          (plate!['panels'] as List)
                              .any((p) => workflowMethod(p['op']) == 'colorimetry'))
                        Text(t('色度子图包含 xy 图和透过谱，请为它留出足够高度并关闭共享坐标和共享图例。',
                            'Leave room for both xy and transmission plots. Turn off shared axes and legends.')),
                      if (method == 'sites')
                        Text(t('逐份列出独立位点，保留 ?、. 和默认占位。报告摘录前 32 行，完整数据见各样品子包。',
                            'Independent sites retain ?, . and default occupancies. The report shows the first 32 rows. Sample packages include the full tables.')),
                      if (method == 'cell')
                        Text(t('统计晶胞体积 Å³，需核对晶胞选取方式和测量条件。',
                            'Check unit cell settings and measurement conditions before calculating volumes in Å³.')),
                      if (measure && !widget.setup)
                        CheckboxListTile(
                            value: confirmed,
                            title: Text(t('已核对样品分组、单位与测量条件，计算描述统计',
                                'I checked grouping, units and conditions. Calculate descriptive statistics.')),
                            subtitle: Text(t('按原件计数。重复测次不代表独立样品。',
                                'Each source counts once. Repeated measurements may belong to the same sample.')),
                            onChanged: (v) => change(() => confirmed = v!)),
                      if (preview != null) ...[
                        SizedBox(key: _summaryKey),
                        if (preview!['resume_candidates'] case final int count)
                          Text(t(
                              '上次导出中断，找到 $count 份已写入的图表。导出时将逐份校验，缺失或不一致的图表会重新生成。',
                              'The previous export stopped after writing $count figures. Export verifies each figure and rebuilds any missing or changed files.')),
                        if (preview!['report_title'] != null)
                          Text(preview!['report_title'],
                              style: Theme.of(context).textTheme.titleMedium),
                        if (preview!['sections'] != null)
                          Text(preview!['sections'].join('　')),
                        for (final q
                            in preview!['quantitations'] as List? ?? const [])
                          ExpansionTile(
                            key: ValueKey(q['result']),
                            title: Text(
                                '${q["package"]} · ${q["analyte"]} · ${q["label"]} v${q["version"]}'),
                            subtitle: Text(q['gates'].isEmpty
                                ? t('本批质控通过 · 逐件核对标定范围与状态',
                                    'Batch QC passed · Check each calibration range and status.')
                                : t('未知样浓度留空 · ${q["gates"].join("、")}',
                                    'Unknown concentrations omitted · ${q["gates"].join(", ")}')),
                            children: [
                              SelectableText(t(
                                  '来源 v${q["source"]["version"]}　${q["source"]["result"]}\n模型 SHA-256　${q["model_sha256"]}',
                                  'Source v${q["source"]["version"]}　${q["source"]["result"]}\nModel SHA-256　${q["model_sha256"]}')),
                              RecordTable(rows: [
                                for (final r in q['rows'])
                                  {
                                    t('序号', 'Item'): r['item'],
                                    t('原件', 'Source'): r['name'],
                                    t('用途', 'Role'): r['role'] == 'qc'
                                        ? t('质控', 'QC')
                                        : t('未知样', 'Unknown'),
                                    if (q['operation'] == 'pls')
                                      t('材料组', 'Material group'): r['group'],
                                    t('参考 (${q["unit"]})',
                                            'Reference (${q["unit"]})'):
                                        r['reference'],
                                    t('预测 (${q["unit"]})',
                                            'Prediction (${q["unit"]})'):
                                        r['predicted'],
                                    t('回收率 (%)', 'Recovery (%)'):
                                        r['recovery_pct'],
                                    t('状态', 'Status'): r['status'],
                                  }
                              ]),
                              for (final warning in q['warnings'])
                                Text('• $warning'),
                            ],
                          ),
                        Text(t(
                            '完成 ${preview!['completed']}/${preview!['rows'].length} 份',
                            'Completed ${preview!['completed']}/${preview!['rows'].length}')),
                        if (grouped) ...[
                          Text(t(
                              '${preview!['measure']}　有效 n = ${preview!['n']} · 分组描述统计',
                              '${preview!['measure']} · valid n = ${preview!['n']} · Group statistics')),
                          RecordTable(
                              key: ObjectKey(preview!['groups']),
                              rows: preview!['groups']),
                          Text(t('原件明细 · 按来源序号核对测量条件、实际参数、版本和 SHA-256',
                              'Source details · Check conditions, parameters, version and SHA-256 using the source number.')),
                        ] else if (measure)
                          SelectableText(t(
                              '${preview!['measure']}　有效 n = ${preview!['n']}　均值 ${preview!['mean'] ?? '—'}　样本标准差 ${preview!['sd'] ?? '—'}',
                              '${preview!['measure']} · valid n = ${preview!['n']} · mean ${preview!['mean'] ?? '—'} · sample SD ${preview!['sd'] ?? '—'}')),
                        if (preview!['plate_image'] != null)
                          SizedBox(
                              height: 320,
                              child: InteractiveViewer(
                                  maxScale: 8,
                                  child: Image.memory(
                                      base64Decode(preview!['plate_image']),
                                      fit: BoxFit.contain))),
                        if (preview!['plate_caption'] case final String caption)
                          SelectableText(caption),
                        RecordTable(
                            key: ObjectKey(preview), rows: preview!['rows']),
                        Text(t('导出时请选择保存位置。ZIP 包含报告、CSV、流程清单和编号图表包。',
                            'Choose a destination on export. The ZIP includes the report, CSV, workflow manifest and numbered figure packages.'))
                      ],
                      SizedBox(key: _messageKey),
                      if (error != null)
                        Text(error!,
                            style: TextStyle(
                                color: Theme.of(context).colorScheme.error)),
                      if (cancelledExport != null) Text(cancelledExport!),
                      if (path != null) SelectableText(path!)
                    ]))),
        actions: [
          if (live && busy)
            TextButton(
                key: const Key('report-cancel-job'),
                onPressed:
                    stopping || job?['status'] == 'committing' ? null : cancel,
                child: Text(stopping
                    ? t('正在停止', 'Stopping')
                    : t('取消导出', 'Cancel export'))),
          if (live && !busy)
            TextButton(
                key: const Key('report-reconnect'),
                onPressed: reconnect,
                child: Text(t('重新查询进度', 'Reconnect'))),
          if (widget.setup)
            FilledButton(
                key: const Key('report-apply'),
                onPressed: busy ? null : () => submit(false),
                child: Text(t('应用输出节点', 'Apply output nodes')))
          else if (!live) ...[
            if (grouped)
              OutlinedButton(
                  key: const Key('report-statistics'),
                  onPressed:
                      busy ? null : () => submit(false, statistics: true),
                  child: Text(t('执行统计', 'Run statistics'))),
            OutlinedButton(
                key: const Key('report-preview'),
                onPressed:
                    busy || (grouped && preview?['statistics_token'] == null)
                        ? null
                        : () => submit(false),
                child: Text(t('预览汇总', 'Preview summary'))),
            FilledButton(
                key: const Key('report-export'),
                onPressed: busy ||
                        preview?['token'] == null ||
                        preview!['completed'] == 0 ||
                        path != null
                    ? null
                    : () => submit(true),
                child: Text(t('导出对照包', 'Export ZIP'))),
          ]
        ],
      );
}
