import 'package:crystal_ui/ui/peak_review.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  for (final width in [430.0, 850.0]) {
    testWidgets('20 peaks linked in both directions at $width', (tester) async {
      await tester.binding.setSurfaceSize(Size(width, 760));
      addTearDown(() => tester.binding.setSurfaceSize(null));
      final x = List.generate(201, (i) => i.toDouble());
      final curve = {
        'label': '实测',
        'x': x,
        'y': x.map((v) => v % 10 == 5 ? 50 : 2).toList()
      };
      final data = <String, dynamic>{
        'axis': '拉曼位移 (cm⁻¹)',
        'series': [
          curve,
          {...curve, 'label': '拟合'}
        ],
        'rows': [
          for (var i = 0; i < 20; i++)
            {
              'peak_id': i + 1,
              'center': i * 10 + 5,
              'height': 50,
              'area': 25,
              'area_err': null
            }
        ],
        'residual': {'x': x, 'y': List.filled(201, 0)},
      };
      await tester.pumpWidget(
          MaterialApp(home: Scaffold(body: PeakReview(data: data))));
      final rect = tester.getRect(find.byKey(const Key('spectrum-plot')));
      void verify(int index) {
        final painter = tester
            .widget<CustomPaint>(find.descendant(
                of: find.byKey(const Key('spectrum-plot')),
                matching: find.byType(CustomPaint)))
            .painter as dynamic;
        expect(painter.selected, index * 10 + 5);
        expect(find.textContaining('峰 ${index + 1} / 20'), findsOneWidget);
      }

      for (var i = 0; i < 20; i++) {
        await tester.tapAt(Offset(
            rect.left + 65 + (rect.width - 89) * (10 * i + 5) / 200,
            rect.top + 100));
        await tester.pumpAndSettle();
        verify(i);
        final other = i == 0 ? 1 : i - 1;
        await tester.tap(find.byKey(ValueKey('peak-row-$other')));
        await tester.pumpAndSettle();
        verify(other);
      }
      await tester.sendKeyEvent(LogicalKeyboardKey.arrowRight);
      await tester.pumpAndSettle();
      verify(19);
      expect(tester.takeException(), isNull);
    });
  }
}
