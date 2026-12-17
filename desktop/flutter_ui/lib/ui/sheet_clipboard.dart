/// Excel-style tab-separated text. Keep the raw cell strings, including
/// embedded line endings. A blank single-column row needs an explicit ""
/// so that a final blank row differs from an external trailing line break.
String encodeSheetTsv(
    List<List<String>> rows, int top, int left, int bottom, int right) {
  final out = StringBuffer();
  for (var i = top; i <= bottom; i++) {
    if (i != top) out.write('\r\n');
    for (var j = left; j <= right; j++) {
      if (j != left) out.write('\t');
      final value = rows[i][j];
      if ((value.isEmpty && left == right) ||
          value.contains('"') ||
          value.contains('\t') ||
          value.contains('\r') ||
          value.contains('\n')) {
        out
          ..write('"')
          ..write(value.replaceAll('"', '""'))
          ..write('"');
      } else {
        out.write(value);
      }
    }
  }
  return out.toString();
}

/// Validate the entire block before changing a row or adding an undo entry.
List<List<String>> decodeSheetTsv(String text,
    {required int maxRows, required int maxColumns}) {
  const tab = 9, lf = 10, cr = 13, quote = 34;
  const overflow = FormatException('超出表格范围，请先插入足够的行列。');
  const malformed = FormatException('粘贴内容的引号不完整，请检查带引号的单元格。');
  if (text.contains('\x00')) throw const FormatException('粘贴内容不能包含空字符。');
  final rows = <List<String>>[];
  var i = 0;
  do {
    if (rows.length >= maxRows) throw overflow;
    final row = <String>[];
    while (true) {
      if (row.length >= maxColumns) throw overflow;
      String value;
      if (i < text.length && text.codeUnitAt(i) == quote) {
        final start = ++i;
        while (true) {
          final end = text.indexOf('"', i);
          if (end < 0) throw malformed;
          i = end + 1;
          if (i == text.length || text.codeUnitAt(i) != quote) {
            value = text.substring(start, end).replaceAll('""', '"');
            break;
          }
          i++;
        }
      } else {
        final start = i;
        while (i < text.length) {
          final unit = text.codeUnitAt(i);
          if (unit == tab || unit == cr || unit == lf) break;
          i++;
        }
        value = text.substring(start, i);
      }
      if (value.length > 32768 && value.runes.length > 32768) {
        throw const FormatException('粘贴的单元格不能超过 32768 个字符。');
      }
      row.add(value);
      if (i == text.length) break;
      final separator = text.codeUnitAt(i++);
      if (separator == tab) continue;
      if (separator != cr && separator != lf) throw malformed;
      if (separator == cr && i < text.length && text.codeUnitAt(i) == lf) i++;
      break;
    }
    if (rows.isNotEmpty && row.length != rows.first.length) {
      throw const FormatException('粘贴区域列数不一致。');
    }
    rows.add(row);
  } while (i < text.length);
  return rows;
}
