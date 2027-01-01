import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/gem_dialog.dart';
import 'package:crystal_ui/ui/micro_studio_session.dart';
import 'package:crystal_ui/ui/microscopy.dart';
import 'package:crystal_ui/ui/projects.dart';
import 'package:crystal_ui/ui/studio_hub.dart';
import 'package:crystal_ui/ui/tool_session.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

const _image =
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';
Map<String, dynamic> _asset(String key) => {
      'id': key,
      'sha256': key * 64,
      'name': '$key.json',
      'kind': 'gem',
      'suffix': '.json',
      'metadata': {
        'observation': {'测点': key, '显微条件': key == 'a' ? '透射' : '偏光'}
      },
    };
Map<String, dynamic> _record(String key) => {
      'id': 'obs$key',
      'project': 'p',
      'asset': key,
      'operation': 'gem',
      'created': '2026-01-01',
      'params': {
        'provenance': {
          'version': 1,
          'inputs': [
            {'name': '$key.json'}
          ],
          'output_sha256': key * 64
        }
      },
      'data': {
        'summary': 'Observation $key',
        'photo_preview': _image,
        'photo_sha256': 'f' * 64,
        'rows': []
      },
    };

class _Api extends Api {
  _Api() : super('http://localhost');
  final calls = <Map<String, dynamic>>[];
  final assets = [_asset('a'), _asset('b'), _asset('c')];
  final records = [_record('a'), _record('b')];
  Completer<void>? waiting;
  bool mismatch = false;
  Map<String, dynamic> get view => {
        'photo_sha256': 'f' * 64,
        'photo_name': 'image.jpg',
        'width': 200,
        'height': 150,
        'image': _image
      };
  Map<String, dynamic> get project =>
      {'id': 'p', 'name': 'Quartz', 'assets': assets, 'results': records};
  @override
  Future<dynamic> getJson(String url) async {
    if (url.endsWith('/projects'))
      return <String, dynamic>{
        'projects': [
          {'id': 'p', 'name': 'Quartz'}
        ]
      };
    if (url.startsWith('/api/pick'))
      return {
        'paths': ['image.jpg']
      };
    if (url.contains('/result?'))
      return records.singleWhere(
          (r) => r['id'] == Uri.parse(url).queryParameters['result']);
    return project;
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    calls.add({'url': path, ...body});
    final id = body['asset'];
    if (body['action'] == 'inspect') return view;
    if (path.endsWith('/create')) return {'id': 'p'};
    if (path.endsWith('/observe')) return _record('a');
    if (body['action'] == 'document')
      return {
        'project': body['project'],
        'asset': mismatch ? 'stale' : id,
        'asset_sha256': body['asset_sha256'],
        'fields': _asset(id)['metadata']['observation'],
        'has_photo': id != 'c',
        if (id != 'c') ...view,
      };
    if (body['action'] == 'preview' || path.endsWith('/analyze')) {
      if (waiting != null) await waiting!.future;
      final options = Map<String, dynamic>.from(
          jsonDecode(jsonEncode(body['options'])) as Map);
      final objects = options['items'] as List;
      final unit = options['calibration']['unit'];
      final data = <String, dynamic>{
        'rows': [
          for (final (i, obj) in objects.indexed)
            <String, dynamic>{
              '编号': i + 1,
              '对象': obj['label'],
              '数值': 12.5,
              '单位': switch (obj['kind']) {
                'length' => unit,
                'area' => '${unit}²',
                _ => '°'
              }
            },
        ],
        'warnings': [],
        'summary': 'synthetic'
      };
      if (body['action'] == 'preview') return {'params': options, 'data': data};
      final result = <String, dynamic>{
        'id': 'm${records.length}',
        'project': 'p',
        'asset': id,
        'operation': microOp,
        'created': 'today',
        'params': {
          ...options,
          'provenance': {
            'parent': body['parent'],
            'version': records.length,
            'output_sha256': 'd' * 64,
            'inputs': [
              {'name': '$id.json'}
            ]
          }
        },
        'data': {...data, 'microscopy': view},
      };
      records.insert(0, result);
      return result;
    }
    return <String, dynamic>{
      'project': 'p',
      'asset': id,
      'fields': id == null ? {} : _asset(id)['metadata']['observation']
    };
  }
}

Future<MicroDocument> _doc(_Api api,
    {String id = 'a', ToolDraftFile? draft, Map? record}) async {
  final d = MicroDocument(
      api: api,
      project: 'p',
      asset: _asset(id),
      record: record ?? _record(id),
      draft: draft);
  await d.open();
  expect(d.hasPhoto, isTrue);
  return d;
}

void _calibrate(MicroDocument d) {
  d.pick(const Offset(10, 10));
  d.pick(const Offset(110, 10));
  d.applyPoints();
  d.configure('length', '50');
  d.configure('source', 'slide');
  d.configure('direction', 'axial');
  d.configure('magnification', '20×');
  d.confirm(true);
  expect(d.scale, .5);
}

void _region(MicroDocument d) {
  d.selectTool('area');
  d.configure('label', 'ROI 1');
  for (final p in [
    const Offset(20, 20),
    const Offset(40, 20),
    const Offset(50, 40)
  ]) {
    d.pick(p);
  }
  d.applyPoints();
}

Future<void> _click(WidgetTester t, Finder target) async {
  await t.ensureVisible(target);
  await t.pumpAndSettle();
  await t.tap(target);
  await t.pumpAndSettle();
}

Future<void> _tap(WidgetTester t, String key) =>
    _click(t, find.byKey(ValueKey(key)));

void main() {
  test('测量、标尺、图层与草稿按观察独立，即使原照片相同', () async {
    final api = _Api();
    addTearDown(api.close);
    final directory = Directory.systemTemp.createTempSync('micro-studio-');
    addTearDown(() => directory.deleteSync(recursive: true));
    final key = MicroStudioSessions.key('p', _asset('a'), _record('a'));
    final file = ToolDraftFile(directory, key);
    final a = await _doc(api, draft: file);
    final b = await _doc(api, id: 'b');
    addTearDown(b.dispose);
    expect(a.photoHash, b.photoHash);
    _calibrate(a);
    _region(a);
    a.toggleLayer('labels');
    a.setComparison(b);
    a.camera.update(3, const Offset(.35, .4));
    a.link(true);
    expect(b.camera.zoom, 3);
    a.focusRegion(0);
    expect(b.camera.zoom, a.camera.zoom);
    expect(b.camera.center, a.camera.center);
    expect(b.bar, isEmpty);
    expect(b.scale, isNull);
    expect(b.items, isEmpty);
    expect(b.layers, contains('labels'));
    await a.calculate();
    expect(a.rows.single['单位'], 'μm²');
    a.selectTool('length');
    a.pick(const Offset(60, 50));
    a.flush();
    expect(a.savedDraft, isTrue);
    expect(file.file.readAsStringSync(), isNot(contains(_image)));
    expect(file.file.readAsStringSync(), isNot(contains('数值')));
    a.dispose();

    final restored = await _doc(api, draft: ToolDraftFile(directory, key));
    expect(restored.restored, isTrue);
    expect(restored.confirmed, isFalse);
    expect(restored.direction, 'axial');
    expect(restored.magnification, '20×');
    expect(restored.items.single.label, 'ROI 1');
    expect(restored.points.single, const Offset(60, 50));
    expect(restored.rows, isEmpty);
    expect(restored.canArchive, isFalse);
    restored.dispose();

    final altered = ToolDraftFile(directory, key);
    final data = altered.open();
    altered.update({...data, 'photo_sha256': 'stale'});
    final before = file.file.readAsStringSync();
    final blocked = await _doc(api, draft: ToolDraftFile(directory, key));
    expect(blocked.persistenceError, isNotNull);
    expect(blocked.bar, isEmpty);
    _calibrate(blocked);
    blocked.dispose();
    expect(file.file.readAsStringSync(), before);
  });

  test('标尺失效、过期预览、归档版本修订和撤销不会串用旧读数', () async {
    final api = _Api();
    addTearDown(api.close);
    final d = await _doc(api);
    addTearDown(d.dispose);
    _calibrate(d);
    _region(d);
    d.configure('label', 'pending');
    expect(d.canPreview, isFalse);
    d.cancelPoints();
    await d.calculate();
    expect(d.canArchive, isTrue);
    d.configure('length', '100');
    expect(d.stale, isTrue);
    expect(d.confirmed, isFalse);
    expect(d.recordedAt, isNull);
    expect(d.rows, isEmpty);
    expect(await d.archive(), isNull);
    d.confirm(true);
    api.waiting = Completer<void>();
    final old = d.calculate();
    d.configure('unit', 'mm');
    api.waiting!.complete();
    await old;
    expect(d.confirmed, isFalse);
    expect(d.rows, isEmpty);
    d.confirm(true);
    await d.calculate();
    expect(d.rows.single['单位'], 'mm²');
    final saved = await d.archive();
    expect(saved?['params']['provenance']['parent'], 'obsa');
    final frozen = await _doc(api, record: saved);
    addTearDown(frozen.dispose);
    expect(frozen.frozen, isTrue);
    expect(frozen.canArchive, isFalse);
    frozen.removeRegion(0);
    expect(frozen.items, hasLength(1));
    frozen.revise();
    expect(frozen.confirmed, isFalse);
    frozen.configure('length', '25');
    expect(frozen.rows, isEmpty);
    frozen.discard();
    expect(frozen.frozen, isTrue);
    expect(frozen.length, '100.0');
    expect(frozen.rows.single['单位'], 'mm²');
  });

  test('照片来源未核对或点位越界时不能校准', () async {
    final api = _Api()..mismatch = true;
    addTearDown(api.close);
    final d = MicroDocument(api: api, project: 'p', asset: _asset('a'));
    addTearDown(d.dispose);
    await d.open();
    expect(d.hasPhoto, isFalse);
    expect(d.error, isNotNull);
    api.mismatch = false;
    await d.open();
    d.pick(const Offset(0, -1));
    d.pick(const Offset(201, 149));
    d.pick(const Offset(double.nan, 1));
    expect(d.points, isEmpty);
    d.pick(const Offset(1, 1));
    d.pick(const Offset(1.5, 1.5));
    d.applyPoints();
    expect(d.validBar, isFalse);
    expect(d.canPreview, isFalse);
    expect(d.error, isNotNull);
  });

  test('保留正在编辑和并排查看的图片，只回收闲置的大图', () async {
    final api = _Api();
    addTearDown(api.close);
    final sessions = MicroStudioSessions(api, () => null);
    addTearDown(sessions.dispose);
    Future<MicroDocument> open(String id) async {
      final doc = sessions.obtain('p', _asset(id), _record(id));
      await doc.open();
      return doc;
    }

    final a = await open('a');
    _calibrate(a);
    final b = await open('b');
    a.setComparison(b);
    final old = await open('d');
    for (final id in ['e', 'f', 'g', 'h', 'i']) {
      await open(id);
    }
    expect(sessions.items.length, 6);
    expect(a.hasPhoto, isTrue);
    expect(b.hasPhoto, isTrue);
    expect(old.image, isNull);
    expect((await open('a')).scale, .5);
    final noPhoto = MicroDocument(api: api, project: 'p', asset: _asset('c'));
    addTearDown(noPhoto.dispose);
    await noPhoto.open();
    expect(noPhoto.loaded, isTrue);
    expect(noPhoto.hasPhoto, isFalse);
    expect(noPhoto.editable, isFalse);
  });

  testWidgets('独立英文窗口保留新版标尺元数据，修订倍率后必须重新核对', (t) async {
    final api = _Api();
    addTearDown(api.close);
    final doc = await _doc(api);
    addTearDown(doc.dispose);
    _calibrate(doc);
    _region(doc);
    await doc.calculate();
    final result = (await doc.archive())!;
    addTearDown(() => t.binding.setSurfaceSize(null));
    await t.binding.setSurfaceSize(const Size(1000, 705));
    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.dark, Brightness.dark),
        home: Scaffold(
            body: MicroscopyDialog(
                api: api,
                project: 'p',
                record: result,
                source: {...api.view, 'asset_sha256': 'a' * 64},
                english: true))));
    await t.pumpAndSettle();
    expect(find.text('20×'), findsOneWidget);
    expect(find.text('axial'), findsOneWidget);
    final verified = find.textContaining('Same plane, square pixels');
    await _click(t, verified);
    await _click(t, find.text('Calculate'));
    expect(api.calls.last['options']['calibration']['magnification'], '20×');
    await t.drag(find.byType(ListView), const Offset(0, 670));
    await t.pumpAndSettle();
    await t.enterText(find.byKey(const Key('micro-pro-magnification')), '40×');
    await t.pumpAndSettle();
    expect(
        t
            .widget<FilledButton>(find.widgetWithText(FilledButton, 'Archive'))
            .onPressed,
        isNull);
    await _click(t, verified);
    await _click(t, find.text('Calculate'));
    final opts = api.calls.last['options'];
    expect(opts['asset_sha256'], 'a' * 64);
    expect(opts['calibration']['magnification'], '40×');
    expect(opts['calibration']['direction'], 'axial');
    expect(DateTime.parse(opts['calibration']['recorded_at']).isUtc, isTrue);
    expect(result['params']['calibration']['magnification'], '20×');
    expect(t.takeException(), isNull);
    await t.pumpWidget(const SizedBox.shrink());
  });

  testWidgets('画布选点、ROI 表格回跳与图层切换在中英深浅及窄窗口可用', (t) async {
    final api = _Api();
    addTearDown(api.close);
    final a = await _doc(api);
    addTearDown(a.dispose);
    final b = await _doc(api, id: 'b');
    addTearDown(b.dispose);
    addTearDown(() => t.binding.setSurfaceSize(null));
    Future<void> mount(Size size, {bool en = false}) async {
      await t.binding.setSurfaceSize(size);
      final center = MicroStudioView(
          doc: a,
          english: en,
          run: (_) async {},
          inspect: () {},
          compare: () => a.setComparison(b),
          activateOther: () {},
          archive: () {},
          discard: a.discard);
      final right = MicroStudioInspector(
          doc: a,
          english: en,
          run: (_) async {},
          info: const SizedBox.shrink(),
          archive: () {},
          discard: a.discard);
      await t.pumpWidget(MaterialApp(
          theme: buildTheme(en ? Tok.dark : Tok.light,
              en ? Brightness.dark : Brightness.light),
          home: Scaffold(
              body: Row(children: [
            Expanded(child: center),
            if (size.width > 640)
              SizedBox(width: 284, child: SingleChildScrollView(child: right)),
          ]))));
      await t.pumpAndSettle();
    }

    await mount(const Size(1366, 768));
    final canvas = find.byKey(const Key('micro-canvas'));
    Future<void> point(Offset pixel) async {
      final frame = t.getRect(canvas);
      final view = a.camera.destination(frame.size, a.native);
      final local = Offset(view.left + view.width * pixel.dx / 200,
          view.top + view.height * pixel.dy / 150);
      await t.tapAt(frame.topLeft + local);
      await t.pumpAndSettle();
    }

    await point(const Offset(20, 20));
    await point(const Offset(120, 20));
    await _tap(t, 'micro-add');
    expect((a.bar.last - a.bar.first).distance, closeTo(100, 1e-7));
    for (final field in {
      'length': '50',
      'source': 'slide',
      'magnification': '20×',
      'direction': 'axial'
    }.entries) {
      final target = find.byKey(Key('micro-field-${field.key}'));
      await t.ensureVisible(target);
      await t.enterText(target, field.value);
      await t.pumpAndSettle();
    }
    await _tap(t, 'micro-confirm');
    expect(a.confirmed, isTrue);
    await _tap(t, 'micro-tool-area');
    for (final p in [
      const Offset(50, 20),
      const Offset(60, 60),
      const Offset(90, 80)
    ]) {
      await point(p);
    }
    await _tap(t, 'micro-add');
    await _tap(t, 'micro-calculate');
    expect(a.preview, isNotNull);
    expect(find.text('12.5 μm²'), findsOneWidget);
    Offset screenPixel(Offset source) {
      final frame = t.getRect(canvas);
      final image = a.camera.destination(frame.size, a.native);
      return frame.topLeft + image.topLeft +
          Offset(image.width*source.dx/200,image.height*source.dy/150);
    }
    final captured = a.items.single.points;
    final prior = a.preview;
    final edit = await t.startGesture(screenPixel(captured.last));
    await edit.moveTo(screenPixel(const Offset(110,85)));
    await t.pump();
    expect(a.items.single.points, same(captured));
    await edit.up();
    await t.pumpAndSettle();
    expect(a.items.single.points.last.dx, closeTo(110,1e-6));
    expect(a.preview,isNull);
    expect(a.canArchive,isFalse);
    expect(a.confirmed,isTrue);
    a.geometryHistory(false);
    await t.pumpAndSettle();
    expect(a.preview,same(prior));
    expect(a.items.single.points,captured);
    final moveScale = await t.startGesture(screenPixel(a.bar.last));
    await moveScale.moveTo(screenPixel(const Offset(145,20)));
    await t.pump();
    await moveScale.up();
    await t.pumpAndSettle();
    expect(a.confirmed,isFalse);
    expect(a.canArchive,isFalse);
    expect(b.scale,isNull);
    a.geometryHistory(false);
    await t.pumpAndSettle();
    expect(a.confirmed,isTrue);
    expect(a.preview,same(prior));
    final abort = await t.startGesture(screenPixel(captured.last));
    await abort.moveTo(screenPixel(const Offset(115,94)));
    await t.pump();
    await abort.cancel();
    await t.pumpAndSettle();
    expect(a.items.single.points,captured);
    expect(a.preview, same(prior));
    await _tap(t, 'micro-layer-area');
    expect(a.layers, isNot(contains('area')));
    await _tap(t, 'micro-row-0');
    expect(a.layers, contains('area'));
    expect(a.camera.zoom, greaterThan(1));
    expect(a.chosen, 0);
    await _click(t, find.text('双图对照'));
    await _click(t, find.text('联动缩放'));
    expect(b.camera.zoom, a.camera.zoom);
    await t.sendEventToBinding(PointerScrollEvent(
        position: t.getCenter(canvas), scrollDelta: const Offset(0, -100)));
    await t.pumpAndSettle();
    expect(b.camera.zoom, a.camera.zoom);
    expect(b.scale, isNull);
    await mount(const Size(960, 610), en: true);
    expect(find.text('Link zoom'), findsOneWidget);
    await mount(const Size(420, 500), en: true);
    expect(find.byKey(const Key('micro-reference')), findsOneWidget);
    expect(t.takeException(), isNull);
    await t.pumpWidget(const SizedBox.shrink());
  });

  testWidgets('照片快速预览关闭无写入，确认后传递所见照片版本与目标样品', (t) async {
    final api = _Api();
    addTearDown(api.close);
    addTearDown(() => t.binding.setSurfaceSize(null));
    await t.binding.setSurfaceSize(const Size(550, 570));
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Builder(
                builder: (context) => TextButton(
                    onPressed: () => showDialog<void>(
                        context: context,
                        builder: (_) => MicroImportDialog(
                            api: api,
                            path: 'image.jpg',
                            inspected: api.view,
                            samples: const [],
                            current: null,
                            english: true)),
                    child: const Text('open'))))));
    await _click(t, find.text('open'));
    await _tap(t, 'micro-import-close');
    expect(api.calls, isEmpty);
    await _click(t, find.text('open'));
    await t.enterText(find.byKey(const Key('micro-sample-name')), 'Quartz');
    await t.pumpAndSettle();
    await _tap(t, 'micro-import-save');
    expect(find.byType(MicroImportDialog), findsNothing);
    expect(api.calls.map((m) => m['url']), [
      microPath,
      '/api/desktop/project/create',
      '/api/desktop/project/observe'
    ]);
    expect(api.calls.last['project'], 'p');
    expect(api.calls.last['photo_sha256'], 'f' * 64);
    expect(t.takeException(), isNull);
  });

  testWidgets('样品原件中心可直接测量、归档、查看冻结结果并切回另一照片', (t) async {
    final api = _Api();
    addTearDown(api.close);
    await t.binding.setSurfaceSize(const Size(1500, 960));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final key = GlobalKey<ProjectsState>();
    late final StudioHub hub;
    hub = StudioHub(
        execute: (action) => key.currentState!.runStudio(action),
        current: () => key.currentState!.commandContext,
        report: (_) {},
        isEnglish: () => false,
        context: () => key.currentContext!);
    addTearDown(hub.dispose);
    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
        home: Scaffold(body: ProjectsDialog(key: key, api: api, studio: hub))));
    await t.pumpAndSettle();
    final scene = find.byType(MicroStudioView);
    final a = t.widget<MicroStudioView>(scene).doc;
    expect(a.hasPhoto, isTrue);
    expect(key.currentState!.commandContext.hasPhoto, isTrue);
    _calibrate(a);
    _region(a);
    await a.calculate();
    await t.pumpAndSettle();
    await _tap(t, 'micro-archive');
    await _tap(t, 'micro-save-version');
    expect(api.records.first['operation'], microOp);
    final saved = t.widget<MicroStudioView>(scene).doc;
    expect(saved.frozen, isTrue);
    expect(saved.rows.single['单位'], 'μm²');
    await _click(t, find.text('双图对照'));
    await _click(
        t,
        find.descendant(
            of: find.byType(SimpleDialog),
            matching: find.textContaining('b.json')));
    final side = saved.companion!;
    expect(side.hasPhoto, isTrue);
    expect(side.asset['id'], 'b');
    expect(side.items, isEmpty);
    expect(side.scale, isNull);
    await _click(t, find.byTooltip('切换到对照原件'));
    expect(t.widget<MicroStudioView>(scene).doc, same(side));
    expect(t.takeException(), isNull);
    await t.pumpWidget(const SizedBox.shrink());
  });

  testWidgets('关联只携带已选同一样品的光谱、CIF 或 XRD 标识和摘要', (t) async {
    final api = _Api();
    addTearDown(api.close);
    api.assets.addAll([
      {..._asset('x'), 'kind': 'xrd', 'name': 'powder.csv'},
      {..._asset('s'), 'kind': 'structure', 'name': 'quartz.cif'},
    ]);
    await t.binding.setSurfaceSize(const Size(1024, 800));
    addTearDown(() => t.binding.setSurfaceSize(null));
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Builder(
                builder: (context) => TextButton(
                    onPressed: () => showDialog<void>(
                        context: context,
                        builder: (_) => MicroImportDialog(
                            api: api,
                            path: 'image.jpg',
                            inspected: api.view,
                            samples: const [
                              {'id': 'p', 'name': 'Quartz'}
                            ],
                            current: 'p',
                            english: true)),
                    child: const Text('open'))))));
    await _click(t, find.text('open'));
    await _tap(t, 'gem-links');
    expect(find.byKey(const Key('gem-link-a')), findsNothing);
    await _tap(t, 'gem-link-x');
    await _tap(t, 'gem-link-s');
    await _tap(t, 'gem-link-confirm');
    expect(api.calls, isEmpty);
    await _tap(t, 'micro-import-save');
    expect(api.calls.single['related'], [
      {'id': 'x', 'sha256': 'x' * 64},
      {'id': 's', 'sha256': 's' * 64}
    ]);
    expect(t.takeException(), isNull);
  });

  testWidgets('英文观察表保留双折射零值并拒绝反向折射率', (t) async {
    final api = _Api();
    addTearDown(api.close);
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: GemDialog(
                api: api, project: 'p', name: 'Quartz', english: true))));
    await t.pumpAndSettle();
    Finder field(String name) => find.byKey(ValueKey('gem-observation-$name'));
    await t.enterText(field('样品编号'), 'P01');
    await t.enterText(field('折射率下限'), '1.9');
    await t.enterText(field('折射率上限'), '1.4');
    await t.pumpAndSettle();
    expect(
        find.textContaining('lower refractive index cannot'), findsOneWidget);
    await t.enterText(field('折射率下限'), '1.4');
    await t.enterText(field('双折射实测值'), '0');
    await t.pumpAndSettle();
    expect(
        t
            .widget<FilledButton>(
                find.widgetWithText(FilledButton, 'Save observation'))
            .onPressed,
        isNotNull);
  });
}
