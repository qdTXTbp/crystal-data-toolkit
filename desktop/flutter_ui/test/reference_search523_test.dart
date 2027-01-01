import 'dart:io';

import 'package:crystal_ui/main.dart' show HomePage;
import 'package:crystal_ui/theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'research_home_test.dart' show BootApi;

// The normal HomePage and directory, with a synthetic empty library and no
// platform file picker or network. No private state or command dispatch calls.
class _Search extends BootApi {
  _Search(super.directory);

  final requested = <String>[];
  final rodIds = <String>[];
  String outcome = 'installed';
  bool confirmed = true;
  bool okPath = true;
  bool indexed = false;

  @override
  Future<dynamic> getJson(String path) async {
    final uri = Uri.parse(path);
    final query = uri.queryParameters;
    switch (uri.path) {
      case '/api/rruff/packs':
        requested.add(path);
        if (query['op'] == 'list') {
          return <String, dynamic>{
            'op': 'list',
            'count': 1,
            'packages': [
              {
                'key': 'fair_oriented',
                'kind': '拉曼',
                'label': '教学定向谱',
                'downloaded': indexed,
                'indexed': indexed,
                'zip_mb': 0.27
              }
            ],
          };
        }
        if (query['op'] == 'download' && query['key'] == 'fair_oriented') {
          indexed = confirmed;
          return <String, dynamic>{
            'op': 'download',
            'key': 'fair_oriented',
            'indexed': confirmed,
            'count': confirmed ? 1 : 0,
            'saved': 'fair_oriented.zip',
            'outcome': outcome,
          };
        }
        if (query['op'] == 'rebuild') {
          return <String, dynamic>{
            'op': 'rebuild',
            'count': 1,
            'packages': ['fair_oriented'],
            'failed': ['poor_unoriented'],
          };
        }
        fail('Unexpected package operation');
      case '/api/rruff':
        requested.add(path);
        return <String, dynamic>{
          'packages': [
            {'downloaded': true, 'indexed': indexed}
          ],
          'count': indexed ? 1 : 0,
          'unindexed': 1,
          'rows': [
            if (indexed)
              {
                'id': 'R001234',
                'name': 'Quartz',
                'wavelength': '532',
                'type': 'Processed'
              }
          ],
          if (query['export'] == '1') 'exported_count': indexed ? 1 : 0,
        };
      case '/api/rod/search':
        requested.add(path);
        return <String, dynamic>{
          'count': 1,
          'rows': [
            {'id': '0100143', 'name': 'Quartz', 'wavelength': '532'}
          ]
        };
    }
    return super.getJson(path);
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path == '/api/desktop/references' && body['action'] == 'rruff') {
      expect(body, {'action': 'rruff', 'op': 'quick', 'query': 'R001234'});
      requested.add(path);
      return <String, dynamic>{
        'unindexed': 1,
        'more': false,
        'rows': [
          if (indexed)
            {
              'id': 'R001234',
              'name': 'Quartz',
              'wavelength': '532',
              'type': 'Processed',
              'key': 'local-fixture',
            }
        ],
      };
    }
    if (path == '/api/rod/download') {
      rodIds.add(body['id'] as String);
      return <String, dynamic>{
        'id': body['id'],
        'saved': okPath
            ? 'Quartz_0100143_532nm.csv'
            : [
                'wrong.csv',
                {'TITLE': 'unreviewed-header'}
              ],
      };
    }
    return super.postJson(path, body);
  }
}

Future<void> _tap(WidgetTester t, Finder f) async {
  expect(f, findsOneWidget);
  await t.ensureVisible(f);
  await t.pumpAndSettle();
  expect(f.hitTestable(), findsOneWidget);
  await t.tap(f);
  await t.pumpAndSettle();
}

Future<_Search> _open(WidgetTester t, {double width = 1480}) async {
  await t.binding.setSurfaceSize(Size(width, 850));
  addTearDown(() => t.binding.setSurfaceSize(null));
  final folder = Directory('build').createTempSync('search523-');
  addTearDown(() => folder.deleteSync(recursive: true));
  final api = _Search(folder.path);
  addTearDown(api.close);
  await t.pumpWidget(MaterialApp(
    theme: buildTheme(Tok.light, Brightness.light),
    home: HomePage(tok: Tok.light, onSetTheme: (_) {}, service: api),
  ));
  await t.pumpAndSettle();
  await _tap(t, find.byKey(const Key('area-references')));
  await t.enterText(find.byKey(const Key('directory-search')), '参考库检索');
  await t.pumpAndSettle();
  await _tap(t, find.byKey(const Key('cmd-library')));
  expect(find.text('数据包清单'), findsOneWidget);
  expect(api.requested, isEmpty);
  return api;
}

Future<void> _acquire(WidgetTester t, {bool cancel = false}) async {
  await _tap(t, find.text('下载数据包'));
  expect(find.textContaining('仅在缺少 ZIP 时联网下载'), findsOneWidget);
  await _tap(t, find.text(cancel ? '取消' : '确认获取'));
}

void main() {
  testWidgets('参考库菜单 → 选包 → 取消 → 获取 → 按编号查本机索引 → 导入', (t) async {
    final api = await _open(t);
    await _tap(t, find.text('数据包清单'));
    await _tap(t, find.text('fair_oriented'));
    await _acquire(t, cancel: true);
    expect(api.requested, ['/api/rruff/packs?op=list']);
    await _acquire(t);
    expect(
        api.requested.last, '/api/rruff/packs?op=download&key=fair_oriented');
    expect(find.text('已下载并建索引 · 1 条'), findsWidgets);
    await t.enterText(
        find.widgetWithText(TextField, 'RRUFF 矿物名或编号'), 'R001234');
    await _tap(t, find.text('RRUFF 检索'));
    expect(api.requested.last, '/api/desktop/references');
    expect(find.text('Quartz'), findsOneWidget);
    expect(find.textContaining('1 个本机包缺少索引'), findsWidgets);
    expect(find.textContaining('本机 1 条，点击预览'), findsWidgets);
    await _tap(t, find.text('导入到参考谱库'));
    expect(Uri.parse(api.requested.last).queryParameters,
        {'q': 'R001234', 'export': '1'});
    expect(find.textContaining('已导入 1 条到参考谱库'), findsWidgets);
    await _tap(t, find.text('重建索引'));
    expect(find.textContaining('已建索引 1 个 · 失败：poor_unoriented'), findsWidgets);
  });

  testWidgets('本地 ZIP 的补建和复用有单独提示，索引缺失时不显示成功', (t) async {
    final api = await _open(t, width: 1120);
    await _tap(t, find.text('导入到参考谱库'));
    expect(find.textContaining('暂无可用索引'), findsWidgets);
    expect(find.textContaining('已导入 0 条'), findsNothing);
    await _tap(t, find.text('数据包清单'));
    await _tap(t, find.text('fair_oriented'));
    api.outcome = 'repaired';
    await _acquire(t);
    expect(find.text('已离线补建索引 · 1 条'), findsWidgets);
    api.outcome = 'ready';
    await _acquire(t);
    expect(find.text('已在本机，无须下载 · 1 条'), findsWidgets);
    api.confirmed = false;
    await _acquire(t);
    expect(find.textContaining('未确认索引'), findsWidgets);
    expect(find.textContaining('无须下载'), findsNothing);
  });

  testWidgets('ROD 结果行保持前导零，过期检索词和异常保存响应均拦截', (t) async {
    final api = await _open(t);
    await _tap(t, find.text('ROD 检索'));
    expect(api.requested.last, '/api/rod/search?q=quartz');
    await t.enterText(find.widgetWithText(TextField, 'ROD 在线矿物名或编号'), 'SiO2');
    await _tap(t, find.text('下载 0100143'));
    expect(api.rodIds, isEmpty);
    expect(find.textContaining('检索词已更改'), findsWidgets);
    await _tap(t, find.text('ROD 检索'));
    await _tap(t, find.text('下载 0100143'));
    expect(api.rodIds, ['0100143']);
    expect(find.text('已保存 · Quartz_0100143_532nm.csv'), findsWidgets);
    api.okPath = false;
    await t.enterText(
        find.widgetWithText(TextField, 'ROD 在线矿物名或编号'), '0100143');
    await _tap(t, find.text('按编号下载 ROD 谱'));
    expect(api.rodIds, ['0100143', '0100143']);
    expect(find.textContaining('未确认保存路径'), findsWidgets);
    expect(find.textContaining('unreviewed-header'), findsNothing);
    expect(find.textContaining('已保存 ·'), findsNothing);
  });
}
