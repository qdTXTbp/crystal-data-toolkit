/// Archive and API keys stay stable even where a visible term has changed.
String gemFieldName(String field) => switch (field) {
  '双折射实测值' => '双折射率实测值',
  '折射率与密度' => '折射率与相对密度',
  '密度测法' => '相对密度测定方法',
  _ => field,
};

// Use only for generated measurement labels. Archived fields retain their original spelling.
String peakWidthLabel(String value) => value.replaceAll('半高宽', '半高全宽');

/// Translate recognized optical signal declarations only. Do not guess a
/// physical quantity or change arbitrary units supplied by the researcher.
String signalUnitLabel(String unit, bool english) => switch (unit.trim().toLowerCase()) {
  'fraction' => english ? 'T (0–1)' : '透过率 T（0–1）',
  'percent' || '%t' => english ? '%T (0–100)' : '透过率 %T（0–100）',
  '%r' => english ? '%R' : '反射率 %R',
  'counts' => english ? 'counts' : '计数（counts）',
  'intensity' => english ? 'Intensity' : '强度',
  'absorbance' => english ? 'Absorbance' : '吸光度 A',
  _ => unit,
};


const conditionNames = {
  'point': '测点',
  'run': '测次',
  'instrument': '仪器',
  'temperature_c': '温度 (℃)',
  'intensity_unit': '强度单位',
  'laser_nm': '激光 (nm)',
  'power_mw': '功率 (mW)',
  'integration_s': '积分时间 (s)',
  'polarization': '偏振',
  'direction': '方向',
  'treatment': '处理状态',
  'path_mm': '光程 (mm)',
  'wavelength_angstrom': '波长 (Å)'
};

class SpectrumLabels {
  const SpectrumLabels(this.english);
  final bool english;
  String t(String zh, String en) => english ? en : zh;
  String get none => t('无', 'None');

  // Translate only the readout. Preserve the stored option keys and precision.
  String field(String key) => switch (key) {
    'baseline' => t('基线校正', 'Baseline'),
    'smooth' => t('平滑', 'Smoothing'),
    'window' => t('窗口（点）', 'Window (pts)'),
    'normalize' => t('归一化', 'Normalization'),
    'spikes' => t('尖峰', 'Spikes'),
    'sigma' => t('尖峰阈值（σ）', 'Spike threshold (σ)'),
    'degree' => t('多项式阶数', 'Degree'),
    'step' => t('重采样步长', 'Resampling step'),
    'derivative' => t('导数阶数', 'Derivative order'),
    'threshold' => t('相对峰高阈值（%）', 'Height threshold (%)'),
    'distance' => t('最小峰距', 'Minimum separation'),
    'max_peaks' => t('峰数上限', 'Peak limit'),
    'shape' => t('峰型', 'Profile'),
    'background' => t('拟合背景', 'Background'),
    'share_width' => t('共享半高全宽', 'Share FWHM'),
    'share_eta' => t('共享混合系数', 'Share η'),
    'initial_peaks' => t('初始峰', 'Initial peaks'),
    'anchors' => t('锚点', 'Anchors'),
    'compare' => t('对照平滑方法', 'Comparison smoothing'),
    'r2' => 'R²',
    'aic' => 'AIC',
    'bic' => 'BIC',
    'rmse' => 'RMSE',
    'dof' => t('自由度', 'Degrees of freedom'),
    'converged' => t('收敛', 'Converged'),
    _ => key
  };

  Object? value(String key, Object? value) => switch (value) {
    true => t('是','Yes'), false => t('否','No'),
    'none' => none, 'off' => t('关闭','Off'),
    'linear' => key == 'baseline' ? t('端点连线','Linear endpoints') : t('线性','Linear'),
    'asls' => 'AsLS', 'snip' => 'SNIP',
    'poly' => t('多项式','Polynomial'), 'adaptive' => t('自适应','Adaptive'),
    'anchors' => t('手动锚点','Manual anchors'), 'sg' => 'Savitzky–Golay',
    'mean' => t('移动平均','Moving average'), 'median' => t('中值','Median'),
    'haar' => t('Haar 小波','Haar wavelet'), 'mark' => t('只标记','Mark only'),
    'repair' => t('在派生版修复','Repair in derived signal'),
    'max' when key == 'normalize' => t('最大绝对值','Maximum absolute value'),
    'area' when key == 'normalize' => t('绝对强度梯形积分','Trapezoidal integral of |intensity|'),
    'l2' when key == 'normalize' => t('L₂ 范数','L₂ norm'),
    'pseudo_voigt' => t('伪 Voigt','Pseudo-Voigt'),
    'gaussian' => t('高斯峰','Gaussian'), 'lorentzian' => t('洛伦兹峰','Lorentzian'),
    'voigt' => t('Voigt 卷积','Voigt'), 'split_gaussian' => t('非对称高斯峰','Split Gaussian'),
    'const' => t('常数','Constant'), 'exponential' => t('指数 · 实验性', 'Exponential · experimental'),
    _ => value
  };

  String range(Object? limits, String unit) =>
      limits is List && limits.length == 2 ? '${limits.first} – ${limits.last} $unit' : '—';

  String summary(Map options, String unit) {
    final entries=<String>[];
    for(final e in options.entries) {
      final raw=e.value;
      if (raw == null || (raw is List && raw.isEmpty)) continue;
      final key=e.key.toString();
      final suffix=const {'distance','step'}.contains(key) ? ' $unit' : '';
      final display=raw is List ? raw.map((v)=>v is Map ? v.values.join(' / ') : v.toString()).join(' · ') : value(key, raw);
      entries.add('${field(key)}  $display$suffix');
    }
    return entries.isEmpty ? '—' : entries.join('　·　');
  }
}
