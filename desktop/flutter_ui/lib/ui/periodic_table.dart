import 'package:flutter/material.dart';

import 'element_table.dart';

export 'element_table.dart' show ElementInfo, kElements, kCategoryColors;

/// 按周期分组的元素符号（兼容旧接口；含镧锕系，按周期归行）。
List<List<String>> elementsByPeriod() {
  final rows = <int, List<String>>{};
  for (final e in kElements) {
    rows.putIfAbsent(e.period, () => <String>[]).add(e.symbol);
  }
  final keys = rows.keys.toList()..sort();
  return [for (final k in keys) rows[k]!];
}

/// 元素周期表（118 种，带预置颜色）。
///
/// 数据来自 element_table.dart（由 elements.py 生成），
/// 颜色与结构渲染、SVG 出图共用同一张表，避免"两处颜色不一致"。
class PeriodicTableGrid extends StatelessWidget {
  const PeriodicTableGrid({
    super.key,
    this.selected = const <String>{},
    this.onPick,
    this.cellWidth = 30,
    this.compact = true,
  });

  final Set<String> selected;
  final void Function(ElementInfo e)? onPick;
  final double cellWidth;
  final bool compact;

  /// 18 列网格：主表 7 行 + 镧系/锕系两行。
  static const int _cols = 18;

  @override
  Widget build(BuildContext context) {
    final byRow = <String, List<ElementInfo>>{
      'main': kElements.where((e) => e.row == 'main').toList(),
      'f': kElements.where((e) => e.row == 'f').toList(),
    };
    final height = compact ? cellWidth * 0.86 : cellWidth;
    final gap = compact ? 1.5 : 3.0;

    Widget cell(ElementInfo e) {
      final sel = selected.contains(e.symbol);
      final bg = _hex(e.color);
      return GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTap: onPick == null ? null : () => onPick!(e),
        child: Tooltip(
          message: '${e.symbol} ${e.name} · ${e.category} · ${e.color}',
          waitDuration: const Duration(milliseconds: 350),
          child: Container(
            width: cellWidth,
            height: height,
            decoration: BoxDecoration(
              color: bg,
              borderRadius: BorderRadius.circular(3),
              border: Border.all(
                color: sel ? const Color(0xFF111827) : const Color(0x22000000),
                width: sel ? 1.8 : 0.6,
              ),
            ),
            alignment: Alignment.center,
            child: Text(
              e.symbol,
              style: TextStyle(
                fontSize: compact ? 9.5 : 12,
                fontWeight: sel ? FontWeight.w700 : FontWeight.w500,
                color: _fg(bg),
              ),
            ),
          ),
        ),
      );
    }

    final rows = <Widget>[];
    for (var p = 1; p <= 7; p++) {
      final row = byRow['main']!.where((e) => e.period == p).toList();
      rows.add(SizedBox(
        height: height + gap,
        child: Stack(
          children: [
            for (final e in row)
              Positioned(
                left: (e.group - 1) * (cellWidth + gap),
                top: 0,
                child: cell(e),
              ),
          ],
        ),
      ));
    }
    // 镧系 / 锕系：缩进到第 3 组之后
    final f = byRow['f']!;
    for (final pr in <int>[6, 7]) {
      final row = f.where((e) => e.period == pr).toList()
        ..sort((a, b) => (a.fx ?? 0).compareTo(b.fx ?? 0));
      if (row.isEmpty) continue;
      rows.add(SizedBox(
        height: height + gap,
        child: Stack(
          children: [
            for (var i = 0; i < row.length; i++)
              Positioned(
                left: (2 + i) * (cellWidth + gap),
                top: 0,
                child: cell(row[i]),
              ),
          ],
        ),
      ));
    }

    return SizedBox(
      width: _cols * (cellWidth + gap),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: rows),
    );
  }

  static Color _hex(String s) {
    final v = s.replaceFirst('#', '');
    final n = int.tryParse(v, radix: 16) ?? 0x999999;
    return Color(0xFF000000 | n);
  }

  static Color _fg(Color bg) {
    // 亮底用深字，暗底用白字
    final l = (0.299 * bg.r + 0.587 * bg.g + 0.114 * bg.b);
    return l > 0.62 ? const Color(0xFF111827) : Colors.white;
  }
}

/// 元素选择对话框：点一个元素返回它的符号，取消返回 null。
Future<String?> showElementPicker(BuildContext context) {
  return showDialog<String>(
    context: context,
    builder: (c) => Dialog(
      child: SizedBox(
        width: 640,
        height: 460,
        child: Column(
          children: [
            Container(
              height: 34,
              padding: const EdgeInsets.symmetric(horizontal: 10),
              alignment: Alignment.centerLeft,
              child: Row(children: const [
                Text('选择元素',
                    style:
                        TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600)),
                SizedBox(width: 8),
                Text('色块即该元素的出图配色',
                    style: TextStyle(fontSize: 10.5, color: Color(0xFF7B8794))),
              ]),
            ),
            const Divider(height: 1),
            Expanded(
              child: SingleChildScrollView(
                padding: const EdgeInsets.all(10),
                child: PeriodicTableGrid(
                  cellWidth: 30,
                  onPick: (e) => Navigator.pop(c, e.symbol),
                ),
              ),
            ),
            Align(
              alignment: Alignment.centerRight,
              child: Padding(
                padding: const EdgeInsets.all(8),
                child: TextButton(
                    onPressed: () => Navigator.pop(c), child: const Text('取消')),
              ),
            ),
          ],
        ),
      ),
    ),
  );
}
