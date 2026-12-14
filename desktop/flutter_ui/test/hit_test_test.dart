import 'package:flutter_test/flutter_test.dart';
import 'package:crystal_ui/ui/hit_test.dart';

const _atoms = [
  HitAtom(0, 100, 100, 10),
  HitAtom(1, 160, 100, 10),
  HitAtom(2, 300, 250, 6),
];

// 两个挨得近的原子：间距 30，半径 10、slack 1.9 → 命中半径 19，两者覆盖区有重叠
const _close = [
  HitAtom(0, 100, 100, 10),
  HitAtom(1, 130, 100, 10),
];

void main() {
  test('点在球心命中', () {
    expect(pickAtomInImage(_atoms, 100, 100), 0);
    expect(pickAtomInImage(_atoms, 160, 100), 1);
  });

  test('点在球边缘（半径内）也命中', () {
    expect(pickAtomInImage(_atoms, 108, 100), 0);
  });

  test('点在空白处不命中', () {
    expect(pickAtomInImage(_atoms, 0, 0), isNull);
    // 两个原子中间的空档（各距 25 px，超出 19 px 的命中半径）
    expect(pickAtomInImage(_atoms, 130, 100), isNull);
  });

  test('两个原子都能覆盖时取更近的那个', () {
    // 115 距 0 号 15、距 1 号 15 → 打平时取先遍历到的（0）
    expect(pickAtomInImage(_close, 115, 100), 0);
    // 120 距 0 号 20（超范围）、距 1 号 10 → 应命中 1
    expect(pickAtomInImage(_close, 120, 100), 1);
  });

  test('屏幕坐标换算回图像坐标（含留白与缩放）', () {
    // 图像 (100,100) 在屏幕上 = dx + x*scale = 40+200, dy + y*scale = 30+200
    final p = toImageCoords(240, 230, scale: 2.0, dx: 40, dy: 30);
    expect(p.x, closeTo(100, 1e-9));
    expect(p.y, closeTo(100, 1e-9));
    expect(pickAtomInImage(_atoms, p.x, p.y), 0);
  });
}
