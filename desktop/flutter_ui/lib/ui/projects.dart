import 'dart:async';
import 'dart:math' as math;
import 'dart:convert';
import 'tool_windows.dart';
import 'tool_session.dart';
import 'package:flutter/material.dart';
import 'lesson_coach.dart';
import 'research_start.dart';
import 'research_labels.dart';
import 'research_dialog.dart';
import 'gsas_refine.dart';
import '../api.dart';
import 'curve_import.dart';
import 'instrument_text.dart';
import 'opus_import.dart';
import 'jcamp_import.dart';
import 'spc_import.dart';
import 'xlsx_import.dart';
import 'instrument_inbox.dart';
import 'instrument_profiles.dart';
import 'instrument_method.dart';
import 'beam_correction.dart';
import 'series_trend.dart';
import 'vendor_comparison.dart';
import 'large_spectrum.dart';
import 'spectrum_task.dart';
import 'peak_review.dart';
import 'fit_dialog.dart';
import 'fit_parameters.dart';
import 'joint_fit.dart';
import 'quantitation.dart';
import 'pls.dart';
import 'spectral_stats.dart';
import 'spectral_options.dart';
import 'publication.dart';
import 'studio_report.dart';
import 'publication_rules.dart';
import 'project_status.dart';
import 'paper_table.dart';
import 'preprocessing.dart';
import 'preprocessing_compare.dart';
import 'figure_panels.dart';
import 'grid_plot.dart';
import 'output_history.dart';
import 'result_diff.dart';
import 'sample_browser.dart';
import 'scientific_labels.dart';
import 'result_properties.dart';
import 'documents.dart';
import 'document_panels.dart';
import 'sheet_editor.dart';
import 'sheet_revisions.dart';
import 'gem_dialog.dart';
import 'microscopy.dart';
import 'absorption_bands.dart';
import 'colorimetry.dart';
import 'gem_library.dart';
import 'gem_report.dart';
import 'comparison.dart';
import 'site_differences.dart';
import 'batch_dialog.dart';
import 'workflows.dart';
import 'research_assistant.dart';
import 'extensions.dart';
import 'project_protection.dart';
import 'reference_dialog.dart';
import 'peak_library.dart';
import 'lattice.dart';
import 'cell_refinement.dart';
import 'line_width.dart';
import 'gsas_exchange.dart';
import 'crystal_section.dart';
import 'crystal_sync.dart';
import 'cif_index.dart';
import 'xrd_difference_dialog.dart';
import 'xrd_phases.dart';
import 'command_registry.dart';
import 'command_icons.dart';
import 'studio_hub.dart';
import 'studio_controls.dart';
import 'studio_sources.dart';
import 'studio_frame.dart';
import 'spectrum_document.dart';
import 'spectrum_sessions.dart';
import 'studio_intake.dart';
import 'diffraction_review.dart';
import 'calibration_review.dart';
import 'micro_studio_session.dart';
import 'crystal_studio_session.dart';
import 'crystal_studio_view.dart';
import 'spectrum_inspector.dart';
import 'spectrum_view.dart';
import 'spectrum_canvas.dart';
import 'studio_tasks.dart';

part 'sample_workspace.dart';
part 'sample_commands.dart';
part 'studio_example.dart';
part 'studio_crystal.dart';
part 'studio_micro.dart';
part 'studio_diffraction.dart';

const _kinds = {
  'uvvis': 'UV–Vis–NIR · nm',
  'raman': '拉曼 · cm⁻¹',
  'ir': '红外 · cm⁻¹',
  'xrd': '粉末 XRD · 2θ (°)',
  'structure': '晶体结构 · CIF',
  'gsas_cif': 'GSAS-II 精修交换 CIF',
  'table': '普通表格',
};
String _opusBlockHint(bool english) => english
    ? 'For Bruker OPUS (.0–.999999 or .opus), choose IR, Raman or UV–Vis–NIR, then select a compatible block.'
    : 'Bruker OPUS（.0 至 .999999 或 .opus）请按实际光谱类型选择红外、拉曼或 UV–Vis–NIR，再选择匹配的数据块。';

String _opusBatchHint(bool english) => english
    ? 'For OPUS series and SPC, choose up to 32 spectra on the same grid per batch.'
    : 'OPUS 序列和 SPC 可分批选择，每批最多 32 条同网格子谱。';

String _opusHint(bool english) =>
    [_opusBlockHint(english), _opusBatchHint(english)].join(english ? ' ' : '');

String _gsasCifHint(bool english) => english
    ? 'Archive a GSAS-II refinement CIF for review with the measured XRD profile. For structure analysis choose Crystal structure.'
    : '导入 GSAS-II 精修交换 CIF 后，请从实测 XRD 打开精修复核。常规结构分析请选「晶体结构 · CIF」。';

bool _openInWorkspace(Map asset) =>
    !const {'gem', 'gsas_cif'}.contains(asset['kind']) &&
    !(asset['kind'] == 'table' && asset['metadata']?['xlsx'] != null);

const _gsasReadLimits = '不套用分隔文本列映射，不支持厂商二进制 RAW。辐射类型和波长请以仪器配置为准。';
const _gsasImportHint =
    'GSAS .raw / .gsa / .gsas 仅支持单 BANK、恒波长、等步长的 CONST STD 定宽整数计数。$_gsasReadLimits';

Widget _importKindOption(
    BuildContext context, MapEntry<String, String> item, bool english) {
  final theme = Theme.of(context);
  final kind = item.key;
  final label = english ? kindLabel(kind, true) : item.value;
  final hint = switch (kind) {
    'xrd' => english
        ? 'GSAS requires one BANK with constant wavelength and step (CONST STD).'
        : 'GSAS 仅支持单 BANK、恒波长、等步长的 CONST STD 格式。',
    'gsas_cif' => english
        ? 'Review the refinement with measured XRD data.'
        : '配合实测 XRD 数据复核精修结果。',
    _ => null,
  };
  return SimpleDialogOption(
      key: ValueKey('import-kind-$kind'),
      padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 10),
      onPressed: () => Navigator.pop(context, kind),
      child: Row(children: [
        Icon(sourceIcon(kind), size: 20, color: theme.colorScheme.primary),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(label, style: theme.textTheme.titleSmall),
              if (hint != null) Text(hint, style: theme.textTheme.bodySmall),
            ],
          ),
        ),
        const SizedBox(width: 8),
        Icon(Icons.chevron_right,
            size: 18, color: theme.colorScheme.onSurfaceVariant)
      ]));
}

Widget _importFormatHints(bool english, bool workflow) {
  final details = [
    _opusBlockHint(english),
    jcampHint(english),
    english
        ? 'GSAS .raw / .gsa / .gsas requires fixed-width integer counts in CONST STD format. Delimited column mappings do not apply. Binary vendor RAW files are unsupported. Check the radiation type and wavelength against the instrument settings.'
        : 'GSAS .raw / .gsa / .gsas 仅支持 CONST STD 定宽整数计数。$_gsasReadLimits',
    xlsxHint(english),
    if (!workflow) _gsasCifHint(english),
    if (workflow)
      english
          ? 'Research calculations accept original tables. Save a derived version for plots that use assigned column roles.'
          : '科研分析可使用原表。按列角色绘图时，先在表格中保存派生版本。'
  ];
  return ExpansionTile(
      key: const Key('import-format-limits'),
      tilePadding: const EdgeInsets.symmetric(horizontal: 20),
      childrenPadding: const EdgeInsets.fromLTRB(20, 0, 20, 4),
      expandedCrossAxisAlignment: CrossAxisAlignment.start,
      title: Text(english ? 'Formats and limits' : '格式与限制'),
      subtitle: Text(_opusBatchHint(english)),
      children: [
        for (final note in details)
          Padding(padding: const EdgeInsets.only(bottom: 8), child: Text(note))
      ]);
}

Widget _importKindDialog(BuildContext context, String sample,
    {required bool english, bool workflow = false}) {
  final title = '${english ? "Import into" : "导入到"} · $sample';
  return SimpleDialog(
      insetPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
      title: Tooltip(
          message: title,
          child: Text(title, maxLines: 2, overflow: TextOverflow.ellipsis)),
      children: [
        SizedBox(
            width: 540,
            child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Padding(
                    padding: const EdgeInsets.fromLTRB(16, 0, 16, 6),
                    child: FilledButton.icon(
                      key: const Key('import-kind-auto'),
                      onPressed: () => Navigator.pop(context, 'auto'),
                      icon: const Icon(Icons.auto_awesome_outlined,size:18),
                      label: Text(english ? 'Detect file type and preview' : '自动识别并预览'),
                    )),
                  Padding(
                      padding: const EdgeInsets.fromLTRB(20, 2, 20, 0),
                      child: Text(english
                          ? 'Or choose a technique and axis unit'
                          : '也可手动选择测量技术和横轴单位')),
                  for (final item in _kinds.entries)
                    if (!workflow || item.key != 'gsas_cif')
                      _importKindOption(context, item, english),
                  const Divider(height: 1),
                  _importFormatHints(english, workflow),
                  Align(
                      alignment: Alignment.centerRight,
                      child: TextButton(
                          onPressed: () => Navigator.pop(context),
                          child: Text(english ? 'Cancel' : '取消')))
                ]))
      ]);
}

const _methods = {
  ...researchLabels,
  'gsas_refine': 'GSAS-II 多相精修',
  'crystal_view':'晶胞视角',
  'spectrum_window':'原谱区间统计',
  'extension':'扩展分析',
  'lattice':'晶胞几何',
  'section':'晶面切片与测量',
  'peak_match':'特征峰对照',
  'sheet_plot': '数据表联动图',
  'sheet_grid': '网格制图',
  'paper_table': '论文三线表',
  'sheet_table': '派生三线表',
  'contrast': '样品对照与统计',
  'gem': '宝石观察记录',
  'absorption': '吸光度换算',
  'cell': '晶胞参数表',
  'sites': '分数坐标与占位率表',
  'peaks': '找峰',
  'baselines': '基线比较',
  'preprocess': '光谱预处理',
  'fit': '分峰拟合',
  'joint_fit': '联合拟合',
  'instrument_method': '仪器方法记录',
  beamCorrectionOp: '样品与参考校正',
  seriesTrendOp: '序列特征窗趋势',
  vendorComparisonOp: '厂商结果对照',
  quantitationOp: '光谱定量',
  plsOp: 'PLS1 多变量定量',
  'spectral_map':'光谱面扫描',
  'spectral_stats':'光谱统计',
  'simulate': 'XRD 模拟',
  'compare': 'XRD 比对',
  'difference': 'XRD 差值图',
  colorOp:'CIE 透射色度',
  gemReportOp:'宝石联合对照',
  bandOp:'吸收带与特征窗口',
  microOp:'显微照片测量',
  gsasProfile:'GSAS-II 精修谱复核',
  widthStandard:'仪器展宽校准',
  widthSample:'晶粒尺寸与微应变',
  'cell_refine':'晶胞参数精修',
  'multiphase':'XRD 多相对照',
};

Future<void> showResearchTerms(BuildContext context) async {
  const sections = {
    '归一化 · 怎样比较谱形':
        '峰表用处理后强度除以全谱处理强度的最大绝对值。样品对照则按每条入选谱分别缩放。例如两条谱的最大强度分别为 100 和 500，归一化后都可达到 1。比较绝对强度时请回到原始列，核对单位、激光功率和积分时间。',
    '峰面积 · 为什么峰高相同，面积不同':
        '分峰表的面积来自拟合峰型的积分，取决于峰高、半高全宽和峰型。拉曼横轴用 cm⁻¹ 时，面积单位为强度单位乘以 cm⁻¹。比较前请核对背景模型和拟合区间。定量还需要适用的标定关系。',
    '拟合误差 · 怎样读 σ 和残差':
        '残差为实测值减拟合值。连续同向的偏差可能提示背景或峰型不合适。参数旁的 σ 为局部线性近似下的标准误差。空值表示缺少可靠估计，不能按零处理。请同时检查收敛状态和重叠峰。',
    '匹配分数 · 怎样复核候选':
        '匹配分数用于排列候选，不能解读为鉴定、产地或处理概率。RRUFF 峰位证据按命中峰数优先、总绝对偏差其次排序。复核激光波长、容差、谱段及未解释峰，避免只依据首条结果判断。',
    '离线使用 · 缺少参考库时':
        '本地 CSV 的找峰、拟合和出版导出可独立使用。RRUFF 在线检索无需预装整库。断网时可查已保存原件和已索引的数据包。缺库或断网时不能据此排除矿物候选。',
  };
  await showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
              title: const Text('科研术语卡'),
              content: SizedBox(
                  width: 620,
                  child: SingleChildScrollView(
                      child: SelectionArea(
                          child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                        for (final item in sections.entries) ...[
                          Text(item.key,
                              style: Theme.of(ctx).textTheme.titleSmall),
                          const SizedBox(height: 4),
                          Text(item.value),
                          const SizedBox(height: 16),
                        ]
                      ])))),
              actions: [
                TextButton(
                    onPressed: () => Navigator.pop(ctx),
                    child: const Text('返回'))
              ]));
}

const tutorialTitles = {
  'raman': '拉曼出峰表',
  'xrd': 'CIF 与实测 XRD 比对',
  'gem': '宝石观察记录',
};

const _guideNotes = {
  'raman': [
    '合成拉曼谱 · 激光 532 nm。核对原件、测点和位移单位。',
    '线性扣底后，点选峰表或谱线核对 464 和 608 cm⁻¹ 附近的双峰。'
  ],
  'xrd': [
    '教学用 CIF 与合成偏移谱。此处用模拟谱代替实测 XRD，横轴人为增加 0.08°。',
    '查看匹配反射和 2θ 偏差。区分原始偏移与校正后的残差。'
  ],
  'gem': [
    '查看同一测点的三次模拟观察记录。相对密度为 2.65、2.64、2.66。',
    '核对有效读数 3、均值 2.65 和样本标准差 0.01。教学数据不用于鉴定。'
  ],
};

class ProjectsDialog extends StatefulWidget {
  const ProjectsDialog(
      {super.key, required this.api, this.windows, this.studio, this.onStudioChange,this.onKind, this.onOpenTool, this.onLearn, this.english=false, this.workspace, this.tutorialKind, this.practice, this.recent});
  // Embedded on the main route. Only course and recovery flows push a dialog.
  final ToolWindows? windows;
  final StudioHub? studio;
  final VoidCallback? onStudioChange;
  final ValueChanged<String?>? onKind;
  final Future<void> Function(Map<String, dynamic>)? onOpenTool;
  final VoidCallback? onLearn;
  final bool english;
  final Map? recent;
  final Map? practice;
  final String? tutorialKind;
  final Map<String, dynamic>? workspace;
  final Api api;
  @override
  State<ProjectsDialog> createState() => ProjectsState();
}

class ProjectsState extends State<ProjectsDialog> {
  // Only the inactive workbench underneath a modal crystal view can be
  // cached. The moving crystal itself always paints full, current geometry.
  final _orbitBackdrop = SnapshotController();
  final _frame=GlobalKey<StudioFrameState>();
  final _sheetDock=SheetDock();
  late final _crystalSessions=CrystalStudioSessions(api,()=>widget.windows?.root);
  late final _microSessions=MicroStudioSessions(api,()=>widget.windows?.root);
  late final _sessions=SpectrumSessions(api,()=>widget.windows?.root,_afterFreeze);
  Object? _lastSignal;
  void _studioChanged(VoidCallback change){if(mounted)setState(change);}
  bool get working => _busy || widget.studio!=null && (_sessions.working || _microSessions.working || _crystalSessions.working);
  bool matches(Map? origin,String? path)=>path!=null&&origin?['active']==path&&
      origin?['originProject']==id&&origin?['originAsset']==_assetId&&_assetId!=null&&
      origin?['originHash']==_source(_assetId)?['sha256'];
  String? _announcedKind;
  bool get _independent => widget.windows != null && !_inLesson && (widget.studio!=null || !_guiding);
  Map<String,dynamic>? _source(Object? key) =>
      (_project?['assets'] as List? ?? []).cast<Map<String,dynamic>>()
          .where((item) => item['id']==key).firstOrNull;

  Future<void> _launch(String tool,Map asset,{Map? parent,Map<String,dynamic> extra=const {}}) async {
    final project=id!;
    final key=ToolWindowKey(tool,project,asset['id'],jsonEncode([
      asset['sha256'],parent?['id'],parent?['params']?['provenance']?['output_sha256'],
      extra['locked'],extra['recipe']?['method_result']]));
    final title=[toolNames[tool]!,_project!['name'],asset['name'],shortId(asset['id']),
      if(parent!=null)_t('来源 ','Source ')+shortId(parent['id'])].join(' · ');
    final startingResult=_result?['id'];
    await widget.windows!.launch(api,key,title,{
      'asset':asset,'parent':parent,'english':widget.english,
      'dark':Theme.of(context).brightness==Brightness.dark,...extra,
    },(value)async{
      if(!mounted||id!=project)return;
      if(value is String){setState(()=>_notice='已导出至 $value');return;}
      if(value is! Map<String,dynamic>||value['project']!=project)return;
      final fresh=await api.getJson('$base/project?id=$project').catchError((_)=>null);
      if(!mounted||id!=project||fresh?['id']!=project)return;
      setState((){
        _project=fresh;
        if(!_busy&&_assetId==asset['id']&&value['asset']==_assetId&&
           _result?['id']==startingResult){
          _showResult(value);
        }else{
          _notice=title+' 已归档，可在分析记录中查看。';
        }
      });
    });
  }

  Future<void> navigate(String action) async {
    if(_busy){ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('当前样品正在处理，请稍后再试。')));return;}
    if(action=='import')return importToSample();
    await _work(()async{
      final source=_source(_assetId);
      final kind=source?['kind'];
      final record=_result;
      void need(String text){throw FormatException(text);}
      if(action=='index')return _cifIndex();
      if(action=='lattice')return _lattice(kind=='structure'?source:null);
      if(id==null)need('请先新建样品或打开教学示例。');
      switch(action){
        case 'outputs':return _outputs();
        case 'report':return _export('report');
        case 'panels':
          if(record==null||!canPublish(record,panels:true))need('请先选择可排版的分析图件。');
          return _panels(record!);
        case 'batch':return _batch();
        case 'workflow':return _workflow();
        case 'observe':return _observe();
        case 'compare':return _gemReport();
        case 'inbox':return _instruments();
        case 'source':
          if (source == null) need('请先选择一份原件。');
          setState(() => _selectSource(source!['id']));
          return;
        case 'stats':return _contrast();
        case 'assistant':return _assistant();
        case 'micro':
          if(record?['data']?['photo_preview']==null&&record?['data']?['microscopy']==null){
            need('请打开带照片的宝石观察记录，或先在「宝石观察」添加照片。');
          }
          return _microscopy(record!);
        case 'publication':
          if(record==null)need('请先在分析记录中选择一个结果版本，再进行出版排版。');
          await _publish(record!);return;
        case 'table':
          if(source?['metadata']?['sheet']==null)need('请选择已导入的普通数据表。');
          return _editSheet(source!);
        case 'crystal':
        case 'section':
          if(kind!='structure')need('请先在样品中选择晶体结构 CIF。');
          if(action=='section')return _section(source!);
          return _open(source!['id'], crystalTool: true);
        case 'xrd':
          if(kind!='xrd')need('请先选择实测 XRD，再选择参考 CIF。');
          return _phases(source!);
        case 'color':
          if(kind!='uvvis'||isReflectanceSource(source))need('请先选择 UV–Vis 透射光谱并核对单位。');
          return _colorimetry(source!);
        case 'open':
          if(source==null||!_openInWorkspace(source))need('请先选择可在绘图区打开的原件。');
          return _open(source!['id']);
        default:
          if(!const {'raman','ir','uvvis'}.contains(kind)||source?['metadata']?['large']==true){
            need('请先选择可分析的拉曼、红外或 UV–Vis 原谱。');
          }
          final operation=action=='pls'?plsOp:action=='quant'?quantitationOp:action;
          if(!{'fit','peaks','preprocess',plsOp,quantitationOp}.contains(operation))need('未知的分析操作。');
          await _analyze(source!,operation,parent:record?['operation']=='preprocess'&&
            const {'fit','peaks'}.contains(operation)?record:null);
      }
    });
  }

  static const base = '/api/desktop';
  final _name = TextEditingController();
  List<dynamic> _projects = [];
  Map<String, dynamic>? _project;
  Map<String, dynamic>? _result;
  String _kind = 'raman';
  final _messages = ProjectMessages();
  String _latestNotice = '';
  String get _notice => _latestNotice;
  set _notice(String value) {
    _latestNotice = value;
    _messages.add(id, value);
  }
  String? _assetId;
  String _tab = '原始数据';
  bool _guiding = false;
  DocumentLayout layout = DocumentLayout();
  final _spectrumChanges = ValueNotifier<int>(0);
  Future<void> _writes = Future.value();
  // A mounted tab can be only one of many open documents. Flushing and
  // checking the entire session keeps background edits visible at shutdown.
  List<String> flushDraftRisks(){
    if(widget.studio==null)return const [];
    _sessions.flush();
    _microSessions.flush();
    _crystalSessions.flush();
    return [
      for(final doc in _sessions.items.values)
        if(doc.hasChanges && (doc.persistenceError!=null || doc.draftFile==null))
          '${doc.project} / ${doc.asset["name"]} · ${doc.key}',
      for(final doc in _microSessions.items.values)
        if(doc.dirty && !doc.savedDraft) '${doc.project} / ${doc.asset["name"]} · ${doc.asset["id"]}',
      for(final doc in _crystalSessions.items.values)
        if(doc.dirty && !doc.persisted) '${doc.key.project} / CIF · ${doc.key.asset}',
    ];
  }
  Future<void> flushLayout() {
    if(widget.studio!=null){_sheetDock.flush();_sessions.flush();_microSessions.flush();_crystalSessions.flush();}
    return _writes;
  }
  void _saveLayout() {
    final project = id;
    if (project == null || !_project!.containsKey('documents')) return;
    final client = api;
    final state = layout.snapshot();
    _writes = _writes.then((_) async {
      try {
        await client
            .postJson('$base/documents', {'project': project, 'state': state});
      } catch (e) {
        if (mounted && id == project)
          setState(() => _notice = '工作台布局保存失败 · $e');
      }
    });
  }

  void _layoutChange(VoidCallback change) {
    setState(change);
    _saveLayout();
  }

  Future<void> _activate(OpenDocument doc, {OpenDocument? closing}) async {
    final project = id!;
    final record = doc.result == null
        ? null
        : await api
            .getJson('$base/project/result?id=$project&result=${doc.result}');
    if (!mounted || id != project) return;
    if (doc.result != null &&
        (record?['project'] != project ||
            record?['asset'] != doc.asset ||
            record?['id'] != doc.result)) {
      throw const FormatException('文档来源不匹配。');
    }
    _layoutChange(() {
      if (closing != null) layout.close(closing);
      layout.open(doc);
      _result = record;
      _assetId = doc.asset;
      _tab = views[doc.view]!;
      _guiding = false;
    });
  }

  Future<void> _closeDocument(OpenDocument doc) async {
    if (doc.id == layout.active && layout.tabs.length > 1) {
      final index = layout.tabs.indexOf(doc);
      await _activate(layout.tabs[index == 0 ? 1 : index - 1], closing: doc);
    } else {
      _layoutChange(() {
        layout.close(doc);
        if (layout.active == null) {
          _assetId = null;
          _result = null;
          _tab = '原始数据';
          _guiding = false;
        }
      });
    }
  }

  void _showResult(Map<String, dynamic> record) {
    if (record['project'] != id ||
        !(_project!['assets'] as List).any((a) => a['id'] == record['asset'])) {
      throw const FormatException('结果与当前样品不一致，请重新选择。');
    }
    layout.open(OpenDocument(record['asset'], record['id'], 'plot'));
    _saveLayout();
    _result = record;
    _assetId = record['asset'];
    _tab = '图与分析';
  }

  void _selectSource(String asset) {
    if(_project?['tutorial']?['asset']!=asset)_guiding=false;
    layout.open(OpenDocument(asset, null, 'source'));
    _saveLayout();
    _assetId = asset;
    _result = null;
    _tab = '原始数据';
    _notice = '';
  }

  bool _taskRunning=false;
  bool get _busy=>_taskRunning || widget.studio!=null&&_sheetDock.working;
  set _busy(bool value)=>_taskRunning=value;
  Api get api => widget.api;
  String? get id => _project?['id'] as String?;

  @override
  void initState() {
    super.initState();
    if (widget.workspace?['structure'] == true) _kind = 'structure';
    _work(() async {
      if(widget.practice case final Map course){
        final target=course['state'];
        await _refresh(target['project']);
        if(mounted&&id==target['project']){
          if(target['result']!=null){
            await _readResult(target['result']);
          }else{
            await _practiceSource();
          }
        }
        return;
      }
      if (widget.tutorialKind != null) {
        await _tutorial(widget.tutorialKind!);
        return;
      }
      final links = widget.workspace?['links'] as List? ?? [];
      final origin = links
              .where((v) => v['id'] == widget.workspace?['origin'])
              .firstOrNull ??
          (links.length == 1 ? links.first : null);
      if (origin != null) _kind = origin['kind'];
      await _refresh(widget.recent?['id'] ?? origin?['project']);
      if (mounted && widget.recent?['draft'] != null && id == widget.recent?['id']) {
        final draft=(_project!['assets'] as List).cast<Map>().where((a)=>a['id']==widget.recent!['draft']&&a['kind']=='table').firstOrNull;
        if(draft!=null){
          setState(()=>_selectSource(draft['id']));
          await _editSheet(draft);
        }
        return;
      }
      if (mounted && origin != null && id == origin['project']) {
        setState(() => _selectSource(origin['id']));
      }
    });
  }

  @override
  void dispose() {
    _orbitBackdrop.dispose();
    if(widget.studio!=null){_sessions.dispose();_microSessions.dispose();_crystalSessions.dispose();}
    _sheetDock.dispose();
    _spectrumChanges.dispose();
    _name.dispose();
    super.dispose();
  }

  Future<void> _work(Future<void> Function() action) async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _notice = '';
    });
    try {
      await action();
    } catch (e) {
      if (mounted) setState(() => _notice = e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _refresh([String? select]) async {
    final payload = await api.getJson('$base/projects') as Map<String, dynamic>;
    final values = payload['projects'] as List<dynamic>;
    if (!mounted) return;
    setState(() => _projects = values);
    final target =
        select ?? id ?? (values.isEmpty ? null : values.first['id'] as String);
    if (target != null) await _pick(target);
  }

  Future<void> _pick(String projectId) async {
    await _writes;
    if (!mounted) return;
    final data = await api.getJson('$base/project?id=$projectId')
        as Map<String, dynamic>;
    if (!mounted) return;
    if (data['id'] != projectId) throw const FormatException('项目不匹配。');
    final next = id == projectId ? layout : DocumentLayout(data['documents']);
    final files = data['assets'] as List;
    if (next.tabs.isEmpty &&
        files.isNotEmpty &&
        data['documents']?['tabs'] == null) {
      next.open(OpenDocument(files.first['id'], null, 'source'));
    }
    final current = next.find(next.active);
    final result = current?.result == null
        ? null
        : await api.getJson(
            '$base/project/result?id=$projectId&result=${current!.result}');
    if (!mounted) return;
    if (current?.result != null &&
        (result?['project'] != projectId ||
            result?['asset'] != current!.asset ||
            result?['id'] != current.result)) {
      throw const FormatException('恢复文档失败，结果与项目不符。');
    }
    setState(() {
      layout = next;
      _assetId = current?.asset;
      _guiding = false;
      if (projectId != id) _notice = '';
      _project = data;
      _result = result;
      _tab = views[current?.view] ?? '原始数据';
    });
  }

  Future<void> reloadLibrary() => _work(() async {
    await _writes;
    await _refresh();
  });

  Future<void> importToSample() => _work(() async {
    if (id == null) {
      final create = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: Text(widget.english ? 'Create a sample before import' : '导入前先建立样品'),
          content: TextField(controller: _name, autofocus: true, maxLength: 100,
            decoration: InputDecoration(labelText: widget.english ? 'Sample name' : '新样品名称'),
            onSubmitted: (_) => Navigator.pop(ctx, true)),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: Text(widget.english ? 'Cancel' : '取消')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text(widget.english ? 'Create' : '新建样品')),
          ]));
      if (!mounted || create != true) return;
      await _create();
    }
    if (!mounted || id == null) return;
    final kind = await showDialog<String>(
        context: context,
        builder: (ctx) => _importKindDialog(ctx, _project!['name'],
            english: widget.english));
    if (!mounted || kind == null) return;
    if (kind == 'auto') {
      await _pickAutomatic();
      return;
    }
    setState(() => _kind = kind);
    await _import();
  });

  Future<void> _create() async {
    if (_name.text.trim().isEmpty) throw const FormatException('请输入样品名称。');
    final newProject =
        await api.postJson('$base/project/create', {'name': _name.text})
            as Map<String, dynamic>;
    if (!mounted) return;
    _name.clear();
    await _refresh(newProject['id'] as String);
  }

  Future<void> _archive(String action) async {
    String? path;
    if (action == 'restore') {
      final files = await api.getJson('/api/pick?kind=backup');
      if ((files['paths'] as List).isEmpty || !mounted) return;
      path = files['paths'].first;
    }
    final reply = await api
        .postJson('$base/project/archive', {'action': action, 'path': path});
    if (!mounted) return;
    await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
                title: Text(action == 'restore'
                    ? '已恢复至独立数据目录'
                    : action == 'backup'
                        ? '样品库备份完成'
                        : '脱敏诊断已导出'),
                content: SelectableText([
                  if (action == 'restore') '原库已保留。通过主菜单「数据目录」选择以下目录打开副本。',
                  if (action == 'backup')
                    '含样品、原件、观察照片、分析记录、模板和自建特征峰库。外部参考库、外部会话与单独导出的文件不在备份内。请妥善保存。',
                  if (action == 'diagnostics') '仅含版本、计数、数据库完整性和参考库可用状态。',
                  reply['path'].toString(),
                ].join('\n')),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(ctx),
                      child: const Text('知道了'))
                ]));
  }

  Future<void> _tutorial(String kind, {bool fresh = false}) async {
    final data = await api.postJson('$base/project/tutorial',
        {'kind': kind, 'action': fresh ? 'create' : 'start'});
    if (!mounted) return;
    await _refresh(data['project']);
    if (mounted && id == data['project']) await _guideStep();
  }

  Future<void> _guideStep([int? next]) async {
    final guide = _project!['tutorial'] as Map;
    final project = id!;
    final step = next ?? guide['step'] as int;
    final target = step == 1
        ? null
        : await api.getJson(
                '$base/project/result?id=$project&result=${guide["result"]}')
            as Map<String, dynamic>;
    if (!mounted || id != project) return;
    if (target != null &&
        (target['id'] != guide['result'] ||
            target['project'] != project ||
            target['asset'] != guide['asset'])) {
      throw const FormatException('教学结果与项目不匹配。');
    }
    final state = next == null
        ? guide
        : await api.postJson('$base/project/tutorial',
            {'action': 'step', 'project': project, 'step': step});
    if (!mounted || id != project) return;
    setState(() {
      if (target == null) {
        _selectSource(guide['asset']);
      } else {
        _showResult(target);
      }
      _project!['tutorial'] = state;
      _guiding = true;
    });
  }

  Map? _feedback;
  String? _practiceCopy;
  bool _expandedHint=true;
  Future<void> _practiceSource()async{
    final course=widget.practice!,target=course['state'];
    if(id!=target['project'])await _pick(target['project']);
    if(!mounted||id!=target['project'])return;
    if(const {'protect','repeat','publication','paper_table','baselines','difference','spectral_stats',microOp,bandOp}.contains(course['method'])){
      await _readResult(target['original']);
    }else{
      setState(()=>_selectSource(target['asset']));
    }
  }

  Future<void> _checkPractice() async {
    final course=widget.practice!;
    if(id!=course['state']['project']||_result==null){
      setState(()=>_feedback={'ok':false,'feedback':'请先在本课教学样品中保存一份分析结果。'});
      return;
    }
    final reply=await api.postJson('$base/learning',{'action':'verify','lesson':course['key'],'result':_result!['id'],if(course['key']=='protect')'copy':_practiceCopy});
    if(mounted)setState((){
      _feedback=reply;
      _expandedHint=reply['ok']!=true;
    });
  }

  bool _inLesson=false;

  Future<T?> _toolDialog<T>({required BuildContext context, required WidgetBuilder builder,
      bool barrierDismissible=true}) {
    final lab = _inLesson ? widget.practice : null;
    return showDialog<T>(context:context,barrierDismissible:barrierDismissible,
        builder: lab==null ? builder : (ctx)=>LessonCoach(lesson:lab,child:builder(ctx)));
  }

  Future<void> _practiceRun()async{
    _inLesson=true;
    try {
      await _doPractice();
    } finally {
      _inLesson=false;
    }
  }

  Future<void> _doPractice()async{
    final lab=widget.practice!;
    final method=lab['method'];
    setState(()=>_feedback=null);
    await _practiceSource();
    if(!mounted||id!=lab['state']['project'])return;
    final asset=(_project!['assets'] as List).cast<Map<String,dynamic>>().firstWhere((v)=>v['id']==lab['state']['asset']);
    final original=_result;
    switch(method){
      case 'repeat':await _repeat(original!);break;
      case 'publication':if(!await _publish(original!,guided:true))return;break;
      case 'paper_table':await _paperTable(original!);break;
      case 'baselines':await _derivePeaks(original!);break;
      case 'difference':await _difference(original!);break;
      case 'crystal_view':await _crystalView(asset);break;
      case 'section':await _section(asset);break;
      case 'lattice':await _lattice(asset);break;
      case 'multiphase':await _phases(asset);break;
      case widthSample:await _lineWidth(asset,widthSample);break;
      case microOp:await _microscopy(original!);break;
      case bandOp:await _absorptionBands(original!);break;
      case colorOp:await _colorimetry(asset);break;
      case gemReportOp:await _gemReport();break;
      case 'protect':await _protection();break;
      case 'extension':await _extensions();break;
      case 'assistant':await _assistant();break;
      case 'workflow':await _workflow(lab['state']['spec']);break;
      case 'spectral_stats':await _compareMethods(original!,asset);break;
      case 'gem':await _observe();break;
      case 'contrast':await _contrast();break;
      case 'sheet_table':
        await _editSheet(asset);
        if(mounted&&_assetId!=asset['id']&&id==lab['state']['project']){
          final derived=(_project!['assets'] as List).cast<Map<String,dynamic>>().firstWhere((v)=>v['id']==_assetId);
          await _analyze(derived,method);
        }
        break;
      default:await _analyze(asset,method);
    }
    if(mounted&&_result!=null&&(method=='publication'||method=='protect'||_result?['id']!=original?['id']))await _checkPractice();
  }

  Widget _practiceCard(Map lab){
    final cs=Theme.of(context).colorScheme;
    final feedback=_feedback;
    final success=feedback?['ok']==true;
    final action=const {'peaks':'打开找峰','cell':'生成晶胞参数表','baselines':'打开基线比较',
      beamCorrectionOp:'打开样品与参考校正',quantitationOp:'打开光谱定量','sheet_table':'编辑练习表','spectral_stats':'对照处理方案','publication':'预览与导出','repeat':'按原参数复算',
      'protect':'打开项目保护','extension':'打开扩展管理','assistant':'打开科研助手','workflow':'打开科研工作流','contrast':'打开样品对照'}[lab['method']]??_methods[lab['method']]??'开始实操';
    return Card(color:cs.secondaryContainer,child:Padding(padding:const EdgeInsets.all(12),child:
      Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
        Row(children:[Icon(success?Icons.check_circle:Icons.school_outlined,color:cs.onSecondaryContainer),
          const SizedBox(width:8),Expanded(child:Text('合成实操 · ${lab["title"]}',
            style:TextStyle(fontWeight:FontWeight.bold,color:cs.onSecondaryContainer))),
          IconButton(onPressed:()=>setState(()=>_expandedHint=!_expandedHint),tooltip:'展开或收起步骤',
            icon:Icon(_expandedHint?Icons.expand_less:Icons.expand_more))]),
        if(_expandedHint)for(final pair in (lab['steps'] as List).asMap().entries)
          Text('${pair.key+1}. ${pair.value}',style:TextStyle(color:cs.onSecondaryContainer,height:1.55)),
        if(feedback!=null)Text(feedback['feedback'],style:TextStyle(
          color:success?cs.onSecondaryContainer:cs.error,fontWeight:FontWeight.w600)),
        Wrap(spacing:8,children:[
          FilledButton.icon(onPressed:_busy?null:()=>_work(_practiceRun),icon:const Icon(Icons.play_arrow),label:Text(action)),
          if(_result!=null)TextButton(onPressed:_busy?null:()=>_work(_checkPractice),child:const Text('检查当前结果')),
          TextButton(onPressed:_busy?null:()=>Navigator.pop(context),child:Text(success?'返回答题':'返回课程'))
        ])
      ])));
  }

  Widget _guideCard(Map guide) {
    final kind = guide['kind'] as String;
    final step = guide['step'] as int;
    final active = _guiding &&
        (step == 1
            ? _assetId == guide['asset'] && _result == null
            : _result?['id'] == guide['result']);
    final done = guide['exported'] == true;
    final label = ['核对原件', '复核结果', '出版图表'][step - 1];
    return Card(
        child: Padding(
            padding: const EdgeInsets.all(12),
            child:
                Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(
                  '${tutorialTitles[kind]} · $step/3 $label${done ? " · 已有导出记录" : ""}',
                  style: Theme.of(context).textTheme.titleSmall),
              if (active)
                Text(step == 3
                    ? '检查版宽、单位与脚注，确认后导出图表包。取消预览可稍后继续。'
                    : _guideNotes[kind]![step - 1]),
              Wrap(spacing: 6, children: [
                if (!active)
                  TextButton(
                      onPressed: _busy ? null : () => _work(() => _guideStep()),
                      child: const Text('继续引导'))
                else ...[
                  if (step > 1)
                    TextButton(
                        onPressed: _busy
                            ? null
                            : () => _work(() => _guideStep(step - 1)),
                        child: const Text('上一步')),
                  if (step < 3)
                    FilledButton.tonal(
                        onPressed: _busy
                            ? null
                            : () => _work(() => _guideStep(step + 1)),
                        child: Text(step == 1 ? '下一步 · 复核结果' : '下一步 · 出版图表'))
                  else
                    FilledButton.tonal(
                        onPressed: _busy
                            ? null
                            : () =>
                                _work(() => _publish(_result!, guided: true)),
                        child: const Text('预览教学图表包')),
                  TextButton(
                      onPressed:
                          _busy ? null : () => setState(() => _guiding = false),
                      child: const Text('退出引导')),
                ],
                TextButton(
                    onPressed: _busy
                        ? null
                        : () => _work(() => _tutorial(kind, fresh: true)),
                    child: const Text('新建同类示例'))
              ])
            ])));
  }

  Future<void> _saveTemplate(Map<String, dynamic> record) async {
    final chosen = await showDialog<Map<String, dynamic>>(
        context: context,
        builder: (_) => PublicationDialog(
            api: api,
            project: id!,
            record: record,
            templateTitle: _methods[record['operation']] ?? '分析模板'));
    if (chosen == null || !mounted) return;
    final t = await api.postJson(batchPath,
        {'action': 'save', 'project': id, ...chosen, 'result': record['id']});
    if (mounted) setState(() => _notice = '已保存 ${t["title"]} v${t["version"]}');
  }

  Future<void> _protection() async {
    await _writes;
    if(!mounted)return;
    await _toolDialog<void>(context:context,barrierDismissible:false,
        builder:(_)=>ProjectProtection(api:api,project:id,onImported:(key)=>_practiceCopy=key));
  }

  Future<void> _extensions() async {
    final project = id!;
    final result = await _toolDialog<String>(
        context:context, barrierDismissible:false,
        builder:(_) => ExtensionsDialog(api:api,project:project,assets:_project!['assets'],active:_assetId));
    if (!mounted || id != project || result == null) return;
    await _pick(project);
    if (mounted && id == project) await _readResult(result);
  }

  Future<void> _extensionOutput(Map record) async {
    final project = id!;
    final saved = await api.postJson(extensionPath, {
      'action':'materialize','project':project,'result':record['id']
    });
    if (!mounted || id != project) return;
    if (saved['asset'] != null) {
      await _pick(project);
      if (mounted && id == project) {
        setState(() {
          _selectSource(saved['asset']);
          _notice = '已另存派生曲线。请核对横轴、强度单位及测量条件。';
        });
      }
    } else {
      setState(() => _notice = '扩展导出已登记 · ${saved['path']}');
    }
  }

  Future<void> _assistant() async {
    final project = id!;
    final current = _assetId;
    final assets = (_project!['assets'] as List).cast<Map>();
    final asset = assets.where((a) => a['id'] == current).firstOrNull;
    final spec = await _toolDialog<Map>(
      context: context, builder: (_) => ResearchAssistant(
        api: api, project: project, asset: asset, practice: _inLesson,
        result: asset != null && (_result?['asset'] == current) ? (_result?['id'] as String?) : null));
    if (mounted && id == project && current == _assetId && spec != null) {
      await _workflow(spec);
    }
  }

  Future<void> _workflow([Map? initialSpec,String? initialRunId]) async {
    final project = id!;
    final result = await _toolDialog<String>(
        context: context, barrierDismissible: false,
        builder: (_) => WorkflowDialog(api:api,project:project,draftDirectory:_inLesson ? null : widget.windows?.root,assets:_project!['assets'],active:_assetId,
            english:widget.english, reviewedResult:_result?['asset']==_assetId ? _result:null,
            initialSpec:initialSpec, initialRunId:initialRunId, importFiles:_inLesson ? null : () => _workflowImport(project)));
    if (!mounted || id != project) return;
    await _pick(project);
    if (mounted && id == project && result != null) await _readResult(result);
  }

  Future<void> _batch([String? job]) async {
    final project = id!;
    final result = await showDialog<String>(
        context: context,
        barrierDismissible: false,
        builder: (_) => BatchDialog(api:api,project:project,openWorkflow:_workflow,
          initialJob:job, english:widget.english,
          initialSelection: widget.studio==null || job!=null?null:{..._checked}));
    if (!mounted) return;
    await _pick(project);
    if (mounted && result != null) await _readResult(result);
  }

  Future<void> _compareMethods(Map record, Map asset) async {
    final project = id!;
    final saved = await _toolDialog<Map<String, dynamic>>(
        context: context,
        builder: (_) => ProcessingCompareDialog(
            api: api, project: project, asset: asset, record: record,
            history: _project!['results']));
    if (!mounted || saved == null || id != project) return;
    await _pick(project);
    if (mounted && id == project) setState(() => _showResult(saved));
  }

  Future<void> _editStats(Map record,Map asset)async{
    if (record['params']['mode'] == 'methods') {
      await _compareMethods(record, asset);
      return;
    }
    final project=id!;
    final catalog=await api.getJson('$base/project/catalog');
    if(!mounted)return;
    final saved=await showDialog<Map<String,dynamic>>(context:context,barrierDismissible:false,
      builder:(_)=>SpectralStatsDialog(api:api,previous:record,
        items:record['params']['items'],catalog:(catalog['items'] as List).cast<Map<String,dynamic>>(),
        kind:asset['kind'],group:record['params']['group']));
    if(!mounted ||saved==null)return;
    await _pick(project);
    if(mounted)setState(()=>_showResult(saved));
  }

  Future<void> _jointFit(Map<String,dynamic> record) async {
    final project=id!;
    final catalog=await api.postJson('$base/spectroscopy/fits',{'project':project,'asset':record['asset']});
    if(!mounted)return;
    final result=await showDialog<Map<String,dynamic>>(
      context:context,barrierDismissible:false,builder:(_)=>JointFitDialog(
        asset:_source(record['asset']),
        openFit:_independent&&_source(record['asset'])!=null?
            ()=>_launch('fit',_source(record['asset'])!,parent:record):null,
        api:api,record:record,catalog:(catalog['items'] as List).cast<Map<String,dynamic>>()));
    if(!mounted||result==null)return;
    await _pick(project);
    if(mounted)setState(()=>_showResult(result));
  }

  Future<void> _gemReport([Map? previous]) async {
    final project=id!;
    final saved=await _toolDialog<Map<String,dynamic>>(context:context,barrierDismissible:false,
      builder:(_)=>GemReportDialog(api:api,project:project,assets:_project!['assets'],previous:previous));
    if(!mounted||saved==null||project!=id)return;
    await _pick(project);
    if(mounted&&id==project)setState(()=>_showResult(saved));
  }

  Future<void> _contrast() async {
    final project = id!;
    final catalog = await api.getJson('$base/project/catalog');
    final items = (catalog['items'] as List).cast<Map<String, dynamic>>()
        .where((a)=>widget.practice==null||a['project']==project).toList();
    if (!items.any((v) => v['project'] == project))
      throw const FormatException('请先导入曲线、CIF 或添加宝石观察。');
    if (!mounted) return;
    final result = await _toolDialog<Map<String, dynamic>>(
        context: context,
        builder: (_) =>
            ComparisonDialog(api: api, project: project, items: items));
    if (!mounted || result == null) return;
    await _pick(project);
    if (mounted) setState(() => _showResult(result));
  }

  Future<void> _editSheet(Map asset) async {
    final project = id!;
    final saved = await _toolDialog<String>(
        context: context,
        barrierDismissible: false,
        builder: (_) => SheetEditor(
            api: api, project: project, asset: asset,
            references: [
              for (final other in _project!['assets'])
                if (other['kind']=='table' && other['id']!=asset['id']) other as Map
            ],
            pinnedSource: layout.find(layout.pinned)?.asset,
            initialView: layout.sheetViews[asset['id']],
            onViewport: (position) {
              if (!mounted || project != id) return;
              layout.rememberSheet(asset['id'], position);
              _saveLayout();
            }));
    if (!mounted || saved == null || project != id) return;
    await _pick(project);
    if (mounted)
      setState(() {
        _selectSource(saved);
        _notice = '已另存派生数据表，原件和历史结果保持不变。';
      });
  }

  Future<void> _observe() async {
    final project = id!;
    final result = await _toolDialog<Map<String, dynamic>>(
        context: context,
        barrierDismissible: false,
        builder: (_) => GemDialog(
            api: api, project: project, english:widget.english, name: _project!['name'].toString()));
    if (result == null || !mounted) return;
    await _pick(project);
    if (mounted) setState(() => _showResult(result));
  }

  Future<void> _import({bool workspace = false}) async {
    await _importFiles(_kind, workspace: workspace);
  }

  Future<WorkflowImport?> _workflowImport(String project) async {
    if (!mounted || id != project) return null;
    final kind = await showDialog<String>(
        context: context,
        builder: (ctx) => _importKindDialog(ctx, _project!['name'],
            english: widget.english, workflow: true));
    if (!mounted || id != project || kind == null) return null;
    if (kind == 'auto') return _pickAutomatic(workflow:true);
    return _importFiles(kind);
  }

  Future<WorkflowImport?> _pickAutomatic({bool workflow=false}) async {
    final project=id;
    if (project==null) return null;
    final picked=await api.getJson('/api/pick?kind=project_auto');
    final paths=(picked['paths'] as List).cast<String>();
    if (!mounted || id!=project || paths.isEmpty) return null;
    final selected=await showDialog<IntakeSelection>(
      context:context, builder:(_)=>DropReview(api:api, paths:paths,
        english:widget.english, sample:sampleTitle, automatic:true,workflow:workflow));
    if (!mounted || id!=project || selected==null) return null;
    if (selected.kind=='photo') {
      await _importPhoto(droppedPath: paths.single, expected:selected.reviewed[paths.single]);
      return null;
    }
    return _reviewedImport(paths,selected);
  }

  Future<WorkflowImport?> _reviewedImport(List<String> paths, IntakeSelection choice) =>
    _importFiles(choice.kind, dropped:paths, reviewed:choice.reviewed,
      suggestHeader:choice.header, chart:choice.chart);

  Future<WorkflowImport?> _importFiles(String kind, {bool workspace = false, List<String>? dropped,
      Map<String,String> reviewed=const {}, bool suggestHeader=false, String? chart}) async {
    final projectId = id;
    if (projectId == null) return null;
    final source = workspace ? widget.workspace : null;
    final List<dynamic> paths;
    if (dropped != null) {
      paths = dropped;
    } else if (source != null) {
      paths = [source['path']];
    } else {
      final picker = await api.getJson(switch (kind) {
        'structure' || 'gsas_cif' => '/api/pick?kind=cif',
        'table' => '/api/pick?kind=project_table',
        'xrd' => '/api/pick?kind=xrd',
        _ when opusKinds.contains(kind) => '/api/pick?kind=spectroscopy',
        _ => '/api/pick',
      }) as Map<String, dynamic>;
      paths = picker['paths'] as List<dynamic>? ?? [];
    }
    if (paths.isEmpty || !mounted || id != projectId) return null;
    final tableSelections=<String,Map<String,dynamic>>{};
    if(widget.studio!=null && kind=='table'){
      final candidates=paths.whereType<String>().where((s)=>textInputs.contains(inputSuffix(s))).toSet().toList();
      for(final (index,path) in candidates.indexed){
        if(!mounted||projectId!=id)return null;
        final layout=await chooseTableLayout(context,api:api,path:path,index:index+1,
          count:candidates.length,english:widget.english,suggestHeader:suggestHeader,
          expected:reviewed[path]??source?['sha256']);
        if(!mounted||projectId!=id||layout==null)return null;
        tableSelections[path]=layout;
      }
    }
    final xlsxSelections = <String, Map<String, dynamic>>{};
    if (kind == 'table') {
      final files = paths.whereType<String>().where(isXlsxPath).toSet().toList();
      for (final (index, path) in files.indexed) {
        if (!mounted || id != projectId) return null;
        final selection = await selectWorkbookSheets(
            context: context, api: api, path: path, english: widget.english,
            index: index + 1, count: files.length, digest: reviewed[path] ?? source?['sha256']);
        if (selection == null || !mounted || id != projectId) return null;
        xlsxSelections[path] = selection;
      }
    }
    final jcampSelections = <String, Map<String, String>>{};
    final jcampFiles = paths.whereType<String>().where(isJcampPath).toSet().toList();
    for (final (index, path) in jcampFiles.indexed) {
      if (!mounted || id != projectId) return null;
      final choice = await selectJcamp(context: context, api: api, path: path, kind: kind,
          onKindChanged: paths.length==1 ? (value)=>kind=value : null,
          english: widget.english, index: index + 1, count: jcampFiles.length,
          digest: source?['sha256']);
      if (choice == null || !mounted || id != projectId) return null;
      jcampSelections[path] = choice;
    }
    final spcSelections = <String, Map<String, dynamic>>{};
    final spcFiles = paths.whereType<String>().where(isSpcPath).toSet().toList();
    for (final (index, path) in spcFiles.indexed) {
      if (!mounted || id != projectId) return null;
      final selection = await selectSpc(context: context, api: api, path: path, kind: kind,
          onKindChanged: paths.length==1 ? (value)=>kind=value : null,
          english: widget.english, index: index + 1, count: spcFiles.length,
          digest: source?['sha256']);
      if (selection == null || !mounted || id != projectId) return null;
      spcSelections[path] = selection;
    }
    final opusSelections = <String, Map<String, dynamic>>{};
    if (opusKinds.contains(kind)) {
      final files = paths.whereType<String>().where(isOpusPath).toSet().toList();
      for (final (index, path) in files.indexed) {
        if (!mounted || id != projectId) return null;
        final selection = await showDialog<Map<String, dynamic>>(
            context: context,
            barrierDismissible: false,
            builder: (_) => OpusImportDialog(
                onKindChanged: paths.length==1 ? (value)=>kind=value : null,
                api: api,
                path: path,
                kind: kind,
                english: widget.english,
                index: index + 1,
                count: files.length));
        if (!mounted || id != projectId || selection == null) return null;
        opusSelections[path] = selection;
      }
    }
    Map<String, dynamic>? checked;
    if (const {'raman', 'ir', 'xrd', 'uvvis'}.contains(kind)) {
      final textPaths = paths.whereType<String>().where((p) => const [
            '.csv',
            '.tsv',
            '.txt',
            '.dat',
            '.asc',
            '.dpt',
            '.xy'
          ].any(p.toLowerCase().endsWith));
      if (textPaths.isNotEmpty) {
        checked = await showDialog<Map<String, dynamic>>(
            context: context,
            builder: (_) => CurveImportDialog(
                api: api,
                project: projectId,
                english: widget.english,
                path: textPaths.first,
                kind: kind,
                count: opusSelections.isEmpty && spcSelections.isEmpty && jcampSelections.isEmpty
                    ? paths.length : textPaths.length,
                gsasFiles: kind == 'xrd'
                    ? paths.whereType<String>().where(isGsasStdPath).length
                    : 0,
                projectName: _project!['name'].toString()));
        if (!mounted || id != projectId || checked == null) return null;
      }
    }
    var reply = await api.postJson('$base/project/import', {
      'project': projectId,
      if (checked != null) 'background': true,
      'kind': kind,
      'paths': paths,
      if (source != null) 'workspace_sha256': source['sha256'],
      if (opusSelections.isNotEmpty) 'opus_selections': opusSelections,
      if (spcSelections.isNotEmpty) 'spc_selections': spcSelections,
      if (xlsxSelections.isNotEmpty) 'xlsx_selections': xlsxSelections,
      if (tableSelections.isNotEmpty) 'table_selections': tableSelections,
      if (reviewed.isNotEmpty) 'reviewed_files': reviewed,
      if (jcampSelections.isNotEmpty) 'jcamp_selections': jcampSelections,
      ...?checked
    }) as Map<String, dynamic>;
    if (reply['job'] != null) {
      if (!mounted || id != projectId) {
        final detached = SpectrumTask(api, projectId)..cancel();
        try {
          await detached.wait(reply);
        } catch (_) {
          // The originating project is closed. Never use this reply in another project.
        }
        return null;
      }
      final result = await showDialog<Map>(
          context: context,
          barrierDismissible: false,
          builder: (_) => SpectrumImportProgress(api, projectId, reply));
      if (result == null) return null;
      reply = Map<String, dynamic>.from(result);
    }
    if (!mounted || id != projectId) return null;
    final added = reply['added'] as List;
    final String? active = added.isEmpty ? null : added.first['id'];
    final notice = [
      if (reply['cancelled'] == true) '已取消后续导入，已接收的原件保留。',
      if (xlsxSelections.isNotEmpty)
        widget.english ? '${added.length} tables received.' : '已接收 ${added.length} 张表。'
      else
        '已接收 ${added.length} 个文件。',
      if (reply['issues'] != null) '问题清单 · ${reply['issues']}',
      ...(reply['errors'] as List).map((e) => e.toString()),
    ].join('\n');
    if (active != null) {
      await _pick(projectId);
      if (!mounted || id != projectId) return null;
      if (!(_project!['assets'] as List).any((a) => a['id'] == active && a['kind'] == kind)) {
        throw const FormatException('文件已接收，但未找到对应归档。请刷新项目后核对，避免重复导入。');
      }
    }
    setState(() {
      if (active != null) {
        _kind = kind;
        _selectSource(active);
      }
      _notice = notice;
    });
    if (chart != null && kind=='table' && added.length==1 && paths.length==1 &&
        active!=null && researchLabels.containsKey(chart) &&
        tableSelections.values.every((v)=>v['header']==true)) {
      final imported=_source(active);
      if (imported!=null && imported['sha256']==reviewed[paths.single]) {
        await _analyze(imported,chart);
        if (!mounted || id!=projectId) return null;
      }
    }
    return (assets: _project!['assets'] as List,
        added: [for (final item in added) item['id'] as String], notice: notice);
  }

  Widget _workspaceCard(Map source, List<Map<String, dynamic>> assets) {
    final matches = assets
        .where((a) =>
            a['sha256'] == source['sha256'] &&
            a['kind'] == _kind &&
            a['name'] == source['name'])
        .toList();
    final links = source['links'] as List;
    final opus = isOpusPath(source['path'].toString());
    final spc = isSpcPath(source['path'].toString());
    final jcamp = isJcampPath(source['path'].toString());
    final workbook = _kind == 'table' && isXlsxPath(source['path'].toString());
    final compatible = source['structure'] == true
        ? _kind == 'structure' ||
            _kind == 'gsas_cif' && source['path'].toString().toLowerCase().endsWith('.cif')
        : jcamp
            ? jcampKinds.contains(_kind)
            : opus || spc
                ? opusKinds.contains(_kind)
                : !const {'structure', 'gsas_cif'}.contains(_kind) &&
                    (_kind != 'table' || source['text'] == true || workbook);
    return Card(
        child: Padding(
            padding: const EdgeInsets.all(12),
            child:
                Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text('工作区原件 · ${source["name"]}',
                  style: Theme.of(context).textTheme.titleSmall),
              SelectableText(source['path']),
              if (links.isNotEmpty)
                Wrap(spacing: 6, children: [
                  for (final item in links)
                    ActionChip(
                        label: Text(
                            '${item["sample"]} · ${item["name"]} · ${_kinds[item["kind"]] ?? item["kind"]}'),
                        onPressed: _busy
                            ? null
                            : () => _work(() async {
                                  await _pick(item['project']);
                                  if (mounted)
                                    setState(() {
                                      _kind = item['kind'];
                                      _selectSource(item['id']);
                                    });
                                }))
                ]),
              if (id == null)
                const Text('新建或选择样品后即可归档。')
              else if (!compatible)
                const Text('请在下方选择与文件格式相符的数据类型。')
              else if (matches.isNotEmpty && !opus && !spc && !jcamp && !workbook)
                TextButton(
                    onPressed: _busy
                        ? null
                        : () =>
                            setState(() => _selectSource(matches.first['id'])),
                    child: const Text('当前样品已有相同内容 · 查看原件'))
              else
                FilledButton.icon(
                    icon: const Icon(Icons.inventory_2_outlined),
                    onPressed: _busy
                        ? null
                        : () => _work(() => _import(workspace: true)),
                    label: Text('按${_kinds[_kind]}归档到「${_project!["name"]}」'))
            ])));
  }

  Future<void> _rereadJws(Map<String, dynamic> asset) async {
    final project = id!;
    String tr(String zh, String en) => widget.english ? en : zh;
    final ok = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
              title: Text(tr('按原件重读 JWS', 'Read JWS from the original')),
              scrollable: true,
              content: SelectableText([
                asset['name'], 'SHA-256 ${asset["sha256"]}', '',
                tr('重新解析原始坐标和通道，创建独立版本。旧版结果保留，峰位、积分和拟合需在新版本重新计算。',
                   'Read native coordinates and channels into a separate version. The old results are kept. Recalculate peaks, integrals and fits on the new version.'),
              ].join('\n')),
              actions: [
                TextButton(onPressed: () => Navigator.pop(context, false),
                    child: Text(tr('取消', 'Cancel'))),
                FilledButton(onPressed: () => Navigator.pop(context, true),
                    child: Text(tr('创建重读版', 'Create version'))),
              ],
            ));
    if (!mounted || ok != true || id != project) return;
    final reply = await api.postJson('$base/project/jws/reread', {
      'project': project, 'asset': asset['id'], 'sha256': asset['sha256'], 'confirm': true,
    });
    if (!mounted || id != project) return;
    await _pick(project);
    if (!mounted || id != project) return;
    setState(() {
      _selectSource(reply['asset']);
      _notice = tr('已切换到重读版，请复核通道和坐标后重新分析。',
          'Opened the new reading. Check the channels and axis before reanalysis.');
    });
  }

  Future<void> _exportSignals(String asset, {bool jws = false}) async {
    final project = id!;
    final endpoint = jws ? '$base/project/jws/export' : '$base/project/text/export';
    final reply = await api.postJson(endpoint, {
      'project': project, 'asset': asset,
    });
    if (!mounted || id != project) return;
    setState(() => _notice = [
      widget.english
          ? 'Exported ${reply["channels"]} signals · ${reply["points"]} points each'
          : '已按原始方向导出 ${reply["channels"]} 条信号 · 每条 ${reply["points"]} 点',
      reply['path'],
      for (final warning in reply['warnings'] as List? ?? const []) warning,
    ].join('\n'));
  }

  Future<void> _exportJcampBlock(String asset) async {
    final project = id!;
    final reply = await api.postJson('$base/project/jcamp/export', {
      'project': project, 'asset': asset,
    });
    if (!mounted || id != project) return;
    setState(() => _notice = [
      widget.english
          ? 'Exported only JCAMP-DX block ${reply["block"]} · ${reply["points"]} points'
          : '仅导出当前 JCAMP-DX 谱块 ${reply["block"]} · ${reply["points"]} 点',
      widget.english
          ? 'ZIP · Single-spectrum .jdx, point-by-point CSV and source / digest JSON'
          : 'ZIP · 单谱 .jdx、逐点 CSV、来源与摘要 JSON',
      reply['path'],
      for (final warning in reply['warnings'] as List? ?? const []) warning,
    ].join('\n'));
  }

  Future<void> _exportOpusSeries(String asset) async {
    final project = id!;
    final reply = await api.postJson('$base/project/opus/export', {
      'project': project, 'asset': asset,
    });
    if (!mounted || id != project) return;
    setState(() => _notice = widget.english
        ? 'All frames in the selected OPUS block exported to ${reply["path"]}'
        : '已导出所选 OPUS 序列块的全部帧 · ${reply["path"]}');
  }

  Future<void> _exportSpc(String asset) async {
    final project = id!;
    final reply = await api.postJson('$base/project/spc/export', {
      'project': project, 'asset': asset,
    });
    if (!mounted || id != project) return;
    setState(() => _notice = widget.english
        ? 'All SPC spectra exported to ${reply["path"]}'
        : '已导出全部 SPC 子谱 · ${reply["path"]}');
  }

  Future<void> _open(String? asset, {bool composition = false, bool crystalTool = false}) async {
    final owner = id;
    final loaded = await api.postJson('$base/project/open', {
      'project': id,
      if (asset != null) 'asset': asset
    }) as Map<String, dynamic>;
    if (!mounted || id != owner || ((composition || crystalTool) && _assetId != asset)) return;
    final reply = <String, dynamic>{
      ...loaded,
      if (_source(asset ?? _assetId)?['kind'] == 'structure') 'quickOnly': !crystalTool,
    };
    if (widget.onOpenTool != null) {
      final selected=_source(asset??_assetId);
      await widget.onOpenTool!({...reply,if(composition)'composition':true,'originProject':id,'originAsset':selected?['id'],
        'originHash':selected?['sha256'],'originName':_project?['name']});
    } else {
      Navigator.pop(context, reply);
    }
  }

  Future<void> _readResult(String resultId) async {
    final project = id;
    final reply =
        await api.getJson('$base/project/result?id=$project&result=$resultId')
            as Map<String, dynamic>;
    if (mounted && project == id && reply['id'] == resultId)
      setState(() => _showResult(reply));
  }

  // The import dropdown is a preference for the next file. Never use it
  // implicitly to start a watcher, especially after switching samples.
  Future<void> _instruments({bool? watch}) async {
    final project = id!;
    final name = _project!['name'];
    final active = _source(_assetId)?['kind'];
    String? technique = opusKinds.contains(active) ? active : null;
    String tr(String zh, String en) => widget.english ? en : zh;
    final target = await showDialog<(String, bool)>(
        context: context,
        builder: (ctx) => StatefulBuilder(builder: (ctx, redraw) {
          return AlertDialog(
              title: Text(tr('仪器与目录接收', 'Instruments and intake')),
              content: SingleChildScrollView(
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      mainAxisSize: MainAxisSize.min,
                      children: [
                    Text(tr('接收样品 · ', 'Receiving sample · ') + name),
                    const SizedBox(height: 12),
                    Text(tr('请核对采集技术', 'Confirm the acquisition technique')),
                    Wrap(spacing: 8, children: [
                      for (final k in opusKinds)
                        ChoiceChip(
                            key: ValueKey('intake-technique-$k'),
                            label: Text(widget.english
                                ? const {'ir': 'IR', 'raman': 'Raman', 'uvvis': 'UV–Vis–NIR'}[k]!
                                : _kinds[k]!),
                            selected: technique == k,
                            onSelected: (_) => redraw(() => technique = k))
                    ]),
                    if (watch != false)
                      Text(tr('接下来选择目录，只接收此样品的文件。', 'Choose a folder next for this sample only.'))
                  ])),
              actions: [
                TextButton(
                    onPressed: () => Navigator.pop(ctx),
                    child: Text(tr('取消', 'Cancel'))),
                if (watch != true)
                  OutlinedButton(
                      onPressed: technique == null ? null : () => Navigator.pop(ctx, (technique!, false)),
                      child: Text(tr('仪器档案与状态', 'Instrument profiles and status'))),
                if (watch != false)
                  FilledButton(
                      key: const Key('intake-folder'),
                      onPressed: technique == null ? null : () => Navigator.pop(ctx, (technique!, true)),
                      child: Text(tr('监看仪器目录', 'Watch instrument folder')))
              ]);
        }));
    if (!mounted || id != project || target == null) return;
    final kind = target.$1;
    if (!target.$2) {
      await showDialog<void>(
          context: context,
          barrierDismissible: false,
          builder: (_) => InstrumentProfilesDialog(
              api: api, kind: kind, english: widget.english));
      return;
    }
    String? latest;
    await _toolDialog<void>(context: context, barrierDismissible: false,
        builder: (_) => InstrumentInbox(api: api, project: project, kind: kind,
            projectName: name, english: widget.english,
            onImported: (asset) => latest = asset));
    if (!mounted || id != project || latest == null) return;
    await _pick(project);
    if (mounted && id == project &&
        (_project!['assets'] as List).any((a) => a['id'] == latest)) {
      setState(() => _selectSource(latest!));
    }
  }

  Future<void> _compareVendor(Map<String, dynamic> record) async {
    final project = id!;
    final saved = await _toolDialog<Map<String, dynamic>>(
        context: context, barrierDismissible: false,
        builder: (_) => VendorComparisonDialog(api: api, source: record, english: widget.english));
    if (!mounted || id != project || saved == null) return;
    await _pick(project);
    if (mounted && id == project) setState(() => _showResult(saved));
  }

  Future<void> _deriveSeriesOutput(Map record) async {
    final table = record['operation'] == seriesTrendOp;
    final project = id!;
    final saved = await api.postJson(table ? seriesTrendPath : beamPath, {
      'action': 'derive', 'project': project, 'result': record['id'],
    });
    if (!mounted || id != project) return;
    await _pick(project);
    if (!mounted || id != project) return;
    final key = saved['asset'];
    if (key is! String || !(_project!['assets'] as List).any((a) => a['id'] == key)) {
      throw FormatException(table
          ? (widget.english ? 'Derived frame table not found.' : '未找到生成的逐帧表。')
          : (widget.english ? 'Derived spectrum not found.' : '未找到生成的派生谱。'));
    }
    setState(() {
      _selectSource(key);
      _notice = table
          ? (widget.english ? 'Selected the frame table. Use Edit table to work on a copy.' : '已选中逐帧数据表，可通过「编辑数据表」继续处理。')
          : (widget.english ? 'Selected the derived spectrum. Originals unchanged.' : '已选中派生谱，原件保持不变。');
    });
  }

  Future<void> _instrumentMethod(Map<String, dynamic> asset) async {
    final project = id!;
    final saved = await _toolDialog<Map<String, dynamic>>(
        context: context, barrierDismissible: false,
        builder: (_) => InstrumentMethodDialog(api: api, project: project,
            asset: asset, english: widget.english));
    if (!mounted || id != project || saved == null) return;
    await _pick(project);
    if (mounted && id == project) setState(() => _showResult(saved));
  }

  Future<void> _openRefinement(Map asset, {Map? previous}) async {
    final sample = id!;
    final saved = await _toolDialog<String>(
      context: context,
      barrierDismissible: false,
      builder: (_) => GsasRefinementDialog(
        api: api, project: sample, asset: asset, assets: _project!['assets'],
        english: widget.english, previous: previous,
      ),
    );
    if (!mounted || saved == null || id != sample) return;
    await _pick(sample);
    if (mounted && id == sample) await _readResult(saved);
  }

  Future<void> _analyze(Map<String, dynamic> asset, String method,
      {Map<String, dynamic>? parent, bool locked = false, Map? instrument}) async {
    final projectId = id!;
    if (researchLabels.containsKey(method)) {
      if (sheetActive && _sheetDock.dirty) {
        throw FormatException(_t('请先保存派生表，再从该版本绘图。', 'Save the derived table before plotting.'));
      }
      final saved = await _toolDialog<Map<String,dynamic>>(
        context: context, barrierDismissible: false,
        builder: (_) => ResearchDialog(api: api, project: projectId, asset: asset,
          assets: _project!['assets'], operation: method, english: widget.english, previous: parent),
      );
      if (!mounted || saved == null || id != projectId) return;
      await _pick(projectId);
      if (mounted && id == projectId) setState(() => _showResult(saved));
      return;
    }
    if (method == beamCorrectionOp || method == seriesTrendOp) {
      final saved = await _toolDialog<Map<String, dynamic>>(
          context: context, barrierDismissible: false,
          builder: (_) => method == seriesTrendOp
              ? SeriesTrendDialog(api: api, project: projectId,
                  asset: asset, english: widget.english, parent: parent)
              : BeamCorrectionDialog(api: api, project: projectId,
                  asset: asset, assets: _inLesson && widget.practice?['key'] == 'jasco_beams'
                      ? (_project!['assets'] as List)
                          .where((row) => (widget.practice!['state']['jasco_assets'] as List).contains(row['id']))
                          .toList()
                      : _project!['assets'],
                  english: widget.english, parent: parent));
      if (!mounted || saved == null || id != projectId) return;
      await _pick(projectId);
      if (mounted && id == projectId) setState(() => _showResult(saved));
      return;
    }
    if (method == quantitationOp || method == plsOp) {
      Map? recipe;
      final methodId = instrument?['id'] ?? parent?['params']?['method_result'];
      if (!locked && method == quantitationOp && methodId != null) {
        final archived = instrument?['data']?['method'] ?? parent?['data']?[quantitationOp]?['reconstruction'];
        final reply = await api.postJson('/api/desktop/instruments/linear',
            {'project': projectId, 'result': methodId});
        if (!mounted || id != projectId) return;
        if (reply is! Map || reply['method_result'] != methodId ||
            reply['asset'] != asset['id'] || reply['technique'] != asset['kind'] ||
            reply['sha256'] == null || reply['sha256'] != archived?['sha256'] ||
            reply['output_sha256'] != (instrument?['params']?['provenance']?['output_sha256'] ??
                archived?['output_sha256'])) {
          throw FormatException(widget.english
              ? 'The archived method or its spectrum has changed. Reopen the method.'
              : '方法档案或关联光谱不一致，请重新打开仪器方法记录。');
        }
        recipe = reply;
      }
      List files = _project!['assets'];
      if (_inLesson && widget.practice?['key'] == quantitationOp) {
        // Only the six originals issued for this exercise may enter the lesson.
        final ids = (widget.practice!['state']['quantitation_assets'] as List? ?? const [])
            .whereType<String>().toSet();
        files = files.where((a) => ids.contains(a['id']) && a['kind'] == 'raman').toList();
        if (ids.length != 6 || files.length != 6 || !ids.contains(asset['id'])) {
          throw const FormatException('定量练习需要本课的 6 份合成光谱，请从学习中心重新进入实操。');
        }
      }
      if(_independent)return _launch(method==plsOp?'pls':'quant',asset,parent:parent,
          extra:{'assets':files,'history':_project!['results']??const [],'locked':locked,'recipe':recipe});
      final saved = await _toolDialog<Map<String, dynamic>>(
          context: context,
          barrierDismissible: false,
          builder: (_) => method == plsOp
              ? PlsDialog(api: api, project: projectId, asset: asset,
                  assets: files, english: widget.english, parent: parent, locked: locked,
                  history: _project!['results'] ?? const [])
              : QuantitationDialog(api: api, project: projectId, asset: asset,
                  assets: files, english: widget.english, parent: parent,
                  recipe: recipe, locked: locked, history: _project!['results'] ?? const []));
      if (!mounted || saved == null || id != projectId) return;
      await _pick(projectId);
      if (mounted && id == projectId) setState(() => _showResult(saved));
      return;
    }
    if (method == 'absorption' && isReflectanceSource(asset)) {
      throw const FormatException(reflectionWarning);
    }
    if (method == 'fit') {
      if(_independent)return _launch('fit',asset,parent:parent);
      final result = await _toolDialog<Map<String, dynamic>>(
          context: context,
          barrierDismissible: false,
          builder: (_) => FitDialog(
              api: api, project: projectId, asset: asset, parent: parent));
      if (!mounted || result == null) return;
      await _pick(projectId);
      if (mounted) setState(() => _showResult(result));
      return;
    }
    final options = method == 'spectral_map'
        ? await _toolDialog<Map<String,dynamic>>(context:context,
            builder:(_)=>ScanDialog(asset:asset,previous:parent?['params']))
        : method == 'preprocess'
        ? await _toolDialog<Map<String, dynamic>>(
            context: context,
            builder: (_) => PreprocessDialog(api:api,project:projectId,asset:asset,previous:parent?['params']))
        : method == 'sheet_grid'
        ? await _toolDialog<Map<String, dynamic>>(
            context: context,
            builder: (_) => GridPlotDialog(previous: parent?['params']))
        : const {'cell', 'sites', 'sheet_plot', 'sheet_table'}.contains(method)
            ? <String, dynamic>{}
            : await _toolDialog<Map<String, dynamic>>(
                context: context,
                builder: (_) => _OptionsDialog(
                    asset: asset,
                    method: method,
                    previous: parent?['operation']=='preprocess'
                        ? {'channel':parent!['params']['channel'],'preparation':true}
                        : parent?['params'],
                    measured: (_project!['assets'] as List)
                        .where((e) => e['kind'] == 'xrd')
                        .toList()),
              );
    if (!mounted || options == null) return;
    final reply = await api.postJson('$base/project/analyze', {
      'project': projectId,
      'asset': asset['id'],
      'operation': method,
      if (parent != null) 'parent': parent['id'],
      'options': options,
    }) as Map<String, dynamic>;
    if (!mounted) return;
    await _pick(projectId);
    if (mounted) setState(() => _showResult(reply));
  }

  Future<void> _recalculateSheet(Map task) async {
    final project = id!;
    final result = await api.postJson('$base/project/analyze', {
      'project': project,
      'asset': task['target'],
      'operation': task['operation'],
      'options': {'sheet_reference': task['result']}
    }) as Map<String, dynamic>;
    if (!mounted || id != project) return;
    await _pick(project);
    if (mounted && id == project) setState(() => _showResult(result));
  }

  Future<void> _paperTable(Map record) async {
    final project = id!;
    final saved = await _toolDialog<Map<String, dynamic>>(
        context: context,
        barrierDismissible: false,
        builder: (_) => PaperTableDialog(
            api: api,
            project: project,
            record: record,
            records: _project!['results'],
            assets: _project!['assets']));
    if (!mounted || saved == null || id != project) return;
    await _pick(project);
    if (mounted) setState(() => _showResult(saved));
  }

  Future<void> _cifIndex() async {
    final chosen=await showDialog<Map>(context:context,builder:(_)=>CifIndex(api:api));
    if(!mounted||chosen==null)return;
    await _pick(chosen['project']);
    if(mounted&&id==chosen['project'])setState(()=>_selectSource(chosen['id']));
  }

  Future<void> _crystalView(Map asset, [Map? parent]) async {
    final project = id!;
    final owner = commandContext.sourceStamp;
    final english = widget.studio?.en ?? widget.english;
    bool current() => mounted && id == project && owner == commandContext.sourceStamp;
    final assetId = asset['id'];
    final parentId = parent?['id'];
    final items = parent?['params']?['items'];
    final operation = parent?['operation'] ?? 'crystal_view';
    Map<String, dynamic> request(Map options) => {
      'project':project, 'asset':assetId,
      'options':{
        ...options,
        if (items != null) 'items': items,
        if (operation == 'contrast' && items is List && items.length >= 2 &&
            parent?['params']?['compare_sites'] == true)
          'compare_sites': true,
      }
    };
    Future<Map<String,dynamic>> preview(Map options) async =>
        await api.postJson('$base/crystallography/view',request(options)) as Map<String,dynamic>;
    final initial = parent ?? await preview({});
    if (!mounted || !current()) return;
    final panels = initial['data']['projection']['panels'] as List;
    final pixels = View.of(context).physicalSize;
    _orbitBackdrop.allowSnapshotting = widget.studio != null &&
        !_inLesson && pixels.longestSide <= 8192 &&
        pixels.width * pixels.height <= 12000000 &&
        panels.any((p) => (p['atoms'] as List).length >= 512);
    final (Map<String, dynamic>, bool)? saved;
    try {
      saved = await _toolDialog<(Map<String, dynamic>, bool)>(
          context: context, barrierDismissible: false, builder: (_) => CrystalSync(
            english: english,
            data: initial['data'], palette: initial['params']['palette'],
            reload: preview,
            save: (options) async {
              if (!current()) {
                throw StateError(english
                    ? 'The source changed. Reopen the view.'
                    : '当前来源已改变，请重新打开视图。');
              }
              return await api.postJson('$base/project/analyze', {
                ...request(options), 'operation': operation,
                if (parentId != null) 'parent': parentId
              }) as Map<String, dynamic>;
            }));
    } finally {
      if (mounted) _orbitBackdrop.allowSnapshotting = false;
    }
    if (!current() || saved == null) return;
    final (record, publish) = saved;
    await _pick(project);
    if (!mounted || id != project) return;
    setState(() => _showResult(record));
    if (publish) await _publish(record);
  }

  Future<void> _section(Map asset,[Map? previous]) async {
    final project=id!;
    final saved=await _toolDialog<Map<String,dynamic>>(context:context,barrierDismissible:false,
      builder:(_)=>SectionDialog(api:api,asset:asset,project:project,previous:previous));
    if(!mounted||saved==null||id!=project)return;
    await _pick(project);
    if(mounted)setState(()=>_showResult(saved));
  }

  Future<void> _lattice([Map? asset,Map? previous]) async {
    final project=id;
    final saved=await _toolDialog<Map<String,dynamic>>(context:context,barrierDismissible:false,
      builder:(_)=>LatticeDialog(api:api,asset:asset,project:project,previous:previous));
    if(!mounted||saved==null||project==null||id!=project)return;
    await _pick(project);
    if(mounted)setState(()=>_showResult(saved));
  }

  Future<void> _peakLibrary([Map? record, String? kind]) async {
    final project=id;
    final saved=await showDialog<Map<String,dynamic>>(context:context,barrierDismissible:false,
      builder:(_)=>PeakLibrary(api:api,record:record,kind:kind));
    if(!mounted||saved==null||project==null||id!=project)return;
    await _pick(project);
    if(mounted)setState(()=>_showResult(saved));
  }

  Future<void> _outputs() async {
    final project = id!;
    final data =
        await api.postJson(outputPath, {'action': 'list', 'project': project});
    if (!mounted || id != project) return;
    final result = await showDialog<Object>(
        context: context,
        builder: (_) => OutputHistory(allowSource:widget.studio!=null,
            api: api,
            project: project,
            items: data['items'],
            english: widget.english,
            methods: _methods));
    if (!mounted || id!=project) return;
    if(result is String)await _readResult(result);
    if(result is Map<String,dynamic>)await _locateSelection(result);
  }

  Future<void> _export(String kind) async {
    if(kind=='report'&&_project!=null){
      final sample=id;
      final decision=await _toolDialog<(String,String)>(context:context,barrierDismissible:false,
        builder:(_)=>StudioReport(api:api,sample:_project!,active:_result?['id'],methods:_methods,
          english:widget.english,directory:_inLesson?null:widget.windows?.root));
      if(!mounted||sample!=id||decision==null)return;
      if(decision.$1=='record'){
        await _readResult(decision.$2);
      }else{
        setState(()=>_notice=(widget.english?'Report saved to ':'报告已保存到 ')+decision.$2);
      }
      return;
    }
    final suffix =
        kind == 'report' ? '' : '&result=' + (_result!['id'] as String);
    final saved = await api.getJson('$base/project/$kind?id=$id$suffix')
        as Map<String, dynamic>;
    if (mounted) setState(() => _notice = '已导出 ' + saved['path'].toString());
  }

  Future<void> _derivePeaks(Map record, [String? baseline]) async {
    final project = id!;
    final reply = await api.postJson('$base/project/analyze', {
      'project': project,
      'asset': record['asset'],
      'parent': record['id'],
      'operation': baseline == null ? 'baselines' : 'peaks',
      'options': {if (baseline != null) 'baseline': baseline}
    }) as Map<String, dynamic>;
    if (!mounted || id != project) return;
    await _pick(project);
    if (mounted) setState(() => _showResult(reply));
  }

  Future<void> _repeat(Map<String, dynamic> record) async {
    if (const {quantitationOp, plsOp}.contains(record['operation']) ||
        researchLabels.containsKey(record['operation'])) {
      // Non-button callers (e.g. guided actions) must also review a fresh preview.
      final asset = (_project!['assets'] as List).cast<Map<String, dynamic>>()
          .firstWhere((a) => a['id'] == record['asset']);
      await _analyze(asset, record['operation'], parent: record,
          locked: record['params']?['source_result'] != null ||
              record['data']?[plsOp]?['reconstruction'] != null);
      return;
    }
    final current = id!;
    final next = await api.postJson('$base/project/analyze', {
      'project': current,
      'asset': record['asset'],
      'operation': record['operation'],
      'parent': record['id'],
    }) as Map<String, dynamic>;
    if (!mounted) return;
    await _pick(current);
    if (mounted)
      setState(() {
        _showResult(next);
        final previous = record['params']?['provenance']?['output_sha256'];
        final matches =
            previous == next['params']['provenance']['output_sha256'];
        _notice = previous == null
            ? '已从旧记录复算，旧版无校验值。'
            : matches
                ? '复算完成，输出校验一致。'
                : '复算结果有差异，请核对引擎版本与参数。';
      });
  }

  Future<void> _panels(Map<String, dynamic> record) async {
    final asset = _source(record['asset']);
    if (_independent && asset != null) {
      return _launch('panels', asset, parent: record, extra: {
        'history': _project!['results'],
        'assets': _project!['assets'],
        'methods': _methods
      });
    }
    final path = await showDialog<String>(
        context: context,
        barrierDismissible: false,
        builder: (_) => FigurePanels(
            api: api,
            project: id!,
            initial: record['id'], studio:true,english:widget.english,
            records: _project!['results'],
            assets: _project!['assets'],
            methods: _methods));
    if (mounted && path != null) {
      setState(() => _notice = '多子图已保存到 $path');
    }
  }

  Future<bool> _publish(Map<String, dynamic> record,
      {bool guided = false}) async {
    final asset=_source(record['asset']);
    if(_independent&&!guided&&asset!=null){
      await _launch('publication',asset,parent:record,
        extra:{'history':_project?['results']??const [],'methods':_methods});
      return true;
    }
    final file = await _toolDialog<String>(
        context: context,
        builder: (_) => PublicationDialog(
            api: api, studio:true,english:widget.english,
            project: id!,
            record: record,
            records: guided ? const [] : _project?['results'] as List? ?? [],
            methods: _methods));
    if (!mounted || file == null) return false;
    setState(() => _notice = '图表包已保存到 $file');
    if (_project?['tutorial'] != null) {
      final updated = await api.getJson('$base/project?id=$id');
      if (mounted && updated['id'] == id)
        setState(() => _project!['tutorial'] = updated['tutorial']);
    }
    return true;
  }

  Future<void> _colorimetry(Map asset, [Map? previous]) async {
    if (isReflectanceSource(asset)) throw const FormatException(reflectionWarning);
    final project=id!;
    final saved=await _toolDialog<Map<String,dynamic>>(context:context,barrierDismissible:false,
      builder:(_)=>ColorimetryDialog(api:api,project:project,asset:asset,previous:previous));
    if(!mounted||saved==null||project!=id)return;
    await _pick(project);
    if(mounted&&id==project)setState(()=>_showResult(saved));
  }

  Future<void> _absorptionBands(Map record) async {
    final project=id!;
    final saved=await _toolDialog<Map<String,dynamic>>(context:context,barrierDismissible:false,
      builder:(_)=>AbsorptionBandDialog(api:api,project:project,record:record));
    if(!mounted||saved==null||project!=id)return;
    await _pick(project);
    if(mounted&&id==project)setState(()=>_showResult(saved));
  }

  Future<void> _microscopy(Map record) async {
    final project=id!;
    final source=await api.postJson(microPath,{'project':project,'asset':record['asset'],'action':'image'});
    if(!mounted||project!=id)return;
    final asset=_source(record['asset']);
    if(_independent&&asset!=null)return _launch('micro',asset,parent:record,extra:{'source':source});
    final saved=await _toolDialog<Map<String,dynamic>>(context:context,barrierDismissible:false,
      builder:(_)=>MicroscopyDialog(api:api,project:project,english:widget.english,record:record,source:source));
    if(!mounted||saved==null||project!=id)return;
    await _pick(project);
    if(mounted&&id==project)setState(()=>_showResult(saved));
  }

  Future<void> _gsas(Map asset) async {
    final project=id!;
    final tables=(_project!['assets'] as List).where((a)=>a['kind']=='table'&&a['suffix']=='.csv').toList();
    final saved=await showDialog<Map<String,dynamic>>(context:context,barrierDismissible:false,
      builder:(_)=>GsasExchangeDialog(api:api,project:project,asset:asset,tables:tables,
        refinementFiles:(_project!['assets'] as List).where((a)=>a['kind']=='gsas_cif').toList()));
    if(!mounted||saved==null||id!=project)return;
    await _pick(project);
    if(mounted&&id==project)setState(()=>_showResult(saved));
  }

  Future<void> _lineWidth(Map asset,String operation,[Map? parent]) async {
    final project=id!;
    final catalog=operation==widthSample?await api.postJson(widthPath,{'action':'standards'}):{'items':[]};
    if(!mounted||id!=project)return;
    final fits=(_project!['results'] as List).where((v)=>v['asset']==asset['id']&&v['operation']=='fit').toList();
    final saved=await _toolDialog<Map<String,dynamic>>(context:context,barrierDismissible:false,
      builder:(_)=>WidthDialog(api:api,project:project,asset:asset,operation:operation,
        standards:catalog['items'] as List,fits:fits,parent:parent));
    if(!mounted||saved==null||id!=project)return;
    await _pick(project);
    if(mounted&&id==project)setState(()=>_showResult(saved));
  }

  Future<void> _refine(Map asset,[Map? parent]) async {
    final project=id!;
    final previous=parent?['operation']=='cell_refine'?parent:null;
    Map? source=parent?['operation']=='multiphase'?parent:null;
    if(previous!=null&&asset['kind']=='xrd'){
      final key=previous['params']['source_result'];
      source=await api.getJson('$base/project/result?id=$project&result=$key');
    }
    if(!mounted||id!=project)return;
    final saved=await showDialog<Map<String,dynamic>>(context:context,barrierDismissible:false,
      builder:(_)=>CellRefineDialog(api:api,project:project,asset:asset,source:source,previous:previous));
    if(!mounted||saved==null||id!=project)return;
    await _pick(project);
    if(mounted)setState(()=>_showResult(saved));
  }

  Future<void> _phases(Map asset,{Map? previous,bool annotate=false})async{
    final project=id!;
    Map? options;
    if(annotate){
      final labels=await _toolDialog<List<int>>(context:context,builder:(_)=>TickSelector(data:previous!['data']));
      if(labels!=null)options={'labels':labels};
    }else{
      final catalog=await api.getJson('$base/project/catalog');
      if(!mounted)return;
      if(_independent)return _launch('xrd',asset,parent:previous,extra:{'catalog':catalog['items']});
      options=await _toolDialog<Map>(context:context,barrierDismissible:false,builder:(_)=>PhasesDialog(
        api:api,asset:asset,english:widget.english,catalog:(catalog['items'] as List)
          .where((a)=>widget.practice==null||a['project']==project).toList(),previous:previous));
    }
    if(!mounted||id!=project||options==null)return;
    final saved=await api.postJson('$base/project/analyze',{
      'project':project,'asset':asset['id'],'operation':'multiphase','options':options,
      if(previous!=null)'parent':previous['id']
    });
    if(!mounted||id!=project)return;
    await _pick(project);
    if(mounted)setState(()=>_showResult(saved));
  }

  Future<void> _difference(Map record) async {
    final project = id!;
    final options = await _toolDialog<Map<String, dynamic>>(
        context: context, builder: (_) => XrdDifferenceDialog(
          lo:record['params']?['lo'] as num?,hi:record['params']?['hi'] as num?));
    if (!mounted || options == null) return;
    final reply = await api.postJson('$base/project/analyze', {
      'project': project,
      'asset': record['asset'],
      'parent': record['id'],
      'operation': 'difference',
      'options': options,
    }) as Map<String, dynamic>;
    if (!mounted || id != project) return;
    await _pick(project);
    if (mounted) setState(() => _showResult(reply));
  }

  Widget _resultView(Map<String, dynamic> record) {
    final data = record['data'] as Map<String, dynamic>;
    final trace = record['params']?['provenance'];
    final asset = (_project?['assets'] as List? ?? [])
        .cast<Map<String, dynamic>>()
        .where((a) => a['id'] == record['asset'])
        .firstOrNull;
    final changes = trace?['changes'] as Map?;
    final model = data[quantitationOp];
    final calibration = model ?? data[plsOp];
    final reconstruction = model?['reconstruction'];
    final versions = versionChoices(record, _project?['results'] ?? const []);
    final savedMethod = record['operation'];
    final refinement = savedMethod == 'gsas_refine';
    final study = refinement || researchLabels.containsKey(savedMethod);
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(data['summary'].toString(),
          style: Theme.of(context).textTheme.titleSmall),
      if (study)
        Wrap(spacing: 6, runSpacing: 4, children: [
          if (widget.studio == null) FilledButton.tonalIcon(
            key: const Key('study-publish'),
            onPressed: _busy ? null : () => _work(() => _publish(record)),
            icon: const Icon(Icons.print_outlined),
            label: Text(_t('出版图表', 'Publication')),
          ),
          if (asset != null)
            OutlinedButton.icon(
              key: const Key('study-adjust'),
              onPressed: _busy ? null : () => _work(() => refinement
                  ? _openRefinement(asset, previous: record)
                  : _analyze(asset, savedMethod, parent: record)),
              icon: const Icon(Icons.tune),
              label: Text(refinement ? _t('复核精修设置', 'Review refinement')
                  : _t('复核参数与另存', 'Review and revise')),
            ),
          if (researchTemplates.contains(savedMethod))
            TextButton.icon(
              key: const Key('study-template'),
              onPressed: _busy ? null : () => _work(() => _saveTemplate(record)),
              icon: const Icon(Icons.bookmark_add_outlined),
              label: Text(_t('保存模板', 'Save template')),
            ),
        ]),
      if (versions.isNotEmpty)
        TextButton.icon(
            onPressed: _busy ? null : () => showDialog<void>(
                context: context,
                builder: (_) => ResultDiffDialog(api: api, current: record,
                    choices: versions, labels: parameterNames)),
            icon: const Icon(Icons.compare_arrows),
            label: const Text('查看版本差异')),
      if (trace?['sheet_reference'] case final Map source)
        TextButton.icon(
            onPressed: _busy ? null : () => _work(() => _readResult(source['result'])),
            icon: const Icon(Icons.history),
            label: Text('查看重算前的来源结果 v${source["version"] ?? "?"}')),
      if (trace?['parent'] != null)
        Wrap(crossAxisAlignment: WrapCrossAlignment.center, children: [
          TextButton.icon(
              icon: const Icon(Icons.history),
              label: Text(
                  '查看父结果 ${_methods[trace["parent_method"]] ?? ""} ${trace["parent_version"] == null ? "" : "v${trace["parent_version"]}"}'),
              onPressed: _busy
                  ? null
                  : () => _work(() => _readResult(trace['parent']))),
          if (changes != null && changes.isNotEmpty)
            ExpansionTile(tilePadding:EdgeInsets.zero,title:Text(widget.english?'Parameter changes':'参数变更 · ${changes.length}'),
              children:[for(final item in changes.entries)
                StudioValue(parameterNames[item.key]??item.key,
                  '${item.value[0]??"—"} → ${item.value[1]??"—"}')])
        ]),
      if (trace != null)
        ExpansionTile(
          title:
              Text('结果 v${trace['version']} · ${trace['inputs'][0]['name']}'),
          subtitle: const Text('输入文件、测量条件与计算参数'),
          children: [
            SelectableText(
                const JsonEncoder.withIndent('  ').convert(record['params']))
          ],
        ),
      if (record['operation'] != seriesTrendOp && (data['series'] == null || data[beamCorrectionOp] != null ||
          data['spectral_view'] != null || data['preprocessing'] != null ||
          data['sheet_plot'] == true))
        for (final warning in data['warnings'] as List? ?? [])
          Text('需复核 · $warning',
              style: TextStyle(color: Theme.of(context).colorScheme.error)),
      if (data['paper_table'] case final Map table) ...[
        if (table['note'] != '') SelectableText(table['note']),
        ExpansionTile(title: const Text('各行来源'), children: [
          for (final s in table['sources'])
            ListTile(
                title: Text(
                    "${s['label']} · 第 ${s['first']}–${s['first'] + s['count'] - 1} 行"),
                subtitle: Text([
                  if (s['sample'] != null) s['sample'],
                  s['filename'] ?? s['name'],
                  "v${s['version']}"
                ].join(' · ')),
                onTap: _busy ||
                        (s['project'] ?? record['params']?['source_projects']?[s['result']] ?? id) != id
                    ? null : () => _work(() => _readResult(s['result'])))
        ])
      ],
      if(record['operation']==gemReportOp)
        Align(alignment:Alignment.centerLeft,child:OutlinedButton.icon(
          onPressed:_busy?null:()=>_work(()=>_gemReport(record)),icon:const Icon(Icons.compare_outlined),
          label:const Text('修改联合对照'))),
      if(asset!=null&&record['operation']==colorOp)
        Align(alignment:Alignment.centerLeft,child:OutlinedButton.icon(
          onPressed:_busy?null:()=>_work(()=>_colorimetry(asset,record)),icon:const Icon(Icons.palette_outlined),
          label:const Text('修改色度条件'))),
      if(record['operation']=='absorption'||record['operation']==bandOp)
        Align(alignment:Alignment.centerLeft,child:OutlinedButton.icon(
          onPressed:_busy?null:()=>_work(()=>_absorptionBands(record)),icon:const Icon(Icons.area_chart_outlined),
          label:Text(record['operation']==bandOp?'调整吸收窗口':'吸收带与特征窗口'))),
      if(data['photo_preview']!=null||data['microscopy']!=null)
        Align(alignment:Alignment.centerLeft,child:OutlinedButton.icon(
          onPressed:_busy?null:()=>_work(()=>_microscopy(record)),icon:const Icon(Icons.straighten),
          label:Text(data['microscopy']==null?'显微标尺与测量':'编辑显微测量'))),
      if (data['photo_preview'] != null)
        Image.memory(base64Decode(data['photo_preview'] as String),
            height: 240, fit: BoxFit.contain),
      if (data['difference'] != null)
        Padding(
            padding: const EdgeInsets.only(bottom: 6),
            child: Text('差值仅供目视比较，不是精修结果，不能用于物相定量分析。查看方法与限制请展开结果参数。',
                key: const Key('xrd-difference-note'),
                style: TextStyle(color: Theme.of(context).colorScheme.error))),
      if (data['joint_fit'] case final List parts)
        ExpansionTile(title:const Text('区段与单次拟合来源'),children:[
          for(final part in parts)
            ListTile(title:Text('${part["sample"]} · ${part["name"]} · v${part["version"]}'),
              subtitle:Text('${part["lo"]}–${part["hi"]} · RMSE ${(part["rmse"] as num).toStringAsPrecision(5)}'),
              onTap:_busy?null:()=>_work(()async{
                if(id!=part['project'])await _pick(part['project']);
                if(mounted)await _readResult(part['result']);
              }))
        ]),
      if(data['spectral_stats']?['mode']=='pca')
        MatrixView(key:ValueKey(('matrix', record['id'])),info:data['spectral_stats']),
      if (data['evidence'] case final Map evidence)
        SelectableText('参考来源  ${evidence["citation"]}\n参考条件  ${evidence["conditions"]}'),
      if(data['projection']!=null && asset!=null)
        TextButton.icon(onPressed:_busy?null:()=>_work(()=>_crystalView(asset,record)),
          icon:const Icon(Icons.threed_rotation),label:Text(record['operation']=='crystal_view'
              ? (widget.english ? 'Adjust cell view' : '调整晶胞视角')
              : (widget.english ? 'Rotate structures together' : '结构同步旋转'))),
      if (data['section']?['neighbors'] case final List neighbors)
        Neighbors(rows:neighbors),
      if(data['multiphase'] case final Map view)
        PhaseReadout(key:ValueKey(('phases', record['id'])),view:view),
      if(data['line_width']!=null) WidthSummary(data:data),
      if(data['cell_refinement'] case final Map fit) RefinedCell(fit:fit),
      if (record['operation'] == 'instrument_method')
        InstrumentMethodSummary(key: ValueKey(('instrument', record['id'])), api: api, record: record,
            english: widget.english,
            reconstruct: asset == null || _inLesson || _busy ? null : () =>
                _work(() => _analyze(asset, quantitationOp, instrument: record))),
      if (data[beamCorrectionOp] != null || data[quantitationOp] != null || data[plsOp] != null || data[vendorComparisonOp] != null ||
          data['gem_report']!=null || data['colorimetry']!=null || data['absorption_bands']!=null || data['microscopy']!=null || data['gsas_profile']!=null || data['line_width']!=null || data['cell_refinement']!=null || data['multiphase']!=null || data['section']!=null || data['evidence']!=null || data['spectral_stats']!=null || data['joint_fit']!=null || data['projection'] != null ||
          data['sheet_plot'] == true ||
          data['research'] != null || data['grid_plot'] != null || data['paper_table'] != null || data['preprocessing'] != null)
        ComparisonPreview(
            key: ValueKey(('figure', record['id'])),
            api: api,
            project: record['project'],
            result: record['id'],
            description: data['summary']),
      if (data['site_differences'] case final List differences)
        SiteDifferences(key: ValueKey(('sites', record['id'])),
            rows: differences, english: widget.english),
      if (data['grid_plot'] != null) GridReadout(grid: data['grid_plot']),
      if (data['metrics'] is Map && !const {quantitationOp, plsOp, vendorComparisonOp}.contains(record['operation']))
        SelectableText((data['metrics'] as Map)
            .entries
            .map((e) => '${e.key}: ${e.value}')
            .join(' · ')),
      if (data['fit_diagnostics'] case final Map stats) FitDiagnostics(stats:stats),
      if (data['statistics'] != null) StatisticsView(rows: data['statistics']),
      if (record['operation']=='extension') ...[
        ComparisonPreview(key:ValueKey(('extension', record['id'])),api:api,project:record['project'],
          result:record['id'],description:'扩展分析 · 出版预览'),
        ExpansionTile(title:const Text('扩展结果与版本'), children:[
          SelectableText("${record['params']['id']} · v${record['params']['version']} · ${record['params']['digest']}"),
          RecordTable(rows:(data['rows'] as List).take(100).toList()),
          if (data['rows'].length>100) const Text('此处显示前 100 行，完整记录可在结果文件中查看。'),
        ]),
        if (const {'parser','algorithm','export'}.contains(record['params']['kind']))
          OutlinedButton.icon(onPressed:_busy?null:()=>_work(()=>_extensionOutput(record)),
            icon:const Icon(Icons.file_download_outlined),label:Text(record['params']['kind']=='export'
              ? '按扩展格式导出' : '另存派生曲线')),
      ] else if (const {'contrast', 'baselines'}.contains(record['operation']) &&
          data['series'] != null) ...[
        if (data['spectral_view'] != null)
          ComparisonPreview(
              key: ValueKey(('comparison', record['id'])),
              api: api,
              project: record['project'],
              result: record['id'],
              spectra: true)
        else
          PeakReview(key: ValueKey(('statistics', record['id'])), data: {...data, 'rows': []}),
        if (record['operation'] == 'baselines') ...[
          const Text('选择处理方式生成独立峰表，保留本次比较记录。'),
          Wrap(spacing: 8, children: [
            for (final method in const {
              'none': '不扣基线',
              'linear': '线性基线',
              'asls': 'AsLS',
              'snip': 'SNIP'
            }.entries)
              if (data['baseline_counts'][method.key] != null)
                OutlinedButton(
                    onPressed: _busy
                        ? null
                        : () => _work(() => _derivePeaks(record, method.key)),
                    child: Text(
                        '${method.value} · ${data["baseline_counts"][method.key]} 峰'))
          ]),
          ExpansionTile(
              title: const Text('各方法峰表'),
              children: [RecordTable(rows: data['rows'])])
        ] else
          ExpansionTile(
              title: const Text('原始读数与排除记录'),
              children: [StatisticsView(rows: data['rows'])]),
      ] else if (record['operation'] == seriesTrendOp)
        SeriesTrendView(key: ValueKey((seriesTrendOp, record['id'])), data: data, english: widget.english)
      else if (record['operation'] == beamCorrectionOp)
        BeamSummary(key: ValueKey((beamCorrectionOp, record['id'])), data: data, english: widget.english)
      else if (data['preprocessing'] != null) ...[
        Text('处理参数、尖峰候选与逐点结果已归档。调整参数可从原谱生成新版本。')
      ] else if (record['operation'] != 'absorption' &&
          data['sheet_plot'] != true &&
          data['series'] is List &&
          (data['series'] as List).isNotEmpty)
        PeakReview(key: ValueKey(('peaks', record['id'])), data: data)
      else if (record['operation'] == 'absorption')
        PeakReview(key: ValueKey(('absorption', record['id'])), data: {...data, 'rows': []})
      else if (record['operation'] == vendorComparisonOp)
        VendorComparisonResult(key: ValueKey(('vendor', record['id'])), api: api, record: record,
            english: widget.english, source: (key) => _work(() => _readResult(key)))
      else if (record['operation'] == plsOp)
        PlsResults(key: ValueKey(('pls', record['id'])), data: data, english: widget.english)
      else if (record['operation'] == quantitationOp)
        QuantitationTable(key: ValueKey((quantitationOp, record['id'])), data: data,
            unit: record['params']['unit'], english: widget.english)
      else if (data['rows'] is List)
        RecordTable(
            key: ValueKey(('table', record['id'])),
            rows: data['rows'],
            columnLabel: data['spectral_stats'] != null || data['scan'] != null ||
                    data['absorption_bands'] != null
                ? peakWidthLabel
                : null),
      Wrap(spacing: 8, children: [
        if (record['operation'] == seriesTrendOp && (data[seriesTrendOp]?['valid'] ?? 0) >= 2)
          FilledButton.tonalIcon(
              onPressed: _busy ? null : () => _work(() => _deriveSeriesOutput(record)),
              icon: const Icon(Icons.table_chart_outlined),
              label: Text(widget.english ? 'Create per-frame table' : '生成逐帧数据表')),
        if (data[beamCorrectionOp]?['can_derive'] == true)
          FilledButton.tonalIcon(
              onPressed: _busy ? null : () => _work(() => _deriveSeriesOutput(record)),
              icon: const Icon(Icons.add_chart_outlined),
              label: Text(widget.english ? 'Create derived spectrum' : '生成派生谱')),
        if (reconstruction?['method_result'] case final String methodId)
          TextButton.icon(
              onPressed: _busy ? null : () => _work(() => _readResult(methodId)),
              icon: const Icon(Icons.description_outlined),
              label: Text(widget.english ? 'Open instrument method' : '查看仪器方法档案')),
        if (asset != null && record['operation'] == quantitationOp && !_inLesson &&
            (reconstruction == null || reconstruction['status'] == 'pass' &&
                model['qc_status'] == 'pass'))
          FilledButton.tonalIcon(
              onPressed: _busy ? null : () => _work(() =>
                  _analyze(asset, quantitationOp, parent: record, locked: true)),
              icon: const Icon(Icons.lock_outline),
              label: Text(widget.english ? 'Predict with saved calibration' : '沿用线性外标预测')),
        if (calibration?['source']?['result'] case final String source)
          TextButton.icon(
              onPressed: _busy ? null : () => _work(() => _readResult(source)),
              icon: const Icon(Icons.history),
              label: Text(widget.english ? 'Open calibration source'
                  : record['operation'] == plsOp ? '返回 PLS1 来源结果' : '返回外标来源结果')),
        if (calibration?['source']?['origin'] case final String origin
            when origin != calibration['source']['result'])
          TextButton.icon(
              onPressed: _busy ? null : () => _work(() => _readResult(origin)),
              icon: const Icon(Icons.account_tree_outlined),
              label: Text(widget.english ? 'Open original calibration' : '查看首次标定')),
        if (asset != null && record['operation'] == plsOp)
          FilledButton.tonalIcon(
              onPressed: _busy ? null : () => _work(() =>
                  _analyze(asset, plsOp, parent: record, locked: true)),
              icon: const Icon(Icons.lock_outline),
              label: Text(widget.english ? 'Predict with saved model' : '沿用已保存模型预测')),
        if (const {quantitationOp, plsOp}.contains(record['operation']))
          FilledButton.tonalIcon(
              onPressed: _busy ? null : () => _work(() => _compareVendor(record)),
              icon: const Icon(Icons.compare_arrows),
              label: Text(widget.english ? 'Compare vendor results' : '厂商结果对照')),
        if (const {quantitationOp, plsOp}.contains(record['operation']))
          TextButton.icon(
              onPressed: _busy ? null : () => _toolDialog<void>(context: context,
                  builder: (_) => DriftDialog(api: api, record: record, english: widget.english)),
              icon: const Icon(Icons.trending_up),
              label: Text(widget.english ? 'QC drift' : '质控漂移')),
        if (record['operation']=='preprocess' && asset!=null)
          TextButton.icon(onPressed:_busy?null:()=>_work(()=>_compareMethods(record,asset)),
            icon:const Icon(Icons.stacked_line_chart),label:const Text('对照处理方案')),
        if (record['operation']=='spectral_stats'&&asset!=null)
          TextButton.icon(onPressed:_busy?null:()=>_work(()=>_editStats(record,asset)),
            icon:const Icon(Icons.analytics_outlined),label:Text(record['params']['mode']=='methods'?'调整方案对照':'编辑光谱统计')),
        if (const {'fit','joint_fit'}.contains(record['operation']))
          TextButton.icon(onPressed:_busy?null:()=>_work(()=>_jointFit(record)),
            icon:const Icon(Icons.stacked_line_chart),
            label:Text(record['operation']=='fit'?'分区与跨样品联合拟合':'编辑联合拟合')),
        if (asset!=null && record['operation']=='preprocess' && record['params']['derivative']==0)
          for(final op in const ['peaks','fit'])
            TextButton.icon(
              onPressed:_busy?null:()=>_work(()=>_analyze(asset,op,parent:record)),
              icon: Icon(op=='peaks'?Icons.show_chart:Icons.multiline_chart),
              label:Text('用处理谱${_methods[op]}')),
        if (record['operation'] == 'peaks' && data['prepared_signal']!=true)
          TextButton.icon(
              onPressed: _busy ? null : () => _work(() => _derivePeaks(record)),
              icon: const Icon(Icons.multiline_chart),
              label: const Text('比较基线')),
        if(asset!=null&&(record['operation']==widthStandard||record['operation']==widthSample||
            record['operation']=='fit'&&asset['kind']=='xrd'))
          TextButton(onPressed:_busy?null:()=>_work(()=>_lineWidth(asset,
            record['operation']==widthStandard?widthStandard:widthSample,record)),
            child:Text(record['operation']=='fit'?'晶粒尺寸与微应变':'修改展宽方案')),
        if(asset!=null&&const {'cell_refine','multiphase'}.contains(record['operation']))
          TextButton(onPressed:_busy?null:()=>_work(()=>_refine(asset,record)),
            child:Text(record['operation']=='cell_refine'?'修改精修方案':'晶胞参数精修')),
        if(record['operation']=='multiphase'&&asset!=null)...[
          TextButton(onPressed:_busy?null:()=>_work(()=>_phases(asset,previous:record)),child:const Text('修改相与仪器参数')),
          TextButton(onPressed:_busy?null:()=>_work(()=>_phases(asset,previous:record,annotate:true)),child:const Text('标注 hkl'))
        ],
        if (record['operation'] == 'compare')
          TextButton.icon(
              key: const Key('xrd-difference-action'),
              onPressed: _busy ? null : () => _work(() => _difference(record)),
              icon: const Icon(Icons.show_chart),
              label: const Text('生成 XRD 差值图')),
        if (const {'peaks', 'fit'}.contains(record['operation']) &&
            const {'raman','ir','uvvis'}.contains(asset?['kind']))
          TextButton.icon(
              onPressed: _busy ? null : () => _work(()=>_peakLibrary(record,asset!['kind'])),
              icon: const Icon(Icons.library_books_outlined),
              label: const Text('自建特征峰库')),
        if (const {'peaks', 'fit'}.contains(record['operation']) &&
            (_project?['assets'] as List? ?? [])
                .any((a) => a['id'] == record['asset'] && a['kind'] == 'raman'))
          TextButton.icon(
              onPressed: _busy
                  ? null
                  : () => showDialog<void>(
                      context: context,
                      builder: (_) => ReferenceDialog(
                          api: api, project: id!, result: record['id'], english: widget.english,
                          sample: sampleTitle, digest: record['params']?['provenance']?['output_sha256'])),
              icon: const Icon(Icons.manage_search),
              label: const Text('RRUFF 峰位证据')),
        if (const {'peaks', 'fit', 'absorption', 'simulate', 'cell', 'sites', 'preprocess'}
            .contains(record['operation']))
          TextButton.icon(
              onPressed:
                  _busy ? null : () => _work(() => _saveTemplate(record)),
              icon: const Icon(Icons.bookmark_add_outlined),
              label: const Text('保存模板')),
        if (!study && canPublish(record))
        FilledButton.tonalIcon(
            onPressed: _busy ? null : () => _work(() => _publish(record)),
            icon: const Icon(Icons.print_outlined),
            label: const Text('出版图表')),
        if(record['operation']=='section'&&asset!=null)
          TextButton.icon(onPressed:_busy?null:()=>_work(()=>_section(asset,record)),icon:const Icon(Icons.tune),label:const Text('修改切片与原子选择')),
        if(record['operation']=='lattice'&&asset!=null)
          TextButton.icon(onPressed:_busy?null:()=>_work(()=>_lattice(asset,record)),icon:const Icon(Icons.tune),label:const Text('修改晶面与晶向')),
        if (!const {beamCorrectionOp, vendorComparisonOp, seriesTrendOp}.contains(record['operation']) &&
            data['rows'] is List && (data['rows'] as List).isNotEmpty)
          FilledButton.tonalIcon(
              onPressed: _busy ? null : () => _work(() => _paperTable(record)),
              icon: const Icon(Icons.table_rows_outlined),
              label: Text(
                  record['operation'] == 'paper_table' ? '编辑三线表' : '论文三线表')),
        if (canPublish(record, panels: true))
        FilledButton.tonalIcon(
            onPressed: _busy
                ? null
                : () => _work(()=>_panels(record)),
            icon: const Icon(Icons.dashboard_customize_outlined),
            label: const Text('多子图排版')),
        if (asset != null && (reconstruction == null || record['params']?['method_result'] != null) &&
            const {'peaks', 'fit', 'simulate', 'baselines', 'sheet_grid', 'preprocess', 'spectral_map', beamCorrectionOp, seriesTrendOp, quantitationOp, plsOp}
                .contains(record['operation']))
          TextButton.icon(
              onPressed: _busy
                  ? null
                  : () => _work(() =>
                      _analyze(asset, record['operation'], parent: record)),
              icon: const Icon(Icons.tune),
              label: Text(reconstruction != null
                  ? (widget.english ? 'Edit samples and rebuild' : '调整样品并重建外标')
                  : const {quantitationOp, plsOp}.contains(record['operation'])
                  ? (widget.english ? 'Edit and refit' : '调整参数并重新拟合')
                  : record['operation'] == seriesTrendOp && widget.english
                      ? 'Recalculate as a new version' : '调整参数生成新版本')),
        if (!study && !const {'instrument_method', vendorComparisonOp, beamCorrectionOp, seriesTrendOp, quantitationOp, plsOp}.contains(record['operation']))
        TextButton.icon(
            onPressed: _busy ? null : () => _work(() => _repeat(record)),
            icon: const Icon(Icons.replay),
            label: const Text('按原参数复算')),
        for (final kind in ['csv', 'json'])
          TextButton.icon(
              onPressed: _busy ? null : () => _work(() => _export(kind)),
              icon: const Icon(Icons.download_outlined),
              label: Text(record['operation'] == beamCorrectionOp && kind == 'csv'
                  ? (widget.english ? 'Export point-by-point CSV' : '导出逐点 CSV')
                  : record['operation'] == seriesTrendOp && kind == 'csv'
                      ? (widget.english ? 'Export per-frame CSV' : '导出逐帧 CSV')
                      : '导出结果 ' + kind.toUpperCase())),
      ]),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final assets =
        (_project?['assets'] as List? ?? []).cast<Map<String, dynamic>>();
    final records = _project?['results'] as List? ?? [];
    final active = assets.where((a) => a['id'] == _assetId).firstOrNull;
    if(_announcedKind!=active?['kind']){
      _announcedKind=active?['kind'];
      WidgetsBinding.instance.addPostFrameCallback((_){
        if(mounted)widget.onKind?.call(_announcedKind);
      });
    }
    final meta = active?['metadata'] as Map?;
    final origin = meta?['derivation'] as Map?;
    final corrected = origin?['method'] == beamCorrectionOp;
    String? sourceLabel(Map? derivation) {
      if (derivation?['method'] == beamCorrectionOp) return widget.english ? 'Corrected spectrum' : '校正派生谱';
      if (derivation?['method'] == seriesTrendOp) return widget.english ? 'Per-frame table' : '逐帧派生表';
      return null;
    }
    final derivedLabel = sourceLabel(origin);
    final currentDocument = layout.find(layout.active);
    final cond = meta?['conditions'] as Map? ?? {};
    final channels = meta?['channels'] as List? ?? [];
    final params = _result?['params'] as Map? ?? {};
    final index = params['channel'] as int?;
    final trace = params['provenance'];
    final title = [
      if (id != null) _project!['name'],
      if (active != null) ...[
        if (derivedLabel != null) derivedLabel,
        '测点 ${pointOf(active)}',
        '测次 ${runOf(active)}',
        _kinds[active['kind']]??active['kind'],
        active['name'],
        if (index != null && index >= 0 && index < channels.length)
          '通道 ${index + 1} · ${channels[index]}',
        if (meta?['axis'] != null) meta!['axis'],
        if (cond['intensity_unit'] != null) cond['intensity_unit'],
        if (trace != null)
          '${_methods[_result!["operation"]]} v${trace["version"]}',
      ]
    ].join('  /  ');
    final tree = SampleTree(
        key: ValueKey(id),
        assets: assets,
        records: records,
        current: _assetId,
        result: _result?['id'],
        methods: _methods,
        busy: _busy,
        select: (v) => setState(() => _selectSource(v)),
        open: (v) => _work(() => _readResult(v)));
    final info =
        Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      if (origin != null && origin['method'] == seriesTrendOp) ...[
        Text('${derivedLabel!} · v${origin["version"]}', style: Theme.of(context).textTheme.titleSmall),
        SelectableText('${origin["metric"]} · ${origin["scope"]}\n'
            '${widget.english ? "Source" : "原件"} SHA-256 ${origin["source_sha256"]}'),
        TextButton.icon(
            onPressed: _busy || !records.any((r) => r['id'] == origin['result'])
                ? null : () => _work(() => _readResult(origin['result'])),
            icon: const Icon(Icons.history),
            label: Text(widget.english ? 'Open source trend' : '返回序列趋势')),
        TextButton.icon(
            onPressed: _busy || !assets.any((a) => a['id'] == origin['source'])
                ? null : () => setState(() => _selectSource(origin['source'])),
            icon: const Icon(Icons.open_in_new),
            label: Text(widget.english ? 'Open source spectrum' : '查看原始序列')),
      ],
      if (corrected && origin != null && derivedLabel != null) ...[
        Text(derivedLabel, style: Theme.of(context).textTheme.titleSmall),
        SelectableText('${origin["mode"]} · ${origin["unit"]} · ${origin["align"]}\n'
            '${origin["lo"]} – ${origin["hi"]} ${meta?["axis"] ?? ""}'),
        TextButton.icon(
            onPressed: _busy || !records.any((r) => r['id'] == origin['result'])
                ? null : () => _work(() => _readResult(origin['result'])),
            icon: const Icon(Icons.history),
            label: Text(widget.english ? 'Open correction result' : '查看校正结果')),
        BeamSources(data: origin, english: widget.english, open: _busy ? null : (key) {
          if (assets.any((a) => a['id'] == key)) setState(() => _selectSource(key));
        }),
        const SizedBox(height: 8),
      ],
      if (meta?['instrument_source'] case final Map source) ...[
        Text(widget.english ? 'Instrument folder' : '仪器目录接收',
            style: Theme.of(context).textTheme.titleSmall),
        SelectableText([
          source['mode'] == 'automatic'
              ? (widget.english ? 'Automatic' : '自动接收')
              : (widget.english ? 'Reviewed' : '手动核对'),
          source['received'], source['filename'],
          if (source['template'] != null) '${widget.english ? "Template" : "模板"} ${source["template"]}',
          'SHA-256 ${source["source_sha256"]}',
        ].join('\n')),
        if (source['acquisition'] case final Map receipt) ...[
          const SizedBox(height: 6),
          AcquisitionSummary(receipt: receipt, english: widget.english, archived: true),
          if (receipt['method_result'] case final String methodId)
            TextButton.icon(
                onPressed: _busy || !records.any((r) => r['id'] == methodId &&
                    r['operation'] == 'instrument_method') ? null : () => _work(() => _readResult(methodId)),
                icon: const Icon(Icons.description_outlined),
                label: Text(widget.english ? 'Open acquisition method' : '查看采集方法档案')),
        ],
        if (source['profile'] case final Map profile) ...[
          const SizedBox(height: 6),
          Text(widget.english ? 'Archived instrument profile' : '随原谱保存的仪器档案',
              style: Theme.of(context).textTheme.titleSmall),
          SelectableText([
            '${profile["label"]} · v${profile["revision"]}',
            '${widget.english ? "Vendor" : "厂商"} · ${profile["vendor"] ?? "—"}',
            '${widget.english ? "Model" : "型号"} · ${profile["model"] ?? "—"}',
            '${widget.english ? "Firmware" : "固件"} · ${profile["firmware"] ?? "—"}',
            '${widget.english ? "Software" : "软件"} · ${profile["software"] ?? "—"}',
          ].join('\n')),
          if (profile['latest'] case final Map latest) ...[
            Text(widget.english
                ? 'Historical check only. Status at acquisition is unknown.'
                : '以下为历史查询记录，不能据此确定采集时的状态。',
                style: Theme.of(context).textTheme.bodySmall),
            SelectableText([
              '${widget.english ? "Status" : "状态"} · ${latest["status"] ?? "—"}',
              '${widget.english ? "Checked" : "查询时间"} · ${latest["checked"] ?? "—"}',
              if (latest['message'] != null) latest['message'],
            ].join('\n')),
          ] else
            Text(widget.english ? 'No saved status check.' : '未保存状态查询记录。'),
        ],
        const SizedBox(height: 8),
      ],
      if (meta?['instrument_text'] case final Map instrumentText)
        InstrumentTextDetails(
          key: ValueKey(active?['id']),
          info: instrumentText,
          english: widget.english,
          selectedColumns: [
            for (final row in meta?['quality']?['channels'] as List? ?? const [])
              if (row['column'] case final int column) column,
          ],
        ),
      if (active?['review_jws'] == true) ...[
        Text(widget.english
            ? 'This archived JWS may have outdated axis or signal labels. Read the original again before analysis.'
            : '旧 JWS 的坐标或信号标记需要复核，请按原件重读后再分析。'),
        FilledButton.tonalIcon(
          onPressed: _busy ? null : () => _work(() => _rereadJws(active!)),
          icon: const Icon(Icons.history),
          label: Text(widget.english ? 'Read JWS again' : '按原件重读 JWS'),
        ),
      ],
      if (meta?['jws_reading'] case final Map reading)
        TextButton.icon(
          onPressed: _busy || !assets.any((a) => a['id'] == reading['source'])
              ? null : () => setState(() => _selectSource(reading['source'])),
          icon: const Icon(Icons.history),
          label: Text(widget.english ? 'View the previous JWS reading' : '查看重读前的 JWS 记录'),
        ),
      if (meta?['jws'] case final Map jws) ...[
        if (jws['container'] != null)
          SelectableText('${jws["container"]} · ${jws["version"]} · ${jws["instrument"]}'),
        SelectableText('${jws["container"] == "SPECIRM" ? "JRS" : "JWS"} · '
            '${jws["start"]} → ${jws["end"]} · ${jws["points"]} ${widget.english ? "points" : "点"}\n'
            '${jws["axis"] ?? ""} · '
            '${jws["grid"] == "X-Data" ? (widget.english ? "Native X-Data" : "原始逐点坐标 X-Data") : "${widget.english ? "Step" : "步长"} ${jws["step"]}"}'
            '${jws["derived_step"] == true ? (widget.english ? " (from endpoints)" : "（由端点计算）") : ""}'),
        for (final row in jws['signals'] as List)
          SelectableText('${widget.english ? "Channel" : "通道"} ${row["channel"] + 1} · '
              '${row["signal"] == "" ? (widget.english ? "Unknown" : "未知信号") : row["signal"]} · ${row["code"] ?? "—"}'),
        const SizedBox(height: 8),
      ],
      if (meta?['xlsx'] case final Map workbook)
        SelectableText(xlsxSource(workbook, widget.english)),
      if (active?['kind'] == 'gsas_cif')
        Text(_gsasCifHint(widget.english)),
      if (meta?['jcamp'] case final Map jcamp)
        JcampDetails(block: jcamp, english: widget.english),
      if (meta?['spc'] case final Map spc)
        SpcDetails(info: spc, english: widget.english),
      if (meta?['opus'] case final Map block)
        OpusDetails(block: block, english: widget.english),
      if (active != null && meta?['opus'] is Map && meta?['opus']?['history'] == null)
        TextButton.icon(
          icon: const Icon(Icons.history),
          label: Text(widget.english ? 'Read file history' : '从归档原件读取文件历史'),
          onPressed: _busy ? null : () => _work(() async {
            final project = id, selected = active['id'];
            final response = await api.postJson('$opusPath/history', {'project':project, 'asset':selected});
            if (!mounted || id != project || _assetId != selected) return;
            if (response['sha256'] != active['sha256']) throw const FormatException('原件摘要不一致。');
            await showDialog<void>(context: context, builder: (context) => AlertDialog(
              title: Text(widget.english ? 'OPUS file history' : 'OPUS 文件历史'),
              content: SizedBox(width: 540, child: SingleChildScrollView(child:
                response['history'] is Map
                  ? OpusHistory(history: response['history'], english: widget.english, expanded: true)
                  : Text(widget.english ? 'No supported history block found.' : '未找到可识别的文件历史块。'))),
              actions: [TextButton(onPressed: () => Navigator.pop(context),
                  child: Text(widget.english ? 'Close' : '关闭'))],
            ));
          }),
        ),
      if (meta?['sheet'] case final Map sheet)
        SelectableText(
            '派生表 · 来源 ${sheet["parent"]}\n原件 SHA-256 ${sheet["source_sha256"]}'),
      if (cond.isNotEmpty || params.isNotEmpty)
        ResultProperties(conditions:cond, params:params, operation:_result?['operation'],
            sourceKind: _source(_assetId)?['kind'],
            parameterDisplay: _result?['parameter_display'] as Map? ?? const {},
            conditionNames:conditionNames, parameterNames:parameterNames, english:widget.english),
      if (active != null) ...[
        const Divider(),
        SelectableText('${derivedLabel ?? "原件"} SHA-256\n${active["sha256"]}')
      ],
    ]);
    if (widget.studio != null) {
      return SnapshotWidget(
          controller: _orbitBackdrop,
          autoresize: true,
          mode: SnapshotMode.permissive,
          child: _studioWorkspace(assets, records, active, info, derivedLabel));
    }
    final embedded = widget.onOpenTool != null;
    final heading = Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        if (!embedded) const Text('样品与分析记录'),
        if (title.isNotEmpty)
          Tooltip(
              message: title,
              child: Text(title,
                  key: const Key('sample-context'),
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: Theme.of(context).textTheme.bodyMedium)),
        if (_busy) const LinearProgressIndicator()
      ]);
    final content = LayoutBuilder(builder: (context, box) {
            final wide = box.maxWidth >= 900 && !layout.hideTree;
            final side =
                box.maxWidth >= 1150 && active != null && !layout.hideInfo;
            final pinned = layout.find(layout.pinned);
            // Project-order numbers remain stable when a new file is imported
            // or a tab moves. Same-named files can have identical result versions.
            final sourceIndex = <String, int>{};
            final names = <String>{}, repeated = <String>{};
            for (final (i, asset) in assets.indexed) {
              sourceIndex[asset['id']] = i;
              if (!names.add(asset['name'])) repeated.add(asset['name']);
            }
            String label(OpenDocument doc) {
              final i = sourceIndex[doc.asset];
              final source = i == null ? null : assets[i];
              final filename = source?['name'] ?? '原件';
              final fileLabel = source != null && repeated.contains(filename)
                  ? '#${i! + 1} · ${pointOf(source)} · $filename'
                  : filename;
              final prefix = sourceLabel(source?['metadata']?['derivation']);
              final name = prefix != null ? '$prefix · $fileLabel' : fileLabel;
              final rec =
                  records.where((r) => r['id'] == doc.result).firstOrNull;
              if (rec == null) return name;
              return '$name · ${_methods[rec["operation"]] ?? rec["operation"]} v${rec["params"]?["provenance"]?["version"] ?? "?"}';
            }

            final controls =
                Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              if (embedded) const SizedBox(height: 12),
              if (!embedded || _projects.isNotEmpty) ExpansionTile(
                  title: const Text('示例与操作指南'),
                  initiallyExpanded: _projects.isEmpty && !_busy,
                  children: [
                    const Text('首次打开将创建合成教学样品，之后继续最近的同类示例。可随时退出并保留步骤。'),
                    Wrap(spacing: 8, children: [
                      for (final entry in tutorialTitles.entries)
                        OutlinedButton(
                            onPressed: _busy
                                ? null
                                : () => _work(() => _tutorial(entry.key)),
                            child: Text(entry.value))
                    ]),
                  ]),
              Wrap(
                  spacing: 8,
                  runSpacing: 6,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    SizedBox(
                        width: 205,
                        child: TextField(
                            controller: _name,
                            maxLength: 100,
                            decoration: const InputDecoration(
                                labelText: '新样品名称', counterText: ''),
                            onSubmitted: (_) => _work(_create))),
                    FilledButton(
                        onPressed: _busy ? null : () => _work(_create),
                        child: const Text('新建样品')),
                    if (_projects.isNotEmpty)
                      DropdownButton<String>(
                          value: id,
                          hint: const Text('选择样品'),
                          items: [
                            for (final p in _projects)
                              DropdownMenuItem(
                                  value: p['id'] as String,
                                  child: ConstrainedBox(
                                      constraints:
                                          const BoxConstraints(maxWidth: 180),
                                      child: Text(p['name'].toString(),
                                          overflow: TextOverflow.ellipsis)))
                          ],
                          onChanged: _busy
                              ? null
                              : (value) {
                                  if (value != null) _work(() => _pick(value));
                                }),
                  ]),
              if (assets.isNotEmpty)
                if (wide)
                  tree
                else
                  ExpansionTile(
                      title: Text('测点与测次 · ${assets.length} 个文件'),
                      children: [tree]),
            ]);
            final tools=<Widget>[
                    const Divider(),
                    if (jcampKinds.contains(_kind))
                      Text(jcampHint(widget.english), style: Theme.of(context).textTheme.bodySmall),
                    if (opusKinds.contains(_kind))
                      Text(_opusHint(widget.english), style: Theme.of(context).textTheme.bodySmall),
                    if (_kind == 'table')
                      Text(xlsxHint(widget.english), style: Theme.of(context).textTheme.bodySmall),
                    if (_kind == 'gsas_cif')
                      Text(_gsasCifHint(widget.english), style: Theme.of(context).textTheme.bodySmall),
                    if (_kind == 'xrd')
                      Text(_gsasImportHint, style: Theme.of(context).textTheme.bodySmall),
                    Wrap(
                        spacing: 8,
                        crossAxisAlignment: WrapCrossAlignment.center,
                        children: [
                          DropdownButton<String>(
                              value: _kind,
                              items: [
                                for (final e in _kinds.entries)
                                  DropdownMenuItem(
                                      value: e.key, child: Text(e.value))
                              ],
                              onChanged: _busy
                                  ? null
                                  : (value) {
                                      if (value != null)
                                        setState(() => _kind = value);
                                    }),
                          if (opusKinds.contains(_kind)) ...[
                            OutlinedButton.icon(
                                onPressed: _busy ? null : () => _work(() => _instruments(watch: true)),
                                icon: const Icon(Icons.folder_open_outlined),
                                label: Text(widget.english ? 'Watch instrument folder' : '监看仪器目录')),
                            OutlinedButton.icon(
                                onPressed: _busy ? null : () => _work(() => _instruments(watch: false)),
                                icon: const Icon(Icons.sensors_outlined),
                                label: Text(widget.english ? 'Instrument profiles and status' : '仪器档案与状态')),
                          ],
                          OutlinedButton.icon(
                              onPressed: _busy ? null : () => _work(_workflow),
                              icon: const Icon(Icons.account_tree_outlined),
                              label: const Text('科研工作流')),
                          OutlinedButton.icon(
                              onPressed: _busy ? null : () => _work(_assistant),
                              icon: const Icon(Icons.lightbulb_outline),
                              label: const Text('科研助手')),
                          OutlinedButton.icon(
                              onPressed: _busy ? null : () => _work(_extensions),
                              icon: const Icon(Icons.extension_outlined),
                              label: const Text('扩展管理')),
                          OutlinedButton.icon(
                              onPressed: _busy ? null : () => _work(_batch),
                              icon: const Icon(Icons.playlist_play),
                              label: const Text('批量分析')),
                          OutlinedButton.icon(
                              onPressed: _busy ? null : () => _work(_contrast),
                              icon: const Icon(Icons.compare_arrows),
                              label: const Text('样品对照')),
                          OutlinedButton.icon(
                              onPressed: _busy ? null : () => _work(_observe),
                              icon: const Icon(Icons.diamond_outlined),
                              label: const Text('宝石观察')),
                          OutlinedButton.icon(onPressed:_busy?null:()=>_work(()=>_gemReport()),
                              icon:const Icon(Icons.compare_outlined),label:const Text('宝石联合对照')),
                          OutlinedButton.icon(onPressed:_busy?null:()=>showDialog<void>(context:context,
                              builder:(_)=>GemLibraryDialog(api:api)),
                              icon:const Icon(Icons.library_books_outlined),label:const Text('宝石参考库')),
                          OutlinedButton.icon(
                              onPressed: _busy ? null : () => _work(_import),
                              icon: const Icon(Icons.note_add_outlined),
                              label: const Text('导入到样品')),
                          if (!embedded || active==null) OutlinedButton(
                              onPressed: _busy ||
                                      active == null ||
                                      !_openInWorkspace(active)
                                  ? null
                                  : () => _work(() => _open(active['id'])),
                              child: const Text('在工作区打开')),
                          if (origin != null && origin['method'] == seriesTrendOp)
                            OutlinedButton.icon(
                                onPressed: _busy || !records.any((r) => r['id'] == origin['result'])
                                    ? null : () => _work(() => _readResult(origin['result'])),
                                icon: const Icon(Icons.history),
                                label: Text(widget.english ? 'Open source trend' : '返回序列趋势')),
                          if (active != null && active['kind'] == 'table')
                            FilledButton.tonalIcon(
                                onPressed: _busy
                                    ? null
                                    : () => _work(() => _editSheet(active)),
                                icon: const Icon(Icons.table_chart_outlined),
                                label: const Text('编辑数据表')),
                          if(active?['kind']=='table')
                            OutlinedButton.icon(onPressed:_busy?null:()=>_work(()=>_lineWidth(active!,widthStandard)),
                              icon:const Icon(Icons.tune),label:const Text('仪器展宽校准')),
                          if(active?['kind']=='table')
                            OutlinedButton.icon(onPressed:_busy?null:()=>_work(()=>_lineWidth(active!,widthSample)),
                              icon:const Icon(Icons.grain),label:const Text('晶粒尺寸与微应变')),
                          if(active?['kind']=='table')
                            OutlinedButton.icon(onPressed:_busy?null:()=>_work(()=>_refine(active!)),
                              icon:const Icon(Icons.straighten),label:const Text('索引峰表精修')),
                          if (active != null && meta?['large'] != true && meta?['quality'] is Map &&
                              (meta?['instrument_text'] is Map || active['suffix'] == '.dpt'))
                            Tooltip(
                                message: widget.english
                                    ? 'One JDX file per mapped signal, CSV with source lines and JSON with provenance and gap handling'
                                    : '按归档选列分别写出 JDX，附原始行号 CSV、来源与缺失处理记录 JSON',
                                child: OutlinedButton.icon(
                                    onPressed: _busy ? null : () => _work(() => _exportSignals(active['id'])),
                                    icon: const Icon(Icons.file_download_outlined),
                                    label: Text(widget.english ? 'Export mapped signals (ZIP)' : '导出已选信号（ZIP）'))),
                          if (active != null && active['review_jws'] != true &&
                              const {'.jws', '.jrs'}.contains(active['suffix']))
                            Tooltip(
                                message: widget.english
                                    ? 'Original scan order, one JDX per channel, full CSV and source codes'
                                    : '按原始扫描方向逐通道写出 JDX，附全点 CSV、信号代码与来源清单',
                                child: OutlinedButton.icon(
                                    onPressed: _busy ? null : () => _work(() => _exportSignals(active['id'], jws: true)),
                                    icon: const Icon(Icons.folder_zip_outlined),
                                    label: Text(active['suffix'] == '.jrs'
                                        ? (widget.english ? 'Export all JRS channels (ZIP)' : '导出 JRS 全通道（ZIP）')
                                        : (widget.english ? 'Export all JWS channels (ZIP)' : '导出 JWS 全通道（ZIP）')))),
                          if (active != null && meta?['jcamp'] is Map)
                            Tooltip(
                                message: widget.english
                                    ? 'Current block only · Single-spectrum .jdx, point-by-point CSV, source and digest JSON'
                                    : '仅当前块 · 单谱 .jdx、逐点 CSV、来源与摘要 JSON',
                                child: OutlinedButton.icon(
                                    onPressed: _busy ? null : () => _work(() => _exportJcampBlock(active['id'])),
                                    icon: const Icon(Icons.folder_zip_outlined),
                                    label: Text(widget.english ? 'Export current JCAMP-DX block (ZIP)' : '导出当前 JCAMP-DX 谱块（ZIP）'))),
                          if (active != null && const {'ir', 'raman', 'uvvis'}.contains(active['kind'])) ...[
                            OutlinedButton.icon(
                                onPressed: _busy ? null : () => _work(() => _instrumentMethod(active)),
                                icon: const Icon(Icons.description_outlined),
                                label: Text(widget.english ? 'Instrument method record' : '仪器方法记录')),
                            if (hasSeriesTrend(meta))
                              OutlinedButton.icon(
                                  onPressed: _busy ? null : () => _work(() => _analyze(active, seriesTrendOp)),
                                  icon: const Icon(Icons.show_chart),
                                  label: Text(widget.english ? 'Series window trends' : '序列特征窗趋势')),
                            if (meta?['opus']?['series'] is Map)
                              OutlinedButton.icon(
                                  onPressed: _busy ? null : () => _work(() => _exportOpusSeries(active['id'])),
                                  icon: const Icon(Icons.folder_zip_outlined),
                                  label: Text(widget.english ? 'Export all frames in this OPUS block (ZIP)' : '导出所选 OPUS 块全部帧（ZIP）')),
                            if (meta?['spc'] != null || active['suffix']?.toString().toLowerCase() == '.spc')
                              OutlinedButton.icon(
                                  onPressed: _busy ? null : () => _work(() => _exportSpc(active['id'])),
                                  icon: const Icon(Icons.folder_zip_outlined),
                                  label: Text(widget.english ? 'Export all SPC spectra (ZIP)' : '导出全部 SPC 子谱（ZIP）')),
                            if (meta?['derivation'] == null)
                              OutlinedButton.icon(
                                  onPressed: _busy ? null : () => _work(() => _analyze(active, beamCorrectionOp)),
                                  icon: const Icon(Icons.compare_arrows),
                                  label: Text(widget.english ? 'Sample and reference correction' : '样品与参考校正')),
                            OutlinedButton.icon(
                                onPressed: _busy ? null : () => _work(() => _analyze(active, quantitationOp)),
                                icon: const Icon(Icons.science_outlined),
                                label: Text(widget.english ? 'Spectral quantitation' : '光谱定量')),
                            OutlinedButton.icon(
                                onPressed: _busy ? null : () => _work(() => _analyze(active, plsOp)),
                                icon: const Icon(Icons.scatter_plot_outlined),
                                label: Text(widget.english ? 'PLS1 calibration' : 'PLS1 多变量定量')),
                          ],
                          if (isReflectanceSource(active))
                            const Text(reflectionWarning),
                          if(active?['kind']=='uvvis')
                            OutlinedButton.icon(onPressed:_busy || isReflectanceSource(active)
                                ? null : ()=>_work(()=>_colorimetry(active!)),
                              icon:const Icon(Icons.palette_outlined),label:const Text('CIE 透射色度')),
                          if(active?['kind']=='xrd')
                            OutlinedButton.icon(onPressed:_busy?null:()=>_work(()=>_gsas(active!)),
                              icon:const Icon(Icons.swap_horiz),label:const Text('GSAS-II 交换')),
                          if(active?['kind']=='xrd')
                            OutlinedButton.icon(onPressed:_busy?null:()=>_work(()=>_phases(active!)),
                              icon:const Icon(Icons.stacked_line_chart),label:const Text('XRD 多相对照')),
                          if(active?['kind']=='structure')
                            FilledButton.tonalIcon(onPressed:_busy?null:()=>navigate('crystal'),
                              icon:const Icon(Icons.view_in_ar_outlined),label:Text(widget.english?'3D measurement':'三维测量')),
                          if(active?['kind']=='structure')
                            OutlinedButton.icon(onPressed:_busy?null:()=>_work(()=>_crystalView(active!)),
                              icon:const Icon(Icons.view_in_ar_outlined),label:const Text('晶胞视角')),
                          if(active?['kind']=='structure')
                            OutlinedButton.icon(onPressed:_busy?null:()=>_work(()=>_section(active!)),
                              icon:const Icon(Icons.layers_outlined),label:const Text('晶面切片与测量')),
                          if(active?['kind']=='structure')
                            OutlinedButton.icon(onPressed:_busy?null:()=>_work(()=>_lattice(active)),
                              icon:const Icon(Icons.architecture),label:const Text('晶胞几何')),
                          if (active?['kind']=='table')
                            OutlinedButton.icon(onPressed:_busy?null:()=>_work(()=>_analyze(active!,'spectral_map')),
                              icon:const Icon(Icons.grid_on),label:const Text('光谱面扫描')),
                          if (active != null && meta?['sheet'] != null)
                            for (final method in [
                              'sheet_plot',
                              'sheet_grid',
                              'sheet_table'
                            ])
                              OutlinedButton(
                                  onPressed: _busy
                                      ? null
                                      : () =>
                                          _work(() => _analyze(active, method)),
                                  child: Text(_methods[method]!)),
                        ]),
                    for (final asset
                        in assets.where((a) => a["id"] == _assetId))
                      if (asset['kind'] != 'gem')
                        ListTile(
                          dense: true,
                          contentPadding: EdgeInsets.zero,
                          title: Text(asset['name'].toString()),
                          subtitle: Text([
                            if (derivedLabel != null) derivedLabel,
                            _kinds[asset['kind']] ?? asset['kind'].toString()
                          ].join(' · ')),
                          onTap: _busy || !_openInWorkspace(asset)
                              ? null
                              : () => _work(() => _open(asset['id'] as String)),
                          trailing: const {'table', 'gsas_cif'}.contains(asset['kind']) ||
                                  asset['metadata']?['large'] == true
                              ? null
                              : PopupMenuButton<String>(
                                  enabled: !_busy,
                                  tooltip: '分析并记录',
                                  onSelected: (method) =>
                                      _work(() => _analyze(asset, method)),
                                  itemBuilder: (_) => [
                                    for (final method
                                        in asset['kind'] == 'structure'
                                            ? [
                                                'cell',
                                                'sites',
                                                'simulate',
                                                'compare'
                                              ]
                                            : [
                                                if (const {'ir', 'uvvis'}
                                                    .contains(asset['kind']))
                                                  'absorption',
                                                if (asset['kind'] != 'xrd') 'preprocess',
                                                if (const {'ir', 'raman', 'uvvis'}.contains(asset['kind']))
                                                  ...[
                                                    if (asset['metadata']?['derivation'] == null) beamCorrectionOp,
                                                    if (hasSeriesTrend(asset['metadata'])) seriesTrendOp,
                                                    quantitationOp, plsOp
                                                  ],
                                                'peaks',
                                                'baselines',
                                                'fit'
                                              ])
                                      PopupMenuItem(
                                          value: method,
                                          enabled: method != 'absorption' ||
                                              !isReflectanceSource(asset),
                                          child: Text(method == beamCorrectionOp && widget.english
                                              ? 'Sample and reference correction'
                                              : method == seriesTrendOp && widget.english
                                                  ? 'Series window trends' : _methods[method]!)),
                                  ],
                                ),
                        ),
            ];
            final body = ListView(
                key: ValueKey((_assetId, _result?['id'], _tab)),
                children: [
                  if (embedded && id == null && !_busy)
                    ResearchStart(english: widget.english, create: importToSample,
                      learn: widget.onLearn, tutorial: (kind) => _work(() => _tutorial(kind))),
                  if(widget.practice case final Map lab)
                    _practiceCard(lab)
                  else if (_project?['tutorial'] case final Map guide)
                    _guideCard(guide),
                  if (!wide && (!layout.hideTree || layout.tabs.isEmpty))
                    controls,
                  if (widget.workspace != null)
                    _workspaceCard(widget.workspace!, assets),
                  if (id != null) ...[
                    if (embedded&&active!=null)
                      ExpansionTile(
                        key:PageStorageKey(('sample-tools',active['id'])),
                        tilePadding:EdgeInsets.zero,dense:true,
                        leading: _openInWorkspace(active)?FilledButton.tonalIcon(
                          onPressed:_busy?null:()=>_work(()=>_open(active['id'])),
                          icon:const Icon(Icons.open_in_new,size:16),
                          label:Text(widget.english?'Open in workspace':'在工作区打开')):null,
                        title:Text(widget.english?'All sample tools':'全部样品工具',maxLines:1,overflow:TextOverflow.ellipsis),
                        subtitle:Text((widget.english?'Next import · ':'下次导入 · ')+(_kinds[_kind]??_kind),
                          maxLines:1,overflow:TextOverflow.ellipsis),children:tools)
                    else ...tools,
                    if (active != null) ...[
                      if (active['kind'] == 'table' || _result?['operation'] == 'paper_table')
                        SheetRevisions(
                            project: _project!,
                            active: active['id'],
                            record: _result,
                            busy: _busy,
                            recalculate: (task) => _work(() => _recalculateSheet(task)),
                            openResult: (key) => _work(() => _readResult(key))),
                      if (!side && !layout.hideInfo)
                        ExpansionTile(
                            title: const Text('测量条件与处理参数'), children: [info]),
                      Wrap(spacing: 6, children: [
                        for (final tab in [
                          '原始数据',
                          if (_result != null) ...['图与分析', '结果表']
                        ])
                          ChoiceChip(
                              label: Text(derivedLabel != null && tab == '原始数据' ? derivedLabel : tab),
                              selected: _tab == tab,
                              onSelected: _busy
                                  ? null
                                  : (_) => _layoutChange(() {
                                        _tab = tab;
                                        layout.find(layout.active)?.view = views
                                            .keys
                                            .firstWhere((k) => views[k] == tab);
                                      })),
                      ]),
                      const SizedBox(height: 8),
                      if (_tab == '原始数据' && meta?['large'] == true)
                        LargeSpectrum(
                          key: ValueKey((id, active['id'], currentDocument?.id)),
                          api: api, project: id!, asset: active['id'], sha: active['sha256'],
                          initial: currentDocument?.spectrum ??
                              (_result?['operation']=='spectrum_window'
                                  ? {...params,'sha256':active['sha256']} : null),
                          onViewport: (window) {
                            if (!mounted || currentDocument == null ||
                                currentDocument != layout.find(layout.active) ||
                                currentDocument.asset != active['id']) return;
                            currentDocument.spectrum = window;
                            _spectrumChanges.value++;
                            _saveLayout();
                          },
                          derived: (assetId) => _work(() async {
                            final current = id!;
                            await _pick(current);
                            if (mounted && id == current) {
                              setState(() => _selectSource(assetId));
                            }
                          }),
                          saved: (record) {
                            if (mounted && id == record['project']) {
                              setState(() {
                                final items = _project!['results'] as List;
                                if (!items.any((r) => r['id'] == record['id'])) {
                                  items.insert(0, record);
                                }
                              });
                            }
                          }),
                      if (_tab == '原始数据')
                        SourceView(
                            key: ValueKey(active['id']),
                            api: api,
                            project: id!,
                            asset: active['id'])
                      else if (_tab == '结果表' && _result?['operation'] == seriesTrendOp)
                        SeriesTrendView(key: ValueKey(_result!['id']), data: _result!['data'],
                            english: widget.english, tableOnly: true)
                      else if (_tab == '结果表' && _result?['operation'] == beamCorrectionOp)
                        BeamSummary(key: ValueKey(_result!['id']), data: _result!['data'], english: widget.english)
                      else if (_tab == '结果表' && _result?['data']?['site_differences'] is List)
                        Column(key: ValueKey(('sites-table', _result!['id'])),
                            crossAxisAlignment: CrossAxisAlignment.start, children: [
                          for (final warning in _result!['data']['warnings'] as List? ?? const [])
                            Text('需复核 · $warning', style: TextStyle(color: Theme.of(context).colorScheme.error)),
                          SiteDifferences(rows: _result!['data']['site_differences'], english: widget.english),
                          RecordTable(rows: _result!['data']['rows'] ?? []),
                        ])
                      else if (_tab == '结果表' && _result != null)
                        RecordTable(
                            key: ValueKey(_result!['id']),
                            rows: _result!['data']['rows'] ?? [])
                      else if (_result != null)
                        _resultView(_result!),
                    ] else
                      const Text('导入原件或添加宝石观察后，可按测点和测次查看。'),
                  ]
                ]);
            return Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  if (assets.isNotEmpty)
                    DocumentBar(
                        layout: layout,
                        english: widget.english,
                        label: label,
                        busy: _busy,
                        select: (doc) => _work(() => _activate(doc)),
                        close: (doc) => _work(() => _closeDocument(doc)),
                        change: _layoutChange),
                  Expanded(
                      child: DocumentPanels(
                        key: ValueKey(('panels', id)),
                        layout: layout,
                        tree: wide ? controls : null,
                        info: side ? info : null,
                        busy: _busy,
                        change: _layoutChange,
                        save: _saveLayout,
                        editor: LayoutBuilder(builder: (ctx, area) {
                          if (pinned == null || pinned.id == layout.active)
                            return body;
                          final refAsset = assets.where((a)=>a['id']==pinned.asset).firstOrNull;
                          final ref = ReferencePane(
                              english: widget.english,
                              key: ValueKey((id, pinned.id, pinned.view)),
                              api: api,
                              project: id!,
                              doc: pinned,
                              source: pinned.view=='source' && refAsset?['metadata']?['large']==true
                                  ? ListenableBuilder(
                                      listenable: _spectrumChanges,
                                      builder: (_,__) => SpectrumReference(
                                        key: ValueKey((id,pinned.id,layout.active)),
                                        api: api, project: id!, source: refAsset!,
                                        original: SourceView(api:api,project:id!,asset:pinned.asset),
                                        initial: pinned.spectrum,
                                        primary: _tab=='原始数据' ? active : null,
                                        viewport: currentDocument?.spectrum ??
                                            (_result?['operation']=='spectrum_window'?params:null),
                                      ))
                                  : null,
                              title: label(pinned));
                          if (area.maxWidth < 720)
                            return Column(children: [
                              Expanded(child: body),
                              const Divider(),
                              Expanded(child: ref)
                            ]);
                          final width = area.maxWidth - 12;
                          return Row(children: [
                            SizedBox(
                                width: (width * layout.ratio)
                                    .clamp(310, width - 310)
                                    .toDouble(),
                                child: body),
                            PanelGrip(
                                move: (d) => setState(() => layout.ratio =
                                    (layout.ratio + d / width)
                                        .clamp(.3, .7)
                                        .toDouble()),
                                save: _saveLayout),
                            Expanded(child: ref)
                          ]);
                        }),
                      )),
                  if (!embedded && meta?['quality'] != null)
                    Text(
                        '质检 · ${meta!["quality"]["points"]} 点 · 缺值处理 ${(meta["quality"]["corrections"] as List? ?? []).length} 处 · ${_busy ? "处理中" : "就绪"}'),
                  if (!embedded && _notice.isNotEmpty)
                    ConstrainedBox(
                        constraints:
                            BoxConstraints(maxHeight: box.maxHeight * .25),
                        child: SingleChildScrollView(
                            child: SelectableText(_notice))),
                ]);
          });
    final actions = <Widget>[
        PopupMenuButton<String>(
            enabled: !_busy,
            onSelected: (a) => _work(() => a=='protect'?_protection():a=='library'?_peakLibrary():a=='lattice'?_lattice():a=='cif_index'?_cifIndex():_archive(a)),
            itemBuilder: (_) => const [
                  PopupMenuItem(value:'cif_index',child:Text('CIF 索引与检索')),
                  PopupMenuItem(value:'lattice',child:Text('七晶系计算器')),
                  PopupMenuItem(value:'library',child:Text('自建特征峰库')),
                  PopupMenuItem(value:'protect',child:Text('项目保护与迁移')),
                  PopupMenuItem(value: 'backup', child: Text('备份全部样品')),
                  PopupMenuItem(value: 'restore', child: Text('恢复为独立副本')),
                  PopupMenuItem(value: 'diagnostics', child: Text('导出脱敏诊断')),
                ],
            child: const Text('样品库管理 ▾')),
        TextButton(
            onPressed: _busy ? null : () => showResearchTerms(context),
            child: const Text('科研术语卡')),
        if (id != null)
          TextButton(
              onPressed: _busy ? null : () => _work(_outputs),
              child: const Text('导出历史')),
        if (id != null)
          TextButton(
              onPressed: _busy ? null : () => _work(() => _export('report')),
              child: const Text('导出样品报告')),
        if (!embedded)
          TextButton(onPressed: () => Navigator.pop(context), child: const Text('关闭')),
      ];
    final status = ProjectStatus(
        english: widget.english,
        busy: _busy,
        project: _project?['name'],
        quality: meta?['quality'],
        files: assets.length,
        results: records.length,
        notice: _notice,
        messages: _messages.recent(id));
    final actionStrip = SingleChildScrollView(
        scrollDirection: Axis.horizontal, child: Row(children: actions));
    final dialog = embedded
        ? Padding(key: const Key('research-workspace'), padding: const EdgeInsets.fromLTRB(14, 6, 14, 0),
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              heading,
              Expanded(child: content),
              const Divider(height: 1),
              if (MediaQuery.sizeOf(context).height < 500)
                Row(children: [Expanded(child: actionStrip), Expanded(child: status)])
              else ...[actionStrip, status],
            ]))
        : AlertDialog(insetPadding: const EdgeInsets.all(12), title: heading,
            content: SizedBox(width: 1320, height: 780, child: content), actions: actions);
    return DocumentShortcuts(
        layout: layout,
        busy: _busy,
        select: (doc) => _work(() => _activate(doc)),
        close: (doc) => _work(() => _closeDocument(doc)),
        child: dialog);
  }
}

const parameterNames = {
  'channel': '通道索引',
  'baseline': '基线',
  'background': '背景',
  'shape': '峰型',
  'distance': '最小峰距',
  'lo': '起点',
  'hi': '终点',
  'max_peaks': '最大峰数',
  'threshold': '峰高阈值 (%)',
  'wavelength': '波长 (Å)',
  'fwhm': '半高全宽 (°)',
  'tolerance': '峰位容差 (°)',
  'grid': '差值网格',
  'grid_step': '网格间距 (°)',
  'scale_mode': '比例方法',
  'intensity_scale': '强度比例',
  'alignment_shift': '对齐零点 (°)',
  'alignment_scale': '对齐晶格比例',
};

class _OptionsDialog extends StatefulWidget {
  const _OptionsDialog(
      {required this.asset,
      required this.method,
      required this.measured,
      this.previous});
  final Map? previous;
  final Map<String, dynamic> asset;
  final String method;
  final List<dynamic> measured;
  @override
  State<_OptionsDialog> createState() => _OptionsDialogState();
}

class _OptionsDialogState extends State<_OptionsDialog> {
  final _form = GlobalKey<FormState>();
  final Map<String, TextEditingController> fields = {};
  String? reference, unit;
  String baseline = 'none';
  int channel = 0;

  @override
  void initState() {
    super.initState();

    final Map<String, dynamic> limits = <String, dynamic>{
      ...switch (widget.method) {
        'absorption' => <String, num>{},
        'simulate' => {'lo': 5, 'hi': 90, 'wavelength': 1.5406, 'fwhm': .12},
        'compare' => {'wavelength': 1.5406, 'fwhm': .12, 'tolerance': .3},
        _ => {'threshold': 7},
      }
    };
    final previous = widget.previous;
    if (previous != null) {
      baseline = previous['baseline'] ?? baseline;
      channel = previous['channel'] ?? channel;

      if (previous['distance'] != null)
        limits['distance'] = previous['distance'];
    }
    for (final e in limits.entries) {
      fields[e.key] =
          TextEditingController(text: (previous?[e.key] ?? e.value).toString());
    }
    if (widget.measured.isNotEmpty)
      reference = widget.measured.first['id'] as String;
  }

  @override
  void dispose() {
    for (final field in fields.values) field.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final compare = widget.method == 'compare';
    final source = compare
        ? widget.measured.where((e) => e['id'] == reference).firstOrNull
        : widget.asset;
    final names = (source?['metadata']?['channels'] as List? ?? []);
    final signals = source?['metadata']?['jws']?['signals'] as List? ?? [];
    return AlertDialog(
      title: Text(widget.previous == null
          ? _methods[widget.method]!
          : '${_methods[widget.method]} · 修改后需重新计算，原版本保留'),
      content: Form(
          key: _form,
          child: SingleChildScrollView(
              child: Column(mainAxisSize: MainAxisSize.min, children: [
            if (compare && widget.measured.isEmpty)
              const Text('请先为这个样品导入实测 XRD。'),
            if (compare && widget.measured.isNotEmpty)
              DropdownButton<String>(
                  value: reference,
                  items: [
                    for (final item in widget.measured)
                      DropdownMenuItem(
                          value: item['id'] as String,
                          child: Text(item['name'].toString()))
                  ],
                  onChanged: (value) => setState(() {
                        reference = value;
                        channel = 0;
                      })),
            if(widget.previous?['preparation']!=null)
              const Text('使用预处理谱，通道与扣底方式沿用预处理参数。')
            else if (names.length > 1)
              DropdownButton<int>(
                  value: channel,
                  items: [
                    for (var i = 0; i < names.length; i++)
                      DropdownMenuItem(
                          value: i,
                          child: Text(i < signals.length
                              ? '${names[i]} · ${signals[i]["signal"] == "" ? "未知信号" : signals[i]["signal"]}'
                              : names[i].toString()))
                  ],
                  onChanged: (value) {
                    if (value != null) setState(() => channel = value);
                  }),
            if (widget.method == 'absorption')
              DropdownButtonFormField<String>(
                  decoration: const InputDecoration(labelText: '原始纵轴单位'),
                  items: const [
                    DropdownMenuItem(value: 'absorbance', child: Text('吸光度 A')),
                    DropdownMenuItem(
                        value: 'fraction', child: Text('透过率 T（0–1）')),
                    DropdownMenuItem(
                        value: 'percent', child: Text('透过率 %T（0–100）')),
                  ],
                  onChanged: (v) => unit = v,
                  validator: (v) => isReflectanceSource(widget.asset, channel: channel)
                      ? '反射率通道不可换算吸光度'
                      : v == null ? '请选择原始单位' : null),
            if (widget.method == 'peaks' && widget.previous?['preparation']==null)
              DropdownButton<String>(
                  value: baseline,
                  items: const [
                    DropdownMenuItem(value: 'none', child: Text('不扣基线')),
                    DropdownMenuItem(value: 'linear', child: Text('线性基线')),
                    DropdownMenuItem(value: 'asls', child: Text('AsLS 基线')),
                    DropdownMenuItem(value: 'snip', child: Text('SNIP 基线')),
                  ],
                  onChanged: (value) {
                    if (value != null) setState(() => baseline = value);
                  }),
            for (final field in fields.entries) ...[
              if (compare || widget.method == 'simulate') const SizedBox(height: 12),
              TextFormField(
                  controller: field.value,
                  decoration: InputDecoration(labelText: switch (field.key) {
                    'lo' when widget.method == 'simulate' => '起点 2θ (°)',
                    'hi' when widget.method == 'simulate' => '终点 2θ (°)',
                    _ => parameterNames[field.key],
                  }),
                  validator: (value) =>
                      double.tryParse(value ?? '')?.isFinite == true
                          ? null
                          : '请输入有效数字'),
            ],
          ]))),
      actions: [
        TextButton(
            onPressed: () => Navigator.pop(context), child: const Text('取消')),
        FilledButton(
            onPressed: compare && reference == null
                ? null
                : () {
                    if (!_form.currentState!.validate()) return;
                    Navigator.pop(context, <String, dynamic>{
                      'channel': channel,
                      if (unit != null) 'unit': unit,
                      if (compare) 'measured': reference,
                      if (widget.method == 'peaks') 'baseline': baseline,
                      for (final field in fields.entries)
                        field.key: double.parse(field.value.text),
                    });
                  },
            child: const Text('分析并保存')),
      ],
    );
  }
}
