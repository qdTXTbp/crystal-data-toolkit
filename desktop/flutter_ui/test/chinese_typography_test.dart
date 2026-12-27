// Optional proof sheets: flutter test --no-pub --dart-define=CAPTURE_ZH522=true
// test/chinese_typography_test.dart. No output is written on a normal test run.
import 'dart:io';
import 'dart:ui' as ui;

import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/command_icons.dart';
import 'package:crystal_ui/ui/studio_controls.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

const _capture = bool.fromEnvironment('CAPTURE_ZH522');
const _sheet = Key('type-specimen');
const _phrases = '角度   三点夹角   二面角   有向二面角   占位率';
const _units = 'α β γ   Å   μm   cm⁻¹   2θ   ×   −';
const _reference = ('Microsoft YaHei UI', FontWeight.w400, 'msyh.ttc');
const _faces = [
  (Dim.font, FontWeight.w400, 'CrystalSansSC-Regular.ttf'),
  (Dim.font, FontWeight.w600, 'CrystalSansSC-SemiBold.ttf'),
  (Dim.font, FontWeight.w700, 'CrystalSansSC-Bold.ttf'),
  (Dim.printFont, FontWeight.w400, 'CrystalSerifSC-Regular.ttf'),
  (Dim.printFont, FontWeight.w700, 'CrystalSerifSC-Bold.ttf'),
];

/// Flutter's font loader selects the first face in a collection. Windows
/// ships Microsoft YaHei UI *after* Microsoft YaHei, and Cambria Math after
/// Cambria. Find the named face and put its offset first in the memory copy.
/// No font bytes or modified collections are written to disk.
Future<bool> _windowsFace(String filename, String family) async {
  final windows = Platform.environment['SystemRoot'];
  if (!Platform.isWindows || windows == null) return false;
  final file = File('$windows/Fonts/$filename');
  if (!file.existsSync()) return false;
  final bytes = ByteData.sublistView(await file.readAsBytes());
  if (bytes.getUint32(0) != 0x74746366) return false; // ttcf
  bool matches(int face) {
    for (var i = 0; i < bytes.getUint16(face + 4); i++) {
      final table = face + 12 + 16 * i;
      if (bytes.getUint32(table) != 0x6e616d65) continue; // name
      final names = bytes.getUint32(table + 8);
      final strings = names + bytes.getUint16(names + 4);
      for (var j = 0; j < bytes.getUint16(names + 2); j++) {
        final entry = names + 6 + j * 12;
        if (bytes.getUint16(entry) != 3 ||
            bytes.getUint16(entry + 6) != 1 ||
            bytes.getUint16(entry + 8) != family.length * 2) continue;
        final start = strings + bytes.getUint16(entry + 10);
        if (String.fromCharCodes([
              for (var k = 0; k < family.length; k++)
                bytes.getUint16(start + 2 * k)
            ]) ==
            family) return true;
      }
    }
    return false;
  }

  for (var i = 0; i < bytes.getUint32(8); i++) {
    final slot = 12 + i * 4;
    final face = bytes.getUint32(slot);
    if (!matches(face)) continue;
    bytes.setUint32(slot, bytes.getUint32(12));
    bytes.setUint32(12, face);
    await (FontLoader(family)..addFont(Future.value(bytes))).load();
    return true;
  }
  return false;
}

Future<({bool reference, bool math})> _loadFonts() async {
  for (final family in [Dim.font, Dim.printFont, 'Crystal Science']) {
    final loader = FontLoader(family);
    for (final (name, _, file) in _faces) {
      if (name == family) loader.addFont(rootBundle.load('assets/fonts/$file'));
    }
    if (family == 'Crystal Science') {
      loader.addFont(rootBundle.load('assets/fonts/CrystalScience.ttf'));
    }
    await loader.load();
  }
  final reference =
      _capture && await _windowsFace(_reference.$3, _reference.$1);
  final math = await _windowsFace('cambria.ttc', 'Cambria Math');
  return (reference: reference, math: math);
}

Widget _columns(Widget family, Widget glyph, Widget words, Widget units) =>
    Row(children: [
      Expanded(flex: 24, child: family),
      Expanded(flex: 14, child: Center(child: glyph)),
      Expanded(flex: 35, child: words),
      Expanded(flex: 27, child: units),
    ]);

Widget _specimen(BuildContext context, Tok tok, bool hasReference, bool math) {
  final locale = Localizations.localeOf(context);
  final en = locale == DesktopLocale.english;
  final dark = Theme.of(context).brightness == Brightness.dark;
  final percent = (MediaQuery.devicePixelRatioOf(context) * 100).round();
  String tr(String zh, String english) => en ? english : zh;
  final info = studioActionText.copyWith(color: tok.dim, fontSize: 12);
  final theme = dark ? tr('深色', 'Dark') : tr('浅色', 'Light');
  final glyphHeight = MediaQuery.textScalerOf(context).scale(80);
  Widget row((String, FontWeight, String) face) {
    final (family, weight, asset) = face;
    final active = weight == FontWeight.w600;
    final description = face == _reference
        ? tr('系统参考', 'System reference')
        : active
            ? tr('工具栏', 'Toolbar')
            : family == Dim.font
                ? tr('界面', 'Interface')
                : tr('出版', 'Publication');
    final sample = studioActionText.copyWith(
        fontFamily: family, fontWeight: weight, color: tok.text);
    return DecoratedBox(
      decoration: BoxDecoration(
          color: active ? tok.accentBg : tok.panel,
          border: Border(top: BorderSide(color: tok.line))),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 3),
        child: _columns(
          Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(family,
                style: studioActionText.copyWith(
                    color: active ? tok.accent : tok.text, fontSize: 15)),
            const SizedBox(height: 4),
            Text('$description  ·  ${weight.value}', style: info),
          ]),
          RepaintBoundary(
              key: ValueKey(asset),
              child: SizedBox(
                  width: double.infinity,
                  height: glyphHeight,
                  child: Center(
                      child: Text('角', style: sample.copyWith(fontSize: 52))))),
          Text(_phrases, style: sample),
          Text(_units, style: sample.copyWith(fontSize: 16)),
        ),
      ),
    );
  }

  return RepaintBoundary(
      key: _sheet,
      child: Material(
          color: tok.panel,
          child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Padding(
                    padding: const EdgeInsets.fromLTRB(24, 22, 24, 18),
                    child: Row(children: [
                      Icon(commandIcon('crystal'), color: tok.accent, size: 30),
                      const SizedBox(width: 12),
                      Expanded(
                          child: Text(
                              tr('简体中文字形与科学符号',
                                  'Chinese glyphs and scientific symbols'),
                              style: studioActionText.copyWith(
                                  color: tok.text,
                                  fontWeight: FontWeight.w700,
                                  fontSize: 22))),
                      Text('5.2.2     $locale     $theme     $percent%',
                          style: info),
                    ])),
                ColoredBox(
                    color: tok.panel2,
                    child: Padding(
                        padding: const EdgeInsets.symmetric(
                            horizontal: 24, vertical: 9),
                        child: _columns(
                            Text(tr('字体与字重', 'Family and weight'), style: info),
                            Text(tr('字形  ·  52 px', 'Glyph  ·  52 px'),
                                style: info),
                            Text(
                                tr('测量标签  ·  13 px',
                                    'Measurement labels  ·  13 px'),
                                style: info),
                            Text(tr('科学符号  ·  16 px', 'Notation  ·  16 px'),
                                style: info)))),
                if (hasReference) row(_reference),
                for (final face in _faces) row(face),
                Divider(height: 1, color: tok.line),
                Padding(
                    padding: const EdgeInsets.symmetric(
                        horizontal: 24, vertical: 13),
                    child: Wrap(
                        spacing: 10,
                        runSpacing: 5,
                        crossAxisAlignment: WrapCrossAlignment.center,
                        children: [
                          Text(
                              tr('实际工具栏  ·  13 px  /  600',
                                  'Toolbar  ·  13 px  /  600'),
                              style: info),
                          StudioAction(
                              tr('距离', 'Distance'), scienceDistance, () {}),
                          StudioAction(tr('三点夹角', 'Three-point angle'),
                              scienceAngle, () {},
                              selected: true),
                          StudioAction(tr('有向二面角', 'Signed dihedral'),
                              scienceTorsion, () {}),
                          StudioAction(tr('占位率', 'Occupancy'),
                              commandIcon('sites'), () {}),
                        ])),
                ColoredBox(
                    color: tok.panel2,
                    child: Padding(
                      padding: const EdgeInsets.symmetric(
                          horizontal: 24, vertical: 11),
                      child: Text(
                          [
                            if (hasReference)
                              tr('系统参考按本机 Windows 字体重绘。',
                                  'System reference rendered with local Windows fonts.'),
                            if (math)
                              tr('上标负号由 Cambria Math 补齐。',
                                  'Cambria Math supplies the superscript minus.'),
                          ].join('  '),
                          style: info.copyWith(fontWeight: FontWeight.w400)),
                    )),
              ])));
}

/// Only create new PNGs below this package's real build/zh522 directory.
/// Reject redirected parents. A rerun leaves prior samples untouched.
Directory _proofFolder() {
  final separator = Platform.pathSeparator;
  var resolved = Directory.current.resolveSymbolicLinksSync();
  if (!resolved.endsWith('${separator}flutter_ui') ||
      !File('pubspec.yaml').readAsStringSync().startsWith('name: crystal_ui')) {
    throw StateError('Run the proof in the flutter_ui package.');
  }
  var relative = '';
  for (final segment in ['build', 'zh522']) {
    relative = relative.isEmpty ? segment : '$relative/$segment';
    resolved += '$separator$segment';
    final dir = Directory(relative);
    if (FileSystemEntity.typeSync(relative, followLinks: false) ==
        FileSystemEntityType.notFound) dir.createSync();
    if (FileSystemEntity.typeSync(relative, followLinks: false) !=
            FileSystemEntityType.directory ||
        dir.resolveSymbolicLinksSync() != resolved) {
      throw StateError('Unexpected proof directory: $relative');
    }
  }
  return Directory(relative);
}

Future<void> _save(RenderRepaintBoundary layer, Locale locale,
    Brightness brightness, int percent) async {
  final folder = _proofFolder();
  final name = 'typography-$locale-${brightness.name}-$percent';
  final image = await layer.toImage(pixelRatio: percent / 100);
  try {
    final png = (await image.toByteData(format: ui.ImageByteFormat.png))!;
    for (var i = 1; i <= 100; i++) {
      final suffix = i == 1 ? '' : '-$i';
      final file = File('${folder.path}/$name$suffix.png');
      if (FileSystemEntity.typeSync(file.path, followLinks: false) !=
          FileSystemEntityType.notFound) continue;
      file.createSync(exclusive: true);
      file.writeAsBytesSync(
          png.buffer.asUint8List(png.offsetInBytes, png.lengthInBytes));
      return;
    }
    throw StateError('No unused output name for $name.');
  } finally {
    image.dispose();
  }
}

/// Measure alpha on isolated glyph layers, excluding the row background.
/// A blank glyph, clipped stroke or three identical fallback weights fails.
Future<int> _ink(RenderRepaintBoundary layer) async {
  final image = await layer.toImage();
  try {
    final rgba = (await image.toByteData(format: ui.ImageByteFormat.rawRgba))!;
    var sum = 0;
    for (var y = 0; y < image.height; y++) {
      for (var x = 0; x < image.width; x++) {
        final alpha = rgba.getUint8(4 * (y * image.width + x) + 3);
        if (alpha == 0) continue;
        if (x == 0 || y == 0 || x == image.width - 1 || y == image.height - 1) {
          throw StateError('An angle glyph touches the edge of its cell.');
        }
        sum += alpha;
      }
    }
    return sum;
  } finally {
    image.dispose();
  }
}

void main() {
  test('all three desktop entry points share localization and typography', () {
    const entries = [
      'lib/main.dart',
      'lib/ui/crystal_window_view.dart',
      'lib/ui/tool_window_view.dart'
    ];
    final app = RegExp(r'\bMaterialApp\s*\(');
    for (final entry in entries) {
      final source = File(entry).readAsStringSync();
      expect(app.allMatches(source), hasLength(1), reason: entry);
      final options = source.split(app).last.split(RegExp(r'\bhome\s*:')).first;
      for (final option in [
        r'locale:\s*DesktopLocale\.resolve\(',
        r'supportedLocales:\s*DesktopLocale\.supported\b',
        r'localizationsDelegates:\s*DesktopLocale\.delegates\b',
        r'theme:\s*buildTheme\(',
      ]) {
        expect(options, contains(RegExp(option)), reason: entry);
      }
    }
    expect(Dim.font, 'Crystal Sans SC');
    expect(Dim.printFont, 'Crystal Serif SC');
    expect(Dim.fallback, contains('Cambria Math'));
    expect(DesktopLocale.resolve(false), const Locale('zh', 'CN'));
    expect(DesktopLocale.resolve(true), const Locale('en', 'US'));
    expect(studioActionText.fontFamily, Dim.font);
    expect(studioActionText.fontWeight, FontWeight.w600);
    expect(studioActionText.fontSize, 13);
  });

  testWidgets('SC faces, measurement labels and toolbar at four display scales',
      (tester) async {
    final fonts = (await tester.runAsync(_loadFonts))!;
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.view.resetPhysicalSize);
    final sheet = find.byKey(_sheet);
    for (final locale in [DesktopLocale.chinese, DesktopLocale.english]) {
      for (final brightness in Brightness.values) {
        final tok = brightness == Brightness.dark ? Tok.dark : Tok.light;
        final theme = buildTheme(tok, brightness);
        for (final percent in [100, 125, 150, 200]) {
          // Exercise accessibility text size independently from Windows DPI.
          // Each snapshot uses the original 13 logical pixels, scaled once.
          for (final dpi in [true, if (percent > 100) false]) {
            final ratio = dpi ? percent / 100 : 1.0;
            final scale = dpi ? 1.0 : percent / 100;
            final tag = '$locale $brightness dpi=$ratio text=$scale';
            tester.view.devicePixelRatio = ratio;
            tester.view.physicalSize = Size(1120 * ratio, 1500 * ratio);
            await tester.pumpWidget(MaterialApp(
              key: ValueKey(tag),
              debugShowCheckedModeBanner: false,
              locale: locale,
              supportedLocales: DesktopLocale.supported,
              localizationsDelegates: DesktopLocale.delegates,
              theme: theme,
              home: Builder(
                  builder: (context) => MediaQuery(
                        data: MediaQuery.of(context)
                            .copyWith(textScaler: TextScaler.linear(scale)),
                        child: Align(
                            alignment: Alignment.topLeft,
                            child: Builder(
                                builder: (ctx) => _specimen(
                                    ctx, tok, fonts.reference, fonts.math))),
                      )),
            ));
            await tester.pumpAndSettle();
            expect(tester.takeException(), isNull, reason: tag);
            final context = tester.element(sheet);
            expect(Localizations.localeOf(context), locale, reason: tag);
            expect(
                Theme.of(context).textTheme.bodyMedium!.fontFamily, Dim.font);
            expect(MediaQuery.devicePixelRatioOf(context), ratio);
            expect(MediaQuery.textScalerOf(context).scale(13), 13 * scale);
            expect(find.text(_phrases), findsNWidgets(fonts.reference ? 6 : 5));
            expect(find.text(_units), findsNWidgets(fonts.reference ? 6 : 5));
            expect(find.byType(StudioAction), findsNWidgets(4));
            final paragraphs = tester.renderObjectList<RenderParagraph>(
                find.descendant(of: sheet, matching: find.byType(RichText)));
            for (final p in paragraphs) {
              expect(p.didExceedMaxLines, isFalse,
                  reason: '$tag ${p.text.toPlainText()}');
            }
            if (percent == 100 &&
                locale == DesktopLocale.chinese &&
                brightness == Brightness.light) {
              final ink = <int>[];
              for (final face in _faces) {
                final glyph = tester.renderObject<RenderRepaintBoundary>(
                    find.byKey(ValueKey(face.$3)));
                ink.add((await tester.runAsync(() => _ink(glyph)))!);
              }
              expect(ink.every((n) => n > 64 * 255), isTrue, reason: '$ink');
              expect(ink[0], lessThan(ink[1]), reason: '$ink');
              expect(ink[1], lessThan(ink[2]), reason: '$ink');
              expect(ink[3], lessThan(ink[4]), reason: '$ink');
            }
            if (_capture && dpi) {
              final layer = tester.renderObject<RenderRepaintBoundary>(sheet);
              await tester
                  .runAsync(() => _save(layer, locale, brightness, percent));
              expect(tester.takeException(), isNull, reason: tag);
            }
          }
        }
      }
    }
    await tester.pumpWidget(const SizedBox.shrink());
  });
}
