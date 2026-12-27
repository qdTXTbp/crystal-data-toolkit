import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';

/// Windows may be using another CJK locale. Match the user's application
/// language in every isolate, including Material, Cupertino and text editing.
abstract final class DesktopLocale {
  static const chinese = Locale('zh', 'CN');
  static const english = Locale('en', 'US');
  static const supported = [chinese, english];
  static const delegates = GlobalMaterialLocalizations.delegates;
  static Locale resolve(bool en) => en ? english : chinese;
}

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
    bg: Color(0xFFF0F5FC),
    panel: Color(0xFFFFFFFF),
    panel2: Color(0xFFF5F8FD),
    line: Color(0xFFD9E3F1),
    text: Color(0xFF132748),
    dim: Color(0xFF425878),
    dim2: Color(0xFF536884),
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
    dim2: Color(0xFF98ACC6),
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
  static const String font = 'Crystal Sans SC';
  static const String printFont = 'Crystal Serif SC';
  static const fallback = [
    'Microsoft YaHei UI', 'Cambria Math', 'Segoe UI Symbol', 'Segoe UI'
  ];
}

ThemeData buildTheme(Tok t, Brightness b) {
  final light = b == Brightness.light;
  final onBlue = light ? Colors.white : const Color(0xFF0B2141);
  final ink = light ? const Color(0xFF123E82) : const Color(0xFFD6E7FF);
  final secondary = light ? const Color(0xFF21529D) : const Color(0xFFACCFFF);
  final scheme =
      ColorScheme.fromSeed(seedColor: t.accent, brightness: b).copyWith(
    primary: t.accent,
    onPrimary: onBlue,
    secondary: secondary,
    onSecondary: onBlue,
    tertiary: light ? const Color(0xFF006195) : const Color(0xFF79D7FF),
    onTertiary: onBlue,
    primaryContainer: t.accentBg,
    onPrimaryContainer: ink,
    secondaryContainer: t.accentBg,
    onSecondaryContainer: ink,
    tertiaryContainer: t.accentBg,
    onTertiaryContainer: ink,
    surface: t.panel,
    onSurface: t.text,
    onSurfaceVariant: t.dim,
    surfaceContainerLowest: t.canvas,
    surfaceContainerLow: t.panel,
    surfaceContainer: t.panel2,
    surfaceContainerHigh: t.bg,
    surfaceContainerHighest: t.accentBg,
    surfaceTint: Colors.transparent,
    inverseSurface: light ? Tok.dark.panel : Tok.light.panel,
    onInverseSurface: light ? Tok.dark.text : Tok.light.text,
    inversePrimary: light ? Tok.dark.accent : Tok.light.accent,
    outline: t.dim2,
    outlineVariant: t.line,
  );
  final base =
      ThemeData(useMaterial3: true, colorScheme: scheme, fontFamily: Dim.font,
        fontFamilyFallback: Dim.fallback);
  final shape = RoundedRectangleBorder(borderRadius: BorderRadius.circular(8));
  OutlineInputBorder border(Color color, [double width = 1]) =>
      OutlineInputBorder(
          borderRadius: BorderRadius.circular(8),
          borderSide: BorderSide(color: color, width: width));
  return base.copyWith(
    scaffoldBackgroundColor: t.bg,
    canvasColor: t.panel,
    cardColor: t.panel,
    dividerColor: t.line,
    hoverColor: t.accent.withValues(alpha: .06),
    focusColor: t.accent.withValues(alpha: .12),
    textSelectionTheme: TextSelectionThemeData(
        cursorColor: t.accent,
        selectionColor: t.accent.withValues(alpha: .24),
        selectionHandleColor: t.accent),
    dialogTheme: DialogThemeData(
        backgroundColor: t.panel,
        surfaceTintColor: Colors.transparent,
        shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(16),
            side: BorderSide(color: t.line))),
    popupMenuTheme: PopupMenuThemeData(color: t.panel, shape: shape),
    menuTheme: MenuThemeData(
        style: MenuStyle(backgroundColor: WidgetStatePropertyAll(t.panel))),
    filledButtonTheme:
        FilledButtonThemeData(style: FilledButton.styleFrom(shape: shape)),
    outlinedButtonTheme:
        OutlinedButtonThemeData(style: OutlinedButton.styleFrom(shape: shape)),
    textButtonTheme:
        TextButtonThemeData(style: TextButton.styleFrom(shape: shape)),
    listTileTheme: ListTileThemeData(
        selectedColor: ink, selectedTileColor: t.accentBg, shape: shape),
    dataTableTheme: DataTableThemeData(
        headingRowColor: WidgetStatePropertyAll(t.panel2),
        headingTextStyle: base.textTheme.labelLarge
            ?.copyWith(color: ink, fontWeight: FontWeight.w600)),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: t.panel,
      border: border(t.dim2),
      enabledBorder: border(Color.lerp(t.line, t.dim2, .43)!),
      focusedBorder: border(t.accent, 2),
      errorBorder: border(scheme.error),
      focusedErrorBorder: border(scheme.error, 2),
    ),
    textTheme: base.textTheme.apply(bodyColor: t.text, displayColor: t.text),
  );
}
