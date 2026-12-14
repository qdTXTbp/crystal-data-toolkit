import 'package:flutter_test/flutter_test.dart';
import 'package:crystal_ui/ui/api_payloads.dart';

void main() {
  test('不带查询 = 只取数据包清单', () {
    final c = rruffCall('', packagesOnly: true);
    expect(c.path, '/api/rruff');
    expect(c.query.isEmpty, isTrue);
    expect(c.url, '/api/rruff');
  });

  test('检索带 q，导入带 export=1', () {
    final c = rruffCall(' quartz ', export: true);
    expect(c.query['q'], 'quartz');
    expect(c.query['export'], '1');
    expect(c.url, contains('q=quartz'));
  });

  test('空白查询不发送 q 参数', () {
    expect(rruffCall('   ').query.containsKey('q'), isFalse);
  });
}
