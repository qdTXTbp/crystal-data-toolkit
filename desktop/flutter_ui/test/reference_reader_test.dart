import 'dart:async';

import 'package:crystal_ui/ui/mcp_link.dart';
import 'package:crystal_ui/ui/reference_reader.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:webview_windows/webview_windows.dart';

const _url = 'https://db.example.org/find';
const _hosts = ['db.example.org', 'journals.example.org'];
const _prefix = 'io.jns.webview.win';
const _plugin = MethodChannel(_prefix);
const _channel = MethodChannel('$_prefix/17');
const _stream = EventChannel('$_prefix/17/events');

/// Exercise the real reader and the installed Dart plugin, with all platform
/// channels handled in memory. No browser, clipboard or network access.
class _FakePlatform {
  _FakePlatform(WidgetTester t) : messenger = t.binding.defaultBinaryMessenger {
    messenger.setMockMethodCallHandler(_plugin, (call) async {
      calls.add(call);
      switch (call.method) {
        case 'getWebViewVersion':
          return runtime;
        case 'initialize':
          if (waitForInit != null) await waitForInit!.future;
          return {'textureId': 17};
        case 'dispose':
          return null;
        default:
          throw StateError('Unexpected WebView action');
      }
    });
    messenger.setMockStreamHandler(
        _stream,
        MockStreamHandler.inline(
          onListen: (_, sink) {
            events = sink;
          },
          onCancel: (_) {
            calls.add(const MethodCall('cancelStream'));
          },
        ));
    messenger.setMockMethodCallHandler(_channel, (call) async {
      calls.add(call);
      if (call.method == 'loadUrl' || call.method == 'reload') {
        if (call.method == 'loadUrl') {
          expect(McpLocalOnly.active, isTrue);
          expect(find.byType(Webview), findsOneWidget);
          expect(
              calls.any((v) =>
                  v.method == 'setPopupWindowPolicy' &&
                  v.arguments == WebviewPopupWindowPolicy.deny.index),
              isTrue);
        }
        if (completePage) {
          emit('loadingStateChanged', LoadingState.loading.index);
          emit('urlChanged', call.arguments ?? _url);
          emit('loadingStateChanged', LoadingState.navigationCompleted.index);
        }
      }
      return null;
    });
    messenger.setMockMethodCallHandler(SystemChannels.platform, (call) async {
      if (call.method == 'Clipboard.hasStrings') return {'value': false};
      if (call.method.startsWith('Clipboard.')) {
        expect(call.method, 'Clipboard.setData');
        clipboard.add(call.arguments['text'] as String);
      }
      return null;
    });
  }

  final TestDefaultBinaryMessenger messenger;
  late MockStreamHandlerEventSink events;
  final List<MethodCall> calls = [];
  final clipboard = <String>[];
  String? runtime = 'fake';
  bool completePage = true;
  Completer<void>? waitForInit;

  Future<void> checkClosed(WidgetTester t) async {
    // The plugin awaits EventChannel.cancel(), which can schedule completion
    // outside the test binding's fake clock. Drain that exact event turn.
    await t.runAsync(() => Future<void>.delayed(Duration.zero));
    await t.pump();
    expect(actions('cancelStream'), hasLength(1));
    expect(actions('dispose'), [17],
        reason: calls.map((c) => c.method).join(', '));
  }

  List<dynamic> actions(String key) =>
      calls.where((c) => c.method == key).map((c) => c.arguments).toList();

  void emit(String type, Object value) =>
      events.success({'type': type, 'value': value});

  Future<void> checkPermissions() async {
    const codec = StandardMethodCodec();
    for (final kind in WebviewPermissionKind.values) {
      final data = await messenger.handlePlatformMessage(
        _channel.name,
        codec.encodeMethodCall(MethodCall('permissionRequested', {
          'url': _url,
          'permissionKind': kind.index,
          'isUserInitiated': true,
        })),
        null,
      );
      expect(codec.decodeEnvelope(data!), isFalse, reason: kind.name);
    }
  }
}

Future<ScrollController> _open(
  WidgetTester t, {
  bool english = false,
  String query = '石英  SiO₂',
  String address = _url,
  List<String> hosts = _hosts,
  Size size = const Size(1024, 640),
  double scale = 1,
}) async {
  await t.binding.setSurfaceSize(size);
  addTearDown(() => t.binding.setSurfaceSize(null));
  final list = ScrollController(initialScrollOffset: 170);
  addTearDown(list.dispose);
  await t.pumpWidget(MaterialApp(
      builder: (context, child) => MediaQuery(
          data: MediaQuery.of(context)
              .copyWith(textScaler: TextScaler.linear(scale)),
          child: child!),
      home: Scaffold(
          body: Builder(
              builder: (context) => ListView(controller: list, children: [
                    const SizedBox(height: 200),
                    TextButton(
                        onPressed: () => showReferenceReader(context,
                            source: 'Catalogue',
                            title: 'Crystal lookup',
                            url: address,
                            hosts: hosts,
                            english: english,
                            query: query),
                        child: const Text('open reader')),
                    const SizedBox(height: 1200),
                  ])))));
  await t.pump();
  await t.tap(find.text('open reader'));
  await t.pump();
  await t.pump(const Duration(milliseconds: 350));
  await t.pump();
  expect(McpLocalOnly.active, isTrue);
  expect(t.takeException(), isNull);
  return list;
}

Future<void> _close(WidgetTester t, {bool english = false}) async {
  await t.tap(find.byTooltip(english ? 'Close reader' : '关闭阅读器'));
  await t.pump();
  expect(McpLocalOnly.active, isTrue);
  await t.pumpAndSettle();
  expect(McpLocalOnly.active, isFalse);
  expect(find.text('open reader'), findsOneWidget);
  expect(t.takeException(), isNull);
}

void main() {
  testWidgets(
      'Exact HTTPS authority only, invalid links never create a WebView',
      (t) async {
    final fake = _FakePlatform(t);
    for (final link in [
      'http://db.example.org',
      'file:///C:/test',
      'javascript:void(0)',
      'https://db.example.org.evil.net',
      'https://node.db.example.org',
      'https://db.example.org:8443/x',
      'https://db.example.org@evil.net/',
      'https://other@db.example.org/',
      'https://@db.example.org/',
      'https://db%2eexample.org/',
      'https://db.example.org\\@evil.net/',
      'https://db.example.org/\nnew',
      'https://127.0.0.1/',
    ]) {
      await _open(t, address: link, hosts: [..._hosts, '127.0.0.1'], query: '');
      expect(find.textContaining('未打开'), findsOneWidget);
      expect(find.byTooltip('复制官方链接'), findsNothing);
      expect(fake.calls, isEmpty);
      await _close(t);
    }
  });

  testWidgets(
      'Deny popups and permissions, navigate and copy only caller strings',
      (t) async {
    final fake = _FakePlatform(t);
    final list = await _open(t);
    expect(fake.actions('loadUrl'), [_url]);
    expect(find.text('db.example.org'), findsOneWidget);
    await fake.checkPermissions();
    fake.emit('historyChanged', {'canGoBack': true, 'canGoForward': true});
    fake.emit('urlChanged', 'https://journals.example.org:443/view/7');
    await t.pumpAndSettle();
    expect(find.text('journals.example.org'), findsOneWidget);
    for (final name in ['后退', '前进', '刷新', '复制检索词', '复制官方链接']) {
      await t.tap(find.byTooltip(name));
      await t.pump();
      await t.pump(const Duration(milliseconds: 350));
    }
    for (final action in ['goBack', 'goForward', 'reload']) {
      expect(fake.actions(action), hasLength(1));
    }
    expect(fake.clipboard, ['石英  SiO₂', _url]);
    expect(
        fake.calls.where((call) =>
            RegExp('script|message|devtools|hostmapping', caseSensitive: false)
                .hasMatch(call.method)),
        isEmpty);
    expect(find.byType(TextField), findsNothing);
    await _close(t);
    await fake.checkClosed(t);
    expect(list.offset, 170);
  });

  testWidgets('When the reported origin changes, stop and discard that browser',
      (t) async {
    final fake = _FakePlatform(t);
    await _open(t);
    fake.emit('urlChanged', 'https://other.example.org/blocked');
    await t.pumpAndSettle();
    expect(find.byType(Webview), findsNothing);
    expect(find.textContaining('非授权跳转'), findsOneWidget);
    expect(fake.actions('stop'), hasLength(1));
    await fake.checkClosed(t);
    expect(fake.actions('loadUrl'), [_url]);
    await t.tap(find.text('重试官方链接'));
    await t.pump();
    await t.pumpAndSettle();
    expect(fake.actions('loadUrl'), [_url, _url]);
    expect(find.byType(Webview), findsOneWidget);
    await _close(t);
  });

  testWidgets('Runtime missing, small window can copy the approved entry',
      (t) async {
    final fake = _FakePlatform(t)..runtime = null;
    await _open(t, size: const Size(320, 320), english: true);
    expect(find.textContaining('WebView2 Runtime'), findsOneWidget);
    await t.tap(find.byTooltip('Copy official link'));
    await t.pump();
    expect(fake.clipboard, [_url]);
    expect(fake.actions('initialize'), isEmpty);
    await _close(t, english: true);
  });

  testWidgets('Access and connection errors never cause automatic redirects',
      (t) async {
    for (final err in [
      WebErrorStatus.WebErrorStatusValidAuthenticationCredentialsRequired,
      WebErrorStatus.WebErrorStatusCannotConnect
    ]) {
      final fake = _FakePlatform(t);
      await _open(t, query: '', size: const Size(360, 380));
      expect(find.byTooltip('复制检索词'), findsNothing);
      fake.emit('onLoadError', err.index);
      await t.pumpAndSettle();
      expect(
          find.textContaining(err == WebErrorStatus.WebErrorStatusCannotConnect
              ? '未能加载官网'
              : '官网要求登录或订阅'),
          findsOneWidget);
      expect(fake.actions('loadUrl'), [_url]);
      await fake.checkClosed(t);
      await _close(t);
    }
  });

  testWidgets('Small window, large text and Escape preserve the parent list',
      (t) async {
    final fake = _FakePlatform(t);
    final list = await _open(t, size: const Size(320, 240), scale: 1.5);
    expect(find.text('db.example.org'), findsOneWidget);
    expect(find.byType(Webview), findsOneWidget);
    await t.tap(find.byTooltip('复制检索词'));
    await t.pump();
    expect(fake.clipboard, ['石英  SiO₂']);
    await t.sendKeyEvent(LogicalKeyboardKey.escape);
    await t.pumpAndSettle();
    await fake.checkClosed(t);
    expect(McpLocalOnly.active, isFalse);
    expect(list.offset, 170);
    expect(t.takeException(), isNull);
  });

  testWidgets('Unresponsive sites time out without retaining an active surface',
      (t) async {
    final fake = _FakePlatform(t)..completePage = false;
    await _open(t);
    await t.pump(const Duration(seconds: 31));
    await t.pumpAndSettle();
    expect(find.textContaining('响应超时'), findsOneWidget);
    expect(fake.actions('stop'), hasLength(1));
    await _close(t);
  });

  testWidgets('Close pending startup without ever requesting an address',
      (t) async {
    final init = Completer<void>();
    final fake = _FakePlatform(t)..waitForInit = init;
    await _open(t);
    expect(fake.actions('initialize'), hasLength(1));
    await t.tap(find.byTooltip('关闭阅读器'));
    await t.pump();
    expect(McpLocalOnly.active, isTrue);
    init.complete();
    await t.pump();
    await t.pumpAndSettle();
    expect(McpLocalOnly.active, isFalse);
    await fake.checkClosed(t);
    expect(fake.actions('loadUrl'), isEmpty);
  });
}
