// 选区 → 分峰参数的映射，以及"对选区拟合"必须带 lo/hi。
// 用户框完区间点拟合，请求里没有区间就等于框了白框。
import 'package:flutter_test/flutter_test.dart';
import 'package:crystal_ui/ui/api_payloads.dart';

void main() {
  test('选区区间按起点小于终点整理', () {
    expect(orderedRange(520.5, 400.2), [400.2, 520.5]);
    expect(orderedRange(400.2, 520.5), [400.2, 520.5]);
  });

  test('对选区拟合的请求带 lo 与 hi', () {
    final r = orderedRange(800.0, 200.0);
    final c = fitCall(lo: r[0], hi: r[1], n: 4);
    expect(c.query['lo'], '200.0');
    expect(c.query['hi'], '800.0');
    expect(c.url, contains('lo=200.0'));
    expect(c.url, contains('hi=800.0'));
  });
}
