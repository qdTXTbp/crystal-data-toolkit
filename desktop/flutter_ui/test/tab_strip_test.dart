// 页签必须点得动、点得中。
// 用户实测"检索和分析页无法点击"——这条测试就是为此写的：
// 五个页签全部可点，且回调拿到的是**它自己的下标**。
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:crystal_ui/ui/tab_strip.dart';

Widget _host(List<int> taps, {int current = 0}) {
  return MaterialApp(
    home: Scaffold(
      body: TabStrip(
        names: const ['文件', '结构', '绘图', '检索', '分析'],
        current: current,
        onSelected: taps.add,
        panelColor: const Color(0xFFFFFFFF),
        accent: const Color(0xFF1A5FD0),
        lineColor: const Color(0xFFD3DAE4),
        textColor: const Color(0xFF17212E),
        dimColor: const Color(0xFF56626F),
        trailing: const Text('右侧显示：当前光谱'),
      ),
    ),
  );
}

void main() {
  testWidgets('五个页签都渲染出来', (tester) async {
    await tester.pumpWidget(_host([]));
    for (final name in ['文件', '结构', '绘图', '检索', '分析']) {
      expect(find.text(name), findsOneWidget);
    }
  });

  testWidgets('点每一个页签都回调正确的下标', (tester) async {
    for (var i = 0; i < 5; i++) {
      final taps = <int>[];
      await tester.pumpWidget(_host(taps, current: 0));
      await tester.tap(find.text(['文件', '结构', '绘图', '检索', '分析'][i]));
      await tester.pump();
      expect(taps, [i], reason: '第 $i 个页签应回调 $i');
    }
  });

  testWidgets('窗口很窄时页签仍可点（可横向滚动，不被裁掉）', (tester) async {
    tester.view.physicalSize = const Size(520, 700);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);

    final taps = <int>[];
    await tester.pumpWidget(_host(taps));
    // 窄窗口下最后一个页签可能不在可视区，先滚到它再点
    await tester.dragUntilVisible(
      find.text('分析'),
      find.byType(SingleChildScrollView).first,
      const Offset(-120, 0),
    );
    await tester.tap(find.text('分析'));
    await tester.pump();
    expect(taps, contains(4));
  });
}
