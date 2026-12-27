import 'dart:convert';
import 'dart:math' as math;
import 'sheet_decimal.dart';
import 'sheet_range.dart';

enum SheetType {
  decimal('转为数值', '将科学计数展开为十进制，例如 1.230e-2 → 0.01230。'),
  integer('整数', '只接受没有小数余量的数。例如 12.00 → 12，12.3 将阻止整次转换。'),
  scientific('科学计数', '保留原始十进制数字，例如 0.01230 → 1.230e-2。'),
  date('日期', '年在前，支持 -、/ 或 . 分隔。例如 2024/2/9 → 2024-02-09。拒绝时间、二位年份和序列号。'),
  flag('布尔转 0/1', '是、真、yes、true、1 转为 1，否、假、no、false、0 转为 0。'),
  identifier('编号文本', '只接受纯数字编号，添加可见前缀并保留前导零。例如 0008 → S-0008。');

  const SheetType(this.label, this.hint);
  final String label, hint;
  bool get number => this == decimal || this == integer || this == scientific;
}

final _leadingZero = RegExp(r'^[+-]?0[0-9]');
final _date = RegExp(r'^([0-9]{4})([./-])([0-9]{1,2})\2([0-9]{1,2})$');
final _identifier = RegExp(r'^[0-9]{1,128}$');
final _prefix = RegExp(r'^[A-Za-z一-龥][A-Za-z一-龥0-9_-]{0,23}$');

String _convert(String raw, SheetType target, String prefix, bool removeZeros) {
  if (target == SheetType.date) {
    final m = _date.firstMatch(raw);
    if (m != null) {
      final year = int.parse(m[1]!),
          month = int.parse(m[3]!),
          day = int.parse(m[4]!);
      final d = DateTime.utc(year, month, day);
      if (year > 0 && d.year == year && d.month == month && d.day == day) {
        return '${m[1]}-${m[3]!.padLeft(2, "0")}-${m[4]!.padLeft(2, "0")}';
      }
    }
    throw const FormatException('日期无效。请按年、月、日的顺序输入，年份须为四位数，例如 2024-02-09。');
  }
  if (target == SheetType.flag) {
    return switch (raw.toLowerCase()) {
      '1' || 'true' || 'yes' || '真' || '是' => '1',
      '0' || 'false' || 'no' || '假' || '否' => '0',
      _ => throw const FormatException('无法识别为布尔值。')
    };
  }
  if (target == SheetType.identifier) {
    if (!_identifier.hasMatch(raw))
      throw const FormatException('编号须为 1–128 位纯数字。');
    return '$prefix$raw';
  }
  if (!removeZeros && _leadingZero.hasMatch(raw)) {
    throw const FormatException('检测到前导零。样品编号请用「编号文本」，数值请确认允许去除前导零。');
  }
  final d = SheetDecimal.parse(raw);
  if (d == null) throw const FormatException('需要有限十进制数，最多 128 个字符，不能上溢或下溢。');
  // No conversion through binary floating point. The decimal parser only
  // checks double range for compatibility with the numerical engine.
  final sign = raw.startsWith('-') ? '-' : '';
  final s = d.digits;
  if (target == SheetType.scientific) {
    final mantissa = s.length == 1 ? s : '${s[0]}.${s.substring(1)}';
    return '$sign${mantissa}e${d.order >= 0 ? "+" : ""}${d.order}';
  }
  if (target == SheetType.integer) {
    if (s == '0') return '${sign}0';
    if (d.exponent < 0 &&
        (d.order < 0 || s.substring(d.order + 1).contains(RegExp('[1-9]')))) {
      throw const FormatException('含小数，禁止自动截断或四舍五入。');
    }
    return '$sign${d.at(0)}';
  }
  if (d.exponent >= 0) return '$sign${d.at(0)}';
  final digits = s.padLeft(1 - d.exponent, '0');
  final point = digits.length + d.exponent;
  return '$sign${digits.substring(0, point)}.${digits.substring(point)}';
}

class SheetConversionPlan {
  SheetConversionPlan(this.rows);
  final List<List<String>> rows;
  int changed = 0, skipped = 0;
  final samples = <String>[];
}

// Build a private copy-on-write plan. Never mutate the source during validation.
// Large selections yield between chunks so the dialog can still be cancelled.
Future<SheetConversionPlan?> planSheetConversion(
    {required List<List<String>> rows,
    required List<Map> columns,
    required SheetRange selection,
    required bool header,
    required SheetType target,
    bool full = false,
    bool removeZeros = false,
    String prefix = 'S-',
    bool Function()? cancelled}) async {
  final (r, c, r2, c2) = selection;
  final left = math.min(c, c2), right = math.max(c, c2);
  final start = math.max(header ? 1 : 0, full ? 0 : math.min(r, r2));
  final end = full ? rows.length - 1 : math.max(r, r2);
  if (start > end) throw const FormatException('选区只有表头，请选择数据行或整列。');
  if (target == SheetType.identifier && !_prefix.hasMatch(prefix)) {
    throw const FormatException('前缀以汉字或英文字母开头，只能含汉字、英文字母、数字、下划线和短横线，最多 24 字。');
  }
  for (int j = left; j <= right; j++) {
    final col = columns[j];
    if (col['live'] == true) throw FormatException('C${j + 1} 为联动公式列，请先固定为数值。');
    if (target.number) continue;
    if (!const {'普通', '标签', '备注', '分组'}.contains(col['role']) ||
        (col['unit'] ?? '').trim().isNotEmpty) {
      throw FormatException('C${j + 1} 已有绘图角色或单位，请先核对并解除绑定。');
    }

    final ref = RegExp('\\bC${j + 1}\\b');
    final formula = columns
        .indexWhere((v) => v['live'] == true && ref.hasMatch(v['formula']));
    if (formula >= 0)
      throw FormatException('公式列 C${formula + 1} 引用 C${j + 1}，请先修改公式或固定为数值。');
  }
  final plan = SheetConversionPlan(List.of(rows));
  int budget = 3, work = 0;
  for (int i = 0; i < rows.length; i++) {
    final source = rows[i];
    if (i >= start && i <= end) {
      for (int j = left; j <= right; j++) {
        final before = source[j], raw = before.trim();
        if (raw.isEmpty ||
            const {'NA', 'N/A', '—'}.contains(raw.toUpperCase())) {
          plan.skipped++;
          continue;
        }
        try {
          final after = _convert(raw, target, prefix, removeZeros);
          if (target.number && after.length > 128) {
            throw const FormatException('展开后超过 128 字符，请改用科学计数。');
          }
          if (columns[j]['role'] == '误差' && double.parse(after) < 0) {
            throw const FormatException('误差不得小于零。');
          }
          if (after == before) continue;
          if (identical(source, plan.rows[i])) plan.rows[i] = List.of(source);
          plan.rows[i][j] = after;
          plan.changed++;
          if (plan.samples.length < 4)
            plan.samples.add('R${i + 1}C${j + 1}   「$before」 → 「$after」');
        } on FormatException catch (e) {
          throw FormatException('R${i + 1}C${j + 1}　${e.message}');
        }
      }
    }
    // Same framing as csv.QUOTE_ALL, CRLF and UTF-8 BOM in tables.py.
    budget += source.length * 3 + 1;
    for (final text in plan.rows[i]) {
      budget += utf8.encode(text).length + '"'.allMatches(text).length;
    }
    if (budget > 32 * 1024 * 1024)
      throw const FormatException('转换后超过表格 32 MiB 限制。');
    work += source.length;
    if (work >= 16384) {
      work = 0;
      await Future<void>.delayed(Duration.zero);
      if (cancelled?.call() == true) return null;
    }
  }
  return plan;
}
