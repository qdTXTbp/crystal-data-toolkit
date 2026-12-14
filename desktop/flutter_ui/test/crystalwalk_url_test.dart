import 'package:flutter_test/flutter_test.dart';
import 'package:crystal_ui/ui/crystalwalk_view.dart';

void main() {
  test('CrystalWalk 入口指向 assets/crystalwalk/index.html', () {
    final u = CrystalWalkView.entryUrl(r'C:\app');
    expect(u, startsWith('file:///'));
    expect(u, contains('assets/crystalwalk/index.html'));
    // Windows 路径要变成正斜杠，否则 WebView2 打不开
    expect(u.contains(r'\'), isFalse);
  });

  test('盘符与空格都能被正确编码', () {
    final u = CrystalWalkView.entryUrl(r'D:\my apps\工具');
    expect(u, contains('my%20apps'));
  });
}
