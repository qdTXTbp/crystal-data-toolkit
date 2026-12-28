part of 'workflows.dart';

const _flowEnglish = {
  'source': 'Source',
  'quality': 'Quality check',
  'preprocess': 'Preprocess',
  'absorption': 'Absorbance',
  'absorption_bands': 'Band windows',
  'colorimetry': 'Colorimetry',
  'series_trend': 'Series trend',
  'peaks': 'Peaks',
  'fit': 'Peak fit',
  'cell': 'Unit cell',
  'sites': 'Sites',
  'simulate': 'Powder pattern',
  'gem': 'Observation',
  'sheet_table': 'Derived table',
  'sheet_grid': 'Grid plot',
  'sheet_plot': 'Sheet plot',
  'paper_table': 'Paper table',
  'layout': 'Layout',
  'statistics': 'Statistics',
  'report': 'Report',
  'export': 'Export',
};
const _outputNames = {
  'statistics': '多样品统计',
  'layout': '出版排版',
  'report': '报告',
  'export': '导出'
};
String _nodeTitle(Object? op, bool en) =>
    workflowNodeLabel('${op ?? '—'}', en
        ? {..._flowEnglish, ...researchLabelsEn}
        : {..._names, ..._outputNames, ...researchLabels});
const _englishFields = {
  'unit': 'Input unit',
  'auto': 'Automatic',
  'mode': 'Mode',
  'digits': 'Significant digits',
  'palette': 'Palette',
  'levels': 'Levels',
  'azimuth': 'Azimuth',
  'elevation': 'Elevation',
  'xReverse': 'Reverse X',
  'yReverse': 'Reverse Y',
  'spikes': 'Spike handling',
  'smooth': 'Smoothing',
  'window': 'Window (odd points)',
  'normalize': 'Normalization',
  'baseline': 'Baseline',
  'threshold': 'Threshold (%)',
  'distance': 'Minimum spacing (axis unit)',
  'lo': 'Lower limit',
  'hi': 'Upper limit',
  'max_peaks': 'Maximum peaks',
  'shape': 'Profile',
  'sigma': 'Spike threshold σ',
  'compare': 'Compare smoothing',
  'degree': 'Polynomial degree',
  'step': 'Resampling step (0 keeps input)',
  'derivative': 'Derivative order (0, 1, 2)',
  'background': 'Fit background',
  'share_width': 'Share FWHM',
  'share_eta': 'Share pseudo-Voigt fraction',
  'initial_peaks': 'Initial peaks',
  'wavelength': 'Wavelength (Å)',
  'fwhm': 'FWHM (°)',
  'windows': 'Windows',
  'polarity': 'Polarity',
};
String _fieldTitle(Object? code, bool en) =>
    (en ? _englishFields[code] : _labels[code]) ?? '$code';
String _choiceTitle(Object? value, bool en) => en
    ? switch (value) {
        'sg' => 'Savitzky–Golay',
        'asls' => 'AsLS',
        'snip' => 'SNIP',
        'max' => 'Maximum',
        'l2' => 'L2',
        'pseudo_voigt' => 'Pseudo-Voigt',
        'split_gaussian' => 'Split Gaussian',
        'const' => 'Constant',
        'percent' => 'Transmittance (%)',
        'fraction' => 'Transmittance (0–1)',
        'absorbance' => 'Absorbance',
        'exponential' => 'Exponential (experimental)',
        'poly' => 'Polynomial',
        'plusminus' => '±',
        _ => '$value'.replaceAll('_', ' '),
      }
    : _translations[value] ?? '$value';

String _valueSummary(Object? value, bool en) {
  if (value is bool) return en ? (value ? 'Yes' : 'No') : (value ? '是' : '否');
  if (value is List || value is Map) return jsonEncode(value);
  return _choiceTitle(value, en);
}

String _requirements(String op, Map options, bool en, {String? parent}) {
  String t(String zh, String english) => en ? english : zh;
  return switch (op) {
    'source' => t('核对样品、原件摘要及通道。原件只读。',
        'Verify the sample, source digest and channel. Sources are read only.'),
    'quality' => t('核对原件、单位和数据质量。出现警告会暂停，复核后才继续。',
        'Verify the source, units and data quality. Warnings pause the run for review.'),
    'preprocess' => t('整段输入。平滑窗口须为奇数。导数谱只供观察，不能继续寻峰或拟合。',
        'Full input. Smoothing needs an odd window. Derivatives cannot feed peaks or fits.'),
    'peaks' => parent == 'preprocess'
        ? t('使用上游非导数处理谱，不能再次扣底。',
            'Use the upstream non-derivative signal without a second baseline.')
        : t('整段原谱。核对阈值、最小峰距和背景。',
            'Full source spectrum. Check threshold, minimum spacing and baseline.'),
    'fit' => parent == 'peaks'
        ? t('须逐样品复核上游峰表并选择初值。',
            'Review the upstream peak table and choose seeds separately for each sample.')
        : t('闭区间 10–5000 点。确认峰型、背景、边界与初始峰。',
            'Use a closed interval of 10–5,000 points. Check profiles, background, bounds and seeds.'),
    'absorption' => t('明确输入为吸光度、透过率比例或百分数。',
        'Declare absorbance, transmittance fraction or percent.'),
    'absorption_bands' => t('连接吸光度换算，窗口不得超出原谱。',
        'Connect absorbance conversion. Keep windows inside the source range.'),
    'colorimetry' => t('逐样品复核透射单位、参比、光程与发光条件。',
        'Review transmission unit, reference, path and emission per sample.'),
    'series_trend' => t('按原始帧序核对范围、趋势横轴与窗口，逐样品确认。',
        'Check frame order, trend axis and windows. Confirm per sample.'),
    'cell' || 'sites' || 'simulate' => t('须为可解析的晶体结构。核对晶胞、占位与模拟条件。',
        'Check a readable structure, unit cell, occupancies and simulation settings.'),
    'gem' => t('复核观察档案及实测条件，不能据此自动鉴定。',
        'Check observations and measurement conditions. No automatic identification.'),
    'sheet_table' ||
    'sheet_plot' ||
    'sheet_grid' =>
      t('使用当前已保存的列角色、公式与单位。', 'Use saved column roles, formulae and units.'),
    'paper_table' =>
      t('只从已归档的派生表取数。', 'Read from the archived derived table only.'),
    'statistics' => t('使用多样品工作流，检查组别及单位。',
        'Use multi-sample mode and verify groups and units.'),
    'layout' || 'report' || 'export' => t('基于已完成版本。预览后另选位置导出。',
        'Use completed versions. Preview, then choose an export destination.'),
    _ => t('检查输入和节点参数。', 'Verify input and node settings.'),
  };
}

String _outputLabel(String op, bool en) {
  String t(String zh, String english) => en ? english : zh;
  return switch (op) {
    'source' => t('原始数据', 'Raw input'),
    'quality' => t('质检摘要及警告', 'Quality summary and warnings'),
    'preprocess' => t('预处理曲线及参数', 'Processed curve and settings'),
    'peaks' => t('峰表及归一化依据', 'Peak table and normalization'),
    'fit' => t('拟合参数、残差与诊断', 'Fit parameters, residuals and diagnostics'),
    'absorption' => t('吸光度谱', 'Absorbance spectrum'),
    'absorption_bands' => t('吸收带与窗口表', 'Band and window table'),
    'colorimetry' => t('色度及计算条件', 'Color coordinates and conditions'),
    'series_trend' => t('逐帧趋势表', 'Per-frame trend table'),
    'simulate' => t('模拟衍射曲线', 'Simulated diffraction pattern'),
    'layout' => t('排版预览', 'Layout preview'),
    'report' => t('报告预览', 'Report preview'),
    'export' => t('用户选择位置的外部文件', 'Files in a chosen destination'),
    _ => _nodeTitle(op, en),
  };
}
