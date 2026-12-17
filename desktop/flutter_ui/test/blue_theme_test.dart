import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/lesson_models.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

double contrast(Color a, Color b) {
  final x = a.computeLuminance() + .05;
  final y = b.computeLuminance() + .05;
  return x > y ? x / y : y / x;
}

void main() {
  for (final b in Brightness.values) {
    final t = b == Brightness.light ? Tok.light : Tok.dark;
    final theme = buildTheme(t, b);
    test('blue surfaces and readable text in $b', () {
      final c = theme.colorScheme;
      expect(c.primary, t.accent);
      expect(c.surface, b == Brightness.light ? Colors.white : t.panel);
      expect(theme.dialogTheme.backgroundColor, t.panel);
      expect(theme.inputDecorationTheme.fillColor, t.panel);
      expect(theme.listTileTheme.selectedTileColor, c.primaryContainer);
      for (final pair in [
        (c.primary, c.onPrimary),
        (c.secondary, c.onPrimary),
        (c.primaryContainer, c.onPrimaryContainer),
        (c.surface, c.onSurface),
        (c.surface, c.onSurfaceVariant),
        (c.surface, c.primary),
        (t.bg, t.dim2),
        (c.inverseSurface, c.onInverseSurface)
      ]) {
        expect(contrast(pair.$1, pair.$2), greaterThanOrEqualTo(4.5),
            reason: pair.toString());
      }
    });
    testWidgets('instrument-width slider shows resolution limit in $b',
        (t) async {
      await t.pumpWidget(MaterialApp(
          theme: theme,
          home: const Scaffold(body: LessonModel(lesson: 'width'))));
      expect(find.textContaining('0.1732°'), findsOneWidget);
      await t.drag(find.byType(Slider), const Offset(650, 0));
      await t.pumpAndSettle();
      expect(find.textContaining('无法分辨'), findsOneWidget);
    });
  }
}
