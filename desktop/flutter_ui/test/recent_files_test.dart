import 'dart:io';

import 'package:crystal_ui/main.dart' show HomePage;
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/learning_center.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'learning_center_test.dart' show StudyApi;
import 'research_home_test.dart' show BootApi;

class _FileActionsApi extends BootApi {
  _FileActionsApi(super.directory);
  final lessons = StudyApi();
  final opened = <Map<String, dynamic>>[];
  final chosen = <String>[];
  static const path = r'C:\synthetic\second.csv';

  @override
  Future<dynamic> getJson(String url) async {
    if (url == '/api/recent') {
      return <String, dynamic>{'items': [path], 'revision': 'current-test-library'};
    }
    if (url.startsWith('/api/peaks')) return <String, dynamic>{'peaks': []};
    return super.getJson(url);
  }

  @override
  Future<dynamic> postJson(String url, Map<String, dynamic> body) async {
    if (url == learningPath) return lessons.postJson(url, body);
    if (url == '/api/add') {
      opened.add(body);
      return <String, dynamic>{
        'active': path,
        'added': 0,
        'files': [
          <String, dynamic>{'path': r'C:\synthetic\first.csv', 'name': 'first.csv', 'kind': 'CSV'},
          <String, dynamic>{'path': path, 'name': 'second.csv', 'kind': 'CSV'},
        ],
      };
    }
    if (url == '/api/active') {
      chosen.add(body['path']);
      return {'active': body['path']};
    }
    if (url.endsWith('/identity')) return {'links': []};
    return super.postJson(url, body);
  }
}

Future<_FileActionsApi> _openInspector(WidgetTester t) async {
  await t.binding.setSurfaceSize(const Size(1440, 930));
  addTearDown(() => t.binding.setSurfaceSize(null));
  final folder = Directory.systemTemp.createTempSync('cdt-action-');
  addTearDown(() => folder.deleteSync(recursive: true));
  final api = _FileActionsApi(folder.path);
  addTearDown(api.lessons.close);
  addTearDown(api.close);
  addTearDown(() async {
    await t.pumpWidget(const SizedBox.shrink());
    await t.pump();
  });
  await t.pumpWidget(MaterialApp(
    theme: buildTheme(Tok.light, Brightness.light),
    home: HomePage(tok: Tok.light, onSetTheme: (_) {}, service: api),
  ));
  await t.pumpAndSettle();
  await _click(t, find.byKey(const Key('area-data')));
  await t.enterText(find.byKey(const Key('directory-search')), '快速文件');
  await t.pumpAndSettle();
  await _click(t, find.byKey(const Key('cmd-files')));
  await _click(t, find.text('展开（坐标轴 / 峰参数 / 图面）'));
  return api;
}

Future<void> _click(WidgetTester t, Finder target) async {
  await t.ensureVisible(target);
  await t.pumpAndSettle();
  await t.tap(target);
  await t.pumpAndSettle();
}

void main() {
  testWidgets('高级设置说明书直接显示新版手册正文', (t) async {
    final api = await _openInspector(t);
    await _click(t, find.text('说明书').first);
    expect(find.byType(LearningCenter), findsOneWidget);
    expect(find.textContaining('线性扣底'), findsWidgets);
    expect(api.calls, isNot(contains('/api/manual')));
    expect(t.takeException(), isNull);
  });

  testWidgets('最近打开先显示选择框并切换到已在列表内的目标', (t) async {
    final api = await _openInspector(t);
    await _click(t, find.text('最近打开').first);
    expect(api.opened, isEmpty);
    final choice = find.descendant(
      of: find.byType(SimpleDialogOption), matching: find.text('second.csv'));
    await _click(t, choice);
    expect(api.opened.single, {
      'paths': [_FileActionsApi.path],
      'recent_revision': 'current-test-library',
    });
    expect(api.chosen, [_FileActionsApi.path]);
    final dynamic home = t.state(find.byType(HomePage));
    expect(home.active, _FileActionsApi.path);
    expect(t.takeException(), isNull);
  });
}
