import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:webview_windows/webview_windows.dart';

import 'mcp_link.dart';

/// The caller supplies a fixed official link and exact allowed host names.
/// A lookup stays on top of the original result list, retaining its scroll position.
Future<void> showReferenceReader(
  BuildContext context, {
  required String source,
  required String title,
  required String url,
  required List<String> hosts,
  required bool english,
  String query = '',
}) {
  final allowed = Set<String>.unmodifiable(hosts.map((s) => s.toLowerCase()));
  return McpLocalOnly.push<void>(
    Navigator.of(context, rootNavigator: true),
    DialogRoute<void>(
      context: context,
      builder: (_) => _Reader(
        title: title,
        source: source,
        link: url,
        hosts: allowed,
        english: english,
        query: query.trim(),
      ),
    ),
  );
}

final _authority = RegExp(r'^https://([^/?#]+)', caseSensitive: false);
final _unsafeUrl = RegExp(r'[\x00-\x20\x7f\\]');
final _label = RegExp(r'^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$');

String? _officialHost(String address, Set<String> allowed) {
  if (_unsafeUrl.hasMatch(address)) return null;
  final raw = _authority.firstMatch(address)?.group(1)?.toLowerCase();
  final uri = Uri.tryParse(address);
  if (raw == null ||
      uri == null ||
      uri.scheme != 'https' ||
      uri.userInfo.isNotEmpty) {
    return null;
  }
  final host = uri.host.toLowerCase();
  // Compare the original authority as well as the parsed host. Reject encoded
  // separators, empty userinfo, IP literals, alternate ports and wildcards.
  if (!allowed.contains(host) || (raw != host && raw != '$host:443'))
    return null;
  final parts = host.split('.');
  if (host.length > 253 ||
      parts.length < 2 ||
      !parts.every(_label.hasMatch) ||
      !RegExp(r'^[a-z]{2,63}$').hasMatch(parts.last) ||
      const {'local', 'localhost', 'internal'}.contains(parts.last)) {
    return null;
  }
  return host;
}

class _Reader extends StatefulWidget {
  const _Reader({
    required this.title,
    required this.source,
    required this.link,
    required this.hosts,
    required this.english,
    required this.query,
  });

  final String title, source, link, query;
  final Set<String> hosts;
  final bool english;

  @override
  State<_Reader> createState() => _ReaderState();
}

enum _Problem { invalid, blocked, runtime, network, access, timeout }

class _ReaderState extends State<_Reader> {
  late final String? _entry = _officialHost(widget.link, widget.hosts);
  final _events = <StreamSubscription<dynamic>>[];
  WebviewController? _browser;
  Timer? _deadline, _noticeTimer;
  _Problem? _problem;
  int _session = 0;
  bool _back = false, _forward = false, _loading = true;
  String? _host, _notice;

  String _t(String zh, String en) => widget.english ? en : zh;
  bool _current(int id) => mounted && id == _session;
  bool get _ready => _host != null && !_loading && _problem == null;

  @override
  void initState() {
    super.initState();
    if (_entry == null) {
      _problem = _Problem.invalid;
    } else {
      unawaited(_start());
    }
  }

  void _watch(int id) {
    _deadline?.cancel();
    _deadline =
        Timer(const Duration(seconds: 30), () => _fail(id, _Problem.timeout));
  }

  static Future<void> _stop(WebviewController view) async {
    try {
      await view.stop().timeout(const Duration(seconds: 1));
    } catch (_) {
      // Even a lost navigation channel must not prevent disposal.
    }
    try {
      await view.dispose();
    } catch (_) {
      // The native host may already be closed.
    }
  }

  void _detach() {
    _session++;
    _deadline?.cancel();
    for (final event in _events) {
      unawaited(event.cancel());
    }
    _events.clear();
    final view = _browser;
    _browser = null;
    if (view != null) unawaited(_stop(view));
  }

  void _fail(int id, _Problem issue) {
    if (!_current(id)) return;
    _detach();
    setState(() {
      _problem = issue;
      _host = null;
      _back = _forward = false;
    });
  }

  Future<void> _start() async {
    if (_entry == null) return;
    final id = ++_session;
    setState(() {
      _problem = null;
      _loading = true;
    });
    _watch(id);
    try {
      final version = await WebviewController.getWebViewVersion();
      if (!_current(id)) return;
      if (version == null || version.trim().isEmpty) {
        _fail(id, _Problem.runtime);
        return;
      }
      final view = WebviewController();
      // The plugin permits dispose only after successful initialization.
      await view.initialize();
      if (!_current(id)) {
        await _stop(view);
        return;
      }
      _browser = view;
      await view.setPopupWindowPolicy(WebviewPopupWindowPolicy.deny);
      if (!_current(id)) return;
      _events.addAll([
        // webview_windows 0.4 reports a source change AFTER navigation starts.
        // No WebView navigation delegate, host messages or injected scripts.
        view.url.listen((url) {
          if (!_current(id)) return;
          final host = _officialHost(url, widget.hosts);
          if (host == null) {
            _fail(id, _Problem.blocked);
            return;
          }
          setState(() => _host = host);
          if (_ready) _deadline?.cancel();
        }),
        view.historyChanged.listen((history) {
          if (!_current(id)) return;
          setState(() {
            _back = history.canGoBack;
            _forward = history.canGoForward;
          });
        }),
        view.loadingState.listen((state) {
          if (!_current(id) || state == LoadingState.none) return;
          setState(() => _loading = state == LoadingState.loading);
          if (_ready) {
            _deadline?.cancel();
          } else {
            _watch(id);
          }
        }),
        view.onLoadError.listen((error) {
          _fail(
              id,
              error ==
                      WebErrorStatus
                          .WebErrorStatusValidAuthenticationCredentialsRequired
                  ? _Problem.access
                  : _Problem.network);
        }),
      ]);
      setState(() {});
      // Webview attaches its permission delegate in initState. Wait for it
      // before requesting the first URL, including on retry.
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (_current(id))
          unawaited(_navigate(id, () => view.loadUrl(widget.link)));
      });
    } catch (_) {
      _fail(id, _Problem.runtime);
    }
  }

  Future<void> _navigate(int id, Future<void> Function() action,
      {bool history = false}) async {
    if (!_current(id)) return;
    // Same-document history changes do not always emit navigationCompleted.
    if (!history) {
      _watch(id);
      setState(() => _loading = true);
    }
    try {
      await action();
    } catch (_) {
      _fail(id, _Problem.network);
    }
  }

  Future<void> _copy(bool query) async {
    if (!query && _entry == null) return;
    String text;
    try {
      // Never copy a post-login URL, cookies, or any data from the web page.
      await Clipboard.setData(
          ClipboardData(text: query ? widget.query : widget.link));
      text = query
          ? _t('已复制检索词', 'Search terms copied')
          : _t('已复制官方链接', 'Official link copied');
    } catch (_) {
      text = _t('剪贴板不可用', 'Clipboard unavailable');
    }
    if (!mounted) return;
    _noticeTimer?.cancel();
    setState(() => _notice = text);
    _noticeTimer = Timer(const Duration(seconds: 3), () {
      if (mounted) setState(() => _notice = null);
    });
  }

  @override
  void dispose() {
    _noticeTimer?.cancel();
    _detach();
    super.dispose();
  }

  Widget _button(IconData icon, String name, VoidCallback? action) =>
      IconButton(
          tooltip: name,
          icon: Icon(icon, size: 19),
          onPressed: action,
          style: IconButton.styleFrom(
            minimumSize: const Size.square(36),
            padding: const EdgeInsets.all(7),
            tapTargetSize: MaterialTapTargetSize.shrinkWrap,
          ));

  Widget _toolbar(ColorScheme colors, bool narrow) {
    final view = _browser;
    final title = widget.title, source = widget.source;
    final label =
        source.isEmpty || title == source ? title : '$title · $source';
    final host = _host ?? _entry;
    final id = _session;
    final controls = [
      _button(
          Icons.arrow_back_rounded,
          _t('后退', 'Back'),
          _ready && _back && view != null
              ? () => _navigate(id, view.goBack, history: true)
              : null),
      _button(
          Icons.arrow_forward_rounded,
          _t('前进', 'Forward'),
          _ready && _forward && view != null
              ? () => _navigate(id, view.goForward, history: true)
              : null),
      _button(Icons.refresh_rounded, _t('刷新', 'Refresh'),
          _ready && view != null ? () => _navigate(id, view.reload) : null),
      if (widget.query.isNotEmpty)
        _button(Icons.content_copy_outlined, _t('复制检索词', 'Copy search terms'),
            () => _copy(true)),
      if (_entry != null)
        _button(Icons.link_rounded, _t('复制官方链接', 'Copy official link'),
            () => _copy(false)),
    ];
    final close = _button(Icons.close_rounded, _t('关闭阅读器', 'Close reader'),
        () => Navigator.of(context).pop());
    return Material(
      color: colors.surfaceContainerLow,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          Row(children: [
            Icon(Icons.menu_book_rounded, size: 19, color: colors.primary),
            const SizedBox(width: 8),
            Expanded(
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                  Text(label,
                      overflow: TextOverflow.ellipsis,
                      maxLines: 1,
                      style: const TextStyle(
                          fontSize: 14, fontWeight: FontWeight.w600)),
                  if (host != null)
                    Tooltip(
                        message: host,
                        child: Text(host,
                            textDirection: TextDirection.ltr,
                            maxLines: 2,
                            overflow: TextOverflow.ellipsis,
                            style: TextStyle(
                                fontSize: 12, color: colors.primary))),
                ])),
            if (!narrow) ...controls,
            close,
          ]),
          if (narrow) Wrap(children: controls),
        ]),
      ),
    );
  }

  Widget _warning(_Problem problem, ColorScheme colors) => Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(18),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 520),
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              Icon(Icons.info_outline_rounded, color: colors.primary, size: 30),
              const SizedBox(height: 10),
              Text(
                  switch (problem) {
                    _Problem.invalid => _t('当前链接不在官方域名列表内，未打开。',
                        'This link is outside the approved sites and was not opened.'),
                    _Problem.blocked => _t('检测到非授权跳转，已关闭网页。',
                        'Closed the page after detecting an unapproved redirect.'),
                    _Problem.runtime => _t('内嵌浏览器不可用。请检查 WebView2 运行时。',
                        'The built-in reader is unavailable. Check the WebView2 Runtime.'),
                    _Problem.access => _t('官网要求登录或订阅，请按已有权限访问。',
                        'The site requires sign-in or a subscription. Use your authorized access.'),
                    _Problem.timeout => _t('等待官网响应超时，请检查网络。',
                        'The official site timed out. Check your connection.'),
                    _Problem.network => _t('未能加载官网，请检查网络或稍后重试。',
                        'Unable to load the official site. Check your connection or try again later.'),
                  },
                  textAlign: TextAlign.center),
              if (_entry != null) ...[
                const SizedBox(height: 12),
                SelectableText(widget.link,
                    textDirection: TextDirection.ltr,
                    style: TextStyle(
                        color: colors.onSurfaceVariant, fontSize: 12)),
                const SizedBox(height: 12),
                FilledButton.icon(
                    onPressed: _start,
                    icon: const Icon(Icons.refresh_rounded, size: 18),
                    label: Text(_t('重试官方链接', 'Retry official link'))),
              ],
            ]),
          ),
        ),
      );

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    final view = _browser;
    final issue = _problem;
    final narrow = MediaQuery.sizeOf(context).width < 640;
    return PopScope<void>(
        onPopInvokedWithResult: (popped, _) {
          // Esc, the close button and a barrier tap can all win a race with
          // initialization. Invalidate callbacks at pop, not after the fade.
          if (popped) _detach();
        },
        child: Dialog(
          insetPadding: EdgeInsets.all(narrow ? 6 : 20),
          clipBehavior: Clip.antiAlias,
          backgroundColor: colors.surface,
          child: SizedBox(
              width: 1280,
              height: 960,
              child: Column(children: [
                _toolbar(colors, narrow),
                const Divider(height: 1),
                Expanded(
                    child: issue != null
                        ? _warning(issue, colors)
                        : Stack(
                            fit: StackFit.expand,
                            children: [
                              if (view != null)
                                IgnorePointer(
                                    ignoring: !_ready,
                                    child: Webview(view,
                                        permissionRequested: (_, __, ___) =>
                                            WebviewPermissionDecision.deny)),
                              if (!_ready)
                                ColoredBox(
                                    color: colors.surface,
                                    child: const Center(
                                        child: SizedBox.square(
                                            dimension: 24,
                                            child: CircularProgressIndicator(
                                                strokeWidth: 2)))),
                            ],
                          )),
                const Divider(height: 1),
                if (_entry != null)
                  Padding(
                    padding:
                        const EdgeInsets.symmetric(vertical: 6, horizontal: 12),
                    child: Semantics(
                        liveRegion: _notice != null,
                        child: Text(
                          _notice ??
                              _t('登录或订阅由官网管理。可复制官方链接自行访问。',
                                  'Sign-in and subscriptions are managed by the site. Copy the official link to visit separately.'),
                          style: TextStyle(
                              color: _notice == null
                                  ? colors.onSurfaceVariant
                                  : colors.primary,
                              fontSize: 12),
                          textAlign: TextAlign.center,
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                        )),
                  ),
              ])),
        ));
  }
}
