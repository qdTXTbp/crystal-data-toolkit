import 'dart:convert';
import 'dart:io';

import 'package:crystal_ui/ui/mol3d.dart';
import 'package:crystal_ui/ui/crystal_measure.dart';
import 'package:crystal_ui/ui/tool_session.dart' show measureSnapshot;
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

Map<String, dynamic> geometry() => {
      'view_id': 'periodic',
      'cell': [4, 4, 4, 90, 90, 90],
      'cell_corners': [
        for (var a in [0, 4])
          for (var b in [0, 4])
            for (var c in [0, 4]) [a, b, c],
      ],
      'atoms': [
        {
          'element': 'Mg',
          'x': 1,
          'y': 1,
          'z': 1,
          'frac': [.25, .25, .25],
          'color': '#ccaa33'
        },
        {
          'element': 'O',
          'x': 3,
          'y': 1,
          'z': 1,
          'frac': [.75, .25, .25],
          'color': '#dd2233'
        },
        {
          'element': 'O',
          'x': 1,
          'y': 3,
          'z': 1,
          'frac': [.25, .75, .25],
          'color': '#dd2233'
        },
      ],
      'periodic_sites': [
        {
          'index': 3,
          'source_index': 1,
          'shift': [-1, 0, 0],
          'x': -1,
          'y': 1,
          'z': 1,
          'frac': [-.25, .25, .25]
        },
      ],
      'polys': [
        {
          'centre': 0,
          'element': 'Mg',
          'faces': [
            [
              [-1, 1, 1],
              [1, 3, 1],
              [3, 1, 1]
            ],
          ],
          'edge_masks': [3]
        }
      ],
    };

void main() {
  test(
      'Images require the matching model, an integer shift and consistent coordinates',
      () {
    for (final pair in <String, dynamic>{
      'index': 2,
      'source_index': 4,
      'shift': [0, 0, 0],
      'x': 1.01,
      'frac': [.75, .25, .25]
    }.entries) {
      final g = geometry();
      final row = Map<String, dynamic>.from(g['periodic_sites'][0]);
      row[pair.key] = pair.value;
      g['periodic_sites'] = [row];
      expect(() => StructGeometry.fromJson(g), throwsFormatException,
          reason: pair.key);
    }
    final g = StructGeometry.fromJson(geometry());
    expect(g.atoms, hasLength(3));
    expect(g.pointCount, 4);
    expect(g.imageAt(3).label, 'O #2 · [-1 0 0]');
    expect(projectPolyFaces(g, Camera3(), 480, 420).single.edgeMask, 3);
    for (final q in ['?i=0&j=3', '?i=0&j=3&view=old&images=1']) {
      expect(() => measureSnapshot(g, q), throwsFormatException);
    }
  });

  testWidgets(
      'White-ring neighbours measure at the visible point after camera changes',
      (t) async {
    final g = StructGeometry.fromJson(geometry());
    final measure = CrystalMeasure((s) async => measureSnapshot(g, s));
    addTearDown(measure.dispose);
    for (final perspective in [false, true]) {
      measure.reset();
      final cam = Camera3()
        ..perspective = perspective
        ..yaw = .28
        ..pitch = .32
        ..panX = .06;
      await t.pumpWidget(MaterialApp(
          home: Scaffold(
              body: Struct3View(
                  geometry: g,
                  camera: cam,
                  style: StructStyle.polyhedra,
                  onPick: (i) => measure.pick(i, g)))));
      final box = t.getRect(find.byType(Struct3View));
      final frame = Projection3(g, cam, box.width, box.height,
          radiusScale: StructStyle.polyhedra.radiusScale);
      for (final i in [3, 0, 2]) {
        final atom = g.pointAt(i);
        await t.tapAt(
            box.topLeft + frame.screen(frame.rotate([atom.x, atom.y, atom.z])));
        await t.pumpAndSettle();
      }
      expect(measure.order, [3, 0, 2]);
      expect(measure.result?['d12'], closeTo(2, 1e-8));
      expect(measure.result?['angle'], closeTo(90, 1e-8));
      expect(t.takeException(), isNull);
    }
  });

  if (const bool.fromEnvironment('CHECK_CORDIERITE_522')) {
    test('Full cordierite response keeps 120 sites and 36 distinct images', () {
      final model = StructGeometry.fromJson(
          jsonDecode(File('build/zh522/periodic.json').readAsStringSync()));
      expect(model.atoms, hasLength(120));
      expect(model.periodic, hasLength(36));
      final i = model.periodic
          .indexWhere((p) => p.source == 98 && p.shift.last == -1);
      expect(i, greaterThanOrEqualTo(0));
      final value = measureSnapshot(
          model, '?i=98&j=${120 + i}&images=1${model.viewQuery}');
      expect(value['d12'], closeTo(model.cell!.parameters[2], 1e-7));
    });
  }
}
