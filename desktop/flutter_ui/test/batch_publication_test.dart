import 'dart:convert';
import 'dart:typed_data';
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/publication.dart';
import 'package:crystal_ui/ui/batch_dialog.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class StyleApi extends Api {
  StyleApi() : super('http://localhost');
  String preview = '';
  @override
  Future<dynamic> getJson(String path) async {
    final id = Uri.parse(path).queryParameters['result'];
    return <String, dynamic>{
      'id': id,
      'project': 'p',
      'data': {'summary': 'second'}
    };
  }

  @override
  Future<Uint8List> getBytes(String path) async {
    preview = path;
    return base64Decode(
        'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=');
  }

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    expect(path, batchPath);
    switch (body['action']) {
      case 'list':
        return {
          'templates': [
            {'id': 't', 'title': 'A', 'version': 1}
          ],
          'jobs': [
            {
              'id': 'j',
              'title': 'A',
              'version': 1,
              'done': 0,
              'total': 1,
              'created': 'demo'
            }
          ]
        };
      case 'preview':
        return {
          'spec': {'operation': 'peaks', 'options': {}, 'publication': style},
          'items': [
            {'name': 'demo.csv', 'id': 'a', 'reason': ''}
          ]
        };
      case 'cancel':
        expect(body['job'], 'j');
        return {
          'id': 'j',
          'template': 't',
          'items': [
            {'status': 'cancelled', 'name': 'demo.csv'}
          ]
        };
      case 'status':
      case 'create':
        return {
          'id': 'j',
          'template': 't',
          'items': [
            {'status': 'pending', 'name': 'demo.csv'}
          ]
        };
      case 'step':
        return {
          'id': 'j',
          'template': 't',
          'items': [
            {'status': 'done', 'name': 'demo.csv', 'result': 'r'}
          ]
        };
      case 'export':
        expect(body['job'], 'j');
        return {'path': 'demo.zip', 'exported': 1, 'skipped': 0};
      default:
        throw StateError('unexpected');
    }
  }
}

const style = {
  'width': 120,
  'font': 9,
  'line': 1.5,
  'dpi': 600,
  'decimals': 3,
  'mono': true,
  'legend': false,
  'reverse': true
};
void main() {
  testWidgets('cancelling pending items requires explicit confirmation',
      (tester) async {
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(body: BatchDialog(api: StyleApi(), project: 'p'))));
    await tester.pumpAndSettle();
    await tester.tap(find.byType(DropdownButton<String>).last);
    await tester.pumpAndSettle();
    await tester.tap(find.textContaining('0/1').last);
    await tester.pumpAndSettle();
    await tester.tap(find.text('取消剩余项'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('返回'));
    await tester.pumpAndSettle();
    expect(find.text('继续未完成项'), findsOneWidget);
    await tester.tap(find.text('取消剩余项'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('确认取消'));
    await tester.pumpAndSettle();
    expect(find.textContaining('已取消 1'), findsOneWidget);
    expect(find.text('继续未完成项'), findsNothing);
  });
  testWidgets('print presets and restored axes update the requested preview',
      (tester) async {
    tester.view.physicalSize = const Size(1600, 1200);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final api = StyleApi();
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: PublicationDialog(api: api, project: 'p', record: const {
      'id': 'a',
      'data': {
        'summary': 'first',
        'series': [],
        'axes': {'xReverse': true}
      }
    }, records: const [
      {'id': 'a', 'asset': 'A', 'operation': 'peaks'},
      {'id': 'b', 'asset': 'B', 'operation': 'cell'}
    ]))));
    await tester.pumpAndSettle();
    Future<Map> click(String text) async {
      await tester.ensureVisible(find.text(text));
      await tester.tap(find.text(text));
      await tester.pumpAndSettle();
      return Uri.parse(api.preview).queryParameters;
    }

    expect((await click('单栏 85 mm'))['width'], '85');
    expect((await click('双栏 180 mm'))['font'], '9');
    final a4 = await click('A4 版心 170 mm');
    expect(a4['width'], '170');
    expect(a4['line'], '1.5');
    expect((await click('黑白线型'))['mono'], '1');
    final color = await click('色觉友好线型');
    expect(color['mono'], '0');
    expect(color['reverse'], '1');
    expect((await click('B'))['reverse'], '0');
  });

  testWidgets('custom width follows result switch but sample note does not',
      (tester) async {
    tester.view.physicalSize = const Size(1440, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final api = StyleApi();
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: PublicationDialog(api: api, project: 'p', record: const {
      'id': 'a',
      'data': {'summary': 'first'}
    }, records: const [
      {'id': 'a', 'asset': 'A', 'operation': 'peaks'},
      {'id': 'b', 'asset': 'B', 'operation': 'cell'}
    ]))));
    await tester.pumpAndSettle();
    await tester.tap(find.text('版宽与脚注'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextFormField).first, '103');
    await tester.enterText(find.byType(TextFormField).last, 'Si & 50%');
    await tester.tap(find.text('应用'));
    await tester.pumpAndSettle();
    expect(Uri.parse(api.preview).queryParameters['footnote'], 'Si & 50%');
    await tester.tap(find.text('B'));
    await tester.pumpAndSettle();
    final q = Uri.parse(api.preview).queryParameters;
    expect(q['result'], 'b');
    expect(q['width'], '103');
    expect(q['footnote'], '');
    expect(find.text('second'), findsOneWidget);
  });
  testWidgets('versioned style is restored and passed back without exporting',
      (tester) async {
    final api = StyleApi();
    Map? saved;
    await tester.pumpWidget(MaterialApp(
        home: Builder(
            builder: (context) => Scaffold(
                body: TextButton(
                    child: const Text('open'),
                    onPressed: () async {
                      saved = await showDialog<Map>(
                          context: context,
                          builder: (_) => PublicationDialog(
                                  api: api,
                                  project: 'p',
                                  templateTitle: 'A',
                                  record: const {
                                    'id': 'r',
                                    'data': {'summary': 'peaks', 'series': []},
                                    'params': {
                                      'provenance': {
                                        'batch': {'publication': style}
                                      }
                                    }
                                  }));
                    })))));
    await tester.tap(find.text('open'));
    await tester.pumpAndSettle();
    expect(api.preview, contains('width=120'));
    expect(api.preview, contains('mono=1'));
    await tester.tap(find.text('保存模板'));
    await tester.pumpAndSettle();
    expect(saved?['publication'], style);
    expect(saved?['title'], 'A');
  });
  testWidgets('preflight shows layout and exports successful items',
      (tester) async {
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(body: BatchDialog(api: StyleApi(), project: 'p'))));
    await tester.pumpAndSettle();
    expect(find.textContaining('120 mm · 600 dpi'), findsOneWidget);
    await tester.tap(find.text('开始批处理'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('导出成功项 (1)'));
    await tester.pumpAndSettle();
    expect(find.textContaining('demo.zip'), findsOneWidget);
    expect(find.byType(LinearProgressIndicator), findsNothing);
    await tester.tap(find.text('关闭').last);
    await tester.pumpAndSettle();
    expect(find.textContaining('demo.zip'), findsNothing);
  });
}
