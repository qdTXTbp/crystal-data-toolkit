import 'dart:math' as math;

/// 后端 /api/preview?meta=1 返回的绘图区几何。
///
/// 字段含义（坐标都在**渲染图内部像素**里，不是屏幕像素）：
///   ml/pw  绘图区左边界与宽度
///   mt/ph  绘图区上边界与高度
///   xmin/xmax  视图的数据区间
///   width/height  渲染图尺寸（服务端按 2 倍渲染）
class PlotGeom {
  const PlotGeom({
    required this.xmin,
    required this.xmax,
    required this.ml,
    required this.pw,
    required this.mt,
    required this.ph,
    required this.width,
    required this.height,
  });

  final double xmin;
  final double xmax;
  final double ml;
  final double pw;
  final double mt;
  final double ph;
  final double width;
  final double height;

  static PlotGeom fromJson(Map<String, dynamic> j) => PlotGeom(
        xmin: (j['xmin'] as num).toDouble(),
        xmax: (j['xmax'] as num).toDouble(),
        ml: (j['ml'] as num).toDouble(),
        pw: (j['pw'] as num).toDouble(),
        mt: (j['mt'] as num).toDouble(),
        ph: (j['ph'] as num).toDouble(),
        width: (j['width'] as num).toDouble(),
        height: (j['height'] as num).toDouble(),
      );
}

/// 图片在容器里的摆放：BoxFit.contain 的缩放与留白。
class Fit {
  const Fit(this.scale, this.offX, this.offY);
  final double scale;
  final double offX;
  final double offY;

  /// 容器（boxW×boxH）里放一张 imgW×imgH 的图。
  static Fit contain(
      double boxW, double boxH, double imgW, double imgH) {
    if (imgW <= 0 || imgH <= 0 || boxW <= 0 || boxH <= 0) {
      return const Fit(1, 0, 0);
    }
    final s = math.min(boxW / imgW, boxH / imgH);
    return Fit(s, (boxW - imgW * s) / 2, (boxH - imgH * s) / 2);
  }

  /// 容器内坐标 → 图片像素坐标。
  double toImgX(double localX) => (localX - offX) / scale;
  double toImgY(double localY) => (localY - offY) / scale;
}

/// 图片像素 x → 数据坐标。
double dataX(double px, PlotGeom g, [List<double>? view]) {
  final a = view?[0] ?? g.xmin;
  final b = view?[1] ?? g.xmax;
  return a + (px - g.ml) / g.pw * (b - a);
}

/// 数据坐标 → 图片像素 x（画选区/标注时用）。
double imgX(double x, PlotGeom g, [List<double>? view]) {
  final a = view?[0] ?? g.xmin;
  final b = view?[1] ?? g.xmax;
  return g.ml + (x - a) / (b - a) * g.pw;
}

/// 以 [center] 为中心缩放视图；[factor] > 1 放大（区间变窄）。
/// 返回新的 [xmin, xmax]；跨度会被限制在原始区间的 2%–5000% 之间。
List<double> zoomRange(
  List<double> cur,
  double center,
  double factor, {
  double minSpan = 1e-9,
  double maxSpan = 1e18,
}) {
  final span = cur[1] - cur[0];
  final next = span * factor;
  if (next < math.max(span * 0.02, minSpan) ||
      next > math.min(span * 50, maxSpan)) {
    return cur;
  }
  return [center - (center - cur[0]) * factor, center + (cur[1] - center) * factor];
}

/// 平移：按"图片像素位移"换算成数据位移（向左拖 = 视图右移）。
List<double> panRange(List<double> cur, PlotGeom g, double dPixels) {
  final perPx = (cur[1] - cur[0]) / g.pw;
  final shift = -dPixels * perPx;
  return [cur[0] + shift, cur[1] + shift];
}

/// 找离 [x] 最近的峰（吸附半径按数据单位给）。
Map<String, dynamic>? nearestPeak(
    List<Map<String, dynamic>> peaks, double x, double tol) {
  Map<String, dynamic>? best;
  var bestD = tol;
  for (final p in peaks) {
    final px = (p['x'] as num?)?.toDouble() ?? double.nan;
    if (px.isNaN) continue;
    final d = (px - x).abs();
    if (d <= bestD) {
      bestD = d;
      best = p;
    }
  }
  return best;
}
