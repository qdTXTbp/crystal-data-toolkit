import 'dart:convert';
import 'dart:io' show Directory;
import 'tool_session.dart' show ToolDraftFile, ToolWindowKey;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../api.dart';
import 'sample_browser.dart';
import 'workflow_groups.dart';
import 'workflow_canvas.dart';
import 'drag_guard.dart';
import 'workflow_nodes.dart';
import 'research_labels.dart';
import 'research_dialog.dart';
import 'report_dialog.dart';
import 'report_exchange.dart';
import 'workflow_peaks.dart';
import 'workflow_peak_review.dart';
import 'workflow_color.dart';
import 'workflow_conditions.dart';
import 'workflow_series.dart';
import 'series_trend.dart';
import 'grid_plot.dart';
import 'absorption_bands.dart';

part 'workflow_drafts.dart';
part 'workflow_language.dart';
part 'workflow_studio.dart';
part 'workflow_history.dart';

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
  'sites': '分数坐标与占位率',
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
  'peaks': ['threshold', 'distance','baseline'],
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
  'share_width':'共享半高全宽',
  'share_eta':'共享伪 Voigt 混合系数',
  'initial_peaks':'手动初始峰',
  'wavelength': '波长 Å',
  'fwhm': '半高全宽 °'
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
  'max': '最大绝对值',
  'area': '绝对强度梯形积分',
  'l2': 'L₂ 范数',
  'pseudo_voigt': '伪 Voigt',
  'gaussian': '高斯峰',
  'lorentzian': '洛伦兹峰',
  'const':'常数',
  'exponential':'指数衰减（实验性）',
  'off':'关闭',
  'voigt':'Voigt 卷积',
  'split_gaussian':'非对称高斯峰'
};

bool workflowEdge(String parent, String child) {
  final a=workflowMethod(parent), b=workflowMethod(child);
  return (b == workflowColorOp || b == seriesTrendOp || researchTemplates.contains(b)) ? a == 'quality'
    : b == bandOp ? a == 'absorption'
    : b == 'paper_table' ? a == 'sheet_table' : a == 'source'
    ? b == 'quality'
    : a == 'quality'
        ? _names.containsKey(b) && b != 'quality' && b != 'source'
        : a == 'preprocess' && (b == 'peaks' || b == 'fit') ||
            a == 'peaks' && b == 'fit';
}

// JSON object key order is not part of the recipe. Node order and the order
// of ranges, manual seeds and layout panels are scientifically meaningful.
bool _sameRecipe(Object? a,Object? b){
  if(a==b)return true;
  if(a is Map&&b is Map){
    return a.length==b.length&&a.keys.every((k)=>b.containsKey(k)&&_sameRecipe(a[k],b[k]));
  }
  if(a is List&&b is List){
    return a.length==b.length&&a.indexed.every((p)=>_sameRecipe(p.$2,b[p.$1]));
  }
  return false;
}

Set<String> workflowAffected(Map? saved, Map spec) {
  final old = {
    for (final n in saved?['nodes'] ?? []) workflowNodeId(n): workflowNodeForCompare(n),
    for (final n in saved?['output'] ?? []) workflowNodeId(n): workflowNodeForCompare(n),
  };
  final changed = <String>{};
  if (saved != null && (saved['channel'] != spec['channel'] || saved['kind'] != spec['kind'] ||
    !_sameRecipe(saved['basis'],spec['basis']))) {
    changed.add('source');
  }
  for (final n in [...spec['nodes'], ...?spec['output']]) {
    final List? panels = n['op'] == 'layout'
        ? (n['options']['plate']?['panels']) : null;
    final id = workflowNodeId(n);
    if (!_sameRecipe(workflowNodeForCompare(n),old[id]) ||
        changed.contains(n['from']) ||
        (panels?.any((p) => changed.contains(p['op'])) ?? false)) {
      changed.add(id);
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
      this.active, this.initialSpec, this.importFiles, this.draftDirectory,
      this.reviewedResult,this.english=false,this.initialRunId});
  final String? initialRunId;
  final Map? reviewedResult;
  final bool english;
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
        (v['kind']!='table'||v['metadata']?['sheet']!=null||
          v['sha256']!=null||hasTableRows(v['metadata']?['rows']))).toList();
  bool hasTableRows(dynamic rows) => rows is int ? rows > 0 : rows is List && rows.isNotEmpty;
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
      setState(() => error = t('本机草稿写入失败或已被其他窗口修改。已保留当前编辑，请先另存模板。','Cannot save the local draft. Check other windows or save a separate template.'));
      return false;
    }
  }

  Future<bool> _guard({bool importing = false, bool restoring = false}) async {
    if (!_pending) return true;
    if (_confirming) return false;
    _confirming = true;
    try {
      final choice = await _leaveWorkflow(context, draft,
          importing: importing, restoring: restoring,english:en);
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
        AlertDialog(title: Text(t('放弃这份本机草稿？','Discard this local draft?')),
          content: Text(t('已保存的模板和任务不受影响。','Saved templates and runs stay unchanged.')),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: Text(t('取消','Cancel'))),
            FilledButton(onPressed: () => Navigator.pop(ctx,true), child: Text(t('放弃草稿','Discard draft'))),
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
            flow: dirty ? null : flow,english:en,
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
  Map? flow, run, basis;
  final undoSteps=<Map>[],redoSteps=<Map>[];
  final inspectorKey=GlobalKey();
  final _cardGuard = DragGuard();
  final _recipeFocus = FocusNode();
  Offset? _cardOrigin;
  String? _dragging, _dragRecipe;
  bool _arranging = false;
  Offset? _originFor(String id) =>
      _cardGuard.active && id == _dragging && mounted && !busy &&
      _dragRecipe == jsonEncode([asset['id'], viewId, spec])
          ? _cardOrigin : null;
  bool checking=false;
  void _update(VoidCallback fn){if(mounted)setState(fn);}
  List? output;
  String? error;
  String selected = 'quality';
  int channel = 0;
  bool busy = false, playing = false, stop = false, cancelAtBoundary = false;
  Map<String, Map> nodes = {};
  bool numbered = false;
  final positions = <String, List<int>>{};
  bool canvas = false;
  int viewId = 0;
  List<String> get cards => ['source', 'quality', ...ops];
  Map get done => run?['state']['done'] ?? {};
  List<String> get methods => workflowMethodsFor(asset,_kinds[asset['kind']]!);
  List<String>? _preferred;
  List<String> get ops {
    final cards = orderedWorkflowCards(methods,nodes.keys);
    if (_preferred == null) return cards;
    // Preserve active slots in the catalog. If a connection is changed,
    // resolve that dependency before publishing the next execution order.
    final pending = <String>{
      for (final id in _preferred!) if (cards.contains(id) && nodes.containsKey(id)) id,
      for (final id in cards) if (nodes.containsKey(id)) id,
    };
    final order = <String>[];
    while (pending.isNotEmpty) {
      final id = pending.where((k) => !pending.contains(nodes[k]?['from'])).firstOrNull;
      if (id == null) return cards; // server will reject an invalid graph
      order.add(id);
      pending.remove(id);
    }
    var index = 0;
    return [for (final id in cards) nodes.containsKey(id) ? order[index++] : id];
  }

  void _reorderNode(String from, String to) {
    final order = ops.where(nodes.containsKey).toList();
    final i = order.indexOf(from), j = order.indexOf(to);
    if (i < 0 || j < 0 || i == j || busy) return;
    order.insert(j, order.removeAt(i));
    final ready = {'quality'};
    for (final id in order) {
      if (!ready.contains(nodes[id]!['from'])) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text(t('上游步骤必须先执行，已保留原顺序。','Run parent steps first. The original order is unchanged.'))));
        return;
      }
      ready.add(id);
    }
    change(() {
      _preferred = order;
      selected = from;
    });
  }
  List get channels => asset['metadata']?['channels'] ?? [];
  Map get spec => {
        'schema': numbered ? 3 : output == null ? 1 : 2,
        'kind': asset['kind'],
        'channel': channel,
        if(basis!=null)'basis':basis,
        if (_preferred != null)
          'execution_order': ['quality', ...ops.where(nodes.containsKey)],
        'nodes': [
          for (final op in ['quality', ...ops])
            if (nodes.containsKey(op))
              {if(numbered)'id':op, ...workflowNodeForCompare(nodes[op]!)},
        ],
        if (output != null) 'output': output,
        if (positions.isNotEmpty)
          'positions': {for (final op in cards) if (positions.containsKey(op)) op: positions[op]}
      };
  Map node(String op, String parent) =>
      {'op': op, 'from': parent, 'options': <String, dynamic>{}};
  bool get dirty =>
      flow == null ||
      !_sameRecipe(flow!['spec'],spec) ||
      title.text.trim() != flow!['title'];
  bool get finished => run != null && done.length == nodes.length;
  bool get review =>
      ((done['quality']?['warnings'] ?? []) as List).isNotEmpty &&
      run?['state']['reviewed'] != true;
  bool reviewingSample = false;
  Map? get peakReview => run?['state']['peak_review'];
  Map? get colorReview => run?['state']['color_review'];
  Map? get researchReview => run?['state']['research_review'];
  Map? get trendReview => run?['state']['trend_review'];
  String? need(String method,bool Function(Map) ready) {
    for (final entry in nodes.entries) {
      if (entry.value['op']==method && !ready(entry.value['options'])) return entry.key;
    }
    return null;
  }
  String? get trendMissing => need(seriesTrendOp,trendTemplateReady);
  String? get colorMissing => need(workflowColorOp,colorTemplateReady);
  String? get unitMissing => need('absorption',(o)=>o['unit']!=null);
  bool get templateNeedsInput =>
      unitMissing != null || colorMissing != null || trendMissing != null;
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
      final requestedRun=widget.initialRunId;
      if(requestedRun==null&&widget.initialSpec!=null)load(widget.initialSpec!);
      work(()async{
        await refresh();
        if(mounted&&requestedRun!=null)await restore(requestedRun);
      });
    }
  }

  @override
  void dispose() {
    _cardGuard.end();
    _recipeFocus.dispose();
    titleFocus.dispose();
    title.dispose();
    super.dispose();
  }

  void reset() {
    _preferred = null;
    undoSteps.clear();redoSteps.clear();basis=null;
    numbered = false;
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
      if (methods.isNotEmpty && !researchTemplates.contains(methods.first))
        methods.first: node(methods.first, 'quality')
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
    if (chosen == null) throw FormatException(t('新原件暂不支持工作流。请在样品页检查。','This source is unavailable for workflows. Check the sample.'));
    assets = next;
    asset = chosen;
    imported.addAll(batch.added);
    reset();
    await refresh();
  }

  Widget importButton() => OutlinedButton.icon(
      onPressed: busy ? null : () => work(importSource),
      icon: const Icon(Icons.file_open_outlined),
      label: Text(t('导入原件','Import source')));

  Widget importSummary() => ConstrainedBox(
      constraints: const BoxConstraints(maxHeight: 108),
      child: SingleChildScrollView(
          child: SelectableText(importNotice!)));

  Future<void> checkSource() async {
    selected = 'quality';
    await save();
    if (!mounted) return;
    if (dirty) throw FormatException(t('模板已保存，但归档参数有变化。请加载保存的模板并核对后单步执行质检。','Saved settings changed. Reload the template, verify it and step through quality review.'));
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
    change(() {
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
          asset: const {}, english: en, workflowOptions: previous));

  Future<void> startTrend() async {
    if (!canStartTrend) return;
    final options = await trendSettings(const {});
    if (!mounted || options == null) return;
    change(() {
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
    change(() {
      nodes = {
        'quality': node('quality', 'source'),
        workflowColorOp: {...node(workflowColorOp, 'quality'), 'options': options}
      };
      selected = workflowColorOp;
    });
  }

  void load(Map raw, {Map? saved, Map? execution,bool rewinding=false}) {
    if ((raw['nodes'] as List).any((n)=>n['op']!='quality'&&!methods.contains(n['op']))) {
      throw FormatException(t('请核对原件类型。派生表节点须先保存派生表。','Check the source type. Sheet nodes require a derived table.'));
    }
    if (raw['kind'] != asset['kind'] ||
        (channels.isNotEmpty && raw['channel'] >= channels.length))
      throw FormatException(t('请先选择相同类型且通道匹配的原件。','Choose a source of the same type and channel.'));
    if(!rewinding){undoSteps.clear();redoSteps.clear();}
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
    basis=copy['basis'];
    output = copy['output'];
    numbered=copy['schema']==3;
    _preferred = (copy['execution_order'] as List?)?.cast<String>();
    nodes = {for (final n in copy['nodes']) workflowNodeId(n): n as Map};
    positions.clear();
    for (final op in cards) {
      final xy = copy['positions']?[op];
      if (xy != null) positions[op] = List<int>.from(xy);
    }
    viewId++;
    canvas = positions.isNotEmpty;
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
    if(!mounted)return;
    final owner=assets.where((v)=>v['id']==saved['asset']).firstOrNull;
    if(owner==null)throw FormatException(t('任务原件已不可用。','The original source is unavailable.'));
    checkedRun(saved,id:id,source:owner);
    if(!await _guard()||!mounted)return;
    asset=owner;
    reset();
    load(saved['flow']['spec'], saved: saved['flow'], execution: saved);
    final focus=saved['state']?['error']?['op']??
      nodes.keys.where((op)=>!done.containsKey(op)).firstOrNull??nodes.keys.last;
    if(nodes.containsKey(focus))selected=focus;
  }

  Future<void> advance(String action, [Map<String, dynamic>? extra]) async {
    final owner=run!['id'],revision=run!['revision'];
    final failed=run!['state']?['error']?['op'];
    final retry=action=='step'&&failed!=null&&extra==null;
    final next=await call(retry?'retry':action, {
      'run':owner,'revision':revision,if(retry)...{...identity,'node':failed},...?extra});
    if(!mounted||run?['id']!=owner||run?['revision']!=revision)return;
    checkedRun(next,id:owner);
    if(next['project']!=null&&(next['revision'] is! int||next['revision']<=revision)){
      throw FormatException(t('任务版本未更新，请从历史重新打开。','The run revision did not advance. Reopen it from history.'));
    }
    run=next;
    if(next['state']?['error']?['op'] case final String failedOp){
      if(nodes.containsKey(failedOp))selected=failedOp;
    }
    setState(() {});
  }

  Future<void> save() async {
    if (unitMissing != null) throw FormatException(t('请先指定吸光度换算的输入单位。','Specify the input unit for absorbance.'));
    if (colorMissing != null) throw FormatException(t('请先设置色度节点的四项参数。','Configure all four color settings first.'));
    if (trendMissing != null) throw FormatException(t('请先指定序列帧范围、横轴和窗口。','Set the frame range, axis and windows first.'));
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
    if (researchReview case final Map pending) {
      if (paused) await advance('resume');
      if (!mounted || researchReview?['token']!=pending['token']) return;
      final key=run!['id'],revision=run!['revision'];
      setState(()=>reviewingSample=true);
      final decision=await confirmResearchConditions(context,pending,
        sample:'${asset["sample"]??widget.project} · ${asset["name"]}',
        node:name(pending['node_id']),sourceHash:asset['sha256'],english:en);
      if(mounted)setState(()=>reviewingSample=false);
      if(!mounted||decision==null||run?['id']!=key||run?['revision']!=revision)return;
      await advance('step',{'node':pending['node_id'],'research_confirmation':decision});
      return;
    }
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
      final started=await call('start',{...identity,'template':flow!['id']});
      if(!mounted)return;
      checkedRun(started);
      run=started;
      await refresh();
    }
    if (colorReview != null || researchReview != null || trendReview != null) return;
    if (paused) await advance('resume');
    if (review && colorReview == null && researchReview == null && trendReview == null) await advance('review');
    do {
      if (!mounted || stop || finished || colorReview != null || researchReview != null || trendReview != null) break;
      if (peakReview case final Map pending) {
        setState(() => reviewingSample = true);
        final decision = await chooseWorkflowPeaks(context, pending, asset['name']);
        if (mounted) setState(() => reviewingSample = false);
        if (!mounted || decision == null) return;
        await advance('step', {'peak_selection': decision});
      } else {
        await advance('step');
      }
      if (run!['state']['error'] != null || review || peakReview != null || colorReview != null || researchReview != null || trendReview != null) break;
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
            .showSnackBar(SnackBar(content: Text(t('已复制工作流 JSON，含节点、参数和画布布局','Copied workflow JSON with nodes, options and layout'))));
    } else {
      final value = (await Clipboard.getData(Clipboard.kTextPlain))?.text ?? '';
      if (value.isEmpty || utf8.encode(value).length > 512*1024)
        throw FormatException(t('请复制 512 KB 内的工作流 JSON。','Copy workflow JSON up to 512 KB.'));
      final valid = await call('validate', {'spec': jsonDecode(value)});
      if (mounted && await _guard() && mounted) load(valid['spec']);
    }
  }

  void link(String from, String op) {
    if (!workflowEdge(from, op) ||
        !ops.contains(op) || !nodes.containsKey(from)&&from!='absorption'&&from!='sheet_table') return;
    final parent = workflowMethod(from);
    final child = workflowMethod(op);
    if (nodes.length + (nodes.containsKey(from)?0:1) + (nodes.containsKey(op)?0:1) > 64) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(t(
        '一个工作流最多包含 64 个计算节点。','A workflow supports at most 64 calculation nodes.'))));
      return;
    }
    if (researchTemplates.contains(child) && !nodes.containsKey(op)) {
      editResearch(op);
      return;
    }
    if (parent == 'peaks') {
      final opts = nodes[op]?['options'] ?? {};
      if ((opts['initial_peaks'] ?? []).isNotEmpty ||
          opts['distance'] != null || opts['threshold'] != null) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text(t('请先清除拟合节点的手动初值、峰距和阈值，再连接寻峰。现有参数已保留。','Clear the fit seeds, spacing and threshold before connecting peaks. Your settings are unchanged.'))));
        return;
      }
    }
    if(parent=='preprocess' && (nodes[from]?['options']?['derivative']??0)!=0) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(t(
        '导数谱不能用于寻峰或拟合。请选择另一条预处理分支。','Select a non-derivative preprocessing branch.'))));
      return;
    }
    if(parent=='preprocess'&&child=='peaks'&&(nodes[op]?['options']?['baseline']??'none')!='none'){
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(t(
        '请先将寻峰节点的「基线」设为「无」，再连接预处理节点，以免重复校正基线。','Remove the peaks baseline before connecting preprocessing.'))));
      return;
    }
    change(() {
      if(!nodes.containsKey(from)&&from=='absorption')nodes[from]=node(from,'quality');
      if(!nodes.containsKey(from)&&from=='sheet_table')nodes[from]=node(from,'quality');
      nodes[op] = {...nodes[op] ?? node(child, from), 'from': from};
      selected = op;
    });
  }

  void duplicateSelected() {
    final current=nodes[selected];
    if(current==null||selected=='quality'||nodes.length>=64)return;
    final op = current['op'] as String;
    final occupied = <String>{
      ...nodes.keys,
      for(final n in flow?['spec']?['nodes']??[]) workflowNodeId(n),
    };
    var index=2;
    while(occupied.contains('${op}__$index')) { index++; }
    final id='${op}__$index';
    change((){
      numbered=true;
      nodes[id] = {...workflowNodeForCompare(jsonDecode(jsonEncode(current))), 'id':id};
      selected=id;
      viewId++;
    });
    _focusNode(id);
  }

  Future<void> editResearch(String id) async {
    final owner=asset['id'];
    final current=nodes[id];
    final options=await showDialog<Map>(context:context,barrierDismissible:false,
      builder:(_)=>ResearchDialog(api:widget.api,project:widget.project,asset:asset,
        assets:widget.assets,operation:workflowMethod(id),english:en,workflow:true,
        previous:current==null?null:{'params':current['options']}));
    if(!mounted||options==null||owner!=asset['id']||nodes[id]!=current)return;
    change((){
      nodes[id]={...current??node(workflowMethod(id),'quality'),'options':options};
      selected=id;
    });
  }

  Future<void> edit(String id) async {
    final op=workflowMethod(id);
    if(researchTemplates.contains(op))return editResearch(id);
    if (!nodes.containsKey(id) || !_fields.containsKey(op)) return;
    final original=nodes[id]!;
    final parent=workflowMethod(original['from']);
    final opts = op == seriesTrendOp
        ? await trendSettings(original['options'])
        : await showDialog<Map>(
        context: context, builder: (_) => op == workflowColorOp
           ? WorkflowColorOptions(previous: original['options'])
           : op=='sheet_grid'
           ? GridPlotDialog(previous:original['options'])
           : op == bandOp
             ? AbsorptionBandDialog(api: widget.api, project: widget.project,
                 record: original['options'],
                 workflowUnit: asset['kind'] == 'uvvis' ? 'nm' : 'cm⁻¹')
             : _Settings(op, original['options'], english:en,
               prepared:parent=='preprocess',reviewed:parent=='peaks'));
    if (mounted && opts != null && nodes[id]==original) change(() => nodes[id]!['options'] = opts);
  }

  Future<void> configureOutput([String? target, bool statistics = false]) async {
    final value = await showDialog<List>(
        context: context,
        barrierDismissible: false,
        builder: (_) => ReportDialog({
              'flow': {'spec': spec}
            }, widget.api, setup: true, single: true, target: target, english: en,
                newStatistics: statistics));
    if (mounted && value != null) change(() => output = value);
  }

  Future<void> exchangeOutput() async {
    final snapshot = jsonEncode(spec);
    final branch = await showDialog<List>(
        context: context,
        barrierDismissible: false,
        builder: (_) => ReportExchangeDialog(
            api: widget.api, spec: jsonDecode(snapshot), english: en));
    if (!mounted || branch == null) return;
    if (jsonEncode(spec) != snapshot) {
      setState(() => error = t('工作流已更改，请重新预览报告模板。','The workflow changed. Preview the report template again.'));
      return;
    }
    change(() {
      output = branch;
      error = null;
    });
  }

  bool get grouped => output?.first['op'] == 'statistics';
  List? get reportBranch => grouped ? output!.sublist(1) : output;

  Widget connectStatistics() {
    final eligible = nodes.keys.where((id)=>statisticsSources.contains(workflowMethod(id)));
    return DragTarget<String>(
        onWillAcceptWithDetails: (d) => eligible.contains(d.data),
        onAcceptWithDetails: (d) {
          if (_originFor(d.data) != null) configureOutput(d.data, true);
        },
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
            label: Text(t('连接多样品统计','Add multi-sample statistics'))));
  }

  Widget outputBranch() {
    final accent = Theme.of(context).colorScheme;
    final out = reportBranch;
    return DragTarget<String>(
        onWillAcceptWithDetails: (d) =>
            nodes.containsKey(d.data) && (reportOps.containsKey(workflowMethod(d.data)) ||
                                         researchTemplates.contains(workflowMethod(d.data))),
        onAcceptWithDetails: (d) {
          if (_originFor(d.data) != null) configureOutput(d.data);
        },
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
                        label: Text(t('连接排版与报告','Add layout and report'))),
                    Text(t('也可拖入上方分析节点','Or drag an analysis node here'))
                  ] else ...[
                    Text(name(output![0]['from'])),
                    if (flow != null && stale.contains('layout'))
                      Text(t('排版、报告与导出待更新','Layout, report and export need updating')),
                    for (final value in [
                      if (grouped)
                        "${t('统计', 'Statistics')}　${reportGroup(output!.first['options']['group_by'], en)}${flow != null && stale.contains('statistics') ? t(' · 待重算', ' · Rerun') : ''}",
                      "${t('排版', 'Layout')}　${out![0]['options']['width']} mm",
                      if (out[0]['options']['plate'] != null)
                        "${t('多子图', 'Panels')}　${out[0]['options']['plate']['panels'].length}${en ? '' : ' 张'}",
                      reportKind(out[1]['options']['kind'], en),
                      "${t('导出', 'Export')}　${out[2]['options']['formats'].join(' / ')}"
                    ]) ...[
                      const Icon(Icons.arrow_forward, size: 16),
                      ActionChip(
                          label: Text(value),
                          onPressed: () => configureOutput())
                    ],
                    IconButton(
                        tooltip: t('移除输出节点','Remove output nodes'),
                        onPressed: () => change(() => output = null),
                        icon: const Icon(Icons.link_off))
                  ],
                  OutlinedButton.icon(
                      key: const ValueKey('exchange-report-template'),
                      onPressed: busy ? null : exchangeOutput,
                      icon: const Icon(Icons.swap_horiz_outlined),
                      label: Text(t('交换报告模板','Exchange report template'))),
                  if (grouped)
                    Text(t('请保存模板后从“多样品工作流”执行统计、预览和导出。','Save the template, then use multi-sample mode for statistics, preview and export.'))
                  else if (finished && !dirty)
                    FilledButton.tonalIcon(
                        onPressed: () => showDialog<void>(
                            context: context,
                            barrierDismissible: false,
                            builder: (_) =>
                                ReportDialog(run!, widget.api, single: true, english: en)),
                        icon: const Icon(Icons.description_outlined),
                        label: Text(t('预览与导出报告','Preview and export report')))
                ])));
  }

  Widget box(String op) {
    final palette = Theme.of(context).colorScheme;
    final has = nodes.containsKey(op) || op == 'source';
    final parent = nodes[op]?['from'];
    final ready = op == 'source' || (done[op] != null && !stale.contains(op));
    final active = selected == op;
    final failed=run?['state']?['error']?['op']==op;
    Widget tile = Material(
        color: active ? palette.primaryContainer : palette.surface,
        shape: RoundedRectangleBorder(
            side: BorderSide(
                color: failed?palette.error:active ? palette.primary : palette.outlineVariant),
            borderRadius: BorderRadius.circular(12)),
        child: InkWell(
            onTap: () {
              if (!has) {
                if (op == bandOp) {
                  link('absorption', op);
                } else if(op=='paper_table'){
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
                      failed?Icons.error_outline:ready
                          ? Icons.check_circle_outline
                          : has
                              ? Icons.account_tree_outlined
                              : Icons.add_circle_outline,
                      color: failed?palette.error:palette.primary),
                  Text(name(op),maxLines:2,overflow:TextOverflow.ellipsis,textAlign:TextAlign.center,
                      style: Theme.of(context).textTheme.titleSmall),
                  Text(
                      !has
                          ? t('点击添加','Click to add')
                          : parent == null
                              ? t('只读','Read only')
                              : done[op] != null && !ready
                                  ? t('待重算','Recalculate')
                                  : '← ${name(parent)}',
                      maxLines:1,overflow:TextOverflow.ellipsis,
                      style: Theme.of(context).textTheme.bodySmall)
                ]))));
    if (canvas || (has && op != 'source')) {
      tile = Draggable<String>(
          data: op,
          maxSimultaneousDrags: 1,
          dragAnchorStrategy: (item, ctx, point) {
            _cardOrigin = point;
            return canvas ? Offset.zero : childDragAnchorStrategy(item,ctx,point);
          },
          onDragStarted: () {
            _recipeFocus.requestFocus();
            _cardGuard.begin(context, () => _dragging = null);
            _dragging = op;
            _arranging = HardwareKeyboard.instance.isShiftPressed;
            _dragRecipe = jsonEncode([asset['id'], viewId, spec]);
          },
          onDragEnd: (_) {
            if (_dragging == op) _cardGuard.end();
          },
          feedback: Material(
              color: palette.primary,
              borderRadius: BorderRadius.circular(12),
              child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Text(name(op),
                      style: TextStyle(color: palette.onPrimary)))),
          child: tile);
    }
    bool isOrder(String id) => (_arranging || (!canvas && !workflowEdge(id,op))) &&
        has && op != 'quality' && op != 'source' && id != 'quality' &&
        id != op && nodes.containsKey(id);
    return DragTarget<String>(
        onWillAcceptWithDetails: (d) => isOrder(d.data) ||
            (!_arranging && nodes.containsKey(d.data) && workflowEdge(d.data, op)),
        onAcceptWithDetails: (d) {
          if (_originFor(d.data) == null) return;
          if (isOrder(d.data)) {
            _reorderNode(d.data, op);
          } else if (!_arranging) {
            link(d.data, op);
          }
        },
        builder: (_, candidates, rejected) => Container(
            width: 122,
            padding: const EdgeInsets.all(3),
            color: candidates.isEmpty ? null : palette.primary,
            child: has && op != 'source' && op != 'quality'
                ? Tooltip(message: t('执行序号 ${ops.where(nodes.containsKey).toList().indexOf(op)+2} · 按住 Shift 拖动可调整顺序',
                    'Step ${ops.where(nodes.containsKey).toList().indexOf(op)+2} · Shift-drag to reorder'),
                    child: tile)
                : tile));
  }

  Widget panel() {
    final selectedMethod=workflowMethod(selected);
    final dependencies=nodes.entries.where((e)=>e.value['from']==selected);
    final parents=nodes.keys.where((p)=>workflowEdge(p,selected)).toList();
    final n = nodes[selected],
        result = done[selected],
        opts = n?['options'] ?? {};
    final state = run?['state'];
    return Column(key:inspectorKey,crossAxisAlignment: CrossAxisAlignment.start, children: [
      if (state?['error'] != null)
        Text('${name(state['error']['op'])} · ${state['error']['message']}',
            style: TextStyle(color: Theme.of(context).colorScheme.error)),
      if (review)
        for (final w in done['quality']['warnings']) Text(t('请复核 · $w','Review · $w')),
      if (researchReview != null && !dirty)
        Text(name(researchReview!['node_id'])+t(' · 待核对当前样品的实验条件与数据列',' · Review the conditions and columns for this sample')),
      if (trendReview != null && !dirty) PendingTrend(pending: trendReview!),
      if (colorReview != null && !dirty)
        Text(t('色度计算已暂停。请复核当前样品的透过率、参比、发光和光程条件。','Review transmission, reference, emission and path length before continuing.')),
      if (peakReview != null && !dirty)
        Text(t('峰表 v${peakReview!["version"]} 已就绪。复核并勾选后再拟合，已保存的峰表不会改写。',
          'Peak table v${peakReview!["version"]} is ready. Select peaks before fitting. The archived table stays unchanged.')),
      if (selectedMethod == 'fit' && workflowMethod(n?['from']??'') == 'peaks')
        Text(t('峰型拟合将使用上游峰表。每份样品在拟合前单独复核，预处理沿用寻峰所用的版本。','Review the upstream peaks separately for each sample before fitting. The same preprocessing is used.')),
      Text(name(selected), style: Theme.of(context).textTheme.titleMedium),
      if(n!=null)...[
        Text(t('输入 · ','Input · ')+name(n['from'])+' · ${asset['name']}'),
        nodeDetails(n),
      ],
      if (selected == 'source')
        SelectableText(
            '${asset['name']} · ${asset['kind']}\nSHA-256 ${asset['sha256']}'),
      if (n != null)
        Wrap(crossAxisAlignment: WrapCrossAlignment.center, children: [
          if (_fields.containsKey(selectedMethod)||researchTemplates.contains(selectedMethod))
            TextButton.icon(
                onPressed: () => edit(selected),
                icon: const Icon(Icons.tune),
                label: Text(t('节点参数','Node settings'))),
          if (selected != 'quality')
            TextButton.icon(key:const ValueKey('workflow-duplicate'),
                onPressed:nodes.length>=64?null:duplicateSelected,
                icon:const Icon(Icons.copy_all_outlined),
                label:Text(t('复制节点','Duplicate node'))),
          if (parents.length>1||selectedMethod=='peaks'||selectedMethod=='fit')
            for (final p in parents)
                ChoiceChip(
                    label: Text(t('接在${name(p)}后','After ${name(p)}')),
                    selected: n['from'] == p,
                    onSelected: (_) => link(p, selected)),
          if(selected!='quality'&&dependencies.isNotEmpty)
            Text(t('下游节点请先改接或移除','Reconnect or remove downstream nodes first.')),
          if (selected != 'quality' && dependencies.isEmpty)
            TextButton(
                onPressed: () => change(() {
                      nodes.remove(selected);
                      positions.remove(selected);
                      if (output?[0]['from'] == selected) {
                        output = null;
                      } else {
                        final Map? style = reportBranch?[0]['options'];
                        final List? panels = style?['plate']?['panels'];
                        if (panels != null && panels.any((p) => p['op'] == selected)) {
                          style!.remove('plate');
                          ScaffoldMessenger.of(context).showSnackBar(
                              SnackBar(content: Text(t('多子图引用了已移除的节点，请重新配置拼版。','A referenced node was removed. Review the figure layout.'))));
                        }
                      }
                      selected = 'quality';
                    }),
                child: Text(t('移除节点','Remove node')))
        ]),
      if (unitMissing case final String id)
        TextButton.icon(onPressed: () => edit(id), icon: const Icon(Icons.warning_amber),
            label: Text(t('请先指定吸光度换算的输入单位','Specify the input unit for absorbance'))),
      if (colorMissing case final String id)
        TextButton.icon(onPressed: () => edit(id),
            icon: const Icon(Icons.warning_amber),
            label: Text(t('请先设置色度节点的四项参数','Configure all four color settings'))),
      if (nodes.values.any((n)=>n['op']==seriesTrendOp))
        Text(t('序列趋势直接连接质检，按原始帧序计算。全局通道只用于质检和其他节点，每份样品在保存趋势前暂停复核。','Series trends follow quality review in the original frame order. Confirm each sample before saving.')),
      if (trendMissing case final String id)
        TextButton.icon(onPressed: () => edit(id),
            icon: const Icon(Icons.warning_amber),
            label: Text(t('请先指定序列帧范围、趋势横轴和特征窗','Specify frame range, trend axis and feature windows'))),
      if (selectedMethod == seriesTrendOp && n != null && trendTemplateReady(opts))
        Text(trendConditions(opts))
      else if (selectedMethod == workflowColorOp && n != null && colorTemplateReady(opts))
        Text(colorConditions(opts))
      else if (!en && selectedMethod != seriesTrendOp && !researchTemplates.contains(selectedMethod) && opts.isNotEmpty)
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
              label: Text(t('打开结果与出版工具','Open result and publication tools')))
      ]
    ]);
  }

  @override
  Widget build(BuildContext context) {
    if (assets.isEmpty) {
      return PopScope(
          canPop: !busy,
          child: AlertDialog(
              title: Text(t('科研工作流','Research workflow')),
              content: SizedBox(width: 480, child: SingleChildScrollView(
                  child: Column(mainAxisSize: MainAxisSize.min,
                      crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text(widget.importFiles == null
                        ? t('请先导入光谱、XRD、晶体结构或宝石观察，或在数据表编辑器中保存派生版本。','Import a spectrum, XRD, structure or observation, or save a derived version in the sheet editor.')
                        : t('从光谱、粉末 XRD 或 CIF 开始。导入后会自动选中首个成功归档的原件，再由你确认通道和执行质检。','Start with spectra, powder XRD or CIF. Verify the channel and run QC on the first imported source.')),
                    if (busy) const LinearProgressIndicator(),
                    if (importNotice != null) importSummary(),
                    if (error != null) SelectableText(error!,
                        style: TextStyle(color: Theme.of(context).colorScheme.error))
                  ]))),
              actions: [
                TextButton(
                    onPressed: busy ? null : () => Navigator.pop(context),
                    child: Text(t('关闭','Close'))),
                if (widget.importFiles != null) importButton()
              ]));
    }
    return PopScope<String>(
        canPop: !busy && !_pending,
        onPopInvokedWithResult: (didPop, result) {
          if (!didPop && !busy) _close(result);
        },
        child: EditHistoryKeys(
          focusNode: _recipeFocus,
          onHistory: (back) {
            if (!busy && !_cardGuard.active) rewind(back);
          },
          child: AlertDialog(
            title: studioToolbar(),
            insetPadding:const EdgeInsets.symmetric(horizontal:16,vertical:14),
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
                                              onChanged: run == null&&basis==null
                                                  ? (i) => change(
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
                                        child: Padding(
                                            padding: const EdgeInsets.all(10),
                                            child: Text(t('加载模板 ▾','Load template ▾')))),
                                    PopupMenuButton<String>(
                                        enabled: runs.isNotEmpty,
                                        onSelected: (id) =>
                                            work(() => restore(id)),
                                        itemBuilder: (_) => [
                                              for (final r in runs)
                                                PopupMenuItem(
                                                    value: r['id'],
                                                    child: Text(
                                                        '${r['title']} v${r['version']} · ${assets.where((a) => a['id'] == r['asset']).firstOrNull?['name']??r['asset']} · ${r['updated']}'))
                                            ],
                                        child: Padding(
                                            padding: const EdgeInsets.all(10),
                                            child: Text(t('恢复任务 ▾','Resume run ▾')))),
                                    TextButton(
                                        onPressed: () => work(() async {
                                          if (await _guard() && mounted) reset();
                                        }),
                                        child: Text(t('新建','New')))
                                  ]),
                              sourceLine(),
                              if (importNotice != null) importSummary(),
                              if (draft?.warning != null)
                                Text(draft!.warning!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
                              if (draft?.editing == true)
                                Text(t('正在编辑本机草稿。请保存为模板后再执行，历史任务不会自动继续。','Editing a local draft. Save it as a template to run it. Previous runs stay paused.'))
                              else if (draft?.saved != null)
                                Wrap(crossAxisAlignment: WrapCrossAlignment.center, children: [
                                  Text(t('本机草稿 · ','Local draft · ')+(draft!.saved!["title"].toString().isEmpty ? t('未命名工作流','Untitled') : draft!.saved!["title"] as String)),
                                  TextButton(onPressed: () => work(_restoreDraft), child: Text(t('恢复草稿','Restore draft'))),
                                  TextButton(onPressed: () => work(_discardSaved), child: Text(t('放弃草稿','Discard draft'))),
                                ]),
                              if (_batchRequested)
                                Wrap(crossAxisAlignment: WrapCrossAlignment.center, children: [
                                  Text(t('核对原件和通道，填写模板名称并配置节点，或加载已有模板。','Verify the source and channel, name and configure a template, or load one.')),
                                  FilledButton(
                                    onPressed: !templateNeedsInput && !cancelled &&
                                        title.text.trim().isNotEmpty && nodes.length > 1
                                        ? _returnToGroups : null,
                                    child: Text(dirty ? t('保存模板并返回多样品工作流','Save and return to multi-sample') : t('返回多样品工作流','Return to multi-sample'))),
                                  TextButton(onPressed: () => setState(() => _batchRequested = false),
                                    child: Text(t('暂不批量','Stay here'))),
                                ]),
                              if (imported.contains(asset['id']) && run == null)
                                Text(t('已选中 · ${asset['name']}。请核对原件和通道，填写模板名称后先执行质检，或加载已有模板并单步执行。',
          'Selected · ${asset['name']}. Verify the source and channel, name the template and run QC or load an existing template.')),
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
                                                labelText: t('模板名称','Template name'),
                                                suffixText: flow == null
                                                    ? null
                                                    : 'v${flow!['version']}'))),
                                    if (imported.contains(asset['id']) && flow == null && run == null)
                                      FilledButton.tonalIcon(
                                          onPressed: !templateNeedsInput && title.text.trim().isNotEmpty && nodes.length > 1
                                              ? () => work(checkSource) : null,
                                          icon: const Icon(Icons.fact_check_outlined),
                                          label: Text(t('保存模板并质检','Save template and run QC'))),
                                    OutlinedButton(
                                        onPressed: !templateNeedsInput && dirty && !cancelled &&
                                                title.text.trim().isNotEmpty &&
                                                nodes.length > 1
                                            ? () => work(save)
                                            : null,
                                        child: Text(
                                            run == null ? t('保存模板','Save template') : t('保存并更新任务','Save and revise run'))),
                                    TextButton(
                                        onPressed: templateNeedsInput ? null : () =>
                                            work(() => transfer(true)),
                                        child: Text(t('复制 JSON','Copy JSON'))),
                                    TextButton(
                                        onPressed: () =>
                                            work(() => transfer(false)),
                                        child: Text(t('粘贴导入','Paste JSON'))),
                                    OutlinedButton.icon(
                                        icon: const Icon(
                                            Icons.library_books_outlined),
                                        onPressed: _groups,
                                        label: Text(t('多样品工作流','Multi-sample')))
                                  ]),
                              const SizedBox(height: 14),
                              if (canStartTrend)
                                OutlinedButton.icon(
                                  onPressed: startTrend,
                                  icon: const Icon(Icons.show_chart),
                                  label: Text(t('改用序列特征窗趋势流程','Switch to series trends'))),
                              if (canStartBands && ops.contains(workflowColorOp))
                                OutlinedButton.icon(
                                  onPressed: startColor,
                                  icon: const Icon(Icons.palette_outlined),
                                  label: Text(t('改用透射色度流程','Switch to transmission color'))),
                              if (canStartBands)
                                OutlinedButton.icon(
                                  onPressed: startBands,
                                  icon: const Icon(Icons.area_chart_outlined),
                                  label: Text(t('改用吸光度与吸收带流程','Switch to absorbance and bands'))),
                              Text(asset['kind']=='table'
                                  ? (asset['metadata']?['sheet']==null)
                                    ? t('选择科研方法，指定原表数据列并预览。三线表和网格图需先保存派生表。','Choose a method, map columns and preview. Paper tables and grids require a saved sheet.')
                                    : t('派生表按已保存的列角色与单位分析。点击论文三线表会自动连接派生三线表。切换数据版本须新建任务。','Saved roles and units are used. Paper tables connect to derived tables. Changing data versions requires a new task.')
                                  : t('实验性功能。点击卡片添加节点，或将已添加的上游节点拖到可连接的目标节点上。卡片下方标明上游来源。','Experimental. Click a card to add a node, or drag an existing node onto a compatible target.')),
                              Wrap(spacing: 8, crossAxisAlignment: WrapCrossAlignment.center,
                                  children: [
                                    TextButton.icon(
                                        onPressed: () => setState(() => canvas = !canvas),
                                        icon: Icon(canvas ? Icons.view_agenda_outlined : Icons.hub_outlined),
                                        label: Text(canvas ? t('紧凑排列','Compact view') : t('自由画布','Free canvas'))),
                                    if (canvas) ...[
                                      TextButton.icon(
                                          onPressed: () => change(() {
                                            positions.clear();
                                            viewId++;
                                          }),
                                          icon: const Icon(Icons.auto_awesome_mosaic_outlined),
                                          label: Text(t('自动排列','Auto arrange'))),
                                      Text(t('拖到空白处移动，拖到目标节点连线。滚轮缩放，拖空白处平移。','Drop on blank space to move or on a node to connect. Scroll to zoom, drag the background to pan.')),
                                    ]
                                  ]),
                              if (canvas)
                                WorkflowCanvas(
                                    key: ValueKey(viewId),
                                    operations: cards,
                                    parents: {for (final n in nodes.entries) n.key: n.value['from']},
                                    positions: positions, extended:numbered,
                                    names: {for(final id in cards) id:name(id)},
                                    english:en,stale:flow==null?const <String>{}:stale,
                                    failed:run?['state']?['error']?['op'],
                                    dragStart: _originFor,
                                    onMove: (op, xy) {
                                      _recipeFocus.requestFocus();
                                      change(() => positions[op] = xy);
                                    },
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
              if (busy && !_confirming && !reviewingSample&&!checking) const LinearProgressIndicator(),
              if (error != null)
                Text(error!,
                    style:
                        TextStyle(color: Theme.of(context).colorScheme.error)),
              if (run != null)
                Text(
                    t('${done.length}/${nodes.length} 步${cancelled ? ' · 已取消，已存结果保留' : paused ? ' · 已暂停' : ''}',
                    '${done.length}/${nodes.length} steps${cancelled?' · Cancelled, results kept':paused?' · Paused':''}')),
              TextButton(
                  onPressed: busy ? null : () => _close(),
                  child: Text(t('关闭','Close'))),
              if (playing)
                OutlinedButton(
                    onPressed: stop
                        ? null
                        : () => setState(() => stop = cancelAtBoundary = true),
                    child: Text(t('当前步后取消','Cancel after step'))),
              if (playing)
                OutlinedButton(
                    onPressed: stop ? null : () => setState(() => stop = true),
                    child: Text(stop ? t('正在收尾','Finishing') : t('当前步后暂停','Pause after step'))),
              if (cancelled)
                FilledButton(
                    onPressed: busy ? null : () => work(() => advance('resume')),
                    child: Text(t('恢复已取消任务','Resume cancelled run'))),
              if (run != null && !cancelled && !finished && !playing && !dirty)
                TextButton(
                    onPressed: busy ? null : () => work(() => advance('cancel')),
                    child: Text(t('取消任务','Cancel run'))),
              if (run != null && !paused && !finished && !playing)
                TextButton(
                    onPressed: busy ? null : () => work(() => advance('pause')),
                    child: Text(t('暂停','Pause'))),
              if (!cancelled)
              OutlinedButton(
                  onPressed: busy || dirty || finished
                      ? null
                      : () => work(() => execute(false)),
                  child: Text(researchReview != null ? t('复核条件并单步','Review and step')
                      : trendReview != null ? t('预览序列并单步','Preview series and step')
                      : colorReview != null ? t('复核色度并单步','Review color and step')
                      : peakReview != null ? t('复核峰表并单步','Review peaks and step') : review
                      ? t('确认复核并单步','Confirm and step')
                      : run?['state']['error'] != null
                          ? t('重试失败步','Retry failed step')
                          : t('单步执行','Run next step'))),
              if (!cancelled)
              FilledButton(
                  onPressed: busy || dirty || finished
                      ? null
                      : () => work(() => execute(true)),
                  child: Text(finished
                      ? t('已完成','Completed')
                      : researchReview != null ? t('复核当前样品','Review sample')
                      : trendReview != null ? t('预览并复核序列趋势','Review series')
                      : colorReview != null ? t('复核样品色度','Review color')
                      : peakReview != null ? t('复核峰表并拟合','Review and fit') : review
                          ? t('确认复核并继续','Confirm and continue')
                          : run == null
                              ? t('运行全部','Run all')
                              : t('继续运行','Continue')))
            ])));
  }
}

class _Settings extends StatefulWidget {
  const _Settings(this.op, this.old, {this.reviewed = false,this.english=false,this.prepared=false});
  final bool english,prepared;
  final bool reviewed;
  final String op;
  final Map old;
  @override
  State<_Settings> createState() => _SettingsState();
}

class _SettingsState extends State<_Settings> {
  String t(String zh,String english)=>widget.english?english:zh;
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
        setState(() => error = t('请检查${_labels[k]}','Check ${_fieldTitle(k,true)}'));
        return;
      }
      options[k] = n;
    }
    if (widget.op == 'absorption' && options['unit'] == null) {
      setState(() => error = t('请选择原始纵轴单位。','Choose the source signal unit.'));
      return;
    }
    if(widget.op=='fit'){
      if(peaks.length>(options['max_peaks']??4)){
        setState(()=>error=t('初始峰超过峰数上限，默认最多 4 个。','Too many initial peaks. The default limit is four.'));return;
      }
      if(peaks.isNotEmpty && peaks.first['area_ratio']!=null){
        setState(()=>error=t('峰位最小的初始峰是面积基准，不能设置面积比。','The lowest initial peak is the area reference. Leave its ratio empty.'));return;
      }
      if(shared['share_width']==true && peaks.map((p)=>p['fwhm']).toSet().length>1){
        setState(()=>error=t('共享半高全宽时各初始峰宽度须一致。','Shared widths require equal initial FWHM.'));return;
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
          title: Text(t('${_names[widget.op]}参数','${_nodeTitle(widget.op,true)} options')),
          content: SizedBox(
              width: 360,
              child: SingleChildScrollView(
                  child: Column(children: [
                if (widget.op == 'absorption')
                  Text(t('直接使用原谱。透过率换算为 A = −log₁₀(T)，百分数先除以 100。请核对所有原件的纵轴单位。','Use raw spectra. A = −log₁₀(T). Divide percentages by 100 first. Check every source signal unit.'))
                else
                  Text(t('留空沿用该方法默认值。范围与间距使用原件横轴单位。','Leave blank for defaults. Ranges and spacing use source axis units.')),
                if (widget.reviewed) Text(t('初值来自寻峰结果。请在寻峰节点设置阈值与间距，运行时逐样品复核。','Set threshold and spacing in Peaks, then review seeds per sample.')),
                for (final k in _fields[widget.op]!)
                  if (!(widget.reviewed && (k=='distance' || k=='threshold')))
                  if (_choices.containsKey(k))
                    DropdownButtonFormField<String>(
                        initialValue: values[k] ?? '',
                        decoration: InputDecoration(labelText: _fieldTitle(k,widget.english)),
                        items: [
                          DropdownMenuItem(
                              value: '', child: Text(k == 'unit' ? t('请选择','Choose') : t('方法默认值','Method default'))),
                          for (final v in widget.op=='peaks'&&k=='baseline'?
                            (widget.prepared?const ['none']:const ['none','linear','asls','snip']):_choices[k]!)
                            DropdownMenuItem(
                                value: v, child: Text(_choiceTitle(v,widget.english)))
                        ],
                        onChanged: (v) => setState(() => values[k] = v!))
                  else
                    TextFormField(
                        initialValue: values[k],
                        decoration: InputDecoration(labelText: _fieldTitle(k,widget.english)),
                        onChanged: (v) => values[k] = v),
                if(widget.op=='fit') ...[
                  if(values['background']=='exponential')
                    Text(t('背景 A exp[−k(x−x₀)]，x₀ 为区间内最小采样坐标，沿横轴递增方向衰减，无常数项。','Background A exp[−k(x−x₀)] decays from the smallest selected coordinate with no offset.')),
                  for(final k in shared.keys)
                    CheckboxListTile(contentPadding:EdgeInsets.zero,title:Text(_fieldTitle(k,widget.english)),value:shared[k],
                      onChanged:(v)=>setState(()=>shared[k]=v!)),
                  if (!widget.reviewed) WorkflowPeaks(initial:peaks,changed:(v)=>peaks=v)
                ],
                if(widget.op=='paper_table') Text(t('沿用数据表时按各列单独设置取位。误差有效数字只用于统一括号或 ± 模式。','Sheet mode uses column precision. Significant digits apply to bracket and ± modes.')),
                if(widget.op=='preprocess')Text(t('导数支路仅供对照。寻峰和拟合需接在未求导的预处理或质量检查之后。','Derivatives are for review only. Connect peaks and fitting to quality or non-derivative preprocessing.')),
                if (error != null) Text(error!,style:TextStyle(color:Theme.of(context).colorScheme.error))
              ]))),
          actions: [
            TextButton(
                onPressed: () => Navigator.pop(context),
                child: Text(t('取消','Cancel'))),
            FilledButton(onPressed: apply, child: Text(t('应用参数','Apply settings')))
          ]);
}
