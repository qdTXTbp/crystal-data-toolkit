/// Stable desktop actions. Only the owner of the visible document dispatches them.
/// Search, navigation and migrated favorites use the same identifiers.
library;

import 'api_payloads.dart' show isCurvePath;
import 'curve_import.dart' show isReflectanceSource;
import 'publication_rules.dart' show canPublish;
import 'series_trend.dart' show hasSeriesTrend;
import 'research_labels.dart';

/// A snapshot of one visible target. Never combine a quick file with the
/// background sample. [checked] is explicit selection, not the document count.
class CommandContext {
  const CommandContext({
    this.projectId,
    this.documentId,
    this.selectionId,
    this.sample = false,
    this.quick = false,
    this.asset,
    this.result,
    this.busy = false,
    this.selection = false,
    this.draft = false,
    this.checked = 0,
    this.preview = false,
    this.undo = false,
    this.redo = false,
    this.reopen = false,
    this.versions = false,
    this.frozen = false,
    this.pending = false,
    this.canFreeze = true,
    this.locked = false,
    this.exportable = true,
    this.hasPhoto = false,
    this.quickVisible = 0,
    this.quickMeasured = false,
    this.quickFirst,
    this.replacementLimits = false,
    this.fitLimits = false,
  });
  final bool sample, quick, busy, selection, draft;
  final bool preview, undo, redo, reopen, versions;

  /// [pending] includes previews and applied work. [canFreeze] tracks whether
  /// the applied draft still agrees with the live parameters.
  final bool frozen, pending, canFreeze;

  /// Legacy replay can be read-only while retaining a complete export grid.
  /// Only an incomplete saved grid must also disable data export.
  final bool locked, exportable, hasPhoto;

  /// The quick selection, visible list, active file and loaded measured scan
  /// are independent. A CIF can be active while the scan is in another tab.
  final int quickVisible;
  final bool quickMeasured, fitLimits, replacementLimits;
  final String? quickFirst;
  final Map? asset, result;
  final int checked;
  final String? projectId, documentId, selectionId;

  /// Capture primitive identities *before* opening menus. Asset and result
  /// maps are mutable, so a later comparison of those maps can miss a change.
  Object get sourceStamp {
    final params = result?['params'];
    final lineage = params is Map ? params['provenance'] : null;
    return (
      quick, sample, projectId, documentId, asset?['id'], asset?['sha256'],
      result?['id'], lineage is Map ? lineage['output_sha256'] : null,
      lineage is Map ? lineage['version'] : null, quickFirst
    );
  }

  /// Selection matters for commands from a menu. A whole-document preview
  /// stays valid when only the cursor or loaded atom inspector changes.
  Object get targetStamp => (sourceStamp, selectionId, selection, checked);
}

const commandAreas = <String, (String, String)>{
  'home': ('工作台', 'Workspace'),
  'data': ('样品与数据', 'Samples and data'),
  'tools': ('专业工具', 'Tools'),
  'workflow': ('工作流与批量', 'Workflows and batches'),
  'report': ('图表与报告', 'Figures and reports'),
  'references': ('参考库', 'References'),
  'settings': ('设置', 'Settings'),
  'help': ('帮助', 'Help'),
};

enum _Section {
  workspace('home', '工作台', 'Workspace'),
  examples('home', '教学示例', 'Examples'),
  samples('data', '样品与数据', 'Samples and data'),
  documents('data', '文档与对照', 'Documents and comparison'),
  instruments('data', '仪器与采集', 'Instruments and intake'),
  files('data', '快速文件', 'Quick files'),
  spectra('tools', '光谱分析', 'Spectroscopy'),
  crystal('tools', '晶体结构', 'Crystal structure'),
  xrd('tools', 'X 射线衍射', 'XRD'),
  gem('tools', '宝石与显微', 'Gemology and microscopy'),
  chemometrics('tools', '化学计量学', 'Chemometrics'),
  geoscience('tools','地学与年代学','Geoscience and dating'),
  automation('workflow', '工作流与批量', 'Workflows and batches'),
  history('workflow', '任务与版本', 'Tasks and versions'),
  plot('report', '绘图', 'Plotting'),
  publication('report', '图表与报告', 'Figures and reports'),
  exports('report', '导出与记录', 'Exports and records'),
  libraries('references', '参考库', 'References'),
  protection('settings', '数据保护', 'Data protection'),
  preferences('settings', '常规设置', 'General'),
  guidance('help', '帮助与学习', 'Help and learning');

  const _Section(this.area, this.zh, this.en);
  final String area, zh, en;
}

enum _Input {
  any('随时可查看', 'Available anytime'),
  idle('当前任务空闲', 'Idle workspace'),
  sample('当前样品', 'An open sample'),
  source('样品中的当前原件', 'An active sample source'),
  open('可在快速区打开的原件', 'A compatible sample source'),
  view('可绘图的原件或当前快速文件', 'A plottable sample source or quick file'),
  analyze('光谱或衍射曲线', 'A spectrum or XRD profile'),
  sheet('普通数据表', 'A data table'),
  derivedSheet('已保存的派生表', 'A saved derived table'),
  spectrum('常规光谱', 'A regular spectrum'),
  curve('常规光谱或实测 XRD', 'A regular spectrum or measured XRD'),
  irUv('红外或 UV–Vis 透射、吸光度谱', 'IR or UV–Vis transmission or absorbance'),
  uv('UV–Vis 透射谱', 'UV–Vis transmittance'),
  xrd('实测粉末 XRD', 'A measured powder XRD profile'),
  cif('样品中的结构 CIF', 'A sample structure CIF'),
  model('当前结构 CIF', 'The active structure CIF'),
  width('峰宽表或 XRD 拟合、展宽结果', 'A width table, XRD fit or width result'),
  refine('索引峰表、多相结果或精修记录', 'An indexed peak table, phase result or refinement'),
  series('OPUS 序列或 SPC 多子谱', 'An OPUS series or multiple SPC spectra'),
  raw('未经派生的光谱原件', 'An original spectrum'),
  mapped('已映射通道的仪器文本或 DPT', 'Mapped instrument text or DPT'),
  jws('已复核的 JWS 或 JRS', 'A reviewed JWS or JRS file'),
  reread('标记需复核的旧 JWS 或 JRS', 'A legacy JWS or JRS flagged for review'),
  jcamp('已选 JCAMP-DX 谱块', 'A selected JCAMP-DX block'),
  opus('已选 OPUS 序列块', 'A selected OPUS series block'),
  spc('已导入的 SPC 谱', 'An imported SPC file'),
  preview('当前谱的有效预览', 'A current spectrum preview'),
  draft('当前谱已应用的草稿', 'An applied spectrum draft'),
  undo('当前谱有可撤销步骤', 'An undoable spectrum step'),
  redo('当前谱有可恢复步骤', 'A redoable spectrum step'),
  closed('本样品有可恢复文档', 'A closed sample document'),
  record('当前归档结果', 'An archived result'),
  versions('同原件、同方法的两个可追溯版本',
      'Two traceable versions for the same source and method'),
  photo('照片观察或显微测量记录', 'A photo observation or microscopy record'),
  publish('可出版的结果版本', 'A publishable result'),
  panels('允许拼版的结果版本', 'A result suitable for panels'),
  rows('带可用行的结果表', 'A result with usable tabular rows'),
  parent('有父版本的结果', 'A result with a parent'),
  sheetOrigin('派生表重算记录', 'A recalculated sheet result'),
  template('支持模板的分析结果', 'A result that supports templates'),
  repeat('支持原参数复算的结果', 'A repeatable result'),
  edit('可调整参数的结果', 'An editable result'),
  extension('解析、算法或导出扩展的结果', 'A parser, algorithm or export extension result'),
  methods('预处理结果', 'A preprocessing result'),
  processed('可复查的零阶预处理归档版本',
      'A verified, archived non-derivative preprocessing result'),
  pending('当前谱存在未归档更改', 'Unsaved changes on the active spectrum'),
  statistics('光谱统计结果', 'A spectral statistics result'),
  joint('分峰或联合拟合结果', 'A peak fit or joint fit'),
  bands('吸光度或吸收带结果', 'An absorbance or band result'),
  baseline('由原始曲线找峰的结果', 'Peaks from an unprocessed curve'),
  baselinePeaks('含所选方法的基线比较', 'A baseline comparison with the selected method'),
  peakMatch('光谱找峰或拟合结果', 'A spectrum peak list or fit'),
  evidence('拉曼找峰或拟合结果', 'A Raman peak list or fit'),
  difference('CIF 与实测 XRD 比对结果', 'A CIF versus measured XRD comparison'),
  phases('多相 XRD 对照结果', 'A multiphase XRD result'),
  calibration('光谱定量或 PLS1 结果', 'A spectral calibration or PLS1 result'),
  predict('可复用的外标或 PLS1 模型', 'A reusable calibration or PLS1 model'),
  method('符合线性外标交换规范的仪器方法', 'A compatible linear calibration method'),
  methodRecord('已归档的仪器方法记录', 'An archived instrument method'),
  methodFile('含原件附件的仪器方法记录', 'An archived method with an attached file'),
  frames('至少两个有效帧的趋势结果', 'A trend with at least two valid frames'),
  derived('可派生的参考校正结果', 'A correction result supporting derivation'),
  quick('已进入快速工作区', 'The quick workspace'),
  quickFile('快速区当前文件', 'The active quick file'),
  quickTable('快速区当前文本表', 'The active quick text table'),
  quickBatch('已勾选或可见的快速曲线', 'Checked or visible quick curves'),
  quickDiffraction(
      '快速区当前 CIF 与已载入的实测 XRD', 'A quick CIF and a loaded measured XRD profile'),
  quickCif('快速区当前结构 CIF', 'A quick structure CIF'),
  quickCurve('快速区当前曲线', 'The active quick curve'),
  quickRange('快速区当前曲线及有效选区', 'A quick curve and a selected range'),
  quickMany('快速区明确勾选至少两条曲线', 'At least two checked quick curves'),
  quickPair(
      '快速区按 A、B 顺序勾选两条曲线', 'Exactly two checked quick curves in A, B order'),
  quickReplace('快速区按 A、B 顺序勾选两条曲线并选区',
      'Exactly two ordered quick curves and a selected range');

  const _Input(this.zh, this.en);
  final String zh, en;
}

const _editSpectrum = {
  'peaks',
  'fit',
  'preprocess',
  'spectrum.range',
  'spectrum.baseline',
  'spectrum.smooth',
  'spectrum.normalize',
  'spectrum.preview',
  'spectrum.apply',
  'spectrum.archive',
  'spectrum.undo',
  'spectrum.redo',
  'spectrum.discard'
};
const _spectra = {'raman', 'ir', 'uvvis'};
const _curves = {..._spectra, 'xrd'};
const _templateOps = {
  'peaks',
  'fit',
  'absorption',
  'simulate',
  'cell',
  'sites',
  'preprocess'
};
const _editOps = {
  'peaks',
  'fit',
  'simulate',
  'baselines',
  'sheet_grid',
  'preprocess',
  'spectral_map',
  'beam_correction',
  'series_trend',
  'quantitation',
  'pls'
};
const _noRepeat = {
  'gsas_refine',
  'instrument_method',
  'vendor_comparison',
  'beam_correction',
  'series_trend',
  'quantitation',
  'pls'
};
const _spectrumUnits = 'Raman / IR · cm⁻¹, UV–Vis–NIR · nm';
const _curveUnits = '$_spectrumUnits, XRD · 2θ (°)';

/// A local action keeps its editor shortcut and validation. In the global
/// catalog it is a searchable route to the editor, never a second dispatcher.
class CommandStep {
  const CommandStep(this.id, this.zh, this.en, this.hint, [this.shortcut = '']);
  final String id, zh, en, hint, shortcut;
}

class ResearchCommand {
  const ResearchCommand._(
    this.id,
    this._section,
    this._input,
    this.zh,
    this.en,
    this.help,
    this.helpEn, {
    this.aliases = const [],
    this.keywords = '',
    this.shortcut = '',
    this.steps = const [],
  });
  final String id, zh, en, help, helpEn, keywords, shortcut;
  final List<String> aliases;
  final List<CommandStep> steps;
  final _Section _section;
  final _Input _input;

  String get area => _section.area;
  String get group => _section.name;
  String label(bool english) => english ? en : zh;
  String groupLabel(bool english) => english ? _section.en : _section.zh;
  String areaLabel(bool english) {
    final names = commandAreas[area]!;
    return english ? names.$2 : names.$1;
  }

  String helpText(bool english) => english ? helpEn : help;
  bool get tableResearch => _input == _Input.sheet && researchLabels.containsKey(id);
  String get target => _input.zh;
  String get targetEn => _input.en;
  String get helpLink => 'docs/命令目录-v5.2.3.md#cmd-$id';
  String get acceptance => 'registry/$id';

  String get units => switch (_input) {
        _Input.uv => 'nm · %T / T',
        _Input.irUv => 'IR · cm⁻¹, UV–Vis · nm · %T / T / A',
        _Input.spectrum ||
        _Input.processed ||
        _Input.series ||
        _Input.raw ||
        _Input.peakMatch ||
        _Input.bands ||
        _Input.methods ||
        _Input.derived ||
        _Input.frames =>
          _spectrumUnits,
        _Input.curve ||
        _Input.analyze ||
        _Input.pending ||
        _Input.preview ||
        _Input.draft ||
        _Input.undo ||
        _Input.redo ||
        _Input.baseline ||
        _Input.baselinePeaks ||
        _Input.joint =>
          _curveUnits,
        _Input.xrd ||
        _Input.phases ||
        _Input.difference ||
        _Input.refine =>
          '2θ (°), λ (Å)',
        _Input.width => '2θ (°), FWHM (° / rad)',
        _Input.evidence => 'Raman · cm⁻¹',
        _ => switch (id) {
            'simulate' ||
            'xrd.compare' ||
            'quick.xrd' ||
            'quick.xrdCompare' =>
              '2θ (°), λ (Å)',
            'width_standard' => '2θ (°), FWHM (° / rad)',
            'adp_table' || 'adp_ellipsoids' => 'Uᵢⱼ (Å²), Bᵢⱼ (Å²)',
            'coordination_ivton' => 'Å, Å³, v.u.',
            'tilt_modes' => 'Å, °',
            'lab_pairs' => 'L*, a*, b*, ΔE*ab',
            'habit_sketch' || 'micro_insets' => 'px, μm',
            'eos_fit' => 'GPa, Å³',
            'strain_tensor' => 'K⁻¹, GPa⁻¹',
            'reciprocal_volume' => 'h, k, l (r.l.u.)',
            'spectral_volume' => 'nm, μm',
            'emission_cie' => 'nm, x, y',
            'mossbauer' => 'mm/s',
            'sample_map' => '°, m',
            'kriging' => 'mm, cm, m, km',
            'tas' => 'wt%',
            'tw_concordia' || 'luhf_isochron' => 'Ma',
            'lattice' || 'cell' || 'section' || 'crystal' => 'Å, °',
            _ => '',
          }
      };

  // Title hits precede aliases, units and general group keywords. All terms
  // must belong to one title so bilingual fragments don't create false hits.
  bool titleMatches(String query) {
    final words = query
        .trim()
        .split(_space)
        .map(_key)
        .where((s) => s.isNotEmpty)
        .toList();
    return words.isNotEmpty &&
        (words.every(_key(zh).contains) || words.every(_key(en).contains));
  }

  bool matches(String search) {
    final query = search.trim();
    if (query.isEmpty) return true;
    final words = query.split(_space).map(_key).where((s) => s.isNotEmpty);
    final index = _search[id]!;
    return words.isNotEmpty && words.every(index.contains);
  }

  /// The same predicate is used when displaying and immediately before
  /// dispatching a command. Server-side validation is still authoritative.
  String? disabled(CommandContext ctx, {bool english = false}) {
    String tr(String zh, String en) => english ? en : zh;
    if (_input == _Input.any) return null;
    if (ctx.busy) {
      return tr('当前任务正在处理，请等待完成后再试。',
          'A task is running. Wait for it to finish and try again.');
    }
    if (id == 'quick.ternary' && !ctx.quick && ctx.asset?['kind'] == 'table') {
      if (ctx.result != null) {
        return tr('请先选中原表或已保存的派生表。', 'Select a source table or a saved table version first.');
      }
      if (!const {'.csv', '.tsv', '.txt', '.dat'}.contains(_suffix(ctx.asset))) {
        return tr('请先另存为 CSV、TSV、TXT 或 DAT 成分表。', 'Save the composition table as CSV, TSV, TXT or DAT first.');
      }
    }
    if (_input == _Input.idle) return null;
    if (ctx.quick && ctx.asset?['composition'] == true &&
        const {'quick.workbench', 'quick.export.png', 'quick.export.svg', 'quick.export.pdf'}.contains(id)) {
      return null;
    }
    final asset = ctx.asset;
    final kind = _kind(asset);
    final meta = _map(asset?['metadata']);
    final record = ctx.result;
    final op = record?['operation'];
    final data = _map(record?['data']);
    final params = _map(record?['params']);
    if (id == 'result.repeat' && researchLabels.containsKey(op)) {
      return tr('请在「复核参数与另存」确认条件。保留原参数即可复算。',
          'Choose Review and revise. Keep the saved parameters to repeat.');
    }
    if (id == 'result.repeat' && op == 'gsas_refine') {
      return tr('请先打开「复核精修设置」确认物相和仪器参数。',
          'Review the phases and instrument settings before refining again.');
    }
    if ((id == 'result.repeat' || id == 'result.edit') && params['workspace'] != null) {
      final issue = commandById('spectrum.recipe').disabled(ctx, english: english);
      if (issue != null) return issue;
    }
    final trace = _map(params['provenance']);
    final suffix = _suffix(asset);
    final quickCurve = _curves.contains(kind) ||
        const {'curve', 'spectrum', 'spectra'}.contains(kind) ||
        (kind != 'table' &&
            kind != 'structure' &&
            isCurvePath('source$suffix'));
    final quickCif =
        kind == 'structure' || suffix == '.cif' || suffix == '.cif2';
    final needsQuick = switch (_input) {
      _Input.quick ||
      _Input.quickFile ||
      _Input.quickTable ||
      _Input.quickBatch ||
      _Input.quickDiffraction ||
      _Input.quickCif ||
      _Input.quickCurve ||
      _Input.quickRange ||
      _Input.quickMany ||
      _Input.quickPair ||
      _Input.quickReplace =>
        true,
      _ => false,
    };
    if (needsQuick && !ctx.quick) {
      if (id == 'rruff' || id == 'rod' || id == 'quick.mineral') {
        return tr('请先进入「参考库检索」，输入矿物名或编号。',
            'Open Reference search and enter a mineral name or ID.');
      }
      if (_input == _Input.quickCif || _input == _Input.quickDiffraction) {
        return tr('请先用「导入 CIF」或「三维测量」打开当前结构。',
            'Use Open CIF or 3D measurement to open a structure first.');
      }
      return tr('请先将原件「在快速工作区打开」，或进入「快速文件」。',
          'Use Open in quick workspace on a source or open Quick files first.');
    }
    if (ctx.quick) {
      switch (_input) {
        case _Input.quick:
          return null;
        case _Input.quickFile:
          return asset == null
              ? tr('请在快速文件列表中选择一个文件。', 'Select a file in Quick files.')
              : null;
        case _Input.quickTable:
          // Mirrors server/routes_files.py TEXT_EXT, never read a hidden
          // spectrum through the table route while a CIF is in focus.
          if (!quickCif &&
              const {'.csv', '.txt', '.dat', '.tsv', '.xy', '.asc', '.dpt'}
                  .contains(suffix)) return null;
          return tr('请在快速文件中选择文本表（CSV、TXT、DAT、TSV、XY、ASC 或 DPT）。',
              'In Quick files, select a text table (CSV, TXT, DAT, TSV, XY, ASC or DPT).');
        case _Input.quickBatch:
          if (ctx.checked > 0 || ctx.quickVisible > 0) return null;
          return tr('没有勾选或可见的曲线，请先添加快速文件或清除筛选。',
              'Add quick curves or clear the file filter, then check the export list.');
        case _Input.quickDiffraction:
          if (!quickCif || !ctx.quickMeasured) {
            return tr('请先在快速文件中选择实测 XRD（2θ，°），再打开结构 CIF。',
                'In Quick files select a measured XRD profile (2θ, °), then open the structure CIF.');
          }
          return null;
        case _Input.model:
        case _Input.quickCif:
          if (!quickCif) {
            return tr(
                '当前文件不是晶体结构，请先导入 CIF。', 'Open a crystal structure CIF first.');
          }
          if (id != 'quick.xrd' && asset?['modelReady'] == false) {
            return tr('请先载入三维结构。', 'Load the 3D structure first.');
          }
          if (const {'quick.figure', 'quick.panels', 'quick.animation'}
                  .contains(id) &&
              asset?['polyhedra'] == false) {
            return tr('没有配位多面体。请核对成键或另存当前视角。',
                'No polyhedra. Check bonds or save the current view.');
          }
          return null;
        case _Input.quickReplace:
        case _Input.quickPair:
        case _Input.quickMany:
          final pair = _input != _Input.quickMany;
          if (pair && ctx.checked != 2) {
            return tr('当前勾选 ${ctx.checked} 条，请按 A、B 顺序只勾选两条曲线。',
                '${ctx.checked} checked. Check exactly two curves in A, B order.');
          }
          if (ctx.checked < 2) {
            return tr('仅勾选 ${ctx.checked} 条，请在快速文件列表中至少勾选两条曲线。',
                '${ctx.checked} checked. Check at least two curves in Quick files.');
          }
          if (_input == _Input.quickReplace &&
              (!quickCurve ||
                  ctx.quickFirst == null ||
                  ctx.quickFirst != asset?['id'])) {
            return tr('请在快速文件中打开按顺序勾选的第一条曲线 A，再选择替换区间。',
                'Open the first checked curve A in Quick files, then select the replacement interval.');
          }
          if (_input == _Input.quickReplace &&
              !ctx.selection &&
              !ctx.replacementLimits) {
            return tr('请在第一条曲线 A 上拖选要替换的区间，或在参数栏填写替换范围的两个端点。',
                'Select an interval on the first curve A or enter both replacement limits.');
          }
          return null;
        case _Input.analyze:
        case _Input.view:
        case _Input.quickCurve:
        case _Input.quickRange:
          if (!quickCurve)
            return tr('请选择一条光谱或实测 XRD 曲线。',
                'Select a spectrum or a measured XRD profile.');
          if (_input == _Input.quickRange && !ctx.selection && !ctx.fitLimits) {
            return tr('请先拖选一段曲线或填写拟合上下限。',
                'Select part of the curve or enter both fit limits.');
          }
          return null;
        default:
          return tr('请先归档当前文件或回到工作台，核对样品和原件。',
              'Archive this file or return to the workspace and check the sample and source.');
      }
    }
    if (!ctx.sample)
      return tr('请先新建或打开样品，也可从教学示例开始。',
          'Create or open a sample, or start with an example.');
    if (_input == _Input.sample) return null;
    if (_input == _Input.closed) {
      return ctx.reopen
          ? null
          : tr('本样品没有可恢复的文档，请先关闭一个文档。',
              'Close a document in this sample before trying to reopen it.');
    }

    if (record != null &&
        asset != null &&
        record['asset'] != null &&
        asset['id'] != null &&
        record['asset'] != asset['id'] &&
        _input != _Input.source) {
      return tr('结果与当前原件不一致，请在样品树中重新选择对应版本。',
          'The result belongs to a different source. Select a matching version in the tree.');
    }
    if (_input == _Input.source) {
      return asset == null
          ? tr('请先在样品树中选择或导入一份原件。',
              'Select or import a source in the sample tree.')
          : null;
    }
    if (_input == _Input.open || _input == _Input.view) {
      if (kind == 'table' && meta['xlsx'] != null) {
        return tr('工作簿中的表请使用「编辑数据表」打开。',
            'Use Edit table to open an imported workbook sheet.');
      }
      if (!_curves.contains(kind) && kind != 'structure' && kind != 'table') {
        return tr('请选择光谱、衍射、结构 CIF 或普通文本表。',
            'Choose a spectrum, XRD profile, structure CIF or plain text table.');
      }
      return null;
    }
    final needsCurve = switch (_input) {
      _Input.spectrum ||
      _Input.processed ||
      _Input.pending ||
      _Input.curve ||
      _Input.analyze ||
      _Input.irUv ||
      _Input.uv ||
      _Input.xrd ||
      _Input.series ||
      _Input.raw ||
      _Input.preview ||
      _Input.draft ||
      _Input.undo ||
      _Input.redo =>
        true,
      _ => false,
    };
    if (needsCurve) {
      final xrdAllowed = switch (_input) {
        _Input.curve ||
        _Input.analyze ||
        _Input.pending ||
        _Input.draft ||
        _Input.preview ||
        _Input.undo ||
        _Input.redo =>
          true,
        _ => false,
      };
      if (_input == _Input.xrd && kind != 'xrd') {
        return tr('请选择实测粉末 XRD，横轴应为 2θ (°)。',
            'Select measured powder XRD with a 2θ (°) axis.');
      }
      if (_input == _Input.uv && kind != 'uvvis') {
        return tr('请选择横轴为波长（nm）、纵轴为透过率（T 或 %T）的 UV–Vis 光谱。',
            'Choose UV–Vis transmittance (T or %T) with wavelengths in nm.');
      }
      if (_input == _Input.irUv && kind != 'uvvis' && kind != 'ir') {
        return tr('请选择红外 (cm⁻¹) 或 UV–Vis (nm) 透射或吸光度谱。',
            'Choose an IR (cm⁻¹) or UV–Vis (nm) transmission or absorbance spectrum.');
      }
      if (!_spectra.contains(kind) &&
          !((xrdAllowed || _input == _Input.xrd) && kind == 'xrd')) {
        return xrdAllowed
            ? tr('请选择光谱或实测 XRD，核对横轴单位。',
                'Choose a spectrum or measured XRD and check the axis unit.')
            : tr('请选择拉曼、红外 (cm⁻¹) 或 UV–Vis (nm) 光谱。',
                'Choose Raman or IR (cm⁻¹), or UV–Vis (nm).');
      }
      if (meta['large'] == true) {
        return tr('大型原谱请先在原始数据中选区并使用「派生分析曲线」。',
            'Select a range in the large source and create a derived analysis curve.');
      }
      if (asset?['review_jws'] == true) {
        return tr('旧 JWS 标记待核对，请先「按原件重读 JWS」。',
            'This JWS requires review. Use Read JWS again first.');
      }
      final issue = _axisIssue(asset!, kind, english);
      if (issue != null) return issue;
      if ((_input == _Input.irUv || _input == _Input.uv) &&
          _reflectance(asset, meta)) {
        if (_input == _Input.uv) {
          return tr('反射率 %R 不能用于透射色度，请改选透过率通道（T 或 %T）。',
              'Select transmittance (T or %T) for colorimetry. Reflectance (%R) is unsuitable.');
        }
        return tr('反射率 %R 不适用，请改选透射或吸光度通道。',
            'Reflectance (%R) is incompatible. Choose a transmission or absorbance channel.');
      }
      if (_input == _Input.raw && meta['derivation'] != null) {
        return tr('校正需要原始信号，请返回未派生的原谱。',
            'Correction requires the original signal. Select the original spectrum.');
      }
      if (_input == _Input.series && !_hasSeries(meta)) {
        return tr('请选择 OPUS 序列块或含多条子谱的 SPC。',
            'Select an OPUS series block or an SPC with multiple spectra.');
      }
      if (ctx.frozen && _editSpectrum.contains(id)) {
        return tr('归档版本只读，请返回原件或调整参数生成新版本。',
            'Archived versions are read-only. Open the source or create a new version.');
      }
      if (_input == _Input.processed) {
        if (!ctx.frozen ||
            op != 'preprocess' ||
            record?['id'] == null ||
            trace['output_sha256'] == null) {
          return tr('请先归档预处理结果，再打开该版本。',
              'Archive and open a preprocessing result first.');
        }
        if (ctx.locked ||
            !ctx.exportable ||
            record?['read_only'] == true ||
            data['read_only'] == true ||
            data['exportable'] == false) {
          return tr('此版本缺少可复查的完整处理链，请从原件重新预处理。',
              'Preprocess the source again to obtain a verifiable processing history.');
        }
        if ((params['derivative'] ?? 0) != 0) {
          return tr('导数谱不能直接使用，请打开零阶预处理版本。',
              'Open an archived non-derivative preprocessing result.');
        }
      }
      // A range or a parameter edit alone is discardable. Neither changes
      // the source grid available to Export until a calculation is pending.
      if (_input == _Input.pending &&
          !ctx.pending &&
          !ctx.draft &&
          !ctx.preview &&
          !ctx.selection &&
          !ctx.undo) {
        return tr('还没有可放弃的更改。选区、调整参数或预览后可返回原件。',
            'Select a range, adjust settings or preview a change before discarding edits.');
      }
      if (id == 'spectrum.recipe') {
        if (ctx.locked ||
            record?['read_only'] == true ||
            data['read_only'] == true ||
            _hasManualPeaks(params)) {
          return tr('此版本缺少可复用的完整处理链或含人工复核，请返回原件并重新预览。',
              'This version lacks a reusable method or includes manual review. Return to the source for a new preview.');
        }
        if (!ctx.frozen && (ctx.pending || ctx.draft || ctx.preview)) {
          return tr('请先应用并归档当前更改，再复用已归档方法。',
              'Apply and archive the current changes before reusing a saved method.');
        }
      }
      if (id == 'spectrum.export' &&
          (!ctx.exportable ||
              record?['exportable'] == false ||
              data['exportable'] == false)) {
        return tr('旧版只保留了抽稀预览，请从原件重新计算后导出完整数据。',
            'This version contains only a reduced preview. Recalculate from the source before exporting full data.');
      }
      if (id == 'spectrum.export' &&
          !ctx.frozen &&
          (ctx.pending || ctx.draft || ctx.preview)) {
        return tr('当前更改尚未归档，请先应用并归档，或返回原件再导出。',
            'Apply and archive your changes, or return to the source before exporting.');
      }
      if (_input == _Input.preview && !ctx.preview) {
        return tr('请先预览当前参数，核对曲线后再应用。',
            'Preview the current settings and inspect the curve before applying.');
      }
      if (_input == _Input.draft && !ctx.draft) {
        return tr('没有当前草稿，请先预览并应用处理。',
            'No current draft. Preview and apply your changes first.');
      }
      if (id == 'spectrum.archive' && !ctx.canFreeze) {
        return tr('当前参数与已应用草稿不一致，请核对参数后重新预览并应用。',
            'Check changed settings, then preview and apply again before archiving.');
      }
      if (_input == _Input.undo && !ctx.undo) {
        return tr(
            '还没有可撤销的步骤，请先调整当前谱。', 'Change this spectrum before using Undo.');
      }
      if (_input == _Input.redo && !ctx.redo) {
        return tr('没有可重做的步骤，请先撤销一项更改。', 'Undo a change before using Redo.');
      }
      if (const {
            'peaks',
            'fit',
            'spectrum.advancedFit',
            'spectrum.advancedPeaks'
          }.contains(id) &&
          op == 'preprocess' &&
          params['derivative'] != null &&
          params['derivative'] != 0) {
        return tr('导数谱不适用，请选择原谱或零阶预处理版本。',
            'Select the source or a zero-order processed spectrum instead of a derivative.');
      }
      return null;
    }

    final valid = switch (_input) {
      _Input.sheet => kind == 'table',
      _Input.derivedSheet => kind == 'table' && meta['sheet'] is Map,
      _Input.cif || _Input.model => kind == 'structure',
      _Input.width => kind == 'table' ||
          kind == 'xrd' && const {'fit', 'crystallite'}.contains(op),
      _Input.refine => kind == 'table' ||
          kind == 'xrd' && const {'multiphase', 'cell_refine'}.contains(op),
      _Input.mapped => meta['large'] != true &&
          meta['quality'] is Map &&
          (meta['instrument_text'] is Map || suffix == '.dpt'),
      _Input.jws =>
        const {'.jws', '.jrs'}.contains(suffix) && asset?['review_jws'] != true,
      _Input.reread => asset?['review_jws'] == true,
      _Input.jcamp => meta['jcamp'] is Map,
      _Input.opus =>
        _spectra.contains(kind) && _map(meta['opus'])['series'] is Map,
      _Input.spc =>
        _spectra.contains(kind) && (meta['spc'] is Map || suffix == '.spc'),
      _ => null,
    };
    if (valid == true) return null;
    if (valid == false) {
      if (_input == _Input.derivedSheet) {
        return tr('请先编辑数据表并保存派生版本，再选中该版本。',
            'Use Edit table to save a derived sheet and select that version.');
      }
      if ((_input == _Input.cif || _input == _Input.model) &&
          kind == 'gsas_cif') {
        return tr('这是精修交换文件，请改选结构 CIF 或从实测 XRD 打开 GSAS-II 交换。',
            'This is a refinement exchange file. Select a structure CIF or open GSAS-II exchange from measured XRD.');
      }
      if (_input == _Input.jws && asset?['review_jws'] == true) {
        return tr('旧文件待复核，请先「按原件重读 JWS」。',
            'Use Read JWS again to review this file first.');
      }
      return tr(
          '当前输入不适用，请选择$target。', 'Choose a compatible input · $targetEn.');
    }
    if (_input == _Input.photo &&
        kind == 'gem' &&
        (record == null || id == 'habit_sketch' || id == 'micro_insets') &&
        ctx.hasPhoto) return null;
    if (record == null || (op == null && data.isEmpty)) {
      return tr('请先在分析记录中打开$target。',
          'Open the required analysis record · $targetEn.');
    }
    final model = _map(data['quantitation']);
    final reconstruction = model['reconstruction'];
    final calibration = op == 'quantitation' || op == 'pls';
    final compatible = switch (_input) {
      _Input.record => true,
      _Input.versions => ctx.versions,
      _Input.photo =>
        data['photo_preview'] != null || data['microscopy'] != null,
      _Input.publish => canPublish(record),
      _Input.panels => canPublish(record, panels: true),
      _Input.rows => !const {
            'beam_correction',
            'vendor_comparison',
            'series_trend'
          }.contains(op) &&
          data['rows'] is List &&
          (data['rows'] as List).isNotEmpty,
      _Input.parent => trace['parent'] is String,
      _Input.sheetOrigin => _map(trace['sheet_reference'])['result'] is String,
      _Input.template => _templateOps.contains(op) || researchTemplates.contains(op),
      _Input.repeat => op is String && !_noRepeat.contains(op),
      _Input.edit => (_editOps.contains(op) || researchLabels.containsKey(op)) &&
          (reconstruction == null || params['method_result'] != null),
      _Input.extension => op == 'extension' &&
          const {'parser', 'algorithm', 'export'}.contains(params['kind']),
      _Input.methods => op == 'preprocess',
      _Input.statistics => op == 'spectral_stats',
      _Input.joint => op == 'fit' || op == 'joint_fit',
      _Input.bands => op == 'absorption' || op == 'absorption_bands',
      _Input.baseline => op == 'peaks' && data['prepared_signal'] != true,
      _Input.baselinePeaks => op == 'baselines' &&
          _map(data['baseline_counts'])[id.split('.').last] != null,
      _Input.peakMatch =>
        (op == 'peaks' || op == 'fit') && _spectra.contains(kind),
      _Input.evidence => (op == 'peaks' || op == 'fit') && kind == 'raman',
      _Input.difference => op == 'compare',
      _Input.phases => op == 'multiphase',
      _Input.calibration => calibration,
      _Input.predict => op == 'pls' ||
          op == 'quantitation' &&
              (reconstruction == null ||
                  _map(reconstruction)['status'] == 'pass' &&
                      model['qc_status'] == 'pass'),
      _Input.method =>
        op == 'instrument_method' && _map(data['method'])['mode'] == 'exchange',
      _Input.methodRecord || _Input.methodFile => op == 'instrument_method' &&
          record['id'] is String &&
          (record['id'] as String).isNotEmpty &&
          const {'embedded', 'exchange', 'opaque'}
              .contains(_map(data['method'])['mode']) &&
          (_input == _Input.methodRecord ||
              _map(data['method'])['mode'] != 'embedded'),
      _Input.frames => op == 'series_trend' && _hasFrames(data),
      _Input.derived => op == 'beam_correction' &&
          _map(data['beam_correction'])['can_derive'] == true,
      _ => false,
    };
    if (compatible) return null;
    if (_input == _Input.methodFile &&
        op == 'instrument_method' &&
        _map(data['method'])['mode'] == 'embedded') {
      return tr('内嵌方法没有单独附件。请改用「导出记录 JSON」或选择含附件的方法记录。',
          'An embedded method has no separate file. Export the JSON record or choose a method with an attachment.');
    }
    if (_input == _Input.predict && calibration) {
      return tr('重建或质控尚未通过，请先复核外标和质控记录。',
          'Review the rebuilt calibration and its QC before prediction.');
    }
    if (_input == _Input.photo) {
      return tr('当前记录没有照片，请从「观察记录」添加照片或打开显微测量结果。',
          'Add a photo to an observation or open an existing microscopy result.');
    }
    if (_input == _Input.versions) {
      return tr('没有可比版本，请选择同一原件和方法的另一份可追溯记录。',
          'Select another traceable version of the same source and method.');
    }
    return tr('当前版本不适用，请在分析记录中改选$target。',
        'Choose another analysis record · $targetEn.');
  }
}

bool _hasManualPeaks(Map params) {
  final reviewed = params['reviewed_peaks'];
  return reviewed == true ||
      reviewed is List && reviewed.isNotEmpty ||
      reviewed is Map && reviewed.isNotEmpty;
}

bool _hasFrames(Map data) {
  final valid = _map(data['series_trend'])['valid'];
  return valid is num && valid >= 2;
}

Map _map(Object? value) => value is Map ? value : const {};

String _kind(Map? asset) =>
    (asset?['kind'] ?? '').toString().toLowerCase().trim();

String _suffix(Map? asset) {
  final name =
      (asset?['suffix'] ?? asset?['name'] ?? asset?['path'] ?? _kind(asset))
          .toString();
  return '.${name.split('.').last.toLowerCase()}';
}

// Keep the ingestion rules in the owning editor. Older projects can contain
// partial optional metadata, so only pass the fields consumed by each helper.
bool _reflectance(Map asset, Map meta) => isReflectanceSource({
      'kind': _kind(asset),
      'metadata': {
        'conditions': _map(meta['conditions']),
        if (meta['channels'] is List) 'channels': meta['channels'],
      }
    });

bool _hasSeries(Map meta) {
  final count = _map(meta['spc'])['count'];
  return hasSeriesTrend({
    'opus': _map(meta['opus']),
    if (count is int) 'spc': {'count': count},
  });
}

final _wave = RegExp(r'cm(?:\^?-1|⁻¹)|1/cm|波数|wavenumbers?|ramanshift|拉曼位移');
final _nm = RegExp(r'nm|nanomet(?:er|re)s?|纳米');
final _degrees = RegExp(r'°|deg(?:ree)?s?|2(?:θ|theta|-theta)');
final _space = RegExp(r'\s+');

String? _axisIssue(Map asset, String kind, bool english) {
  final meta = _map(asset['metadata']);
  // Legacy projects may omit a display axis. Preserve their established
  // technique route. Never infer a different quantity from a conflicting axis.
  for (final value in [
    meta['axis'],
    meta['x_unit'],
    asset['axis'],
    asset['x_unit']
  ]) {
    if (value == null || value.toString().trim().isEmpty) continue;
    final label = value
        .toString()
        .toLowerCase()
        .replaceAll(_space, '')
        .replaceAll('−', '-');
    final wave = _wave.hasMatch(label);
    final nm = _nm.hasMatch(label);
    final degrees = _degrees.hasMatch(label);
    final raman = label.contains('raman') || label.contains('拉曼');
    final valid = switch (kind) {
      'uvvis' => nm && !wave && !degrees,
      'xrd' => degrees && !wave && !nm,
      'ir' => wave && !raman && !nm && !degrees,
      'raman' => wave && !nm && !degrees,
      _ => false,
    };
    if (valid) continue;
    final expected = switch (kind) {
      'uvvis' => 'UV–Vis · nm',
      'xrd' => 'XRD · 2θ (°)',
      'ir' => 'IR · cm⁻¹',
      _ => 'Raman · cm⁻¹',
    };
    return english
        ? 'Axis “$value” does not match $expected. Verify the technique and units before import.'
        : '横轴「$value」与 $expected 不符，请核对技术和单位后重新导入。';
  }
  return null;
}

final _separators = RegExp(r'''[\s._,，、·•:：/\\()（）【】\[\]「」'"\-‐‑–—−]+''');
String _key(String value) => value
    .toLowerCase()
    .replaceAll('⁻¹', '-1')
    .replaceAll('＋', '+')
    .replaceAll(_separators, '');

final _byId = {for (final command in commandRegistry) command.id: command};

Iterable<String> _names(ResearchCommand command) sync* {
  yield command.zh;
  yield command.en;
  yield '${command.zh} · ${command.en}';
  yield* command.aliases;
}

final _search = <String, String>{
  for (final c in commandRegistry)
    c.id: [
      c.id,
      ..._names(c),
      c.groupLabel(false),
      c.groupLabel(true),
      c.keywords,
      c.shortcut,
      c.units,
      for (final step in c.steps) ...[step.id, step.zh, step.en, step.shortcut]
    ].map(_key).join(' '),
};

final _stepOwner = <String, String>{
  for (final c in commandRegistry)
    for (final step in c.steps) step.id: c.id
};
final _formerNames = _aliasIndex();
final _editorNames = _aliasIndex(editors: true);
Map<String, String?> _aliasIndex({bool editors = false}) {
  final names = <String, String?>{};
  for (final c in commandRegistry) {
    final terms = editors
        ? [
            for (final step in c.steps) ...[step.zh, step.en]
          ]
        : [..._names(c), c.shortcut, ...c.shortcut.split(' / ')];
    for (final name in terms) {
      final key = _key(name);
      if (key.isEmpty) continue;
      names[key] = names.containsKey(key) && names[key] != c.id ? null : c.id;
    }
  }
  return names;
}

/// IDs are case-sensitive. In 5.1.0, `compare` was the gem action, while the
/// English label `Compare` belonged to `stats`. Never drop that distinction.
String? resolveCommandId(String value) {
  final name = value.trim();
  final exact = _byId[name]?.id ?? _stepOwner[name];
  if (exact != null) return exact;
  final key = _key(name);
  // Standalone routes win over identically worded controls in local editors.
  return _formerNames.containsKey(key) ? _formerNames[key] : _editorNames[key];
}

ResearchCommand commandById(String id) {
  final command = _byId[resolveCommandId(id)];
  if (command == null)
    throw ArgumentError.value(
        id, 'id', 'Unknown or ambiguous research command');
  return command;
}

/// Normalize known aliases without erasing newer or temporarily unavailable
/// entries when an older build saves the same preference file.
List<String> migrateCommandIds(Iterable<Object?> values) => <String>{
      for (final value in values.whereType<String>())
        if (value.trim().isNotEmpty)
          _stepOwner.containsKey(value)
              ? value
              : resolveCommandId(value) ?? value,
    }.toList(growable: false);

const List<ResearchCommand> commandRegistry = [
  ResearchCommand._(
      'home',
      _Section.workspace,
      _Input.any,
      '科研工作台',
      'Workspace',
      '回到当前样品，核对原件、结果和未归档状态。',
      'Return to the sample and check its source, results and draft status.',
      aliases: [
        '样品与分析记录',
        'Samples and analysis records',
        'Research workspace',
        '工作台',
        '样品'
      ],
      keywords: '首页 项目 主页'),
  ResearchCommand._(
      'command.search',
      _Section.workspace,
      _Input.any,
      '搜索工具',
      'Search tools',
      '输入命令、旧名称或快捷键，查看当前可用的操作。',
      'Find an action by name, older wording or shortcut.',
      aliases: ['搜索命令', 'Search commands', '命令面板'],
      keywords: 'palette 搜索 功能 导航',
      shortcut: 'Ctrl+K'),
  ResearchCommand._(
      'sample.tasks',
      _Section.workspace,
      _Input.sample,
      '任务历史',
      'Task history',
      '核对当前样品的任务状态和结果去向。',
      'Check the status and results of tasks for this sample.',
      aliases: ['任务中心', '任务状态'],
      keywords: '历史记录 jobs history'),
  ResearchCommand._(
      'sample.resume',
      _Section.workspace,
      _Input.idle,
      '继续样品',
      'Resume sample',
      '选择已保存的样品，恢复原件和结果文档。',
      'Open an existing sample and resume work on its documents.',
      aliases: ['打开样品', 'Open sample', '选择样品', '继续上次'],
      keywords: '最近 继续 恢复'),
  ResearchCommand._(
      'example.raman',
      _Section.examples,
      _Input.idle,
      '拉曼出峰表',
      'Raman peaks',
      '打开合成拉曼教学样品，扣除基线后复核 464 和 608 cm⁻¹ 双峰。',
      'Inspect the 464 and 608 cm⁻¹ peaks in a synthetic Raman sample.',
      aliases: ['教学示例 · 拉曼出峰表 · 拉曼光谱 寻峰 峰表', '拉曼光谱', 'Raman spectroscopy'],
      keywords: '示例与操作指南 合成谱 532 nm'),
  ResearchCommand._(
      'example.xrd',
      _Section.examples,
      _Input.idle,
      'CIF 与实测 XRD 比对',
      'CIF and XRD',
      '用教学 CIF 与合成偏移谱复核 2θ 零点偏差。',
      'Check the 2θ offset using a teaching CIF and a synthetic profile.',
      aliases: [
        '教学示例 · CIF 与实测 XRD 比对 · 晶体 衍射 粉末比对 合成谱',
        '晶体与衍射',
        'Crystal diffraction'
      ],
      keywords: '示例与操作指南 粉末衍射'),
  ResearchCommand._(
      'example.gem',
      _Section.examples,
      _Input.idle,
      '宝石观察示例',
      'Gem observations',
      '核对三个合成相对密度读数的均值和样本标准差。',
      'Check the mean and sample standard deviation of three synthetic density readings.',
      aliases: ['教学示例 · 宝石观察记录 · 宝石学 相对密度 观察统计', '宝石观察记录'],
      keywords: '示例与操作指南 合成读数'),
  ResearchCommand._(
      'data',
      _Section.samples,
      _Input.idle,
      '样品与数据',
      'Samples and data',
      '浏览样品的测点、测次、原件及其分析记录。',
      'Browse sample points, runs, source files and analysis records.',
      aliases: ['数据', 'Data', '数据与样品', 'Data and samples', '数据 · Data'],
      keywords: '测点与测次 数据树 原件 归档'),
  ResearchCommand._(
      'sample.new',
      _Section.samples,
      _Input.idle,
      '新建样品',
      'New sample',
      '输入样品名称，再导入光谱、结构、照片或表格。',
      'Name the sample before adding spectra, structures, photos or tables.',
      aliases: ['创建样品', '新样品名称', 'Create sample'],
      keywords: '项目 建立 实验'),
  ResearchCommand._(
      'import',
      _Section.samples,
      _Input.idle,
      '导入数据',
      'Import data',
      '工作台中导入到样品，结构页选择 CIF，其他快速页面添加临时文件。导入前核对技术、通道和单位。',
      'Import into a sample in the workspace, open a CIF in Structure, or add temporary files on other quick pages. Check the technique, channels and units.',
      aliases: [
        '导入到样品',
        'Import to sample',
        '导入数据 · 光谱、CIF 或表格',
        '导入文件',
        'Import files',
        '导入到样品 · Import to sample'
      ],
      keywords:
          'CSV TXT TSV Excel XLSX JCAMP-DX JDX OPUS SPC JWS JRS DPT GSAS-II 光谱 结构 表格 批量导入',
      shortcut: 'Ctrl+O'),
  ResearchCommand._(
      'source',
      _Section.samples,
      _Input.source,
      '查看原件',
      'View source',
      '返回当前结果所用的原始数据，保留历史版本。',
      'Return to source data without changing result versions.',
      aliases: ['原始数据', '返回原件', 'Original data', 'stats.step'],
      keywords: 'SHA-256 来源 仪器文本 质检 条件 大谱图 派生分析曲线 区间统计',
      steps: [
        CommandStep('source.step', '切换对照点', 'Step through comparison points',
            '在大型原谱的多通道对照图中先单击实测点，再移动到相邻点。', '← / →'),
        CommandStep('source.zoom', '缩放大型原谱', 'Zoom large source',
            '在大型原谱图中以指针位置为中心缩放，双击复位。', 'Ctrl+滚轮 / Ctrl+wheel'),
        CommandStep('source.pan', '平移大型原谱', 'Pan large source',
            '在大型原谱图中水平移动各通道的共同视野。', 'Shift+拖动 / Shift+drag'),
        CommandStep('source.window', '原谱区间统计', 'Source window statistics',
            '在大型原谱中选择通道和曲线区间。'),
        CommandStep('source.windowCsv', '保存统计并导出当前点 CSV',
            'Save statistics and export points', '先检查所选窗口的实测点数。'),
        CommandStep('source.derive', '派生分析曲线', 'Derive analysis curve',
            '大型光谱先选择适合分析的区间。'),
        CommandStep('source.previousJws', '查看重读前的 JWS 记录',
            'View the previous JWS reading', '已由旧归档原件重读时可查看。'),
        CommandStep('source.opusHistory', '从归档原件读取文件历史', 'Read file history',
            '选中尚未载入历史块的 OPUS。'),
        CommandStep('source.method', '查看采集方法档案', 'Open acquisition method',
            '原件采集回执需关联方法记录。'),
        CommandStep(
            'source.trend', '返回序列趋势', 'Open source trend', '原表来自序列趋势时使用。'),
        CommandStep(
            'source.series', '查看原始序列', 'Open source spectrum', '派生表需保存可追溯的原件。'),
        CommandStep('source.correction', '查看校正结果', 'Open correction result',
            '选中来源为参考校正的派生谱。'),
        CommandStep('source.sheetOrigin', '查看来源', 'View sheet source',
            '切换派生表后，先检查旧版关联结果。'),
        CommandStep('source.sheetRecalculate', '重算派生表图件',
            'Recalculate sheet figures', '对有变动的列重算图件，旧结果保留。'),
        CommandStep('source.methodFile', '查看仪器方法档案', 'Open instrument method',
            '外标重建记录需关联已存方法。'),
        CommandStep('source.calibration', '返回外标来源结果', 'Open calibration source',
            '查看模型记录中关联的外标来源结果。'),
        CommandStep('source.plsSource', '返回 PLS1 来源结果', 'Open PLS1 source',
            '检查定量结果中保存的 PLS1 来源记录。'),
        CommandStep('source.first', '查看首次标定', 'Open original calibration',
            '沿不同于直接来源的初始标定记录回溯。')
      ]),
  ResearchCommand._(
      'open',
      _Section.samples,
      _Input.open,
      '在快速工作区打开',
      'Open in quick workspace',
      '把所选原件交给快速工具，切换前核对文件名。',
      'Open the selected source in the quick tools and check its filename.',
      aliases: [
        '打开原件绘图',
        'Plot source',
        '在工作区打开',
        'Open in workspace',
        '打开原件绘图 · Plot source'
      ],
      keywords: '原件 视图 临时'),
  ResearchCommand._(
      'table',
      _Section.samples,
      _Input.sheet,
      '编辑数据表',
      'Edit table',
      '检查列类型与单位，保存派生版本后再制图。',
      'Check column types and units. Save a derived version before plotting.',
      aliases: ['表格编辑', '普通表格'],
      keywords: '工作表 行列 公式 误差 不确定度 数据清洗 定位 编辑 填充 复制 粘贴 撤销 重做',
      steps: [
        CommandStep('table.selectAll', '全选', 'Select all', '把焦点移到表格，用选区检查复制范围。',
            'Ctrl+A'),
        CommandStep('table.copy', '复制', 'Copy', '选中单元格区域后复制。', 'Ctrl+C'),
        CommandStep(
            'table.paste', '粘贴', 'Paste', '先选目标起始格，再核对粘贴的行列。', 'Ctrl+V'),
        CommandStep('table.undo', '撤销', 'Undo', '表格编辑历史中需有上一步。', 'Ctrl+Z'),
        CommandStep(
            'table.redo', '重做', 'Redo', '先撤销表格修改。', 'Ctrl+Y / Ctrl+Shift+Z'),
        CommandStep(
            'table.locate', '定位', 'Go to cell', '输入要检查的单元格地址。', 'Ctrl+G / F5'),
        CommandStep('table.edit', '编辑 / 填充', 'Edit or fill', '先选区域，再核对将被填入的值。',
            'F2 / Enter / NumpadEnter'),
        CommandStep('table.save', '保存派生版本', 'Save derived version',
            '先修正输入与公式错误，保留原表。', 'Ctrl+S'),
        CommandStep(
            'table.move',
            '移动选中格',
            'Navigate cells',
            '在网格内移动，按住 Shift 扩展选区。',
            '↑ ↓ ← → / Home / End / PageUp / PageDown'),
        CommandStep(
            'table.edge',
            '跳至表格边界',
            'Jump to grid edge',
            'Ctrl 加方向键跳到行或列边界。Home 或 End 配合 Ctrl 定位到首格或末格。按住 Shift 可扩选。',
            'Ctrl+↑ / Ctrl+↓ / Ctrl+← / Ctrl+→ / Ctrl+Home / Ctrl+End'),
        CommandStep('table.extend', '扩展单元格区域', 'Extend cell range',
            '在数据网格中按住 Shift 点选另一格或用方向键扩选。', 'Shift+点选 / Shift+click'),
        CommandStep('table.drag', '图中框选或放大', 'Select or zoom on plot',
            '未启用图表联动选行时框选放大，已启用时框选数据行。', 'Shift+拖动 / Shift+drag'),
        CommandStep('table.check', '检查输入', 'Check input', '查看异常所在地址并定位首错。'),
        CommandStep(
            'table.header', '首行为表头', 'First row as header', '确认首行是标题而非数据。'),
        CommandStep('table.find', '查找替换', 'Find and replace', '检查选区和匹配内容后替换。'),
        CommandStep('table.convert', '类型转换', 'Convert type', '核对选中列及转换失败的行。'),
        CommandStep('table.insertRow', '插入行', 'Insert row', '在表格内选定行位置。'),
        CommandStep('table.deleteRow', '删除行', 'Delete row', '检查将从编辑副本删除的行。'),
        CommandStep(
            'table.insertColumn', '插入列', 'Insert column', '核对目标列与相邻公式。'),
        CommandStep('table.deleteColumn', '删除列', 'Delete column', '先核对列依赖。'),
        CommandStep('table.filter', '筛选保留', 'Filter rows', '在当前列填写筛选条件。'),
        CommandStep('table.asc', '升序', 'Sort ascending', '选择排序列，再核对行对应。'),
        CommandStep('table.desc', '降序', 'Sort descending', '选择排序列，再核对行对应。'),
        CommandStep(
            'table.quantity', '列物理量', 'Column quantity', '指定列承担的物理量和绘图角色。'),
        CommandStep('table.unit', '列单位', 'Column unit', '核对数据与所填单位的一致性。'),
        CommandStep('table.formula', '公式列', 'Formula column', '为数值列输入合法公式。'),
        CommandStep('table.formulaEdit', '修改公式', 'Edit formula', '选中已有公式列。'),
        CommandStep(
            'table.freeze', '固定为数值', 'Freeze values', '核对现有计算值，再解除公式依赖。'),
        CommandStep('table.recalculate', '重算', 'Recalculate', '修改上游列后检查待重算标记。'),
        CommandStep(
            'table.precision', '有效数字', 'Significant figures', '按列设置显示精度。'),
        CommandStep('table.uncertainty', '不确定度显示', 'Show uncertainty',
            '选择已声明的误差或不确定度列。'),
        CommandStep('table.axes', '坐标轴', 'Plot axes', '核对左右轴及自定义刻度。'),
        CommandStep('table.line', '曲线属性', 'Curve properties', '选择联动图中的数据曲线。'),
        CommandStep('table.range', '出图范围', 'Plot limits', '按原始单位设置上下限。'),
        CommandStep('table.label', '标注与局部放大', 'Annotation and inset',
            '检查联动图与放大区，复核轴兼容性。'),
        CommandStep('table.moveLabel', '移动标注', 'Move annotation', '先选择已有标注。'),
        CommandStep('table.linked', '联动图', 'Linked chart', '检查坐标列与误差列均已重算。'),
        CommandStep('table.compare', '跨表对照', 'Compare sheets', '选取可比列并核对单位。'),
        CommandStep(
            'table.keep', '保留草稿关闭', 'Keep draft and close', '确认草稿已暂存，再关闭编辑器。')
      ]),
  ResearchCommand._(
      'doc.next',
      _Section.documents,
      _Input.source,
      '下一文档',
      'Next document',
      '按标签顺序切换到下一份原件或结果。',
      'Activate the next source or result tab.',
      aliases: ['下一个文档'],
      keywords: '标签页 全部文档',
      shortcut: 'Ctrl+Tab'),
  ResearchCommand._(
      'doc.previous',
      _Section.documents,
      _Input.source,
      '上一文档',
      'Previous document',
      '按标签顺序切换到上一份原件或结果。',
      'Activate the preceding source or result tab.',
      aliases: ['上一个文档'],
      keywords: '标签页 全部文档',
      shortcut: 'Ctrl+Shift+Tab'),
  ResearchCommand._(
      'doc.close',
      _Section.documents,
      _Input.source,
      '关闭文档',
      'Close document',
      '关闭当前标签，已归档的原件和结果仍保存在样品中。',
      'Close the active tab and keep its archived source and results.',
      aliases: ['关闭当前标签'],
      keywords: '标签页',
      shortcut: 'Ctrl+W'),
  ResearchCommand._(
      'doc.reopen',
      _Section.documents,
      _Input.closed,
      '恢复关闭的文档',
      'Reopen closed document',
      '恢复当前样品最近关闭的文档。',
      'Restore the most recently closed document in this sample.',
      aliases: ['恢复文档', '重新打开文档'],
      keywords: '标签页 历史',
      shortcut: 'Ctrl+Shift+T'),
  ResearchCommand._(
      'doc.pin',
      _Section.documents,
      _Input.source,
      '固定或取消对照',
      'Pin or unpin comparison',
      '固定当前文档，再切换到另一份文档并排查看。',
      'Pin a document, then select another document for side-by-side review.',
      aliases: ['固定当前文档作对照', '取消固定'],
      keywords: '分屏 比较 参照 A/B'),
  ResearchCommand._(
      'doc.tree',
      _Section.documents,
      _Input.sample,
      '显示或收起样品树',
      'Toggle sample tree',
      '调整样品树的可见性，保留当前选择。',
      'Show or hide the tree and keep the selection.',
      aliases: ['显示样品树', '收起样品树'],
      keywords: '侧栏布局 折叠'),
  ResearchCommand._(
      'doc.info',
      _Section.documents,
      _Input.sample,
      '显示或收起属性',
      'Toggle inspector',
      '查看或收起测量条件、处理参数和来源摘要。',
      'Show or hide measurement conditions, parameters and source details.',
      aliases: ['显示属性', '收起属性', '测量条件与处理参数'],
      keywords: '侧栏布局 检查器'),
  ResearchCommand._(
      'doc.swap',
      _Section.documents,
      _Input.sample,
      '交换侧栏',
      'Swap sidebars',
      '在宽屏布局中交换样品树与属性栏的位置。',
      'Swap the tree and inspector in the wide layout.',
      aliases: ['样品树移至左侧', '样品树移至右侧'],
      keywords: '侧栏布局 换边'),
  ResearchCommand._(
      'doc.reset',
      _Section.documents,
      _Input.sample,
      '恢复默认侧栏与分屏比例',
      'Reset panel layout',
      '恢复默认侧栏位置和对照分屏比例。',
      'Reset sidebar positions and the comparison split ratio.',
      aliases: ['恢复默认布局'],
      keywords: '侧栏布局 宽度'),
  ResearchCommand._(
      'inbox',
      _Section.instruments,
      _Input.sample,
      '仪器档案',
      'Instruments',
      '核对接收样品和技术，再选择档案或目录。',
      'Confirm the receiving sample and technique, then choose a profile or folder.',
      aliases: ['仪器与目录接收', 'Instruments and intake'],
      keywords: '采集 监看 状态 连接'),
  ResearchCommand._(
      'inbox.watch',
      _Section.instruments,
      _Input.sample,
      '监看仪器目录',
      'Watch instrument folder',
      '确认接收样品、采集技术及目录，再核对待导入文件。',
      'Confirm the receiving sample, technique and folder before accepting files.',
      aliases: ['目录监看', '仪器目录接收'],
      keywords: '接收 自动 手动 采集回执'),
  ResearchCommand._(
      'inbox.profiles',
      _Section.instruments,
      _Input.sample,
      '仪器档案与状态',
      'Instrument profiles and status',
      '查看本地档案和历史状态记录，核对采集条件。',
      'Review the local profile and past status checks against acquisition conditions.',
      aliases: ['查看仪器状态'],
      keywords: '设备 厂商 固件 版本'),
  ResearchCommand._(
      'instrument_method',
      _Section.instruments,
      _Input.spectrum,
      '仪器方法记录',
      'Instrument method record',
      '归档方法说明或参数表，复核与原谱的关联。',
      'Archive a method description or parameter table with the source spectrum.',
      aliases: ['归档仪器方法'],
      keywords: '采集 参数表 方法档案 线性外标'),
  ResearchCommand._(
      'source.reread',
      _Section.instruments,
      _Input.reread,
      '按原件重读 JWS',
      'Read JWS again',
      '按归档文件重读疑似旧轴标或信号标记，保留旧记录。',
      'Read a flagged file again and retain its previous interpretation.',
      aliases: ['重读 JWS'],
      keywords: 'JASCO JRS 轴标 复核'),
  ResearchCommand._(
      'files',
      _Section.files,
      _Input.idle,
      '快速文件',
      'Quick files',
      '进入临时文件列表，确认当前原件和勾选顺序。',
      'Open the temporary file list and review the active file and checked order.',
      aliases: ['切换到「文件」页', '文件', '文件列表', 'Files'],
      keywords: '文件树 临时 未归档',
      steps: [
        CommandStep(
            'files.multi',
            '勾选或取消勾选曲线',
            'Toggle checked curve',
            '在快速列表中逐条切换勾选，计算按加入顺序进行。',
            'Ctrl+点选 / Shift+点选 / Ctrl+click / Shift+click'),
        CommandStep('files.pan', '平移快速曲线', 'Pan quick curve',
            '先清除选区，再按住 Shift 拖动以平移视野。', 'Shift+拖动 / Shift+drag'),
        CommandStep('files.full', '全谱', 'Restore full range',
            '在快速区的拟合栏中清空选区、视野和临时拟合结果，再检查全谱。'),
        CommandStep(
            'files.return', '返回光谱', 'Return to spectrum', '从临时拟合图返回当前快速曲线。'),
        CommandStep('files.apply', '应用绘图参数', 'Apply plot settings',
            '在快速区参数栏核对峰阈值、间距和图形设置后点击「应用」。'),
        CommandStep(
            'files.reports', '报告文件夹', 'Report folder', '在本机文件管理器查看报告输出目录。'),
        CommandStep('files.clear', '清空列表', 'Clear file list', '操作前确认当前快速文件列表。')
      ]),
  ResearchCommand._(
      'quick.add',
      _Section.files,
      _Input.idle,
      '添加文件',
      'Add files',
      '打开本机文件选择器，将文件加入快速列表。',
      'Choose local files for the quick file list.',
      aliases: ['快速打开文件'],
      keywords: '临时 添加 导入'),
  ResearchCommand._(
      'quick.folder',
      _Section.files,
      _Input.idle,
      '添加文件夹或数据包',
      'Add folder or package',
      '选择目录或数据包，导入后核对文件列表。',
      'Choose a folder or package and check the imported file list.',
      aliases: [
        '添加文件夹 / 数据包',
        '导入文件夹或数据包',
        '导入文件夹',
        'Add folder / package',
        'Import folder or package',
        'Import folder'
      ],
      keywords: '快速目录 批量'),
  ResearchCommand._(
      'quick.archive',
      _Section.files,
      _Input.quickFile,
      '归档当前文件',
      'Archive file',
      '核对当前文件的归档来源，未归档时选择目标样品。',
      'Check where the current file came from or choose its destination sample.',
      aliases: ['归档当前文件 / 查看来源', 'Archive / View source'],
      keywords: '临时文件 归档到样品 来源'),
  ResearchCommand._('quick.recent', _Section.files, _Input.idle, '最近打开',
      'Recent files', '从近期文件记录重新打开快速文件。', 'Reopen a file from the recent list.',
      aliases: ['最近文件'], keywords: '历史 快速'),
  ResearchCommand._(
      'quick.group',
      _Section.files,
      _Input.quick,
      '切换文件树分组',
      'Group quick files',
      '在按文件夹和按格式分组之间切换。',
      'Group files by folder or format.',
      aliases: ['切换文件树分组（文件夹 / 格式）', '按文件夹', '按格式'],
      keywords: '目录 分类 文件树'),
  ResearchCommand._(
      'quick.sheet',
      _Section.files,
      _Input.quickTable,
      '打开工作表',
      'Open worksheet',
      '查看当前文件前 80 行，再核对转换或导出选项。',
      'Inspect the first 80 rows before conversion or export.',
      aliases: ['载入当前文件前 80 行'],
      keywords: '长转宽 宽转长 多级表头 LaTeX Markdown HTML',
      steps: [
        CommandStep(
            'quick.sheet.latex', '导出 LaTeX', 'Export LaTeX', '选择快速文件中的普通表。'),
        CommandStep('quick.sheet.markdown', '导出 Markdown', 'Export Markdown',
            '选择快速文件中的普通表。'),
        CommandStep(
            'quick.sheet.html', '导出 HTML', 'Export table HTML', '选择快速文件中的普通表。'),
        CommandStep(
            'quick.sheet.long2wide', '长→宽', 'Long to wide', '核对原表标识列与数值列。'),
        CommandStep(
            'quick.sheet.wide2long', '宽→长', 'Wide to long', '检查要展开的数据列。'),
        CommandStep(
            'quick.sheet.grouped', '多级表头', 'Grouped headers', '核对快速工作表的标题行。')
      ]),
  ResearchCommand._(
      'preprocess',
      _Section.spectra,
      _Input.spectrum,
      '预处理',
      'Preprocess',
      '在当前光谱上设置处理步骤，先预览再应用。',
      'Set processing steps for the active spectrum, then preview and apply.',
      aliases: ['光谱预处理', '预处理光谱', 'Preprocessing'],
      keywords: '拉曼 红外 UV-Vis 基线 平滑 归一化',
      steps: [
        CommandStep(
            'preprocess.spike', '尖峰', 'Spikes', '专业模式下检查候选，可仅标记或在派生版修复。'),
        CommandStep('preprocess.grid', '重采样步长', 'Resampling step',
            '按横轴单位设置步长，零保留原始网格。'),
        CommandStep(
            'preprocess.derivative', '求导', 'Derivative', '专业模式选择阶数，复核变化后的单位。')
      ]),
  ResearchCommand._(
      'peaks',
      _Section.spectra,
      _Input.curve,
      '找峰',
      'Peaks',
      '核对当前谱、范围和峰距单位，查看候选峰表。',
      'Review the active trace, interval and distance unit before inspecting peaks.',
      aliases: ['寻峰', '峰位提取', 'Peak picking', 'Peak detection', 'Find peaks'],
      keywords: '峰位 峰高 阈值 峰表 XRD',
      steps: [
        CommandStep(
            'peaks.step', '切换复核峰', 'Step through peaks', '在峰表复核区选择峰位。', '← / →')
      ]),
  ResearchCommand._(
      'fit',
      _Section.spectra,
      _Input.curve,
      '分峰拟合',
      'Peak fitting',
      '核对当前范围与峰型，检查残差和收敛情况。',
      'Review the fit range and line shape, then check residuals and convergence.',
      aliases: ['峰型拟合', '多峰拟合', 'Peak fit', 'Fit peaks'],
      keywords: '高斯 洛伦兹 伪Voigt 拟合误差 半高全宽 半高宽 FWHM XRD',
      steps: [
        CommandStep(
            'fit.seeds', '图上设初峰', 'Pick fit seeds', '点击选区内的峰位、拖动初峰并重新预览。'),
        CommandStep('fit.auto', '自动初选', 'Auto seeds', '已设置手动初峰时可重置。'),
        CommandStep('fit.lock', '固定峰位', 'Fix center', '先指定初始峰及中心位置。'),
        CommandStep('fit.width', '共享峰宽', 'Share FWHM', '结合实际峰型决定是否共享。'),
        CommandStep(
            'fit.eta', '共享混合系数', 'Share mixing ratio', '在专业模式下选择伪 Voigt 峰型。')
      ]),
  ResearchCommand._(
      'spectrum.range',
      _Section.spectra,
      _Input.curve,
      '设置光谱区间',
      'Set spectrum range',
      '输入递增的上下限，核对横轴单位和选区点数。',
      'Enter increasing limits and check the axis unit and selected point count.',
      aliases: ['设置选区', '分析范围', '区间选择', '框选', '选区', 'Range'],
      keywords: '裁剪 拖选 范围 全谱',
      steps: [
        CommandStep('spectrum.range.channel', '选择通道', 'Choose channel',
            '在原件检查器确认信号。切换前核对未归档的草稿和选区。'),
        CommandStep('spectrum.range.locate', '定位实测点', 'Locate measured point',
            '点击曲线或用数据行定位，核对横轴与原始行。', '↑ / ↓'),
        CommandStep(
            'spectrum.range.select',
            '连续选择谱点',
            'Extend spectrum selection',
            '在数据表中先定位一行，再扩展选区。',
            'Shift+↑ / Shift+↓'),
        CommandStep('spectrum.range.copy', '复制选区', 'Copy selected rows',
            '在光谱数据表复制当前范围，峰表复制当前结果行。', 'Ctrl+C'),
        CommandStep('spectrum.range.zoom', '缩放', 'Zoom', '改变视野后按区间数值核对实际选择。'),
        CommandStep('spectrum.range.pan', '平移', 'Pan', '拖动画布调整可见范围。'),
        CommandStep('spectrum.range.reset', '复位视野', 'Reset spectrum view',
            '清除缩放，保留选区和参数。')
      ]),
  ResearchCommand._(
      'spectrum.baseline',
      _Section.spectra,
      _Input.spectrum,
      '基线校正',
      'Baseline correction',
      '选择基线校正方法，预览并核对峰形。',
      'Select a baseline method for the range and inspect the resulting peak shapes.',
      aliases: [
        '扣除基线',
        '重设两端',
        '扣底',
        '基线扣除',
        'Baseline removal',
        '校正基线',
        'Correct baseline'
      ],
      keywords: '拉曼 背景 校正',
      steps: [
        CommandStep('spectrum.baseline.anchors', '编辑锚点', 'Edit anchors',
            '选择手动锚点，覆盖选区两端，拖动中间锚点。'),
        CommandStep('spectrum.baseline.ends', '重置为两端锚点', 'Reset to endpoints',
            '清除中间锚点，用选区两端的实测值重置基线。'),
        CommandStep('spectrum.baseline.coordinates', '锚点坐标',
            'Anchor coordinates', '按输入信号单位核对每个锚点。')
      ]),
  ResearchCommand._(
      'spectrum.smooth',
      _Section.spectra,
      _Input.spectrum,
      '平滑',
      'Smoothing',
      '设置窗口并对照原件，检查窄峰是否受影响。',
      'Set a window and compare narrow peaks with the source.',
      aliases: ['光谱平滑', 'Smooth', '去噪与平滑', '比较两次'],
      keywords: '降噪 窗口',
      steps: [
        CommandStep('spectrum.smooth.compare', '对照平滑方法', 'Compare smoothing',
            '专业模式下选择区别于当前方法的平滑方式。')
      ]),
  ResearchCommand._(
      'spectrum.normalize',
      _Section.spectra,
      _Input.spectrum,
      '归一化',
      'Normalize',
      '比较谱形前选择缩放方式，定量时另行核对绝对强度。',
      'Choose a scaling method for shape comparison. Check absolute intensity separately.',
      aliases: ['强度归一化', 'Normalization'],
      keywords: '标准化 谱形 强度'),
  ResearchCommand._(
      'spectrum.preview',
      _Section.spectra,
      _Input.curve,
      '预览',
      'Preview',
      '按当前原件、参数和区间试算，检查处理效果。',
      'Preview the current source, settings and range before applying changes.',
      aliases: ['预览光谱', '试算'],
      keywords: '处理 预览 计算',
      steps: [
        CommandStep('spectrum.preview.auto', '轻量自动预览', 'Auto preview',
            '专业模式下对不超过 5000 点的非拟合选区启用。'),
        CommandStep('spectrum.preview.cancel', '取消试算', 'Cancel trial',
            '只在可取消的计算任务运行时可用。')
      ]),
  ResearchCommand._(
      'spectrum.apply',
      _Section.spectra,
      _Input.preview,
      '应用',
      'Apply',
      '将当前有效预览应用为未归档草稿。',
      'Use the current preview as an unarchived draft.',
      aliases: ['应用到草稿', '应用光谱'],
      keywords: '应用处理 未归档'),
  ResearchCommand._(
      'spectrum.archive',
      _Section.spectra,
      _Input.draft,
      '归档',
      'Archive',
      '把已应用的草稿保存为带来源和参数的结果版本。',
      'Save the applied draft as a result version with its source and parameters.',
      aliases: ['归档结果', '归档光谱'],
      keywords: '冻结 保存版本 追溯'),
  ResearchCommand._(
      'spectrum.compare',
      _Section.spectra,
      _Input.curve,
      '叠加光谱对照',
      'Compare overlaid spectra',
      '选择技术与横纵单位一致、范围有交集的参考曲线，仅叠加显示。',
      'Overlay a trace with matching technique, units and overlapping range for visual comparison only.',
      aliases: ['叠加对照', '样品叠加', '叠加', 'Overlay'],
      keywords: '对照 比较 原件 光谱叠加',
      steps: [
        CommandStep('spectrum.compare.layers', '谱线图层', 'Spectrum layers',
            '调整对照和结果图层显示，输入层保留。'),
        CommandStep(
            'spectrum.compare.remove', '移除对照谱', 'Remove overlay', '已叠加参考曲线时可用。')
      ]),
  ResearchCommand._(
      'spectrum.undo',
      _Section.spectra,
      _Input.undo,
      '撤销光谱操作',
      'Undo spectrum change',
      '回到当前谱的上一步草稿状态。',
      'Restore the preceding draft state for this spectrum.',
      aliases: ['撤销处理'],
      keywords: '撤回 草稿',
      shortcut: 'Ctrl+Z'),
  ResearchCommand._(
      'spectrum.redo',
      _Section.spectra,
      _Input.redo,
      '重做光谱操作',
      'Redo spectrum change',
      '恢复上次撤销的草稿状态。',
      'Restore the last undone change to this spectrum.',
      aliases: ['重做处理'],
      keywords: '恢复 草稿',
      shortcut: 'Ctrl+Y / Ctrl+Shift+Z'),
  ResearchCommand._(
      'spectrum.discard',
      _Section.spectra,
      _Input.pending,
      '放弃未归档草稿',
      'Discard unarchived draft',
      '确认后清除当前谱的选区、参数更改、预览与未归档草稿，返回原件。保留归档版本。',
      'Confirm to clear the selected range, settings, preview and draft on this spectrum. The source and archives are preserved.',
      aliases: ['放弃草稿', '舍弃预览', '放弃本次编辑'],
      keywords: '返回原件 选区 参数 预览 草稿 reset changes'),
  ResearchCommand._(
      'spectrum.continuePeaks',
      _Section.spectra,
      _Input.processed,
      '接着找峰',
      'Find peaks on processed spectrum',
      '以已归档的零阶预处理版本为父版本，核对通道和范围后找峰。',
      'Check the channel and range before finding peaks on a verified preprocessing result.',
      aliases: ['预处理后找峰', '用处理谱找峰'],
      keywords: '父版本 零阶 下游 寻峰'),
  ResearchCommand._(
      'spectrum.continueFit',
      _Section.spectra,
      _Input.processed,
      '接着拟合',
      'Fit processed spectrum',
      '从可复查的预处理版本继续分峰，核对输入区间与拟合参数。',
      'Fit peaks on a verified preprocessing result and review the input range and settings.',
      aliases: ['预处理后拟合', '用处理谱分峰拟合'],
      keywords: '父版本 零阶 下游 分峰'),
  ResearchCommand._(
      'spectrum.advancedPreprocess',
      _Section.spectra,
      _Input.spectrum,
      '专业预处理',
      'Advanced preprocessing',
      '从原件启动完整参数编辑，核对尖峰、重采样、平滑、基线和导数。',
      'Review spikes, resampling, smoothing, baseline and derivatives in the full editor.',
      aliases: ['完整预处理', '预处理对话框'],
      keywords: 'SG Savitzky-Golay Haar 去尖峰 重采样'),
  ResearchCommand._(
      'spectrum.advancedPeaks',
      _Section.spectra,
      _Input.curve,
      '专业找峰',
      'Advanced peak picking',
      '打开独立找峰窗口，核对输入谱、通道、峰距和阈值。',
      'Open the full peak editor to verify channel, minimum distance and threshold.',
      aliases: ['完整找峰', '找峰对话框'],
      keywords: '原件分析 寻峰 阈值'),
  ResearchCommand._(
      'spectrum.advancedFit',
      _Section.spectra,
      _Input.curve,
      '专业分峰拟合',
      'Advanced peak fitting',
      '打开独立拟合窗口，核对输入谱、区间、初始峰和约束。',
      'Open the fit editor and check the input spectrum, range, seeds and constraints.',
      aliases: ['完整拟合', '分峰拟合对话框'],
      keywords: '独立窗口 手动初始峰 共享半高全宽 共享半高宽 约束',
      steps: [
        CommandStep('spectrum.advancedFit.closeEditor', '关闭编辑窗口',
            'Close editor', '独立编辑器中确认保留、继续或放弃未归档的修改。', 'Ctrl+W / Esc')
      ]),
  ResearchCommand._(
      'absorption',
      _Section.spectra,
      _Input.irUv,
      '吸光度换算',
      'Absorbance conversion',
      '核对通道的透过率单位或已知吸光度，然后转换。',
      'Check whether the channel uses transmittance, percent or absorbance.',
      aliases: ['透过率转吸光度'],
      keywords: '%T T A 透射 红外 紫外'),
  ResearchCommand._(
      'absorption_bands',
      _Section.spectra,
      _Input.bands,
      '吸收带与特征窗口',
      'Absorption bands and windows',
      '在吸光度结果上设置特征窗口，核对边界和单位。',
      'Define feature windows on an absorbance result and verify limits and units.',
      aliases: ['调整吸收窗口', '吸收带'],
      keywords: '吸收峰 区间 光谱'),
  ResearchCommand._(
      'beam_correction',
      _Section.spectra,
      _Input.raw,
      '样品与参考校正',
      'Sample and reference correction',
      '指定样品、参考和可选暗信号，核对角色与对齐方式。',
      'Assign sample, reference and optional dark signals, then check alignment.',
      aliases: ['样品参考校正'],
      keywords: '暗电流 空白 透射 单光束 双光束'),
  ResearchCommand._(
      'series_trend',
      _Section.spectra,
      _Input.series,
      '序列特征窗趋势',
      'Series window trends',
      '在 OPUS 或 SPC 序列上指定窗口，检查每帧读数与缺失。',
      'Inspect per-frame measurements and gaps in an OPUS or SPC window.',
      aliases: ['序列趋势'],
      keywords: '序列光谱 子谱 时间 趋势 峰高 面积'),
  ResearchCommand._(
      'baselines',
      _Section.spectra,
      _Input.curve,
      '基线比较',
      'Compare baselines',
      '在同一曲线上检查不同扣底方法对应的峰表。',
      'Compare peak lists from multiple baselines on the same trace.',
      aliases: ['多基线比较'],
      keywords: 'AsLS SNIP 线性基线 对比'),
  ResearchCommand._(
      'spectral_map',
      _Section.spectra,
      _Input.sheet,
      '光谱面扫描',
      'Spectral map',
      '从测点表选择空间坐标和光谱指标，检查缺测点。',
      'Choose spatial coordinates and a spectral metric, then inspect missing points.',
      aliases: ['光谱面扫'],
      keywords: '位置 扫描 映射 热图'),
  ResearchCommand._(
      'joint_fit',
      _Section.spectra,
      _Input.joint,
      '联合拟合',
      'Joint fit',
      '选取单次拟合结果，复核区段来源及共享参数。',
      'Select fitted segments and verify their sources and shared parameters.',
      aliases: ['分区与跨样品联合拟合', '编辑联合拟合'],
      keywords: '跨样品 多区间'),
  ResearchCommand._(
      'result.methods',
      _Section.spectra,
      _Input.methods,
      '对照处理方案',
      'Compare processing methods',
      '从当前预处理版本建立方案对照，核对来源。',
      'Compare methods using the selected preprocessing version.',
      aliases: ['处理方案对照'],
      keywords: '光谱 方法 比较'),
  ResearchCommand._(
      'result.baselines',
      _Section.spectra,
      _Input.baseline,
      '从峰表比较基线',
      'Compare baselines from peaks',
      '从当前原谱峰表建立基线比较记录。',
      'Start a baseline comparison from the current source peak list.',
      aliases: ['比较基线'],
      keywords: '峰表扣底'),
  ResearchCommand._(
      'result.peaks.none',
      _Section.spectra,
      _Input.baselinePeaks,
      '不扣基线生成峰表',
      'Create peaks without baseline removal',
      '按比较记录中的原始曲线生成独立峰表。',
      'Save a separate peak list using the original trace from the comparison.',
      aliases: ['不扣基线'],
      keywords: '基线比较 原始'),
  ResearchCommand._(
      'result.peaks.linear',
      _Section.spectra,
      _Input.baselinePeaks,
      '线性基线生成峰表',
      'Create peaks with a linear baseline',
      '将比较中的线性扣底方案用于独立峰表。',
      'Save a separate peak list using the compared linear baseline.',
      aliases: ['线性基线'],
      keywords: '基线比较 线性扣底'),
  ResearchCommand._(
      'result.peaks.asls',
      _Section.spectra,
      _Input.baselinePeaks,
      'AsLS 基线生成峰表',
      'Create peaks with AsLS',
      '按比较中的 AsLS 处理方案建立独立峰表。',
      'Save a separate peak list using the compared AsLS settings.',
      aliases: ['AsLS'],
      keywords: '基线比较 非对称最小二乘'),
  ResearchCommand._(
      'result.peaks.snip',
      _Section.spectra,
      _Input.baselinePeaks,
      'SNIP 基线生成峰表',
      'Create peaks with SNIP',
      '按比较中的 SNIP 处理方案建立独立峰表。',
      'Save a separate peak list using the compared SNIP settings.',
      aliases: ['SNIP'],
      keywords: '基线比较'),
  ResearchCommand._(
      'result.seriesTable',
      _Section.spectra,
      _Input.frames,
      '生成逐帧数据表',
      'Create per-frame table',
      '把有效序列趋势读数保存为可追溯的数据表。',
      'Turn valid series measurements into a traceable table.',
      aliases: ['逐帧表'],
      keywords: '派生 趋势 序列 导出'),
  ResearchCommand._(
      'result.derived',
      _Section.spectra,
      _Input.derived,
      '生成派生谱',
      'Create derived spectrum',
      '从可用的校正结果生成派生光谱，保留样品与参考来源。',
      'Create a derived spectrum and retain links to sample and reference inputs.',
      aliases: ['派生光谱'],
      keywords: '参考校正 来源'),
  ResearchCommand._(
      'quick.fit',
      _Section.spectra,
      _Input.quickCurve,
      '快速分峰拟合',
      'Quick peak fit',
      '检查快速文件、峰数和拟合范围，查看临时结果。',
      'Check the quick file, peak count and interval before reviewing the temporary fit.',
      aliases: ['峰拟合（选中峰）', '峰拟合'],
      keywords: '快速分析'),
  ResearchCommand._(
      'quick.fitRange',
      _Section.spectra,
      _Input.quickRange,
      '快速选区拟合',
      'Quick fit in selection',
      '仅拟合快速区内明确选中的区间。',
      'Fit only the explicitly selected quick-file interval.',
      aliases: ['对选区拟合', '拟合选区'],
      keywords: '选中峰'),
  ResearchCommand._(
      'quick.peaks',
      _Section.spectra,
      _Input.quickCurve,
      '快速峰位表',
      'Quick peak list',
      '查看当前快速曲线的候选峰位和相对强度。',
      'Inspect candidate positions and relative intensities for the quick curve.',
      aliases: ['峰位表'],
      keywords: '找峰 快速'),
  ResearchCommand._(
      'quick.peakTable',
      _Section.spectra,
      _Input.quickCurve,
      '峰表与数据',
      'Peak table and data',
      '查看峰表，或切换到当前文件的数据行。',
      'Review peaks or switch to the active file data rows.',
      aliases: ['峰表与数据表'],
      keywords: '数据表 快速'),
  ResearchCommand._(
      'quick.average',
      _Section.spectra,
      _Input.quickMany,
      '平均光谱',
      'Average spectra',
      '仅平均勾选的曲线，计算前核对横轴和重叠区间。',
      'Average only checked curves after checking compatible axes and overlap.',
      aliases: ['平均'],
      keywords: 'average 多谱'),
  ResearchCommand._(
      'quick.subtract',
      _Section.spectra,
      _Input.quickPair,
      '相减 A−B',
      'Subtract A−B',
      '按勾选顺序从第一条曲线扣除第二条。',
      'Subtract the second checked curve from the first.',
      aliases: ['A−B', '相减 A-B'],
      keywords: '差谱 subtract'),
  ResearchCommand._(
      'quick.subtract_k',
      _Section.spectra,
      _Input.quickPair,
      '交互相减',
      'Scaled subtraction',
      '核对系数 k，按 A−k·B 比较两条已勾选曲线。',
      'Check k before subtracting k times B from A.',
      aliases: ['A−k·B'],
      keywords: '相减 系数 差谱 subtract_k'),
  ResearchCommand._(
      'quick.concat',
      _Section.spectra,
      _Input.quickMany,
      '拼接',
      'Stitch spectra',
      '核对勾选曲线的顺序、单位与交叠区，再拼接。',
      'Check curve order, units and overlap before stitching.',
      aliases: ['拼接光谱'],
      keywords: '合并 concat'),
  ResearchCommand._(
      'quick.replace',
      _Section.spectra,
      _Input.quickReplace,
      '谱段替换',
      'Replace interval',
      '用第二条勾选曲线替换第一条的指定谱段。优先采用手填的两个端点，均留空时采用选区。',
      'Replace a segment of the first checked curve using the second. Enter both limits or leave both blank to use the selection.',
      aliases: ['用 B 替换 A 的选区'],
      keywords: 'replace 区间'),
  ResearchCommand._('emission_cie', _Section.spectra, _Input.sheet,
      '发射光谱 CIE 色品图', 'Emission chromaticity',
      '对校正过的发射谱积分，比较色品坐标。', 'Integrate corrected emission spectra and compare chromaticities.',
      keywords: '发光 色度 光致发光 CIE'),
  ResearchCommand._('mossbauer', _Section.spectra, _Input.sheet,
      '⁵⁷Fe 穆斯堡尔谱双峰拟合', '⁵⁷Fe Mössbauer doublets',
      '指定速度标定与双峰初值，核对拟合分量和残差。', 'Calibrate velocity, fit doublets and inspect residuals.',
      keywords: '铁 穆斯堡尔谱 四极分裂 双峰 Mössbauer'),
  ResearchCommand._('spectral_volume', _Section.spectra, _Input.sheet,
      '三维光谱体与体素原谱', 'Spectral volume and voxel spectrum',
      '逐体素分解，点选切片查看原始光谱。', 'Decompose spectra by voxel and inspect the original spectrum at a selected point.',
      keywords: '光谱成像 深度 三维 光致发光 体绘制 光谱体 断层'),
  ResearchCommand._(
      'structure',
      _Section.crystal,
      _Input.idle,
      '结构',
      'Structure',
      '切换到晶体工作区，核对当前模型或导入 CIF。',
      'Open the structure workspace and verify the active model or load a CIF.',
      aliases: ['切换到「结构」页', '结构页', '当前结构', '隐藏晶胞', '隐藏晶轴', 'CrystalWalk 三维'],
      keywords: '三维 晶体',
      steps: [
        CommandStep('structure.cell', '显示晶胞', 'Toggle unit cell', '先载入当前模型。'),
        CommandStep(
            'structure.axes', '显示晶轴', 'Toggle crystal axes', '先载入当前模型。'),
        CommandStep('structure.return', '看三维', 'Return to 3D',
            '在快速结构页查看模拟或实测比对后，切回当前模型。'),
        CommandStep('structure.resetView', '复位视角', 'Reset view', '回到当前模型默认视角。'),
        CommandStep(
            'structure.element', '应用元素', 'Apply element', '点选原子并设置目标元素。'),
        CommandStep(
            'structure.delete', '删除', 'Delete atom', '确认在当前结构编辑副本中选中的原子。'),
        CommandStep('structure.move', '移动', 'Move atom', '选中原子并填写坐标。'),
        CommandStep('structure.add', '加原子', 'Add atom', '核对元素和位置后添加。'),
        CommandStep('structure.bonds', '重建键', 'Rebuild bonds', '修改原子后复核键连接。'),
        CommandStep('structure.supercell', '超胞', 'Supercell', '设置 a、b、c 扩胞倍数。'),
        CommandStep('structure.reset', '重置编辑', 'Reset edits', '确认正在编辑的结构副本。'),
        CommandStep('structure.reindex', '重建结构索引', 'Rebuild structure index',
            '核对本地结构库。'),
        CommandStep(
            'structure.undo', '撤销结构编辑', 'Undo structure edit', '先在结构中执行编辑操作。'),
        CommandStep(
            'structure.redo', '重做结构编辑', 'Redo structure edit', '先撤销结构编辑。')
      ]),
  ResearchCommand._(
      'cif',
      _Section.crystal,
      _Input.idle,
      '导入 CIF',
      'Open CIF',
      '打开晶体结构文件，核对晶胞和原子位点。',
      'Open a structure file and inspect its unit cell and atomic sites.',
      aliases: ['打开 CIF', 'Import CIF', '导入 CIF…'],
      keywords: '晶体 结构 文件 CIF2'),
  ResearchCommand._(
      'crystal',
      _Section.crystal,
      _Input.model,
      '三维测量',
      '3D measurement',
      '在当前结构上依次点选原子，检查距离、夹角或二面角。',
      'Select atoms in order to measure a distance, angle or dihedral in this model.',
      aliases: ['3D measurements', '点选测量'],
      keywords: '键长 键角 二面角 周期 晶体 三维 原子 扩胞',
      steps: [
        CommandStep(
            'crystal.distance', '测距', 'Measure distance', '在当前结构上依次选择两个原子。'),
        CommandStep('crystal.angle', '测角', 'Measure angle', '依次点三个原子，第二个为顶点。'),
        CommandStep(
            'crystal.dihedral', '二面角', 'Measure dihedral', '依次选取四个位点，检查所选周期像。'),
        CommandStep(
            'crystal.axes', '沿轴看', 'View along axis', '选择晶轴方向，再核对可见原子。'),
        CommandStep('crystal.blank', '空白晶格设计', 'Blank lattice designer',
            'CrystalWalk 独立设计器打开空白晶格，不载入当前 CIF。')
      ]),
  ResearchCommand._(
      'crystal_view',
      _Section.crystal,
      _Input.cif,
      '晶胞视角',
      'Unit-cell view',
      '查看晶胞投影和旋转视角，核对所选结构。',
      'Check the projected cell and rotate the selected structure.',
      aliases: ['调整晶胞视角', '结构同步旋转'],
      keywords: '投影 方向 视图'),
  ResearchCommand._(
      'section',
      _Section.crystal,
      _Input.cif,
      '晶面切片',
      'Section',
      '设置晶面指数与切片范围，复核选中原子及邻近位点。',
      'Set Miller indices and slice limits, then inspect selected atoms and neighbors.',
      aliases: ['晶面切片与测量', '修改切片与原子选择'],
      keywords: 'hkl 邻近位点 原子 测量'),
  ResearchCommand._(
      'lattice',
      _Section.crystal,
      _Input.idle,
      '晶胞几何',
      'Lattice',
      '输入晶胞参数或使用当前结构，核对晶面与晶向。',
      'Enter cell parameters or use the active structure to inspect planes and directions.',
      aliases: ['七晶系计算器', '修改晶面与晶向'],
      keywords: '晶胞 晶系 晶面间距 晶向 夹角'),
  ResearchCommand._(
      'cell',
      _Section.crystal,
      _Input.cif,
      '晶胞参数表',
      'Unit-cell parameters',
      '按所选结构生成晶胞参数记录。',
      'Record unit-cell parameters from the selected structure.',
      aliases: ['晶胞参数'],
      keywords: 'a b c α β γ 体积'),
  ResearchCommand._(
      'sites',
      _Section.crystal,
      _Input.cif,
      '分数坐标与占位率表',
      'Fractional coordinates and occupancy',
      '逐位点检查分数坐标、元素与占位。',
      'Review fractional coordinates, elements and occupancy site by site.',
      aliases: ['分数坐标及占位表', '分数坐标及占位', '生成位点表', '独立位点表'],
      keywords: '原子 位点 部分占位'),
  ResearchCommand._(
      'quick.snapshot',
      _Section.crystal,
      _Input.quickCif,
      '另存当前视角',
      'Save current view',
      '保存快速区当前晶体模型的可见视角。',
      'Save the current view of the quick crystal model.',
      aliases: ['保存当前视角'],
      keywords: '视图 结构 截图'),
  ResearchCommand._(
      'quick.molecule',
      _Section.crystal,
      _Input.quick,
      '画分子',
      'Draw molecule',
      '在分子编辑器绘制结构并生成 SMILES。',
      'Draw a molecular structure in the editor and generate SMILES.',
      aliases: ['画分子…', '分子结构图（SMILES → 2D/3D）'],
      keywords: '分子 化学式 二维 三维',
      steps: [
        CommandStep('quick.molecule.smiles', '生成 SMILES', 'Generate SMILES',
            '检查元素、键和连接关系。'),
        CommandStep('quick.molecule.2d', '生成 2D', 'Generate 2D',
            '在绘图页的分子结构图中填写 SMILES。'),
        CommandStep('quick.molecule.3d', '生成 3D', 'Generate 3D',
            '在绘图页输入有效 SMILES 并核对组件状态。'),
        CommandStep('quick.molecule.interactive', '交互 3D', 'Interactive 3D',
            '从绘图页打开分子模型。'),
        CommandStep('quick.molecule.png', '保存 PNG', 'Save molecule PNG',
            '回到绘图页核对 SMILES 后保存。'),
        CommandStep('quick.molecule.svg', '保存 SVG', 'Save molecule SVG',
            '回到绘图页核对 SMILES 后保存。')
      ]),
  ResearchCommand._('adp_table', _Section.crystal, _Input.cif,
      '各向异性位移参数表', 'Anisotropic displacement table',
      '从 CIF 读取六个位移分量和标准不确定度。', 'Read displacement components and their standard uncertainties from a CIF.',
      keywords: 'ADP Uij Bij 位移 张量'),
  ResearchCommand._('adp_ellipsoids', _Section.crystal, _Input.cif,
      '位移椭球与配位', 'Displacement ellipsoids',
      '选择配位中心与概率，叠加局部或整体多面体。', 'Choose a site and probability to show ellipsoids and coordination polyhedra.',
      keywords: 'ADP 椭球 50 99 ORTEP 多面体'),
  ResearchCommand._('coordination_ivton', _Section.crystal, _Input.cif,
      '配位多面体参数', 'Coordination metrics',
      '选定邻位和键价参数，核对体积、键价和与形状指标。', 'Inspect polyhedral geometry, bond valence and IVTON metrics.',
      keywords: '键价和 BVS IVTON 畸变指数'),
  ResearchCommand._('tilt_modes', _Section.crystal, _Input.cif,
      '八面体倾转与位移模式', 'Octahedral tilt and displacement modes',
      '比较母相与子相 CIF，分解倾转并显示位移箭头。', 'Compare parent and child structures and project tilt and displacement modes.',
      keywords: '模式分析 对称性 ISODISTORT 倾转 相变 箭头'),
  ResearchCommand._('eos_fit', _Section.crystal, _Input.sheet,
      '压力–体积状态方程与置信椭圆', 'Pressure–volume equation of state',
      '拟合三阶 Birch–Murnaghan 方程，对照分段残差和联合置信椭圆。', 'Fit BM3 over a full range and intervals. Compare residuals and confidence ellipses.',
      keywords: 'BM3 EoS 高压 体积模量 K0'),
  ResearchCommand._('strain_tensor', _Section.crystal, _Input.sheet,
      '热膨胀与压缩性张量', 'Thermal expansion and compressibility',
      '由晶胞序列计算张量，核对主轴与方向曲面。', 'Inspect principal directions and surfaces derived from cell parameters.',
      keywords: '应变 压缩性 高压 温度 张量 曲面'),
  ResearchCommand._('reciprocal_volume', _Section.crystal, _Input.sheet,
      '三维倒易空间等值面', 'Reciprocal space isosurfaces',
      '定位目标反射，调整散射等值面并检查切片。', 'Locate a reflection and inspect intensity isosurfaces and sections.',
      keywords: '倒易点阵 hkl 漫散射 投影 三维 体素'),
  ResearchCommand._(
      'simulate',
      _Section.xrd,
      _Input.cif,
      '模拟粉末衍射',
      'Simulate powder diffraction',
      '从结构 CIF 设置辐射波长和角度范围，生成模拟粉末谱。',
      'Set the radiation wavelength and 2θ limits for a CIF-based powder simulation.',
      aliases: ['模拟衍射', 'CIF 模拟 XRD'],
      keywords: 'XRD 模拟 粉末谱 反射'),
  ResearchCommand._(
      'xrd.compare',
      _Section.xrd,
      _Input.cif,
      'XRD 比对',
      'Compare XRD with CIF',
      '选择与当前 CIF 对照的实测谱，核对波长和角度偏差。',
      'Choose a measured profile for this CIF and verify wavelength and angle offsets.',
      aliases: ['XRD 对照', '粉末比对'],
      keywords: '参考衍射 2θ 比较 compare'),
  ResearchCommand._(
      'xrd',
      _Section.xrd,
      _Input.xrd,
      '多相 XRD',
      'Multiphase XRD',
      '从实测谱选择候选 CIF，相对照前核对辐射与仪器条件。',
      'Choose candidate CIFs for the measured profile and verify radiation and instrument settings.',
      aliases: [
        'XRD 多相对照',
        '修改相与仪器参数',
        'multiphase',
        '物相对照',
        '多相衍射对照',
        'Compare phases'
      ],
      keywords: '衍射 物相 粉末 拟合 参考'),
  ResearchCommand._(
      'xrd.annotate',
      _Section.xrd,
      _Input.phases,
      '标注 hkl',
      'Label hkl',
      '在当前多相对照结果中选择要标出的反射。',
      'Select reflections to label in the multiphase result.',
      aliases: ['标注晶面指数'],
      keywords: 'hkl 晶面 XRD'),
  ResearchCommand._(
      'xrd.difference',
      _Section.xrd,
      _Input.difference,
      '生成 XRD 差值图',
      'Plot XRD difference',
      '检查比对范围与残差，仅用于目视复核。',
      'Review the comparison range and residuals for visual inspection only.',
      aliases: ['XRD 差值图', 'difference'],
      keywords: '差谱 衍射'),
  ResearchCommand._(
      'gsas_refine', _Section.xrd, _Input.xrd,
      'GSAS-II 多相精修', 'GSAS-II multiphase refinement',
      '选择实测谱、物相和仪器参数，本机执行分步精修并复核残差。',
      'Choose a measured pattern, phases and instrument calibration. Refine locally and review residuals.',
      keywords: 'Rietveld 粉末衍射 后台 精修 物相 XRD'),
  ResearchCommand._(
      'gsas_profile',
      _Section.xrd,
      _Input.xrd,
      'GSAS-II 交换',
      'GSAS-II exchange',
      '用实测 XRD 对照精修交换 CIF 或外部谱表。',
      'Compare measured XRD with a refinement CIF or an exchanged profile table.',
      aliases: ['GSAS-II 精修谱复核'],
      keywords: 'GSAS-II 精修交换 CIF 粉末谱 CONST STD'),
  ResearchCommand._(
      'width_standard',
      _Section.xrd,
      _Input.sheet,
      '仪器展宽校准',
      'Calibrate instrumental broadening',
      '选取标准峰表的角度与宽度列，核对单位和适用范围。',
      'Check angle and width columns, units and range in the standard peak table.',
      aliases: ['标准峰宽校准'],
      keywords: '展宽 2θ FWHM'),
  ResearchCommand._(
      'crystallite',
      _Section.xrd,
      _Input.width,
      '晶粒尺寸与微应变',
      'Crystallite size and microstrain',
      '核对峰宽与仪器展宽，检查剔除原因和回归范围。',
      'Check peak and instrument widths, exclusions and regression limits.',
      aliases: ['修改展宽方案'],
      keywords: 'W–H Williamson-Hall Scherrer'),
  ResearchCommand._(
      'cell_refine',
      _Section.xrd,
      _Input.refine,
      '晶胞参数精修',
      'Lattice refinement',
      '从索引峰表或多相结果核对 hkl、角度和晶胞约束。',
      'Verify hkl, angles and cell constraints in the indexed table or phase result.',
      aliases: ['索引峰表精修', '修改精修方案'],
      keywords: '晶胞 粉末衍射'),
  ResearchCommand._(
      'quick.xrd',
      _Section.xrd,
      _Input.quickCif,
      '快速 XRD 模拟',
      'Quick XRD simulation',
      '查看当前快速结构的模拟粉末谱。',
      'Preview the powder pattern of the current quick structure.',
      aliases: ['XRD 模拟', 'XRD simulation'],
      keywords: '快速分析 晶体 结构'),
  ResearchCommand._(
      'quick.xrdCompare',
      _Section.xrd,
      _Input.quickDiffraction,
      '比对实测谱',
      'Compare measured profile',
      '同时核对快速区当前 CIF 与实测谱文件名再比对。',
      'Verify both the quick CIF and the measured profile before comparison.',
      aliases: ['快速 XRD 比对'],
      keywords: '衍射 快速结构'),
  ResearchCommand._(
      'observe',
      _Section.gem,
      _Input.sample,
      '观察记录',
      'Observation',
      '按测点记录宝石学读数，可附显微照片。',
      'Record gem observations by point and attach a micrograph when available.',
      aliases: ['宝石观察', '记录宝石观察', 'gem', '保存观察表'],
      keywords: '宝石观察记录 相对密度 折射率 照片',
      steps: [
        CommandStep('observe.link', '关联光谱 / CIF / XRD',
            'Link spectra / CIF / XRD', '在同一样品中核对原件摘要，仅作观察记录的关联来源。'),
        CommandStep('observe.source', '查看关联原件', 'Open linked source',
            '在观察详情中选择已核对版本的关联文件。')
      ]),
  ResearchCommand._(
      'sample.importPhoto',
      _Section.gem,
      _Input.idle,
      '导入显微照片',
      'Import micrograph',
      '先查看照片，核对拍摄条件后选择样品归档。可留空未知的观察字段。',
      'Inspect the micrograph first. Choose a sample to archive it and leave unknown fields blank.',
      aliases: ['快速显微看图', '添加照片', '添加包裹体照片'],
      keywords: '图片 显微 导入 观察',
      steps: [
        CommandStep('sample.importPhoto.review', '快速看图', 'Inspect photo',
            '核对原图方向、尺寸与内容，关闭预览不会写入样品。'),
        CommandStep('sample.importPhoto.save', '保存照片到样品',
            'Save photo to sample', '选已有样品或输入新样品名称，核对照片后保存。')
      ]),
  ResearchCommand._(
      'micro',
      _Section.gem,
      _Input.photo,
      '显微测量',
      'Microscopy',
      '先校准标尺，再在照片上复核长度与感兴趣区域。',
      'Calibrate the scale before reviewing distances and regions of interest.',
      aliases: ['显微标尺与测量', '编辑显微测量', 'Microscopy measurement', '显微照片测量'],
      keywords: '照片 标尺 校准 面积 ROI',
      steps: [
        CommandStep(
            'micro.compare', '双图对照', 'Compare photos', '在样品工作台并排查看同一样品的另一张照片。'),
        CommandStep('micro.link', '联动缩放', 'Link zoom', '同步双图的显示区域，各图独立校准。'),
        CommandStep(
            'micro.layers', '显示图层', 'Layers', '独立切换原图、标尺、轮廓、注释和顶点的可见性。'),
        CommandStep('micro.scale', '设为标尺', 'Set scale', '选择标尺两端并填写真实长度、单位及来源。'),
        CommandStep('micro.verify', '核对校准', 'Verify calibration',
            '核对倍率、方向、像素比例与测量平面。恢复工作台草稿后再次确认。'),
        CommandStep('micro.length', '长度', 'Measure length', '用校准后的照片选择两点。'),
        CommandStep('micro.angle', '夹角', 'Measure angle', '按顺序选三个点。'),
        CommandStep(
            'micro.area', '面积', 'Measure area', '沿 ROI 轮廓逐点添加，闭合时不重复首点。'),
        CommandStep('micro.add', '添加测量', 'Add measurement', '核对点位与测量类型。'),
        CommandStep('micro.update', '更新测量', 'Update measurement', '先选已有测量。'),
        CommandStep(
            'micro.remove', '移除测量', 'Remove measurement', '先核对测量记录与对应轮廓。'),
        CommandStep(
            'micro.focus', '定位轮廓', 'Locate ROI', '选择测量表中的一行，回到对应对象和轮廓。'),
        CommandStep('micro.calculate', '计算并复核', 'Calculate measurements',
            '在已确认标尺的照片上重新计算全部对象。'),
        CommandStep(
            'micro.revise', '新建修订草稿', 'Start revision', '从已归档记录创建新草稿，原结果版本保留。'),
        CommandStep('micro.discard', '放弃测量草稿', 'Discard measurement draft',
            '核对照片与版本后撤销当前未归档修改。'),
        CommandStep(
            'micro.archive', '归档测量', 'Archive measurements', '核对照片、校准比例和结果。')
      ]),
  ResearchCommand._(
      'compare',
      _Section.gem,
      _Input.sample,
      '联合对照',
      'Gem comparison',
      '按测点选择观察与不同技术的光谱，区分各物理量。',
      'Compare observations by point and keep quantities from different techniques distinct.',
      aliases: ['宝石联合对照', '修改联合对照', 'gem_report'],
      keywords: '宝石学 观察 光谱 对比 差值'),
  ResearchCommand._(
      'color',
      _Section.gem,
      _Input.uv,
      '透射色度',
      'Colorimetry',
      '核对光谱单位和照明条件，再查看 CIE 透射色度。',
      'Verify spectrum units and illumination for CIE transmission colorimetry.',
      aliases: ['CIE 透射色度', '修改色度条件'],
      keywords: '透射率 色度 紫外 可见 颜色'),
  ResearchCommand._('phosphorescence', _Section.gem, _Input.sheet,
      '分类频数与钻石磷光', 'Category and phosphorescence counts',
      '统计类别占比，支持按体色、测点等分组，未测单列。', 'Count categories by group and show missing observations separately.',
      keywords: '钻石磷光分组频数 珍珠 内部结构 余辉 发光 柱状图 分组 交叉表'),
  ResearchCommand._('element_screen', _Section.gem, _Input.sheet,
      '微量元素逐级筛选', 'Trace element screening',
      '按元素范围逐级筛选样品，核对散点图与入选编号。', 'Apply element ranges in sequence, then inspect the retained points and IDs.',
      keywords: '红宝石 蓝宝石 产地 元素 散点 LA-ICP-MS'),
  ResearchCommand._('pearl_images', _Section.gem, _Input.sheet,
      '珍珠多模态影像表', 'Pearl imaging table',
      '按编号匹配生长位置、X 射线影像与微米 CT 切片。', 'Pair growth locations with radiographs and micro-CT slices by ID.',
      keywords: '显微 CT 影像 位置 图片配对'),
  ResearchCommand._('lab_pairs', _Section.gem, _Input.sheet,
      'CIELAB 颜色与样照', 'CIELAB color pairs',
      '核对测点和观察条件，比较两组 L*、a*、b* 与样照。', 'Compare measured Lab values and photographs by sample and spot.',
      keywords: 'Lab ΔE 样照 测色'),
  ResearchCommand._('habit_sketch', _Section.gem, _Input.photo,
      '晶习与聚晶素描', 'Crystal habit sketch',
      '在观察照片标出轮廓、孔洞和附生晶体。', 'Trace crystal outlines, holes and overgrowths on a micrograph.',
      keywords: '形貌 素描 描边 绘图'),
  ResearchCommand._('micro_insets', _Section.gem, _Input.photo,
      '跨尺度显微示意图', 'Multi-scale micrograph',
      '框选局部，以同一原图坐标标注晶面、条带和晶向。', 'Draw detail windows, crystal faces, bands and directions on one image.',
      keywords: '取景框 放大图 标尺 显微 局部 多尺度 局部放大'),
  ResearchCommand._(
      'quant',
      _Section.chemometrics,
      _Input.spectrum,
      '光谱定量',
      'Quantitation',
      '选择标准、质控和未知样，核对响应及浓度单位。',
      'Assign standards, QC and unknowns, then verify response and concentration units.',
      aliases: ['Spectral quantitation', '线性外标定量'],
      keywords: '标准曲线 校准 标定 浓度'),
  ResearchCommand._(
      'pls',
      _Section.chemometrics,
      _Input.spectrum,
      'PLS1 定量',
      'PLS1 calibration',
      '选择校正集，检查预处理、验证误差与适用范围。',
      'Select a calibration set and review preprocessing, validation error and applicability.',
      aliases: ['PLS1 多变量定量', '偏最小二乘'],
      keywords: 'PLS 回归 化学计量 多元'),
  ResearchCommand._(
      'stats',
      _Section.chemometrics,
      _Input.sample,
      '样品对照',
      'Compare',
      '选择光谱并核对单位，绘制堆叠谱、偏振拉曼极图或 PCA 得分图。',
      'Select spectra and verify units for stacked spectra, polarized Raman or PCA scores.',
      aliases: ['样品对照与统计', 'contrast', '样品比较'],
      keywords: '光谱统计 叠加 堆叠谱 偏移 偏振拉曼 极坐标 主成分 PCA 分组 重复测量 同技术 polar stacked spectra scores'),
  ResearchCommand._(
      'spectral_stats',
      _Section.chemometrics,
      _Input.statistics,
      '编辑光谱统计',
      'Edit spectral statistics',
      '在已归档统计结果上核对分组、通道或处理方案。',
      'Review groups, channels or methods in a saved statistics result.',
      aliases: ['光谱统计', '调整方案对照'],
      keywords: 'PCA 主成分 统计'),
  ResearchCommand._(
      'result.predict',
      _Section.chemometrics,
      _Input.predict,
      '沿用模型预测',
      'Predict with saved model',
      '保留原模型参数，核对新样品、适用范围与质控。',
      'Use the saved model and check new samples, applicability and QC.',
      aliases: ['沿用线性外标预测', '沿用已保存模型预测', 'Predict with saved calibration'],
      keywords: 'PLS1 外标 锁定 未知样'),
  ResearchCommand._(
      'result.reconstruct',
      _Section.chemometrics,
      _Input.method,
      '重建线性外标',
      'Rebuild linear calibration',
      '仅用交换参数表在本地重建外标，复核标准样和质控。',
      'Rebuild a local calibration from an exchange table and verify standards and QC.',
      aliases: ['仪器外标重建'],
      keywords: '方法 标定 参数表'),
  ResearchCommand._(
      'result.vendor',
      _Section.chemometrics,
      _Input.calibration,
      '厂商结果对照',
      'Compare vendor results',
      '核对厂商结果的样品对应、数值及单位。',
      'Check the vendor result mapping, values and units.',
      aliases: ['vendor_comparison'],
      keywords: '外部结果 对比'),
  ResearchCommand._(
      'result.drift',
      _Section.chemometrics,
      _Input.calibration,
      '质控漂移',
      'QC drift',
      '核对不同批次的质控历史和偏差。',
      'Review QC history and bias across batches.',
      aliases: ['质控趋势'],
      keywords: '质量控制 漂移'),
  ResearchCommand._(
      'quick.quant',
      _Section.chemometrics,
      _Input.quickCurve,
      '标定曲线预览',
      'Preview calibration curve',
      '选择浓度与响应两列 CSV，仅预览曲线。正式定量请打开光谱定量。',
      'Choose a two-column calibration CSV to preview the curve. Use Quantitation for analysis.',
      aliases: ['标定曲线（定量）', '定量标定'],
      keywords: '快速 标准曲线'),
  ResearchCommand._(
      'quick.cluster',
      _Section.chemometrics,
      _Input.quickMany,
      '聚类分析',
      'Cluster analysis',
      '对明确勾选的多条曲线进行聚类，核对可比区间。',
      'Check a comparable interval for clustering the checked curves.',
      aliases: ['聚类 + 主成分'],
      keywords: 'cluster 主成分'),
  ResearchCommand._(
      'quick.similarity',
      _Section.chemometrics,
      _Input.quickMany,
      '相似度矩阵',
      'Similarity matrix',
      '按勾选顺序比较谱形并检查横轴范围。',
      'Compare trace shapes in checked order over a compatible range.',
      aliases: ['相似度'],
      keywords: 'similarity 光谱 矩阵'),
  ResearchCommand._('libs_pca', _Section.chemometrics, _Input.sheet,
      'LIBS 三维 PCA 得分图', 'LIBS 3D PCA scores',
      '比较各组光谱的前三个主成分及方差贡献率。', 'Compare grouped spectra, scores and explained variance.',
      keywords: 'LIBS 激光诱导击穿光谱 主成分 三维'),
  ResearchCommand._('sample_map', _Section.geoscience, _Input.sheet,
      '采样位置图', 'Sampling map',
      '按坐标投影采样点，叠加自备离线底图。', 'Project sampling sites and optional offline geographic features.',
      keywords: '经纬度 地图 Mercator 坐标 投影'),
  ResearchCommand._('kriging', _Section.geoscience, _Input.sheet,
      '分层普通克里金插值', 'Ordinary kriging by layer',
      '比较各层预测、标准误差和留一验证。', 'Compare predictions, standard errors and leave-one-out checks by layer.',
      keywords: '空间统计 分布图 变异函数 预测 地图 Kriging'),
  ResearchCommand._('tas', _Section.geoscience, _Input.sheet,
      '全碱–硅岩石分类图', 'Total alkali–silica diagram',
      '按岩类和无水基准绘制 TAS 图，单列区界点。', 'Plot dry-basis TAS fields for the selected rock series and flag boundaries.',
      keywords: '地球化学 岩石 TAS 花岗岩 Middlemost'),
  ResearchCommand._('tw_concordia', _Section.geoscience, _Input.sheet,
      'Tera–Wasserburg 铀铅谐和图', 'Tera–Wasserburg U–Pb',
      '核对比值与相关误差，绘制测点椭圆并计算截距年龄。', 'Check ratios and correlated errors, plot ellipses and derive intercept ages.',
      keywords: '同位素 地质年代学 铀铅 U-Pb Tera Wasserburg 谐和线'),
  ResearchCommand._('luhf_isochron', _Section.geoscience, _Input.sheet,
      '石榴子石 Lu–Hf 等时线', 'Garnet Lu–Hf isochron',
      '拟合镥铪等时线，检查年龄、误差和排除点。', 'Fit the Lu–Hf isochron, examine age, uncertainty and exclusions.',
      keywords: '地质年代学 同位素 年龄 Lu Hf 石榴石 镥 铪'),
  ResearchCommand._(
      'quick',
      _Section.automation,
      _Input.analyze,
      '快速分析',
      'Quick analysis',
      '打开当前曲线的快速分析区，检查活动文件与勾选顺序。',
      'Open quick analysis and verify both the active file and checked order.',
      aliases: ['分析 · 光谱处理与批量任务', '分析', 'Analysis', '分析工具', 'Analysis tools'],
      keywords: '临时 快速 多谱 分析 报告',
      steps: [
        CommandStep(
            'quick.check', '全选光谱', 'Select all curves', '只勾选文件列表中可见的曲线。'),
        CommandStep('quick.filter', '全选筛选结果', 'Select filtered curves',
            '先检查筛选条件和可见数量。'),
        CommandStep(
            'quick.clear', '清空勾选', 'Clear checked files', '清除批量集合，保留当前文件。'),
        CommandStep(
            'quick.order', '计算顺序', 'Calculation order', '已勾选时可查看各曲线顺序。'),
        CommandStep('quick.figures', '图注清单', 'Figure list', '核对快速分析中的文件来源。'),
        CommandStep('quick.bibtex', 'BibTeX', 'Bibliography', '核对可用参考来源。')
      ]),
  ResearchCommand._(
      'batch',
      _Section.automation,
      _Input.sample,
      '批量分析',
      'Batch',
      '选择样品原件和方法，核对任务清单后提交。',
      'Choose sample sources and a method. Review the job list before submission.',
      aliases: ['项目批量分析'],
      keywords: '模板 质控 批次',
      steps: [
        CommandStep('batch.new', '新建任务', 'New batch', '需有已保存的模板和相容的原件。'),
        CommandStep(
            'batch.start', '开始批处理', 'Start batch analysis', '复核模板、原件清单与预计记录数。'),
        CommandStep('batch.pause', '暂停', 'Pause batch', '当前文件处理完后暂停。'),
        CommandStep(
            'batch.resume', '继续未完成项', 'Resume pending items', '选择未完成的历史任务。'),
        CommandStep('batch.retry', '仅重试失败项', 'Retry failed items', '先核对失败原因。'),
        CommandStep(
            'batch.cancel', '取消剩余项', 'Cancel remaining items', '已完成结果与失败记录保留。'),
        CommandStep(
            'batch.export', '导出成功项', 'Export successful items', '选中已有成功项的任务。')
      ]),
  ResearchCommand._(
      'workflow',
      _Section.automation,
      _Input.sample,
      '科研工作流',
      'Workflow',
      '为已选原件设置节点、输入和输出，运行前复核配方。',
      'Review nodes, inputs and outputs for the chosen sources before running a workflow.',
      aliases: ['工作流', '图形流程'],
      keywords: '配方 节点 导入 质量检查 处理 分析 制图 报告 批量 任务 历史 草稿',
      steps: [
        CommandStep('workflow.load', '加载模板', 'Load workflow', '选择可用模板及版本。'),
        CommandStep('workflow.method', '复用方法', 'Use method',
            '选择当前归档结果或已存方法模板。只读取可精确表达的范围和参数。'),
        CommandStep('workflow.preflight', '运行前检查', 'Preflight',
            '核对原件、单位、范围、各节点条件、预计结果和存储空间。不会计算。'),
        CommandStep('workflow.history', '任务历史', 'Workflow history',
            '选择一次任务核对修订号、上游归档版本及失败记录。'),
        CommandStep('workflow.compareRuns', '对照两条任务', 'Compare runs',
            '分别查看两次任务的条件、计算参数、警告与归档版本。'),
        CommandStep('workflow.copyRun', '复制到新任务', 'Copy to new run',
            '复制原件选择和方法，从质检重新开始。'),
        CommandStep('workflow.undo', '撤销配方修改', 'Undo recipe edit',
            '恢复上一次参数、连线与版式，不重新执行任务。'),
        CommandStep(
            'workflow.redo', '重做配方修改', 'Redo recipe edit', '重新应用撤销过的配方编辑。'),
        CommandStep('workflow.locate', '定位失败节点', 'Locate failure',
            '回到失败节点的输入、参数及上游记录。'),
        CommandStep('workflow.reviewGroup', '核对多样品清单', 'Review group sources',
            '提交前逐件检查勾选项与版本，包括筛选后隐藏的勾选项。'),
        CommandStep('workflow.check', '保存模板并质检',
            'Save template and check quality', '先核对原件及通道。'),
        CommandStep(
            'workflow.save', '保存并更新任务', 'Update workflow task', '确认节点与待更新参数。'),
        CommandStep(
            'workflow.copy', '复制 JSON', 'Copy workflow JSON', '确认节点、参数和画布布局。'),
        CommandStep('workflow.paste', '粘贴导入', 'Paste workflow',
            '使用可解析的工作流 JSON，导入后复核参数。'),
        CommandStep(
            'workflow.step', '单步执行', 'Run next step', '先检查上一步的警告和复核状态。'),
        CommandStep(
            'workflow.retry', '重试失败步', 'Retry failed step', '定位失败节点并修正输入。'),
        CommandStep('workflow.group', '多样品工作流', 'Multi-sample workflow',
            '选择已保存模板，核对每个测点和通道。'),
        CommandStep('workflow.recover', '恢复任务', 'Resume workflow task',
            '从历史任务选择未完成步骤。'),
        CommandStep(
            'workflow.retryOne', '重试此项', 'Retry one item', '多样品工作流中核对失败项来源。'),
        CommandStep('workflow.retryGroup', '只重试失败项',
            'Retry failed workflow items', '多样品工作流中检查失败项集合。'),
        CommandStep('workflow.reportTemplate', '交换报告模板',
            'Exchange report template', '导入后校验模板和来源字段。'),
        CommandStep('workflow.report', '预览与导出报告', 'Preview and export report',
            '检查排版、报告和输出是否需要更新。')
      ]),
  ResearchCommand._(
      'spectrum.recipe',
      _Section.automation,
      _Input.curve,
      '复用光谱方法',
      'Reuse spectrum method',
      '从原件选择已归档方法，或从可复用的结果版本恢复参数。先核对通道、范围与单位。',
      'Choose a saved method from a source or reuse a compatible result. Check channel, interval and units.',
      aliases: ['复用参数', '复用方法', '光谱配方', 'Reuse method'],
      keywords: '模板 方法 预处理'),
  ResearchCommand._(
      'extensions',
      _Section.automation,
      _Input.sample,
      '扩展管理',
      'Manage extensions',
      '查看扩展的来源、版本及输入要求，再选择要处理的原件。',
      'Inspect extension origin, version and inputs before choosing a source.',
      aliases: ['扩展分析', 'extension'],
      keywords: '离线 插件 parser algorithm export'),
  ResearchCommand._(
      'quick.batch',
      _Section.automation,
      _Input.quickBatch,
      '开始批处理',
      'Start batch',
      '核对快速导出清单和格式，未勾选时需确认可见文件集合。',
      'Confirm the quick export list and formats, including any proposed visible-file selection.',
      aliases: ['批处理', 'Batch processing', '开始批量导出'],
      keywords: '取消批处理 查看批次记录 查看记录 批量导出 CSV PNG',
      steps: [
        CommandStep(
            'quick.batch.cancel', '取消批处理', 'Cancel batch', '只在当前快速批次运行期间可用。'),
        CommandStep(
            'quick.batch.history', '查看批次记录', 'View batch log', '快速导出后逐项核对成败。')
      ]),
  ResearchCommand._(
      'result.diff',
      _Section.history,
      _Input.versions,
      '查看版本差异',
      'Compare result versions',
      '选择同一原件、方法的另一版本，逐项核对参数和来源。',
      'Compare settings and inputs with another version of the same source and method.',
      aliases: ['版本对照'],
      keywords: '比较 历史 结果'),
  ResearchCommand._(
      'result.parent',
      _Section.history,
      _Input.parent,
      '查看父结果',
      'Open parent result',
      '沿当前版本记录的父结果链接回看输入。',
      'Follow the parent link saved with this result version.',
      aliases: ['查看父版本'],
      keywords: '来源 上游'),
  ResearchCommand._(
      'result.sheetSource',
      _Section.history,
      _Input.sheetOrigin,
      '查看重算前的来源结果',
      'Open result before recalculation',
      '回看派生表重算前引用的结果。',
      'Inspect the earlier result used before the sheet was recalculated.',
      aliases: ['重算来源'],
      keywords: '派生 表格 版本'),
  ResearchCommand._(
      'result.template',
      _Section.history,
      _Input.template,
      '保存模板',
      'Save method template',
      '用当前分析参数创建可供复用的方法模板。',
      'Save the selected analysis settings as a reusable method template.',
      aliases: ['保存方法模板'],
      keywords: '参数 复用 批量'),
  ResearchCommand._(
      'result.repeat',
      _Section.history,
      _Input.repeat,
      '按原参数复算',
      'Repeat with original settings',
      '核对来源和归档参数后复算。工作谱先恢复到预览，确认后再应用并归档。',
      'Verify inputs and settings before repeating. For workspace spectra, review the preview, then apply and archive.',
      aliases: ['复算', '重跑'],
      keywords: '重新计算 历史'),
  ResearchCommand._(
      'result.edit',
      _Section.history,
      _Input.edit,
      '调整参数生成新版本',
      'Recalculate as a new version',
      '从当前版本打开参数，调整后另存新结果。',
      'Open saved settings, change them and keep the new result separately.',
      aliases: [
        '调整样品并重建外标',
        '调整参数并重新拟合',
        'Edit samples and rebuild',
        'Edit and refit'
      ],
      keywords: '重新拟合 修改 版本'),
  ResearchCommand._(
      'plot',
      _Section.plot,
      _Input.view,
      '绘图',
      'Plot',
      '在绘图区核对原件、图表类型和可见范围。',
      'Verify the active source, chart type and visible range in the plot workspace.',
      aliases: ['切换到「绘图」页', '绘图页'],
      keywords: '制图 曲线 样式 图例 分子 SMILES'),
  ResearchCommand._(
      'sheet_plot',
      _Section.plot,
      _Input.derivedSheet,
      '数据表联动图',
      'Linked table plot',
      '从派生表指定横纵列及误差列，核对单位。',
      'Select X, Y and uncertainty columns from a derived table and verify units.',
      aliases: ['表图联动'],
      keywords: '图表 工作表 误差柱'),
  ResearchCommand._(
      'sheet_grid',
      _Section.plot,
      _Input.derivedSheet,
      '网格制图',
      'Grid plot',
      '核对派生表坐标、网格和色阶后生成图件。',
      'Check table coordinates, grid and color scale before plotting.',
      aliases: ['网格图'],
      keywords: '等高线 瀑布 热图'),
  ResearchCommand._(
      'quick.ternary',
      _Section.plot,
      _Input.idle,
      '三元成分图',
      'Ternary composition',
      '取当前数据表或选择文件。前三列为同一计量基准的非负组分，可加“分组”列。',
      'Use the current table or choose a file with three non-negative components on the same basis and an optional Group column.',
      aliases: ['三元图'],
      keywords: '三角图 成分三角图 三元相图 ternary Ca Na 空位 端元 分组'),
  ResearchCommand._(
      'quick.workbench',
      _Section.plot,
      _Input.quickCurve,
      '绘图工作台',
      'Plotting workbench',
      '核对快速谱图、选区和标注，再选择保存格式。',
      'Review the quick plot, interval and annotations before choosing an export format.',
      aliases: ['打开工作台…', '绘图工作区'],
      keywords: '折线 峰棒 散点 瀑布 镜像 极坐标'),
  ResearchCommand._(
      'quick.overlay',
      _Section.plot,
      _Input.quickMany,
      '多谱叠加',
      'Overlay spectra',
      '只叠加勾选的曲线，检查物理量和横轴单位。',
      'Overlay only the checked curves and verify compatible quantities and axes.',
      aliases: ['多数据图叠加', '光谱叠加'],
      keywords: 'overlay 叠图 比较'),
  ResearchCommand._(
      'quick.map',
      _Section.plot,
      _Input.quickMany,
      '二维成像热图',
      '2D mapping heatmap',
      '从勾选文件构建测点热图，检查缺失或重复测点。',
      'Map the checked spectra and inspect missing or duplicate positions.',
      aliases: ['二维热图'],
      keywords: '空间 成像 map'),
  ResearchCommand._(
      'quick.grid',
      _Section.plot,
      _Input.quickMany,
      '拼版 A/B/C',
      'Quick panel grid',
      '按勾选顺序排列快速曲线图件。',
      'Arrange quick plots in checked order.',
      aliases: ['拼版'],
      keywords: '多图 ABC grid'),
  ResearchCommand._(
      'quick.element',
      _Section.plot,
      _Input.quick,
      '元素周期表',
      'Periodic table',
      '选择元素，将元素配色应用到快速曲线。',
      'Choose elements for the quick curve palette.',
      aliases: ['元素周期表（选元素给曲线配色）'],
      keywords: '元素配色 色板'),
  ResearchCommand._(
      'quick.clearElements',
      _Section.plot,
      _Input.quick,
      '清空元素配色',
      'Clear element colors',
      '清空选定的元素配色并刷新快速预览。',
      'Clear the selected element colors and refresh the quick preview.',
      aliases: ['清空配色'],
      keywords: '色板'),
  ResearchCommand._(
      'quick.palette',
      _Section.plot,
      _Input.quick,
      '切换曲线配色',
      'Cycle curve palettes',
      '切换快速绘图的调色板并检查可辨识度。',
      'Cycle the quick plot palette and check color distinguishability.',
      aliases: ['配色：色盲友好 / 莫兰迪 / Nature'],
      keywords: '色盲友好 莫兰迪 Nature Tableau 单色'),
  ResearchCommand._(
      'publication',
      _Section.publication,
      _Input.publish,
      '出版排版',
      'Publication',
      '选择可出版的结果，设置物理尺寸、字体和输出。',
      'Choose a publishable result and set physical size, typography and output.',
      aliases: ['出版图表', '出版图', 'Publication figure', '排版出图'],
      keywords: '排版 图形 单栏 双栏 分辨率',
      steps: [
        CommandStep('publication.preview', '版式预览', 'Preview publication',
            '检查所选结果与出版尺寸。'),
        CommandStep('publication.template', '保存分析与图表模板', 'Save figure template',
            '调整模板名并复核参数。'),
        CommandStep('publication.export', '导出图表包', 'Export publication package',
            '确认图件、数据、图注及校验清单。')
      ]),
  ResearchCommand._(
      'panels',
      _Section.publication,
      _Input.panels,
      '多子图排版',
      'Panel layout',
      '选择可拼版结果，核对面板顺序与坐标。',
      'Choose compatible results and review panel order and axes.',
      aliases: ['多子图布局'],
      keywords: '拼版 面板 组合图',
      steps: [
        CommandStep('panels.shared', '设置共享坐标范围', 'Set shared axis range',
            '核对物理量、单位及实验条件可比。'),
        CommandStep(
            'panels.preview', '预览排版', 'Preview layout', '选择与版式相符的 2 至 8 个结果。'),
        CommandStep('panels.export', '导出多子图', 'Export panels', '修改布局后重新预览再导出。')
      ]),
  ResearchCommand._(
      'paper_table',
      _Section.publication,
      _Input.rows,
      '论文三线表',
      'Publication table',
      '从有数据行的归档结果排版，复核各行来源。',
      'Format rows from an archived result and verify their sources.',
      aliases: ['编辑三线表'],
      keywords: '表格 误差 学术'),
  ResearchCommand._(
      'sheet_table',
      _Section.publication,
      _Input.derivedSheet,
      '派生三线表',
      'Derived sheet table',
      '从已保存派生表生成三线表，核对列和有效数字。',
      'Create a publication table from a saved sheet and check columns and significant digits.',
      aliases: ['工作表三线表'],
      keywords: '论文 表格'),
  ResearchCommand._(
      'report',
      _Section.publication,
      _Input.sample,
      '样品报告',
      'Sample report',
      '检查当前样品和分析记录，再选择报告保存位置。',
      'Review the sample and analysis records before selecting a report destination.',
      aliases: ['导出样品报告'],
      keywords: '导出 报告'),
  ResearchCommand._(
      'spectrumReport',
      _Section.publication,
      _Input.analyze,
      '光谱报告',
      'Spectrum report',
      '核对当前光谱或衍射原件，生成对应报告。',
      'Review the active spectral or diffraction source before making the report.',
      aliases: ['导出光谱报告'],
      keywords: 'HTML 全谱 选区'),
  ResearchCommand._(
      'quick.report',
      _Section.publication,
      _Input.quickCurve,
      '生成 HTML 报告',
      'Generate HTML report',
      '使用当前快速曲线生成 HTML 报告并检查范围。',
      'Generate an HTML report for the active quick curve and check its range.',
      aliases: ['HTML 报告', '分析报告', 'Analysis report', '导出报告'],
      keywords: '快捷 导出 光谱'),
  ResearchCommand._(
      'outputs',
      _Section.exports,
      _Input.sample,
      '导出历史',
      'Export history',
      '核对项目内文件状态、另存回执和结果来源。',
      'Review project-file status, local save receipts and source results.',
      aliases: ['输出历史'],
      keywords: '输出 导出记录 版本 校验',
      steps: [
        CommandStep('outputs.source', '查看输出来源', 'Inspect output source',
            '从输出历史中打开仍可追溯的结果。')
      ]),
  ResearchCommand._(
      'spectrum.export',
      _Section.exports,
      _Input.curve,
      '导出光谱',
      'Export spectrum',
      '原件按当前选区或全谱导出 CSV、SVG，已归档结果使用冻结范围。',
      'Export the selected range or full source in CSV or SVG. An archived version uses its frozen range.',
      aliases: ['选区导出', '导出选区', '导出当前光谱', '导出版本'],
      keywords: 'CSV SVG 全谱 曲线',
      steps: [
        CommandStep('spectrum.export.csv', '按版本导出 CSV', 'Export version CSV',
            '核对将写出的来源和实际点数。'),
        CommandStep('spectrum.export.svg', '按版本导出 SVG', 'Export version SVG',
            '矢量图至少需要两个同网格数据点。')
      ]),
  ResearchCommand._(
      'result.csv',
      _Section.exports,
      _Input.record,
      '导出结果 CSV',
      'Export result CSV',
      '导出所选结果版本的 CSV 数据。',
      'Save CSV data for the selected result version.',
      aliases: [
        '结果 CSV',
        '导出逐点 CSV',
        'Export point-by-point CSV',
        '导出逐帧 CSV',
        'Export per-frame CSV'
      ],
      keywords: '结果表 导出'),
  ResearchCommand._(
      'result.json',
      _Section.exports,
      _Input.record,
      '导出结果 JSON',
      'Export result JSON',
      '导出所选结果版本的结构化记录。',
      'Save the structured record for the selected result version.',
      aliases: ['结果 JSON', '结果包'],
      keywords: '参数 追溯'),
  ResearchCommand._(
      'result.methodJson',
      _Section.exports,
      _Input.methodRecord,
      '导出记录 JSON',
      'Export JSON record',
      '核对仪器方法的来源、版本和参数后导出记录。分享前请检查私人信息。',
      'Verify the instrument method, version and parameters before saving its record. Check for private information before sharing.',
      aliases: [
        'instrument_method.json',
        '导出方法 JSON',
        'Export method JSON',
        '仪器方法 JSON'
      ],
      keywords: '仪器方法 参数表 元数据'),
  ResearchCommand._(
      'result.methodOriginal',
      _Section.exports,
      _Input.methodFile,
      '导出原件副本',
      'Export original copy',
      '从当前仪器方法记录另存已归档的交换表或专有附件。核对目标目录和文件摘要。',
      'Save the archived exchange table or proprietary attachment from this method. Check the destination and digest.',
      aliases: ['另存方法附件', '导出仪器方法原件'],
      keywords: '仪器方法 原件 附件 副本'),
  ResearchCommand._(
      'result.extension',
      _Section.exports,
      _Input.extension,
      '导出扩展结果',
      'Export extension result',
      '依据扩展类型选择导出格式或另存派生曲线。',
      'Use the extension output format or save its derived curve.',
      aliases: ['按扩展格式导出', '另存派生曲线'],
      keywords: '插件 曲线'),
  ResearchCommand._(
      'source.signals',
      _Section.exports,
      _Input.mapped,
      '导出已选信号（ZIP）',
      'Export mapped signals (ZIP)',
      '按归档列映射导出 JDX、原始行号 CSV 和来源记录。',
      'Export mapped JDX channels, CSV source lines and provenance.',
      aliases: ['导出已选信号'],
      keywords: 'DPT 仪器文本 映射通道'),
  ResearchCommand._(
      'source.jws',
      _Section.exports,
      _Input.jws,
      '导出 JWS 或 JRS 全通道',
      'Export JWS or JRS channels',
      '按原始扫描方向打包通道 JDX、全点 CSV 和信号清单。',
      'Package channel JDX files, full CSV data and signal codes in scan order.',
      aliases: [
        '导出 JRS 全通道（ZIP）',
        '导出 JWS 全通道（ZIP）',
        'Export all JRS channels (ZIP)',
        'Export all JWS channels (ZIP)'
      ],
      keywords: 'JASCO ZIP'),
  ResearchCommand._(
      'source.jcamp',
      _Section.exports,
      _Input.jcamp,
      '导出当前 JCAMP-DX 谱块（ZIP）',
      'Export current JCAMP-DX block (ZIP)',
      '只导出当前谱块的 JDX、逐点 CSV 和来源摘要。',
      'Export JDX, pointwise CSV and provenance for this block only.',
      aliases: ['导出当前谱块'],
      keywords: 'JCAMP DX JDX'),
  ResearchCommand._(
      'source.opus',
      _Section.exports,
      _Input.opus,
      '导出所选 OPUS 块全部帧（ZIP）',
      'Export all frames in this OPUS block (ZIP)',
      '核对 OPUS 序列块后导出其全部帧。',
      'Check the selected OPUS series block before exporting its frames.',
      aliases: ['导出 OPUS 全部帧'],
      keywords: 'Bruker 序列'),
  ResearchCommand._(
      'source.spc',
      _Section.exports,
      _Input.spc,
      '导出全部 SPC 子谱（ZIP）',
      'Export all SPC spectra (ZIP)',
      '从当前 SPC 文件打包全部子谱。',
      'Package every sub-spectrum from the current SPC file.',
      aliases: ['导出 SPC 子谱'],
      keywords: '序列'),
  ResearchCommand._(
      'quick.figure',
      _Section.exports,
      _Input.quickCif,
      '导出多面体出版图',
      'Export polyhedra figure',
      '按预设正交视角绘制当前模型。保留屏幕视角请用“另存当前视角”。',
      'Render the model in a preset orthographic view. Use Save current view to keep the camera.',
      aliases: ['导出出版图（多面体）', '多面体出版图', 'Polyhedra figure', '导出出版图'],
      keywords: '晶体 图像'),
  ResearchCommand._(
      'quick.panels',
      _Section.exports,
      _Input.quickCif,
      '导出配位对照图 A/B',
      'Export coordination panels A/B',
      '选择中心原子。A 为局部配位，B 为整体结构，均为正交投影。',
      'Pick a centre. A shows local coordination and B the full model, both orthographic.',
      aliases: [
        '多面板图',
        '导出多面板图 A/B/C/D',
        'Export four structure panels',
        '配位对照 A/B'
      ],
      keywords: '晶体 结构 视角'),
  ResearchCommand._(
      'quick.animation',
      _Section.exports,
      _Input.quickCif,
      '导出旋转 GIF',
      'Export rotating GIF',
      '将当前配位多面体导出为正交旋转图（16 帧）。',
      'Export a 16-frame orthographic rotation of the current polyhedra.',
      aliases: ['旋转图'],
      keywords: '结构 动图'),
  ResearchCommand._(
      'quick.export.cif',
      _Section.exports,
      _Input.quickCif,
      '导出 CIF',
      'Export CIF',
      '把当前快速结构另存为 CIF，保留原件。',
      'Save the current quick structure in CIF format and retain the source.',
      aliases: ['保存 CIF'],
      keywords: '结构 编辑 保存'),
  ResearchCommand._(
      'quick.export.html',
      _Section.exports,
      _Input.quickCif,
      '导出 3D HTML',
      'Export 3D HTML',
      '把当前快速结构另存为三维 HTML 文件。',
      'Save the current quick structure as a 3D HTML file.',
      aliases: ['三维 HTML'],
      keywords: '结构 保存'),
  ResearchCommand._(
      'quick.export.png',
      _Section.exports,
      _Input.quickCurve,
      '导出 PNG',
      'Export PNG',
      '优先导出已选区间，无选区时核对当前视野或全谱，再保存位图。',
      'Save a bitmap of the selection. With no selection, check the viewport or full trace.',
      aliases: ['保存曲线 PNG'],
      keywords: '图像 位图'),
  ResearchCommand._(
      'quick.export.svg',
      _Section.exports,
      _Input.quickCurve,
      '导出 SVG',
      'Export SVG',
      '按选区保存矢量图。没有选区时核对当前视野或全谱。',
      'Save the selected interval as SVG. With no selection, verify the viewport or full trace.',
      aliases: ['保存曲线 SVG'],
      keywords: '矢量图'),
  ResearchCommand._(
      'quick.export.pdf',
      _Section.exports,
      _Input.quickCurve,
      '导出 PDF',
      'Export PDF',
      '按选区保存 PDF。没有选区时核对当前视野或全谱。',
      'Save the selected interval as PDF. With no selection, verify the viewport or full trace.',
      aliases: ['保存曲线 PDF'],
      keywords: '图件'),
  ResearchCommand._(
      'quick.export.csv',
      _Section.exports,
      _Input.quickCurve,
      '导出 CSV',
      'Export CSV',
      '核对快速曲线的选区或可见范围后导出数据点。',
      'Verify the selected or visible quick-curve range before exporting points.',
      aliases: ['保存曲线 CSV'],
      keywords: '数据点'),
  ResearchCommand._(
      'quick.export.xlsx',
      _Section.exports,
      _Input.quickCurve,
      '导出 Excel（带图表）',
      'Export Excel with chart',
      '核对选区或当前视野，确认各通道横坐标一致后保存表格和图。',
      'Review the selected or visible interval and verify a shared X grid before saving the chart and table.',
      aliases: ['导出 Excel'],
      keywords: 'XLSX 表格'),
  ResearchCommand._(
      'quick.export.peaks',
      _Section.exports,
      _Input.quickCurve,
      '导出峰表 CSV',
      'Export peak list CSV',
      '按快速文件的当前峰参数导出选区峰表。无选区时核对当前视野或全谱。',
      'Export peaks in the selection with the current settings. With no selection, check the viewport or full trace.',
      aliases: ['峰表 CSV'],
      keywords: '寻峰 峰位'),
  ResearchCommand._(
      'reference.explore',
      _Section.libraries,
      _Input.idle,
      '数据库与学习',
      'Explore databases',
      '连续浏览知识卡，查本机资料或已选数据库，核对来源后收藏、获取和导入。',
      'Browse cards, search local and selected online databases, save and import verified records.',
      aliases: ['查数据库','学习卡','资料收藏','在线查结构','晶体数据库','数据库下载'],
      keywords: 'GIA Gemdat Mindat RRUFF 矿物 宝石 晶体 COD AMCSD IMA IUCr ICSD CCDC ICDD OPTIMADE OQMD NOMAD AFLOW Materials Project Bilbao PubChem NIST CAS ChemSpider USGS SDBS RefractiveIndex SciFinder Reaxys 论文 折射率'),
  ResearchCommand._(
      'library',
      _Section.libraries,
      _Input.idle,
      '参考库检索',
      'Reference search',
      '按名称或元素检索矿物和参考峰，区分离线与在线来源。',
      'Search minerals or reference peaks and distinguish local and online sources.',
      aliases: ['检索', 'Search', '检索 · 矿物和参考峰', '检索 · Search'],
      keywords: '资料 本地 参考谱',
      steps: [
        CommandStep('library.packages', '数据包清单', 'List RRUFF packages',
            '从检索页检查本地数据包标识。'),
        CommandStep(
            'library.index', '重建索引', 'Rebuild RRUFF index', '核对本地 RRUFF 数据包。'),
        CommandStep('library.download', '下载数据包', 'Download RRUFF package',
            '联网前先核对数据包标识。'),
        CommandStep('library.remove', '删除数据包', 'Remove RRUFF package',
            '选择准确的本地数据包并单独确认删除。'),
        CommandStep('library.import', '导入到参考谱库',
            'Import into reference library', '请输入矿物名并核对返回的 RRUFF 记录。'),
        CommandStep('library.rod', '按编号下载 ROD 谱', 'Download ROD spectrum by ID',
            '联网前确认 ROD 编号或当前结果行。')
      ]),
  ResearchCommand._(
      'index',
      _Section.libraries,
      _Input.idle,
      'CIF 索引',
      'CIF index',
      '选择结构目录建立索引，再按目标条件核对候选 CIF。',
      'Index a structure folder and inspect matching CIF candidates.',
      aliases: ['CIF 索引与检索', 'cif_index'],
      keywords: '晶体 结构库 检索'),
  ResearchCommand._(
      'peak.library',
      _Section.libraries,
      _Input.idle,
      '自建特征峰库',
      'Custom peak library',
      '管理本地参考峰记录，核对光谱类型及峰位单位。',
      'Review spectrum types and position units in the local peak library.',
      aliases: ['特征峰库'],
      keywords: '峰表 参考 自建',
      steps: [
        CommandStep('peak.library.new', '新建条目', 'New peak entry',
            '选择测量技术，填写峰位、条件和参考来源。'),
        CommandStep('peak.library.revise', '修订', 'Revise entry', '选中已保存的条目。'),
        CommandStep('peak.library.history', '特征峰版本记录', 'Peak library history',
            '检查参考峰的历史版本。'),
        CommandStep('peak.library.copy', '复制条目 JSON', 'Copy entry JSON',
            '先核对当前参考条目和版本。'),
        CommandStep('peak.library.paste', '粘贴条目 JSON', 'Paste entry JSON',
            '在新建或修订条目中复核输入。'),
        CommandStep('peak.library.enable', '重新启用', 'Reactivate entry',
            '检索时勾选含停用，再选择条目。'),
        CommandStep(
            'peak.library.disable', '停用', 'Deactivate entry', '先核对要停用的参考条目。')
      ]),
  ResearchCommand._(
      'gem.library',
      _Section.libraries,
      _Input.idle,
      '宝石参考库',
      'Gem reference library',
      '查询宝石参考区间及其资料来源。',
      'Look up gem reference intervals and citations.',
      aliases: ['宝石库'],
      keywords: '参考 文献'),
  ResearchCommand._(
      'spectrum.reference',
      _Section.libraries,
      _Input.spectrum,
      '当前谱参考匹配',
      'Match current spectrum',
      '按光谱类型选择本地特征峰库或拉曼 RRUFF 参考，核对候选。',
      'Choose a compatible local peak library or Raman RRUFF reference, then review the matches.',
      aliases: ['参考匹配', '光谱匹配'],
      keywords: '参考谱 比对'),
  ResearchCommand._(
      'result.peakLibrary',
      _Section.libraries,
      _Input.peakMatch,
      '峰表与自建库对照',
      'Compare peaks with custom library',
      '用所选找峰或拟合结果核对同类参考峰。',
      'Compare the selected peak list or fit with compatible references.',
      aliases: ['特征峰对照', 'peak_match'],
      keywords: '自建特征峰库 峰位证据',
      steps: [
        CommandStep('result.peakLibrary.compare', '对照并归档',
            'Compare and archive', '选择同技术参考，核对容差及范围。'),
        CommandStep('result.peakLibrary.save', '从当前峰表建条目',
            'Create entry from peak list', '需要可追溯的找峰或拟合结果。')
      ]),
  ResearchCommand._(
      'result.evidence',
      _Section.libraries,
      _Input.evidence,
      'RRUFF 峰位证据',
      'RRUFF peak evidence',
      '从拉曼峰表检索候选，核对激光波长、峰差和未解释峰。',
      'Check wavelength, offsets and unmatched peaks for Raman candidates.',
      aliases: ['RRUFF 拉曼证据', 'RRUFF 拉曼峰位证据'],
      keywords: '参考峰 证据 激光波长 矿物名 编号 容差 未解释峰',
      steps: [
        CommandStep('result.evidence.search', '检索本地库', 'Search local library',
            '准备本机 RRUFF 拉曼数据包，输入矿物名或编号和 0.01–50 cm⁻¹ 的容差。', 'Enter'),
        CommandStep('result.evidence.matches', '查看匹配', 'View matches',
            '展开候选，逐项核对实测峰、参考峰、偏差、未解释峰及测量条件。'),
        CommandStep('result.evidence.copy', '复制比对依据',
            'Copy comparison evidence', '先检索并查看候选，复核条件和数据包来源后再复制。匹配仅供研究复核。')
      ]),
  ResearchCommand._(
      'rruff',
      _Section.libraries,
      _Input.quick,
      'RRUFF 本地检索',
      'RRUFF local search',
      '在检索页输入矿物名，从本地数据包查找参考谱。',
      'Enter a mineral in Search to inspect the local RRUFF packages.',
      aliases: ['RRUFF 检索'],
      keywords: '数据包 导入 参考谱库 重建索引'),
  ResearchCommand._(
      'rod',
      _Section.libraries,
      _Input.quick,
      'ROD 在线检索',
      'ROD online search',
      '在检索页输入名称或编号，联网查询 ROD。',
      'Enter a name or ID in Search for an online ROD lookup.',
      aliases: ['ROD 检索'],
      keywords: '网络 下载'),
  ResearchCommand._(
      'quick.mineral',
      _Section.libraries,
      _Input.quick,
      '查矿物信息库',
      'Search minerals',
      '按名称或元素搜索本地矿物信息。',
      'Search local mineral records by name or element.',
      aliases: ['查矿物库', '矿物检索', 'Mineral search'],
      keywords: '本地 矿物'),
  ResearchCommand._(
      'quick.identify',
      _Section.libraries,
      _Input.quickCurve,
      '未知样谱库检索',
      'Search unknown against library',
      '以快速曲线检索候选，复核条件和匹配分数。',
      'Search for candidates and review conditions and scores for the quick curve.',
      aliases: ['未知鉴定（全库检索）', '未知鉴定', '定性鉴定'],
      keywords: 'identify 匹配 全库'),
  ResearchCommand._(
      'quick.identify_batch',
      _Section.libraries,
      _Input.quickMany,
      '批量谱库检索',
      'Batch library search',
      '仅检索勾选的曲线并分别核对候选。',
      'Review candidate matches separately for each checked spectrum.',
      aliases: ['批量检索', '批量鉴定'],
      keywords: 'identify_batch 全库'),
  ResearchCommand._(
      'quick.pair',
      _Section.libraries,
      _Input.quickCurve,
      '配对比较',
      'Pair comparison',
      '按当前快速文件查找配对参考，复核来源。',
      'Review reference pairs and their sources for the active quick file.',
      aliases: ['配对对照'],
      keywords: 'pair'),
  ResearchCommand._(
      'quick.pair_batch',
      _Section.libraries,
      _Input.quickMany,
      '批量配对',
      'Batch pair comparison',
      '按勾选顺序查找参考配对，核对每份文件。',
      'Review pairs for each checked file in the selected order.',
      aliases: ['批次配对'],
      keywords: 'pair_batch'),
  ResearchCommand._(
      'quick.peakSearch',
      _Section.libraries,
      _Input.quickCurve,
      '峰位检索（参考峰表）',
      'Search reference peak table',
      '选择包含名称及峰位的 CSV，核对所用单位。',
      'Select a CSV of names and peak positions, then verify its units.',
      aliases: ['峰位检索', 'peak_search'],
      keywords: '参考峰表 快速 匹配'),
  ResearchCommand._(
      'protect',
      _Section.protection,
      _Input.idle,
      '项目保护与迁移',
      'Project recovery and transfer',
      '查看快照和项目包，恢复时先核对目标副本。',
      'Review snapshots and packages. Verify the recovery destination first.',
      aliases: [
        '项目保护与迁移 · 增量快照 · 项目包',
        'Project recovery · Snapshots · Project packages'
      ],
      keywords: '恢复 备份 自动快照 保护目录',
      steps: [
        CommandStep(
            'protect.manual', '立即备份全库', 'Back up library now', '确认本机恢复目录空间充足。'),
        CommandStep('protect.automatic', '自动增量快照',
            'Automatic incremental snapshots', '检查保留数量和可用空间。'),
        CommandStep(
            'protect.test', '试恢复校验', 'Test recovery', '选择恢复点并预留临时副本空间。'),
        CommandStep('protect.recover', '恢复至新目录', 'Restore to new folder',
            '核对恢复点，使用独立目录。'),
        CommandStep('protect.package', '导出项目包', 'Export project package',
            '检查关联项目、照片和完整工作簿。'),
        CommandStep(
            'protect.whole', '导出整个样品库', 'Export entire library', '勾选前核对导出范围。'),
        CommandStep('protect.import', '导入项目包为副本', 'Import a package as a copy',
            '一次导入一个项目包，核对独立副本。'),
        CommandStep('protect.last', '从刚导出的包恢复',
            'Restore latest exported package', '先成功导出项目包。')
      ]),
  ResearchCommand._(
      'sample.backup',
      _Section.protection,
      _Input.idle,
      '备份全部样品',
      'Back up all samples',
      '核对样品库后选择备份文件位置。',
      'Check the sample library and choose a backup destination.',
      aliases: ['全部样品备份'],
      keywords: '样品库管理 backup'),
  ResearchCommand._(
      'sample.restore',
      _Section.protection,
      _Input.idle,
      '恢复为独立副本',
      'Restore as a separate copy',
      '选择备份并复核恢复出的独立副本。',
      'Select a backup and verify the separately restored copy.',
      aliases: ['恢复副本'],
      keywords: '样品库管理 restore'),
  ResearchCommand._(
      'sample.diagnostics',
      _Section.protection,
      _Input.idle,
      '导出脱敏诊断',
      'Export redacted diagnostics',
      '选择诊断文件位置，共享前自行复核内容。',
      'Save diagnostics and review the contents before sharing.',
      aliases: ['脱敏诊断'],
      keywords: '样品库管理 diagnostics'),
  ResearchCommand._(
      'components', _Section.preferences, _Input.idle,
      '专业组件', 'Research components',
      '安装、关联或检查本机 GSAS-II 计算组件。', 'Install, link or test GSAS-II on this computer.',
      keywords: '一键 下载 安装 本机 精修 引擎 管理 GSAS-II'),
  ResearchCommand._(
      'mcp', _Section.preferences, _Input.any,
      'AI 接入 · MCP', 'AI access · MCP',
      '复制连接配置，授权 AI 操作本机工作台，随时查看记录或断开。', 'Connect a local MCP client, review access, or disconnect.',
      keywords: '智能体 连接 授权 模型 上下文 控制 API Claude Codex DeepSeek'),
  ResearchCommand._(
      'setup',
      _Section.preferences,
      _Input.idle,
      '语言与可选组件',
      'Language and components',
      '设置界面语言并检查可选组件状态。',
      'Set the interface language and check optional components.',
      aliases: [
        '语言与可选组件 · 首次启动向导 · Language and components · Setup',
        '首次启动向导',
        '可选组件',
        'Optional components'
      ],
      keywords: 'English 中文 界面 初始设置'),
  ResearchCommand._(
      'data.root',
      _Section.preferences,
      _Input.idle,
      '数据目录',
      'Data directory',
      '保留草稿并关闭编辑窗口后检查或重新连接数据目录。',
      'Save drafts and close editors before checking or reconnecting a data folder.',
      aliases: ['切换数据目录'],
      keywords: '数据文件夹 重新连接'),
  ResearchCommand._(
      'data.folder',
      _Section.preferences,
      _Input.idle,
      '打开数据文件夹',
      'Open data folder',
      '在系统文件管理器查看当前数据文件夹。',
      'Reveal the current data folder in the system file manager.',
      aliases: ['数据文件夹'],
      keywords: '打开目录'),
  ResearchCommand._(
      'theme',
      _Section.preferences,
      _Input.any,
      '切换主题',
      'Toggle theme',
      '在浅色和深色界面之间切换。',
      'Switch between light and dark appearance.',
      aliases: ['切换主题（浅/深）', 'Toggle theme (light/dark)'],
      keywords: '深色 亮色 暗色 外观'),
  ResearchCommand._(
      'health',
      _Section.preferences,
      _Input.idle,
      '环境自检',
      'System check',
      '核对本地数据目录、参考库和可写状态。',
      'Check local data, reference libraries and write access.',
      aliases: ['环境自检（数据目录/库/可写）'],
      keywords: '诊断 本机 检查'),
  ResearchCommand._(
      'updates',
      _Section.preferences,
      _Input.idle,
      '检查更新',
      'Check for updates',
      '查看版本信息与可用的安装包或绿色包。',
      'Review release information and available installer or portable packages.',
      aliases: ['检查更新 · 下载新版本 · 安装包与绿色包', '下载新版本'],
      keywords: '升级 版本 检查 下载'),
  ResearchCommand._(
      'assistant',
      _Section.guidance,
      _Input.any,
      '科研助手',
      'Assistant',
      '查找工具和参数，有样品时可核对所用原件及结果。',
      'Look up tools and parameters and inspect the sample context when available.',
      aliases: [
        '科研助手 · 查功能与参数',
        'Research assistant · Tools and parameters',
        'Research assistant'
      ],
      keywords: '问答 配方 方法 风险复核'),
  ResearchCommand._(
      'learn',
      _Section.guidance,
      _Input.any,
      '学习中心',
      'Learning',
      '选择课程或教学实操，在合成样品上练习。',
      'Choose a course or practice with synthetic samples.',
      aliases: [
        '学习中心 · 互动课程 · 新手引导',
        'Learning center · Courses · Quick start',
        '学习中心 · 互动课程',
        'Learning center',
        'Interactive courses'
      ],
      keywords: '教学 新手 入门'),
  ResearchCommand._(
      'terms',
      _Section.guidance,
      _Input.any,
      '科研术语卡',
      'Research terms',
      '查看归一化、峰面积、拟合误差和匹配分数的解释。',
      'Review normalization, peak area, fitting error and match scores.',
      aliases: ['科研术语卡 · 归一化 峰面积 拟合误差 匹配分数 离线说明'],
      keywords: '离线说明 术语'),
  ResearchCommand._(
      'manual',
      _Section.guidance,
      _Input.any,
      '使用说明书',
      'User guide',
      '在学习中心查看本地使用说明和实操材料。',
      'Open the local guide and practical material in the learning center.',
      aliases: ['使用说明', '说明书', 'Manual'],
      keywords: '手册 帮助 文档'),
];
