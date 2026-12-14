// 结构视图的视角计算：拖动要改变角度、滚轮要缩放、俯仰要夹住。
// 之前结构页根本没有拖动（静态图），这条测试是"能拖"的最低保证。
import 'package:flutter_test/flutter_test.dart';
import 'package:crystal_ui/ui/view_math.dart';

void main() {
  test('拖动改变偏航角', () {
    final v = ViewAngles(yaw: 0.0, pitch: 0.0);
    v.applyDrag(60, 0);
    expect(v.yaw, closeTo(0.60, 1e-9));
    expect(v.pitch, closeTo(0.0, 1e-9));
  });

  test('拖动同时改变俯仰角', () {
    final v = ViewAngles(yaw: 0, pitch: 0);
    v.applyDrag(0, 30);
    expect(v.pitch, closeTo(0.30, 1e-9));
  });

  test('俯仰角被夹在 ±89°', () {
    final v = ViewAngles(yaw: 0, pitch: 0);
    v.applyDrag(0, 10000);
    expect(v.pitch, lessThanOrEqualTo(ViewAngles.maxPitch + 1e-9));
    v.applyDrag(0, -20000);
    expect(v.pitch, greaterThanOrEqualTo(-ViewAngles.maxPitch - 1e-9));
  });

  test('滚轮向上放大、向下缩小，且有上下限', () {
    final v = ViewAngles();
    final z0 = v.zoom;
    v.applyWheel(-120);
    expect(v.zoom, greaterThan(z0));
    v.applyWheel(120);
    expect(v.zoom, closeTo(z0, 1e-6));

    for (var i = 0; i < 100; i++) {
      v.applyWheel(-120);
    }
    expect(v.zoom, closeTo(ViewAngles.maxZoom, 1e-9));
    for (var i = 0; i < 200; i++) {
      v.applyWheel(120);
    }
    expect(v.zoom, closeTo(ViewAngles.minZoom, 1e-9));
  });

  test('query() 能带出三个参数', () {
    final q = ViewAngles(yaw: 0.5, pitch: 0.25, zoom: 1.5).query();
    expect(q, contains('yaw=0.5000'));
    expect(q, contains('pitch=0.2500'));
    expect(q, contains('zoom=1.5000'));
  });
}
