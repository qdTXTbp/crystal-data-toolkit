import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/preprocessing.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class PrepApi extends Api {
  PrepApi() : super('http://localhost');
  int calls = 0;
  Map? last;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    expect(path, '/api/desktop/spectroscopy/preview');
    expect(body['asset'], 'a');
    calls++;
    last = body['options'];
    final review = last?['spike_review'];
    final picked = (review?['repair'] as List?)?.isNotEmpty ?? false;
    return {
      'options': body['options'],
      'summary': '11 个测点',
      'warnings': ['请核查候选'],
      'count': review == null ? 0 : 1,
      'candidates': [
        if (review != null)
          {
            'x': 3,
            'before': 92,
            'after': picked ? 4 : 92,
            'repaired': picked,
            'selectable': true
          }
      ],
      'image':
          'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAAC0lEQVR42mNkAAIAAAoAAv/lPAAAAABJRU5ErkJggg=='
    };
  }
}

void main() {
  testWidgets(
      'preview required for current settings, and previous channel retained',
      (tester) async {
    await tester.binding.setSurfaceSize(const Size(1360, 960));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    final api = PrepApi();
    Map? result;
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Builder(
                builder: (ctx) => TextButton(
                    onPressed: () async {
                      result = await showDialog<Map>(
                          context: ctx,
                          builder: (_) => PreprocessDialog(
                                  api: api,
                                  project: 'p',
                                  asset: const {
                                    'id': 'a',
                                    'kind': 'ir',
                                    'metadata': {
                                      'channels': ['A', 'B']
                                    }
                                  },
                                  previous: const {
                                    'channel': 1,
                                    'spikes': 'repair'
                                  }));
                    },
                    child: const Text('Open'))))));
    Future<void> tap(String name) async {
      await tester.tap(find.text(name));
      await tester.pumpAndSettle();
    }

    await tap('Open');
    bool enabled() =>
        tester.widget<FilledButton>(find.byType(FilledButton)).onPressed !=
        null;
    expect(enabled(), false);
    await tap('预览处理');
    expect(find.textContaining('请核查候选'), findsOneWidget);
    expect(enabled(), true);
    await tester.enterText(find.byKey(const ValueKey('step')), '0.25');
    await tester.pumpAndSettle();
    expect(enabled(), false);
    await tap('预览处理');
    await tap('保存为新结果');
    expect(api.calls, 2);
    expect(result?['channel'], 1);
    expect(result?['step'], .25);
    expect(result?['spikes'], 'repair');
  });

  testWidgets('manual picks invalidate preview and reset when detector changes',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1360, 960));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = PrepApi();
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: PreprocessDialog(api: api, project: 'p', asset: const {
      'id': 'a',
      'kind': 'raman',
      'sha256': 'source',
      'metadata': {
        'channels': ['A']
      }
    }, previous: const {
      'spikes': 'repair',
      'spike_review': {
        'sha256': 'source',
        'channel': 0,
        'sigma': 8,
        'repair': [
          {'x': 3, 'before': 92}
        ]
      }
    }))));
    Future<void> tap(String text) async {
      final target = find.text(text);
      await t.ensureVisible(target);
      await t.tap(target);
      await t.pumpAndSettle();
    }

    bool enabled() =>
        t.widget<FilledButton>(find.byType(FilledButton)).onPressed != null;
    await tap('预览处理');
    expect(find.textContaining('已插值'), findsOneWidget);
    expect(enabled(), isTrue);
    await tap('X = 3');
    expect(enabled(), isFalse);
    expect(find.textContaining('勾选已变化'), findsOneWidget);
    await tap('预览处理');
    expect(api.last!['spike_review']['repair'], isEmpty);
    expect(find.textContaining('保留原值'), findsWidgets);
    await tap('X = 3');
    expect(enabled(), isFalse);
    await tap('预览处理');
    expect(api.last!['spike_review']['repair'], [
      {'x': 3, 'before': 92}
    ]);
    await t.enterText(find.byKey(const ValueKey('sigma')), '9');
    await t.pumpAndSettle();
    expect(enabled(), isFalse);
    await tap('预览处理');
    expect(api.last!['spike_review'],
        {'sha256': 'source', 'channel': 0, 'sigma': 9, 'repair': []});
  });
}
