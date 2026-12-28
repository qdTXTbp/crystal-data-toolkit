import 'dart:convert';
import 'dart:typed_data';

import 'package:crystal_ui/ui/command_registry.dart';
import 'package:crystal_ui/ui/projects.dart';
import 'package:crystal_ui/ui/publication_rules.dart';
import 'package:crystal_ui/ui/research_labels.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'research_dialog523_test.dart' show pixel;
import 'sample_browser_test.dart' show SampleApi;

class _Sample extends SampleApi {
  _Sample(this.operation);
  final String operation;
  final drawings = <Uri>[];

  @override
  Future<dynamic> getJson(String path) async {
    final data = await super.getJson(path);
    if (path.contains('/project?id=')) {
      for (final asset in data['assets']) {
        asset['kind'] = operation == 'gsas_refine' ? 'xrd' : 'structure';
        asset['name'] = 'demo.cif';
      }
    }
    return data;
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path.endsWith('/project/open'))
      return const <String, dynamic>{'active': 'demo.cif'};
    return source(body['asset'] ?? 'a');
  }

  @override
  Map<String, dynamic> record(String a) {
    final row = super.record(a);
    row['operation'] = operation;
    row['data']['series'] = [];
    if (operation == 'gsas_refine') {
      row['data']['gsas_profile'] = [];
    } else {
      row['data']['research'] = {
        'operation': operation,
        'figure': operation != 'adp_table'
      };
    }
    return row;
  }

  @override
  Future<Uint8List> getBytes(String path) async {
    drawings.add(Uri.parse(path));
    return base64Decode(pixel);
  }
}

void main() {
  test('publication shows only controls used by this renderer', () {
    PublicationControls? controls(String name) => PublicationControls.forData({
          'research': {'operation': name, 'figure': true}
        });
    expect(controls('sample_map'), isNull);
    expect(controls('pearl_images'), isNull);
    expect(controls('habit_sketch'), isNull);
    expect(controls('tilt_modes')!.line, isTrue);
    expect(controls('tilt_modes')!.legend, isFalse);
    expect(controls('mossbauer')!.legend, isTrue);
    expect(controls('mossbauer')!.line, isTrue);
    expect(controls('phosphorescence')!.line, isFalse);
    expect(controls('phosphorescence')!.legend, isTrue);
  });

  testWidgets('CIF quick view and 3D measurement go to separate destinations',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1500, 980));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = _Sample('adp_table');
    addTearDown(api.close);
    final home = GlobalKey<ProjectsState>();
    final views = <Map>[];
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: ProjectsDialog(
                key: home,
                api: api,
                onOpenTool: (data) async => views.add(data)))));
    await t.pumpAndSettle();
    for (final action in ['open', 'crystal']) {
      await home.currentState!.navigate(action);
      await t.pumpAndSettle();
    }
    expect(views.map((v) => v['quickOnly']), [true, false]);
    expect(views.first['originAsset'], isNotNull);
    expect(views.first['originAsset'], views.last['originAsset']);
    expect(t.takeException(), isNull);
  });

  for (final op in ['adp_ellipsoids', 'adp_table', 'gsas_refine']) {
    testWidgets(
        'reopen $op preview from the correct source without duplicate run buttons',
        (t) async {
      await t.binding.setSurfaceSize(const Size(1440, 1050));
      addTearDown(() => t.binding.setSurfaceSize(null));
      final api = _Sample(op);
      addTearDown(api.close);
      await t.pumpWidget(
          MaterialApp(home: Scaffold(body: ProjectsDialog(api: api))));
      await t.pumpAndSettle();
      await t.tap(find.byKey(const ValueKey('ra')));
      await t.pumpAndSettle();
      expect(api.drawings.last.queryParameters, containsPair('result', 'ra'));
      expect(api.drawings.last.queryParameters, containsPair('preview', '1'));
      expect(find.byKey(const Key('study-publish')), findsOneWidget);
      expect(find.byKey(const Key('study-adjust')), findsOneWidget);
      expect(find.byKey(const Key('study-template')),
          researchTemplates.contains(op) ? findsOneWidget : findsNothing);
      expect(find.text('按原参数复算'), findsNothing);
      final context = CommandContext(
          sample: true,
          asset: const {'kind': 'structure', 'id': 'a'},
          result: api.record('a'));
      expect(commandById('result.repeat').disabled(context), isNotNull);
      expect(t.takeException(), isNull);
    });
  }
}
