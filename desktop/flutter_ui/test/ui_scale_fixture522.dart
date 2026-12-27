// Test-only rendering fixture. The real dialog routes draw into the root
// boundary, including the modal scrim and any clipping at the screen edge.
import 'dart:io';
import 'dart:ui' as ui;

import 'package:crystal_ui/theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

const _capture = bool.fromEnvironment('CAPTURE_SCALES522');
const _screen = Key('dialog-screen-522');

Future<void> loadDialogFonts() async {
  for (final font in {
    Dim.font: [
      'assets/fonts/CrystalSansSC-Regular.ttf',
      'assets/fonts/CrystalSansSC-SemiBold.ttf',
      'assets/fonts/CrystalSansSC-Bold.ttf',
    ],
    'MaterialIcons': ['fonts/MaterialIcons-Regular.otf'],
    'Crystal Science': ['assets/fonts/CrystalScience.ttf'],
  }.entries) {
    final loader = FontLoader(font.key);
    for (final path in font.value) {
      loader.addFont(rootBundle.load(path));
    }
    await loader.load();
  }
  // Flutter test does not implicitly load Windows fallbacks. Both Windows
  // faces below cover the superscript minus in the wavenumber unit.
  final root = Platform.environment['SystemRoot'];
  if (!Platform.isWindows || root == null) return;
  final collection = File('$root/Fonts/cambria.ttc');
  if (collection.existsSync()) {
    // Cambria Math is the second face in Windows' two-face collection.
    // Point FontLoader to that face in memory. No copy is written out.
    final data = ByteData.sublistView(await collection.readAsBytes());
    if (data.getUint32(0) == 0x74746366 && data.getUint32(8) == 2) {
      final regular = data.getUint32(12);
      data.setUint32(12, data.getUint32(16));
      data.setUint32(16, regular);
      await (FontLoader('Cambria Math')..addFont(Future.value(data))).load();
    }
  }
  final symbols = File('$root/Fonts/seguisym.ttf');
  if (symbols.existsSync()) {
    final data = ByteData.sublistView(await symbols.readAsBytes());
    await (FontLoader('Segoe UI Symbol')..addFont(Future.value(data))).load();
  }
}

class DialogScale {
  const DialogScale(this.percent, this.textOnly);
  final int percent;
  final bool textOnly;
  double get dpi => textOnly ? 1.0 : percent / 100;
  double get textScale => textOnly ? percent / 100 : 1.0;
  String get label => '${textOnly ? "文字" : "显示"} $percent%';

  Future<BuildContext> mount(WidgetTester t) async {
    t.view.devicePixelRatio = dpi;
    t.view.physicalSize = const Size(1366, 768);
    addTearDown(t.view.resetPhysicalSize);
    addTearDown(t.view.resetDevicePixelRatio);
    await t.pumpWidget(RepaintBoundary(
      key: _screen,
      child: MaterialApp(
        debugShowCheckedModeBanner: false,
        locale: DesktopLocale.chinese,
        supportedLocales: DesktopLocale.supported,
        localizationsDelegates: DesktopLocale.delegates,
        theme: buildTheme(Tok.light, Brightness.light),
        builder: (context, child) => MediaQuery(
          data: MediaQuery.of(context)
              .copyWith(textScaler: TextScaler.linear(textScale)),
          child: child!,
        ),
        home: const Scaffold(body: SizedBox.expand()),
      ),
    ));
    await t.pumpAndSettle();
    return t.element(find.byType(Scaffold));
  }

  Future<void> check(WidgetTester t, String scene, List<Finder> actions) async {
    await t.pumpAndSettle();
    final reason = '$scene · $label';
    expect(t.takeException(), isNull, reason: reason);
    final dialog = find.byType(AlertDialog);
    expect(dialog, findsOneWidget, reason: reason);
    final context = t.element(dialog);
    expect(Localizations.localeOf(context), DesktopLocale.chinese);
    expect(Theme.of(context).textTheme.bodyMedium!.fontFamily, Dim.font);
    expect(MediaQuery.devicePixelRatioOf(context), dpi);
    expect(MediaQuery.textScalerOf(context).scale(13), 13 * textScale);
    final bounds = Offset.zero & (t.view.physicalSize / dpi);
    final seen = <Rect>[];
    // The body may scroll. The decision buttons must be usable before
    // any scrolling, focus changes or calls to ensureVisible.
    for (final action in actions) {
      expect(action.hitTestable(), findsOneWidget, reason: reason);
      final rect = t.getRect(action);
      expect(bounds.contains(rect.topLeft) && bounds.contains(rect.bottomRight),
          isTrue,
          reason: '$reason · $action at $rect outside $bounds');
      expect(seen.any((other) => rect.overlaps(other)), isFalse,
          reason: reason);
      seen.add(rect);
    }
    final text = find.descendant(of: dialog, matching: find.byType(RichText));
    for (final p in t.renderObjectList<RenderParagraph>(text)) {
      expect(p.didExceedMaxLines, isFalse,
          reason: '$reason · ${p.text.toPlainText()}');
    }
    if (_capture && !textOnly) {
      final layer = t.renderObject<RenderRepaintBoundary>(find.byKey(_screen));
      await t.runAsync(() => _writePng(layer, '$scene-zh_CN-$percent', dpi));
      expect(t.takeException(), isNull, reason: reason);
    }
  }
}

Future<void> captureScaleFocus(WidgetTester t, String name) async {
  if (!_capture) return;
  final layer = t.renderObject<RenderRepaintBoundary>(find.byKey(_screen));
  await t.runAsync(() => _writePng(layer, name, t.view.devicePixelRatio));
}

Directory _proofFolder() {
  final separator = Platform.pathSeparator;
  var resolved = Directory.current.resolveSymbolicLinksSync();
  if (!resolved.endsWith('${separator}flutter_ui') ||
      !File('pubspec.yaml').readAsStringSync().startsWith('name: crystal_ui')) {
    throw StateError('Run from the flutter_ui package.');
  }
  var relative = '';
  for (final segment in ['build', 'zh522', 'scales']) {
    relative = relative.isEmpty ? segment : '$relative/$segment';
    resolved += '$separator$segment';
    final dir = Directory(relative);
    if (FileSystemEntity.typeSync(relative, followLinks: false) ==
        FileSystemEntityType.notFound) {
      dir.createSync();
    }
    if (FileSystemEntity.typeSync(relative, followLinks: false) !=
            FileSystemEntityType.directory ||
        dir.resolveSymbolicLinksSync() != resolved) {
      throw StateError('Unexpected proof directory: $relative');
    }
  }
  return Directory(relative);
}

Future<void> _writePng(
    RenderRepaintBoundary layer, String name, double dpi) async {
  final dir = _proofFolder();
  if (!RegExp(r'^[a-zA-Z0-9_-]+$').hasMatch(name)) throw ArgumentError(name);
  final image = await layer.toImage(pixelRatio: dpi);
  try {
    final png = (await image.toByteData(format: ui.ImageByteFormat.png))!;
    for (var i = 1; i <= 100; i++) {
      final suffix = i == 1 ? '' : '-$i';
      final file = File('${dir.path}/$name$suffix.png');
      if (FileSystemEntity.typeSync(file.path, followLinks: false) !=
          FileSystemEntityType.notFound) continue;
      file.createSync(exclusive: true);
      file.writeAsBytesSync(
          png.buffer.asUint8List(png.offsetInBytes, png.lengthInBytes));
      return;
    }
    throw StateError('No unused file name for $name.');
  } finally {
    image.dispose();
  }
}
