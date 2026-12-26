import 'dart:io';
import 'package:flutter/services.dart';
import 'package:crystal_ui/main.dart' show HomePage;
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/projects.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'sample_browser_test.dart' show SampleApi;

class ResearchLibrary extends SampleApi {
  bool empty = true;
  final actions = <String>[];
  @override
  Future<dynamic> getJson(String path) async {
    if (empty && path.endsWith('/projects')) return {'projects': []};
    if (path.startsWith('/api/pick')) {
      actions.add(path);
      return {'paths': []};
    }
    return super.getJson(path);
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path.endsWith('/create')) {
      actions.add(body['name']);
      empty = false;
      return <String, dynamic>{'id': 'p'};
    }
    if (path.endsWith('/open')) {
      actions.add(body['asset']);
      return <String, dynamic>{'active': 'sample-a.csv'};
    }
    return source(body['asset']);
  }
}

class BootApi extends ResearchLibrary {
  BootApi(this.directory);
  final String directory;
  final calls = <String>[];
  @override
  Future<dynamic> getJson(String path) async {
    calls.add(path);
    if (path == '/api/state')
      return <String, dynamic>{
        'files': [],
        'theme': 'light',
        'version': '5.2.0',
      };
    if (path == '/api/cif') return <String, dynamic>{};
    return super.getJson(path);
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    calls.add(path);
    if (path.endsWith('/setup')) return {'completed': true, 'language': 'zh'};
    if (path.endsWith('/protection')) return {'folder': directory};
    if (path.endsWith('/updates')) return {'available': false};
    return super.postJson(path, body);
  }
}

void main() {
  testWidgets('startup and navigation keep the project workspace mounted',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1366, 768));
    addTearDown(() => t.binding.setSurfaceSize(null));
    final temp = Directory.systemTemp.createTempSync('workspace-');
    addTearDown(() => temp.deleteSync(recursive: true));
    final api = BootApi(temp.path);
    await t.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
        home: HomePage(tok: Tok.light, onSetTheme: (_) {}, service: api)));
    await t.pumpAndSettle();
    final workspace = find.byKey(const Key('research-workspace'));
    expect(workspace.hitTestable(), findsOneWidget);
    final state = t.state<ProjectsState>(find.byType(ProjectsDialog));
    expect(find.byKey(const Key('header-logo')), findsOneWidget);
    expect(find.text('v5.2.0  /  科研工作台'), findsOneWidget);
    expect(find.byType(AlertDialog), findsNothing);
    await t.tap(find.byKey(const Key('area-data')));
    await t.pumpAndSettle();
    await t.enterText(find.byKey(const Key('directory-search')), '快速文件');
    await t.pumpAndSettle();
    await t.tap(find.byKey(const Key('cmd-files')));
    await t.pumpAndSettle();
    expect(workspace.hitTestable(), findsNothing);
    await t.tap(find.byKey(const Key('area-home')));
    await t.pumpAndSettle();
    expect(t.state<ProjectsState>(find.byType(ProjectsDialog)), same(state));
    expect(workspace.hitTestable(), findsOneWidget);
    await t.tap(find.byTooltip('工具与设置'));
    await t.pumpAndSettle();
    expect(find.text('经典专业工具'), findsNothing);
    expect(find.text('检查更新'), findsOneWidget);
    expect(api.calls, isNot(contains('/api/desktop/legacy')));
    final marker = File('${temp.path}/session.state');
    expect(marker.readAsStringSync(), 'open');
    const codec = StandardMethodCodec();
    for (var attempt = 0; attempt < 2; attempt++) {
      bool replied = false;
      await t.binding.defaultBinaryMessenger.handlePlatformMessage(
          'crystal/workspace',
          codec.encodeMethodCall(const MethodCall('prepareClose')), (reply) {
        codec.decodeEnvelope(reply!);
        replied = true;
      });
      await t.pump();
      expect(replied, isTrue);
      expect(marker.readAsStringSync(), 'closed');
    }
    expect(t.takeException(), isNull);
    await t.pumpWidget(const SizedBox.shrink());
    await t.pumpAndSettle();
  });
  for (final width in [580.0, 1320.0]) {
    testWidgets('persistent research home, import and open at $width',
        (t) async {
      await t.binding.setSurfaceSize(Size(width, 790));
      addTearDown(() => t.binding.setSurfaceSize(null));
      final api = ResearchLibrary();
      String? opened;
      final home = GlobalKey<ProjectsState>();
      await t.pumpWidget(MaterialApp(
          home: Scaffold(
              body: ProjectsDialog(
        key: home,
        api: api,
        onLearn: () {},
        onOpenTool: (reply) async {
          opened = reply['active'];
        },
      ))));
      await t.pumpAndSettle();
      expect(find.byType(AlertDialog), findsNothing);
      expect(find.byKey(const Key('workspace-logo')), findsOneWidget);
      expect(find.text('经典专业工具'), findsNothing);
      home.currentState!.importToSample();
      await t.pump();
      await t.pump(const Duration(milliseconds: 350));
      await t.enterText(
          find.descendant(
              of: find.byType(AlertDialog), matching: find.byType(TextField)),
          'S-01');
      await t.tap(find.descendant(
          of: find.byType(AlertDialog), matching: find.text('新建样品')));
      await t.pump();
      await t.pump(const Duration(milliseconds: 350));
      await t.tap(find.descendant(
          of: find.byType(SimpleDialog), matching: find.text('晶体结构 · CIF')));
      await t.pumpAndSettle();
      expect(api.actions, ['S-01', '/api/pick?kind=cif']);
      final open = find.text('在工作区打开');
      await t.ensureVisible(open);
      await t.pumpAndSettle();
      await t.tap(open);
      await t.pumpAndSettle();
      expect(opened, 'sample-a.csv');
      expect(api.actions.last, 'a');
      expect(find.byKey(const Key('research-workspace')), findsOneWidget);
      expect(t.takeException(), isNull);
    });
  }
}
