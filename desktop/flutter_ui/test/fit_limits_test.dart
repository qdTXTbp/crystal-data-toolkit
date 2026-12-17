import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:crystal_ui/ui/fit_parameters.dart';

void main() {
  testWidgets(
      'independent Voigt shape, limits and area link are edited atomically',
      (tester) async {
    await tester.binding.setSurfaceSize(const Size(1100, 920));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    final seed = <String, dynamic>{
      'center': 20.0,
      'height': 6.0,
      'fwhm': 3.0,
      'fixed': false
    };
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: StatefulBuilder(
                builder: (ctx, update) => PeakSeeds(
                    rows: [seed], add: null, changed: () => update(() {}))))));
    Future<void> tap(String text) async {
      await tester.tap(find.text(text).last);
      await tester.pumpAndSettle();
    }

    await tap('峰型与约束');
    await tap('沿用整体峰型');
    await tap('Voigt 卷积');
    await tester.enterText(find.byKey(const ValueKey('center-0')), '21');
    await tester.enterText(find.byKey(const ValueKey('center-1')), '23');
    await tap('应用约束');
    expect(find.textContaining('上下界需成对'), findsOneWidget);
    expect(seed.containsKey('shape'), false);
    await tester.enterText(find.byKey(const ValueKey('center-0')), '18');
    await tester.enterText(find.byKey(const ValueKey('area-ratio')), '0.5');
    await tap('应用约束');
    expect(seed['bounds'], {
      'center': [18.0, 23.0]
    });
    expect(seed['area_ratio'], .5);
    expect(seed['shape'], 'voigt');
    await tester.tap(find.textContaining('已设上下界'));
    await tester.pumpAndSettle();
    await tap('清除约束与独立峰型');
    expect(seed.containsKey('shape'), false);
    expect(seed.containsKey('area_ratio'), false);
    expect(seed.containsKey('bounds'), false);
  });
}
