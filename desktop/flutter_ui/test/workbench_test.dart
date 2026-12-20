// 绘图工作台：点图型要换预览、点导出要发出正确的 type/fmt。
// 预览用假 loader，不连网络。
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:crystal_ui/ui/workbench.dart';
import 'package:crystal_ui/api.dart' show ExportCancelled;

// 一张真实的 1×1 PNG（假字节会让 Image.memory 抛 Invalid image data）
final _png = base64Decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==');

void main() {
  testWidgets('取消另存不会误报成功或失败，可直接重新导出', (tester) async {
    var attempts = 0;
    await tester.pumpWidget(MaterialApp(
      home: WorkbenchDialog(
        loader: (_) async => _png,
        onExport: (type, fmt, title) async {
          if (++attempts == 1) throw const ExportCancelled();
          if (attempts == 2) throw const FormatException('写入受限');
        },
      ),
    ));
    await tester.pump();
    await tester.tap(find.text('导出 PNG'));
    await tester.pump();
    expect(find.text('已取消导出'), findsOneWidget);
    expect(find.textContaining('已导出'), findsNothing);
    expect(find.textContaining('导出失败'), findsNothing);
    await tester.tap(find.text('导出 SVG'));
    await tester.pump();
    expect(find.textContaining('导出失败'), findsOneWidget);
    await tester.tap(find.text('导出 PNG'));
    await tester.pump();
    expect(find.text('已导出 PNG'), findsOneWidget);
  });

  testWidgets('十个图型都在左栏', (tester) async {
    await tester.pumpWidget(MaterialApp(
      home: WorkbenchDialog(
        loader: (_) async => _png,
        onExport: (a, b, c) async {},
      ),
    ));
    await tester.pump();
    for (final name in ['折线', '峰棒', '散点', '峰强柱', '分段箱线',
                        '瀑布', '镜像', '极坐标', '衍射图', '强度热图']) {
      expect(find.text(name), findsOneWidget, reason: name);
    }
  });

  testWidgets('点图型会重新加载预览', (tester) async {
    final urls = <String>[];
    await tester.pumpWidget(MaterialApp(
      home: WorkbenchDialog(
        loader: (u) async {
          urls.add(u);
          return _png;
        },
        onExport: (a, b, c) async {},
      ),
    ));
    await tester.pump();
    expect(urls.length, 1);
    await tester.tap(find.text('极坐标'));
    await tester.pump();
    expect(urls.length, 2);
    expect(urls.last, contains('type=polar'));
  });

  testWidgets('导出按钮发出正确的 type 与 fmt', (tester) async {
    final calls = <String>[];
    await tester.pumpWidget(MaterialApp(
      home: WorkbenchDialog(
        loader: (_) async => _png,
        onExport: (t, f, title) async => calls.add(t + '/' + f),
      ),
    ));
    await tester.pump();
    await tester.tap(find.text('导出 PNG'));
    await tester.pump();
    await tester.tap(find.text('导出 SVG'));
    await tester.pump();
    expect(calls, ['stem/png', 'stem/svg']);
  });

  testWidgets('填了坐标轴范围后预览 URL 带上 xmin/xmax', (tester) async {
    final urls = <String>[];
    await tester.pumpWidget(MaterialApp(
      home: WorkbenchDialog(
        loader: (u) async {
          urls.add(u);
          return _png;
        },
        onExport: (a, b, c) async {},
      ),
    ));
    await tester.pump();
    await tester.enterText(find.byType(TextField).at(0), '拉曼');
    await tester.enterText(find.byType(TextField).at(1), '400');
    await tester.enterText(find.byType(TextField).at(2), '800');
    await tester.tap(find.text('应用'));
    await tester.pump();
    expect(urls.last, contains('xmin=400.0'));
    expect(urls.last, contains('xmax=800.0'));
    expect(urls.last, contains('title='));
  });

  testWidgets('范围非法（最小>=最大）时不加参数', (tester) async {
    final urls = <String>[];
    await tester.pumpWidget(MaterialApp(
      home: WorkbenchDialog(
        loader: (u) async {
          urls.add(u);
          return _png;
        },
        onExport: (a, b, c) async {},
      ),
    ));
    await tester.pump();
    await tester.enterText(find.byType(TextField).at(1), '800');
    await tester.enterText(find.byType(TextField).at(2), '400');
    await tester.tap(find.text('应用'));
    await tester.pump();
    expect(urls.last.contains('xmin='), isFalse);
  });
}
