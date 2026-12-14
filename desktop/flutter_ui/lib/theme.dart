import 'package:flutter/material.dart';

/// Desktop surfaces and controls. Publication palettes are configured separately.
class Tok {
  const Tok({
    required this.bg,
    required this.panel,
    required this.panel2,
    required this.line,
    required this.text,
    required this.dim,
    required this.dim2,
    required this.accent,
    required this.accentBg,
    required this.canvas,
  });

  final Color bg;
  final Color panel;
  final Color panel2;
  final Color line;
  final Color text;
  final Color dim;
  final Color dim2;
  final Color accent;
  final Color accentBg;
  final Color canvas;

  static const light = Tok(
    bg: Color(0xFFEAF0F8),
    panel: Color(0xFFFFFFFF),
    panel2: Color(0xFFF5F8FD),
    line: Color(0xFFD9E3F1),
    text: Color(0xFF132748),
    dim: Color(0xFF425878),
    dim2: Color(0xFF5D7090),
    accent: Color(0xFF1758D1),
    accentBg: Color(0xFFE5EFFF),
    canvas: Color(0xFFFFFFFF),
  );

  static const dark = Tok(
    bg: Color(0xFF151B23),
    panel: Color(0xFF1C2430),
    panel2: Color(0xFF11161D),
    line: Color(0xFF2B3644),
    text: Color(0xFFE6EDF6),
    dim: Color(0xFF9AA8B8),
    dim2: Color(0xFF6F7D8E),
    accent: Color(0xFF89B4FF),
    accentBg: Color(0xFF172F57),
    canvas: Color(0xFF0F141B),
  );
}

/// Desktop dimensions in logical pixels.
class Dim {
  static const double top = 44;
  static const double tabs = 43;
  static const double left = 244;
  static const double right = 314;
  static const double bottom = 168;
  static const double status = 22;
  static const String font = 'Microsoft YaHei UI';
}

ThemeData buildTheme(Tok t, Brightness b) {
  final base = ThemeData(useMaterial3: true,
    colorScheme: ColorScheme.fromSeed(seedColor: t.accent, brightness: b));
  return base.copyWith(
    scaffoldBackgroundColor: t.bg,
    colorScheme: base.colorScheme.copyWith(
      primary: t.accent,
      onPrimary: b == Brightness.light ? Colors.white : const Color(0xFF0B2141),
      primaryContainer: t.accentBg,
      outline: t.dim2,
      outlineVariant: t.line,
      surface: t.panel,
      onSurface: t.text,
    ),
    dividerColor: t.line,
    inputDecorationTheme: InputDecorationTheme(
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(7)),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(7), borderSide: BorderSide(color: t.line),
      ),
    ),
    textTheme: base.textTheme.apply(
      fontFamily: Dim.font,
      bodyColor: t.text,
      displayColor: t.text,
      fontSizeFactor: 1.0,
    ),
  );
}
