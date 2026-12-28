import 'dart:async';

import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/command_registry.dart';
import 'package:crystal_ui/ui/batch_review.dart';
import 'package:crystal_ui/ui/research_dialog.dart';
import 'package:crystal_ui/ui/research_figure.dart';
import 'package:crystal_ui/ui/research_layers.dart';
import 'package:crystal_ui/ui/research_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

const pixel =
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';
const section = {
  'kind': 'voxel',
  'current': {'x': 0, 'y': 20, 'z': 3},
  'panels': [
    {
      'horizontal': 'x',
      'vertical': 'y',
      'fixed': 'z',
      'bounds': [.25, .25, .75, .75],
      'xLimits': [-.5, 4.5],
      'yLimits': [5, 40],
      'xValues': [0, 1, 4],
      'yValues': [10, 20, 30]
    }
  ]
};

class Demo extends Api {
  Demo() : super('http://localhost');
  final calls = <Map>[];
  Completer<void>? hold;
  Map? extra;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> payload) async {
    calls.add(payload);
    if (payload['action'] == 'fields') {
      if (extra != null) return extra;
      return {
        'title': '钻石磷光分组频数',
        'columns': ['编号', '体色', '磷光'],
        'sha256': 'stamp',
        'hint': '未测单列',
        'fields': [
          for (final group in ['体色', '磷光'])
            {
              'key': group,
              'group': '输入',
              'type': 'column',
              'aliases': [group],
              'title': group
            },
          {
            'key': 'note',
            'group': '标记',
            'type': 'text',
            'title': '未测标记',
            'optional': true
          },
        ]
      };
    }
    if (payload['action'] == 'preview') {
      final key = payload['options']['note'] ?? '初始';
      if (hold != null) await hold!.future;
      return {
        'warnings': ['仅示例'],
        'count': 2,
        'headers': ['组别', '百分比'],
        'rows': [
          ['无色', 75.0],
          ['蓝色', null]
        ],
        'summary': '预览 $key',
        'figure': pixel,
        'review_sha256': 'hash-$key',
        'options': payload['options']
      };
    }
    return {'id': 'saved'};
  }
}

class _Volume extends Demo {
  int issued = 0;
  final done = Completer<void>();
  final stopping = Completer<void>();
  bool retry = false;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> p) async {
    if (p['action'] == 'reserve') {
      calls.add(p);
      return {'run_id': (++issued).toString().padLeft(32, '0')};
    }
    if (p['action'] == 'cancel') {
      calls.add(p);
      stopping.complete();
      return {'status': 'cancelling'};
    }
    if (p['action'] == 'preview' && !retry) {
      calls.add(p);
      await done.future;
      throw ApiError('VolumeCancelled: 体数据任务已取消。');
    }
    if (p['action'] == 'preview' && p['options']['pick_x'] != null) {
      calls.add(p);
      throw ApiError('所选测点已被掩码排除，请改选有效位置。');
    }
    final reply = await super.postJson(path, p);
    if (p['action'] == 'preview')
      return {...reply as Map, 'interaction': section};
    return reply;
  }
}

void main() {
  void resize(WidgetTester tester, Size size) {
    tester.view.physicalSize = size;
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
  }

  testWidgets(
      'volume stop waits for acknowledgment and retry owns a new handle',
      (tester) async {
    resize(tester, const Size(730, 746));
    final api = _Volume()
      ..extra = {
        'hint': '选择切片',
        'manual': true,
        'columns': [],
        'fields': [
          for (final k in ['x', 'y', 'z'])
            {
              'key': 'pick_$k',
              'title': k,
              'type': 'number',
              'group': '视图',
              'optional': true
            }
        ]
      };
    addTearDown(api.close);
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: ResearchDialog(
                api: api,
                project: 'p',
                asset: const {'id': 'a', 'name': '表.csv'},
                assets: const [],
                operation: 'spectral_volume',
                english: true))));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Preview'));
    await tester.pump();
    await tester.pump();
    final first = api.calls.last['run_id'];
    expect(first, isNotNull);
    await tester.tap(find.text('Cancel'));
    await tester.pump();
    expect(api.stopping.isCompleted, isTrue);
    expect(api.calls.last['run_id'], first);
    expect(find.text('Stopping…'), findsOneWidget);
    expect(find.textContaining('Cancelled.'), findsNothing);
    api.done.complete();
    await tester.pumpAndSettle();
    expect(find.textContaining('Cancelled.'), findsOneWidget);
    api.retry = true;
    await tester.tap(find.text('Preview'));
    await tester.pumpAndSettle();
    expect(api.calls.last['run_id'], isNot(first));
    expect(find.text('Table · 2'), findsOneWidget);
    await tester.tap(find.byType(Image));
    await tester.pumpAndSettle();
    expect(find.textContaining('Previous point retained.'), findsOneWidget);
    expect(find.text('Table · 2'), findsOneWidget);
    expect(find.byType(Image), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  test('crowded annotation labels stay inside the image and miss each other',
      () {
    const area = Size(346, 195);
    final bounds = Offset.zero & area;
    const anchors = [
      Offset(185, 29),
      Offset(184, 27),
      Offset(238, 50),
      Offset(260, 65),
      Offset(343, 2)
    ];
    final reserved = [
      for (final a in anchors) Rect.fromCircle(center: a, radius: 3)
    ];
    for (final target in anchors) {
      final rect =
          observationLabelRect(area, target, const Size(32, 14), 3, reserved);
      expect(rect, isNotNull);
      expect(
          bounds.contains(rect!.topLeft) && bounds.contains(rect.bottomRight),
          isTrue);
      expect(reserved.any(rect.overlaps), isFalse);
      reserved.add(rect.inflate(1.5));
    }
    expect(
        observationLabelRect(
            const Size(1, 1), Offset.zero, const Size(18, 14), 3, []),
        isNull);
  });

  testWidgets('batch conditions are reviewed individually and reversible',
      (tester) async {
    final plan = {
      'operation': 'emission_cie',
      'title': '发射色品',
      'sample': '复测样品',
      'version': 1,
      'expected_records': 2,
      'items': [
        for (final id in ['A', 'B'])
          {
            'name': '复测 $id.csv',
            'kind': 'table',
            'id': id,
            'condition_review': {
              'terms': ['已扣暗信号，405 nm'],
              'sha256': 'proof-$id'
            }
          }
      ]
    };
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(body: BatchReview(plan: plan, english: false))));
    await tester.pumpAndSettle();
    FilledButton submit() =>
        tester.widget<FilledButton>(find.byType(FilledButton));
    expect(find.text('待核对 2 份'), findsOneWidget);
    expect(submit().onPressed, isNull);
    Future<void> select(String id) async {
      final checkbox = find.byKey(ValueKey('batch-condition-$id'));
      await tester.ensureVisible(checkbox);
      await tester.pumpAndSettle();
      await tester.tap(checkbox);
      await tester.pumpAndSettle();
    }

    await select('A');
    expect(find.text('待核对 1 份'), findsOneWidget);
    expect(submit().onPressed, isNull);
    await select('B');
    expect(submit().onPressed, isNotNull);
    await select('A');
    expect(submit().onPressed, isNull);
    expect(tester.takeException(), isNull);
  });

  test('clicks use the actual plot rectangle, not the padded image widget', () {
    const rect = Rect.fromLTWH(80, 120, 200, 200);
    expect(researchVoxel(section, rect, const Offset(20, 50)), isNull);
    expect(researchVoxel(section, rect, const Offset(100, 180)), isNull);
    expect(researchVoxel(section, rect, const Offset(221, 186)),
        {'pick_x': 4.0, 'pick_y': 30.0, 'pick_z': 3.0});
    expect(researchVoxel(section, rect, const Offset(150, 264)),
        {'pick_x': 0.0, 'pick_y': 10.0, 'pick_z': 3.0});
  });

  testWidgets(
      'pointer on a magnified section selects the same nonuniform voxel',
      (tester) async {
    resize(tester, const Size(800, 600));
    final transform = TransformationController();
    addTearDown(transform.dispose);
    Map? point;
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: ResearchFigure(reply: const {
      'figure': pixel,
      'summary': '测试',
      'interaction': section
    }, viewer: transform, pick: (v) => point = v, english: false))));
    await tester.pumpAndSettle();
    await tester.tapAt(const Offset(505, 205));
    await tester.pump();
    expect(point, {'pick_x': 4.0, 'pick_y': 30.0, 'pick_z': 3.0});
    point = null;
    transform.value = Matrix4.identity()
      ..translateByDouble(-400, -300, 0, 1)
      ..scaleByDouble(2, 2, 1, 1);
    await tester.pump();
    await tester.tapAt(const Offset(610, 110));
    expect(point, {'pick_x': 4.0, 'pick_y': 30.0, 'pick_z': 3.0});
  });

  testWidgets('table suggestions are optional, searchable and not duplicated',
      (tester) async {
    expect(commandRegistry.where((c) => c.tableResearch), hasLength(16));
    await tester.pumpWidget(const MaterialApp(
        home: Scaffold(
            body:
                ResearchPicker(english: false, headers: ['编号', '体色', '磷光']))));
    expect(find.text('按表头推荐'), findsOneWidget);
    expect(find.byKey(const ValueKey('table-phosphorescence')), findsOneWidget);
    await tester.enterText(find.byType(TextField), 'TAS');
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('table-tas')), findsOneWidget);
    expect(find.byKey(const ValueKey('table-phosphorescence')), findsNothing);
    expect(suggestedResearch(['SiO2', 'Na2O', 'K2O']), 'tas');
    expect(suggestedResearch(['sample', 'foo', 'bar']), isNull);
  });

  for (final width in [595.0, 1170.0]) {
    testWidgets('edit during preview will not archive a stale result at $width',
        (tester) async {
      resize(tester, Size(width, 800));
      final api = Demo();
      await tester.pumpWidget(MaterialApp(
          home: Scaffold(
              body: Builder(
                  builder: (context) => TextButton(
                      child: const Text('打开'),
                      onPressed: () => showDialog(
                          context: context,
                          builder: (_) => ResearchDialog(
                              api: api,
                              project: 'p',
                              asset: const {
                                'id': 'a',
                                'name': '钻石.csv',
                                'sha256': 'stamp'
                              },
                              assets: const [],
                              operation: 'phosphorescence',
                              english: false)))))));
      await tester.tap(find.text('打开'));
      await tester.pumpAndSettle();
      expect(find.text('预览 初始'), findsOneWidget);
      await tester.tap(find.text('表 · 2'));
      await tester.pumpAndSettle();
      expect(find.text('无色'), findsOneWidget);
      final field = find.byKey(const ValueKey('note'));
      await tester.ensureVisible(field);
      api.hold = Completer();
      await tester.enterText(field, '甲');
      await tester.pump(const Duration(milliseconds: 580));
      await tester.enterText(field, '乙');
      api.hold!.complete();
      await tester.pump();
      expect(find.text('预览 甲'), findsNothing);
      await tester.pump(const Duration(milliseconds: 600));
      await tester.pumpAndSettle();
      expect(find.text('预览 乙'), findsOneWidget);
      await tester.tap(find.text('归档'));
      await tester.pumpAndSettle();
      expect(api.calls.last['review_sha256'], 'hash-乙');
      expect(api.calls.last['options']['note'], '乙');
      expect(api.calls.last['asset'], 'a');
      expect(tester.takeException(), isNull);
    });
  }

  testWidgets('match images only on explicit unique ID, point and modality',
      (tester) async {
    resize(tester, const Size(1240, 930));
    final api = Demo()
      ..extra = {
        'title': '珍珠多模态影像表',
        'columns': ['编号', '测点'],
        'sha256': 'stamp',
        'hint': '确认影像类别',
        'fields': [
          for (final entry in {'sample': '编号', 'point': '测点'}.entries)
            {
              'key': entry.key,
              'type': 'column',
              'group': '输入',
              'title': entry.value,
              'aliases': [entry.value]
            },
          {
            'key': 'pairs',
            'type': 'images',
            'title': '影像',
            'group': '输入',
            'default': [],
            'slots': {'xray': 'X 射线', 'ct': '微米 CT'}
          }
        ],
        'records': [
          {'编号': 'P02', '测点': 'B'},
          {'编号': 'P01', '测点': 'A'}
        ],
        'photos': [
          {
            'id': 'AAA111',
            'sample': 'P01',
            'point': 'A',
            'modality': '微米 CT',
            'name': 'a.png',
            'digest': 'a'
          },
          {
            'id': 'AAA222',
            'sample': 'P02',
            'point': 'B',
            'modality': 'X 射线',
            'name': 'a.png',
            'digest': 'b'
          },
          {
            'id': 'AAA333',
            'sample': 'P01',
            'point': 'B',
            'modality': '微米 CT',
            'name': 'c.png',
            'digest': 'c'
          },
          {
            'id': 'AAA444',
            'sample': 'P02',
            'point': 'B',
            'modality': '微米 CT',
            'name': 'd.png',
            'digest': 'd'
          },
          {
            'id': 'AAA555',
            'sample': 'P02',
            'point': 'B',
            'modality': '微米 CT',
            'name': 'd.png',
            'digest': 'e'
          },
        ]
      };
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: ResearchDialog(
                api: api,
                project: 'p',
                asset: const {
                  'id': 'a',
                  'name': 'image.csv',
                  'sha256': 'stamp'
                },
                assets: const [],
                operation: 'pearl_images',
                english: false))));
    await tester.pumpAndSettle();
    expect(api.calls.length, 1);
    final link = find.text('按编号、测点和影像类别匹配 2 张');
    await tester.ensureVisible(link);
    await tester.tap(link);
    await tester.pump(const Duration(milliseconds: 650));
    await tester.pumpAndSettle();
    expect(api.calls.last['options']['pairs'], [
      {
        'key': ['P02', 'B'],
        'slot': 'xray',
        'asset': 'AAA222'
      },
      {
        'key': ['P01', 'A'],
        'slot': 'ct',
        'asset': 'AAA111'
      }
    ]);
    expect(find.textContaining('按编号、测点和影像类别匹配'), findsNothing);
    expect(tester.takeException(), isNull);
  });

  testWidgets(
      'English captions preserve raw column and option IDs at narrow width',
      (tester) async {
    resize(tester, const Size(592, 805));
    final api = Demo()
      ..extra = {
        'title': '钻石磷光分组频数',
        'columns': ['样品编号', '纵轴'],
        'sha256': 'stamp',
        'hint': '组内有效百分比',
        'fields': [
          {
            'key': 'group',
            'type': 'column',
            'aliases': ['样品编号'],
            'group': '输入',
            'title': '分组列（如体色）'
          },
          {
            'key': 'mode',
            'type': 'choice',
            'title': '纵轴',
            'group': '显示',
            'default': 'count',
            'choices': {'count': '样品频数', 'pct': '组内有效百分比'},
          }
        ]
      };
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: ResearchDialog(
                api: api,
                project: 'p',
                asset: const {
                  'id': 'a',
                  'name': '体色-01.csv',
                  'sha256': 'stamp'
                },
                assets: const [],
                operation: 'phosphorescence',
                english: true))));
    await tester.pumpAndSettle();
    expect(find.text('Category and phosphorescence counts'), findsOneWidget);
    expect(find.text('Input'), findsOneWidget);
    expect(find.text('输入'), findsNothing);
    expect(find.text('体色-01.csv'), findsOneWidget);
    expect(find.text('样品编号'), findsOneWidget);
    expect(find.text('样品频数'), findsNothing);
    expect(api.calls.last['options'], {'group': '样品编号', 'mode': 'count'});
    expect(tester.takeException(), isNull);
  });

  testWidgets('English annotation tools and empty-layer help', (tester) async {
    resize(tester, const Size(1040, 720));
    await tester.pumpWidget(const MaterialApp(
        home: Scaffold(
            body: ObservationLayers(
                english: true,
                insets: true,
                photo: {'width': 650, 'height': 780, 'image': pixel},
                initial: []))));
    await tester.pumpAndSettle();
    expect(find.text('Frame'), findsOneWidget);
    await tester.tap(find.text('Apply layers'));
    await tester.pump();
    expect(find.text('Finish at least one layer.'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets('draw two-corner inset on original image and retain coordinates',
      (tester) async {
    resize(tester, const Size(1080, 780));
    List? out;
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Builder(
                builder: (ctx) => TextButton(
                    onPressed: () async {
                      out = await showDialog<List>(
                          context: ctx,
                          builder: (_) => const ObservationLayers(photo: {
                                'width': 3710,
                                'height': 1180,
                                'image': pixel
                              }, initial: [], insets: true));
                    },
                    child: const Text('打开'))))));
    await tester.tap(find.text('打开'));
    await tester.pumpAndSettle();
    final frame = tester.getRect(find.byType(Image));
    await tester
        .tapAt(frame.topLeft + Offset(frame.width * .25, frame.height * .2));
    await tester.pump();
    await tester
        .tapAt(frame.topLeft + Offset(frame.width * .75, frame.height * .8));
    await tester.pump();
    await tester.tap(find.text('完成图层 · 2 点'));
    await tester.pump();
    await tester.tap(find.text('应用图层'));
    await tester.pumpAndSettle();
    expect(out!.single['type'], 'frame');
    expect(out!.single['points'][0][0], closeTo(927.5, .01));
    expect(out!.single['points'][1][1], closeTo(944, .01));
  });
}
