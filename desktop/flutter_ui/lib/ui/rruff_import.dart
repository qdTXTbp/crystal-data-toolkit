import 'dart:async';

import 'package:flutter/material.dart';

import '../api.dart';
import 'mcp_link.dart' show McpLocalOnly;
import 'rruff_progress.dart';

/// null = abandoned before installation, [] = progress dismissed, non-empty
/// = fresh list including the installed and indexed package.
Future<List?> importRruffZip(BuildContext context, Api api,
        {required String pack, required bool english}) =>
    McpLocalOnly.push<List>(
      Navigator.of(context, rootNavigator: true),
      DialogRoute<List>(
        context: context,
        barrierDismissible: false,
        builder: (_) => _ImportZip(api: api, pack: pack, english: english),
      ),
    );

enum _Phase {
  catalog,
  picker,
  mismatch,
  review,
  starting,
  watching,
  reconnect,
  failed
}

class _ImportZip extends StatefulWidget {
  const _ImportZip(
      {required this.api, required this.pack, required this.english});
  final Api api;
  final String pack;
  final bool english;

  @override
  State<_ImportZip> createState() => _ImportZipState();
}

class _ImportZipState extends State<_ImportZip> {
  _Phase phase = _Phase.catalog;
  String filename = '', path = '', issue = '';
  Timer? timer;
  Map? task;
  bool closing = false;

  bool get active => mounted && !closing;
  String get pack => widget.pack;
  String tr(String zh, String en) => widget.english ? en : zh;
  bool get submitted =>
      phase == _Phase.starting ||
      phase == _Phase.watching ||
      phase == _Phase.reconnect;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (active) _catalog();
    });
  }

  @override
  void dispose() {
    timer?.cancel();
    super.dispose();
  }

  void _close([List? result]) {
    if (!active) return;
    closing = true;
    timer?.cancel();
    Navigator.pop(context, result);
  }

  void _fail(String zh, String en, {_Phase state = _Phase.failed}) {
    if (!active) return;
    setState(() {
      phase = state;
      issue = tr(zh, en);
    });
  }

  Map? _match(dynamic entries) {
    if (entries is! List) return null;
    final rows = entries.whereType<Map>().where((e) => e['key'] == pack);
    return rows.length == 1 ? rows.single : null;
  }

  Future<void> _catalog() async {
    try {
      final data =
          await widget.api.postJson(rruffSetupPath, {'action': 'catalog'});
      if (!active) return;
      if (data['task']?['state'] == 'running') {
        _fail('已有安装任务，请完成后重试。',
            'Another installation is in progress. Try again later.');
        return;
      }
      final item = _match(data['items']);
      final file = item?['filename'];
      // Data packages have different IDs and original names, e.g.
      // powder_DIF and DIF.zip. Never fabricate a name from the ID.
      if (item == null ||
          item['network'] != true ||
          file is! String ||
          !RegExp(r'^[A-Za-z0-9_-]+\.zip$', caseSensitive: false)
              .hasMatch(file)) {
        _fail('请从数据包清单选择有效的 RRUFF 标识。',
            'Choose a valid RRUFF key from the package list.');
        return;
      }
      if (item['state'] != 'missing') {
        if (item['repairable'] == true) {
          _fail('本机已有 ZIP，不能覆盖。点击「下载数据包」可离线补建索引。',
              'ZIP already present. Use Download package to build its index offline.');
        } else {
          _fail('本机已有 ZIP 或索引，不能覆盖。请核对数据包清单。',
              'ZIP or index already present. Check the package list. No files were replaced.');
        }
        return;
      }
      filename = file;
      await _pick();
    } catch (_) {
      _fail('无法核对数据包清单，请重试。', 'Could not check the package list. Try again.');
    }
  }

  Future<void> _pick() async {
    setState(() => phase = _Phase.picker);
    try {
      final result = await widget.api.getJson('/api/pick?kind=rruff');
      if (!active) return;
      final files = result['paths'] as List;
      if (files.isEmpty) return _close();
      final file = files.length == 1 ? files.first : null;
      final segments =
          file is String ? file.replaceAll('\\', '/').split('/') : <String>[];
      if (file is! String ||
          segments.length < 2 ||
          !RegExp(r'^[a-zA-Z]:$').hasMatch(segments.first) ||
          segments.skip(1).any((part) =>
              part.isEmpty ||
              part.endsWith('.') ||
              part.endsWith(' ') ||
              part.contains(':')) ||
          segments.last.toLowerCase() != filename.toLowerCase()) {
        _fail('请选择一个保留官方原名的本机文件 · $filename',
            'Select one local file with its original name · $filename',
            state: _Phase.mismatch);
        return;
      }
      setState(() {
        path = file;
        phase = _Phase.review;
      });
    } catch (_) {
      _fail('文件选择失败，请重新选择。', 'File selection failed. Select again.',
          state: _Phase.mismatch);
    }
  }

  Future<void> _install() async {
    if (phase != _Phase.review) return;
    setState(() => phase = _Phase.starting);
    try {
      final next = await widget.api.postJson(rruffSetupPath, {
        'action': 'install',
        'keys': [pack],
        'confirm': true,
        'online': false,
        'local': {pack: path},
      });
      if (active) await _observe(next as Map);
    } catch (_) {
      _fail('未确认导入，请核对原名 ZIP 和本机清单。不会自动重试。',
          'Import unconfirmed. Check the original ZIP and the package list. No automatic retry.');
    }
  }

  void _schedule() {
    timer?.cancel();
    timer = Timer(const Duration(milliseconds: 450), _poll);
  }

  Future<void> _poll() async {
    if (!active) return;
    setState(() => phase = _Phase.watching);
    try {
      final status = await readRruffTask(widget.api);
      if (!active) return;
      if (status == null) {
        _schedule();
      } else {
        await _observe(status);
      }
    } catch (_) {
      _fail('进度暂不可用。重新连接只查询状态，不会重复安装。',
          'Progress unavailable. Reconnecting checks status without reinstalling.',
          state: _Phase.reconnect);
    }
  }

  Future<void> _observe(Map status) async {
    // Setup status is shared. Only this one package may satisfy our request.
    final done = status['done'];
    final failed = status['failed'];
    final remaining = status['remaining'];
    final keys = [
      if (done is List) ...done,
      if (remaining is List) ...remaining,
      if (failed is List)
        for (final f in failed) f is Map ? f['key'] : null,
    ];
    if (done is! List ||
        failed is! List ||
        remaining is! List ||
        keys.isEmpty ||
        keys.any((key) => key != pack) ||
        (status['state'] != 'running' && keys.length != 1) ||
        (status['key'] != null && status['key'] != pack) ||
        status['action'] == 'repair_index' ||
        status['stage'] == 'download') {
      _fail('无法核对当前安装任务，请刷新数据包清单。',
          'The installation could not be matched. Refresh the package list.');
      return;
    }
    if (status['state'] == 'running') {
      setState(() {
        task = status;
        phase = _Phase.watching;
      });
      _schedule();
      return;
    }
    if (status['state'] == 'cancelled') {
      _fail('导入已取消，请核对数据包清单。', 'Import cancelled. Check the package list.');
      return;
    }
    if (status['state'] != 'finished' ||
        done.length != 1 ||
        failed.isNotEmpty) {
      _fail('导入失败。请检查 ZIP 内容、可用空间和已有文件。未联网下载。',
          'Import failed. Check the ZIP, disk space and existing files. No download was attempted.');
      return;
    }
    final list = await widget.api.getJson('/api/rruff/packs?op=list');
    if (!active) return;
    final row = _match(list['packages']);
    if (list['op'] != 'list' ||
        row?['downloaded'] != true ||
        row?['indexed'] != true) {
      _fail('未确认本机 ZIP 和索引，请刷新数据包清单。',
          'Local ZIP and index unconfirmed. Refresh the package list.');
      return;
    }
    _close(list['packages'] as List);
  }

  @override
  Widget build(BuildContext context) => PopScope<List>(
      canPop: !submitted,
      onPopInvokedWithResult: (popped, result) {
        if (popped) {
          closing = true;
          timer?.cancel();
        }
      },
      child: AlertDialog(
        scrollable: true,
        title: Text(tr('离线导入 RRUFF 数据包', 'Import RRUFF package offline')),
        content: SizedBox(
            width: 430,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(pack, style: Theme.of(context).textTheme.titleSmall),
                const SizedBox(height: 8),
                if (phase == _Phase.review) ...[
                  SelectableText(path),
                  const SizedBox(height: 8),
                  Text(tr('仅复制、校验此 ZIP 并建立索引。保留原件，不联网下载，不覆盖已有数据。',
                      'Copy, verify and index this ZIP only. The original is kept. No downloads or replacement of existing files.')),
                ] else if (phase == _Phase.watching && task != null)
                  RruffProgress(task: task!, english: widget.english)
                else if (phase == _Phase.failed ||
                    phase == _Phase.mismatch ||
                    phase == _Phase.reconnect)
                  Text(issue)
                else ...[
                  Text(phase == _Phase.picker
                      ? tr('请选择 · $filename', 'Select · $filename')
                      : phase == _Phase.catalog
                          ? tr('核对本机清单…', 'Checking local packages…')
                          : tr('准备导入…', 'Preparing import…')),
                  const SizedBox(height: 8),
                  const LinearProgressIndicator(),
                ],
                if (submitted)
                  Text(tr('关闭进度不会中断安装。可在数据包清单核对结果。',
                      'Closing progress leaves installation running. Check the package list for results.')),
              ],
            )),
        actions: [
          TextButton(
              onPressed: () => _close(submitted ? const [] : null),
              child: Text(submitted
                  ? tr('关闭进度', 'Close progress')
                  : phase == _Phase.failed
                      ? tr('关闭', 'Close')
                      : tr('取消', 'Cancel'))),
          if (phase == _Phase.review)
            FilledButton(
                onPressed: _install, child: Text(tr('确认导入', 'Confirm import'))),
          if (phase == _Phase.mismatch)
            FilledButton(
                onPressed: _pick, child: Text(tr('重新选择', 'Select again'))),
          if (phase == _Phase.reconnect)
            FilledButton(
                onPressed: _poll, child: Text(tr('重新连接', 'Reconnect'))),
        ],
      ));
}
