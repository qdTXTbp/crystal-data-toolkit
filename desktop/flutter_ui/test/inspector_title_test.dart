// 页签扩到 5 个之后，"检查器 · xxx" 用的还是 3 元素数组，
// 切到「检索/分析」直接 RangeError —— release 下整页变灰，用户看到的就是"点了就废了"。
// 这条测试守住标题映射与页签数量一致。
import 'package:flutter_test/flutter_test.dart';
import 'package:crystal_ui/main.dart' show inspectorTitle;

void main() {
  test('五个页签都有检查器标题', () {
    final titles = [for (var i = 0; i < 5; i++) inspectorTitle(i)];
    expect(titles, ['光谱', '结构', '图形', '矿物检索', '分析工具']);
    expect(titles.toSet().length, 5, reason: '标题不能重复');
  });

  test('越界不抛异常（防再退回收窄数组）', () {
    expect(inspectorTitle(5), '未知');
    expect(inspectorTitle(-1), '未知');
  });
}
