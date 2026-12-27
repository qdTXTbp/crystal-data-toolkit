import 'package:crystal_ui/ui/learning_center.dart';
import 'package:crystal_ui/ui/lesson_models.dart';
import 'package:crystal_ui/ui/learning_experiments.dart';
import 'package:crystal_ui/ui/projects.dart';
import 'package:crystal_ui/ui/beam_correction.dart';
import 'package:crystal_ui/ui/quantitation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'tutorial_test.dart' show DemoApi;

const lab = {
  'title': '双峰练习',
  'chapter': 'peaks',
  'key': 'twins',
  'track': '入门',
  'kind': 'raman',
  'mission': '找出两个峰',
  'minutes': 5,
  'steps': ['打开谱', '扣底', '观察'],
  'goal': '看见两条峰',
  'question': '基线？',
  'answers': ['错项', '正确项', '其他项'],
  'method': 'peaks'
};
const state = {'project': 'p', 'asset': 'a', 'original': 'r'};

class StudyApi extends DemoApi {
  Map progress = {};
  int verified = 0;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path == learningPath) {
      switch (body['action']) {
        case 'catalog':
          return {
            'lessons': [lab],
            'progress': progress,
            'chapters': [
              {
                'key': 'peaks',
                'title': '拉曼处理',
                'entry': '导入光谱',
                'topics': [
                  {'title': '基线方法', 'text': '线性扣底'}
                ]
              },
              {'key': 'other', 'title': '其他方法', 'entry': '其他', 'topics': []}
            ]
          };
        case 'start':
          progress = {
            'twins': {'updated': 'now', 'passed': 0}
          };
          return state;
        case 'answer':
          final yes = body['answer'] == 1;
          if (yes) progress['twins']['passed'] = 1;
          return {'ok': yes, 'passed': yes, 'feedback': '请核对两端'};
        case 'verify':
          expect(body['result'], 'r');
          verified++;
          return {'ok': true, 'feedback': '检测通过'};
      }
    }
    if (path.endsWith('/analyze')) {
      expect(body['operation'], 'peaks');
      expect(body['asset'], 'a');
      return record;
    }
    return super.postJson(path, body);
  }
}

class _BeamLessonApi extends StudyApi {
  @override
  Future<dynamic> getJson(String path) async {
    if (!path.contains('/project?id=')) return super.getJson(path);
    return <String, dynamic>{
      'id': 'p',
      'name': 'demo',
      'assets': [
        for (final name in ['sample', 'reference', 'unrelated'])
          <String, dynamic>{
            'id': name,
            'name': 'JASCO-$name.jws',
            'kind': 'uvvis',
            'suffix': '.jws',
            'metadata': {
              'axis': 'nm', 'points': 41,
              'channels': ['INTENSITY'], 'range': [500, 700],
              'jws': {
                'instrument': 'V-730', 'container': 'SPECMAN', 'version': 'R2.0.0',
                'start': 700, 'end': 500, 'step': -5, 'points': 41, 'axis': 'WAVELENGTH',
                'signals': [{'channel': 0, 'code': name == 'sample' ? 10 : 9, 'signal': 'INTENSITY'}],
              },
            },
          }
      ],
      'results': [],
    };
  }
}

class _QuantLessonApi extends StudyApi {
  @override
  Future<dynamic> getJson(String path) async {
    if (!path.contains('/project?id=')) return super.getJson(path);
    return <String, dynamic>{
      'id': 'p',
      'name': 'demo',
      'assets': [
        for (final name in ['未知', '标准1', '标准3', '标准6', '空白', '质控4', '其他'])
          <String, dynamic>{
            'id': name,
            'name': '定量练习-$name.csv',
            'kind': 'raman',
            'metadata': {
              'axis': 'cm⁻¹',
              'channels': ['counts'],
              'range': [450, 480]
            },
          }
      ],
      'results': [],
    };
  }
}

void main() {
  testWidgets('JASCO sample and reference scale together at 600 nm', (t) async {
    await t.pumpWidget(const MaterialApp(
        home: Scaffold(body: LessonModel(lesson: 'jasco_beams'))));
    expect(find.textContaining('700 ÷ 1400 = 0.50'), findsOneWidget);
    await t.drag(find.byType(Slider), const Offset(750, 0));
    await t.pumpAndSettle();
    expect(find.textContaining('1400 ÷ 2800 = 0.50'), findsOneWidget);
    await t.tap(find.byTooltip('重新尝试'));
    await t.pumpAndSettle();
    expect(find.textContaining('700 ÷ 1400 = 0.50'), findsOneWidget);
  });

  testWidgets('quantitation warm-up responds to QC failure and reset',
      (t) async {
    await t.pumpWidget(const MaterialApp(
        home: Scaffold(body: LessonModel(lesson: quantitationOp))));
    expect(find.textContaining('回收率 100%'), findsOneWidget);
    await t.drag(find.byType(Slider), const Offset(500, 0));
    await t.pumpAndSettle();
    expect(find.textContaining('质控未通过'), findsOneWidget);
    await t.tap(find.byTooltip('重新尝试'));
    await t.pumpAndSettle();
    expect(find.textContaining('回收率 100%'), findsOneWidget);
  });

  testWidgets('JASCO lab only opens its assigned sample and reference', (t) async {
    await t.binding.setSurfaceSize(const Size(1440, 1000));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = _BeamLessonApi();
    addTearDown(api.close);
    const ids = ['sample', 'reference'];
    await t.pumpWidget(MaterialApp(home: Scaffold(body: ProjectsDialog(
        api: api, practice: {
          ...lab, 'key': 'jasco_beams', 'kind': 'gem',
          'method': beamCorrectionOp, 'chapter': 'extensions',
          'title': '从两束原始光计算透过率',
          'state': {'project': 'p', 'asset': 'sample', 'jasco_assets': ids},
        }))));
    await t.pumpAndSettle();
    await t.tap(find.text('打开样品与参考校正'));
    await t.pump();
    await t.pump(const Duration(milliseconds: 400));
    final dialog = t.widget<BeamCorrectionDialog>(find.byType(BeamCorrectionDialog));
    expect(dialog.asset['id'], 'sample');
    expect(dialog.assets.map((v) => v['id']), ids);
    await t.tap(find.text('取消'));
    await t.pumpAndSettle();
    expect(api.verified, 0);
  });

  testWidgets('practice dialog receives only the issued spectra', (t) async {
    await t.binding.setSurfaceSize(const Size(1440, 1000));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = _QuantLessonApi();
    addTearDown(api.close);
    const ids = ['未知', '标准1', '标准3', '标准6', '空白', '质控4'];
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: ProjectsDialog(api: api, practice: {
      ...lab,
      'key': quantitationOp,
      'method': quantitationOp,
      'chapter': quantitationOp,
      'title': '用标准样反算未知浓度',
      'state': {'project': 'p', 'asset': '未知', 'quantitation_assets': ids},
    }))));
    await t.pumpAndSettle();
    await t.tap(find.text('打开光谱定量'));
    await t.pump();
    await t.pump(const Duration(milliseconds: 400));
    final dialog =
        t.widget<QuantitationDialog>(find.byType(QuantitationDialog));
    expect(dialog.asset['id'], '未知');
    expect(dialog.assets.map((v) => v['id']), ids);
    await t.tap(find.text('取消'));
    await t.pumpAndSettle();
    expect(api.verified, 0);
  });

  testWidgets('welcome opens the selected learning track or the handbook',
      (t) async {
    final visits = <String?>[];
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: LearningWelcome(
                open: visits.add, manual: () => visits.add('手册')))));
    for (final title in [
      '入门 · 找到双峰',
      '光谱 · 基线与拟合',
      '晶体 · 读懂 CIF',
      '宝石 · 记录与统计',
      '工作流 · 连接基线校正与寻峰',
      '学习中心 · 互动课程',
      '查阅说明书'
    ]) {
      await t.tap(find.text(title));
      await t.pumpAndSettle();
    }
    expect(visits, ['入门', '光谱', '晶体与衍射', '宝石与报告', '工作流', null, '手册']);
  });

  testWidgets('sample warm-ups respond without affecting the project',
      (t) async {
    for (final key in [
      'twins',
      'replay',
      'worksheet',
      'identifier',
      'methods',
      'review_fit',
      'paper',
      'print',
      'baseline',
      'smooth',
      'fit',
      'map',
      'unitcell',
      'plane',
      'neighbors',
      'residual',
      'ticks',
      'fieldbook',
      'spread'
    ]) {
      const kinds = {'twins': 'raman', 'ticks': 'xrd', 'spread': 'gem'};
      await t.pumpWidget(MaterialApp(
          home: Scaffold(
              body: SizedBox(
                  width: 420,
                  child: kinds.containsKey(key)
                      ? LearningExperiment(
                          key: ValueKey(key), kind: kinds[key]!)
                      : LessonModel(key: ValueKey(key), lesson: key)))));
      await t.pumpAndSettle();
      if (find.byType(Slider).evaluate().isNotEmpty)
        await t.drag(find.byType(Slider), const Offset(120, 0));
      if (find.byType(ChoiceChip).evaluate().isNotEmpty)
        await t.tap(find.byType(ChoiceChip).last);
      if (key == 'map') await t.tap(find.text('36'));
      await t.pumpAndSettle();
      if (key == 'map') expect(find.textContaining('找到了'), findsOneWidget);
      if (key == 'plane') expect(find.textContaining('1.6375'), findsOneWidget);
      expect(t.takeException(), isNull, reason: key);
    }
  });

  testWidgets('practice, quiz, search and resume on a narrow display',
      (t) async {
    await t.binding.setSurfaceSize(const Size(700, 860));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = StudyApi();
    bool submit = false;
    Future<void> open() async {
      await t.pumpWidget(MaterialApp(
          home: Scaffold(
              body: LearningCenter(
                  key: UniqueKey(),
                  api: api,
                  launch: (l) async {
                    expect(l['state'], state);
                    if (submit) api.progress['twins']['result'] = 'r';
                  },
                  legacy: () async {}))));
      await t.pumpAndSettle();
    }

    Future<void> tap(String title) async {
      final target = find.text(title).last;
      await t.ensureVisible(target);
      await t.pumpAndSettle();
      await t.tap(target);
      await t.pumpAndSettle();
    }

    await open();
    await t.drag(find.byType(Slider), const Offset(-260, 0));
    await t.pumpAndSettle();
    expect(find.textContaining('峰 2 / 2'), findsOneWidget);
    await tap('进入实操');
    expect(find.text('实操检查通过后即可答题。'), findsOneWidget);
    await open();
    submit = true;
    await tap('继续实操');
    await tap('错项');
    expect(find.textContaining('再试一次'), findsOneWidget);
    await tap('正确项');
    expect(find.text('已掌握 1 / 1'), findsOneWidget);
    await tap('查阅本课手册');
    await t.tap(find.byTooltip('打开目录'));
    await t.pumpAndSettle();
    await t.enterText(find.byType(TextField), '线性扣底');
    await t.pumpAndSettle();
    expect(find.text('其他方法'), findsNothing);
    await tap('拉曼处理');
    await tap('双峰练习');
    expect(find.text('回看结果与重练'), findsOneWidget);
  });

  testWidgets(
      'workbench runs the actual peaks dialog and checks only saved results',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1440, 1000));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final api = StudyApi();
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body:
                ProjectsDialog(api: api, practice: {...lab, 'state': state}))));
    await t.pumpAndSettle();
    for (final action in ['取消', '分析并保存']) {
      await t.tap(find.text('打开找峰'));
      await t.pump();
      await t.pump(const Duration(milliseconds: 400));
      expect(find.text('扣底'), findsOneWidget);
      await t.tap(find.byTooltip('上条提示'));
      await t.pump();
      expect(find.text('打开谱'), findsOneWidget);
      await t.tap(find.byTooltip('下条提示'));
      await t.pump();
      expect(find.text('扣底'), findsOneWidget);
      await t.tap(find.byTooltip('隐藏提示'));
      await t.pump();
      expect(find.text('扣底'), findsNothing);
      await t.tap(find.text(action));
      await t.pumpAndSettle();
      expect(api.verified, action == '取消' ? 0 : 1);
    }
    expect(find.text('返回答题'), findsOneWidget);
  });
}
