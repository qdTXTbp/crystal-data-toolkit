import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/micro_studio_session.dart';
import 'package:crystal_ui/ui/microscopy.dart' show microOp;
import 'package:crystal_ui/ui/projects.dart';
import 'package:crystal_ui/ui/studio_controls.dart';
import 'package:crystal_ui/ui/studio_hub.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

const _pixel =
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';

class _MicroApi extends Api {
  _MicroApi({this.photo = true}) : super('http://localhost');
  final bool photo;
  final commands = <String>[];
  final asset = <String, dynamic>{
    'id': 'a',
    'name': 'a.json',
    'kind': 'gem',
    'suffix': '.json',
    'sha256': 'a' * 64,
    'metadata': {
      'observation': {'测点': 'A'}
    }
  };
  late final records = <Map<String, dynamic>>[
    {
      'id': 'obs',
      'asset': 'a',
      'project': 'p',
      'operation': 'gem',
      'created': '2026-01-01',
      'params': {
        'provenance': {'version': 1, 'output_sha256': 'b' * 64}
      },
      'data': {
        'summary': 'Observation',
        'rows': [],
        if (photo) ...{'photo_preview': _pixel, 'photo_sha256': 'f' * 64}
      },
    }
  ];
  Map<String, dynamic> get image => {
        'photo_name': 'test.jpg',
        'photo_sha256': 'f' * 64,
        'image': _pixel,
        'width': 200,
        'height': 150,
      };

  @override
  Future<dynamic> getJson(String url) async {
    if (url.endsWith('/projects')) {
      return {
        'projects': [
          {'id': 'p', 'name': 'Quartz'}
        ]
      };
    }
    if (url.contains('/result?')) {
      return records.singleWhere(
          (r) => r['id'] == Uri.parse(url).queryParameters['result']);
    }
    return <String, dynamic>{
      'id': 'p',
      'name': 'Quartz',
      'assets': [asset],
      'results': records
    };
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (body['action'] == 'document') {
      return {
        'project': 'p',
        'asset': 'a',
        'asset_sha256': asset['sha256'],
        'fields': asset['metadata']['observation'],
        'has_photo': photo,
        if (photo) ...image
      };
    }
    if (body['action'] == 'preview' || path.endsWith('/analyze')) {
      final options = Map<String, dynamic>.from(body['options'] as Map);
      final data = <String, dynamic>{
        'rows': [
          {'编号': 1, '对象': 'AB', '单位': 'μm', '数值': 10.0}
        ],
        'warnings': [],
        'summary': 'Test measurement'
      };
      if (body['action'] == 'preview') return {'params': options, 'data': data};
      final saved = <String, dynamic>{
        'id': 'measure',
        'asset': 'a',
        'project': 'p',
        'operation': microOp,
        'created': '2026-01-02',
        'params': {
          ...options,
          'provenance': {
            'version': 2,
            'parent': body['parent'],
            'output_sha256': 'c' * 64
          }
        },
        'data': {...data, 'microscopy': image}
      };
      records.insert(0, saved);
      return saved;
    }
    return <String, dynamic>{
      'asset': 'a',
      'fields': asset['metadata']['observation']
    };
  }
}

Finder _action(String label) =>
    find.byWidgetPredicate((w) => w is StudioAction && w.caption == label,
        description: label);
Finder _inInspector(String label) => find.descendant(
    of: find.byType(MicroStudioInspector), matching: _action(label));
Finder _key(String value) => find.byKey(Key(value));

Future<void> _tap(WidgetTester t, Finder target) async {
  await t.ensureVisible(target);
  await t.pumpAndSettle();
  await t.tap(target);
  await t.pumpAndSettle();
}

Future<MicroDocument> _workspace(WidgetTester t, _MicroApi api) async {
  addTearDown(api.close);
  addTearDown(() => t.binding.setSurfaceSize(null));
  await t.binding.setSurfaceSize(const Size(1500, 960));
  final key = GlobalKey<ProjectsState>();
  final hub = StudioHub(
    execute: (action) async {
      api.commands.add(action);
    },
    current: () => key.currentState!.commandContext,
    report: (message) => fail(message),
    isEnglish: () => false,
    context: () => key.currentContext!,
  );
  addTearDown(hub.dispose);
  await t.pumpWidget(MaterialApp(
      theme: buildTheme(Tok.light, Brightness.light),
      home: Scaffold(body: ProjectsDialog(key: key, api: api, studio: hub))));
  await t.pumpAndSettle();
  expect(find.byType(MicroStudioInspector), findsOneWidget);
  return t.widget<MicroStudioView>(find.byType(MicroStudioView)).doc;
}

void _prepare(MicroDocument doc) {
  doc.pick(const Offset(10, 10));
  doc.pick(const Offset(110, 10));
  doc.applyPoints();
  doc.configure('length', '50');
  doc.configure('source', 'slide');
  doc.configure('direction', 'axial');
  doc.configure('magnification', '20×');
  doc.confirm(true);
  doc.configure('label', 'AB');
  doc.pick(const Offset(20, 20));
  doc.pick(const Offset(40, 20));
  doc.applyPoints();
  expect(doc.canPreview, isTrue);
}

void main() {
  testWidgets('停靠检查器保留专属操作，计算、归档和修订均只有一个入口', (t) async {
    final api = _MicroApi();
    final doc = await _workspace(t, api);
    for (final label in ['联合对照', '双图对照', '独立测量窗口', '计算并复核', '归档测量']) {
      expect(_action(label), findsOneWidget);
      expect(_inInspector(label), findsNothing);
    }
    expect(_inInspector('新观察'), findsOneWidget);
    expect(_inInspector('宝石参考库'), findsOneWidget);
    expect(_key('micro-confirm'), findsOneWidget);
    expect(_key('micro-layer-area'), findsOneWidget);
    expect(t.widget<StudioAction>(_key('micro-calculate')).onPressed, isNull);
    final semantics = t.getSemantics(_key('micro-calculate'));
    expect(semantics.hint, contains('标尺两端'));
    expect(semantics.tooltip, isEmpty);
    expect(t.widget<StudioAction>(_action('双图对照')).tip, contains('另一张照片'));
    expect(t.widget<StudioAction>(_action('联合对照')).tip, contains('光谱'));
    await _tap(t, _action('联合对照'));
    await _tap(t, _action('独立测量窗口'));
    expect(api.commands, ['compare', 'micro']);

    _prepare(doc);
    await t.pumpAndSettle();
    expect(_action('放弃草稿'), findsOneWidget);
    expect(_key('micro-publication'), findsNothing);
    expect(t.widget<StudioAction>(_key('micro-archive')).onPressed, isNull);
    expect(
        t.widget<StudioAction>(_key('micro-archive')).tip, contains('计算并复核'));
    await _tap(t, _key('micro-calculate'));
    expect(doc.canArchive, isTrue);
    expect(t.widget<StudioAction>(_key('micro-archive')).primary, isTrue);
    await _tap(t, _key('micro-archive'));
    await _tap(t, _key('micro-save-version'));
    expect(_action('新建修订草稿'), findsOneWidget);
    expect(_inInspector('返回原件'), findsOneWidget);
    expect(_action('归档测量'), findsNothing);
    final frozen = t.widget<MicroStudioView>(find.byType(MicroStudioView)).doc;
    expect(frozen.frozen, isTrue);
    expect(_key('micro-publication').hitTestable(), findsOneWidget);
    await _tap(t, _key('micro-publication'));
    expect(api.commands.last, 'publication');
    await _tap(t, _action('新建修订草稿'));
    expect(frozen.frozen, isFalse);
    expect(_key('micro-publication'), findsNothing);
    expect(_action('放弃草稿'), findsOneWidget);
    expect(
        t.widget<StudioAction>(_key('micro-calculate')).tip, contains('请先确认'));
    expect(t.takeException(), isNull);
    await t.pumpWidget(const SizedBox.shrink());
  });

  testWidgets('添加和移除测量不移动照片，四项可同时核对，缩放相对适配尺寸', (t) async {
    final doc = await _workspace(t, _MicroApi());
    await t.binding.setSurfaceSize(const Size(1366, 768));
    await t.pumpAndSettle();
    final canvas = _key('micro-canvas');
    final frame = t.getRect(canvas);
    final start = frame.center - const Offset(40, 0);
    final end = frame.center + const Offset(40, 0);
    Future<void> segment() async {
      await t.tapAt(start);
      await t.pumpAndSettle();
      await t.tapAt(end);
      await t.pumpAndSettle();
      await _tap(t, _key('micro-add'));
      expect(t.getRect(canvas), frame);
    }

    await segment();
    expect(doc.bar.length, 2);
    for (var i = 0; i < 4; i++) {
      await segment();
      expect(doc.items[i].points, doc.bar);
    }
    for (var i = 0; i < 4; i++) {
      final row = _key('micro-row-$i');
      expect(row.hitTestable(), findsOneWidget);
      expect(t.getRect(row).bottom,
          lessThanOrEqualTo(t.getRect(find.byType(MicroStudioView)).bottom));
    }
    await _tap(t, _action('移除测量').last);
    expect(doc.items, hasLength(3));
    expect(t.getRect(canvas), frame);
    expect(_action('适配 ×1.00'), findsOneWidget);
    await _tap(
        t,
        find.descendant(
            of: find.byType(MicroStudioView), matching: _action('放大')));
    expect(_action('适配 ×1.50'), findsOneWidget);
    await _tap(t, _action('适配 ×1.50'));
    expect(doc.camera.zoom, 1);
    expect(t.getRect(canvas), frame);
    expect(t.takeException(), isNull);
    await t.pumpWidget(const SizedBox.shrink());
  });

  testWidgets('窄屏抽屉保留测量操作，回到宽屏复用草稿和计算结果', (t) async {
    final doc = await _workspace(t, _MicroApi());
    _prepare(doc);
    await t.binding.setSurfaceSize(const Size(770, 710));
    await t.pumpAndSettle();
    expect(find.byType(MicroStudioInspector), findsNothing);
    await _tap(t, _key('micro-inspect'));
    for (final label in ['计算并复核', '归档测量', '放弃草稿', '联合对照', '新观察']) {
      expect(_inInspector(label), findsOneWidget);
    }
    expect(t.widget<StudioAction>(_inInspector('归档测量')).onPressed, isNull);
    await _tap(t, _inInspector('计算并复核'));
    expect(doc.canArchive, isTrue);
    expect(t.widget<StudioAction>(_inInspector('归档测量')).onPressed, isNotNull);
    await t.binding.setSurfaceSize(const Size(1500, 960));
    await t.pumpAndSettle();
    expect(find.byType(MicroStudioInspector), findsOneWidget);
    expect(_action('归档测量'), findsOneWidget);
    expect(_inInspector('归档测量'), findsNothing);
    expect(
        t.widget<MicroStudioView>(find.byType(MicroStudioView)).doc, same(doc));
    expect(doc.canArchive, isTrue);
    expect(t.takeException(), isNull);
    await t.pumpWidget(const SizedBox.shrink());
  });

  testWidgets('未附照片时新观察和联合对照保留在画布，宝石参考库留在检查器', (t) async {
    final doc = await _workspace(t, _MicroApi(photo: false));
    expect(doc.hasPhoto, isFalse);
    for (final label in ['导入显微照片', '新观察', '联合对照']) {
      expect(_action(label), findsOneWidget);
      expect(_inInspector(label), findsNothing);
    }
    expect(_inInspector('宝石参考库'), findsOneWidget);
    expect(_action('归档测量'), findsNothing);
    expect(t.takeException(), isNull);
    await t.pumpWidget(const SizedBox.shrink());
  });
}
