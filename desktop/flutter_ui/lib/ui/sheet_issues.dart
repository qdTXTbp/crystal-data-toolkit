import 'sheet_decimal.dart';

/// Coordinates refer to the editor, including the optional heading row.
class SheetIssue {
  const SheetIssue(this.row, this.column, this.reason);
  final int? row;
  final int column;
  final String reason;
  String get address => '${row == null ? "" : "R${row! + 1}"}C${column + 1}';
}

/// Accept explicit cell identifiers or the server's “第 n 行 Cx” diagnostics.
/// An error about an entire formula column has no inferred data row.
SheetIssue? sheetDiagnostic(String detail, int height, int width,
    {int? column}) {
  final match = RegExp(r'(?:R(\d+)\s*C(\d+)|第\s*(\d+)\s*行(?:\s*C(\d+))?)')
      .firstMatch(detail);
  final rawRow = match?[1] ?? match?[3];
  final rawCol = match?[2] ?? match?[4];
  final i = rawRow == null ? null : (int.tryParse(rawRow) ?? 0) - 1;
  final j = rawCol == null ? column : (int.tryParse(rawCol) ?? 0) - 1;
  if (j == null || j < 0 || j >= width || (i != null && (i < 0 || i >= height)))
    return null;
  return SheetIssue(i, j, detail);
}

SheetIssue? formulaIssue(Map issues, int height, int width) {
  SheetIssue? first;
  for (final item in issues.entries) {
    final issue = sheetDiagnostic(item.value.toString(), height, width,
        column: int.tryParse(item.key.toString()));
    if (issue == null) continue;
    if (first == null ||
        (issue.row ?? height) < (first.row ?? height) ||
        (issue.row == first.row && issue.column < first.column)) {
      first = issue;
    }
  }
  return first;
}

/// Optional role-based check. Saving an ordinary text column or preserving a
/// missing value does not require users to invent a number.
Future<SheetIssue?> firstNumericIssue(
    List<List<String>> rows, List<Map> columns, bool header,
    {bool Function()? cancelled}) async {
  final checked = [
    for (int j = 0; j < columns.length; j++)
      if (const {'X', 'Y', '右Y', 'Z', '误差'}.contains(columns[j]['role'])) j,
  ];
  if (checked.isEmpty) return null;
  int budget = 0;
  for (int i = header ? 1 : 0; i < rows.length; i++) {
    if (budget >= 16384) {
      await Future<void>.delayed(Duration.zero);
      if (cancelled?.call() ?? false) return null;
      budget = 0;
    }
    budget += checked.length;
    for (final j in checked) {
      final raw = rows[i][j].trim();
      if (raw.isEmpty) continue;
      final error = columns[j]['role'] == '误差';
      final strict = columns[j]['uncertainty'] != null ||
          (error && j > 0 && columns[j - 1]['uncertainty'] != null);
      final number = double.tryParse(raw);
      if (number == null ||
          !number.isFinite ||
          (strict && SheetDecimal.parse(raw) == null) ||
          (error && number < 0)) {
        return SheetIssue(i, j,
            error ? '误差应为非负有限数，缺失请留空。' : '${columns[j]['role']} 列需要有限数，缺失请留空。');
      }
    }
  }
  return null;
}
