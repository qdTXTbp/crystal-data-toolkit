import 'package:crystal_ui/geom.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  const g = PlotGeom(
    xmin: 0,
    xmax: 1000,
    ml: 100,
    pw: 800,
    mt: 50,
    ph: 400,
    width: 2000,
    height: 900,
  );

  test('BoxFit.contain 的缩放与留白', () {
    final f = Fit.contain(1000, 500, 2000, 1000);
    expect(f.scale, closeTo(0.5, 1e-9));
    expect(f.offX, closeTo(0, 1e-9));
    expect(f.offY, closeTo(0, 1e-9));

    // 容器更高，图上下留白
    final f2 = Fit.contain(1000, 900, 2000, 1000);
    expect(f2.scale, closeTo(0.5, 1e-9));
    expect(f2.offY, closeTo(200, 1e-9));
    expect(f2.toImgX(0), closeTo(0, 1e-9));
    expect(f2.toImgY(200), closeTo(0, 1e-9));
  });

  test('像素 ↔ 数据坐标', () {
    expect(dataX(100, g), closeTo(0, 1e-9));
    expect(dataX(900, g), closeTo(1000, 1e-9));
    expect(dataX(500, g), closeTo(500, 1e-9));
    expect(imgX(500, g), closeTo(500, 1e-9));
    // 缩放视图后：0..500 映射到整条横轴
    expect(dataX(100, g, [0, 500]), closeTo(0, 1e-9));
    expect(dataX(900, g, [0, 500]), closeTo(500, 1e-9));
    expect(imgX(250, g, [0, 500]), closeTo(500, 1e-9));
  });

  test('缩放：以光标为中心，并夹住跨度', () {
    final z = zoomRange([0, 1000], 500, 0.5);
    expect(z[0], closeTo(250, 1e-9));
    expect(z[1], closeTo(750, 1e-9));

    // 光标在左端：右端被拉近
    final z2 = zoomRange([0, 1000], 0, 0.5);
    expect(z2[0], closeTo(0, 1e-9));
    expect(z2[1], closeTo(500, 1e-9));

    // 越界不生效
    final same = zoomRange([0, 1000], 500, 1000);
    expect(same, [0.0, 1000.0]);
  });

  test('平移：向左拖 = 视图右移', () {
    final p = panRange([0, 1000], g, -80); // 800px 对应 1000 单位
    expect(p[0], closeTo(100, 1e-9));
    expect(p[1], closeTo(1100, 1e-9));
    final q = panRange([0, 1000], g, 80);
    expect(q[0], closeTo(-100, 1e-9));
  });

  test('最近峰吸附', () {
    final peaks = <Map<String, dynamic>>[
      {'x': 420.2, 'fwhm': 23.7},
      {'x': 680.6, 'fwhm': 33.9},
    ];
    expect(nearestPeak(peaks, 425, 20)?['x'], 420.2);
    expect(nearestPeak(peaks, 500, 20), isNull);
    expect(nearestPeak(peaks, 690, 15)?['x'], 680.6);
  });
}
