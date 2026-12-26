import 'package:crystal_ui/ui/output_history.dart';
import 'package:crystal_ui/ui/spectrum_document.dart';
import 'package:crystal_ui/ui/spectrum_view.dart';
import 'package:flutter_test/flutter_test.dart';
import 'studio_workflow_test.dart' show StudioApi, start, click;

class _HistoryApi extends StudioApi {
  Map? source;
  bool changed = false;
  @override
  Future<dynamic> postJson(String path, JsonMap p) async {
    if (path != outputPath) {
      final v = await super.postJson(path, p);
      if (p['action'] == 'read' && p['asset'] == 'a') source = v['source'];
      return v;
    }
    if (p['action'] == 'list') {
      return {
        'items': [
          {
            'id': 'raw',
            'created': '2026',
            'kind': 'spectrum_svg',
            'filename': 'chosen.svg',
            'results': [],
            'sha256': 'a' * 64
          }
        ]
      };
    }
    return {
      'status': changed ? 'changed' : 'verified',
      'path': 'example',
      'actual': 'c' * 64,
      'spectrum': {
        'range': [404.125, 472.5],
        'points': 68,
        'result': null,
        'source': source
      }
    };
  }
}

Future<void> locate(WidgetTester t) async {
  await t.tap(find.text('导出历史'));
  await t.pumpAndSettle();
  await t.tap(find.textContaining('chosen.svg'));
  await t.pumpAndSettle();
  expect(find.textContaining('0 条记录'), findsNothing);
  await click(t, 'output-source-raw');
}

void main() {
  testWidgets(
      'Raw selection reopens the same source, not the active same-named one',
      (t) async {
    final api = _HistoryApi();
    await start(t, api);
    await click(t, 'sample-source-b');
    await locate(t);
    final doc = t.widget<SpectrumView>(find.byType(SpectrumView)).doc;
    expect(doc.key, 'a');
    expect(doc.range, (404.125, 472.5));
    expect(doc.selectedCount, 68);
    doc.history(false);
    await t.pumpAndSettle();
    expect(doc.range, (400, 600));
    expect(t.takeException(), isNull);
  });
  testWidgets('Changed output never switches document', (t) async {
    final api = _HistoryApi()..changed = true;
    await start(t, api);
    await click(t, 'sample-source-b');
    await locate(t);
    expect(find.textContaining('文件内容已变更'), findsWidgets);
    expect(t.widget<SpectrumView>(find.byType(SpectrumView)).doc.key, 'b');
  });
  testWidgets('Opening the source preserves unfinished processing', (t) async {
    final api = _HistoryApi();
    await start(t, api);
    await click(t, 'run-preprocess');
    final doc = t.widget<SpectrumView>(find.byType(SpectrumView)).doc;
    doc.setRange(420, 490, fromText: true);
    await t.pumpAndSettle();
    await click(t, 'run-spectrum.preview');
    await click(t, 'run-spectrum.apply');
    await click(t, 'sample-source-b');
    await locate(t);
    expect(t.widget<SpectrumView>(find.byType(SpectrumView)).doc, doc);
    expect(doc.hasDraft, isTrue);
    expect(doc.range, (420, 490));
  });
}
