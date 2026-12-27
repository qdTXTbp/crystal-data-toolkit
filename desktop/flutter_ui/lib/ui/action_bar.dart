import 'package:flutter/material.dart';
import 'command_icons.dart';

/// Legacy quick-tool definitions carry a label and callback, without a command
/// ID. This lookup only supplies artwork. The original callback owns dispatch.
IconData? quickActionIcon(String label) => switch (label) {
      '对选区拟合' || '拟合选区' => commandIcon('quick.fitRange'),
      '分峰拟合' => commandIcon('quick.fit'),
      '峰位表' => commandIcon('quick.peaks'),
      '聚类分析' || '聚类 + 主成分' => commandIcon('quick.cluster'),
      '二维热图' || '二维成像热图' => commandIcon('quick.map'),
      '多谱叠加' || '多数据图叠加' => commandIcon('quick.overlay'),
      '拼版 A/B/C' => commandIcon('quick.grid'),
      '未知样谱库检索' || '定性鉴定' => commandIcon('quick.identify'),
      '批量谱库检索' || '批量鉴定' => commandIcon('quick.identify_batch'),
      '配对比较' => commandIcon('quick.pair'),
      '批量配对' => commandIcon('quick.pair_batch'),
      '标定曲线预览' || '定量标定' => commandIcon('quick.quant'),
      '峰位检索' => commandIcon('quick.peakSearch'),
      '平均' => commandIcon('quick.average'),
      '相减 A−B' => commandIcon('quick.subtract'),
      '交互相减' => commandIcon('quick.subtract_k'),
      '拼接' => commandIcon('quick.concat'),
      '相似度' => commandIcon('quick.similarity'),
      '谱段替换' => commandIcon('quick.replace'),
      '批处理' || '开始批处理' => commandIcon('quick.batch'),
      '取消批处理' || '取消' => Icons.stop_circle_outlined,
      '查看批次记录' || '查看记录' => Icons.list_alt_outlined,
      '全谱' => Icons.zoom_out_map,
      '返回光谱' => Icons.keyboard_return,
      '应用' => Icons.done_all,
      '选择…' => Icons.file_open_outlined,
      '全选光谱' || '全选筛选结果' => Icons.select_all,
      '清空勾选' => Icons.clear_all,
      _ when label.startsWith('已选 ') => Icons.format_list_numbered,

      '矿物检索' || '查矿物库' => commandIcon('quick.mineral'),
      'RRUFF 检索' => commandIcon('rruff'),
      '导入到参考谱库' => Icons.playlist_add_outlined,
      'ROD 检索' => commandIcon('rod'),
      '按编号下载 ROD 谱' => Icons.downloading_outlined,
      _ when label.startsWith('下载 ') => Icons.downloading_outlined,
      '数据包清单' => Icons.inventory_outlined,
      '重建索引' => Icons.sync,
      '下载数据包' => Icons.download_for_offline_outlined,
      '删除数据包' => Icons.delete_sweep_outlined,
      '最近打开' => commandIcon('quick.recent'),
      '数据文件夹' => commandIcon('data.folder'),
      '报告文件夹' => Icons.folder_special,
      '说明书' => commandIcon('manual'),
      '清空列表' => Icons.playlist_remove,

      '导入 CIF…' => commandIcon('cif'),
      '显示晶胞' || '隐藏晶胞' => commandIcon('crystal_view'),
      '显示晶轴' || '隐藏晶轴' => Icons.control_camera,
      '复位视角' => Icons.center_focus_strong,
      '球棍' => scienceAtomicStyle,
      '空间填充' => Icons.bubble_chart,
      '线框' => Icons.grid_3x3_outlined,
      '多面体' => Icons.hexagon_outlined,
      '应用元素' => Icons.change_circle_outlined,
      '删除' => Icons.delete_forever_outlined,
      '移动' => Icons.open_with,
      '加原子' => Icons.add_circle_outline,
      '重建键' => Icons.link,
      '超胞' => scienceSupercell,
      '重置编辑' => Icons.restart_alt,
      '重建结构索引' => Icons.manage_history,
      '撤销' => Icons.undo,
      '重做' => Icons.redo,
      'CrystalWalk 三维' => Icons.threed_rotation,
      '看三维' => commandIcon('structure'),
      'XRD 模拟' => commandIcon('quick.xrd'),
      '比对实测谱' => commandIcon('quick.xrdCompare'),
      '打开工作台…' => commandIcon('quick.workbench'),
      '画分子…' => commandIcon('quick.molecule'),
      '生成 SMILES' => Icons.data_object,
      '生成 2D' => Icons.schema_outlined,
      '生成 3D' => Icons.view_in_ar,
      '交互 3D' => Icons.rotate_90_degrees_ccw_outlined,
      '关闭' => Icons.close,

      '载入当前文件前 80 行' => commandIcon('quick.sheet'),
      '长→宽' => Icons.view_column_outlined,
      '宽→长' => Icons.view_agenda_outlined,
      '多级表头' => Icons.table_view_outlined,
      '导出 LaTeX' => Icons.functions,
      '导出 Markdown' => Icons.text_snippet_outlined,
      '导出 HTML' => Icons.html,
      '保存 PNG' => Icons.image_outlined,
      '保存 SVG' => Icons.polyline_outlined,
      'PNG' => commandIcon('quick.export.png'),
      'SVG' => commandIcon('quick.export.svg'),
      'PDF' => commandIcon('quick.export.pdf'),
      'CSV' => commandIcon('quick.export.csv'),
      'XLSX' => commandIcon('quick.export.xlsx'),
      '峰表' || '峰表 CSV' => commandIcon('quick.export.peaks'),
      '导出 CIF' => commandIcon('quick.export.cif'),
      '导出 3D HTML' => commandIcon('quick.export.html'),
      '导出出版图' => commandIcon('quick.figure'),
      '多面板图' => commandIcon('quick.panels'),
      '旋转图' => commandIcon('quick.animation'),
      '导出报告' || 'HTML 报告' => commandIcon('quick.report'),
      '图注清单' => Icons.subtitles_outlined,
      'BibTeX' => Icons.format_quote_outlined,
      _ => null,
    };

/// 一个按钮的定义：标题 + 点击动作。
class ActionDef {
  const ActionDef(this.label, this.onTap, {this.enabled = true, this.icon});
  final IconData? icon;
  final String label;
  final VoidCallback onTap;
  final bool enabled;
}

/// 由数据表生成的按钮条（分析页 / 结构编辑 / 导出都用它）。
///
/// 抽出来的理由：**按钮的渲染与"点了发什么请求"必须能被同一条测试覆盖**。
/// 之前按钮是手写的，测试只能断言"动作表里有什么"，断言不了"界面上真的有这个按钮、
/// 点下去真的调了那个动作"。现在界面只负责把 ActionDef 画出来。
class ActionBar extends StatelessWidget {
  const ActionBar({super.key, required this.items, this.spacing = 6});

  final List<ActionDef> items;
  final double spacing;

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    final disabled = colors.onSurface.withValues(alpha: .45);
    return Wrap(
      spacing: spacing,
      runSpacing: spacing,
      children: [
        for (final a in items)
          GestureDetector(
            behavior: HitTestBehavior.opaque,
            onTap: a.enabled ? a.onTap : null,
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
              decoration: BoxDecoration(
                color: a.enabled ? colors.surfaceContainer : colors.surfaceContainerHigh,
                border: Border.all(color: colors.outlineVariant),
                borderRadius: BorderRadius.circular(8),
              ),
              child: Row(mainAxisSize: MainAxisSize.min, children: [
                if ((a.icon ?? quickActionIcon(a.label)) case final icon?) ...[
                  Icon(icon,
                      size: 15, color: a.enabled ? colors.primary : disabled),
                  const SizedBox(width: 4),
                ],
                Flexible(
                  child: Text(a.label,
                      style: TextStyle(
                          fontSize: 12,
                          color: a.enabled ? colors.primary : disabled)),
                ),
              ]),
            ),
          ),
      ],
    );
  }
}
