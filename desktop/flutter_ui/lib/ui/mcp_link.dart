import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math';

import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart' show NavigatorState, TransitionRoute;

typedef McpExecute = Future<Map<String, dynamic>> Function(String operation,
    Map<String, dynamic> params, bool Function() stillAuthorized);

// The paired app may return nested adapter metadata. No action needs a
// model to review a credential, including one inside a list or HTTP header.
final _credentialKey = RegExp(
  r'(?:apikey|accesskey|privatekey|secret(?:key)?|clientsecret|auth(?:orization)?|cookie|bearer|token|ticket|credentials?|password|passwd|passphrase|passcode|sessionid|验证码|口令|令牌|私钥|密码|密钥|凭据|授权码|访问码|安全码|会话标识)$',
  caseSensitive: false,
);
final _labels = RegExp(r'[\s._:\-·\u200b-\u200d\ufeff]+');
final _credentialText = RegExp(
  r'(?:\bbearer\s+[a-z0-9_+/=.\-]{8,}|(?:authorization|cookie|(?:api|access|secret|private)[-_ ]?key|token|ticket|session[-_ ]?id|pass(?:word|wd|phrase|code)|secret|credentials?|口令|密码|令牌|密钥|私钥|凭据|验证码|授权码|安全码|会话标识)\s*["\x27]?\s*[:=：]\s*\S|-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----)',
  caseSensitive: false,
);
bool _credentialName(Object? key) =>
    _credentialKey.hasMatch(key.toString().replaceAll(_labels, '')) ||
    _credentialText.hasMatch(key.toString());

bool containsMcpCredential(Object? value) {
  if (value is Map) {
    return value.entries
        .any((e) => _credentialName(e.key) || containsMcpCredential(e.value));
  }
  if (value is List) return value.any(containsMcpCredential);
  return value is String && _credentialText.hasMatch(value);
}

Object? shareableMcp(Object? value) {
  if (value is Map) {
    return <String, dynamic>{
      for (final e in value.entries)
        if (!_credentialName(e.key)) e.key.toString(): shareableMcp(e.value)
    };
  }
  if (value is List) return value.map(shareableMcp).toList();
  if (value is String) {
    if (value.length > 65536) return '[large field omitted]';
    if (_credentialText.hasMatch(value)) return '[credential omitted]';
  }
  return value;
}

/// UI-only confirmations cannot be approved by the client that requested them.
/// Also used by the existing external research-assistant disclosure dialog.
class McpLocalOnly {
  static int _depth = 0;
  static bool get active => _depth != 0;

  /// A route's result resolves before its exit animation and overlay removal.
  /// Protect the whole visible interval, including a cancellation or reversal.
  static Future<T?> push<T>(
          NavigatorState navigator, TransitionRoute<T> route) =>
      during(() async {
        // A navigator destroyed during app shutdown may never resolve
        // route.popped. The TransitionRoute completes on disposal in both cases.
        unawaited(navigator.push<T>(route));
        return await route.completed;
      });

  static Future<T> during<T>(Future<T> Function() work) async {
    _depth++;
    try {
      return await work();
    } finally {
      _depth--;
    }
  }
}

class McpIssue implements Exception {
  const McpIssue(this.message);
  final String message;
}

/// An independently paired loopback listener. This is not the desktop API,
/// never shares its session credential and has no generic URL forwarding.
class McpLink extends ChangeNotifier {
  McpLink(this.folder, this.execute, {this.onRevoke});
  final Directory folder;
  final McpExecute execute;
  final VoidCallback? onRevoke;
  HttpServer? _server;
  File? _address;
  String? _instance, _client, _code;
  int? _process;
  bool _granted = false, _disposed = false, _busy = false, _opening = false;
  Timer? _expiry;
  int _epoch = 0;
  int get generation => _epoch;
  final _history = <String>[];
  List<String> get history => List.unmodifiable(_history);
  bool get enabled => _server != null;
  bool get connected => _granted && enabled;
  bool get waiting => _client != null && !connected;
  bool get opening => _opening;
  bool get working => _busy;
  String? get pairingCode => _code;
  int? get clientPid => _process;

  void _note(String event) {
    if (_disposed) return;
    final stamp = DateTime.now().toIso8601String().substring(11, 19);
    _history.insert(0, '$stamp   $event');
    if (_history.length > 100) _history.removeLast();
    notifyListeners();
  }

  Future<void> enable() async {
    if (enabled || _disposed || _opening) return;
    final when = ++_epoch;
    _opening = true;
    notifyListeners();
    HttpServer? server;
    try {
      server =
          await HttpServer.bind(InternetAddress.loopbackIPv4, 0, shared: false);
      if (_disposed || _epoch != when) {
        await server.close(force: true);
        return;
      }
      final random = Random.secure();
      final tag = List.generate(
              16, (_) => random.nextInt(256).toRadixString(16).padLeft(2, '0'))
          .join();
      await folder.create(recursive: true);
      // Only port, PID and generation are discoverable. Authorization is held
      // in memory until either side disconnects. Never persist a bearer token.
      final addr = File('${folder.path}/mcp-$pid.json');
      if (_disposed || _epoch != when) {
        await server.close(force: true);
        return;
      }
      if (FileSystemEntity.typeSync(addr.path, followLinks: false) !=
          FileSystemEntityType.notFound) {
        // A crash can leave our PID occupied on a later launch. Never overwrite
        // a link, a different user's content or an unrecognized file.
        if (FileSystemEntity.typeSync(addr.path, followLinks: false) !=
                FileSystemEntityType.file ||
            addr.lengthSync() > 320) throw const McpIssue('无法安全登记工作台，请检查本机配置。');
        final old = jsonDecode(addr.readAsStringSync());
        if (old is! Map ||
            old['schema'] != 1 ||
            old['pid'] != pid ||
            !RegExp(r'^[a-f0-9]{32}$')
                .hasMatch(old['instance']?.toString() ?? '') ||
            old['port'] is! int ||
            old.length != 4) throw const McpIssue('工作台登记文件无效。');
        addr.deleteSync();
      }
      addr.createSync(exclusive: true);
      addr.writeAsStringSync(
          jsonEncode(
              {'schema': 1, 'pid': pid, 'port': server.port, 'instance': tag}),
          flush: true);
      _address = addr;
      _server = server;
      _instance = tag;
      server.idleTimeout = const Duration(seconds: 15);
      server.listen((r) => unawaited(_receive(r, tag)), onError: (_) {
        disable();
      });
      _note('开启本机接入');
    } catch (_) {
      await server?.close(force: true);
      rethrow;
    } finally {
      _opening = false;
      if (!_disposed) notifyListeners();
    }
  }

  void approve(String code, {required int generation}) {
    if (generation != _epoch ||
        !waiting ||
        code != _code ||
        _disposed ||
        !enabled) return;
    _expiry?.cancel();
    _code = null;
    _granted = true;
    _note('已授权进程 $_process');
  }

  void revoke() {
    ++_epoch;
    _expiry?.cancel();
    final active = _client != null;
    _client = null;
    _process = null;
    _code = null;
    _granted = false;
    if (active) {
      onRevoke?.call();
      _note('连接已撤销');
    }
  }

  void disable() {
    revoke();
    final server = _server;
    _server = null;
    unawaited(server?.close(force: true));
    final addr = _address;
    if (addr != null) {
      try {
        if (FileSystemEntity.typeSync(addr.path, followLinks: false) ==
                FileSystemEntityType.file &&
            addr.lengthSync() <= 320 &&
            jsonDecode(addr.readAsStringSync())['instance'] == _instance) {
          addr.deleteSync();
        }
      } catch (_) {/* An obsolete pointer is not an authorization. */}
    }
    _instance = null;
    _address = null;
    if (server != null) _note('本机接入已关闭');
  }

  @override
  void dispose() {
    _disposed = true;
    disable();
    super.dispose();
  }

  Future<void> _receive(HttpRequest request, String generation) async {
    final response = request.response;
    response.headers.contentType = ContentType.json;
    response.headers.set(HttpHeaders.cacheControlHeader, 'no-store');
    response.persistentConnection = false;
    response.statusCode = 403;
    try {
      final headers = request.headers;
      if (generation != _instance ||
          _disposed ||
          request.method != 'POST' ||
          !request.connectionInfo!.remoteAddress.isLoopback ||
          request.uri.path != '/crystal/mcp' ||
          request.uri.hasQuery ||
          headers.contentType?.mimeType != 'application/json' ||
          headers.value('origin') != null ||
          headers.value('referer') != null ||
          headers.value('host') != '127.0.0.1:${_server?.port}' ||
          headers.value('x-crystal-instance') != generation ||
          request.contentLength <= 0 ||
          request.contentLength > 524288) return;
      final client = headers.value('x-crystal-mcp') ?? '';
      if (!RegExp(r'^[a-f0-9]{64}$').hasMatch(client)) return;
      final body = jsonDecode(await utf8.decoder
          .bind(request)
          .join()
          .timeout(const Duration(seconds: 5)));
      if (generation != _instance || _disposed || body is! Map) return;
      final action = body['action'], args = body['params'];
      if (action is! String || args is! Map<String, dynamic>) return;
      final result = await _act(client, action, args);
      if (result == null) {
        response.statusCode = 409;
        return;
      }
      final bytes = utf8.encode(jsonEncode({'ok': true, 'result': result}));
      if (bytes.length > 1048576) throw const McpIssue('回应过大，请缩小选择范围。');
      response.statusCode = 200;
      response.add(bytes);
    } on McpIssue catch (e) {
      response.statusCode = 200;
      response.add(utf8.encode(jsonEncode({'ok': false, 'error': e.message})));
    } catch (_) {
      response.statusCode = 403;
    } finally {
      try {
        await response.close();
      } catch (_) {}
    }
  }

  Future<Map<String, dynamic>?> _act(
      String client, String action, Map<String, dynamic> args) async {
    if (action == 'connect') {
      if (_client != null && _client != client) return null;
      final code = args['code'], process = args['pid'];
      if (code is! String ||
          !RegExp(r'^[0-9]{6}$').hasMatch(code) ||
          process is! int ||
          process <= 0 ||
          process > 4294967295) {
        throw const McpIssue('无效的连接请求。');
      }
      if (_client == null) {
        if (_busy) return null;
        ++_epoch;
        _client = client;
        _code = code;
        _process = process;
        _expiry = Timer(const Duration(minutes: 2), revoke);
        _note('进程 $process 等待本机授权');
      }
      return {'state': connected ? 'connected' : 'pending'};
    }
    if (client != _client) throw const McpIssue('尚未获得授权，或授权已撤销。');
    if (action == 'disconnect') {
      revoke();
      return {'state': 'disconnected'};
    }
    if (!connected) throw const McpIssue('请先在本机核对配对码并授权。');
    if (action == 'status' && (_busy || McpLocalOnly.active)) {
      return {
        'state': 'connected',
        'busy': true,
        'localPrompt': McpLocalOnly.active
      };
    }
    if (_busy || McpLocalOnly.active) return null;
    if (!const {'open', 'ui', 'request', 'status'}.contains(action)) {
      throw const McpIssue('操作不受支持。');
    }
    final epoch = _epoch;
    // Expire locally before the stdio relay times out. A confirmation left
    // on screen cannot submit a write after the requesting client is gone.
    final elapsed = Stopwatch()..start();
    const lifetime = Duration(seconds: 135);
    final deadline = Timer(lifetime, () {
      if (_epoch == epoch && _client == client) revoke();
    });
    bool authorized() =>
        !_disposed &&
        connected &&
        _epoch == epoch &&
        _client == client &&
        elapsed.elapsed < lifetime;
    _busy = true;
    // Only stable command names are eligible for the in-memory audit. No file
    // names, arguments, input characters or result values are retained.
    final part =
        args[{'open': 'id', 'ui': 'action', 'request': 'route'}[action]];
    final tag =
        part is String && RegExp(r'^[a-zA-Z0-9._/-]{1,72}$').hasMatch(part)
            ? '$action · $part'
            : action;
    try {
      final value = await execute(action, args, authorized);
      if (!authorized()) throw const McpIssue('连接已撤销。');
      if (action != 'status') _note('$tag · 已响应');
      return value;
    } catch (e) {
      _note('$tag · 未完成');
      if (e is McpIssue) rethrow;
      throw const McpIssue('请核对本机窗口和操作记录。不要重复提交未确认的操作。');
    } finally {
      deadline.cancel();
      elapsed.stop();
      _busy = false;
    }
  }
}
