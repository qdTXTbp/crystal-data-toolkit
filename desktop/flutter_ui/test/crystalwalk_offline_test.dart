import 'dart:async';
import 'dart:io';
import 'package:crystal_ui/ui/crystalwalk_view.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  const plugin = MethodChannel('io.jns.webview.win');
  const view = MethodChannel('io.jns.webview.win/11');
  const events = MethodChannel('io.jns.webview.win/11/events');
  Widget shell(String root) => MaterialApp(home: CrystalWalkView(exeDir: root));
  void mock(
      MethodChannel channel, Future<Object?> Function(MethodCall) callback) {
    final messenger =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(channel, callback);
    addTearDown(() => messenger.setMockMethodCallHandler(channel, null));
  }

  testWidgets('缺少 WebView2 时提示原生入口，退出不销毁未初始化控制器', (t) async {
    mock(plugin, (call) async {
      expect(call.method, 'getWebViewVersion');
      return null;
    });
    await t.pumpWidget(shell('unused'));
    await t.pump();
    expect(find.textContaining('晶胞视角'), findsOneWidget);
    await t.pumpWidget(const SizedBox());
    expect(t.takeException(), isNull);
  });
  testWidgets('关闭后返回的运行时检查不会影响新页面', (t) async {
    final version = Completer<String?>();
    mock(plugin, (call) => version.future);
    await t.pumpWidget(shell('unused'));
    await t.pumpWidget(const SizedBox());
    version.complete(null);
    await t.pump();
    expect(t.takeException(), isNull);
  });
  testWidgets('旧版无策略页面不得加载', (t) async {
    final root = Directory('build').createTempSync('cw-test-');
    addTearDown(() => root.deleteSync(recursive: true));
    final page = File('${root.absolute.path}/assets/crystalwalk/index.html');
    page.createSync(recursive: true);
    page.writeAsStringSync('<html></html>');
    final calls = <String>[];
    mock(plugin, (call) async {
      calls.add(call.method);
      return '1';
    });
    await t.pumpWidget(shell(root.absolute.path));
    await t.pump();
    expect(find.textContaining('离线资源缺失'), findsOneWidget);
    expect(calls, ['getWebViewVersion']);
  });
  testWidgets('先拒绝弹窗，再加载真实本机离线页，退出取消事件监听', (t) async {
    final calls = <String>[];
    mock(plugin, (call) async {
      calls.add(call.method);
      if (call.method == 'getWebViewVersion') return '1';
      if (call.method == 'initialize') return {'textureId': 11};
      return null;
    });
    mock(events, (call) async {
      calls.add('events:${call.method}');
      return null;
    });
    mock(view, (call) async {
      calls.add(call.method);
      if (call.method == 'setPopupWindowPolicy') expect(call.arguments, 1);
      if (call.method == 'loadUrl') {
        expect(Uri.parse(call.arguments).scheme, 'file');
        throw PlatformException(code: 'test');
      }
      return null;
    });
    await t.pumpWidget(shell(Directory.current.parent.path));
    await t.pump();
    await t.pumpWidget(const SizedBox());
    await t.pumpAndSettle();
    expect(
        calls,
        containsAllInOrder([
          'initialize',
          'setPopupWindowPolicy',
          'loadUrl',
          'events:cancel'
        ]));
    expect(t.takeException(), isNull);
  });
}
