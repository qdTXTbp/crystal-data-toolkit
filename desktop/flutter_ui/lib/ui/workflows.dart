import 'dart:convert';
import 'dart:io' show Directory;
import 'tool_session.dart' show ToolDraftFile, ToolWindowKey;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../api.dart';
import 'sample_browser.dart';
import 'workflow_groups.dart';
import 'workflow_canvas.dart';
import 'report_dialog.dart';
import 'report_exchange.dart';
import 'workflow_peaks.dart';
import 'workflow_peak_review.dart';
import 'workflow_color.dart';
import 'workflow_series.dart';
import 'series_trend.dart';
import 'grid_plot.dart';
import 'absorption_bands.dart';

part 'workflow_drafts.dart';

const workflowPath = '/api/desktop/workflows';
const _names = {
  'source': '原件',
  'quality': '质量检查',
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
const _specOps = ['preprocess', 'peaks', 'fit'];
const _kinds = {
  'raman': [..._specOps, seriesTrendOp],
  'uvvis': [..._specOps, 'absorption', bandOp, workflowColorOp, seriesTrendOp],
  'ir': [..._specOps, 'absorption', bandOp, seriesTrendOp],
  'xrd': ['peaks', 'fit'],
  'structure': ['cell', 'sites', 'simulate'],
  'gem': ['gem'],
  'table': ['sheet_table','paper_table','sheet_plot','sheet_grid']
};
const _fields = {
  'absorption': ['unit'],
  bandOp: <String>[],
  workflowColorOp: <String>[],
  seriesTrendOp: <String>[],
  'preprocess': ['spikes','sigma','smooth','window','compare','baseline','degree','normalize','step','derivative'],
  'peaks': ['threshold', 'distance'],
  'fit': ['threshold','distance','lo','hi','max_peaks','shape','background'],
  'simulate': ['lo', 'hi', 'wavelength', 'fwhm'],
  'sheet_grid': <String>[],
  'paper_table': ['mode','digits']
};
const _labels = {
  'unit': '原始纵轴单位（必选）',
  'auto': '自动识别',
  'mode':'模式',
  'digits':'误差有效数字（1 或 2）',
  'palette':'色图',
  'levels':'分级数',
  'azimuth':'方位角',
  'elevation':'仰角',
  'xReverse':'反向 X',
  'yReverse':'反向 Y',
  'spikes': '尖峰',
  'smooth': '平滑',
  'window': '窗口点数（奇数）',
  'normalize': '归一化',
  'baseline': '基线',
  'threshold': '阈值 %',
  'distance': '最小间距（横轴单位）',
  'lo': '横轴下限',
  'hi': '横轴上限',
  'max_peaks': '峰数上限',
  'shape': '峰型',
  'sigma':'尖峰检测阈值 σ（1–100）',
  'compare':'平滑对照',
  'degree':'多项式阶数（1–6）',
  'step':'重采样步长（0 保留原网格）',
  'derivative':'导数阶数（0、1 或 2）',
  'background':'拟合背景',
  'share_width':'共享半高宽',
  'share_eta':'共享伪 Voigt 混合系数',
  'initial_peaks':'手动初始峰',
  'wavelength': '波长 Å',
  'fwhm': '半高宽 °'
};
const _choices = {
  'unit': ['absorbance', 'fraction', 'percent'],
  'mode':['separate','sheet','bracket','plusminus'],
  'spikes': ['none', 'mark', 'repair'],
  'smooth': ['none', 'sg', 'mean', 'median', 'haar'],
  'baseline': ['none', 'linear', 'asls', 'snip', 'poly', 'adaptive'],
  'normalize': ['none', 'max', 'area', 'l2'],
  'shape': ['pseudo_voigt','gaussian','lorentzian','voigt','split_gaussian'],
  'background':['none','const','linear','exponential'],
  'compare':['off','none','sg','mean','median','haar']
};
const _translations = {
  'absorbance': '吸光度 A',
  'fraction': '透过率比例 T (0–1)',
  'percent': '透过率百分数 %T',
  'separate':'分列',
  'sheet':'沿用数据表',
  'bracket':'括号',
  'plusminus':'±',
  'heatmap':'热力图',
  'contour':'等高线图',
  'surface':'三维曲面',
  'waterfall':'瀑布图',
  'none': '无',
  'mark': '仅标记',
  'repair': '修复派生谱',
  'sg': 'Savitzky–Golay',
  'mean': '移动平均',
  'median': '中值',
  'haar': 'Haar 小波',
  'linear': '线性',
  'asls': 'AsLS',
  'snip': 'SNIP',
  'poly': '多项式',
  'adaptive': '自适应',
  'max': '最大值',
  'area': '面积',
  'l2': 'L2 范数',
  'pseudo_voigt': '伪 Voigt',
  'gaussian': '高斯',
  'lorentzian': '洛伦兹',
  'const':'常数',
  'exponential':'指数衰减（实验性）',
  'off':'关闭',
  'voigt':'Voigt 卷积',
  'split_gaussian':'非对称高斯峰'
};

bool workflowEdge(String a, String b) => (b == workflowColorOp || b == seriesTrendOp) ? a == 'quality'
    : b == bandOp ? a == 'absorption'
    : b == 'paper_table' ? a == 'sheet_table' : a == 'source'
    ? b == 'quality'
    : a == 'quality'
        ? _names.containsKey(b) && b != 'quality' && b != 'source'
        : a == 'preprocess' && (b == 'peaks' || b == 'fit') ||
            a == 'peaks' && b == 'fit';

Set<String> workflowAffected(Map? saved, Map spec) {
  final old = {
    for (final n in saved?['nodes'] ?? []) n['op']: n,
    for (final n in saved?['output'] ?? []) n['op']: n,
  };
  final changed = <String>{};
  if (saved != null && (saved['channel'] != spec['channel'] || saved['kind'] != spec['kind'])) {
    changed.add('source');
  }
  for (final n in [...spec['nodes'], ...?spec['output']]) {
    final List? panels = n['op'] == 'layout'
        ? (n['options']['plate']?['panels']) : null;
    if (jsonEncode(n) != jsonEncode(old[n['op']]) ||
        changed.contains(n['from']) ||
        (panels?.any((p) => changed.contains(p['op'])) ?? false)) {
      changed.add(n['op']);
    }
  }
  return changed;
}

typedef WorkflowImport = ({List assets, List<String> added, String notice});

class WorkflowDialog extends StatefulWidget {
  const WorkflowDialog(
      {super.key,
      required this.api,
      required this.project,
      required this.assets,
      this.active, this.initialSpec, this.importFiles, this.draftDirectory});
  final Directory? draftDirectory;
  final Future<WorkflowImport?> Function()? importFiles;
  final Map? initialSpec;
  final Api api;
  final String project;
  final List assets;
  final String? active;
  @override
  State<WorkflowDialog> createState() => _FlowState();
}

class _FlowState extends State<WorkflowDialog> {
  List available(List input) => input.where((v) => _kinds.containsKey(v['kind']) &&
        (v['kind']!='table'||v['metadata']?['sheet']!=null)).toList();
  late List assets = available(widget.assets);
  String? importNotice;
  final imported = <String>{};
  String? defaultSpec;
  final title = TextEditingController();
  final titleFocus = FocusNode();
  _WorkflowDraft? draft;
  bool _confirming = false, _batchRequested = false;
  bool get _pending => assets.isNotEmpty && (flow != null
      ? dirty
      : draft?.editing == true || title.text.isNotEmpty ||
          defaultSpec != jsonEncode(spec));

  void _openDraft() {
    final folder = widget.draftDirectory;
    draft = folder == null ? null : _WorkflowDraft(folder, widget.project, asset);
  }

  bool _writeDraft(Map<String, dynamic>? state) {
    try {
      draft!.store(state);
      return true;
    } catch (_) {
      setState(() => error = '本机草稿写入失败或已被其他窗口修改。已保留当前编辑，请先另存模板。');
      return false;
    }
  }

  Future<bool> _guard({bool importing = false, bool restoring = false}) async {
    if (!_pending) return true;
    if (_confirming) return false;
    _confirming = true;
    try {
      final choice = await _leaveWorkflow(context, draft,
          importing: importing, restoring: restoring);
      if (!mounted || choice == null) return false;
      if (choice == _WorkflowChoice.keep) {
        final state = <String,dynamic>{
          'version': 1,
          'title': title.text,
          'spec': jsonDecode(jsonEncode(spec)),
          'selected': selected,
          'canvas': canvas,
        };
        if (!_writeDraft(state)) return false;
        draft!.editing = true;
      } else if (!restoring && !importing && draft?.editing == true) {
        return _writeDraft(null);
      }
      return true;
    } finally {
      _confirming = false;
    }
  }

  Future<void> _close([String? result]) async {
    if (busy || !await _guard() || !mounted) return;
    Navigator.pop(context, result);
  }

  Future<void> _restoreDraft() async {
    final saved = draft?.saved;
    if (saved == null || !await _guard(restoring: true) || !mounted) return;
    load(saved['spec']);
    title.text = saved['title'];
    selected = saved['selected'];
    canvas = saved['canvas'];
    draft!.editing = true;
  }

  Future<void> _discardSaved() async {
    final discard = await showDialog<bool>(context: context, builder: (ctx) =>
        AlertDialog(title: const Text('放弃这份本机草稿？'),
          content: const Text('已保存的模板和任务不受影响。'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('取消')),
            FilledButton(onPressed: () => Navigator.pop(ctx,true), child: const Text('放弃草稿')),
          ]));
    if (mounted && discard == true) _writeDraft(null);
  }

  Future<void> _groups() async {
    if (busy) return;
    bool configure = false;
    final result = await showDialog<String>(
        context: context, barrierDismissible: false,
        builder: (_) => WorkflowGroupsDialog(
            api: widget.api, project: widget.project, anchor: asset['id'],
            flow: dirty ? null : flow,
            onConfigure: () => configure = true));
    if (!mounted) return;
    if (result != null) {
      await _close(result);
    } else if (configure) {
      setState(() => _batchRequested = true);
      titleFocus.requestFocus();
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && titleFocus.context != null) {
          Scrollable.ensureVisible(titleFocus.context!, alignment: .25);
        }
      });
    }
  }

  Future<void> _returnToGroups() async {
    if (dirty) await work(save);
    if (!mounted || dirty || error != null) return;
    setState(() => _batchRequested = false);
    await _groups();
  }
  late Map asset;
  List templates = [], runs = [];
  Map? flow, run;
  List? output;
  String? error;
  String selected = 'quality';
  int channel = 0;
  bool busy = false, playing = false, stop = false, cancelAtBoundary = false;
  Map<String, Map> nodes = {};
  final positions = <String, List<int>>{};
  bool canvas = false;
  int viewId = 0;
  List<String> get cards => ['source', 'quality', ...ops];
  Map get done => run?['state']['done'] ?? {};
  List<String> get ops => _kinds[asset['kind']]!;
  List get channels => asset['metadata']?['channels'] ?? [];
  Map get spec => {
        'schema': output == null ? 1 : 2,
        'kind': asset['kind'],
        'channel': channel,
        'nodes': [
          for (final op in ['quality', ...ops])
            if (nodes.containsKey(op)) nodes[op]
        ],
        if (output != null) 'output': output,
        if (positions.isNotEmpty)
          'positions': {for (final op in cards) if (positions.containsKey(op)) op: positions[op]}
      };
  Map node(String op, String parent) =>
      {'op': op, 'from': parent, 'options': <String, dynamic>{}};
  bool get dirty =>
      flow == null ||
      jsonEncode(flow!['spec']) != jsonEncode(spec) ||
      title.text.trim() != flow!['title'];
  bool get finished => run != null && done.length == nodes.length;
  bool get review =>
      ((done['quality']?['warnings'] ?? []) as List).isNotEmpty &&
      run?['state']['reviewed'] != true;
  bool reviewingSample = false;
  Map? get peakReview => run?['state']['peak_review'];
  Map? get colorReview => run?['state']['color_review'];
  Map? get trendReview => run?['state']['trend_review'];
  bool get trendNeedsInput => nodes.containsKey(seriesTrendOp) &&
      !trendTemplateReady(nodes[seriesTrendOp]!['options']);
  bool get templateNeedsInput => colorNeedsInput || trendNeedsInput;
  bool get colorNeedsInput => nodes.containsKey(workflowColorOp) &&
      !colorTemplateReady(nodes[workflowColorOp]!['options']);
  bool get paused => run?['state']['paused'] == true;
  bool get cancelled => run?['state']['cancelled'] == true;
  Set<String> get stale => workflowAffected(flow?['spec'], spec);

  @override
  void initState() {
    super.initState();
    if (assets.isNotEmpty) {
      asset = assets.firstWhere((a) => a['id'] == widget.active,
          orElse: () => assets.first);
      reset();
      if (widget.initialSpec != null) load(widget.initialSpec!);
      work(refresh);
    }
  }

  @override
  void dispose() {
    titleFocus.dispose();
    title.dispose();
    super.dispose();
  }

  void reset() {
    flow = null;
    positions.clear();
    canvas = false;
    viewId++;
    output = null;
    run = null;
    channel = 0;
    selected = 'quality';
    title.text = '';
    nodes = {
      'quality': node('quality', 'source'),
      ops.first: node(ops.first, 'quality')
    };
    if (ops.contains('preprocess'))
      nodes['peaks'] = node('peaks', 'preprocess');
    defaultSpec = jsonEncode(spec);
    _openDraft();
  }

  Future<void> importSource() async {
    if (!await _guard(importing: true) || !mounted) return;
    final batch = await widget.importFiles!();
    if (!mounted || batch == null) return;
    importNotice = batch.notice;
    if (batch.added.isEmpty) return;
    final next = available(batch.assets);
    final chosen = next.where((a) => a['id'] == batch.added.first).firstOrNull;
    if (chosen == null) throw const FormatException('新原件暂不支持工作流。请在样品页检查。');
    assets = next;
    asset = chosen;
    imported.addAll(batch.added);
    reset();
    await refresh();
  }

  Widget importButton() => OutlinedButton.icon(
      onPressed: busy ? null : () => work(importSource),
      icon: const Icon(Icons.file_open_outlined),
      label: const Text('导入原件'));

  Widget importSummary() => ConstrainedBox(
      constraints: const BoxConstraints(maxHeight: 108),
      child: SingleChildScrollView(
          child: SelectableText(importNotice!)));

  Future<void> checkSource() async {
    selected = 'quality';
    await save();
    if (!mounted) return;
    if (dirty) throw const FormatException('模板已保存，但归档参数有变化。请加载保存的模板并核对后单步执行质检。');
    await execute(false);
  }

  bool get canStartBands => ops.contains(bandOp) && pristineSpectrum;
  bool get canStartTrend => ops.contains(seriesTrendOp) && pristineSpectrum &&
      hasSeriesTrend(asset['metadata']);
  bool get pristineSpectrum =>
      flow == null && run == null && output == null &&
      nodes.length == 3 && nodes['preprocess']?['from'] == 'quality' &&
      nodes['peaks']?['from'] == 'preprocess' &&
      nodes.values.every((n) => n['options'].isEmpty);

  void startBands() {
    if (!canStartBands) return;
    setState(() {
      nodes = {
        'quality': node('quality', 'source'),
        'absorption': node('absorption', 'quality'),
        bandOp: node(bandOp, 'absorption')
      };
      selected = bandOp;
    });
    edit('absorption');
  }

  Future<Map?> trendSettings(Map previous) => showDialog<Map>(
      context: context, barrierDismissible: false,
      builder: (_) => SeriesTrendDialog(api: widget.api, project: widget.project,
          asset: const {}, english: false, workflowOptions: previous));

  Future<void> startTrend() async {
    if (!canStartTrend) return;
    final options = await trendSettings(const {});
    if (!mounted || options == null) return;
    setState(() {
      nodes = {
        'quality': node('quality', 'source'),
        seriesTrendOp: {...node(seriesTrendOp, 'quality'), 'options': options},
      };
      selected = seriesTrendOp;
    });
  }

  Future<void> startColor() async {
    if (!canStartBands || !ops.contains(workflowColorOp)) return;
    final options = await showDialog<Map>(
        context: context,
        builder: (_) => const WorkflowColorOptions(previous: {}));
    if (!mounted || options == null) return;
    setState(() {
      nodes = {
        'quality': node('quality', 'source'),
        workflowColorOp: {...node(workflowColorOp, 'quality'), 'options': options}
      };
      selected = workflowColorOp;
    });
  }

  void load(Map raw, {Map? saved, Map? execution}) {
    if (raw['kind'] != asset['kind'] ||
        (channels.isNotEmpty && raw['channel'] >= channels.length))
      throw const FormatException('请先选择相同类型且通道匹配的原件。');
    draft?.editing = false;
    flow = saved;
    run = execution;
    selected = 'quality';
    channel = raw['channel'];
    title.text = saved?['title'] ?? '';
    final copy = jsonDecode(jsonEncode(raw));
    for (final n in copy['nodes']) {
      if (n['op'] == workflowColorOp && !colorTemplateReady(n['options'] ?? {})) {
        n['options'] = colorTemplateFields(n['options'] ?? {});
      }
    }
    output = copy['output'];
    positions.clear();
    for (final op in cards) {
      final xy = copy['positions']?[op];
      if (xy != null) positions[op] = List<int>.from(xy);
    }
    viewId++;
    canvas = positions.isNotEmpty;
    nodes = {for (final n in copy['nodes']) n['op'] as String: n as Map};
  }

  Future<Map> call(String action, [Map<String, dynamic>? input]) async =>
      await widget.api.postJson(workflowPath,
          {'project': widget.project, 'action': action, ...?input});
  Future<void> refresh() async {
    final data = await call('list');
    templates = data['templates'];
    runs = data['runs'];
  }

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
          playing = false;
        });
    }
  }

  Future<void> restore(String id) async {
    final saved = await call('status', {'run': id});
    if (!mounted || !await _guard() || !mounted) return;
    asset = assets.firstWhere((v) => v['id'] == saved['asset']);
    reset();
    load(saved['flow']['spec'], saved: saved['flow'], execution: saved);
  }

  Future<void> advance(String action, [Map<String, dynamic>? extra]) async {
    run = await call(
        action, {'run': run!['id'], 'revision': run!['revision'], ...?extra});
    if (mounted) setState(() {});
  }

  Future<void> save() async {
    if (colorNeedsInput) throw const FormatException('请先设置色度节点的四项参数。');
    if (trendNeedsInput) throw const FormatException('请先指定序列帧范围、横轴和窗口。');
    final saved = await call('save', {
      'title': title.text.trim(),
      'spec': spec,
      if (flow != null) 'base': flow!['id']
    });
    if (run != null) await advance('revise', {'template': saved['id']});
    if (!mounted) return;
    flow = saved;
    if (!dirty && draft?.editing == true) _writeDraft(null);
    await refresh();
  }

  Future<void> execute(bool all) async {
    stop = cancelAtBoundary = false;
    if (trendReview != null) {
      // Resume can change revision. Fetch the preview only after resuming.
      if (paused) await advance('resume');
      final pending = trendReview;
      if (!mounted || pending == null) return;
      final key = run!['id'], revision = run!['revision'];
      final preview = await call('trend_preview', {'run': key, 'revision': revision});
      if (!mounted) return;
      setState(() => reviewingSample = true);
      final token = await confirmWorkflowTrend(context, pending, preview,
          '${asset["sample"] ?? widget.project} · ${asset["name"]}');
      if (mounted) setState(() => reviewingSample = false);
      if (token == null || !mounted || run?['id'] != key || run?['revision'] != revision) return;
      await advance('step', {'trend_confirmation': token});
      return;
    }
    if (colorReview case final Map pending) {
      setState(() => reviewingSample = true);
      final decision = await confirmWorkflowColor(context, pending,
          '${asset["sample"] ?? widget.project} · ${asset["name"]}');
      if (mounted) setState(() => reviewingSample = false);
      if (!mounted || decision == null) return;
      if (paused) await advance('resume');
      if (!mounted || colorReview?['token'] != decision['token']) return;
      await advance('step', {'color_confirmation': decision});
      return;
    }
    setState(() => playing = all);
    if (run == null) {
      run =
          await call('start', {'asset': asset['id'], 'template': flow!['id']});
      await refresh();
    }
    if (colorReview != null || trendReview != null) return;
    if (paused) await advance('resume');
    if (review && colorReview == null && trendReview == null) await advance('review');
    do {
      if (!mounted || stop || finished || colorReview != null || trendReview != null) break;
      if (peakReview case final Map pending) {
        setState(() => reviewingSample = true);
        final decision = await chooseWorkflowPeaks(context, pending, asset['name']);
        if (mounted) setState(() => reviewingSample = false);
        if (!mounted || decision == null) return;
        await advance('step', {'peak_selection': decision});
      } else {
        await advance('step');
      }
      if (run!['state']['error'] != null || review || peakReview != null || colorReview != null || trendReview != null) break;
    } while (all);
    if (stop && !finished) {
      await advance(cancelAtBoundary ? 'cancel' : 'pause');
    }
  }

  Future<void> transfer(bool copy) async {
    if (copy) {
      final valid = await call('validate', {'spec': spec});
      await Clipboard.setData(ClipboardData(
          text: const JsonEncoder.withIndent('  ').convert(valid['spec'])));
      if (mounted)
        ScaffoldMessenger.of(context)
            .showSnackBar(const SnackBar(content: Text('已复制工作流 JSON，含节点、参数和画布布局')));
    } else {
      final value = (await Clipboard.getData(Clipboard.kTextPlain))?.text ?? '';
      if (value.isEmpty || value.length > 16384)
        throw const FormatException('请复制 16 KB 内的工作流 JSON。');
      final valid = await call('validate', {'spec': jsonDecode(value)});
      if (mounted && await _guard() && mounted) load(valid['spec']);
    }
  }

  void link(String from, String op) {
    if (!workflowEdge(from, op) || !nodes.containsKey(from)) return;
    if (from == 'peaks') {
      final opts = nodes[op]?['options'] ?? {};
      if ((opts['initial_peaks'] ?? []).isNotEmpty ||
          opts['distance'] != null || opts['threshold'] != null) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('请先清除拟合节点的手动初值、峰距和阈值，再连接寻峰。现有参数已保留。')));
        return;
      }
    }
    setState(() {
      nodes[op] = {...nodes[op] ?? node(op, from), 'from': from};
      selected = op;
    });
  }

  Future<void> edit(String op) async {
    if (!nodes.containsKey(op) || !_fields.containsKey(op)) return;
    final opts = op == seriesTrendOp
        ? await trendSettings(nodes[op]!['options'])
        : await showDialog<Map>(
        context: context, builder: (_) => op == workflowColorOp
           ? WorkflowColorOptions(previous: nodes[op]!['options'])
           : op=='sheet_grid'
           ? GridPlotDialog(previous:nodes[op]!['options'])
           : op == bandOp
             ? AbsorptionBandDialog(api: widget.api, project: widget.project,
                 record: nodes[op]!['options'],
                 workflowUnit: asset['kind'] == 'uvvis' ? 'nm' : 'cm⁻¹')
             : _Settings(op, nodes[op]!['options'], reviewed: nodes[op]!['from']=='peaks'));
    if (mounted && opts != null) setState(() => nodes[op]!['options'] = opts);
  }

  Future<void> configureOutput([String? target, bool statistics = false]) async {
    final value = await showDialog<List>(
        context: context,
        barrierDismissible: false,
        builder: (_) => ReportDialog({
              'flow': {'spec': spec}
            }, widget.api, setup: true, single: true, target: target,
                newStatistics: statistics));
    if (mounted && value != null) setState(() => output = value);
  }

  Future<void> exchangeOutput() async {
    final snapshot = jsonEncode(spec);
    final branch = await showDialog<List>(
        context: context,
        barrierDismissible: false,
        builder: (_) => ReportExchangeDialog(
            api: widget.api, spec: jsonDecode(snapshot)));
    if (!mounted || branch == null) return;
    if (jsonEncode(spec) != snapshot) {
      setState(() => error = '工作流已更改，请重新预览报告模板。');
      return;
    }
    setState(() {
      output = branch;
      error = null;
    });
  }

  bool get grouped => output?.first['op'] == 'statistics';
  List? get reportBranch => grouped ? output!.sublist(1) : output;

  Widget connectStatistics() {
    final eligible = nodes.keys.where(statisticsSources.contains);
    return DragTarget<String>(
        onWillAcceptWithDetails: (d) => eligible.contains(d.data),
        onAcceptWithDetails: (d) => configureOutput(d.data, true),
        builder: (_, hover, rejected) => OutlinedButton.icon(
            style: hover.isEmpty
                ? null
                : OutlinedButton.styleFrom(
                    backgroundColor: Theme.of(context).colorScheme.primaryContainer),
            onPressed: eligible.isEmpty ? null : () => configureOutput(
                eligible.contains(output?.first['from'])
                    ? output!.first['from']
                    : eligible.last, true),
            icon: const Icon(Icons.analytics_outlined),
            label: const Text('连接多样品统计')));
  }

  Widget outputBranch() {
    final accent = Theme.of(context).colorScheme;
    final out = reportBranch;
    return DragTarget<String>(
        onWillAcceptWithDetails: (d) =>
            nodes.containsKey(d.data) && reportOps.containsKey(d.data),
        onAcceptWithDetails: (d) => configureOutput(d.data),
        builder: (_, hover, rejected) => Container(
            width: double.infinity,
            padding: const EdgeInsets.all(8),
            margin: const EdgeInsets.only(bottom: 8),
            decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(12),
                color: hover.isEmpty
                    ? accent.surfaceContainerLow
                    : accent.primaryContainer),
            child: Wrap(
                spacing: 8,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  if (!grouped && ops.any(statisticsSources.contains))
                    connectStatistics(),
                  if (output == null) ...[
                    OutlinedButton.icon(
                        onPressed:
                            nodes.length < 2 ? null : () => configureOutput(),
                        icon: const Icon(Icons.post_add),
                        label: const Text('连接排版与报告')),
                    const Text('也可拖入上方分析节点')
                  ] else ...[
                    Text(_names[output![0]['from']]!),
                    if (flow != null && stale.contains('layout'))
                      const Text('排版、报告与导出待更新'),
                    for (final value in [
                      if (grouped)
                        "统计　${statisticsLabels[output!.first['options']['group_by']]}${flow != null && stale.contains('statistics') ? ' · 待重算' : ''}",
                      "排版　${out![0]['options']['width']} mm",
                      if (out[0]['options']['plate'] != null)
                        "多子图　${out[0]['options']['plate']['panels'].length} 张",
                      reportTypes[out[1]['options']['kind']]!,
                      "导出　${out[2]['options']['formats'].join(' / ')}"
                    ]) ...[
                      const Icon(Icons.arrow_forward, size: 16),
                      ActionChip(
                          label: Text(value),
                          onPressed: () => configureOutput())
                    ],
                    IconButton(
                        tooltip: '移除输出节点',
                        onPressed: () => setState(() => output = null),
                        icon: const Icon(Icons.link_off))
                  ],
                  OutlinedButton.icon(
                      key: const ValueKey('exchange-report-template'),
                      onPressed: busy ? null : exchangeOutput,
                      icon: const Icon(Icons.swap_horiz_outlined),
                      label: const Text('交换报告模板')),
                  if (grouped)
                    const Text('请保存模板后从“多样品工作流”执行统计、预览和导出。')
                  else if (finished && !dirty)
                    FilledButton.tonalIcon(
                        onPressed: () => showDialog<void>(
                            context: context,
                            barrierDismissible: false,
                            builder: (_) =>
                                ReportDialog(run!, widget.api, single: true)),
                        icon: const Icon(Icons.description_outlined),
                        label: const Text('预览与导出报告'))
                ])));
  }

  Widget box(String op) {
    final palette = Theme.of(context).colorScheme;
    final has = nodes.containsKey(op) || op == 'source';
    final parent = nodes[op]?['from'];
    final ready = op == 'source' || (done[op] != null && !stale.contains(op));
    final active = selected == op;
    Widget tile = Material(
        color: active ? palette.primaryContainer : palette.surface,
        shape: RoundedRectangleBorder(
            side: BorderSide(
                color: active ? palette.primary : palette.outlineVariant),
            borderRadius: BorderRadius.circular(12)),
        child: InkWell(
            onTap: () {
              if (!has) {
                if (op == bandOp) {
                  nodes.putIfAbsent('absorption', () => node('absorption', 'quality'));
                  link('absorption', op);
                } else if(op=='paper_table'){
                  nodes.putIfAbsent('sheet_table',()=>node('sheet_table','quality'));
                  link('sheet_table',op);
                } else {
                  link('quality', op);
                }
              } else {
                setState(() => selected = op);
              }
            },
            child: Padding(
                padding: const EdgeInsets.all(10),
                child: Column(mainAxisSize: MainAxisSize.min, children: [
                  Icon(
                      ready
                          ? Icons.check_circle_outline
                          : has
                              ? Icons.account_tree_outlined
                              : Icons.add_circle_outline,
                      color: palette.primary),
                  Text(_names[op]!,
                      style: Theme.of(context).textTheme.titleSmall),
                  Text(
                      !has
                          ? '点击添加'
                          : parent == null
                              ? '只读'
                              : done[op] != null && !ready
                                  ? '待重算'
                                  : '← ${_names[parent]}',
                      style: Theme.of(context).textTheme.bodySmall)
                ]))));
    if (has && op != 'source') {
      tile = Draggable<String>(
          data: op,
          dragAnchorStrategy: canvas ? pointerDragAnchorStrategy : childDragAnchorStrategy,
          feedback: Material(
              color: palette.primary,
              borderRadius: BorderRadius.circular(12),
              child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Text(_names[op]!,
                      style: TextStyle(color: palette.onPrimary)))),
          child: tile);
    }
    return DragTarget<String>(
        onWillAcceptWithDetails: (d) => workflowEdge(d.data, op),
        onAcceptWithDetails: (d) => link(d.data, op),
        builder: (_, candidates, rejected) => Container(
            width: 122,
            padding: const EdgeInsets.all(3),
            color: candidates.isEmpty ? null : palette.primary,
            child: tile));
  }

  Widget panel() {
    final n = nodes[selected],
        result = done[selected],
        opts = n?['options'] ?? {};
    final state = run?['state'];
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      if (state?['error'] != null)
        Text('${_names[state['error']['op']]} · ${state['error']['message']}',
            style: TextStyle(color: Theme.of(context).colorScheme.error)),
      if (review)
        for (final w in done['quality']['warnings']) Text('请复核 · $w'),
      if (trendReview != null && !dirty) PendingTrend(pending: trendReview!),
      if (colorReview != null && !dirty)
        const Text('色度计算已暂停。请复核当前样品的透过率、参比、发光和光程条件。'),
      if (peakReview != null && !dirty)
        Text('峰表 v${peakReview!["version"]} 已就绪。复核并勾选后再拟合，已保存的峰表不会改写。'),
      if (selected == 'fit' && n?['from'] == 'peaks')
        const Text('峰型拟合将使用上游峰表。每份样品在拟合前单独复核，预处理沿用寻峰所用的版本。'),
      Text(_names[selected]!, style: Theme.of(context).textTheme.titleMedium),
      if (selected == 'source')
        SelectableText(
            '${asset['name']} · ${asset['kind']}\nSHA-256 ${asset['sha256']}'),
      if (n != null)
        Wrap(crossAxisAlignment: WrapCrossAlignment.center, children: [
          if (_fields.containsKey(selected))
            TextButton.icon(
                onPressed: () => edit(selected),
                icon: const Icon(Icons.tune),
                label: const Text('节点参数')),
          if (selected == 'peaks' || selected == 'fit')
            for (final p in ['quality', 'preprocess', if (selected=='fit') 'peaks'])
              if (nodes.containsKey(p))
                ChoiceChip(
                    label: Text('接在${_names[p]}后'),
                    selected: n['from'] == p,
                    onSelected: (_) => link(p, selected)),
          if (selected != 'quality' &&
              !(selected == 'peaks' && nodes['fit']?['from']=='peaks') &&
              !(selected == 'absorption' && nodes.containsKey(bandOp)) &&
              !(selected=='sheet_table' && nodes.containsKey('paper_table')))
            TextButton(
                onPressed: () => setState(() {
                      nodes.remove(selected);
                      if (output?[0]['from'] == selected) {
                        output = null;
                      } else {
                        final Map? style = reportBranch?[0]['options'];
                        final List? panels = style?['plate']?['panels'];
                        if (panels != null && panels.any((p) => p['op'] == selected)) {
                          style!.remove('plate');
                          ScaffoldMessenger.of(context).showSnackBar(
                              const SnackBar(content: Text('多子图引用了已移除的节点，请重新配置拼版。')));
                        }
                      }
                      for (final v in nodes.values) {
                        if (v['from'] == selected) v['from'] = 'quality';
                      }
                      selected = 'quality';
                    }),
                child: const Text('移除节点'))
        ]),
      if (nodes['absorption'] != null && nodes['absorption']!['options']['unit'] == null)
        TextButton.icon(onPressed: () => edit('absorption'), icon: const Icon(Icons.warning_amber),
            label: const Text('请先指定吸光度换算的输入单位')),
      if (colorNeedsInput)
        TextButton.icon(onPressed: () => edit(workflowColorOp),
            icon: const Icon(Icons.warning_amber),
            label: const Text('请先设置色度节点的四项参数')),
      if (nodes.containsKey(seriesTrendOp))
        const Text('序列趋势直接连接质检，按原始帧序计算。全局通道只用于质检和其他节点，每份样品在保存趋势前暂停复核。'),
      if (trendNeedsInput)
        TextButton.icon(onPressed: () => edit(seriesTrendOp),
            icon: const Icon(Icons.warning_amber),
            label: const Text('请先指定序列帧范围、趋势横轴和特征窗')),
      if (selected == seriesTrendOp && n != null && !trendNeedsInput)
        Text(trendConditions(opts))
      else if (selected == workflowColorOp && !colorNeedsInput)
        Text(colorConditions(opts))
      else if (selected != seriesTrendOp && opts.isNotEmpty)
        Text([
          for (final k in opts.keys)
            if (k == 'windows') '指定窗口 ${opts[k].length} 个'
            else if(k=='initial_peaks') '手动初始峰 ${opts[k].length} 个'
            else '${_labels[k]} ${opts[k] is bool ? (opts[k] ? "开" : "关") : _translations[opts[k]] ?? opts[k]}'
        ].join('　')),
      if (result != null && !stale.contains(selected)) ...[
        Text(result['summary']),
        for (final w in result['warnings']) Text(w),
        if ((result['preview'] ?? []).isNotEmpty)
          RecordTable(key: ObjectKey(result), rows: result['preview']),
        if (result['id'] != null)
          OutlinedButton.icon(
              onPressed: () => _close(result['id']),
              icon: const Icon(Icons.open_in_new),
              label: const Text('打开结果与出版工具'))
      ]
    ]);
  }

  @override
  Widget build(BuildContext context) {
    if (assets.isEmpty) {
      return PopScope(
          canPop: !busy,
          child: AlertDialog(
              title: const Text('科研工作流'),
              content: SizedBox(width: 480, child: SingleChildScrollView(
                  child: Column(mainAxisSize: MainAxisSize.min,
                      crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text(widget.importFiles == null
                        ? '请先导入光谱、XRD、晶体结构或宝石观察，或在数据表编辑器中保存派生版本。'
                        : '从光谱、粉末 XRD 或 CIF 开始。导入后会自动选中首个成功归档的原件，再由你确认通道和执行质检。'),
                    if (busy) const LinearProgressIndicator(),
                    if (importNotice != null) importSummary(),
                    if (error != null) SelectableText(error!,
                        style: TextStyle(color: Theme.of(context).colorScheme.error))
                  ]))),
              actions: [
                TextButton(
                    onPressed: busy ? null : () => Navigator.pop(context),
                    child: const Text('关闭')),
                if (widget.importFiles != null) importButton()
              ]));
    }
    return PopScope<String>(
        canPop: !busy && !_pending,
        onPopInvokedWithResult: (didPop, result) {
          if (!didPop && !busy) _close(result);
        },
        child: AlertDialog(
            title: const Text('科研工作流'),
            content: SizedBox(
                width: 890,
                child: SingleChildScrollView(
                    child: AbsorbPointer(
                        absorbing: busy,
                        child: Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              Wrap(
                                  spacing: 12,
                                  crossAxisAlignment: WrapCrossAlignment.center,
                                  children: [
                                    SizedBox(
                                        width: 270,
                                        child: DropdownButton<String>(
                                            isExpanded: true,
                                            value: asset['id'],
                                            items: [
                                              for (final a in assets)
                                                DropdownMenuItem(
                                                    value: a['id'],
                                                    child: Text(
                                                        '${a['name']} · ${a['kind']}',
                                                        overflow: TextOverflow
                                                            .ellipsis))
                                            ],
                                            onChanged: (id) => work(() async {
                                              if (id == null || id == asset['id'] ||
                                                  !await _guard() || !mounted) return;
                                              asset = assets.firstWhere((a) => a['id'] == id);
                                              reset();
                                            }))),
                                    if (widget.importFiles != null) importButton(),
                                    if (channels.isNotEmpty)
                                      SizedBox(
                                          width: 154,
                                          child: DropdownButton<int>(
                                              isExpanded: true,
                                              value: channel,
                                              items: [
                                                for (int i = 0;
                                                    i < channels.length;
                                                    i++)
                                                  DropdownMenuItem(
                                                      value: i,
                                                      child: Text(
                                                          '${i + 1} · ${channels[i]}',
                                                          overflow: TextOverflow
                                                              .ellipsis))
                                              ],
                                              onChanged: run == null
                                                  ? (i) => setState(
                                                      () => channel = i!)
                                                  : null)),
                                    PopupMenuButton<Map>(
                                        enabled: templates.isNotEmpty,
                                        onSelected: (t) => work(() async {
                                          if (await _guard() && mounted) load(t['spec'], saved: t);
                                        }),
                                        itemBuilder: (_) => [
                                              for (final t in templates)
                                                PopupMenuItem(
                                                    value: t as Map,
                                                    child: Text(
                                                        '${t['title']} v${t['version']} · ${t['spec']['kind']}'))
                                            ],
                                        child: const Padding(
                                            padding: EdgeInsets.all(10),
                                            child: Text('加载模板 ▾'))),
                                    PopupMenuButton<String>(
                                        enabled: runs.isNotEmpty,
                                        onSelected: (id) =>
                                            work(() => restore(id)),
                                        itemBuilder: (_) => [
                                              for (final r in runs)
                                                PopupMenuItem(
                                                    value: r['id'],
                                                    child: Text(
                                                        '${r['title']} v${r['version']} · ${assets.firstWhere((a) => a['id'] == r['asset'])['name']} · ${r['updated']}'))
                                            ],
                                        child: const Padding(
                                            padding: EdgeInsets.all(10),
                                            child: Text('恢复任务 ▾'))),
                                    TextButton(
                                        onPressed: () => work(() async {
                                          if (await _guard() && mounted) reset();
                                        }),
                                        child: const Text('新建'))
                                  ]),
                              if (importNotice != null) importSummary(),
                              if (draft?.warning != null)
                                Text(draft!.warning!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
                              if (draft?.editing == true)
                                const Text('正在编辑本机草稿。请保存为模板后再执行，历史任务不会自动继续。')
                              else if (draft?.saved != null)
                                Wrap(crossAxisAlignment: WrapCrossAlignment.center, children: [
                                  Text('本机草稿 · ${draft!.saved!["title"].toString().isEmpty ? "未命名工作流" : draft!.saved!["title"]}'),
                                  TextButton(onPressed: () => work(_restoreDraft), child: const Text('恢复草稿')),
                                  TextButton(onPressed: () => work(_discardSaved), child: const Text('放弃草稿')),
                                ]),
                              if (_batchRequested)
                                Wrap(crossAxisAlignment: WrapCrossAlignment.center, children: [
                                  const Text('核对原件和通道，填写模板名称并配置节点，或加载已有模板。'),
                                  FilledButton(
                                    onPressed: !templateNeedsInput && !cancelled &&
                                        title.text.trim().isNotEmpty && nodes.length > 1
                                        ? _returnToGroups : null,
                                    child: Text(dirty ? '保存模板并返回多样品工作流' : '返回多样品工作流')),
                                  TextButton(onPressed: () => setState(() => _batchRequested = false),
                                    child: const Text('暂不批量')),
                                ]),
                              if (imported.contains(asset['id']) && run == null)
                                Text('已选中 · ${asset['name']}。请核对原件和通道，填写模板名称后先执行质检，或加载已有模板并单步执行。'),
                              Wrap(
                                  spacing: 8,
                                  crossAxisAlignment: WrapCrossAlignment.center,
                                  children: [
                                    SizedBox(
                                        width: 250,
                                        child: TextField(
                                            controller: title,
                                            focusNode: titleFocus,
                                            readOnly: busy,
                                            onChanged: (_) => setState(() {}),
                                            decoration: InputDecoration(
                                                labelText: '模板名称',
                                                suffixText: flow == null
                                                    ? null
                                                    : 'v${flow!['version']}'))),
                                    if (imported.contains(asset['id']) && flow == null && run == null)
                                      FilledButton.tonalIcon(
                                          onPressed: !templateNeedsInput && title.text.trim().isNotEmpty && nodes.length > 1
                                              ? () => work(checkSource) : null,
                                          icon: const Icon(Icons.fact_check_outlined),
                                          label: const Text('保存模板并质检')),
                                    OutlinedButton(
                                        onPressed: !templateNeedsInput && dirty && !cancelled &&
                                                title.text.trim().isNotEmpty &&
                                                nodes.length > 1
                                            ? () => work(save)
                                            : null,
                                        child: Text(
                                            run == null ? '保存模板' : '保存并更新任务')),
                                    TextButton(
                                        onPressed: templateNeedsInput ? null : () =>
                                            work(() => transfer(true)),
                                        child: const Text('复制 JSON')),
                                    TextButton(
                                        onPressed: () =>
                                            work(() => transfer(false)),
                                        child: const Text('粘贴导入')),
                                    OutlinedButton.icon(
                                        icon: const Icon(
                                            Icons.library_books_outlined),
                                        onPressed: _groups,
                                        label: const Text('多样品工作流'))
                                  ]),
                              const SizedBox(height: 14),
                              if (canStartTrend)
                                OutlinedButton.icon(
                                  onPressed: startTrend,
                                  icon: const Icon(Icons.show_chart),
                                  label: const Text('改用序列特征窗趋势流程')),
                              if (canStartBands && ops.contains(workflowColorOp))
                                OutlinedButton.icon(
                                  onPressed: startColor,
                                  icon: const Icon(Icons.palette_outlined),
                                  label: const Text('改用透射色度流程')),
                              if (canStartBands)
                                OutlinedButton.icon(
                                  onPressed: startBands,
                                  icon: const Icon(Icons.area_chart_outlined),
                                  label: const Text('改用吸光度与吸收带流程')),
                              Text(asset['kind']=='table'
                                  ? '派生表按已保存的列角色与单位分析。点击论文三线表会自动连接派生三线表。切换数据版本须新建任务。'
                                  : '实验性功能。点击添加节点，或将「质量检查」「预处理」「寻峰」拖到目标节点。卡片下方标明上游来源。'),
                              Wrap(spacing: 8, crossAxisAlignment: WrapCrossAlignment.center,
                                  children: [
                                    TextButton.icon(
                                        onPressed: () => setState(() => canvas = !canvas),
                                        icon: Icon(canvas ? Icons.view_agenda_outlined : Icons.hub_outlined),
                                        label: Text(canvas ? '紧凑排列' : '自由画布')),
                                    if (canvas) ...[
                                      TextButton.icon(
                                          onPressed: () => setState(() {
                                            positions.clear();
                                            viewId++;
                                          }),
                                          icon: const Icon(Icons.auto_awesome_mosaic_outlined),
                                          label: const Text('自动排列')),
                                      const Text('拖顶部横柄移动，拖卡片连线。滚轮缩放，拖空白处平移。'),
                                    ]
                                  ]),
                              if (canvas)
                                WorkflowCanvas(
                                    key: ValueKey(viewId),
                                    operations: cards,
                                    parents: {for (final n in nodes.values) n['op']: n['from']},
                                    positions: positions,
                                    names: _names,
                                    onMove: (op, xy) => setState(() => positions[op] = xy),
                                    tile: box)
                              else
                                Wrap(spacing: 8, runSpacing: 6, children: [
                                  for (final op in cards) box(op)
                                ]),
                              const Divider(),
                              outputBranch(),
                              panel()
                            ])))),
            actions: [
              if (busy && !_confirming && !reviewingSample) const LinearProgressIndicator(),
              if (error != null)
                Text(error!,
                    style:
                        TextStyle(color: Theme.of(context).colorScheme.error)),
              if (run != null)
                Text(
                    '${done.length}/${nodes.length} 步${cancelled ? ' · 已取消，已存结果保留' : paused ? ' · 已暂停' : ''}'),
              TextButton(
                  onPressed: busy ? null : () => _close(),
                  child: const Text('关闭')),
              if (playing)
                OutlinedButton(
                    onPressed: stop
                        ? null
                        : () => setState(() => stop = cancelAtBoundary = true),
                    child: const Text('当前步后取消')),
              if (playing)
                OutlinedButton(
                    onPressed: stop ? null : () => setState(() => stop = true),
                    child: Text(stop ? '正在收尾' : '当前步后暂停')),
              if (cancelled)
                FilledButton(
                    onPressed: busy ? null : () => work(() => advance('resume')),
                    child: const Text('恢复已取消任务')),
              if (run != null && !cancelled && !finished && !playing && !dirty)
                TextButton(
                    onPressed: busy ? null : () => work(() => advance('cancel')),
                    child: const Text('取消任务')),
              if (run != null && !paused && !finished && !playing)
                TextButton(
                    onPressed: busy ? null : () => work(() => advance('pause')),
                    child: const Text('暂停')),
              if (!cancelled)
              OutlinedButton(
                  onPressed: busy || dirty || finished
                      ? null
                      : () => work(() => execute(false)),
                  child: Text(trendReview != null ? '预览序列并单步'
                      : colorReview != null ? '复核色度并单步'
                      : peakReview != null ? '复核峰表并单步' : review
                      ? '确认复核并单步'
                      : run?['state']['error'] != null
                          ? '重试失败步'
                          : '单步执行')),
              if (!cancelled)
              FilledButton(
                  onPressed: busy || dirty || finished
                      ? null
                      : () => work(() => execute(true)),
                  child: Text(finished
                      ? '已完成'
                      : trendReview != null ? '预览并复核序列趋势'
                      : colorReview != null ? '复核样品色度'
                      : peakReview != null ? '复核峰表并拟合' : review
                          ? '确认复核并继续'
                          : run == null
                              ? '运行全部'
                              : '继续运行'))
            ]));
  }
}

class _Settings extends StatefulWidget {
  const _Settings(this.op, this.old, {this.reviewed = false});
  final bool reviewed;
  final String op;
  final Map old;
  @override
  State<_Settings> createState() => _SettingsState();
}

class _SettingsState extends State<_Settings> {
  late final values = {
    for (final k in _fields[widget.op]!) if(widget.old.containsKey(k)) k: widget.old[k].toString()
  };
  late List peaks=widget.old['initial_peaks']??[];
  late final shared={for(final k in ['share_width','share_eta']) k:widget.old[k]==true};
  String? error;
  void apply() {
    final options = <String, dynamic>{};
    for (final k in values.keys) {
      final v = values[k]!.trim();
      if (v.isEmpty) continue;
      if (_choices.containsKey(k)) {
        options[k] = v;
        continue;
      }
      final n = num.tryParse(v);
      if (n == null || !n.isFinite) {
        setState(() => error = '请检查${_labels[k]}');
        return;
      }
      options[k] = n;
    }
    if (widget.op == 'absorption' && options['unit'] == null) {
      setState(() => error = '请选择原始纵轴单位。');
      return;
    }
    if(widget.op=='fit'){
      if(peaks.length>(options['max_peaks']??4)){
        setState(()=>error='初始峰超过峰数上限，默认最多 4 个。');return;
      }
      if(peaks.isNotEmpty && peaks.first['area_ratio']!=null){
        setState(()=>error='峰位最小的初始峰是面积基准，不能设置面积比。');return;
      }
      if(shared['share_width']==true && peaks.map((p)=>p['fwhm']).toSet().length>1){
        setState(()=>error='共享半高宽时各初始峰宽度须一致。');return;
      }
      if(peaks.isNotEmpty)options['initial_peaks']=peaks;
      for(final key in shared.keys){
        if(shared[key]==true||widget.old.containsKey(key))options[key]=shared[key];
      }
    }
    Navigator.pop(context, options);
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
          title: Text('${_names[widget.op]}参数'),
          content: SizedBox(
              width: 360,
              child: SingleChildScrollView(
                  child: Column(children: [
                if (widget.op == 'absorption')
                  const Text('直接使用原谱。透过率换算为 A = −log₁₀(T)，百分数先除以 100。请核对所有原件的纵轴单位。')
                else
                  const Text('留空沿用该方法默认值。范围与间距使用原件横轴单位。'),
                if (widget.reviewed) const Text('初值来自寻峰结果。请在寻峰节点设置阈值与间距，运行时逐样品复核。'),
                for (final k in _fields[widget.op]!)
                  if (!(widget.reviewed && (k=='distance' || k=='threshold')))
                  if (_choices.containsKey(k))
                    DropdownButtonFormField<String>(
                        initialValue: values[k] ?? '',
                        decoration: InputDecoration(labelText: _labels[k]),
                        items: [
                          DropdownMenuItem(
                              value: '', child: Text(k == 'unit' ? '请选择' : '方法默认值')),
                          for (final v in _choices[k]!)
                            DropdownMenuItem(
                                value: v, child: Text(_translations[v]!))
                        ],
                        onChanged: (v) => setState(() => values[k] = v!))
                  else
                    TextFormField(
                        initialValue: values[k],
                        decoration: InputDecoration(labelText: _labels[k]),
                        onChanged: (v) => values[k] = v),
                if(widget.op=='fit') ...[
                  if(values['background']=='exponential')
                    const Text('背景 A exp[−k(x−x₀)]，x₀ 为区间内最小采样坐标，沿横轴递增方向衰减，无常数项。'),
                  for(final k in shared.keys)
                    CheckboxListTile(contentPadding:EdgeInsets.zero,title:Text(_labels[k]!),value:shared[k],
                      onChanged:(v)=>setState(()=>shared[k]=v!)),
                  if (!widget.reviewed) WorkflowPeaks(initial:peaks,changed:(v)=>peaks=v)
                ],
                if(widget.op=='paper_table') const Text('沿用数据表时按各列单独设置取位。误差有效数字只用于统一括号或 ± 模式。'),
                if(widget.op=='preprocess')const Text('导数支路仅供对照。寻峰和拟合需接在未求导的预处理或质量检查之后。'),
                if (error != null) Text(error!,style:TextStyle(color:Theme.of(context).colorScheme.error))
              ]))),
          actions: [
            TextButton(
                onPressed: () => Navigator.pop(context),
                child: const Text('取消')),
            FilledButton(onPressed: apply, child: const Text('应用参数'))
          ]);
}
