import 'package:flutter/material.dart';

import 'sample_browser.dart';

/// Archived independent-site results. Rotation changes the view, never these values.
class SiteDifferences extends StatelessWidget {
  const SiteDifferences({super.key, required this.rows, required this.english});

  final List rows;
  final bool english;

  @override
  Widget build(BuildContext context) {
    String tr(String zh, String en) => english ? en : zh;
    return ExpansionTile(
      tilePadding: EdgeInsets.zero,
      expandedCrossAxisAlignment: CrossAxisAlignment.stretch,
      title: Text(tr('独立位点差异 · ${rows.length} 条', 'Independent site differences · ${rows.length} rows')),
      subtitle: Text(tr(
          '按首份 CIF 的晶胞度量计算，未做对称展开。不能据此推断真实原子迁移。',
          'Distances use the first CIF cell metric without symmetry expansion. '
          'They do not establish physical atomic migration.')),
      children: [
        SelectableText(tr(
            '请核对晶轴、原点、晶体学设置和同名位点。完整明细见出版包 site-differences.csv。',
            'Check axes, origin, crystal setting and site labels. '
            'The publication package includes site-differences.csv.')),
        RecordTable(rows: rows),
      ],
    );
  }
}
