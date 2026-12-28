import 'dart:convert';
import 'dart:io';

import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/mcp_access.dart';
import 'package:crystal_ui/ui/mcp_link.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

// Only the incoming connection is synthetic. Exercise the same dialogs,
// buttons and local-only gate as a person at the desktop. No socket, file or
// clipboard is accessed by this link. The stdio test in mcp_link_test.dart
// covers the other side of the gate (rejection of calls while it is active).
class _Session extends McpLink {
  _Session()
      : super(
            Directory('build/mcp-review-unused'),
            (operation, args, authorized) async =>
                throw StateError('Unexpected command'));

  bool _started = true, _approved = false;
  String? _code;
  int? _client;
  final approvals = <int>[];

  @override
  bool get enabled => _started;
  @override
  bool get waiting => _code != null;
  @override
  bool get connected => enabled && _approved;
  @override
  String? get pairingCode => _code;
  @override
  int? get clientPid => _client;

  @override
  Future<void> enable() => throw StateError('Unexpected network request');

  void arrive(int id, String code) {
    assert(enabled && !waiting && !connected);
    _client = id;
    _code = code;
    notifyListeners();
  }

  @override
  void approve(String code, {required int generation}) {
    if (generation != this.generation || !waiting || !enabled || code != _code)
      return;
    approvals.add(_client!);
    _code = null;
    _approved = true;
    notifyListeners();
  }

  @override
  void revoke() {
    super.revoke();
    _client = null;
    _code = null;
    _approved = false;
    notifyListeners();
  }

  @override
  void disable() {
    _started = false;
    revoke();
  }
}

Future<void> _press(WidgetTester t, Finder finder) async {
  expect(finder, findsOneWidget);
  await t.ensureVisible(finder);
  await t.pumpAndSettle();
  await t.tap(finder.hitTestable());
  await t.pumpAndSettle();
}

final _approve = find.byKey(const Key('mcp-approve'));

Future<_Session> _start(WidgetTester t,
    {bool english = false,
    bool approve = true,
    double dpi = 1,
    double scale = 1,
    Size viewport = const Size(1080, 850)}) async {
  expect(McpLocalOnly.active, isFalse);
  final link = _Session();
  addTearDown(() async {
    if (link.connected || link.waiting) link.revoke();
    final home = find.byType(Scaffold);
    if (home.evaluate().isNotEmpty) {
      Navigator.of(t.element(home.first)).popUntil((r) => r.isFirst);
      await t.pumpAndSettle();
    }
    await t.pumpWidget(const SizedBox.shrink());
    link.dispose();
    t.view.resetDevicePixelRatio();
    t.view.resetPhysicalSize();
    expect(McpLocalOnly.active, isFalse);
  });
  t.view.devicePixelRatio = dpi;
  t.view.physicalSize = viewport;
  await t.pumpWidget(MaterialApp(
      theme: buildTheme(Tok.light, Brightness.light),
      builder: (ctx, child) => MediaQuery(
          data:
              MediaQuery.of(ctx).copyWith(textScaler: TextScaler.linear(scale)),
          child: child!),
      home: Builder(
          builder: (context) => Scaffold(
              body: Center(
                  child: TextButton(
                      onPressed: () =>
                          showMcpAccess(context, link, english: english),
                      child: const Text('MCP')))))));
  await _press(t, find.text('MCP'));
  expect(McpLocalOnly.active, isTrue);
  expect(_approve, findsNothing);
  link.arrive(8201, '123456');
  await t.pumpAndSettle();
  if (approve) {
    await _press(t, _approve);
    expect(link.connected, isTrue);
    expect(McpLocalOnly.active, isFalse);
  }
  return link;
}

BuildContext _home(WidgetTester t) => t.element(find.byType(Scaffold));

Future<bool> _review(WidgetTester t, _Session link,
        {bool outgoing = true,
        bool english = false,
        Object content = const {'synthetic': 'SiO2'}}) =>
    reviewMcpData(_home(t), link, 'Raman', content, english,
        outgoing: outgoing);

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUpAll(() async {
    final font = FontLoader(Dim.font);
    for (final weight in ['Regular', 'SemiBold', 'Bold']) {
      font.addFont(rootBundle.load('assets/fonts/CrystalSansSC-$weight.ttf'));
    }
    await font.load();
  });

  for (final english in [false, true]) {
    for (final frame in [
      (viewport: const Size(1366, 768), dpi: 2.0, text: 1.0),
      (viewport: const Size(1366, 768), dpi: 1.0, text: 2.0),
      (viewport: const Size(800, 600), dpi: 1.0, text: 1.5),
      (viewport: const Size(1366, 768), dpi: 1.5, text: 1.5),
      (viewport: const Size(1366, 768), dpi: 2.0, text: 1.25),
      (viewport: const Size(1366, 768), dpi: 2.0, text: 2.0),
      (viewport: const Size(800, 600), dpi: 1.0, text: 2.0),
    ]) {
      testWidgets('Scaled pairing and review $frame (English=$english)',
          (t) async {
        final link = await _start(t,
            english: english,
            viewport: frame.viewport,
            dpi: frame.dpi,
            scale: frame.text);
        expect(t.takeException(), isNull, reason: 'Pairing');
        for (final outgoing in [false, true]) {
          final result = reviewMcpData(
              _home(t),
              link,
              'GET crystallography/structure',
              {'name': 'SiO2', 'data': 'Raman ' * 900},
              english,
              outgoing: outgoing);
          await t.pumpAndSettle();
          expect(t.takeException(), isNull,
              reason: 'Review, outgoing=$outgoing');
          final ctx = t.element(find.byType(AlertDialog));
          expect(MediaQuery.textScalerOf(ctx).scale(13), 13 * frame.text);
          expect(MediaQuery.devicePixelRatioOf(ctx), frame.dpi);
          expect(Theme.of(ctx).textTheme.bodyMedium!.fontFamily, Dim.font);
          final page = find
              .ancestor(
                  of: find.byType(SelectableText),
                  matching: find.byType(SingleChildScrollView))
              .first;
          final box = t.getRect(page);
          final scroll = t.widget<Scrollbar>(
              find.ancestor(of: page, matching: find.byType(Scrollbar)).first);
          expect(scroll.thumbVisibility, isTrue);
          expect(box.height, greaterThanOrEqualTo(22 * frame.text),
              reason: 'At least one whole line must remain readable.');
          expect(box.overlaps(t.getRect(find.text('1 / 2'))), isFalse);
          final text = find.byType(SelectableText);
          final before = t.getTopLeft(text);
          await t.dragFrom(box.center, const Offset(0, -70));
          await t.pumpAndSettle();
          expect(t.getTopLeft(text).dy, lessThan(before.dy));
          for (int step = 0;
              step < 4 && t.getTopLeft(text).dy > box.top;
              step++) {
            await t.dragFrom(box.center, const Offset(0, -80));
            await t.pumpAndSettle();
          }
          expect(t.getRect(text).intersect(box).height,
              greaterThanOrEqualTo(22 * frame.text));
          expect(find.text('1 / 2'), findsOneWidget);
          await _press(t, find.byTooltip(english ? 'Next page' : '下一页'));
          expect(find.text('2 / 2'), findsOneWidget);
          expect(t.getTopLeft(text).dy, closeTo(before.dy, 1));
          await _press(t, find.byTooltip(english ? 'Previous page' : '上一页'));
          final accept = english
              ? (outgoing ? 'Share once' : 'Run once')
              : (outgoing ? '仅发送这次' : '执行一次');
          for (final action in [
            accept,
            english ? 'Disconnect' : '断开',
            english ? 'Decline' : '拒绝'
          ]) {
            expect(find.text(action).hitTestable(), findsOneWidget);
            expect(box.overlaps(t.getRect(find.text(action))), isFalse);
          }
          await _press(t, find.text(english ? 'Decline' : '拒绝'));
          expect(await result, isFalse);
          expect(t.takeException(), isNull);
        }
      });
    }
  }

  test('Nested sensitive keys are removed without changing the source', () {
    const keys = [
      'accessToken',
      'refresh_token',
      'userPassword',
      'clientSecret',
      'sessionCookie',
      'proxyAuthorization',
      'API-key ',
      'Authorization',
      'X-API-KEY',
      ' PRIVATE.Key',
      '服务密钥',
      '访问口令',
      '配对凭据',
      '验\u200b证 码',
      'session-id',
      'ticket',
    ];
    for (final key in keys) {
      final data = {
        'methods': [
          {'name': 'Raman', key: 'DEMO_ONLY'}
        ]
      };
      final before = jsonEncode(data);
      expect(containsMcpCredential(data), isTrue, reason: key);
      expect(
          shareableMcp(data),
          {
            'methods': [
              {'name': 'Raman'}
            ]
          },
          reason: key);
      expect(jsonEncode(data), before);
    }
    const scientific = {
      'sample': 'SiO2',
      'axis': '2θ (°)',
      'peak': {'position': 464.7, 'intensity': 1800, 'sigma': null},
      'methods': ['Raman', 'UV-Vis'],
      'author': 'Synthetic reference',
      'notes': 'Basic statistics',
    };
    expect(containsMcpCredential(scientific), isFalse);
    expect(shareableMcp(scientific), scientific);
    expect(shareableMcp('x' * 65537), '[large field omitted]');
  });

  test('Credentials in headers, notes and links are not echoed', () {
    for (final line in [
      'Authorization: Bearer DEMO_ONLY',
      'Cookie: example=DEMO_ONLY',
      'X-API-Key: DEMO_ONLY',
      '密码：DEMO_ONLY',
      '-----BEGIN PRIVATE KEY-----',
      'https://test.invalid/data?token=DEMO_ONLY',
      'ticket=DEMO_ONLY',
      'sessionId: DEMO_ONLY',
      'accessKey=DEMO_ONLY',
    ]) {
      final data = {
        'meta': [line]
      };
      expect(containsMcpCredential(data), isTrue, reason: line);
      expect(
          shareableMcp(data),
          {
            'meta': ['[credential omitted]']
          },
          reason: line);
    }
  });

  testWidgets(
      'The review shows the exact sanitized response, including nested fields',
      (t) async {
    final link = await _start(t);
    final reviewed = shareableMcp({
      'spectrum': [
        {'name': 'Raman', 'peak': 464.7, 'clientSecret': 'DEMO_ONLY'},
        {'label': 'Authorization: Bearer DEMO_ONLY'},
      ],
      '元数据': {'仪器': 'SYNTHETIC', '账号密码': 'DEMO_ONLY'},
    })!;
    final result = _review(t, link, content: reviewed);
    await t.pumpAndSettle();
    final text = t.widget<SelectableText>(find.byType(SelectableText)).data!;
    expect(text, isNot(contains('DEMO_ONLY')));
    expect(text, contains('464.7'));
    expect(text, contains('SYNTHETIC'));
    expect(jsonDecode(text), reviewed);
    await _press(t, find.text('仅发送这次'));
    expect(await result, isTrue);
  });

  testWidgets('The local gate stays up until a closing prompt is gone',
      (t) async {
    final link = await _start(t, approve: false);
    await t.tap(_approve);
    await t.pump();
    if (find.byType(McpAccess, skipOffstage: false).evaluate().isNotEmpty) {
      expect(McpLocalOnly.active, isTrue);
    }
    await t.pumpAndSettle();
    expect(McpLocalOnly.active, isFalse);
    final result = _review(t, link);
    await t.pumpAndSettle();
    await t.tap(find.text('拒绝'));
    await t.pump();
    if (find.byType(AlertDialog, skipOffstage: false).evaluate().isNotEmpty) {
      expect(McpLocalOnly.active, isTrue);
    }
    await t.pumpAndSettle();
    expect(await result, isFalse);
  });

  for (final outgoing in [false, true]) {
    testWidgets(
        'A disconnect while approval is closing cancels the result '
        '(outgoing=$outgoing)', (t) async {
      final link = await _start(t);
      final result = _review(t, link, outgoing: outgoing);
      await t.pumpAndSettle();
      await t.tap(find.text(outgoing ? '仅发送这次' : '执行一次'));
      await t.pump();
      expect(McpLocalOnly.active, isTrue);
      link.revoke();
      await t.pumpAndSettle();
      expect(await result, isFalse);
      expect(McpLocalOnly.active, isFalse);
      expect(find.byType(AlertDialog), findsNothing);
    });
  }

  testWidgets('Local pairing: reject, approve a new request, then turn off',
      (t) async {
    final link = await _start(t, approve: false);
    expect(find.text('等待授权'), findsOneWidget);
    expect(find.text('123456   ·   PID 8201'), findsOneWidget);
    await _press(t, find.text('拒绝'));
    expect(link.approvals, isEmpty);
    expect(link.connected, isFalse);
    expect(find.text('等待客户端'), findsOneWidget);
    expect(find.textContaining('123456'), findsNothing);
    expect(_approve, findsNothing);
    expect(McpLocalOnly.active, isTrue);

    link.arrive(8202, '000231');
    await t.pumpAndSettle();
    expect(find.text('000231   ·   PID 8202'), findsOneWidget);
    await _press(t, _approve);
    expect(link.approvals, [8202]);
    expect(link.connected, isTrue);
    expect(find.byType(McpAccess), findsNothing);
    expect(McpLocalOnly.active, isFalse);

    await _press(t, find.text('MCP'));
    expect(McpLocalOnly.active, isTrue);
    expect(find.text('已授权操作'), findsOneWidget);
    expect(find.textContaining('000231'), findsNothing);
    await _press(t, find.byKey(const Key('mcp-disable')));
    expect(link.enabled, isFalse);
    expect(link.connected, isFalse);
    expect(find.text('未连接'), findsOneWidget);
    await _press(t, find.byTooltip('关闭'));
    expect(await _review(t, link), isFalse);
    expect(McpLocalOnly.active, isFalse);
  });

  testWidgets('Closing or losing a pairing prompt grants nothing', (t) async {
    final link = await _start(t, english: true, approve: false);
    await _press(t, find.byTooltip('Close'));
    expect(link.approvals, isEmpty);
    expect(link.connected, isFalse);
    expect(await _review(t, link, outgoing: false), isFalse);
    await _press(t, find.text('MCP'));
    expect(find.text('Approval needed'), findsOneWidget);
    link.revoke();
    await t.pumpAndSettle();
    expect(_approve, findsNothing);
    expect(find.text('Waiting for client'), findsOneWidget);
    expect(McpLocalOnly.active, isTrue);
    await _press(t, find.byTooltip('Close'));
    expect(link.approvals, isEmpty);
  });

  for (final redraw in [false, true]) {
    testWidgets(
        'A click started on an old request cannot approve a replacement '
        'with the same code (redraw=$redraw)', (t) async {
      final link = await _start(t, approve: false);
      final gesture = await t.startGesture(t.getCenter(_approve));
      link.revoke();
      link.arrive(8202, '123456');
      if (redraw) await t.pump();
      await gesture.up();
      await t.pumpAndSettle();
      expect(link.approvals, isEmpty);
      expect(link.connected, isFalse);
      expect(find.text('123456   ·   PID 8202'), findsOneWidget);
      await _press(t, _approve);
      expect(link.approvals, [8202]);
    });
  }

  testWidgets('Running once does not pre-approve disclosure or a later request',
      (t) async {
    final link = await _start(t);
    for (final step in [
      (outgoing: false, button: '执行一次', accept: true),
      (outgoing: true, button: '拒绝', accept: false),
      (outgoing: false, button: '拒绝', accept: false),
      (outgoing: false, button: '执行一次', accept: true),
      (outgoing: true, button: '仅发送这次', accept: true),
    ]) {
      final result = _review(t, link, outgoing: step.outgoing);
      await t.pumpAndSettle();
      expect(McpLocalOnly.active, isTrue);
      expect(find.text(step.outgoing ? '核对返回给 AI 的内容' : '核对 AI 操作'),
          findsOneWidget);
      expect(find.text(step.outgoing ? '执行一次' : '仅发送这次'), findsNothing);
      expect(find.textContaining('PID 8201'), findsOneWidget);
      await t.tapAt(const Offset(4, 4));
      await t.pumpAndSettle();
      expect(McpLocalOnly.active, isTrue);
      await _press(t, find.text(step.button));
      expect(await result, step.accept);
      expect(McpLocalOnly.active, isFalse);
      expect(link.connected, isTrue);
    }
  });

  for (final outgoing in [false, true]) {
    testWidgets(
        'Disconnect cancels review without dismissing another dialog '
        '(outgoing=$outgoing)', (t) async {
      final link = await _start(t);
      final result = _review(t, link, outgoing: outgoing);
      await t.pumpAndSettle();
      expect(McpLocalOnly.active, isTrue);
      final other = showDialog<void>(
          context: _home(t),
          builder: (context) => AlertDialog(actions: [
                TextButton(
                    onPressed: () => Navigator.pop(context),
                    child: const Text('Keep working'))
              ]));
      await t.pumpAndSettle();
      link.revoke();
      await t.pumpAndSettle();
      expect(find.text('Keep working'), findsOneWidget);
      expect(McpLocalOnly.active, isFalse);
      expect(await result, isFalse);
      await _press(t, find.text('Keep working'));
      await other;
      expect(find.byType(AlertDialog), findsNothing);
      expect(await _review(t, link), isFalse);
    });
  }

  testWidgets('A complete review preserves a Unicode character at a page break',
      (t) async {
    final link = await _start(t, english: true);
    // The JSON quotation mark puts the high surrogate at offset 4799.
    final text = 's' * 4798 + '💎 XRD';
    final result = _review(t, link, english: true, content: text);
    await t.pumpAndSettle();
    expect(find.text('Review data for the AI client'), findsOneWidget);
    expect(find.text('1 / 2'), findsOneWidget);
    String page() =>
        t.widget<SelectableText>(find.byType(SelectableText)).data!;
    final first = page();
    expect(first.length, 4799);
    await _press(t, find.byIcon(Icons.chevron_right));
    expect(find.text('2 / 2'), findsOneWidget);
    expect(page(), startsWith('💎'));
    expect(first + page(), jsonEncode(text));
    await _press(t, find.byIcon(Icons.chevron_left));
    expect(page(), first);
    expect(McpLocalOnly.active, isTrue);
    await _press(t, find.text('Disconnect'));
    expect(await result, isFalse);
    expect(link.enabled, isFalse);
    expect(link.connected, isFalse);
  });

  testWidgets('Oversized UTF-8 payload is rejected before opening a dialog',
      (t) async {
    final link = await _start(t);
    await expectLater(
        _review(t, link, content: '晶' * 267000), throwsA(isA<McpIssue>()));
    await t.pumpAndSettle();
    expect(find.byType(AlertDialog), findsNothing);
    expect(McpLocalOnly.active, isFalse);
    expect(link.connected, isTrue);
  });

  for (final closing in [false, true]) {
    testWidgets(
        'Losing the workspace cancels the pending disclosure '
        '(closing=$closing)', (t) async {
      final link = await _start(t);
      final result = _review(t, link);
      await t.pumpAndSettle();
      if (closing) {
        await t.tap(find.text('仅发送这次'));
        await t.pump();
      }
      expect(McpLocalOnly.active, isTrue);
      await t.pumpWidget(const SizedBox.shrink());
      await t.pumpAndSettle();
      expect(McpLocalOnly.active, isFalse);
      expect(await result, isFalse);
    });
  }
}
