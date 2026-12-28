import 'research_labels.dart';

/// Advise only when *all* selected files agree. A file name alone is never
/// grounds to choose a physical unit or override a decision by the reader.
class ImportAdvice {
  final Set<String> allowed;
  final String? kind;
  final List<String> charts;
  final String reason;
  final bool header;

  ImportAdvice(this.allowed, this.kind, this.charts, this.reason, this.header);

  factory ImportAdvice.combine(Set<String> extensions, List<Map> results) {
    var allowed = {...extensions};
    final declared = <String?>{};
    final reasons = <String>{};
    for (final row in results) {
      final options = row['options'];
      if (options is List) {
        allowed = allowed.intersection(options.whereType<String>().toSet());
      }
      declared.add(row['kind'] as String?);
      reasons.add(row['reason'] as String? ?? 'unknown');
    }
    final strong = declared.whereType<String>().toSet();
    if (strong.length > 1 || !allowed.containsAll(strong)) {
      return ImportAdvice({}, null, [], 'mixed', false);
    }
    final chosen = declared.length == 1 ? declared.single : null;
    final single = results.length == 1 ? results.first : null;
    final charts = (single?['charts'] as List? ?? [])
        .whereType<String>()
        .where(researchLabels.containsKey)
        .toSet()
        .toList();
    final reason = reasons.length == 1
        ? single == null && reasons.first == 'scientific_table' ? 'tables' : reasons.first
        : chosen != null
            ? 'consistent'
            : 'check_all';
    return ImportAdvice(
        allowed, chosen, charts, reason, single?['header'] == true);
  }

  String explanation(bool english) {
    String t(String zh, String en) => english ? en : zh;
    return switch (reason) {
      'raman' => t('表头注明拉曼位移和 cm⁻¹。', 'Raman shift and cm⁻¹ are specified.'),
      'infrared' =>
        t('表头注明红外波数和 cm⁻¹。', 'IR wavenumber and cm⁻¹ are specified.'),
      'angle' => t('识别到 2θ 衍射角，请核对单位为度。', '2θ detected. Confirm degrees.'),
      'optics' => t('光学常数表 · 波长单位为 μm，请在表中选择 n 或 k 作图。','Optical constants · Wavelength in μm. Plot n or k from the table.'),
      'optical' =>
        t('波长为 nm，信号为吸光度、透过率或反射率。', 'Wavelength in nm with an optical signal.'),
      'tables' => t('已识别多张科研表格。请逐份核对表头，导入后再选择图表。', 'Check each header and choose figures after importing these tables.'),
      'scientific_table' => t('按列名匹配到科研图表，可改选或仅导入。',
          'The column names match a research figure. Review or import only.'),
      'base' => t('识别到底图坐标，导入后可在采样位置图中选用。','Base map coordinates detected. Use this table in Sampling map.'),
      'table' => t('识别到样品编号列。', 'Sample identifier column detected.'),
      'sheets' => t('下一步选择工作表。', 'Select worksheets in the next step.'),
      'crystal' => t('CIF 含可读取的晶胞和原子位点。',
          'The CIF contains a readable cell and atom sites.'),
      'refinement' =>
        t('识别到 GSAS-II 精修交换数据。', 'GSAS-II refinement exchange detected.'),
      'dual_cif' => t('该 CIF 同时包含结构与精修信息，请选择用途。',
          'This CIF contains structure and refinement data. Choose a purpose.'),
      'gsas' => t('已核对 GSAS 单 BANK 定步长计数。',
          'Single-bank GSAS constant-step counts verified.'),
      'instrument' => t('根据仪器记录推荐，请再核对信号类型和单位。',
          'Based on instrument metadata. Confirm signal and units.'),
      'image' => t('照片需单独核对标尺。', 'Calibrate the photograph separately.'),
      'consistent' => t('各文件识别结果一致。', 'All files agree.'),
      'inverse_cm' => t('cm⁻¹ 可表示拉曼位移或红外波数，请确认测量技术。',
          'cm⁻¹ can mean Raman shift or IR wavenumber. Confirm the technique.'),
      'wavelength' => t('只有 nm 不能区分吸收谱和发射谱。发射光谱请选择数据表。',
          'nm alone does not identify the signal. Choose Worksheet for emission.'),
      'blocks' => t('存在不同谱块或单位解释，请选择测量技术。',
          'Select the technique for these blocks and units.'),
      'conflict' =>
        t('表头和单位冲突，请先核对原件。', 'Header and units disagree. Review the source.'),
      'no_header' => t('首行像数值，未指定测量技术与单位。',
          'First row appears numeric. Confirm technique and units.'),
      'unit' => t('单位缺失或不适用。请先核实单位，系统不会自动换算。',
          'Missing or unsupported unit. Check it before import. No automatic conversion.'),
      'irregular' => t('请核对列数、空值和坐标顺序。',
          'Check column counts, missing values and coordinate order.'),
      'check_all' => t('部分文件缺少标识，请确认都采用同一技术与单位。',
          'Some files lack metadata. Confirm a common technique and units.'),
      _ => t('未能确定测量技术，请手选类型和实际单位。', 'Confirm the technique and actual units.'),
    };
  }
}
