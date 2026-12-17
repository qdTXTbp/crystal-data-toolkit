import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/preprocessing_compare.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class CompareApi extends Api {
  CompareApi() : super('http://localhost');
  Map? saved;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    expect(path, '/api/desktop/project/analyze');
    saved = body;
    return <String, dynamic>{'id': 'comparison'};
  }
}

Map plan(int version,
        {String asset = 'source',
        int channel = 0,
        int derivative = 0,
        String norm = 'none'}) =>
    {
      'id': 'r$version',
      'asset': asset,
      'operation': 'preprocess',
      'params': {
        'channel': channel,
        'smooth': 'none',
        'spikes': 'mark',
        'sigma': 8,
        'derivative': derivative,
        'baseline': 'linear',
        'step': 0,
        'normalize': norm,
        'provenance': {'version': version, 'output_sha256': 'sha$version'}
      }
    };

void main() {
  testWidgets(
      'same-source comparison, unit and derivative guards, saved versions',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1100, 900));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = CompareApi();
    final history = [
      plan(1),
      plan(2, norm: 'max'),
      plan(3, derivative: 1),
      plan(4, asset: 'other'),
      plan(5, channel: 1)
    ];
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Builder(
                builder: (ctx) => TextButton(
                    onPressed: () => showDialog<Map<String, dynamic>>(
                        context: ctx,
                        builder: (_) => ProcessingCompareDialog(
                            api: api,
                            project: 'p',
                            asset: const {'id': 'source', 'name': 'demo'},
                            record: history[0],
                            history: history)),
                    child: const Text('open'))))));
    Future<void> tap(String name) async {
      await t.tap(find.textContaining(name).first);
      await t.pumpAndSettle();
    }

    bool enabled() =>
        t.widget<FilledButton>(find.byType(FilledButton)).onPressed != null;
    await tap('open');
    expect(find.textContaining('v4 ·'), findsNothing);
    expect(find.textContaining('v5 ·'), findsNothing);
    expect(enabled(), isFalse);
    await tap('v2 ·');
    expect(find.textContaining('归一化方式不一致'), findsOneWidget);
    expect(enabled(), isFalse);
    await tap('仅比较形状');
    expect(enabled(), isTrue);
    await tap('v3 ·');
    expect(enabled(), isFalse);
    await tap('v3 ·');
    await tap('保存对照图');
    expect(api.saved!['operation'], 'spectral_stats');
    expect(api.saved!['options'], {
      'channel': 0,
      'mode': 'methods',
      'display': 'shape',
      'versions': [
        for (int n = 1; n <= 2; n++)
          {'id': 'r$n', 'version': n, 'output_sha256': 'sha$n'}
      ]
    });
  });
}
