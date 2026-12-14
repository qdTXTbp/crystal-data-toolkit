import 'package:flutter_test/flutter_test.dart';
import 'package:crystal_ui/ui/mol_graph.dart';

void main() {
  test('加原子返回下标，坐标落下', () {
    final g = MolGraph();
    expect(g.addAtom('C', 10, 20), 0);
    expect(g.addAtom('O', 40, 20), 1);
    expect(g.atomCount, 2);
    expect(g.atoms[1].element, 'O');
    expect(g.atoms[1].x, 40);
  });

  test('连键规则：自连/重复/越界都拒绝', () {
    final g = MolGraph();
    g.addAtom('C', 0, 0);
    g.addAtom('C', 46, 0);
    expect(g.addBond(0, 0), isFalse, reason: '自连');
    expect(g.addBond(0, 1), isTrue);
    expect(g.addBond(1, 0), isFalse, reason: '重复');
    expect(g.addBond(0, 5), isFalse, reason: '越界');
    expect(g.bondCount, 1);
  });

  test('删原子时连带删键并重排下标', () {
    final g = MolGraph();
    for (var i = 0; i < 3; i++) {
      g.addAtom('C', i * 46.0, 0);
    }
    g.addBond(0, 1);
    g.addBond(1, 2);
    g.removeAtom(1);
    expect(g.atomCount, 2);
    expect(g.bondCount, 0, reason: '两条键都碰到被删的原子');
  });

  test('删链中间的原子不会留下越界下标', () {
    final g = MolGraph();
    g.addAtom('C', 0, 0);
    g.addAtom('C', 46, 0);
    g.addAtom('C', 92, 0);
    g.addBond(1, 2);
    g.removeAtom(0);
    expect(g.bonds.single.a, 0);
    expect(g.bonds.single.b, 1);
  });

  test('MOL 块结构正确', () {
    final g = MolGraph();
    g.addAtom('C', 0, 0);
    g.addAtom('O', 46, 0);
    g.addBond(0, 1, 2);
    final b = g.toMolBlock();
    expect(b, contains('V2000'));
    expect(b, contains('  2  1'), reason: '2 原子 1 键');
    expect(b, contains('C  '));
    expect(b, contains('O  '));
    expect(b.trimRight().endsWith('M  END'), isTrue);
  });

  test('坐标按 46 px/Å 换算，y 轴翻转', () {
    final g = MolGraph();
    g.addAtom('C', 46, -46);
    final b = g.toMolBlock();
    // x=1.0000, y=1.0000（屏幕 y 向下，MOL 向上）
    expect(b, contains('1.0000'));
    expect(b.contains('-1.0000'), isFalse);
  });

  test('点选：命中最近的原子，远了不中', () {
    final g = MolGraph();
    g.addAtom('C', 100, 100);
    expect(g.hitAtom(104, 100), 0);
    expect(g.hitAtom(200, 100), isNull);
  });

  test('MOL 块定宽：坐标占 10 列（RDKit 靠列宽解析）', () {
    final g = MolGraph();
    g.addAtom('C', 0, 0);
    g.addAtom('O', 46, -46);
    g.addBond(0, 1);
    final lines = g.toMolBlock().split('\n');
    // 前 4 行是标题/程序/注释/计数行，原子行从第 5 行开始
    expect(lines.length, greaterThanOrEqualTo(4 + g.atomCount));
    for (var i = 0; i < g.atomCount; i++) {
      final l = lines[4 + i];
      expect(l.length, greaterThanOrEqualTo(34), reason: '原子行太短');
      expect(double.tryParse(l.substring(0, 10).trim()), isNotNull,
          reason: 'x 不是 10 列定宽: ' + l.substring(0, 10));
      expect(double.tryParse(l.substring(10, 20).trim()), isNotNull,
          reason: 'y 不是 10 列定宽: ' + l.substring(10, 20));
      expect(l.substring(30, 31), ' ', reason: '元素符号应在第 31 列');
    }
  });

  test('撤销恢复上一个状态', () {
    final g = MolGraph();
    g.snapshot();
    g.addAtom('C', 0, 0);
    expect(g.atomCount, 1);
    expect(g.canUndo, isTrue);
    expect(g.undo(), isTrue);
    expect(g.atomCount, 0);
    expect(g.canUndo, isFalse);
  });

  test('重做再回到撤销前', () {
    final g = MolGraph();
    g.snapshot();
    g.addAtom('C', 10, 10);
    g.undo();
    expect(g.canRedo, isTrue);
    g.redo();
    expect(g.atomCount, 1);
    expect(g.atoms.single.x, 10);
  });

  test('撤销会恢复键与坐标', () {
    final g = MolGraph();
    g.addAtom('C', 0, 0);
    g.addAtom('C', 50, 0);
    g.snapshot();
    g.addBond(0, 1);
    g.moveAtom(0, 99, 99);
    expect(g.bondCount, 1);
    g.undo();
    expect(g.bondCount, 0);
    expect(g.atoms[0].x, 0);
  });

  test('新操作会清空重做栈', () {
    final g = MolGraph();
    g.snapshot();
    g.addAtom('C', 0, 0);
    g.undo();
    expect(g.canRedo, isTrue);
    g.snapshot();
    g.addAtom('O', 20, 0);
    expect(g.canRedo, isFalse);
  });

  test('苯环模板：6 原子 6 键，键级交替', () {
    final g = MolGraph();
    final ids = g.addRing(cx: 100, cy: 100, aromatic: true);
    expect(ids.length, 6);
    expect(g.atomCount, 6);
    expect(g.bondCount, 6);
    final orders = g.bonds.map((b) => b.order).toList()..sort();
    expect(orders, [1, 1, 1, 2, 2, 2]);
  });

  test('环上原子等半径分布', () {
    final g = MolGraph();
    g.addRing(cx: 0, cy: 0, radius: 50);
    for (final a in g.atoms) {
      final r = MolGraph.distance(a.x, a.y, 0, 0);
      expect(r, closeTo(50, 1e-6));
    }
  });

  test('立体键写进 MOL 块第 4 列', () {
    final g = MolGraph();
    g.addAtom('C', 0, 0);
    g.addAtom('N', 46, 0);
    g.addBond(0, 1, 1, 1); // 楔形
    g.addAtom('O', 0, 46);
    g.addBond(0, 2, 1, 6); // 虚线
    final lines = g.toMolBlock().split('\n');
    // 前 4 行是头，之后是原子行，再接键行
    final bondLines =
        lines.sublist(4 + g.atomCount, 4 + g.atomCount + 2);
    expect(bondLines.length, 2);
    expect(bondLines[0].substring(9, 12).trim(), '1', reason: '第 4 列应为 1');
    expect(bondLines[1].substring(9, 12).trim(), '6', reason: '第 4 列应为 6');
  });

  test('撤销能恢复立体标记', () {
    final g = MolGraph();
    g.addAtom('C', 0, 0);
    g.addAtom('N', 46, 0);
    g.snapshot();
    g.addBond(0, 1, 1, 1);
    expect(g.bonds.single.stereo, 1);
    g.undo();
    expect(g.bondCount, 0);
    g.redo();
    expect(g.bonds.single.stereo, 1);
  });

  group('键编辑', () {
    MolGraph two() {
      final g = MolGraph();
      g.addAtom('C', 100, 100);
      g.addAtom('C', 200, 100);
      g.addBond(0, 1);
      return g;
    }

    test('点在键上能选中，偏开就不中', () {
      final g = two();
      expect(g.hitBond(150, 100), 0);
      expect(g.hitBond(150, 104), 0);
      expect(g.hitBond(150, 130), isNull);
      expect(g.hitBond(300, 100), isNull);
    });

    test('点在线段延长线外侧不算命中', () {
      final g = two();
      expect(g.hitBond(400, 100), isNull, reason: '超出线段端点');
    });

    test('改键级 / 改立体标记', () {
      final g = two();
      expect(g.setBondOrder(0, 1, 2), isTrue);
      expect(g.bonds.single.order, 2);
      expect(g.setBondStereo(0, 1, 6), isTrue);
      expect(g.bonds.single.stereo, 6);
      // 反向查也能改到
      expect(g.setBondOrder(1, 0, 1), isTrue);
      expect(g.bonds.single.order, 1);
    });

    test('改不存在的键返回 false', () {
      final g = two();
      g.addAtom('O', 100, 200);
      expect(g.setBondOrder(0, 2, 2), isFalse);
      expect(g.removeBond(0, 2), isFalse);
    });

    test('删键不动原子', () {
      final g = two();
      expect(g.removeBond(0, 1), isTrue);
      expect(g.bondCount, 0);
      expect(g.atomCount, 2);
    });

    test('键编辑能被撤销', () {
      final g = two();
      g.snapshot();
      g.setBondOrder(0, 1, 2);
      expect(g.bonds.single.order, 2);
      g.undo();
      expect(g.bonds.single.order, 1);
    });
  });
}
