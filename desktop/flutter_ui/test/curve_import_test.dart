import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/curve_import.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class CheckApi extends Api {
  CheckApi() : super('http://localhost');
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> payload) async {
    expect(path, '/api/desktop/project/check');
    final ys = payload['mapping']?['y_columns'] ?? [2, 3];
    return {
      'mapping': {
        'header': ['X', 'A', 'B'],
        'x_column': 1,
        'y_columns': ys
      },
      'name': 'sample.csv',
      'sha256': 'abc',
      'axis': '波数 (cm⁻¹)',
      'rows': [
        [
          2,
          ['900', '1', '']
        ],
        [
          3,
          ['800', '2', '4']
        ],
        [
          4,
          ['700', '3', '5']
        ]
      ],
      if (ys.contains(3))
        'error': '第 2 行第 3 列缺失测量值'
      else
        'quality': {'points': 3, 'direction': 'descending'},
    };
  }
}

void main() {
  for (final width in [480.0, 1280.0]) {
    testWidgets('Check, exclude and confirm at $width', (tester) async {
      await tester.binding.setSurfaceSize(Size(width, 600));
      addTearDown(() => tester.binding.setSurfaceSize(null));
      Map? result;
      await tester.pumpWidget(MaterialApp(
          home: Scaffold(
              body: Builder(
                  builder: (context) => TextButton(
                      onPressed: () async {
                        result = await showDialog<Map>(
                            context: context,
                            builder: (_) => CurveImportDialog(
                                api: CheckApi(),
                                path: 'sample.csv',
                                kind: 'ir',
                                count: 2,
                                projectName: 'A'));
                      },
                      child: const Text('start'))))));
      await tester.tap(find.text('start'));
      await tester.pumpAndSettle();
      expect(tester.widget<FilledButton>(find.byType(FilledButton)).onPressed,
          isNull);
      expect(find.textContaining('缺失测量值'), findsOneWidget);
      await tester.tap(find.text('第 3 列 · B'));
      await tester.pumpAndSettle();
      expect(find.textContaining('降序采集'), findsOneWidget);
      await tester.tap(find.text('确认单位并导入'));
      await tester.pumpAndSettle();
      expect(result!['mapping']['y_columns'], [2]);
      expect(result!['sha256'], 'abc');
      expect(tester.takeException(), isNull);
    });
  }
}
