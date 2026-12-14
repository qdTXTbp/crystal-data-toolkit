import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:crystal_ui/ui/mol_editor.dart';

Widget host(MolEditorState Function(MolEditorState) setup) {
  return MaterialApp(
    home: Scaffold(
      body: SizedBox(
        width: 600,
        height: 400,
        child: MolEditor(key: GlobalKey<MolEditorState>()),
      ),
    ),
  );
}

void main() {
  testWidgets('点空白处放一个原子', (tester) async {
    final key = GlobalKey<MolEditorState>();
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: SizedBox(
          width: 600,
          height: 400,
          child: MolEditor(key: key),
        ),
      ),
    ));
    expect(key.currentState!.graph.atomCount, 0);
    await tester.tapAt(const Offset(300, 200));
    await tester.pump();
    expect(key.currentState!.graph.atomCount, 1);
  });

  testWidgets('依次点两个原子会连键', (tester) async {
    final key = GlobalKey<MolEditorState>();
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: SizedBox(
          width: 600,
          height: 400,
          child: MolEditor(key: key),
        ),
      ),
    ));
    final st = key.currentState!;
    // 直接驱动模型，避免依赖画布坐标布局
    st.addAt(100, 100);
    st.addAt(160, 100);
    st.tapAt(100, 100);
    st.tapAt(160, 100);
    await tester.pump();
    expect(st.graph.atomCount, 2);
    expect(st.graph.bondCount, 1);
  });

  testWidgets('导出 MOL 块包含原子与键', (tester) async {
    final key = GlobalKey<MolEditorState>();
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: SizedBox(width: 600, height: 400, child: MolEditor(key: key)),
      ),
    ));
    final st = key.currentState!;
    st.addAt(100, 100);
    st.addAt(160, 100);
    st.tapAt(100, 100);
    st.tapAt(160, 100);
    await tester.pump();
    final block = st.graph.toMolBlock();
    expect(block, contains('V2000'));
    expect(block, contains('  2  1'));
  });

  testWidgets('插入苯环模板后是 6 原子 6 键', (tester) async {
    final key = GlobalKey<MolEditorState>();
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: SizedBox(width: 700, height: 500, child: MolEditor(key: key)),
      ),
    ));
    final st = key.currentState!;
    st.lastX = 200;
    st.lastY = 200;
    st.addRingTemplate(6, aromatic: true);
    await tester.pump();
    expect(st.graph.atomCount, 6);
    expect(st.graph.bondCount, 6);
  });

  testWidgets('撤销能退回到插入环之前', (tester) async {
    final key = GlobalKey<MolEditorState>();
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: SizedBox(width: 700, height: 500, child: MolEditor(key: key)),
      ),
    ));
    final st = key.currentState!;
    st.lastX = 150;
    st.lastY = 150;
    st.addRingTemplate(5);
    expect(st.graph.atomCount, 5);
    st.undoEdit();
    await tester.pump();
    expect(st.graph.atomCount, 0);
    st.redoEdit();
    await tester.pump();
    expect(st.graph.atomCount, 5);
  });

  testWidgets('选楔形键后连出来的键带立体标记', (tester) async {
    final key = GlobalKey<MolEditorState>();
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: SizedBox(width: 700, height: 500, child: MolEditor(key: key)),
      ),
    ));
    final st = key.currentState!;
    st.setBondStereo(1);
    st.addAt(100, 100);
    st.addAt(160, 100);
    st.tapAt(100, 100);
    st.tapAt(160, 100);
    await tester.pump();
    expect(st.graph.bonds.single.stereo, 1);
    // MOL 块第 4 列应为 1
    final lines = st.graph.toMolBlock().split('\n');
    final bondLine = lines[4 + st.graph.atomCount];
    expect(bondLine.substring(9, 12).trim(), '1');
  });

  testWidgets('虚线键记成 6', (tester) async {
    final key = GlobalKey<MolEditorState>();
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: SizedBox(width: 700, height: 500, child: MolEditor(key: key)),
      ),
    ));
    final st = key.currentState!;
    st.setBondStereo(6);
    st.addAt(100, 100);
    st.addAt(160, 100);
    st.tapAt(100, 100);
    st.tapAt(160, 100);
    await tester.pump();
    expect(st.graph.bonds.single.stereo, 6);
  });

  testWidgets('编辑器里能打开元素选择器并改掉当前元素', (tester) async {
    final key = GlobalKey<MolEditorState>();
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: SizedBox(width: 800, height: 600, child: MolEditor(key: key)),
      ),
    ));
    final st = key.currentState!;
    expect(st.element, 'C');
    await tester.tap(find.text('更多元素…'));
    await tester.pumpAndSettle();
    expect(find.text('选择元素'), findsOneWidget);
    await tester.tap(find.text('Fe'));
    await tester.pumpAndSettle();
    expect(st.element, 'Fe');
    // 改完之后放的原子就是 Fe
    st.addAt(200, 200);
    expect(st.graph.atoms.single.element, 'Fe');
  });

  testWidgets('点键选中后能改键级', (tester) async {
    final key = GlobalKey<MolEditorState>();
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: SizedBox(width: 800, height: 600, child: MolEditor(key: key)),
      ),
    ));
    final st = key.currentState!;
    st.addAt(200, 200);
    st.addAt(300, 200);
    st.tapAt(200, 200);
    st.tapAt(300, 200);          // 连成单键
    expect(st.graph.bonds.single.order, 1);

    // 点键的中点（避开原子）
    st.tapAt(250, 200);
    await tester.pump();
    expect(st.bondSel, isNotNull, reason: '点键应该选中键');

    st.changeBondOrder(2);
    await tester.pump();
    expect(st.graph.bonds.single.order, 2);
  });

  testWidgets('删键后原子还在', (tester) async {
    final key = GlobalKey<MolEditorState>();
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: SizedBox(width: 800, height: 600, child: MolEditor(key: key)),
      ),
    ));
    final st = key.currentState!;
    st.addAt(200, 200);
    st.addAt(300, 200);
    st.tapAt(200, 200);
    st.tapAt(300, 200);
    st.tapAt(250, 200);
    st.deleteBond();
    await tester.pump();
    expect(st.graph.bondCount, 0);
    expect(st.graph.atomCount, 2);
  });

  testWidgets('全选后批量删除', (tester) async {
    final key = GlobalKey<MolEditorState>();
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: SizedBox(width: 800, height: 600, child: MolEditor(key: key)),
      ),
    ));
    final st = key.currentState!;
    st.addAt(100, 100);
    st.addAt(200, 100);
    st.addAt(300, 100);
    expect(st.graph.atomCount, 3);
    st.selectAll();
    await tester.pump();
    expect(st.multiSel.length, 3);
    st.deleteSelection();
    await tester.pump();
    expect(st.graph.atomCount, 0);
  });

  testWidgets('框选只圈住矩形里的原子', (tester) async {
    final key = GlobalKey<MolEditorState>();
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: SizedBox(width: 800, height: 600, child: MolEditor(key: key)),
      ),
    ));
    final st = key.currentState!;
    st.addAt(100, 100);
    st.addAt(140, 120);
    st.addAt(400, 400); // 框外
    await tester.pump();
    st.dragStart(80, 80);
    st.dragUpdate(200, 200, 0, 0);
    st.dragEnd();
    await tester.pump();
    expect(st.multiSel.length, 2, reason: '只应圈住前两个');
  });
}
