import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import '../api.dart';
import 'mol3d.dart' show StructGeometry;
import 'tool_session.dart';

typedef WindowResult = void Function(dynamic value);

class _Peer {
  _Peer(
      this.key, this.label, this.api, this.payload, this.draft, this.onResult);
  final ToolWindowKey key;
  final String label;
  final Api api;
  final Map<String, dynamic> payload;
  final ToolDraftFile draft;
  final WindowResult onResult;
  final ready = Completer<void>();
  Completer<bool>? frozen;
  Process? process;
  int requests = 0;
  bool busy = false, dirty = false, done = false;
  bool get working => !ready.isCompleted || busy || requests > 0;
  void send(Map frame) {
    if (!done) process?.stdin.add(toolFrame(frame));
  }
}

/// All HTTP and archival writes stay in the parent. The child receives only
/// the requested document and protocol replies, never the desktop token.
class ToolWindows extends ChangeNotifier {
  ToolWindows(this.notify, {this.spawn});
  final Future<Process> Function()? spawn;
  final ValueChanged<String> notify;
  final Map<ToolWindowKey, _Peer> _open = {};
  Directory? root;
  bool _closing = false;
  bool get active => _open.isNotEmpty;
  bool get busy => _open.values.any((p) => p.working);
  Map<ToolWindowKey, String> get titles => {
        for (final p in _open.values)
          p.key: p.label +
              (p.working
                  ? ' · 运行中'
                  : p.dirty
                      ? ' · 有草稿'
                      : '')
      };
  void focus(ToolWindowKey key) => _open[key]?.send({'type': 'focus'});

  Future<void> launch(Api api, ToolWindowKey key, String label,
      Map<String, dynamic> payload, WindowResult onResult) async {
    if (_closing) throw StateError('工作台正在退出，请先取消退出。');
    if (_open.containsKey(key)) {
      focus(key);
      return;
    }
    if (root == null) throw StateError('草稿目录尚未就绪，请稍后重试。');
    final p =
        _Peer(key, label, api, payload, ToolDraftFile(root!, key), onResult);
    final initial = p.draft.open();
    p.dirty = initial.isNotEmpty;
    _open[key] = p;
    notifyListeners();
    try {
      final process = spawn != null
          ? await spawn!()
          : await Process.start(Platform.resolvedExecutable, [toolArgument],
              workingDirectory: File(Platform.resolvedExecutable).parent.path);
      p.process = process;
      unawaited(process.stderr.drain<void>());
      unawaited(process.stdin.done.catchError((Object _) {}));
      unawaited(_listen(p, process));
      p.send({
        'type': 'open',
        'tool': key.tool,
        'project': key.project,
        'label': label,
        'data': payload,
        'initial': initial
      });
      await p.ready.future.timeout(const Duration(seconds: 30));
    } catch (e) {
      _open.remove(key);
      p.process?.kill();
      notifyListeners();
      rethrow;
    }
  }

  Future<void> _listen(_Peer p, Process process) async {
    try {
      await for (final msg in toolPackets(process.stdout)) {
        if (!identical(_open[p.key], p)) break;
        switch (msg['type']) {
          case 'ready':
            if (!p.ready.isCompleted) p.ready.complete();
          case 'state':
            p.busy = msg['busy'] == true;
            p.dirty = msg['dirty'] == true;
          case 'frozen':
            if (p.frozen?.isCompleted == false)
              p.frozen!.complete(msg['ok'] == true);
          case 'request':
            unawaited(_handle(p, msg));
          case 'finished':
            p.done = true;
            if (msg['result'] != null) p.onResult(msg['result']);
        }
        notifyListeners();
      }
    } catch (e, trace) {
      if (!p.ready.isCompleted) p.ready.completeError(e, trace);
      process.kill();
    } finally {
      if (!p.ready.isCompleted) p.ready.completeError(StateError('编辑窗口启动失败。'));
      if (p.frozen?.isCompleted == false) p.frozen!.complete(p.done);
      if (identical(_open[p.key], p)) {
        _open.remove(p.key);
        notifyListeners();
        if (!p.done && !_closing) notify(p.label + ' 窗口异常关闭，可重新打开检查已保存草稿。');
      }
    }
  }

  // The child can nominate a centre, never a file, destination or URL.
  // Bind the source and edited view to the same snapshot it is displaying.
  Future<String> _coordination(_Peer p, Map message) async {
    final selection = message['value'];
    final raw = p.payload['geometry'];
    if (p.key.tool != 'crystal' || message['path'] != '' ||
        selection is! Map || selection.length != 1 ||
        selection['centre'] is! int || raw is! Map<String, dynamic>) {
      throw const FormatException('配位对照请求与当前窗口不符。');
    }
    final int centre = selection['centre'];
    final source = raw['source_path'];
    final model = StructGeometry.fromJson(raw);
    final view = model.viewId;
    if (source is! String || source.isEmpty || view == null || view.isEmpty) {
      throw const FormatException('无法核对结构来源，请重新打开 CIF。');
    }
    if (centre < 0 || centre >= model.atoms.length ||
        !model.polys.any((p) => p.centre == centre && p.faces.isNotEmpty &&
            p.element == model.atoms[centre].element)) {
      throw const FormatException('配位中心无效，请重新选择。');
    }
    final element = model.atoms[centre].element;
    final language = p.payload['english'] == true ? 'en' : 'zh';
    final request = Uri(path: '/api/structure/panels', queryParameters: {
      'expected_cif': source, 'view': view,
      'centre': '$centre', 'element': element,
      'w': '1600', 'h': '800', 'cols': '2', 'context': 'cell',
      'language': language,
      if (model.periodic.isNotEmpty && p.payload['markImageExport'] != false)
        'periodic': language,
    });
    final result = await p.api.getJson(request.toString());
    if (result is! Map || result['centre'] != centre ||
        result['element'] != element || result['panels'] != 2 ||
        result['path'] is! String || (result['path'] as String).isEmpty) {
      throw const FormatException('无法核对配位中心或文件，请检查所选保存位置。');
    }
    return result['path'] as String;
  }

  Future<void> _handle(_Peer p, Map m) async {
    p.requests++;
    notifyListeners();
    final response = <String, dynamic>{'type': 'reply', 'id': m['id']};
    try {
      if (m['method'] == 'draft') {
        p.draft.update(m['value']);
        response['value'] = p.draft.revision;
      } else if (m['method'] == 'coordination') {
        response['value'] = await _coordination(p, m);
      } else {
        final String path = m['path'];
        final uri = Uri.parse(path);
        final Map<String, dynamic>? body = m['value'];
        if (!path.startsWith('/api/') ||
            uri.hasAuthority ||
            uri.hasScheme ||
            uri.pathSegments.contains('..') ||
            (body?['project'] != null && body?['project'] != p.key.project) ||
            (uri.queryParameters['project'] != null &&
                uri.queryParameters['project'] != p.key.project)) {
          throw const FormatException('请求目标与窗口来源不一致。');
        }
        const operations = {
          'fit': 'fit',
          'micro': 'microscopy',
          'xrd': 'multiphase',
          'quant': 'quantitation',
          'pls': 'pls'
        };
        final parent = p.payload['parent'];
        final tool = p.key.tool;
        final allowed = switch (uri.path) {
          '/api/desktop/figures/proof' =>
              m['method']=='post' && path==uri.path && body?['project']==p.key.project &&
              const {'publication','panels'}.contains(tool) && body?['kind']==tool &&
              (const {'choose','discard'}.contains(body?['action']) ||
                const {'save','preview'}.contains(body?['action']) &&
                (tool=='panels' && body?['options']?['panels'] is List ||
                 tool=='publication' && body?['results'] is List &&
                   body?['results'].length==1 && body?['results'][0]==parent?['id'])),
          '/api/desktop/figures' => tool == 'panels' &&
              body?['project'] == p.key.project &&
              const {'export', 'preview'}.contains(body?['action']),
          '/api/desktop/project/publication' => tool == 'publication' &&
              uri.queryParameters['id'] == p.key.project &&
              uri.queryParameters['result'] == parent?['id'],
          '/api/desktop/project/analyze' => operations.containsKey(tool) &&
              operations[tool] == body?['operation'] &&
              (body?['parent'] == null || body?['parent'] == parent?['id']) &&
              body?['project'] == p.key.project &&
              (body?['asset'] == p.key.asset ||
                  (tool == 'quant' || tool == 'pls') &&
                      (p.payload['assets'] as List)
                          .any((a) => a['id'] == body?['asset'])),
          '/api/desktop/project/fit-source' =>
            tool == 'fit' && body?['asset'] == p.key.asset,
          '/api/desktop/project/presets' =>
            const {'xrd', 'publication', 'panels', 'fit'}.contains(tool),
          '/api/desktop/gemology/microscopy' =>
            tool == 'micro' && body?['asset'] == p.key.asset,
          '/api/desktop/spectroscopy/quantitation' => tool == 'quant',
          '/api/desktop/spectroscopy/pls' ||
          '/api/desktop/spectroscopy/pls/reconstruct' =>
            tool == 'pls',
          '/api/pick' =>
            tool == 'pls' && uri.queryParameters['kind'] == 'pls_model',
          _ => false
        };
        if (!allowed) throw const FormatException('该操作不属于当前编辑窗口。');
        // Refuse a write from a stale snapshot after a library restore.
        if ((body?['action'] == 'save' ||
            path == '/api/desktop/project/analyze' ||
            (path == '/api/desktop/figures/proof' && body?['action']=='preview') ||
            (tool == 'panels' && path == '/api/desktop/figures') ||
            (p.key.tool == 'publication' &&
                m['method'] == 'get' &&
                uri.queryParameters['preview'] != '1'))) {
          final source = p.payload['asset'];
          final current = await p.api.getJson('/api/desktop/project?id=' +
              Uri.encodeQueryComponent(p.key.project));
          if (parent != null && parent['id'] != null) {
            final previousHash =
                parent['params']?['provenance']?['output_sha256'];
            final fresh = await p.api.getJson(Uri(
                path: '/api/desktop/project/result',
                queryParameters: {
                  'id': p.key.project,
                  'result': parent['id']
                }).toString());
            if (fresh['project'] != p.key.project ||
                fresh['id'] != parent['id'] ||
                fresh['asset'] != parent['asset'] ||
                fresh['params']?['provenance']?['output_sha256'] !=
                    previousHash) {
              throw const FormatException('来源结果已更新，请重新打开并核对版本。');
            }
          }
          if (tool == 'xrd' && path == '/api/desktop/project/analyze') {
            final catalog = await p.api.getJson('/api/desktop/project/catalog');
            for (final phase in body!['options']['phases']) {
              bool matches(dynamic a) =>
                  a['id'] == phase['id'] && a['project'] == phase['project'];
              final old =
                  (p.payload['catalog'] as List).where(matches).firstOrNull;
              final now = (catalog['items'] as List).where(matches).firstOrNull;
              if (old == null ||
                  now == null ||
                  now['sha256'] != old['sha256']) {
                throw const FormatException('参考 CIF 已更改，请核对原件。');
              }
            }
          }
          if (tool == 'panels' && const {'/api/desktop/figures','/api/desktop/figures/proof'}.contains(path)) {
            for (final panel in (body!['panels'] ?? body['options']['panels'])) {
              final id = panel['result'];
              final before = (p.payload['history'] as List)
                  .where((r) => r['id'] == id)
                  .firstOrNull;
              final after = (current['results'] as List)
                  .where((r) => r['id'] == id)
                  .firstOrNull;
              if (before == null ||
                  after == null ||
                  before['asset'] != after['asset'] ||
                  before['params']?['provenance']?['output_sha256'] !=
                      after['params']?['provenance']?['output_sha256']) {
                throw const FormatException('子图来源已变化，请重新选择结果版本。');
              }
            }
          }
          final assets = current['assets'] as List;
          final previous = [
            if (source != null) source,
            ...?p.payload['assets'] as List?
          ];
          if (current['id'] != p.key.project ||
              previous.any((a) => !assets.any(
                  (b) => b['id'] == a['id'] && b['sha256'] == a['sha256']))) {
            throw const FormatException('来源已变化，请重新载入原件并核对方案。');
          }
        }
        response['value'] = switch (m['method']) {
          'get' => await p.api.getJson(path),
          'post' => await p.api.postJson(path, body!),
          'bytes' => base64Encode(await p.api.getBytes(path)),
          _ => throw const FormatException('无效的请求类型。')
        };
      }
    } on ExportCancelled {
      response['cancelled'] = true;
    } catch (e) {
      response['error'] = e.toString();
      if (e is ApiError) response['status'] = e.status;
    } finally {
      p.requests--;
      if (identical(_open[p.key], p)) {
        p.send(response);
        notifyListeners();
      }
    }
  }

  Future<bool> shutdown(BuildContext context) async {
    if (!active) return true;
    _closing = true;
    try {
      final confirmed = await showDialog<bool>(
          context: context,
          barrierDismissible: false,
          builder: (c) => ListenableBuilder(
              listenable: this,
              builder: (_, __) => AlertDialog(
                      title: const Text('退出科研工作台？'),
                      content: SizedBox(
                          width: 480,
                          child: SingleChildScrollView(
                              child: Column(
                                  mainAxisSize: MainAxisSize.min,
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                for (final title in titles.values)
                                  ListTile(dense: true, title: Text(title)),
                                Text(busy
                                    ? '请等待运行中的任务完成。'
                                    : '将保留各窗口的草稿。尚未应用的子对话框需先返回。'),
                              ]))),
                      actions: [
                        TextButton(
                            onPressed: () => Navigator.pop(c, false),
                            child: const Text('继续工作')),
                        FilledButton(
                            onPressed:
                                busy ? null : () => Navigator.pop(c, true),
                            child: const Text('保留草稿并退出'))
                      ])));
      if (confirmed != true || busy) return false;
      final peers = _open.values.toList();
      final results = await Future.wait(peers.map((p) {
        final ack = p.frozen = Completer<bool>();
        p.send({'type': 'freeze'});
        return ack.future
            .timeout(const Duration(seconds: 15), onTimeout: () => false);
      }));
      if (results.contains(false) || busy) {
        for (final p in peers) {
          p.send({'type': 'resume'});
        }
        notify('还有窗口在编辑子项、运行任务或草稿未保存，请先处理再退出。');
        return false;
      }
      for (final p in peers) {
        p.done = true;
        p.process?.stdin.add(toolFrame({'type': 'quit'}));
      }
      return true;
    } finally {
      _closing = false;
    }
  }
}
