import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/instrument_inbox.dart';
import 'package:crystal_ui/ui/instrument_profiles.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class _MockApi extends Api {
  _MockApi() : super('http://localhost');
  String? folder;
  bool hasCounts = false;
  final calls = <Map>[];

  @override
  Future<dynamic> getJson(String path) async {
    expect(path, '/api/pick?kind=dir');
    return {
      'paths': [if (folder != null) folder]
    };
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    calls.add(body);
    if (body['action'] == 'scan') {
      expect(path, '/api/desktop/instruments/inbox');
      return {'items': [], 'templates': [], 'warnings': []};
    }
    expect(path, '/api/desktop/instruments/profiles');
    expect(body['action'], anyOf('list', 'capabilities'));
    return {
      'items': [
        if (hasCounts && body['action'] == 'capabilities')
          {
            'id': '1',
            'revision': 1,
            'adapter': 'files',
            'vendor': 'other',
            'model': 'demo',
            'software': 'demo',
            'firmware': '',
            'permissions': [],
            'counts': {}
          }
      ]
    };
  }
}

Future<void> _open(WidgetTester t, Widget child) async {
  await t.binding.setSurfaceSize(const Size(1200, 960));
  addTearDown(() => t.binding.setSurfaceSize(null));
  await t.pumpWidget(MaterialApp(home: Scaffold(body: child)));
  await t.pumpAndSettle();
}

Future<void> _press(WidgetTester t, Finder f) async {
  await t.ensureVisible(f);
  await t.pumpAndSettle();
  await t.tap(f);
  await t.pumpAndSettle();
}

void main() {
  testWidgets(
      'folder review is inline and cancellation never scans the proposed directory',
      (t) async {
    final api = _MockApi();
    await _open(
        t,
        InstrumentInbox(
            api: api,
            project: 'p',
            projectName: '样品甲',
            kind: 'raman',
            english: false,
            onImported: (_) => fail('No file should be imported')));
    await _press(t, find.text('选择目录'));
    expect(find.text('开始监看'), findsNothing);
    api.folder = 'demo/intake';
    await _press(t, find.text('选择目录'));
    expect(find.byType(AlertDialog), findsNothing);
    expect(find.text('接收样品 · 样品甲'), findsOneWidget);
    expect(find.text('技术 · Raman'), findsOneWidget);
    expect(find.text('demo/intake'), findsOneWidget);
    await _press(t, find.text('取消'));
    await t.pump(const Duration(seconds: 9));
    expect(api.calls, isEmpty);
    await _press(t, find.text('选择目录'));
    await _press(t, find.text('开始监看'));
    expect(api.calls.single, {
      'project': 'p',
      'kind': 'raman',
      'folder': 'demo/intake',
      'action': 'scan',
      'require_receipt': false
    });
    expect(t.widget<Switch>(find.byType(Switch)).value, isFalse);
    await _press(t, find.text('暂停监看'));
    api.folder = 'demo/other';
    await _press(t, find.text('更换目录'));
    await _press(t, find.text('取消'));
    await t.pump(const Duration(seconds: 9));
    expect(api.calls, hasLength(1));
    expect(find.text('监看目录 · demo/intake'), findsOneWidget);
  });

  testWidgets('empty capabilities list links directly to a new profile',
      (t) async {
    final api = _MockApi();
    await _open(
        t, InstrumentProfilesDialog(api: api, kind: 'ir', english: false));
    await _press(t, find.byKey(const ValueKey('instrument-capabilities')));
    await _press(t, find.byKey(const ValueKey('intake-new-profile')));
    expect(find.byKey(const ValueKey('profile-editor')), findsOneWidget);
    expect(api.calls.map((c) => c['action']), ['list', 'capabilities']);
  });

  testWidgets('capability count definitions expand on demand', (t) async {
    final api = _MockApi()..hasCounts = true;
    await _open(
        t, InstrumentProfilesDialog(api: api, kind: 'uvvis', english: false));
    await _press(t, find.byKey(const ValueKey('instrument-capabilities')));
    expect(find.textContaining('按摘要去重'), findsNothing);
    await _press(t, find.text('统计口径与去重规则'));
    expect(find.textContaining('按摘要去重'), findsOneWidget);
    expect(api.calls.map((c) => c['action']), ['list', 'capabilities']);
  });
}
