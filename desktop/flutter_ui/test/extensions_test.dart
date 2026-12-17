import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/extensions.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class ExtensionApi extends Api {
  ExtensionApi() : super('http://localhost');
  final calls = <Map>[];
  bool installed = false, active = false;
  Map get item => {
        'name': '分量归一',
        'title': '数值算法',
        'version': '1.0.0',
        'kind': 'algorithm',
        'id': 'lab.norm',
        'digest': 'checksum',
        'enabled': active,
        'config': {'expression': 'y/max(y)', 'axis': 'raman'}
      };
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    expect(path, extensionPath);
    calls.add(body);
    switch (body['action']) {
      case 'catalog':
        return {
          'installed': [if (installed) item],
          'examples': [
            {...item, 'source': 'example'}
          ],
          'native': []
        };
      case 'inspect':
        return item;
      case 'install':
        installed = true;
        return item;
      case 'set':
        active = body['enabled'];
        return item;
      case 'run':
        return {'result': 'saved'};
      default:
        throw StateError('unexpected request');
    }
  }
}

Future<void> click(WidgetTester t, Finder button) async {
  await t.ensureVisible(button);
  await t.pumpAndSettle();
  await t.tap(button);
  await t.pumpAndSettle();
}

Future<void> show(WidgetTester t, ExtensionApi api, String kind) async {
  await t.binding.setSurfaceSize(const Size(990, 850));
  addTearDown(() => t.binding.setSurfaceSize(null));
  await t.pumpWidget(MaterialApp(
      theme: buildTheme(Tok.light, Brightness.light),
      home: Scaffold(
          body: Builder(
              builder: (ctx) => TextButton(
                  onPressed: () => showDialog<String>(
                      context: ctx,
                      builder: (_) => ExtensionsDialog(
                              api: api,
                              project: 'p',
                              active: 'a',
                              assets: [
                                {
                                  'id': 'a',
                                  'name': 'synthetic',
                                  'kind': kind,
                                  'metadata': {
                                    'channels': ['A', 'B']
                                  }
                                }
                              ])),
                  child: const Text('open'))))));
  await click(t, find.text('open'));
}

void main() {
  testWidgets('inspect enable choose channel and run', (t) async {
    final api = ExtensionApi();
    await show(t, api, 'raman');
    await click(t, find.text('安装'));
    expect(find.text('核对扩展清单'), findsOneWidget);
    expect(api.installed, isFalse);
    await click(t, find.text('安装并保持关闭'));
    expect(api.active, isFalse);
    expect(find.text('运行并归档'), findsNothing);
    await click(t, find.byType(Switch));
    expect(find.textContaining('读取所选通道'), findsOneWidget);
    await click(t, find.text('取消'));
    expect(api.calls.where((v) => v['action'] == 'set'), isEmpty);
    await click(t, find.byType(Switch));
    await click(t, find.text('确认启用'));
    expect(api.active, isTrue);
    expect(
        api.calls.firstWhere((v) => v['action'] == 'set')['confirmed'], isTrue);
    await click(t, find.text('通道 1 · A'));
    await click(t, find.text('通道 2 · B').last);
    await click(t, find.text('运行并归档'));
    expect(api.calls.last, {
      'action': 'run',
      'project': 'p',
      'asset': 'a',
      'id': 'lab.norm',
      'digest': 'checksum',
      'channel': 1
    });
    expect(find.byType(ExtensionsDialog), findsNothing);
  });
  testWidgets('wrong axis prevents run and switch disables', (t) async {
    final api = ExtensionApi()
      ..installed = true
      ..active = true;
    await show(t, api, 'xrd');
    expect(find.text('需要 拉曼 原件'), findsOneWidget);
    expect(
        t
            .widget<FilledButton>(find.widgetWithText(FilledButton, '运行并归档'))
            .onPressed,
        isNull);
    await click(t, find.byType(Switch));
    expect(api.active, isFalse);
    expect(api.calls.where((v) => v['action'] == 'run'), isEmpty);
  });
}
