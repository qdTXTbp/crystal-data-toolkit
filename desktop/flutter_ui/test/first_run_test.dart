import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/first_run.dart';
import 'package:crystal_ui/ui/desktop_shell.dart';
import 'package:crystal_ui/theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class WizardApi extends Api {
  WizardApi() : super('http://localhost');
  Map? saved, installed, result;
  bool auto = false;
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path.endsWith('/updates')) {
      if (body['action'] == 'configure') auto = body['auto'];
      return {'auto': auto};
    }
    expect(path, setupPath);
    switch (body['action']) {
      case 'preferences':
        return {
          'completed': saved != null,
          'language': saved?['language'] ?? 'zh'
        };
      case 'catalog':
        return {
          'path': 'demo',
          'items': [
            {
              'key': 'guide',
              'size': '1 MB',
              'label': '离线手册与课程',
              'en': 'Offline handbook',
              'state': 'missing',
              'network': false
            },
            {
              'key': 'methods',
              'size': '< 1 MB',
              'label': '科研算法说明',
              'en': 'Algorithm guide',
              'state': 'missing',
              'network': false
            },
            {
              'key': 'demo',
              'size': '3 MB',
              'label': '测试包',
              'en': 'Example package',
              'filename': 'demo.zip',
              'state': 'missing',
              'network': true
            }
          ]
        };
      case 'save':
        saved = body;
        return body;
      case 'install':
        installed = body;
        return {
          'state': 'running',
          'stage': 'prepare',
          'done': [],
          'failed': [],
          'remaining': body['keys']
        };
      case 'status':
        return {
          'state': 'finished',
          'done': installed!['keys'],
          'failed': [],
          'remaining': []
        };
      default:
        fail('unexpected action');
    }
  }

  @override
  Future<dynamic> getJson(String path) async {
    expect(path, '/api/pick?kind=rruff');
    return {
      'paths': ['fixtures/demo.zip']
    };
  }
}

class RepairApi extends WizardApi {
  RepairApi({this.failure = false, this.waitForCancel = false});
  final bool failure, waitForCancel;
  bool cancelled = false, complete = false, repairing = false;
  final repairs = <Map<String, dynamic>>[];
  final actions = <String>[];

  Map status(String state) => {
    'action': 'repair_index', 'key': 'local', 'state': state, 'stage': 'verify',
    'remaining': state == 'finished' ? [] : ['local'],
    'done': complete ? ['local'] : [],
    'failed': state == 'finished' && failure
        ? [{'key': 'local', 'stage': 'verify', 'reason': 'failed'}] : [],
  };

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path != setupPath) return super.postJson(path, body);
    actions.add(body['action']);
    if (body['action'] == 'repair_index') {
      repairs.add(body);
      repairing = true;
      return status('running');
    }
    if (body['action'] == 'cancel') {
      cancelled = true;
      return status('running');
    }
    if (body['action'] == 'status' && repairing) {
      if (waitForCancel && !cancelled) return status('running');
      repairing = false;
      complete = !cancelled && !failure;
      return status(cancelled ? 'cancelled' : 'finished');
    }
    final result = await super.postJson(path, body);
    if (body['action'] == 'catalog') {
      final items = result['items'] as List;
      for (final key in ['local', 'blocked', 'study', 'ready']) {
        items.add(<String, Object>{
          'key': key, 'label': '参考库 $key', 'en': 'Reference $key',
          'size': '2 MB', 'filename': '$key.zip',
          'network': key != 'study', 'repairable': key != 'blocked',
          'state': (key == 'ready' || (key == 'local' && complete)) ? 'ready' : 'partial',
        });
      }
    }
    return result;
  }
}

class StudyApi extends WizardApi {
  StudyApi({this.guideReady = false});
  final bool guideReady;
  int opened = 0;

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (body['action'] == 'open_study') {
      expect(path, setupPath);
      expect(body, {'action': 'open_study'});
      opened++;
      return {'ok': true};
    }
    final response = await super.postJson(path, body);
    if (body['action'] != 'catalog') return response;
    response['study_path'] = r'demo\学习资料';
    final items = response['items'] as List;
    if (guideReady) items.first['state'] = 'ready';
    items.last['state'] = 'ready'; // A reference ZIP alone is not a study item.
    items.add(<String, Object>{
      'key': 'samples',
      'size': '< 1 MB',
      'label': '合成练习文件',
      'en': 'Synthetic practice files',
      'network': false,
      'examples_count': 43,
      'state': installed == null ? 'missing' : 'ready',
      'upgrade': installed == null,
      'path': r'demo\学习资料\practice',
    });
    return response;
  }
}

Future<void> click(WidgetTester t, String label) async {
  final target = find.text(label).last;
  await t.ensureVisible(target);
  await t.pumpAndSettle();
  await t.tap(target);
  await t.pumpAndSettle();
}

Future<WizardApi> open(WidgetTester t,
    {Size size = const Size(1120, 870), WizardApi? source}) async {
  await t.binding.setSurfaceSize(size);
  addTearDown(() => t.binding.setSurfaceSize(null));
  final api = source ?? WizardApi();
  await t.pumpWidget(MaterialApp(
      theme: buildTheme(Tok.light, Brightness.light),
      home: Scaffold(
          body: Builder(
              builder: (c) => TextButton(
                  onPressed: () async {
                    api.result = await showDialog<Map>(
                        context: c,
                        builder: (_) => FirstRunDialog(
                            api: api, language: 'zh', first: true));
                  },
                  child: const Text('open'))))));
  await click(t, 'open');
  return api;
}

void main() {
  testWidgets('first launch prompts once, then settings may reopen', (t) async {
    final api = WizardApi();
    bool english = false;
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Builder(
                builder: (context) => Column(children: [
                      for (final initial in [true, false])
                        TextButton(
                            onPressed: () => openSetup(context, api,
                                startup: initial,
                                applyEnglish: (v) => english = v),
                            child: Text(initial ? 'launch' : 'settings'))
                    ])))));
    await click(t, 'launch');
    final logo = t.widget<Image>(find.byKey(const Key('setup-logo')));
    expect((logo.image as AssetImage).assetName, 'assets/logo.png');
    await click(t, 'English');
    await click(t, 'Skip setup');
    expect(english, true);
    english = false;
    await click(t, 'launch');
    expect(english, true);
    expect(find.byType(FirstRunDialog), findsNothing);
    await click(t, 'settings');
    expect(find.text('Cancel'), findsOneWidget);
    await click(t, 'Cancel');
  });
  testWidgets('first run may defer or skip with language only', (t) async {
    final api = await open(t, size: const Size(690, 520));
    await click(t, '下次提醒');
    expect(api.saved, isNull);
    await click(t, 'open');
    await click(t, 'English');
    await click(t, 'Skip setup');
    expect(api.result?['language'], 'en');
    expect(api.installed, isNull);
  });
  testWidgets('older catalog works without study folder or example metadata',
      (t) async {
    await open(t);
    await click(t, '下一步');
    await click(t, '下一步');
    expect(find.byKey(const Key('setup-open-study')), findsNothing);
    expect(find.text('demo'), findsOneWidget);
    expect(find.textContaining('新版副本'), findsNothing);
  });

  testWidgets('update keeps earlier files and opens newly installed examples',
      (t) async {
    final api = StudyApi();
    await open(t, size: const Size(690, 520), source: api);
    await click(t, '下一步');
    await click(t, '下一步');
    expect(find.textContaining('新版副本'), findsOneWidget);
    expect(find.textContaining('43 份文件'), findsOneWidget);
    expect(find.textContaining('XLSX、GSAS-II'), findsOneWidget);
    expect(find.byKey(const Key('setup-open-study')), findsNothing);
    await click(t, '合成练习文件');
    await click(t, '下一步');
    expect(find.textContaining('旧版和已有文件将保留'), findsOneWidget);
    expect(api.installed, isNull);
    await click(t, '确认离线安装');
    await t.pump(const Duration(milliseconds: 500));
    await t.pumpAndSettle();
    expect(api.installed?['keys'], ['samples']);
    expect(api.installed?['online'], false);
    expect(api.opened, 0);
    expect(find.text(r'demo\学习资料\practice'), findsOneWidget);
    await click(t, '打开学习资料目录');
    expect(api.opened, 1);
    await click(t, '返回组件页');
    expect(find.textContaining('新版副本'), findsNothing);
    await click(t, '打开学习资料目录');
    expect(api.opened, 2);
    expect(t.takeException(), isNull);
  });

  testWidgets('English setup can open existing materials without installation',
      (t) async {
    final api = StudyApi(guideReady: true);
    await open(t, source: api);
    await click(t, 'English');
    await click(t, 'Next');
    await click(t, 'Next');
    expect(find.textContaining('an updated copy offline'), findsOneWidget);
    expect(find.textContaining('43 files for XLSX, GSAS-II'), findsOneWidget);
    expect(find.text(r'demo\学习资料'), findsOneWidget);
    await click(t, 'Open learning materials folder');
    expect(api.opened, 1);
    expect(api.installed, isNull);
  });

  testWidgets('select just the offline algorithm guide', (t) async {
    final api = await open(t);
    for (final label in [
      'English',
      'Next',
      'Next',
      'Algorithm guide',
      'Next'
    ]) {
      await click(t, label);
    }
    expect(api.installed, isNull);
    await click(t, 'Install offline');
    expect(api.installed?['keys'], ['methods']);
    expect(api.installed?['online'], false);
  });
  testWidgets('workflow track can be chosen without installing components',
      (t) async {
    final api = await open(t);
    for (final label in ['下一步', '工作流 · 连接基线校正与寻峰', '下一步', '下一步', '完成并开始学习']) {
      await click(t, label);
    }
    expect(api.installed, isNull);
    expect(api.result?['track'], '工作流');
  });

  testWidgets('language and chosen course are confirmed without network',
      (t) async {
    final api = await open(t);
    for (final label in [
      'English',
      'Next',
      'Crystal structure and XRD',
      'Next',
      'Offline handbook',
      'Next'
    ]) {
      await click(t, label);
    }
    expect(api.installed, isNull);
    await click(t, 'Install offline');
    expect(api.installed?['keys'], ['guide']);
    expect(api.installed?['online'], false);
    await click(t, 'Finish and start learning');
    expect(api.result?['track'], '晶体与衍射');
    expect(api.auto, false);
  });
  testWidgets('local ZIP never requests web download', (t) async {
    final api = await open(t);
    for (final label in [
      '下一步',
      '下一步',
      'RRUFF 矿物参考库',
      '选择本机 ZIP',
      '下一步',
      '确认离线安装',
      '完成设置'
    ]) {
      await click(t, label);
    }
    expect(api.installed?['local'], {'demo': 'fixtures/demo.zip'});
    expect(api.installed?['online'], false);
  });
  testWidgets('web download and automatic check require confirmation',
      (t) async {
    final api = await open(t);
    for (final label in [
      '下一步',
      '下一步',
      'RRUFF 矿物参考库',
      '测试包',
      '自动检查新版本',
      '下一步'
    ]) {
      await click(t, label);
    }
    expect(api.installed, isNull);
    expect(api.auto, false);
    await click(t, '确认联网并安装');
    expect(api.installed?['online'], true);
    await click(t, '完成设置');
    expect(api.auto, true);
  });
  testWidgets('只有缺索引的本机参考库可补建，取消确认和补建保留其他选择', (t) async {
    final api = RepairApi();
    await open(t, size: const Size(690, 520), source: api);
    for (final label in ['下一步', '下一步', '科研算法说明', 'RRUFF 矿物参考库', '选择本机 ZIP']) {
      await click(t, label);
    }
    expect(find.text('离线补建索引'), findsOneWidget);
    expect(find.textContaining('请先备份已有文件'), findsNWidgets(2));
    await click(t, '离线补建索引');
    expect(find.textContaining('不联网，不覆盖已有文件'), findsOneWidget);
    await click(t, '取消');
    expect(api.repairs, isEmpty);
    await click(t, '离线补建索引');
    await click(t, '确认补建');
    await t.pump(const Duration(milliseconds: 500));
    await t.pumpAndSettle();
    expect(api.repairs.single, {'action': 'repair_index', 'key': 'local', 'confirm': true});
    expect(api.installed, isNull);
    expect(find.textContaining('索引已补建'), findsOneWidget);
    await click(t, '返回组件页');
    await click(t, 'RRUFF 矿物参考库');
    expect(find.text('离线补建索引'), findsNothing);
    await click(t, '下一步');
    await click(t, '确认离线安装');
    expect(api.installed?['keys'], ['methods', 'demo']);
    expect(api.installed?['local'], {'demo': 'fixtures/demo.zip'});
    expect(api.installed?['online'], false);
    expect(t.takeException(), isNull);
  });

  testWidgets('Failed indexing preserves English and does not retry online', (t) async {
    final api = RepairApi(failure: true);
    await open(t, size: const Size(690, 520), source: api);
    for (final label in ['English', 'Next', 'Next', 'RRUFF reference data',
                         'Build index offline', 'Build index']) {
      await click(t, label);
    }
    await t.pump(const Duration(seconds: 2));
    await t.pumpAndSettle();
    expect(find.textContaining('No automatic downloads'), findsOneWidget);
    await click(t, 'Review components');
    await click(t, 'Next');
    expect(find.text('No optional components.'), findsOneWidget);
    await click(t, 'Finish setup');
    expect(api.result?['language'], 'en');
    expect(api.repairs, hasLength(1));
    expect(api.actions, isNot(contains('website')));
    expect(api.actions, isNot(contains('install')));
    expect(t.takeException(), isNull);
  });

  testWidgets('取消本地索引任务后复查仍可手动补建', (t) async {
    final api = RepairApi(waitForCancel: true);
    await open(t, source: api);
    for (final label in ['下一步', '下一步', 'RRUFF 矿物参考库', '离线补建索引']) {
      await click(t, label);
    }
    await t.tap(find.text('确认补建'));
    await t.pump();
    await t.pump(const Duration(milliseconds: 300));
    expect(find.text('正在离线补建索引'), findsOneWidget);
    await t.tap(find.text('取消补建'));
    await t.pump();
    await t.pump(const Duration(milliseconds: 500));
    await t.pumpAndSettle();
    expect(api.cancelled, isTrue);
    expect(find.text('已取消补建'), findsOneWidget);
    await click(t, '返回组件页');
    await click(t, 'RRUFF 矿物参考库');
    expect(find.text('离线补建索引'), findsOneWidget);
    expect(api.repairs, hasLength(1));
    expect(api.installed, isNull);
  });

  testWidgets('English reaches desktop landing and menu', (t) async {
    final cmd = DesktopAction('导入数据', Icons.add, () {});
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Column(children: [
      DesktopHeader(
          tok: Tok.light,
          english: true,
          compact: false,
          subtitle: 'demo',
          importFiles: cmd,
          commands: cmd,
          menu: [DesktopAction('语言与可选组件', Icons.language, () {})]),
      DesktopTaskBar(english: true, tok: Tok.light, actions: [cmd]),
      Expanded(
          child: DesktopWelcome(english: true, tok: Tok.light, actions: [cmd]))
    ]))));
    expect(find.text('Research workspace'), findsOneWidget);
    await t.tap(find.byTooltip('Tools and settings'));
    await t.pumpAndSettle();
    expect(find.text('Language and components'), findsOneWidget);
  });
}
