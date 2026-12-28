import 'dart:async';

import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/gsas_refine.dart';
import 'package:crystal_ui/ui/professional_components.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

const pixel =
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';
const route = '/api/desktop/crystallography/gsas/run';
const jobs = '/api/desktop/jobs';
const pattern = {
  'id': 'observed',
  'name': 'raw.csv',
  'sha256': 'source-hash',
  'metadata': {
    'channels': ['I', 'σ(I)'],
    'conditions': {'wavelength_angstrom': 1.5406}
  },
};
const phases = [
  {
    'id': 'al',
    'kind': 'structure',
    'name': 'Al.cif',
    'sha256': 'aaaaaaaaaaaa1234'
  },
  {
    'id': 'ni',
    'kind': 'structure',
    'name': 'Ni.cif',
    'sha256': 'bbbbbbbbbbbb1234'
  },
];
const specimen = {
  'source_sha256': 'source-hash',
  'phases': ['al', 'ni'],
  'phase_sha256': ['aaaaaaaaaaaa1234', 'bbbbbbbbbbbb1234'],
  'weights': 'sigma',
  'channel': 0,
  'sigma_channel': 1,
  'wavelength': 1.5406,
  'stages': ['background', 'scale', 'cell', 'zero'],
  'cycles': 5,
  'background_terms': 3,
  'excluded_ranges': [
    [30.0, 32.0]
  ],
  'instrument': {
    'Zero': 0.036,
    'Polariz.': 0.7,
    'U': 2,
    'V': -2,
    'W': 5,
    'X': 0.5,
    'Y': 0.4,
    'Z': 0,
    'SH/L': 0.002
  },
};

class RefinementFixture extends Api {
  RefinementFixture() : super('http://localhost');
  final actions = <String>[];
  bool componentsReady = true, rejectComponents = false, staleReview = false;
  bool stalePhase = false, corruptReview = false;
  String? state;
  String saved = '';
  Map? submitted;
  Completer<Map>? lateProgress;
  Map job({String? override}) => {
        'id': '0123456789abcdef0123456789abcdef',
        'project': 'current',
        'asset': 'observed',
        'status': override ?? state,
        'created': '2026-01-01',
        'percent': 52,
        'message': state == 'failed' ? '计算未收敛' : '当前进度',
        if (state == 'done') 'result': 'archived',
      };

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path == componentRoute) {
      actions.add('component');
      if (rejectComponents) throw ApiError('组件服务不可用');
      return {
        'ready': componentsReady,
        'linked': false,
        'available': true,
        'version': 'v5.11.2',
        'publisher': 'APS',
        'download_bytes': 1,
        'candidates': [],
        'sources': [],
      };
    }
    expect(body['project'], 'current');
    expect(body['asset'], 'observed');
    if (path == route) {
      actions.add('run');
      submitted = body['options'];
      state = 'running';
      return job();
    }
    expect(path, jobs);
    final action = body['action'] as String;
    actions.add(action);
    if (action != 'list') expect(body['id'], job()['id']);
    switch (action) {
      case 'list':
        return {
          'jobs': [if (state != null) job()]
        };
      case 'status':
        if (lateProgress != null) return lateProgress!.future;
        return job();
      case 'review':
        return {
          ...job(),
          if (staleReview) 'asset': 'wrong-pattern',
          'params': {...(submitted ?? specimen), 'engine_version': '5.11.2'},
          'review_sha256': 'review-id-and-payload',
          'summary': '双相复核',
          'warnings': ['这是合成数据'],
          'metrics': {'Rwp': 3.2},
          'figure':
              corruptReview ? 'AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA' : pixel,
          'refinement': {
            'phases': [
              for (final e in phases.asMap().entries)
                {
                  'alias': 'P0${e.key + 1}',
                  'name': e.value['name'],
                  'asset': e.value['id'],
                  'sha256':
                      stalePhase && e.key == 0 ? 'stale-id' : e.value['sha256'],
                  'space_group': 'Fm-3m',
                  'cell': {
                    'length_a': 4.0,
                    'length_b': 4.0,
                    'length_c': 4.0,
                    'angle_alpha': 90.0,
                    'angle_beta': 90.0,
                    'angle_gamma': 90.0,
                    'volume': 64.0
                  },
                  'cell_esd': {
                    'length_a': 0.01,
                    'length_b': 0.01,
                    'length_c': 0.01
                  },
                  'scale': 1.5
                }
            ],
            'stages': [
              {
                'stage': 'cell',
                'rwp': 3.2,
                'converged': true,
                'variables': [
                  {'name': 'a_0', 'value': 4.01, 'esd': 0.001}
                ]
              }
            ],
            'log': ['合成日志'],
          },
        };
      case 'cancel':
        state = 'cancelled';
        return job();
      case 'retry':
        state = 'running';
        return job();
      case 'archive':
        expect(body['review_sha256'], 'review-id-and-payload');
        state = 'done';
        return job();
      case 'discard':
        state = 'discarded';
        return job();
      default:
        throw StateError(action);
    }
  }
}

Future<void> open(WidgetTester tester, RefinementFixture api,
    {Size size = const Size(655, 400),
    bool english = false,
    List assets = phases,
    Map? previous,
    double scale = 1}) async {
  tester.view.devicePixelRatio = 1;
  tester.view.physicalSize = size;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
  await tester.pumpWidget(MaterialApp(
    builder: (context, child) => MediaQuery(
        data: MediaQuery.of(context)
            .copyWith(textScaler: TextScaler.linear(scale)),
        child: child!),
    home: Scaffold(
        body: Builder(
            builder: (context) => TextButton(
                  onPressed: () async {
                    api.saved = await showDialog<String>(
                            context: context,
                            builder: (_) => GsasRefinementDialog(
                                  api: api,
                                  project: 'current',
                                  asset: pattern,
                                  assets: assets,
                                  previous: previous,
                                  english: english,
                                )) ??
                        '';
                  },
                  child: const Text('Open'),
                ))),
  ));
  await tester.tap(find.text('Open'));
  await tester.pumpAndSettle();
}

Future<void> focus(WidgetTester tester, Finder target) async {
  if (target.evaluate().isEmpty) {
    await tester.scrollUntilVisible(target, 135,
        maxScrolls: 28,
        scrollable: find
            .descendant(
                of: find.byType(ListView).first,
                matching: find.byType(Scrollable))
            .first);
  }
  await tester.ensureVisible(target);
  await tester.pumpAndSettle();
}

Future<void> press(WidgetTester tester, String name) async {
  final target = find.text(name);
  await focus(tester, target);
  await tester.tap(target);
  await tester.pumpAndSettle();
}

Future<void> configure(WidgetTester tester) async {
  await press(tester, '填入铝镍合成练习参数');
  await press(tester, '已核对 2θ、波长和权重');
  await press(tester, '已核对本谱的仪器参数');
}

// Flutter decodes memory images in the native engine. Advancing only the
// fake test clock will not necessarily deliver the image's first frame.
Future<void> waitForPreview(WidgetTester tester, {bool corrupt = false}) async {
  final result = corrupt
      ? find.textContaining('图像解码失败')
      : find.byWidgetPredicate((w) => w is RawImage && w.image != null);
  for (int i = 0; i < 30 && result.evaluate().isEmpty; i++) {
    await tester
        .runAsync(() => Future<void>.delayed(const Duration(milliseconds: 12)));
    await tester.pumpAndSettle();
  }
  expect(result, findsOneWidget);
}

void main() {
  testWidgets(
      'real controls fill the exercise, require calibration review and archive the preview token',
      (tester) async {
    final api = RefinementFixture();
    await open(tester, api);
    await configure(tester);
    final zero = find.widgetWithText(TextFormField, 'Zero');
    await focus(tester, zero);
    await tester.enterText(zero, '0.039');
    await tester.pumpAndSettle();
    await press(tester, '开始精修');
    expect(api.submitted, isNull);
    expect(find.textContaining('请核对测量与仪器参数'), findsOneWidget);
    await press(tester, '已核对本谱的仪器参数');
    await press(tester, '开始精修');
    expect(api.submitted!['phases'], ['al', 'ni']);
    expect(api.submitted!['phase_sha256'],
        [phases.first['sha256'], phases.last['sha256']]);
    expect(api.submitted!['source_sha256'], pattern['sha256']);
    expect(api.submitted!['instrument']['Zero'], .039);
    expect(api.submitted!['stages'], specimen['stages']);
    expect(api.submitted!['excluded_ranges'], [
      [30.0, 32.0]
    ]);
    expect(find.text('取消计算'), findsOneWidget);
    expect(api.actions, isNot(contains('archive')));
    api.state = 'review';
    await tester.pump(const Duration(milliseconds: 750));
    await tester.pumpAndSettle();
    expect(find.text('双相复核'), findsOneWidget);
    expect(find.byType(InteractiveViewer), findsOneWidget);
    await waitForPreview(tester);
    await press(tester, '适应窗口');
    await press(tester, '原件与精修条件');
    expect(find.textContaining('波长 1.5406 Å'), findsOneWidget);
    expect(find.textContaining('标准差列 2 · 1/σ²'), findsOneWidget);
    expect(find.textContaining('Zero = 0.039°'), findsOneWidget);
    await press(tester, 'Al.cif · Fm-3m');
    expect(find.textContaining('标准不确定度'), findsOneWidget);
    expect(find.textContaining('a (Å)  4.0 ± 0.01'), findsOneWidget);
    expect(find.textContaining('V (Å³)  64.0 ± —'), findsOneWidget);
    expect(find.textContaining('length_a'), findsNothing);
    await press(tester, '晶胞参数 · Rwp 3.2%');
    expect(find.text('4.01 ± 0.001'), findsOneWidget);
    await press(tester, '计算日志');
    expect(find.text('合成日志'), findsOneWidget);
    expect(api.actions, isNot(contains('archive')));
    await press(tester, '确认归档');
    expect(api.actions.where((a) => a == 'archive'), hasLength(1));
    expect(api.saved, 'archived');
    expect(tester.takeException(), isNull);
  });

  testWidgets(
      'pending results remain reviewable without an installed runtime; discard has a second decision',
      (tester) async {
    final api = RefinementFixture()
      ..state = 'review'
      ..rejectComponents = true;
    await open(tester, api, size: const Size(520, 330));
    expect(find.text('双相复核'), findsOneWidget);
    expect(api.actions, ['list', 'review']);
    await press(tester, '放弃结果');
    await press(tester, '保留');
    expect(api.actions, isNot(contains('discard')));
    await press(tester, '放弃结果');
    await press(tester, '放弃');
    expect(api.actions, contains('discard'));
    expect(api.actions, isNot(contains('archive')));
    expect(tester.takeException(), isNull);
  });

  testWidgets('a mismatched sample cannot be reviewed or archived',
      (tester) async {
    final api = RefinementFixture()
      ..state = 'review'
      ..staleReview = true;
    await open(tester, api);
    expect(find.textContaining('任务与当前样品'), findsOneWidget);
    expect(find.text('双相复核'), findsNothing);
    await press(tester, '确认归档');
    expect(api.actions, isNot(contains('archive')));
    api.staleReview = false;
    await tester.tap(find.byTooltip('刷新任务'));
    await tester.pumpAndSettle();
    expect(find.text('双相复核'), findsOneWidget);
  });

  testWidgets('a changed phase blocks archive and a refresh can recover',
      (tester) async {
    final api = RefinementFixture()
      ..state = 'review'
      ..stalePhase = true;
    await open(tester, api, size: const Size(440, 325), scale: 1.2);
    expect(find.textContaining('原件或物相与当前样品不一致'), findsOneWidget);
    await press(tester, '确认归档');
    expect(api.actions, isNot(contains('archive')));
    api.stalePhase = false;
    await tester.tap(find.byTooltip('刷新任务'));
    await tester.pumpAndSettle();
    expect(find.text('双相复核'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets('an unreadable preview cannot be archived', (tester) async {
    final api = RefinementFixture()
      ..state = 'review'
      ..corruptReview = true;
    await open(tester, api);
    await waitForPreview(tester, corrupt: true);
    await press(tester, '确认归档');
    expect(api.actions, isNot(contains('archive')));
    expect(tester.takeException(), isNull);
  });

  testWidgets(
      'queued progress arriving after cancellation cannot replace the retry controls',
      (tester) async {
    final api = RefinementFixture()
      ..state = 'running'
      ..lateProgress = Completer<Map>();
    await open(tester, api);
    await tester.pump(const Duration(milliseconds: 750));
    expect(api.actions, contains('status'));
    final before = api.job();
    await press(tester, '取消计算');
    api.lateProgress!.complete(before);
    await tester.pumpAndSettle();
    expect(find.text('取消计算'), findsNothing);
    api.lateProgress = null;
    await press(tester, '原参数重试');
    expect(api.actions, contains('retry'));
    expect(find.text('取消计算'), findsOneWidget);
    await tester.tap(find.byTooltip('关闭 · 保留后台任务'));
    await tester.pumpAndSettle();
    expect(api.saved, '');
  });

  testWidgets('short display opens a single setup action and resumes on return',
      (tester) async {
    final api = RefinementFixture()..componentsReady = false;
    await open(tester, api,
        size: const Size(480, 345), scale: 1.22, english: true);
    expect(find.text('Set up component'), findsOneWidget);
    expect(find.text('Install or link'), findsNothing);
    await press(tester, 'Set up component');
    expect(find.byType(ProfessionalComponents), findsOneWidget);
    api.componentsReady = true;
    await tester.tap(find.byTooltip('Close'));
    await tester.pumpAndSettle();
    expect(find.text('Start refinement'), findsOneWidget);
    expect(api.actions, isNot(contains('run')));
    expect(tester.takeException(), isNull);
  });

  testWidgets(
      'short English review and errors leave a reachable refresh action',
      (tester) async {
    final api = RefinementFixture()
      ..state = 'review'
      ..stalePhase = true;
    await open(tester, api,
        size: const Size(430, 315), scale: 1.25, english: true);
    expect(find.textContaining('Pattern or phases changed'), findsOneWidget);
    expect(tester.takeException(), isNull);
    api.stalePhase = false;
    await tester.tap(find.byTooltip('Refresh'));
    await tester.pumpAndSettle();
    await waitForPreview(tester);
    await press(tester, 'Sources and settings');
    await press(tester, 'Save');
    expect(api.saved, 'archived');
    expect(tester.takeException(), isNull);
  });

  testWidgets('a removed phase from a previous version can be selected again',
      (tester) async {
    final api = RefinementFixture();
    await open(tester, api, previous: {
      'params': {
        ...specimen,
        'phases': ['al', 'obsolete']
      }
    });
    await press(tester, '已核对 2θ、波长和权重');
    expect(find.textContaining('部分历史物相已移除'), findsOneWidget);
    await press(tester, 'Ni.cif');
    await press(tester, '已核对本谱的仪器参数');
    await press(tester, '开始精修');
    expect(api.submitted!['phases'], ['al', 'ni']);
    await tester.tap(find.byTooltip('关闭 · 保留后台任务'));
    await tester.pumpAndSettle();
  });

  testWidgets('duplicate phase data are rejected before submission',
      (tester) async {
    final api = RefinementFixture();
    await open(tester, api, assets: [
      phases.first,
      {...phases.last, 'sha256': phases.first['sha256']}
    ]);
    await press(tester, '填入铝镍合成练习参数');
    await press(tester, '开始精修');
    expect(find.textContaining('相同的结构原件'), findsOneWidget);
    expect(api.submitted, isNull);
  });

  testWidgets('a pattern without a phase cannot start computation',
      (tester) async {
    final api = RefinementFixture();
    await open(tester, api, assets: const [], size: const Size(480, 355));
    expect(find.text('请先导入物相 CIF。'), findsOneWidget);
    await press(tester, '开始精修');
    expect(api.actions, isNot(contains('run')));
  });
}
