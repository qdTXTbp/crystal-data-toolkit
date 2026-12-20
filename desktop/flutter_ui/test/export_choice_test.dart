import 'dart:convert';
import 'dart:io';

import 'package:crystal_ui/api.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test(
      'desktop requests opt in and distinguish picker cancellation from failure',
      () async {
    final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
    addTearDown(() => server.close(force: true));
    final api = Api('http://127.0.0.1:${server.port}', token: 'test-only');
    addTearDown(api.close);
    final seen = <String>[];
    server.listen((request) async {
      expect(request.headers.value('X-Crystal-Export'), 'choose');
      expect(request.headers.value('X-Crystal-Desktop'), 'test-only');
      await request.drain<void>();
      seen.add(request.method);
      final cancel = request.uri.path != '/service-error';
      request.response.statusCode = 409;
      request.response.headers.contentType = ContentType.json;
      request.response.write(jsonEncode(
          cancel ? {'cancelled': 'export'} : {'error': 'file exists'}));
      await request.response.close();
    });
    await expectLater(
        api.getJson('/api/structure/figure'), throwsA(isA<ExportCancelled>()));
    await expectLater(
        api.postJson('/api/batch/start', {}), throwsA(isA<ExportCancelled>()));
    await expectLater(api.getBytes('/api/desktop/project/publication'),
        throwsA(isA<ExportCancelled>()));
    await expectLater(api.getJson('/service-error'), throwsA(isA<ApiError>()));
    expect(seen, ['GET', 'POST', 'GET', 'GET']);
    expect(exportFailure(const ExportCancelled(), '导出失败：'), '已取消导出');
    expect(exportFailure(ApiError('文件不可写'), '导出失败：'), '导出失败：文件不可写');
  });
}
