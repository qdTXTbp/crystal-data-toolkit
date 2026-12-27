import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/curve_import.dart';
import 'package:crystal_ui/ui/projects.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'workflow_import_test.dart' show ImportApi;

class _Dat extends Api {
  _Dat(this.multi) : super('http://localhost');
  final bool multi;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    expect(path, '/api/desktop/project/check');
    return <String, dynamic>{
      'name': '透过率%T.dat',
      'sha256': 'test',
      'mapping': {
        'header': ['', '', if (multi) ''],
        'x_column': 1,
        'y_columns': body['mapping']?['y_columns'] ?? [2, if (multi) 3],
      },
      'axis': 'nm',
      'rows': [
        [
          1,
          ['500', '0.75', if (multi) '0.83']
        ]
      ],
      'quality': {'points': 1, 'direction': 'ascending'}
    };
  }
}

final _unit = find.byKey(const ValueKey('intensity_unit'));
Future<void> _tap(WidgetTester t, Finder f) async {
  await t.ensureVisible(f);
  await t.tap(f);
  await t.pumpAndSettle();
}

Future<Map? Function()> _open(WidgetTester t,
    {String kind = 'uvvis', bool multi = false}) async {
  final api = _Dat(multi);
  addTearDown(api.close);
  await t.binding.setSurfaceSize(const Size(560, 720));
  addTearDown(() => t.binding.setSurfaceSize(null));
  Map? result;
  await t.pumpWidget(MaterialApp(
      home: Scaffold(
          body: Builder(
              builder: (context) => TextButton(
                  onPressed: () async {
                    result = await showDialog<Map>(
                        context: context,
                        builder: (_) => CurveImportDialog(
                            api: api,
                            path: '透过率%T.dat',
                            kind: kind,
                            count: 1,
                            projectName: '合成测试'));
                  },
                  child: const Text('start'))))));
  await _tap(t, find.text('start'));
  return () => result;
}

void main() {
  for (final unit in ['%R', '%T', 'fraction', 'A']) {
    testWidgets('无表头 DAT 不推断单位，明确选择 $unit 后归档', (t) async {
      final result = await _open(t);
      expect(
          t
              .widget<TextField>(
                  find.descendant(of: _unit, matching: find.byType(TextField)))
              .controller!
              .text,
          isEmpty);
      expect(find.textContaining(reflectionWarning), findsOneWidget);
      await _tap(t, find.textContaining(unit == 'fraction' ? 'T · 透过率（0–1）' : '$unit · '));
      await _tap(t, find.text('确认单位并导入'));
      expect(result()!['conditions'], {'intensity_unit': unit});
    });
  }
  testWidgets('红外单位可手填、快捷修改或清空', (t) async {
    final result = await _open(t, kind: 'ir');
    await t.enterText(_unit, 'custom');
    await _tap(t, find.textContaining('%R · '));
    await _tap(t, find.byTooltip('清空强度单位'));
    await _tap(t, find.text('确认单位并导入'));
    expect(result()!['conditions'], isNot(contains('intensity_unit')));
  });
  testWidgets('多通道仅留空或手填，恢复多选时撤回临时单通道快捷值', (t) async {
    final result = await _open(t, multi: true);
    expect(find.textContaining('多通道共用'), findsOneWidget);
    expect(find.textContaining('%R · '), findsNothing);
    await t.enterText(_unit, ' custom ');
    final third = find.widgetWithText(FilterChip, '第 3 列 · 未命名');
    await _tap(t, third);
    await _tap(t, find.textContaining('%R · '));
    await _tap(t, third);
    await _tap(t, find.text('确认单位并导入'));
    expect(result()!['conditions'], {'intensity_unit': 'custom'});
    expect(result()!['mapping']['y_columns'], [2, 3]);
  });
  testWidgets('非光学透射测量保留原始手填入口', (t) async {
    final result = await _open(t, kind: 'raman');
    expect(find.textContaining('%R · '), findsNothing);
    expect(find.textContaining('表头未注明强度单位'), findsOneWidget);
    await _tap(t, find.text('测量条件 · 空白表示未知'));
    await t.enterText(_unit, 'counts');
    await _tap(t, find.text('确认单位并导入'));
    expect(result()!['conditions'], {'intensity_unit': 'counts'});
  });
  test('混合通道只拦截标明的反射率，不使用文件名或裸字母', () {
    final asset = {
      'kind': 'uvvis',
      'name': '反射率.dat',
      'metadata': {
        'channels': ['R', 'sample (％R)', '%T']
      }
    };
    expect(isReflectanceSource(asset), isFalse);
    expect(isReflectanceSource(asset, channel: 0), isFalse);
    expect(isReflectanceSource(asset, channel: 1), isTrue);
    expect(isReflectanceSource(asset, channel: 2), isFalse);
  });
  test('核对反射表头，保留其他通道', () {
    for (final label in [
      'R (%)',
      'R / %',
      'Reflectivity',
      'reflection',
      'specR',
      '反射率（％）'
    ]) {
      final asset = {
        'kind': 'uvvis',
        'metadata': {
          'channels': [label, 'Transmission (%)']
        }
      };
      expect(isReflectanceSource(asset, channel: 0), isTrue, reason: label);
      expect(isReflectanceSource(asset, channel: 1), isFalse);
      expect(isReflectanceSource(asset), isFalse);
    }
  });
  testWidgets('确认 %R 的原件在项目面板禁用透射色度与吸光度', (t) async {
    await t.binding.setSurfaceSize(const Size(1600, 1200));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = ImportApi();
    addTearDown(api.close);
    api.files.add({
      'id': 'data-1',
      'name': 'synthetic.dat',
      'kind': 'uvvis',
      'sha256': 'a' * 64,
      'metadata': <String, dynamic>{
        'channels': ['Y'],
        'axis': 'nm',
        'conditions': {'intensity_unit': '%R'}
      }
    });
    await t.pumpWidget(
        MaterialApp(home: Scaffold(body: ProjectsDialog(api: api))));
    await t.pumpAndSettle();
    expect(find.text(reflectionWarning), findsOneWidget);
    expect(
        t
            .widget<OutlinedButton>(
                find.widgetWithText(OutlinedButton, 'CIE 透射色度'))
            .onPressed,
        isNull);
    await _tap(t, find.byTooltip('分析并记录'));
    expect(
        t
            .widget<PopupMenuItem<String>>(
                find.widgetWithText(PopupMenuItem<String>, '吸光度换算'))
            .enabled,
        isFalse);
  });
}
