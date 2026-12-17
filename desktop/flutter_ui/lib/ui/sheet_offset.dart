/// A per-trace displacement in the source column's unit, before axis transforms.
double seriesOffset(Map column) {
  if (!column.containsKey('yOffset')) return 0;
  final value = column['yOffset'];
  if (value is! num || !value.isFinite) {
    throw const FormatException('纵向偏移必须是有限数。');
  }
  if (value != 0 && !const {'Y', '右Y'}.contains(column['role'])) {
    throw const FormatException('仅 Y 或右Y 列可设置纵向偏移。');
  }
  return value.toDouble();
}

String seriesNumber(double value) {
  final text = value.toString();
  return text.endsWith('.0') ? text.substring(0, text.length - 2) : text;
}

String offsetLegend(double offset) =>
    offset == 0 ? '' : ' [ΔY=${offset > 0 ? "+" : ""}${seriesNumber(offset)}]';

String? shiftedPointIssue(double display, double error, bool log) {
  if (!display.isFinite) return '偏移后的 Y 超出有限范围，请减小偏移。';
  final low = display - error;
  if (!low.isFinite || !(display + error).isFinite) {
    return '误差棒超出有限范围，请调整单位或偏移。';
  }
  if (log && display <= 0) return '偏移后含非正数，不能使用对数轴。';
  if (log && low <= 0) return '误差下界非正，不能使用对数轴。';
  return null;
}
