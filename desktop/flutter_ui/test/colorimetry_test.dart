import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/colorimetry.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class ColorApi extends Api {
  ColorApi() : super('http://localhost');
  final calls = <Map>[];
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    calls.add({'path': path, ...body});
    if (path == colorPath)
      return {
        'params': {
          ...body['options'],
          'references': [
            {'file': 'CIE', 'doi': 'test'}
          ]
        },
        'data': {
          'warnings': ['demo'],
          'summary': 'D65 · 2°',
          'rows': [
            {'L*': 76.069}
          ]
        }
      };
    return <String, dynamic>{'id': 'new'};
  }
}

void main() {
  testWidgets(
      'colorimetry requires conditions, edit cancels preview and reconfirms',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1050, 850));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = ColorApi();
    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
        home: Scaffold(
            body: Builder(
                builder: (context) => TextButton(
                    onPressed: () => showDialog<Map<String, dynamic>>(
                        context: context,
                        builder: (_) => ColorimetryDialog(
                                api: api,
                                project: 'p',
                                asset: const {
                                  'name': 'transmission',
                                  'id': 'a',
                                  'metadata': {
                                    'channels': ['%T'],
                                    'range': [360, 830],
                                    'conditions': {'path_mm': 1}
                                  }
                                })),
                    child: const Text('open'))))));
    Future<void> tap(String title) async {
      final f = find.text(title).last;
      await t.ensureVisible(f);
      await t.pumpAndSettle();
      await t.tap(f);
      await t.pumpAndSettle();
    }

    await tap('open');
    expect(
        t
            .widget<OutlinedButton>(find.widgetWithText(OutlinedButton, '预览色度'))
            .onPressed,
        isNull);
    for (final s in [
      '透过率单位',
      '透过率 %T（0–100）',
      '标准光源',
      'D65',
      '标准观察者',
      'CIE 1931 · 2°',
      '积分波段',
      '360–830 nm · 全波段'
    ]) {
      await tap(s);
    }
    const confirm = '已核对波长、透过率与参比条件，已排除发光贡献';
    await tap(confirm);
    await tap('预览色度');
    expect(api.calls.single['options']['observer'], '2');
    expect(find.text('D65 · 2°'), findsOneWidget);
    await tap('D65');
    await tap('D50');
    expect(
        t
            .widget<FilledButton>(find.widgetWithText(FilledButton, '归档色度'))
            .onPressed,
        isNull);
    expect(
        t
            .widget<OutlinedButton>(find.widgetWithText(OutlinedButton, '预览色度'))
            .onPressed,
        isNull);
    await tap(confirm);
    await tap('预览色度');
    await tap('归档色度');
    expect(api.calls.last['options']['illuminant'], 'D50');
    expect(api.calls.last['operation'], colorOp);
    expect(api.calls.last['options']['references'].length, 1);
  });
}
