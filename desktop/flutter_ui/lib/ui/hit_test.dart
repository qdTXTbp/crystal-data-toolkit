/// 结构图上的原子拾取（纯函数，便于单测）。
///
/// 这段逻辑原来埋在 _structureCanvas 的 onTapDown 里，改一行就得手动点来验证；
/// 抽出来之后可以直接断言"点在球心命中、点在空白不命中、缩放后仍然命中"。
class HitAtom {
  const HitAtom(this.index, this.x, this.y, this.r);
  final int index;
  final double x;
  final double y;
  final double r;
}

/// 屏幕坐标 → 图像坐标。
///
/// [scale] 是图像在画布里的缩放，[dx]/[dy] 是居中留白。
({double x, double y}) toImageCoords(
  double localX,
  double localY, {
  required double scale,
  required double dx,
  required double dy,
}) {
  return (x: (localX - dx) / scale, y: (localY - dy) / scale);
}

/// 命中测试：返回最靠近的原子下标，没命中返回 null。
///
/// 阈值用 r * slack：球半径的 [slack] 倍以内都算点中（默认 1.9 是实测好用的值，
/// 太小要精确点球心，太大容易误选相邻原子）。
int? pickAtomInImage(
  List<HitAtom> atoms,
  double ix,
  double iy, {
  double slack = 1.9,
}) {
  int? best;
  var bestD = double.infinity;
  for (final a in atoms) {
    final dx = a.x - ix;
    final dy = a.y - iy;
    final d2 = dx * dx + dy * dy;
    final limit = (a.r * slack) * (a.r * slack);
    if (d2 < bestD && d2 <= limit) {
      bestD = d2;
      best = a.index;
    }
  }
  return best;
}
