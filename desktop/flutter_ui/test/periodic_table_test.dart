import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:crystal_ui/ui/periodic_table.dart';

void main() {
  test('118 个元素，符号唯一且都是 1–2 个字母', () {
    expect(kElements.length, 118);
    final syms = kElements.map((e) => e.symbol).toList();
    expect(syms.toSet().length, 118, reason: '符号不能重复');
    for (final s in syms) {
      expect(RegExp(r'^[A-Z][a-z]?$').hasMatch(s), isTrue, reason: s);
    }
  });

  test('按周期分组：7 个周期，第一周期 2 个', () {
    final rows = elementsByPeriod();
    expect(rows.length, 7);
    expect(rows.first, ['H', 'He']);
  });

  test('常见元素都在表里', () {
    final syms = kElements.map((e) => e.symbol).toSet();
    for (final s in ['C', 'N', 'O', 'Si', 'S', 'Cl', 'Fe', 'Cu', 'Ag', 'Au', 'U']) {
      expect(syms.contains(s), isTrue, reason: s);
    }
  });

  testWidgets('点元素返回它的符号', (tester) async {
    String? picked;
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: Builder(
          builder: (c) => TextButton(
            onPressed: () async {
              picked = await showElementPicker(c);
            },
            child: const Text('打开'),
          ),
        ),
      ),
    ));
    await tester.tap(find.text('打开'));
    await tester.pumpAndSettle();
    expect(find.text('选择元素'), findsOneWidget);
    // 选一个不常用的：铁
    await tester.tap(find.text('Fe'));
    await tester.pumpAndSettle();
    expect(picked, 'Fe');
  });

  testWidgets('取消返回 null', (tester) async {
    String? picked = 'x';
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: Builder(
          builder: (c) => TextButton(
            onPressed: () async {
              picked = await showElementPicker(c);
            },
            child: const Text('打开'),
          ),
        ),
      ),
    ));
    await tester.tap(find.text('打开'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('取消'));
    await tester.pumpAndSettle();
    expect(picked, isNull);
  });
}
