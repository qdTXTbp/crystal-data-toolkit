import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/pls.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

final _raw = Uint8List.fromList(utf8.encode('{"method":"pls","name":"合成"}\r\n'));

class _Handle extends Fake implements RandomAccessFile {
  int size = _raw.length;
  bool closed = false;
  int reads = 0;

  @override
  Future<int> length() async => size;

  @override
  Future<Uint8List> read(int count) async {
    reads++;
    return _raw;
  }

  @override
  Future<void> close() async { closed = true; }
}

class _ModelFile extends Fake implements File {
  _ModelFile(this.handle);
  final _Handle handle;

  @override
  Future<RandomAccessFile> open({FileMode mode = FileMode.read}) async => handle;
}

class _TransferApi extends Api {
  _TransferApi() : super('http://localhost');
  final calls = <String>[];
  bool wrongSource = false;
  final bodies = <Map<String, dynamic>>[];

  @override
  Future<dynamic> getJson(String path) async {
    if (path != '/api/pick?kind=pls_model') throw StateError(path);
    return {'paths': ['pls-model.json']};
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> payload) async {
    calls.add(path);
    bodies.add(payload);
    if (path.endsWith('/reconstruct')) {
      return {
        'model_sha256': 'model-digest', 'sha256': 'file-digest', 'result': 'origin', 'version': 7,
        'params': {
          'analyte': 'Fe', 'unit': 'ppm', 'channel': 0, 'signal': 'counts', 'lo': 10, 'hi': 20,
          'transform': 'none', 'scale': false, 'points': 5, 'components': 1, 'folds': 2,
          'tolerance_pct': 10, 'max_rmsep': 1,
          'samples': [
            for (int i = 6; i > 0; i--)
              {'asset': 's$i', 'role': i <= 4 ? 'standard' : 'test',
                'group': 'g$i', 'concentration': i <= 4 ? i : i - 3},
          ],
        },
      };
    }
    if (path.endsWith('/pls')) {
      return <String, dynamic>{
        'summary': 'review', 'review_sha256': 'checked', 'metrics': {},
        'pls': {'unit': 'ppm', 'model_sha256': 'model-digest',
          if (payload['options']['source_result'] != null)
            'source': {'result': wrongSource ? 'other' : payload['options']['source_result'], 'version': 2},
        },
      };
    }
    return <String, dynamic>{'id': 'saved'};
  }
}

Finder _key(String suffix) => find.byKey(ValueKey('pls-$suffix'));

Future<void> _open(WidgetTester t, _TransferApi api, {Map? parent, List history = const []}) async {
  addTearDown(api.close);
  await t.binding.setSurfaceSize(const Size(1200, 900));
  addTearDown(() => t.binding.setSurfaceSize(null));
  final assets = [
    for (final id in ['anchor', 'control', if (parent != null) ...['branch', 'oldU'], 's1', 's2', 's3', 's4', 's5', 's6'])
      {'id': id, 'kind': 'raman', 'name': id, 'metadata': {'channels': ['counts']}},
  ];
  await t.pumpWidget(MaterialApp(home: Builder(builder: (context) => Scaffold(
    body: TextButton(onPressed: () => showDialog<Map>(context: context,
      builder: (_) => PlsDialog(api: api, project: 'p', asset: assets.first, assets: assets, english: true,
          parent: parent, history: history, locked: parent != null)),
      child: const Text('Open')),
  ))));
  await t.tap(find.text('Open'));
  await t.pumpAndSettle();
}

Future<void> _import(WidgetTester t, _Handle handle) => IOOverrides.runZoned(() async {
  t.widget<OutlinedButton>(_key('transfer')).onPressed!();
  await t.pumpAndSettle();
}, createFile: (_) => _ModelFile(handle));

void main() {
  testWidgets('PLS1 drops historic QC, re-anchors to a standard and checks the preview source', (t) async {
    final api = _TransferApi();
    final Map base = await api.postJson('/reconstruct', {});
    api.calls.clear();
    api.bodies.clear();
    final parent = {
      'id': 'first', 'operation': 'pls', 'asset': 'anchor',
      'params': {...base['params'] as Map, 'samples': [
        ...base['params']['samples'],
        {'asset': 'anchor', 'role': 'qc', 'group': 'QC', 'concentration': 3},
        {'asset': 'oldU', 'role': 'unknown', 'group': 'old-U'},
      ]},
      'data': {'pls': {'model_sha256': 'model-digest'}},
    };
    await _open(t, api, parent: parent, history: [
      {'id': 'later', 'operation': 'pls', 'params': {
        'source_result': 'first',
        'samples': [{'asset': 'branch', 'role': 'qc', 'group': 'QC2', 'concentration': 2}],
      }},
    ]);
    await t.tap(_key('next'));
    await t.pumpAndSettle();
    expect(find.textContaining('Previous QC excluded'), findsNWidgets(2));
    expect(t.widget<CheckboxListTile>(find.widgetWithText(CheckboxListTile, 'Unknown · old-U')).value, isFalse);
    await t.tap(_key('next'));
    await t.pumpAndSettle();
    expect(find.textContaining('Select at least one QC'), findsOneWidget);
    t.widget<DropdownButton<String>>(_key('role-control')).onChanged!('qc');
    await t.pumpAndSettle();
    await t.enterText(_key('group-control'), 'Fresh');
    await t.enterText(_key('value-control'), '2.5');
    await t.tap(find.byType(Checkbox).last);
    await t.pumpAndSettle();
    api.wrongSource = true;
    await t.tap(_key('next'));
    await t.pumpAndSettle();
    expect(find.textContaining('Preview does not match'), findsOneWidget);
    api.wrongSource = false;
    await t.tap(_key('next'));
    await t.pumpAndSettle();
    expect(find.textContaining('Saved calibration · source result first · v2'), findsOneWidget);
    final preview = api.bodies.last;
    final options = preview['options'];
    expect(options['source_result'], 'first');
    expect((options['samples'] as List).map((s) => s['asset']),
        ['control', 's1', 's2', 's3', 's4', 's5', 's6']);
    expect(preview['asset'], anyOf('s1', 's2', 's3', 's4'));
    await t.tap(_key('next'));
    await t.pumpAndSettle();
    expect(api.bodies.last, {...preview, 'operation': 'pls', 'review_sha256': 'checked'});
  });

  testWidgets('Large files stop before reading and leaving reconstruction restores the draft', (t) async {
    final api = _TransferApi();
    await _open(t, api);
    await t.enterText(_key('analyte'), 'Draft');
    final handle = _Handle()..size = 8 * 1024 * 1024 + 1;
    await _import(t, handle);
    expect(handle.closed, isTrue);
    expect(handle.reads, 0);
    expect(api.calls, isEmpty);
    await _import(t, _Handle());
    expect(find.text('Source result origin · v7'), findsOneWidget);
    expect(_key('analyte'), findsNothing);
    await t.tap(_key('transfer'));
    await t.pumpAndSettle();
    expect(find.text('Draft'), findsOneWidget);
  });

  testWidgets('Reconstruction locks references and sends reviewed bytes and fresh QC in UI order', (t) async {
    final api = _TransferApi();
    await _open(t, api);
    await _import(t, _Handle());
    final encoded = base64Encode(_raw);
    expect(api.bodies.single, {'project': 'p', 'asset': 'anchor', 'transfer': encoded});
    await t.tap(_key('next'));
    await t.pumpAndSettle();
    expect(t.widget<DropdownButton<String>>(_key('role-anchor')).value, 'unknown');
    expect(_key('role-s1'), findsNothing);
    await t.enterText(_key('group-anchor'), 'Unknown');
    await t.tap(_key('next'));
    await t.pumpAndSettle();
    expect(find.textContaining('Add independent QC'), findsOneWidget);
    t.widget<DropdownButton<String>>(_key('role-control')).onChanged!('qc');
    await t.pumpAndSettle();
    await t.enterText(_key('group-control'), 'Fresh');
    await t.enterText(_key('value-control'), '2');
    await t.tap(_key('next'));
    await t.pumpAndSettle();
    expect(api.calls, hasLength(1));
    await t.tap(find.byType(Checkbox));
    await t.pumpAndSettle();
    await t.tap(_key('next'));
    await t.pumpAndSettle();
    final options = api.bodies[1]['options'] as Map;
    expect(options['transfer'], encoded);
    expect(options.containsKey('source_result'), isFalse);
    expect((options['samples'] as List).map((s) => s['asset']),
        ['anchor', 'control', 's1', 's2', 's3', 's4', 's5', 's6']);
    await t.tap(_key('next'));
    await t.pumpAndSettle();
    expect(api.calls, ['/api/desktop/spectroscopy/pls/reconstruct',
      '/api/desktop/spectroscopy/pls', '/api/desktop/project/analyze']);
    expect(api.bodies.last, {'project': 'p', 'asset': 'anchor', 'options': options,
      'operation': 'pls', 'review_sha256': 'checked'});
  });
}
