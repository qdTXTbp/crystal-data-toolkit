# -*- coding: utf-8 -*-
import io
import elements as E

def dq(s):
    return '"' + str(s).replace('"', '\\"') + '"'

lines = []
lines.append("// 自动生成，请勿手改 —— 来源：elements.py（118 种元素与预置颜色）")
lines.append("// 重新生成：python tools_gen_element_table.py")
lines.append("")
lines.append("class ElementInfo {")
lines.append("  const ElementInfo(this.z, this.symbol, this.name, this.period,")
lines.append("      this.group, this.row, this.fx, this.category, this.color);")
lines.append("  final int z;")
lines.append("  final String symbol;")
lines.append("  final String name;")
lines.append("  final int period;")
lines.append("  final int group;")
lines.append('  final String row;      // main / f')
lines.append("  final int? fx;         // 镧锕系行内序号")
lines.append("  final String category;")
lines.append("  final String color;    // #rrggbb")
lines.append("}")
lines.append("")
lines.append("const List<ElementInfo> kElements = [")
for e in E.ELEMENTS:
    fx = "null" if e.get("fx") is None else str(e["fx"])
    lines.append('  ElementInfo(%d, %s, %s, %d, %d, %s, %s, %s, %s),'
                 % (e["z"], dq(e["symbol"]), dq(e["name"]), e["period"], e["group"],
                    dq(e["row"]), fx, dq(e["category"]), dq(e["color"])))
lines.append("];")
lines.append("")
lines.append("const Map<String, String> kCategoryColors = {")
cats = {}
for e in E.ELEMENTS:
    cats.setdefault(e["category"], e["color"])
for k, v in cats.items():
    lines.append('  %s: %s,' % (dq(k), dq(v)))
lines.append("};")
io.open("flutter_ui/lib/ui/element_table.dart", "w", encoding="utf-8", newline="").write("\n".join(lines) + "\n")
print("generated", len(E.ELEMENTS), "elements")
