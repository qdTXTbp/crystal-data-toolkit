import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/cell_refinement.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class CellApi extends Api {
  CellApi() : super('http://localhost');
  final calls = <Map>[];
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    calls.add({'path': path, ...body});
    return <String, dynamic>{
      'id': 'result',
      'data': {
        'summary': 'Cubic',
        'warnings': ['experimental'],
        'rows': [],
        'cell_refinement': {
          'parameters': [
            {'参数': 'a', '值': 5.0, '标准不确定度': .001, '状态': '精修', '单位': 'Å'}
          ],
          'iterations': 2,
          'dof': 4,
          'condition': 2.0
        }
      }
    };
  }
}

void main() {
  for (final fromTable in [false, true]) {
    testWidgets(
        'preview, edit, archive from ${fromTable ? "table" : "indexed lines"}',
        (t) async {
      await t.binding.setSurfaceSize(const Size(1200, 940));
      addTearDown(() => t.binding.setSurfaceSize(null));
      final api = CellApi();
      final source = {
        'id': 'src',
        'params': {
          'instrument': {'wavelength': 1.54, 'zero': 0}
        },
        'data': {
          'multiphase': {
            'phases': [
              {
                'name': 'Si',
                'cell': [5, 5, 5, 90, 90, 90]
              }
            ]
          },
          'rows': [
            for (int i = 1; i < 5; i++)
              {
                '相号': 1,
                '反射号': i,
                'hkl': '$i 0 0',
                '实测 2θ (°)': 20 * i,
                '状态': i == 4 ? '多解' : '候选'
              }
          ]
        }
      };
      Map? result;
      await t.pumpWidget(MaterialApp(
          home: Scaffold(
              body: Builder(
                  builder: (ctx) => TextButton(
                      onPressed: () async {
                        result = await showDialog<Map>(
                            context: ctx,
                            builder: (_) => CellRefineDialog(
                                api: api,
                                asset: const {'id': 'a', 'name': 'demo.csv'},
                                source: fromTable ? null : source,
                                project: 'p'));
                      },
                      child: const Text('open'))))));
      Future<void> tap(String label) async {
        final finder = label == '选择晶系及轴设置'
            ? find.widgetWithText(DropdownButton<String>, label)
            : find.text(label).last;
        await t.ensureVisible(finder);
        await t.pumpAndSettle();
        await t.tap(finder);
        await t.pumpAndSettle();
      }

      await tap('open');
      await tap('选择晶系及轴设置');
      await tap('立方');
      if (fromTable) {
        await t.enterText(find.byType(TextFormField).at(1), '1.54');
      } else {
        await tap('选中全部候选');
        expect(find.text('已选 3 / 3'), findsOneWidget);
      }
      await tap('预览精修');
      expect(api.calls.first['path'], endsWith('/crystallography/refine'));
      expect(find.text('Cubic'), findsOneWidget);
      await tap('联合拟合零点偏移');
      expect(find.text('Cubic'), findsNothing);
      expect(
          t
              .widget<FilledButton>(find.widgetWithText(FilledButton, '归档精修结果'))
              .onPressed,
          isNull);
      await tap('预览精修');
      await tap('归档精修结果');
      expect(result?['id'], 'result');
      final call = api.calls.last;
      expect(call['path'], endsWith('/project/analyze'));
      expect(call['options']['fit_zero'], isTrue);
      if (fromTable) {
        expect(call['options']['columns'], [1, 2, 3, 4]);
        expect(call['options']['wavelength'], 1.54);
      } else {
        expect(call['parent'], 'src');
        expect(call['options']['reflections'], [1, 2, 3]);
      }
    });
  }
}
