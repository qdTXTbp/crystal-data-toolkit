/// The fixed end comes first, even when selecting up or to the left.
typedef SheetRange = (int, int, int, int);

SheetRange? parseSheetRange(String input, int rows, int columns) {
  final parts = input.split(':');
  if (parts.length > 2) return null;
  (int, int)? cell(String raw) {
    final s = raw.trim().toUpperCase();
    final rc = RegExp(r'^R([1-9][0-9]{0,5})C([1-9][0-9]{0,2})$').firstMatch(s);
    final a1 = RegExp(r'^([A-Z]{1,2})([1-9][0-9]{0,5})$').firstMatch(s);
    int row, col;
    if (rc != null) {
      row = int.parse(rc[1]!);
      col = int.parse(rc[2]!);
    } else if (a1 != null) {
      row = int.parse(a1[2]!);
      col = a1[1]!.codeUnits.fold<int>(0, (acc, k) => acc * 26 + k - 64);
    } else {
      return null;
    }
    return row <= rows && col <= columns ? (row - 1, col - 1) : null;
  }

  final a = cell(parts.first), b = cell(parts.last);
  return a == null || b == null ? null : (a.$1, a.$2, b.$1, b.$2);
}

class SheetLocation {
  const SheetLocation(this.selection, this.firstRow, this.firstCol, this.chart);
  final SheetRange selection;
  final int firstRow, firstCol;
  final bool chart;

  Map<String, dynamic> encode(
          String hash, String revision, int rows, int cols) =>
      {
        'sha256': hash,
        'revision': revision,
        'rows': rows,
        'cols': cols,
        'r': selection.$1,
        'c': selection.$2,
        'endR': selection.$3,
        'endC': selection.$4,
        'firstRow': firstRow,
        'firstCol': firstCol,
        'chart': chart,
      };

  static SheetLocation? read(
      Map? value, String hash, String revision, int rows, int cols) {
    if (value == null ||
        value['sha256'] != hash ||
        value['revision'] != revision ||
        value['rows'] != rows ||
        value['cols'] != cols ||
        value['chart'] is! bool) return null;
    bool inBounds(dynamic v, int limit) => v is int && v >= 0 && v < limit;
    if (!['r', 'endR', 'firstRow'].every((k) => inBounds(value[k], rows)) ||
        !['c', 'endC', 'firstCol'].every((k) => inBounds(value[k], cols)))
      return null;
    return SheetLocation((
      value['r'] as int,
      value['c'] as int,
      value['endR'] as int,
      value['endC'] as int
    ), value['firstRow'], value['firstCol'], value['chart']);
  }
}
