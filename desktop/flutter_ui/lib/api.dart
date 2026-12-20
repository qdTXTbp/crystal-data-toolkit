import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

/// 后端异常：把 HTTP 状态码与 {"error": "..."} 一并带出来。
class ApiError implements Exception {
  ApiError(this.message, [this.status]);
  final String message;
  final int? status;
  @override
  String toString() => status == null ? message : 'HTTP $status: $message';
}

/// The user dismissed the destination picker. This is not a failed export.
class ExportCancelled implements Exception {
  const ExportCancelled();
  @override
  String toString() => '已取消导出';
}

String exportFailure(Object error, String prefix) =>
    error is ExportCancelled ? error.toString() : '$prefix$error';

/// 本机 HTTP 客户端（零第三方依赖，只用 dart:io）。
///
/// 与 webui 走同一套接口：docs/API.md 是唯一契约。
class Api {
  Api(this.base, {this.token});

  /// 例如 http://127.0.0.1:8770
  final String base;
  final String? token;
  final HttpClient _client = HttpClient()
    ..connectionTimeout = const Duration(seconds: 10);

  Uri _uri(String path) => Uri.parse('$base$path');

  Future<HttpClientRequest> _request(String method, String path) async {
    final req = await _client.openUrl(method, _uri(path));
    if (token != null) req.headers.set('X-Crystal-Desktop', token!);
    req.headers.set('X-Crystal-Export', 'choose');
    return req;
  }

  String _err(String body, int code) {
    try {
      final j = jsonDecode(body);
      if (code == 409 && j is Map && j['cancelled'] == 'export') {
        throw const ExportCancelled();
      }
      if (j is Map && j['error'] != null) return j['error'].toString();
    } on FormatException {
      // Older servers can also return plain text.
    }
    return body.isEmpty ? 'HTTP $code' : body;
  }

  Future<dynamic> getJson(String path) async {
    final res = await (await _request('GET', path)).close();
    final body = await res.transform(utf8.decoder).join();
    if (res.statusCode >= 400) throw ApiError(_err(body, res.statusCode), res.statusCode);
    return jsonDecode(body);
  }

  Future<dynamic> postJson(String path, Map<String, dynamic> payload) async {
    final req = await _request('POST', path);
    final payloadBytes = utf8.encode(jsonEncode(payload));
    req.headers.contentType = ContentType.json;
    // 必须显式给 Content-Length：否则 Dart 用 chunked 编码，
    // 服务端按 Content-Length 读会读到 0 字节，然后连接提前关闭。
    req.contentLength = payloadBytes.length;
    req.add(payloadBytes);
    final res = await req.close();
    final body = await res.transform(utf8.decoder).join();
    if (res.statusCode >= 400) throw ApiError(_err(body, res.statusCode), res.statusCode);
    return jsonDecode(body);
  }

  Future<Uint8List> getBytes(String path) async {
    final res = await (await _request('GET', path)).close();
    final chunks = <int>[];
    await for (final c in res) {
      chunks.addAll(c);
    }
    if (res.statusCode >= 400) {
      throw ApiError(_err(utf8.decode(chunks), res.statusCode), res.statusCode);
    }
    return Uint8List.fromList(chunks);
  }

  void close() => _client.close(force: true);
}
