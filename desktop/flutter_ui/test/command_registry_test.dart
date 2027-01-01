import 'dart:io';

import 'package:crystal_ui/ui/command_registry.dart';
import 'package:crystal_ui/ui/publication_rules.dart';
import 'package:crystal_ui/ui/studio_hub.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import '../tool/command_catalog.dart';

// Immutable v5.1.0 fixtures. Do not derive expected IDs or labels from the
// live registry: deleting a route from both search and navigation must fail.
const _legacyTasks = <String, (String, String)>{
  'home': ('科研工作台', 'Workspace'),
  'data': ('数据', 'Data'),
  'structure': ('结构', 'Structure'),
  'library': ('检索', 'Search'),
  'learn': ('学习中心', 'Learning'),
  'import': ('导入到样品', 'Import to sample'),
  'cif': ('导入 CIF', 'Open CIF'),
  'inbox': ('仪器档案', 'Instruments'),
  'table': ('编辑数据表', 'Edit table'),
  'preprocess': ('预处理', 'Preprocess'),
  'batch': ('批量分析', 'Batch'),
  'workflow': ('科研工作流', 'Workflow'),
  'stats': ('样品对照', 'Compare'),
  'quick': ('快速分析', 'Quick analysis'),
  'plot': ('绘图', 'Plot'),
  'open': ('打开原件绘图', 'Plot source'),
  'publication': ('出版排版', 'Publication'),
  'outputs': ('导出历史', 'Export history'),
  'assistant': ('科研助手', 'Assistant'),
  'report': ('样品报告', 'Sample report'),
  'panels': ('多子图排版', 'Panel layout'),
  'spectrumReport': ('光谱报告', 'Spectrum report'),
  'crystal': ('三维测量', '3D measurement'),
  'section': ('晶面切片', 'Section'),
  'xrd': ('多相 XRD', 'Multiphase XRD'),
  'index': ('CIF 索引', 'CIF index'),
  'lattice': ('晶胞几何', 'Lattice'),
  'peaks': ('找峰', 'Peaks'),
  'fit': ('分峰拟合', 'Peak fitting'),
  'quant': ('光谱定量', 'Quantitation'),
  'pls': ('PLS1 定量', 'PLS1 calibration'),
  'observe': ('观察记录', 'Observation'),
  'micro': ('显微测量', 'Microscopy'),
  'compare': ('联合对照', 'Gem comparison'),
  'color': ('透射色度', 'Colorimetry'),
};
const _legacyPalette = <String, String>{
  '语言与可选组件 · 首次启动向导 · Language and components · Setup': 'setup',
  '样品与分析记录': 'home',
  '科研术语卡 · 归一化 峰面积 拟合误差 匹配分数 离线说明': 'terms',
  '项目保护与迁移 · 增量快照 · 项目包': 'protect',
  '数据目录': 'data.root',
  '导入数据 · 光谱、CIF 或表格': 'import',
  '检索 · 矿物和参考峰': 'library',
  '分析 · 光谱处理与批量任务': 'quick',
  '绘图工作台': 'quick.workbench',
  '打开工作表': 'quick.sheet',
  '导入 CIF': 'cif',
  'XRD 模拟': 'quick.xrd',
  'RRUFF 本地检索': 'rruff',
  'ROD 在线检索': 'rod',
  '添加文件': 'quick.add',
  '添加文件夹 / 数据包': 'quick.folder',
  '标定曲线（定量）': 'quick.quant',
  '未知鉴定（全库检索）': 'quick.identify',
  '批量鉴定': 'quick.identify_batch',
  '配对比较': 'quick.pair',
  '批量配对': 'quick.pair_batch',
  '峰位检索（参考峰表）': 'quick.peakSearch',
  '聚类分析': 'quick.cluster',
  '二维成像热图': 'quick.map',
  '多谱叠加': 'quick.overlay',
  '拼版 A/B/C': 'quick.grid',
  '平均光谱': 'quick.average',
  '相减 A−B': 'quick.subtract',
  '拼接': 'quick.concat',
  '相似度矩阵': 'quick.similarity',
  '谱段替换': 'quick.replace',
  '峰拟合（选中峰）': 'quick.fit',
  '元素周期表（选元素给曲线配色）': 'quick.element',
  '清空元素配色': 'quick.clearElements',
  '配色：色盲友好 / 莫兰迪 / Nature': 'quick.palette',
  '切换文件树分组（文件夹 / 格式）': 'quick.group',
  '导出出版图（多面体）': 'quick.figure',
  '导出多面板图 A/B/C/D': 'quick.panels',
  '导出旋转 GIF': 'quick.animation',
  '导出 PNG': 'quick.export.png',
  '导出 SVG': 'quick.export.svg',
  '导出 PDF': 'quick.export.pdf',
  '导出 CSV': 'quick.export.csv',
  '导出 Excel（带图表）': 'quick.export.xlsx',
  '导出峰表 CSV': 'quick.export.peaks',
  '生成 HTML 报告': 'quick.report',
  '开始批处理': 'quick.batch',
  '查矿物信息库': 'quick.mineral',
  '科研助手 · 查功能与参数': 'assistant',
  '学习中心 · 互动课程 · 新手引导': 'learn',
  '使用说明书': 'manual',
  '环境自检（数据目录/库/可写）': 'health',
  '检查更新 · 下载新版本 · 安装包与绿色包': 'updates',
  '最近打开': 'quick.recent',
  '打开数据文件夹': 'data.folder',
  '切换主题（浅/深）': 'theme',
  '切换到「结构」页': 'structure',
  '切换到「绘图」页': 'plot',
  '切换到「文件」页': 'files',
  '教学示例 · 拉曼出峰表 · 拉曼光谱 寻峰 峰表': 'example.raman',
  '教学示例 · CIF 与实测 XRD 比对 · 晶体 衍射 粉末比对 合成谱': 'example.xrd',
  '教学示例 · 宝石观察记录 · 宝石学 相对密度 观察统计': 'example.gem',
};

// v5.1.0 project/source/result labels, scoped controls and top-bar aliases.
// Repeated labels with different meanings are documented in the entry audit.
const _legacyControls = <String, List<String>>{
  'crystal_view': ['晶胞视角', '调整晶胞视角', '结构同步旋转'],
  'source': [
    '原谱区间统计',
    '返回序列趋势',
    'Open source trend',
    '查看仪器方法档案',
    'Open instrument method',
    '返回 PLS1 来源结果',
    '返回外标来源结果',
    '查看首次标定',
    'Open original calibration',
    '原始数据',
    '查看原始序列',
    'Open source spectrum',
    '查看校正结果',
    'Open correction result',
    '查看采集方法档案',
    'Open acquisition method',
    '查看重读前的 JWS 记录',
    'View the previous JWS reading',
    '从归档原件读取文件历史',
    'Read file history'
  ],
  'extensions': ['扩展管理', '扩展分析'],
  'lattice': ['晶胞几何', '修改晶面与晶向', '七晶系计算器'],
  'section': ['晶面切片与测量', '修改切片与原子选择'],
  'result.peakLibrary': ['特征峰对照'],
  'sheet_plot': ['数据表联动图'],
  'sheet_grid': ['网格制图'],
  'paper_table': ['论文三线表', '编辑三线表'],
  'sheet_table': ['派生三线表'],
  'stats': ['样品对照与统计'],
  'observe': ['宝石观察'],
  'absorption': ['吸光度换算'],
  'cell': ['晶胞参数表'],
  'sites': ['分数坐标及占位表'],
  'baselines': ['基线比较'],
  'preprocess': ['光谱预处理'],
  'joint_fit': ['联合拟合', '编辑联合拟合', '分区与跨样品联合拟合'],
  'instrument_method': ['仪器方法记录', 'Instrument method record'],
  'result.methodJson': ['导出记录 JSON', 'Export JSON record'],
  'result.methodOriginal': ['导出原件副本', 'Export original copy'],
  'beam_correction': ['样品与参考校正', 'Sample and reference correction'],
  'series_trend': ['序列特征窗趋势', 'Series window trends'],
  'result.vendor': ['厂商结果对照', 'Compare vendor results'],
  'quant': ['Spectral quantitation'],
  'pls': ['PLS1 多变量定量'],
  'spectral_map': ['光谱面扫描'],
  'spectral_stats': ['光谱统计', '编辑光谱统计', '调整方案对照'],
  'xrd.compare': ['XRD 比对'],
  'xrd.difference': ['XRD 差值图', '生成 XRD 差值图'],
  'color': ['CIE 透射色度', '修改色度条件'],
  'compare': ['宝石联合对照', '修改联合对照'],
  'absorption_bands': ['吸收带与特征窗口', '调整吸收窗口'],
  'micro': ['显微照片测量', '显微标尺与测量', '编辑显微测量'],
  'gsas_profile': ['GSAS-II 精修谱复核', 'GSAS-II 交换'],
  'width_standard': ['仪器展宽校准'],
  'crystallite': ['晶粒尺寸与微应变', '修改展宽方案'],
  'cell_refine': ['晶胞参数精修', '索引峰表精修', '修改精修方案'],
  'xrd': ['XRD 多相对照', '修改相与仪器参数'],
  'xrd.annotate': ['标注 hkl'],
  'result.diff': ['查看版本差异'],
  'result.sheetSource': ['查看重算前的来源结果'],
  'result.parent': ['查看父结果'],
  'result.extension': ['按扩展格式导出', '另存派生曲线'],
  'result.peaks.none': ['不扣基线'],
  'result.peaks.linear': ['线性基线'],
  'result.peaks.asls': ['AsLS'],
  'result.peaks.snip': ['SNIP'],
  'result.seriesTable': ['生成逐帧数据表', 'Create per-frame table'],
  'result.derived': ['生成派生谱', 'Create derived spectrum'],
  'result.predict': [
    '沿用线性外标预测',
    '沿用已保存模型预测',
    'Predict with saved calibration',
    'Predict with saved model'
  ],
  'result.reconstruct': ['重建线性外标', 'Rebuild linear calibration'],
  'result.drift': ['质控漂移', 'QC drift'],
  'result.methods': ['对照处理方案'],
  'spectrum.continuePeaks': ['用处理谱找峰'],
  'spectrum.continueFit': ['用处理谱分峰拟合'],
  'result.baselines': ['比较基线'],
  'result.evidence': ['RRUFF 峰位证据', 'RRUFF 拉曼峰位证据', '检索本地库'],
  'result.template': ['保存模板'],
  'publication': ['出版图表'],
  'result.edit': [
    '调整样品并重建外标',
    '调整参数并重新拟合',
    '调整参数生成新版本',
    'Edit samples and rebuild',
    'Edit and refit',
    'Recalculate as a new version'
  ],
  'result.repeat': ['按原参数复算'],
  'result.csv': [
    '导出逐点 CSV',
    '导出逐帧 CSV',
    'Export point-by-point CSV',
    'Export per-frame CSV',
    '导出结果 CSV'
  ],
  'result.json': ['导出结果 JSON'],
  'inbox.watch': ['监看仪器目录', 'Watch instrument folder'],
  'inbox.profiles': ['仪器档案与状态', 'Instrument profiles and status'],
  'gem.library': ['宝石参考库'],
  'open': ['在工作区打开'],
  'source.signals': ['导出已选信号（ZIP）', 'Export mapped signals (ZIP)'],
  'source.jws': [
    '导出 JRS 全通道（ZIP）',
    '导出 JWS 全通道（ZIP）',
    'Export all JRS channels (ZIP)',
    'Export all JWS channels (ZIP)'
  ],
  'source.jcamp': [
    '导出当前 JCAMP-DX 谱块（ZIP）',
    'Export current JCAMP-DX block (ZIP)'
  ],
  'source.opus': [
    '导出所选 OPUS 块全部帧（ZIP）',
    'Export all frames in this OPUS block (ZIP)'
  ],
  'source.spc': ['导出全部 SPC 子谱（ZIP）', 'Export all SPC spectra (ZIP)'],
  'index': ['CIF 索引与检索'],
  'peak.library': ['自建特征峰库'],
  'protect': ['项目保护与迁移'],
  'sample.backup': ['备份全部样品'],
  'sample.restore': ['恢复为独立副本'],
  'sample.diagnostics': ['导出脱敏诊断'],
  'terms': ['科研术语卡'],
  'doc.tree': ['显示或收起样品树', '显示样品树', '收起样品树'],
  'doc.info': ['显示或收起属性', '显示属性', '收起属性', '测量条件与处理参数'],
  'doc.swap': ['样品树移至左侧', '样品树移至右侧'],
  'doc.reset': ['恢复默认侧栏与分屏比例'],
  'doc.pin': ['固定当前文档作对照', '取消固定'],
  'doc.reopen': ['恢复关闭的文档', 'Ctrl+Shift+T'],
  'learn': ['学习中心 · 互动课程'],
  'import': ['导入数据'],
  'sample.resume': ['打开样品'],
  'cif': ['打开 CIF', '导入 CIF…'],
  'command.search': ['搜索工具', '搜索命令'],
  'quick.archive': ['归档当前文件 / 查看来源'],
  'quick.folder': ['导入文件夹或数据包', '导入文件夹'],
  'health': ['环境自检'],
  'updates': ['检查更新'],
  'manual': ['使用说明', '说明书'],
  'setup': ['语言与可选组件'],
  'theme': ['切换主题'],
  'home': ['样品'],
  'files': ['文件', '全谱', '返回光谱', '报告文件夹', '清空列表'],
  'quick.snapshot': ['另存当前视角'],
  'quick.figure': ['多面体出版图', '导出出版图'],
  'quick.export.cif': ['导出 CIF'],
  'quick.batch': ['批处理', '取消批处理', '查看批次记录'],
  'quick.report': ['分析报告', '导出报告', 'HTML 报告'],
  'quick.peakTable': ['峰表与数据'],
  'source.reread': ['按原件重读 JWS', 'Read JWS again'],
  'sample.new': ['新建样品'],
  'doc.close': ['关闭文档', 'Ctrl+W'],
  'doc.next': ['Ctrl+Tab'],
  'doc.previous': ['Ctrl+Shift+Tab'],
  'report': ['导出样品报告'],
  'quick.fitRange': ['对选区拟合', '拟合选区'],
  'quick.peaks': ['峰位表'],
  'quick.subtract_k': ['交互相减', 'A−k·B'],
  'quick.molecule': [
    '画分子',
    '画分子…',
    '生成 SMILES',
    '生成 2D',
    '生成 3D',
    '交互 3D',
    '保存 PNG',
    '保存 SVG'
  ],
  'quick.xrdCompare': ['比对实测谱'],
  'quick.export.html': ['导出 3D HTML'],
  'quick.cluster': ['聚类 + 主成分'],
  'quick.overlay': ['多数据图叠加'],
  'quick.map': ['二维热图'],
  'quick.average': ['平均'],
  'quick.similarity': ['相似度'],
  'quick.identify': ['定性鉴定', '未知鉴定'],
  'quick.quant': ['定量标定'],
  'quick.peakSearch': ['峰位检索'],
  'quick.sheet': ['导出 LaTeX', '导出 Markdown', '导出 HTML', '载入当前文件前 80 行'],
  'quick.workbench': ['打开工作台…'],
  'quick.export.peaks': ['峰表 CSV'],
  'quick.mineral': ['矿物检索', '查矿物库'],
  'rruff': ['RRUFF 检索'],
  'rod': ['ROD 检索'],
  'library': ['数据包清单', '导入到参考谱库', '按编号下载 ROD 谱', '重建索引', '下载数据包', '删除数据包'],
  'structure': [
    '应用元素',
    '删除',
    '移动',
    '加原子',
    '重建键',
    '超胞',
    '重置编辑',
    '重建结构索引',
    '显示晶胞',
    '显示晶轴',
    '隐藏晶胞',
    '隐藏晶轴',
    '复位视角',
    '看三维',
    'CrystalWalk 三维'
  ],
  'data.folder': ['数据文件夹'],
  'quick': ['全选光谱', '全选筛选结果', '清空勾选', '图注清单'],
  'quick.panels': ['多面板图'],
  'quick.animation': ['旋转图'],
};
const _empty = CommandContext();
const _sample = CommandContext(sample: true);
const _raman = {
  'id': 'a',
  'kind': 'raman',
  'metadata': {'axis': '拉曼位移 (cm⁻¹)'}
};
const _cif = {'id': 'a', 'kind': 'structure'};
const _xrd = {
  'id': 'a',
  'kind': 'xrd',
  'metadata': {'axis': '2θ (°)'}
};
const _source = CommandContext(sample: true, asset: _raman);
const _quick = CommandContext(quick: true);
const _quickCurve =
    CommandContext(quick: true, asset: {'kind': 'CSV', 'name': 'trace.csv'});
const _quickModel = CommandContext(quick: true, asset: _cif);
const _quickPair = CommandContext(quick: true, checked: 2);
const _always = {
  'home',
  'command.search',
  'theme',
  'assistant',
  'mcp',
  'learn',
  'terms',
  'manual'
};
CommandContext _result(String op,
        {Map asset = _raman,
        Map params = const {},
        Map data = const {},
        bool versions = false}) =>
    CommandContext(
        sample: true,
        asset: asset,
        result: {'asset': 'a', 'operation': op, 'params': params, 'data': data},
        versions: versions);

CommandContext _methodRecord(String mode, {String? key = 'instrument-1'}) =>
    CommandContext(sample: true, asset: _raman, result: {
      'id': key,
      'asset': 'a',
      'operation': 'instrument_method',
      'data': {
        'method': {'mode': mode}
      }
    });

/// At least one real target for every public entry, including the dispatchers
/// that select further inputs in their own dialogs.
Map<String, CommandContext> _readyTargets() {
  final targets = <String, CommandContext>{};
  void assign(String ids, CommandContext ctx) {
    for (final id in ids.split(' ')) {
      if (targets.containsKey(id))
        throw StateError('Duplicate fixture for $id');
      targets[id] = ctx;
    }
  }

  assign(_always.join(' '), _empty);
  assign(
      'sample.resume example.raman example.xrd example.gem data sample.new import files sample.importPhoto '
      'quick.add quick.folder quick.recent quick.ternary structure cif lattice reference.explore library index peak.library gem.library '
      'protect sample.backup sample.restore sample.diagnostics setup components data.root data.folder health updates',
      _empty);
  assign(
      'sample.tasks doc.tree doc.info doc.swap doc.reset inbox inbox.watch inbox.profiles '
      'observe compare stats batch workflow extensions report outputs',
      _sample);
  assign('doc.reopen', const CommandContext(sample: true, reopen: true));
  assign(
      'source doc.next doc.previous doc.close doc.pin open plot quick spectrumReport '
      'instrument_method preprocess spectrum.baseline spectrum.smooth spectrum.normalize '
      'spectrum.advancedPreprocess quant pls spectrum.reference peaks fit spectrum.range '
      'spectrum.preview spectrum.compare spectrum.advancedPeaks spectrum.advancedFit baselines '
      'spectrum.export spectrum.recipe beam_correction',
      _source);
  assign('pearl_images lab_pairs eos_fit strain_tensor', const CommandContext(sample: true,asset: {'kind':'table'}));
  assign('emission_cie libs_pca mossbauer', const CommandContext(sample: true,asset: {'kind':'table'}));
  assign('sample_map kriging tas', const CommandContext(sample: true,asset: {'kind':'table'}));
  assign('tw_concordia luhf_isochron', const CommandContext(sample: true,asset: {'kind':'table'}));
  assign('reciprocal_volume spectral_volume', const CommandContext(sample: true,asset: {'kind':'table'}));
  assign('table spectral_map width_standard crystallite cell_refine phosphorescence element_screen',
      const CommandContext(sample: true, asset: {'kind': 'table'}));
  assign(
      'sheet_plot sheet_grid sheet_table',
      const CommandContext(sample: true, asset: {
        'kind': 'table',
        'metadata': {
          'sheet': {'parent': 'origin'}
        }
      }));
  assign(
      'absorption color',
      const CommandContext(sample: true, asset: {
        'kind': 'uvvis',
        'metadata': {
          'axis': '波长 (nm)',
          'channels': ['%T']
        }
      }));
  assign('habit_sketch micro_insets', const CommandContext(sample:true,hasPhoto:true,asset:{'id':'a','kind':'gem'}));
  assign('xrd gsas_profile gsas_refine', const CommandContext(sample: true, asset: _xrd));
  assign('tilt_modes', const CommandContext(sample: true,asset: _cif));
  assign('crystal_view section cell sites simulate xrd.compare crystal adp_table adp_ellipsoids coordination_ivton',
      const CommandContext(sample: true, asset: _cif));
  assign(
      'series_trend source.opus',
      const CommandContext(sample: true, asset: {
        'kind': 'ir',
        'metadata': {
          'opus': {
            'series': {'count': 3}
          }
        }
      }));
  assign(
      'source.signals',
      const CommandContext(sample: true, asset: {
        'kind': 'ir',
        'suffix': '.dpt',
        'metadata': {
          'quality': {'points': 7}
        }
      }));
  assign(
      'source.jws',
      const CommandContext(
          sample: true, asset: {'kind': 'raman', 'suffix': '.jrs'}));
  assign(
      'source.reread',
      const CommandContext(
          sample: true,
          asset: {'kind': 'ir', 'suffix': '.jws', 'review_jws': true}));
  assign(
      'source.jcamp',
      const CommandContext(sample: true, asset: {
        'kind': 'ir',
        'metadata': {
          'jcamp': {'block': 1}
        }
      }));
  assign(
      'source.spc',
      const CommandContext(
          sample: true, asset: {'kind': 'ir', 'suffix': '.spc'}));
  assign('spectrum.discard',
      const CommandContext(sample: true, asset: _raman, pending: true));
  assign(
      'spectrum.continueFit spectrum.continuePeaks',
      const CommandContext(sample: true, asset: _raman, frozen: true, result: {
        'id': 'r',
        'asset': 'a',
        'operation': 'preprocess',
        'params': {
          'provenance': {'output_sha256': 'output'},
          'derivative': 0
        }
      }));
  assign('spectrum.apply',
      const CommandContext(sample: true, asset: _raman, preview: true));
  assign('spectrum.archive',
      const CommandContext(sample: true, asset: _raman, draft: true));
  assign('spectrum.undo',
      const CommandContext(sample: true, asset: _raman, undo: true));
  assign('spectrum.redo',
      const CommandContext(sample: true, asset: _raman, redo: true));
  assign(
      'result.csv result.json result.diff publication panels paper_table result.parent '
      'result.template result.repeat result.edit result.baselines result.peakLibrary result.evidence',
      _result('peaks',
          data: {
            'rows': [
              {'x': 500}
            ]
          },
          params: {
            'provenance': {'parent': 'result-0'}
          },
          versions: true));
  assign(
      'micro',
      _result('gem',
          asset: {'id': 'a', 'kind': 'gem'}, data: {'photo_preview': 'png'}));
  assign(
      'result.sheetSource',
      _result('sheet_plot', asset: {
        'id': 'a',
        'kind': 'table'
      }, params: {
        'provenance': {
          'sheet_reference': {'result': 'r'}
        }
      }));
  assign('result.extension', _result('extension', params: {'kind': 'parser'}));
  assign('result.methods', _result('preprocess'));
  assign('spectral_stats', _result('spectral_stats'));
  assign('joint_fit', _result('fit'));
  assign('absorption_bands',
      _result('absorption', asset: {'id': 'a', 'kind': 'uvvis'}));
  assign(
      'result.peaks.none result.peaks.linear result.peaks.asls result.peaks.snip',
      _result('baselines', data: {
        'baseline_counts': {'none': 1, 'linear': 0, 'asls': 3, 'snip': 2}
      }));
  assign('xrd.difference', _result('compare', asset: _cif));
  assign('xrd.annotate', _result('multiphase', asset: _xrd));
  assign(
      'result.vendor result.drift result.predict',
      _result('quantitation', data: {
        'quantitation': {'qc_status': 'pass'}
      }));
  assign('result.methodJson result.methodOriginal', _methodRecord('exchange'));
  assign(
      'result.reconstruct',
      _result('instrument_method', data: {
        'method': {'mode': 'exchange'}
      }));
  assign(
      'result.seriesTable',
      _result('series_trend', data: {
        'series_trend': {'valid': 2}
      }));
  assign(
      'result.derived',
      _result('beam_correction', data: {
        'beam_correction': {'can_derive': true}
      }));
  assign(
      'quick.group quick.molecule quick.element quick.clearElements quick.palette rruff rod quick.mineral',
      _quick);
  assign(
      'quick.archive quick.sheet quick.fit quick.peaks quick.peakTable quick.quant quick.workbench quick.report '
      'quick.export.png quick.export.svg quick.export.pdf quick.export.csv quick.export.xlsx quick.export.peaks '
      'quick.identify quick.pair quick.peakSearch',
      _quickCurve);
  assign(
      'quick.snapshot quick.xrd quick.figure quick.panels quick.animation quick.export.cif quick.export.html',
      _quickModel);
  assign('quick.xrdCompare',
      const CommandContext(quick: true, asset: _cif, quickMeasured: true));
  assign('quick.batch', const CommandContext(quick: true, quickVisible: 1));
  assign('quick.fitRange',
      const CommandContext(quick: true, asset: _raman, selection: true));
  assign(
      'quick.average quick.concat quick.cluster quick.similarity quick.overlay quick.map quick.grid '
      'quick.identify_batch quick.pair_batch quick.subtract quick.subtract_k',
      _quickPair);
  assign(
      'quick.replace',
      const CommandContext(
          quick: true,
          asset: _raman,
          quickFirst: 'a',
          checked: 2,
          selection: true));
  return targets;
}

void main() {
  test('A pending command is bound to its original document, object and version', () {
    final asset = <String,dynamic>{'id':'same','sha256':'a'};
    final provenance = <String,dynamic>{'version':2,'output_sha256':'h'};
    Object at({String project='p', String doc='d', String selection='r1'}) =>
      CommandContext(projectId:project, documentId:doc, asset:asset,
        result:{'id':'r','params':{'provenance':provenance}},
        checked:1, selectionId:selection).targetStamp;
    final frozen = at();
    expect(frozen, at());
    expect(frozen, isNot(at(project:'other')));
    expect(frozen, isNot(at(doc:'other')));
    expect(frozen, isNot(at(selection:'r2')));
    provenance['version']=3;
    expect(frozen, isNot(at()));
    provenance['version']=2;
    asset['sha256']='b';
    expect(frozen, isNot(at()));
    expect(const CommandContext(result:{'params':'legacy'}).targetStamp,isNotNull);
  });

  test('Whole-crystal views keep their owner as a selection initializes', () {
    final asset = {'id': 'a', 'sha256': 'a' * 64};
    CommandContext context(String? selected, {String doc = 'd', int version = 1}) =>
        CommandContext(
            projectId: 'p', documentId: doc, asset: asset, selectionId: selected,
            result: {'id': 'r', 'params': {'provenance': {'version': version}}});
    final owner = context(null).sourceStamp;
    expect(owner, context('atom-1').sourceStamp);
    expect(context(null).targetStamp, isNot(context('atom-1').targetStamp));
    expect(owner, isNot(context(null, doc: 'replacement').sourceStamp));
    expect(owner, isNot(context(null, version: 2).sourceStamp));
    asset['sha256'] = 'b' * 64;
    expect(owner, isNot(context(null).sourceStamp));
  });

  final ready = _readyTargets();
  test('each registered action and editor step has one stable owner', () {
    final allIds = [
      for (final c in commandRegistry) ...[c.id, ...c.steps.map((s) => s.id)]
    ];
    expect(allIds.toSet(), hasLength(allIds.length));
    expect(commandRegistry.map((c) => c.id), unorderedEquals(ready.keys));
    expect(commandRegistry.map((c) => c.area).toSet(),
        unorderedEquals(commandAreas.keys));
    expect(
        commandRegistry
            .where((c) => c.area == 'tools')
            .map((c) => c.group)
            .toSet(),
        unorderedEquals(['spectra', 'crystal', 'xrd', 'gem', 'chemometrics', 'geoscience']));
    final keys =
        commandRegistry.map((c) => c.shortcut).where((k) => k.isNotEmpty);
    expect(keys.toSet(), hasLength(keys.length));
    for (final id in allIds) {
      expect(id, matches(RegExp(r'^[a-z][A-Za-z0-9_.]*$')));
    }
  });

  for (final c in commandRegistry) {
    test(c.acceptance, () {
      expect(commandById(c.id), same(c));
      expect(c.label(false), c.zh);
      expect(c.label(true), c.en);
      expect(c.helpLink, endsWith('#cmd-${c.id}'));
      for (final en in [false, true]) {
        expect(c.groupLabel(en).trim(), isNotEmpty);
        expect(c.areaLabel(en).trim(), isNotEmpty);
        expect(c.helpText(en).trim(), isNotEmpty);
        expect(c.disabled(ready[c.id]!, english: en), isNull, reason: c.id);
        final busy = c.disabled(const CommandContext(busy: true), english: en);
        if (_always.contains(c.id)) {
          expect(busy, isNull);
        } else {
          expect(busy, isNotEmpty);
          expect(busy, contains(en ? 'Wait' : '等待'));
        }
        if (ready[c.id] != _empty) {
          final hint = c.disabled(_empty, english: en);
          expect(hint, isNotEmpty, reason: c.id);
          expect(hint!.contains(RegExp(r'[\u4e00-\u9fff]')), !en);
        }
      }
      expect(c.target, isNotEmpty);
      expect(c.targetEn, isNotEmpty);
      expect(c.keywords, isNotEmpty);
      expect(c.matches(''), isTrue);
      expect(c.matches('no-such-command-79241'), isFalse);
      for (final term in [
        c.id,
        c.zh,
        c.en,
        ...c.aliases,
        if (c.shortcut.isNotEmpty) c.shortcut
      ]) {
        expect(c.matches(term), isTrue, reason: term);
        expect(resolveCommandId(term), c.id, reason: term);
      }
      for (final step in c.steps) {
        expect(step.id, startsWith('${c.id}.'));
        expect(step.hint, isNotEmpty);
        expect(resolveCommandId(step.id), c.id);
        for (final term in [
          step.id,
          step.zh,
          step.en,
          if (step.shortcut.isNotEmpty) step.shortcut
        ]) {
          expect(c.matches(term), isTrue, reason: term);
        }
      }
    });
  }

  test(
      'studio hub blocks execution, then dispatches one stable ID when corrected',
      () async {
    var current = _empty;
    var english = false;
    final called = <String>[], blocked = <String>[];
    final hub = StudioHub(
      context: () => throw StateError('unexpected modal'),
      current: () => current,
      isEnglish: () => english,
      execute: (id) async {
        called.add(id);
      },
      report: blocked.add,
    );
    addTearDown(hub.dispose);
    for (final lang in [false, true]) {
      english = lang;
      for (final c in commandRegistry.where((c) => c.id != 'command.search')) {
        called.clear();
        blocked.clear();
        current = const CommandContext(busy: true);
        if (!_always.contains(c.id)) {
          await hub.run(c.id);
          expect(blocked.removeLast(), c.disabled(current, english: english),
              reason: c.id);
          expect(called, isEmpty);
        }
        current = _empty;
        if (c.disabled(current) != null) {
          await hub.run(c.label(english));
          expect(blocked.removeLast(), c.disabled(current, english: english),
              reason: c.id);
          expect(called, isEmpty);
        }
        current = ready[c.id]!;
        await hub.run(c.label(english));
        expect(blocked, isEmpty, reason: c.id);
        expect(called, [c.id], reason: c.id);
        expect(hub.recent.first, c.id);
      }
    }
    for (final entry in _legacyPalette.entries) {
      current = ready[entry.value]!;
      called.clear();
      await hub.run(entry.key);
      expect(called, [entry.value], reason: entry.key);
    }
    expect(hub.recent.length, lessThanOrEqualTo(16));
  });

  testWidgets(
      'directory places all old titles and main IDs first and rechecks the target on open',
      (t) async {
    late BuildContext home;
    var current = _empty;
    var english = false;
    final called = <String>[], alerts = <String>[];
    final hub = StudioHub(
        context: () => home,
        current: () => current,
        isEnglish: () => english,
        execute: (id) async {
          called.add(id);
        },
        report: alerts.add);
    addTearDown(hub.dispose);
    await t.pumpWidget(MaterialApp(home: Builder(builder: (ctx) {
      home = ctx;
      return const Scaffold();
    })));
    final query = find.byKey(const Key('directory-search'));
    Future<Finder> search(String word, String id) async {
      await t.enterText(query, word);
      await t.pump();
      final result = find.byKey(ValueKey('cmd-$id'));
      expect(result.hitTestable(), findsOneWidget, reason: word);
      final first = find
          .byWidgetPredicate(
              (w) => w is Material && w.key.toString().contains('cmd-'))
          .first;
      expect(t.widget(first).key, ValueKey('cmd-$id'), reason: word);
      return result;
    }

    final open = hub.run('command.search');
    await t.pumpAndSettle();
    expect(query, findsOneWidget);
    for (final entry in _legacyTasks.entries) {
      for (final word in [entry.value.$1, entry.value.$2]) {
        await search(word, entry.key);
      }
    }
    for (final entry in _legacyPalette.entries) {
      await search(entry.key, entry.value);
    }
    for (final entry in _legacyControls.entries) {
      if (entry.key == 'command.search') continue;
      for (final word in entry.value) {
        await search(word, entry.key);
      }
    }
    for (final c in commandRegistry.where((c) => c.id != 'command.search')) {
      await search(c.id, c.id);
    }
    // An unavailable action opens its explanation. It cannot call the
    // dispatcher or add a recent item.
    await t.tap(await search('显微测量', 'micro'));
    await t.pumpAndSettle();
    expect(find.text(commandById('micro').disabled(current)!), findsOneWidget);
    final button =
        t.widget<FilledButton>(find.widgetWithText(FilledButton, '打开'));
    expect(button.onPressed, isNull);
    await t.tap(find.widgetWithText(TextButton, '返回'));
    await t.pumpAndSettle();
    expect(called, isEmpty);
    expect(hub.recent, isEmpty);
    // Execute the recovery suggested for an empty workspace.
    await t.tap(await search('新建样品', 'sample.new'));
    await t.pumpAndSettle();
    await open;
    expect(called, ['sample.new']);
    expect(alerts, isEmpty);
    current = ready['micro']!;
    english = true;
    final corrected = hub.directory(area: 'tools');
    await t.pumpAndSettle();
    await t.tap(await search('Microscopy', 'micro'));
    await t.pumpAndSettle();
    await corrected;
    expect(called, ['sample.new', 'micro']);
    final stale = hub.directory();
    await t.pumpAndSettle();
    final selected = await search('Microscopy', 'micro');
    current = const CommandContext(
        sample: true,
        asset: {'id': 'different', 'kind': 'gem'},
        hasPhoto: true);
    await t.tap(selected);
    await t.pumpAndSettle();
    await stale;
    expect(called, ['sample.new', 'micro']);
    expect(alerts.single, contains('source changed'));
  });

  test('v5.1.0 source, result, document and toolbar controls remain searchable',
      () {
    expect(_legacyControls.values.expand((labels) => labels), hasLength(272));
    for (final entry in _legacyControls.entries) {
      for (final word in entry.value) {
        expect(resolveCommandId(word), entry.key, reason: word);
        expect(commandById(entry.key).matches(word), isTrue, reason: word);
      }
    }
    expect(resolveCommandId('instrument_method.json'), 'result.methodJson');
    expect(resolveCommandId('复制比对依据'), 'result.evidence');
    expect(commandById('用处理谱找峰').disabled(_source), isNotNull);
    expect(commandById('用处理谱分峰拟合').disabled(_source), isNotNull);
  });

  test('method output distinguishes an attached source from embedded metadata',
      () {
    final json = commandById('result.methodJson');
    final original = commandById('result.methodOriginal');
    for (final mode in ['opaque', 'exchange', 'embedded']) {
      expect(json.disabled(_methodRecord(mode)), isNull);
      expect(
          original.disabled(_methodRecord(mode)) == null, mode != 'embedded');
    }
    expect(original.disabled(_methodRecord('embedded')), contains(json.zh));
    for (final ctx in [
      _source,
      _result('peaks'),
      _methodRecord('unknown'),
      _methodRecord('opaque', key: null)
    ]) {
      expect(json.disabled(ctx), isNotNull);
      expect(original.disabled(ctx), isNotNull);
    }
  });

  test('v5.1.0 navigation and palette resolve to the same action', () {
    expect(_legacyTasks, hasLength(35));
    expect(_legacyPalette, hasLength(59 + 3));
    for (final entry in _legacyTasks.entries) {
      final c = commandById(entry.key);
      final (zh, en) = entry.value;
      for (final label in [zh, en, '$zh · $en']) {
        expect(c.matches(label), isTrue, reason: label);
        expect(resolveCommandId(label), entry.key, reason: label);
      }
    }
    for (final entry in _legacyPalette.entries) {
      expect(resolveCommandId(entry.key), entry.value, reason: entry.key);
      expect(commandById(entry.value).matches(entry.key), isTrue,
          reason: entry.key);
    }
  });

  test('migration preserves distinct IDs, local steps and unknown preferences',
      () {
    expect(resolveCommandId('Compare'), 'stats');
    expect(resolveCommandId('compare'), 'compare');
    expect(resolveCommandId('  样品对照 '), 'stats');
    expect(resolveCommandId('Ctrl+K'), 'command.search');
    expect(resolveCommandId('CTRL+O'), 'import');
    expect(resolveCommandId('Ctrl+W'), 'doc.close');
    expect(resolveCommandId('Ctrl+S'), isNull);
    expect(resolveCommandId('Ctrl+Z'), 'spectrum.undo');
    expect(resolveCommandId('Ctrl+Y'), 'spectrum.redo');
    expect(resolveCommandId('Ctrl+Shift+Z'), 'spectrum.redo');
    expect(resolveCommandId('stats.step'), 'source');
    expect(resolveCommandId('source.step'), 'source');
    expect(resolveCommandId('图上设初峰'), 'fit');
    expect(resolveCommandId('编辑 / 填充'), 'table');
    expect(resolveCommandId('开始批处理'), 'quick.batch');
    expect(resolveCommandId('batch.start'), 'batch');
    expect(resolveCommandId('not registered'), isNull);
    expect(() => commandById('not registered'), throwsArgumentError);
    final prefs = migrateCommandIds([
      'Compare',
      'compare',
      '样品对照',
      '峰拟合（选中峰）',
      'quick.fit',
      'Raman peaks',
      'table.save',
      null,
      42,
      '',
      'future.action'
    ]);
    expect(prefs, [
      'stats',
      'compare',
      'quick.fit',
      'example.raman',
      'table.save',
      'future.action'
    ]);
    expect(migrateCommandIds(prefs), prefs);
  });

  test('search normalizes punctuation, unit spellings and editor-local words',
      () {
    for (final (id, query) in [
      ('fit', 'PEAK fitting'),
      ('preprocess', 'Raman cm-1'),
      ('quick.group', '文件夹 / 格式'),
      ('table', 'Ctrl+Shift+Z'),
      ('micro', 'ROI 标尺'),
      ('micro', '双图 联动缩放'),
      ('micro', 'Locate ROI'),
      ('sample.importPhoto', '快速看图'),
      ('workflow', '复用方法 运行前检查'),
      ('workflow', 'compare runs'),
      ('workflow', '定位失败节点'),
      ('spectrum.advancedFit', '初始峰'),
      ('result.evidence', 'rruff 峰位'),
      ('workflow', '工作流 JSON'),
      ('spectrum.export', 'SVG 选区'),
    ]) {
      expect(commandById(id).matches(query), isTrue, reason: query);
    }
    expect(commandRegistry.any((c) => c.matches('???')), isFalse);
  });

  test('a quick file never inherits an action from the background sample', () {
    const stale = CommandContext(
        sample: true,
        quick: true,
        asset: _raman,
        result: {'asset': 'a', 'operation': 'fit'});
    for (final id in [
      'quant',
      'peaks',
      'fit',
      'result.csv',
      'report',
      'sample.tasks',
      'preprocess',
      'table',
      'micro',
      'publication'
    ]) {
      expect(commandById(id).disabled(stale), isNotNull, reason: id);
    }
    for (final id in ['quick.add', 'quick.folder', 'quick.recent']) {
      expect(commandById(id).disabled(_empty), isNull);
      expect(commandById(id).disabled(_source), isNull);
    }
    for (final id in [
      'quick.sheet',
      'quick.fit',
      'quick.export.png',
      'quick.workbench',
      'quick.overlay'
    ]) {
      expect(commandById(id).disabled(_source), contains('快速'), reason: id);
    }
    expect(commandById('quick.xrd').disabled(_quickCurve), contains('CIF'));
    expect(commandById('quick.export.xlsx').disabled(_quickCurve), isNull);
    expect(commandById('quick.export.csv').disabled(_quickModel), isNotNull);
    expect(
        commandById('result.csv').disabled(const CommandContext(
            sample: true,
            asset: _raman,
            result: {'asset': 'b', 'operation': 'fit'})),
        contains('不一致'));
  });

  test(
      'multi-file tools count only explicit selections and enforce ordered pairs',
      () {
    for (final n in [0, 1, 2, 3, 20]) {
      final ctx = CommandContext(quick: true, asset: _raman, checked: n);
      for (final id in [
        'quick.overlay',
        'quick.average',
        'quick.concat',
        'quick.grid',
        'quick.map',
        'quick.cluster',
        'quick.identify_batch',
        'quick.pair_batch'
      ]) {
        expect(commandById(id).disabled(ctx) == null, n >= 2, reason: '$id/$n');
      }
      for (final id in ['quick.subtract', 'quick.subtract_k']) {
        expect(commandById(id).disabled(ctx) == null, n == 2, reason: '$id/$n');
      }
      expect(commandById('quick.replace').disabled(ctx), isNotNull);
      expect(
          commandById('quick.replace').disabled(CommandContext(
                  quick: true,
                  asset: _raman,
                  quickFirst: 'a',
                  checked: n,
                  selection: true)) ==
              null,
          n == 2);
    }
  });

  test('quick commands require visible inputs and identify the corrective step',
      () {
    final worksheet = commandById('quick.sheet');
    final batch = commandById('quick.batch');
    final xrd = commandById('quick.xrdCompare');
    final replace = commandById('quick.replace');
    final fit = commandById('quick.fitRange');
    for (final suffix in ['csv', 'TXT', 'dat', 'tsv', 'xy', 'asc', 'dpt']) {
      expect(
          worksheet.disabled(
              CommandContext(quick: true, asset: {'name': 'demo.$suffix'})),
          isNull);
    }
    for (final suffix in ['jws', 'jrs', 'xlsx', 'spc', 'cif', 'jdx']) {
      expect(
          worksheet.disabled(
              CommandContext(quick: true, asset: {'name': 'demo.$suffix'})),
          contains('CSV'));
    }
    expect(worksheet.disabled(_quickModel), contains('文本表'));
    expect(batch.disabled(_quick), contains('清除筛选'));
    expect(
        batch.disabled(const CommandContext(quick: true, checked: 1)), isNull);
    expect(batch.disabled(const CommandContext(quick: true, quickVisible: 1)),
        isNull);
    expect(xrd.disabled(_quickModel), contains('实测'));
    expect(xrd.disabled(_quickCurve), contains('CIF'));
    expect(
        replace.disabled(const CommandContext(
            quick: true,
            asset: _raman,
            checked: 2,
            quickFirst: 'b',
            selection: true)),
        contains('第一条'));
    expect(
        replace.disabled(const CommandContext(
            quick: true, asset: _raman, checked: 2, quickFirst: 'a')),
        contains('区间'));
    expect(fit.disabled(_quickCurve), contains('上下限'));
    expect(
        fit.disabled(
            const CommandContext(quick: true, asset: _raman, fitLimits: true)),
        isNull);
    for (final cmd in [worksheet, batch, xrd, replace, fit]) {
      expect(cmd.disabled(ready[cmd.id]!), isNull);
      expect(cmd.disabled(_quick, english: true)!,
          isNot(contains(RegExp(r'[\u4e00-\u9fff]'))));
    }
  });

  test('preview, application, archive and export never share a save condition',
      () {
    const preview = CommandContext(
        sample: true, asset: _raman, preview: true, pending: true);
    const draft =
        CommandContext(sample: true, asset: _raman, draft: true, pending: true);
    const changed = CommandContext(
        sample: true,
        asset: _raman,
        draft: true,
        pending: true,
        canFreeze: false);
    const archived = CommandContext(sample: true, asset: _raman, frozen: true);
    final apply = commandById('spectrum.apply'),
        archive = commandById('spectrum.archive');
    final export = commandById('spectrum.export');
    expect(apply.disabled(_source), isNotNull);
    expect(apply.disabled(preview), isNull);
    expect(archive.disabled(preview), isNotNull);
    expect(archive.disabled(draft), isNull);
    expect(archive.disabled(changed), isNotNull);
    for (final state in [preview, draft, changed]) {
      expect(export.disabled(state), contains('归档'));
    }
    expect(export.disabled(_source), isNull);
    expect(export.disabled(archived), isNull);
    expect(
        export.disabled(
            const CommandContext(sample: true, asset: _raman, selection: true)),
        isNull);
    for (final id in [
      'spectrum.range',
      'spectrum.preview',
      'spectrum.apply',
      'spectrum.archive',
      'preprocess',
      'peaks',
      'fit'
    ]) {
      expect(commandById(id).disabled(archived), isNotNull, reason: id);
    }
    expect(commandById('source').disabled(archived), isNull);
    expect(commandById('spectrum.undo').disabled(_source), isNotNull);
    expect(commandById('spectrum.redo').disabled(_source), isNotNull);
  });

  test(
      'legacy replay separates exporting a full grid from reusing saved methods',
      () {
    final recipe = commandById('spectrum.recipe'),
        export = commandById('spectrum.export');
    const unlocked = CommandContext(sample: true, asset: _raman, frozen: true);
    const locked =
        CommandContext(sample: true, asset: _raman, frozen: true, locked: true);
    const envelope = CommandContext(
        sample: true,
        asset: _raman,
        frozen: true,
        locked: true,
        exportable: false);
    expect(recipe.disabled(_source), isNull);
    expect(recipe.disabled(unlocked), isNull);
    expect(recipe.disabled(locked), contains('复用'));
    expect(recipe.disabled(ready['spectrum.archive']!), contains('归档'));
    expect(
        recipe.disabled(_result('peaks', params: {
          'reviewed_peaks': [460]
        })),
        isNotNull);
    final reviewed = _result('peaks', params: {
      'workspace': {'version': 1}, 'reviewed_peaks': [460]
    });
    for (final action in ['result.repeat','result.edit']) {
      expect(commandById(action).disabled(reviewed), recipe.disabled(reviewed));
    }
    expect(export.disabled(locked), isNull);
    expect(export.disabled(envelope), contains('抽稀'));
    expect(commandById('source').disabled(envelope), isNull);
    expect(
        commandById('spectrum.export').disabled(
            const CommandContext(sample: true, asset: _xrd, frozen: true)),
        isNull);
  });

  test('ternary plots use the table or ask for an input, never a result row', () {
    final command = commandById('quick.ternary');
    expect(resolveCommandId('三元图'), command.id);
    for (final label in ['分数坐标与占位率表','生成位点表','独立位点表']) {
      expect(resolveCommandId(label), 'sites');
    }
    expect(command.disabled(_empty), isNull);
    for (final name in ['矿物.csv','a.tsv','B.DAT','C.txt','化学测试.xlsx']) {
      final table = CommandContext(sample:true,asset:{'name':name,'kind':'table'});
      expect(command.disabled(table), name.endsWith('xlsx') ? contains('CSV') : isNull);
    }
    expect(command.disabled(const CommandContext(sample:true,
      asset:{'name':'a.csv','kind':'table'},result:{'operation':'sheet_plot'})),contains('原表'));
    const preview=CommandContext(quick:true,asset:{'kind':'table','composition':true});
    for (final id in ['quick.export.png','quick.export.svg','quick.export.pdf']) {
      expect(commandById(id).disabled(preview),isNull);
    }
  });

  test('units follow the technique and conflicting metadata is rejected', () {
    for (final (kind, axis, ok) in [
      ('raman', 'Raman shift (cm^-1)', true),
      ('raman', '位移 cm−1', true),
      ('ir', '波数 (cm⁻¹)', true),
      ('ir', '1/cm', true),
      ('uvvis', 'Wavelength (nm)', true),
      ('xrd', '2θ (°)', true),
      ('raman', 'nm', false),
      ('ir', 'Raman shift (cm-1)', false),
      ('uvvis', 'cm⁻¹', false),
      ('uvvis', 'μm', false),
      ('xrd', 'nm', false),
      ('xrd', 'd (Å)', false),
      ('raman', '未知', false),
    ]) {
      final ctx = CommandContext(sample: true, asset: {
        'kind': kind,
        'metadata': {'axis': axis}
      });
      expect(commandById('fit').disabled(ctx) == null, ok,
          reason: '$kind/$axis');
    }
    const xrd = CommandContext(sample: true, asset: _xrd);
    for (final id in [
      'peaks',
      'fit',
      'spectrum.advancedPeaks',
      'spectrum.advancedFit',
      'spectrum.range',
      'spectrum.preview',
      'spectrum.export'
    ]) {
      expect(commandById(id).disabled(xrd), isNull, reason: id);
    }
    for (final id in [
      'preprocess',
      'spectrum.smooth',
      'spectrum.normalize',
      'quant',
      'pls',
      'color'
    ]) {
      expect(commandById(id).disabled(xrd), isNotNull, reason: id);
    }
  });

  test(
      'reflection, large sources, derivative spectra and stale JWS require correction',
      () {
    for (final meta in [
      {
        'conditions': {'intensity_unit': '％R'}
      },
      {
        'channels': ['反射率', 'Reflectance']
      },
      {
        'conditions': {'intensity_unit': 'R'}
      },
    ]) {
      final ctx = CommandContext(
          sample: true, asset: {'kind': 'uvvis', 'metadata': meta});
      for (final id in ['color', 'absorption']) {
        expect(commandById(id).disabled(ctx), contains('反射率'));
      }
    }
    expect(
        commandById('color')
            .disabled(const CommandContext(sample: true, asset: {
          'kind': 'uvvis',
          'metadata': {
            'channels': ['%R', '%T']
          }
        })),
        isNull);
    const large = CommandContext(sample: true, asset: {
      'kind': 'ir',
      'metadata': {'large': true}
    });
    expect(commandById('source').disabled(large), isNull);
    expect(commandById('peaks').disabled(large), contains('派生分析曲线'));
    expect(commandById('preprocess').disabled(ready['source.reread']!),
        contains('重读'));
    expect(commandById('source.jws').disabled(ready['source.reread']!),
        contains('重读'));
    for (final id in ['fit', 'peaks']) {
      expect(
          commandById(id)
              .disabled(_result('preprocess', params: {'derivative': 1})),
          isNotNull);
      expect(
          commandById(id)
              .disabled(_result('preprocess', params: {'derivative': 0})),
          isNull);
    }
  });

  test('discard tracks range or setting edits without blocking source export',
      () {
    final discard = commandById('spectrum.discard');
    final export = commandById('spectrum.export');
    for (final sample in [
      _raman,
      const {'kind': 'xrd'}
    ]) {
      for (final ctx in [
        CommandContext(sample: true, asset: sample, selection: true),
        CommandContext(sample: true, asset: sample, undo: true),
        CommandContext(
            sample: true, asset: sample, selection: true, undo: true),
      ]) {
        expect(discard.disabled(ctx), isNull);
        expect(export.disabled(ctx), isNull);
        expect(commandById('spectrum.archive').disabled(ctx), isNotNull);
      }
      final preview = CommandContext(
          sample: true, asset: sample, selection: true, preview: true);
      expect(discard.disabled(preview), isNull);
      expect(export.disabled(preview), isNotNull);
      for (final ctx in [
        CommandContext(sample: true, asset: sample, redo: true),
        CommandContext(
            sample: true, asset: sample, frozen: true, selection: true),
        CommandContext(sample: true, asset: sample, busy: true, undo: true),
        CommandContext(quick: true, asset: sample, selection: true),
      ]) {
        expect(discard.disabled(ctx), isNotNull);
      }
    }
    expect(discard.disabled(_source), contains('选区'));
    expect(discard.disabled(_source, english: true), contains('range'));
  });

  test(
      'micrograph sources and downstream spectrum commands use their own active versions',
      () {
    expect(commandById('sample.importPhoto').disabled(_empty), isNull);
    final micro = commandById('micro');
    const gem = {'id': 'g', 'kind': 'gem'};
    expect(micro.disabled(const CommandContext(sample: true, asset: gem)),
        isNotNull);
    expect(
        micro.disabled(
            const CommandContext(sample: true, asset: gem, hasPhoto: true)),
        isNull);
    expect(
        micro.disabled(
            const CommandContext(sample: true, asset: _raman, hasPhoto: true)),
        isNotNull);
    final discard = commandById('spectrum.discard');
    expect(discard.disabled(_source), isNotNull);
    expect(
        discard.disabled(const CommandContext(
            sample: true, asset: _raman, frozen: true, draft: true)),
        isNotNull);
    for (final key in ['spectrum.continuePeaks', 'spectrum.continueFit']) {
      final action = commandById(key);
      expect(action.disabled(_source), isNotNull);
      final valid = ready[key]!.result!;
      for (final ctx in [
        CommandContext(sample: true, asset: _raman, result: valid),
        CommandContext(
            sample: true,
            asset: _raman,
            frozen: true,
            locked: true,
            result: valid),
        CommandContext(
            sample: true,
            asset: _raman,
            frozen: true,
            result: {...valid, 'asset': 'b'}),
        CommandContext(
            sample: true,
            asset: _raman,
            frozen: true,
            result: {...valid, 'operation': 'peaks'}),
        CommandContext(
            sample: true,
            asset: _raman,
            frozen: true,
            result: {...valid, 'params': {}}),
        CommandContext(sample: true, asset: _raman, frozen: true, result: {
          ...valid,
          'params': {...valid['params'], 'derivative': 1}
        }),
      ]) {
        expect(action.disabled(ctx), isNotNull);
      }
    }
  });

  test('source flags and table versions are checked before starting a dialog',
      () {
    for (final id in [
      'source.signals',
      'source.jws',
      'source.jcamp',
      'source.opus',
      'source.spc',
      'source.reread',
      'series_trend'
    ]) {
      expect(commandById(id).disabled(_source), isNotNull, reason: id);
    }
    expect(
        commandById('series_trend')
            .disabled(const CommandContext(sample: true, asset: {
          'kind': 'ir',
          'metadata': {
            'spc': {'count': 2}
          }
        })),
        isNull);
    const sheet = CommandContext(sample: true, asset: {
      'kind': 'table',
      'metadata': {
        'xlsx': {'sheet': 'A'}
      }
    });
    expect(commandById('open').disabled(sheet), contains('编辑数据表'));
    expect(commandById('table').disabled(sheet), isNull);
    expect(commandById('sheet_grid').disabled(sheet), contains('派生'));
    expect(
        commandById('beam_correction')
            .disabled(const CommandContext(sample: true, asset: {
          'kind': 'ir',
          'metadata': {
            'derivation': {'source': 'b'}
          }
        })),
        isNotNull);
    expect(
        commandById('crystal').disabled(
            const CommandContext(sample: true, asset: {'kind': 'gsas_cif'})),
        contains('结构 CIF'));
    expect(
        commandById('spectrum.advancedFit')
            .disabled(_result('preprocess', params: {'derivative': 2})),
        isNotNull);
  });

  test('records keep operation-specific gates including QC and publication',
      () {
    for (final op in [
      'instrument_method',
      'series_trend',
      'beam_correction',
      'vendor_comparison',
      'peaks',
      'fit',
      'gem'
    ]) {
      final ctx = _result(op);
      expect(commandById('publication').disabled(ctx) == null,
          canPublish(ctx.result!));
      expect(commandById('panels').disabled(ctx) == null,
          canPublish(ctx.result!, panels: true));
    }
    final invalid = _result('quantitation', data: {
      'quantitation': {
        'reconstruction': {'status': 'pass'},
        'qc_status': 'fail'
      }
    });
    expect(commandById('result.predict').disabled(invalid), contains('质控'));
    expect(commandById('result.predict').disabled(_result('pls')), isNull);
    expect(
        commandById('result.seriesTable')
            .disabled(_result('series_trend', data: {
          'series_trend': {'valid': 1}
        })),
        isNotNull);
    expect(
        commandById('result.derived')
            .disabled(_result('beam_correction', data: {
          'beam_correction': {'can_derive': false}
        })),
        isNotNull);
    expect(
        commandById('paper_table')
            .disabled(_result('peaks', data: {'rows': []})),
        isNotNull);
    expect(commandById('result.diff').disabled(_result('peaks')), isNotNull);
    expect(
        commandById('result.evidence').disabled(_result('peaks', asset: _xrd)),
        isNotNull);
    expect(commandById('micro').disabled(_result('gem')), contains('照片'));
    expect(
        commandById('result.reconstruct')
            .disabled(_result('instrument_method', data: {
          'method': {'mode': 'description'}
        })),
        isNotNull);
    expect(
        commandById('result.baselines')
            .disabled(_result('peaks', data: {'prepared_signal': true})),
        isNotNull);
    expect(commandById('result.repeat').disabled(_result('quantitation')),
        isNotNull);
  });

  test('catalog stays in sync with all IDs and help anchors', () {
    final content = commandCatalog();
    final file = File('../docs/命令目录-v5.2.3.md');
    if (const bool.fromEnvironment('UPDATE_COMMAND_CATALOG')) {
      file.writeAsStringSync(content);
    }
    expect(file.readAsStringSync().replaceAll('\r\n', '\n'), content,
        reason: 'Regenerate with --dart-define=UPDATE_COMMAND_CATALOG=true');
    final anchors = RegExp('<a id="([^"]+)"></a>')
        .allMatches(content)
        .map((m) => m[1]!)
        .toList();
    expect(anchors.toSet(), hasLength(anchors.length));
    for (final c in commandRegistry) {
      expect(anchors, contains(c.helpLink.split('#').last));
    }
    for (final link in RegExp(r'\]\(#([^)]+)\)').allMatches(content)) {
      expect(anchors, contains(link[1]));
    }

    // The hand-audited historical labels must be checked independently of
    // regenerated catalog text. A new ID also needs an actual dispatch row.
    final audit = File('../docs/命令入口验收-v5.2.3.md')
        .readAsStringSync()
        .replaceAll('\r\n', '\n');
    final rows = <String, String>{};
    final entry = RegExp(
        r'^\| \[([^\]]+)\]\(命令目录-v5\.2\.3\.md#cmd-([\w.]+)\)<br>`([\w.]+)` \| (.+) \| (.+) \|$',
        multiLine: true);
    for (final match in entry.allMatches(audit)) {
      final id = match[2]!;
      expect(rows.containsKey(id), isFalse, reason: id);
      expect(match[1], commandById(id).zh, reason: id);
      expect(match[3], id);
      expect(match[5],
          matches(RegExp(r'^(StudioHub\.run|[HMSP]\d+( · [HMSP]\d+)*)$')),
          reason: id);
      rows[id] = match[4]!;
    }
    expect(rows.keys, unorderedEquals(commandRegistry.map((c) => c.id)));
    for (final old in _legacyTasks.entries) {
      expect(rows[old.key], contains('${old.value.$1} / ${old.value.$2}'),
          reason: old.key);
    }
    for (final old in _legacyPalette.entries) {
      expect(rows[old.value], contains(old.key), reason: old.value);
    }
    for (final old in _legacyControls.entries) {
      for (final label in old.value) {
        expect(rows[old.key], contains(label), reason: old.key);
      }
    }
  });
}
