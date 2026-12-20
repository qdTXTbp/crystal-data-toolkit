import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/beam_correction.dart';
import 'package:crystal_ui/ui/comparison.dart';
import 'package:crystal_ui/ui/documents.dart';
import 'package:crystal_ui/ui/pls.dart';
import 'package:crystal_ui/ui/quantitation.dart';
import 'package:crystal_ui/ui/series_trend.dart';
import 'package:crystal_ui/ui/vendor_comparison.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class _PinnedApi extends Api {
  _PinnedApi() : super('http://localhost');

  final requested = <String>[];
  final previews = <String>[];
  final pending = Completer<Map>();

  Map record(String id, {String project = 'p'}) {
    final operation = id == 'next' ? plsOp : id;
    final series = operation == seriesTrendOp;
    return {
      'id': id,
      'project': project,
      'asset': 'a',
      'operation': operation,
      'params': {'unit': 'ppm'},
      'data': <String, dynamic>{
        'summary': 'result-$id',
        'warnings': ['warning-$id'],
        'metrics': {'n': 5},
        operation: series
            ? {
                'format': 'SPC',
                'scope': 'all',
                'options': {'lo': 10, 'hi': 20},
                'axis': 'cm⁻¹',
                'metric': 'height',
                'metric_label': '峰高',
                'coordinate': 'frame',
                'coordinate_label': '帧号',
                'valid': 2,
                'total': 2,
              }
            : {'unit': 'ppm', 'model_sha256': 'model-$id'},
        'rows': [
          for (final i in [1, 2])
            {'sample': 'S-$i', 'name': 'S-$i', 'role': 'unknown',
             'frame': i, 'coordinate': i, 'segment': 1, 'height': 3 * i}
        ],
      },
    };
  }

  @override
  Future<dynamic> getJson(String path) async {
    final uri = Uri.parse(path);
    expect(uri.path, '/api/desktop/project/result');
    final id = uri.queryParameters['result']!;
    requested.add(id);
    if (id == 'delayed') return pending.future;
    return record(id, project: id == 'wrong' ? 'other' : 'p');
  }

  @override
  Future<Uint8List> getBytes(String path) async {
    final uri = Uri.parse(path);
    expect(uri.path, '/api/desktop/project/publication');
    expect(uri.queryParameters['id'], 'p');
    expect(uri.queryParameters['preview'], '1');
    previews.add(uri.queryParameters['result']!);
    return base64Decode(
        'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=');
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) =>
      throw StateError('A pinned reference must be read-only');
}

Widget _pane(Api api, String id, {String view = 'plot', bool english = false}) =>
    MaterialApp(home: Scaffold(body: ReferencePane(
      api: api, project: 'p', title: id, english: english,
      doc: OpenDocument('a', id, view),
    )));

void main() {
  testWidgets('pinned result uses saved chart and warning for each method', (t) async {
    final api = _PinnedApi();
    for (final id in [quantitationOp, plsOp, vendorComparisonOp, beamCorrectionOp, 'extension']) {
      await t.pumpWidget(_pane(api, id));
      await t.pumpAndSettle();
      expect(find.textContaining('warning-$id'), findsOneWidget);
      expect(t.widget<ComparisonPreview>(find.byType(ComparisonPreview)).result, id);
      expect(api.previews.last, id);
      if (id == quantitationOp) expect(find.byType(QuantitationTable), findsOneWidget);
      if (id == plsOp) expect(find.byType(PlsResults), findsOneWidget);
      if (id == beamCorrectionOp) expect(find.byType(BeamSummary), findsOneWidget);
      if (id == vendorComparisonOp) expect(find.byType(VendorComparisonResult), findsNothing);
    }
    expect(api.previews, api.requested);
  });

  testWidgets('trend has an independent chart and table, without duplicate warnings', (t) async {
    final api = _PinnedApi();
    for (final view in ['plot', 'table']) {
      await t.pumpWidget(_pane(api, seriesTrendOp, view: view, english: true));
      await t.pumpAndSettle();
      final trend = t.widget<SeriesTrendView>(find.byType(SeriesTrendView));
      expect(trend.tableOnly, view == 'table');
      expect(trend.english, isTrue);
      expect(find.textContaining('warning-$seriesTrendOp'), findsOneWidget);
    }
    expect(api.previews, isEmpty);
    expect(api.requested, [seriesTrendOp]);
  });

  testWidgets('switching reference ignores late replies and rejects mismatched identity', (t) async {
    final api = _PinnedApi();
    await t.pumpWidget(_pane(api, 'delayed'));
    await t.pumpWidget(_pane(api, 'next'));
    await t.pumpAndSettle();
    api.pending.complete(api.record('delayed'));
    await t.pumpAndSettle();
    expect(api.previews, ['next']);
    expect(find.text('result-next'), findsOneWidget);
    expect(find.textContaining('warning-delayed'), findsNothing);
    await t.pumpWidget(_pane(api, 'wrong'));
    await t.pumpAndSettle();
    expect(find.text('对照文档不匹配'), findsOneWidget);
    expect(find.text('result-next'), findsNothing);
    expect(find.byType(ComparisonPreview), findsNothing);
  });
}
