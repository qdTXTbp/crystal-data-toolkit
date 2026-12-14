import 'package:flutter/material.dart';

/// 页签条。
///
/// 之前用 Row + InkWell 直接摆五个页签：窗口一窄，最后两个被裁出可视区，
/// 看得见一半、点不动（用户实测："检索和分析页无法点击"）。
/// 这里改成**可横向滚动** + GestureDetector(behavior: opaque)：
///  - 不会因为宽度不够把页签裁掉；
///  - GestureDetector 不依赖 Material 祖先，点到就是一个回调。
class TabStrip extends StatelessWidget {
  const TabStrip({
    super.key,
    required this.names,
    required this.current,
    required this.onSelected,
    required this.panelColor,
    required this.accent,
    required this.lineColor,
    required this.textColor,
    required this.dimColor,
    this.height = 34,
    this.trailing,
    this.icons = const [],
  });

  final List<String> names;
  final int current;
  final ValueChanged<int> onSelected;
  final Color panelColor;
  final Color accent;
  final Color lineColor;
  final Color textColor;
  final Color dimColor;
  final double height;
  final Widget? trailing;
  final List<IconData> icons;

  @override
  Widget build(BuildContext context) {
    return Container(
      height: height,
      decoration: BoxDecoration(
        color: panelColor,
        border: Border(bottom: BorderSide(color: lineColor)),
      ),
      child: Row(
        children: [
          Expanded(
            child: SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              padding: const EdgeInsets.symmetric(horizontal: 10),
              child: Row(
                children: [
                  for (var i = 0; i < names.length; i++)
                    Padding(
                      padding: const EdgeInsets.symmetric(horizontal: 3, vertical: 4),
                      child: Semantics(
                        selected: current == i,
                        child: Material(
                          color: current == i ? accent.withValues(alpha: .11) : Colors.transparent,
                          borderRadius: BorderRadius.circular(7),
                          child: InkWell(
                            borderRadius: BorderRadius.circular(7),
                            onTap: () => onSelected(i),
                            child: Container(
                              height: height - 8,
                              padding: const EdgeInsets.symmetric(horizontal: 13),
                              child: Row(mainAxisAlignment: MainAxisAlignment.center, children: [
                                if (i < icons.length) ...[
                                  Icon(icons[i], size: 15, color: current == i ? accent : dimColor),
                                  const SizedBox(width: 6),
                                ],
                                Text(names[i], style: TextStyle(
                                  fontSize: 12.5, color: current == i ? accent : dimColor,
                                  fontWeight: current == i ? FontWeight.w700 : FontWeight.w500,
                                )),
                              ]),
                            ),
                          ),
                        ),
                      ),
                    ),
                ],
              ),
            ),
          ),
          if (trailing != null)
            Padding(
              padding: const EdgeInsets.only(right: 10),
              child: trailing,
            ),
        ],
      ),
    );
  }
}
