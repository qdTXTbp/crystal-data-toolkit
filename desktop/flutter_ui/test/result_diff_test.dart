import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/result_diff.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

Map<String, dynamic> record(int n,
        {String asset = 'a', String method = 'fit'}) =>
    {
      'id': 'r$n',
      'asset': asset,
      'operation': method,
      'project': 'p',
      'created': 'time$n',
      'params': {
        'provenance': {'version': n, 'output_sha256': 'hash', 'parent': 'r2'}
      }
    };

class DiffApi extends Api {
  DiffApi() : super('http://localhost');
  Uri? uri;
  bool wrongId = false;
  @override
  Future<dynamic> getJson(String path) async {
    uri = Uri.parse(path);
    final base = uri!.queryParameters['compare']!;
    return {
      'current': {'id': wrongId ? 'other' : 'r3', 'version': 3},
      'baseline': {'id': base, 'version': int.parse(base.substring(1))},
      'rows': [
        {
          'group': '条件',
          'path': ['temperature_c'],
          'change': 'changed',
          'baseline': null,
          'current': 0
        },
        {
          'group': '参数',
          'path': ['threshold'],
          'change': 'same',
          'baseline': 1,
          'current': 1
        },
        {
          'group': '指标',
          'path': ['RMSE'],
          'change': 'added',
          'current': 0.125
        }
      ]
    };
  }
}

Future<void> open(WidgetTester tester, DiffApi api) async {
  await tester.binding.setSurfaceSize(const Size(1200, 980));
  addTearDown(() => tester.binding.setSurfaceSize(null));
  await tester.pumpWidget(MaterialApp(
      home: Scaffold(
          body: ResultDiffDialog(
              api: api,
              current: record(3),
              choices: [record(2), record(1)],
              labels: const {'threshold': '阈值'}))));
  await tester.pumpAndSettle();
}

void main() {
  test('同一原件同类历史，优先父版本并排除无来源记录', () {
    final choices = versionChoices(record(3), [
      record(1),
      record(2),
      record(3),
      record(4, method: 'peaks'),
      record(5, asset: 'b'),
      record(6)..remove('params')
    ]);
    expect(choices.map((r) => r['id']), ['r2', 'r1']);
    expect(versionChoices(record(3)..remove('params'), [record(2)]), isEmpty);
  });
  testWidgets('分列显示基线及当前，未记录、空值与零分开；按组和变化筛选', (tester) async {
    final api = DiffApi();
    await open(tester, api);
    expect(api.uri!.path, '/api/desktop/project/result');
    expect(
        api.uri!.queryParameters, {'id': 'p', 'result': 'r3', 'compare': 'r2'});
    expect(find.text('基线 v2'), findsOneWidget);
    expect(find.text('当前 v3'), findsOneWidget);
    expect(tester.getCenter(find.text('空值')).dx,
        lessThan(tester.getCenter(find.text('0')).dx));
    expect(find.text('未记录'), findsOneWidget);
    expect(find.text('1'), findsNWidgets(2));
    await tester.tap(find.text('仅看差异'));
    await tester.pumpAndSettle();
    expect(find.text('1'), findsNothing);
    await tester.tap(find.text('指标'));
    await tester.pumpAndSettle();
    expect(find.text('空值'), findsNothing);
    expect(find.text('0.125'), findsOneWidget);
    await tester.tap(find.byType(DropdownButton<String>));
    await tester.pumpAndSettle();
    await tester.tap(find.text('基线 v1 · time1').last);
    await tester.pumpAndSettle();
    expect(api.uri!.queryParameters['compare'], 'r1');
    expect(find.text('基线 v1'), findsOneWidget);
  });
  testWidgets('不显示来源不一致的对照内容，可重试', (tester) async {
    final api = DiffApi()..wrongId = true;
    await open(tester, api);
    expect(find.text('0.125'), findsNothing);
    expect(find.textContaining('对比记录已变化'), findsOneWidget);
    api.wrongId = false;
    await tester.tap(find.text('重试'));
    await tester.pumpAndSettle();
    expect(find.text('0.125'), findsOneWidget);
  });
}
