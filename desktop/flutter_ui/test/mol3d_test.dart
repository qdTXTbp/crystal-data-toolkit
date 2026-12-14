// 前端 3D 投影：拖动只改相机，不再请后端重画。
// 这些断言保证"看得懂"：居中、缩放、俯仰限位、深度排序、点选。
import 'package:flutter_test/flutter_test.dart';
import 'package:crystal_ui/ui/mol3d.dart';

StructGeometry cube() {
  // 一个沿三轴各 ±1 的立方体，8 个原子
  final atoms = <Atom3>[];
  for (final x in [-1.0, 1.0]) {
    for (final y in [-1.0, 1.0]) {
      for (final z in [-1.0, 1.0]) {
        atoms.add(Atom3('C', x, y, z, 0.3, 0xFF000000));
      }
    }
  }
  return StructGeometry(atoms, const [Bond3(0, 1)]);
}

void main() {
  test('投影后模型居中于画布', () {
    final pts = projectGeometry(cube(), Camera3(yaw: 0, pitch: 0), 400, 300);
    final mx = pts.map((p) => p.x).reduce((a, b) => a + b) / pts.length;
    final my = pts.map((p) => p.y).reduce((a, b) => a + b) / pts.length;
    expect(mx, closeTo(200, 1));
    expect(my, closeTo(150, 1));
  });

  test('放大时投影范围变大', () {
    final a = projectGeometry(cube(), Camera3(yaw: 0.3, zoom: 1), 400, 300);
    final b = projectGeometry(cube(), Camera3(yaw: 0.3, zoom: 2), 400, 300);
    double span(List<Projected> p) =>
        p.map((e) => e.x).reduce((x, y) => x > y ? x : y) -
        p.map((e) => e.x).reduce((x, y) => x < y ? x : y);
    expect(span(b), greaterThan(span(a) * 1.6));
  });

  test('偏航 90° 后 x/z 互换（绕 y 轴转）', () {
    final g = StructGeometry(
        [Atom3('C', 1, 0, 0, 0.1, 0xFF000000)], const []);
    final a = projectGeometry(g, Camera3(yaw: 0, pitch: 0), 200, 200)[0];
    final b = projectGeometry(g, Camera3(yaw: 3.14159265 / 2, pitch: 0), 200, 200)[0];
    // yaw=0 时正 x 在右侧；转 90° 后该原子落到画布中间附近（x 分量≈0）
    expect((a.x - 100).abs(), greaterThan(5));
    expect((b.x - 100).abs(), lessThan(5));
  });

  test('俯仰被限位在 ±89°', () {
    final c = Camera3();
    c.drag(0, 100000);
    expect(c.pitch, lessThanOrEqualTo(Camera3.maxPitch + 1e-9));
    c.drag(0, -200000);
    expect(c.pitch, greaterThanOrEqualTo(-Camera3.maxPitch - 1e-9));
  });

  test('滚轮缩放有上下限', () {
    final c = Camera3();
    for (var i = 0; i < 50; i++) {
      c.wheel(-120);
    }
    expect(c.zoom, closeTo(6.0, 1e-9));
    for (var i = 0; i < 100; i++) {
      c.wheel(120);
    }
    expect(c.zoom, closeTo(0.25, 1e-9));
  });

  test('深度排序：远的先画', () {
    final pts = projectGeometry(cube(), Camera3(yaw: 0.7, pitch: 0.4), 400, 300);
    for (var i = 1; i < pts.length; i++) {
      expect(pts[i].depth, greaterThanOrEqualTo(pts[i - 1].depth));
    }
  });

  test('点选命中最近的原子，空白不中', () {
    final pts = projectGeometry(cube(), Camera3(), 400, 300);
    final p = pts.last;
    expect(pickProjected(pts, p.x, p.y), p.index);
    expect(pickProjected(pts, 1, 1), isNull);
  });

  test('空模型不崩', () {
    expect(projectGeometry(StructGeometry([], []), Camera3(), 100, 100), isEmpty);
  });

  test('三种样式的半径倍率递增关系正确', () {
    final g = StructGeometry(
        [Atom3('C', 0, 0, 0, 1.0, 0xFF000000)], const []);
    double r(StructStyle st) => projectGeometry(g, Camera3(), 300, 300,
        radiusScale: st.radiusScale)[0].r;
    expect(r(StructStyle.spaceFill), greaterThan(r(StructStyle.ballStick)));
    expect(r(StructStyle.wireframe), lessThan(r(StructStyle.ballStick)));
  });

  test('空间填充不画键，球棍和线框画键', () {
    expect(StructStyle.spaceFill.drawBonds, isFalse);
    expect(StructStyle.ballStick.drawBonds, isTrue);
    expect(StructStyle.wireframe.drawBonds, isTrue);
  });

  test('样式有中文标签', () {
    expect(StructStyle.ballStick.label, '球棍');
    expect(StructStyle.spaceFill.label, '空间填充');
    expect(StructStyle.wireframe.label, '线框');
  });
}
