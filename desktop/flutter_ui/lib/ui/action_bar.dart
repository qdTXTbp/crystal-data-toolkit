import 'package:flutter/material.dart';

/// 一个按钮的定义：标题 + 点击动作。
class ActionDef {
  const ActionDef(this.label, this.onTap, {this.enabled = true});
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
                color: a.enabled ? const Color(0xFFF7F9FC) : const Color(0xFFEDF0F4),
                border: Border.all(color: const Color(0xFFD3DAE4)),
                borderRadius: BorderRadius.circular(4),
              ),
              child: Text(
                a.label,
                style: TextStyle(
                  fontSize: 11,
                  color: a.enabled
                      ? const Color(0xFF17212E)
                      : const Color(0xFF9AA6B4),
                ),
              ),
            ),
          ),
      ],
    );
  }
}
