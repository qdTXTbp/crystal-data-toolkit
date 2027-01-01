import 'dart:async';
import 'dart:convert';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../api.dart';
import '../theme.dart';
import 'crystal_measure.dart';
import 'crystal_notes.dart';
import 'drag_guard.dart';
import 'mcp_link.dart';
import 'mol3d.dart';
import 'rruff_catalog.dart';
import 'rruff_public.dart';
import 'rruff_site.dart';
import 'studio_intake.dart' show compatibleInputs;
import 'tool_session.dart' show measureSnapshot;

part 'rruff_browser.dart';
part 'rruff_handoff.dart';
part 'rruff_records.dart';
part 'rruff_preview.dart';
part 'rruff_layout.dart';

typedef _Data = Map<String, dynamic>;
typedef _Tr = String Function(String, String);

const _bridge = MethodChannel('crystal/rruff');
const _packs = 'packs';

Future<void> showRruffDesk(BuildContext context, Api api,
    {required bool english,
    void Function(String path, String sha256)? onImport,
    String? initialKey,
    String query = '',
    String dataset = 'samples'}) async {
  await McpLocalOnly.push<void>(
      Navigator.of(context, rootNavigator: true),
      DialogRoute<void>(
          context: context,
          barrierDismissible: false,
          builder: (_) => RruffDesk(
              api: api,
              english: english,
              query: query,
              dataset: dataset,
              initialKey: initialKey,
              onImport: onImport)));
}

class RruffDesk extends StatefulWidget {
  const RruffDesk(
      {super.key,
      required this.api,
      this.onImport,
      this.initialKey,
      this.english = false,
      this.query = '',
      this.dataset = 'samples'});
  final Api api;
  final void Function(String path, String sha256)? onImport;
  final String? initialKey;
  final bool english;
  final String query, dataset;
  @override
  State<RruffDesk> createState() => _Desk();
}

String _size(num bytes) {
  if (bytes < 0) return '—';
  if (bytes >= 1024 * 1024)
    return '${(bytes / 1048576).toStringAsFixed(1)} MiB';
  if (bytes >= 1024) return '${(bytes / 1024).toStringAsFixed(1)} KiB';
  return '$bytes B';
}

enum _Mode { start, results, site, local, preview, basket }

class _Desk extends State<RruffDesk> with WidgetsBindingObserver {
  late final Api _api;
  late final TextEditingController query =
      TextEditingController(text: widget.query);
  final filter = TextEditingController();
  final FocusNode focus = FocusNode();
  final FocusNode deskFocus = FocusNode();
  late String dataset = widget.dataset;
  String t(String zh, String en) => widget.english ? en : zh;
  String group(String id) => switch (id) {
        'samples' => t('样品与光谱', 'Samples'),
        'amcsd' => t('晶体结构', 'AMCSD'),
        'ima' => t('矿物名录', 'IMA list'),
        'cells' => t('晶胞参数', 'Unit cells'),
        'references' => t('参考文献', 'Articles'),
        'packs' => t('整包下载', 'Archives'),
        _ => 'RRUFF',
      };
  _Mode mode = _Mode.start, previous = _Mode.start;
  _Mode basketOrigin = _Mode.start;
  String? selected;
  _Data? session, preview;
  _SpectrumPin? comparison;
  final queue = <_Data>[];
  final parents = <_Data>[];
  List<_Data> local = [], results = [];
  bool more = false, pending = false, writing = false, confirming = false;
  bool expired = false;
  int epoch = 0;
  String note = '', error = '', localQuery = '';
  final Set<String> _owned = {};
  final _surface = GlobalKey();
  String view = '', url = '', browserNote = '';
  final _handoff = _SiteHandoff();
  Rect? bounds;
  bool loaded = false,
      back = false,
      covered = false,
      resumable = false,
      dead = false;
  int serial = 0, received = 0, total = -1;
  String? incoming;
  String incomingName = '', expectedFile = '';
  String? expectedId;
  int? navigation;
  bool loadingSite = false, checkingFile = false;
  static int _views = 0;
  Timer? _deadline, _cooldown;
  int pageRevision = 0;
  bool filled = false, manualForm = false;
  String? formTerm;
  bool get native =>
      mode == _Mode.site && !covered && !dead && !_limited && view.isNotEmpty;
  bool get hasOnlineResults => results.isNotEmpty || _handoff.page != null;
  bool get inCatalogue => _handoff.page != null && (mode == _Mode.results ||
      mode == _Mode.preview && previous == _Mode.results);
  bool get receiving => native || inCatalogue && _handoff.request != null &&
      !covered && !dead && !_limited && view.isNotEmpty;
  bool get locked => writing || confirming || incoming != null;
  bool current(int ticket) => mounted && ticket == epoch;

  @override
  void initState() {
    super.initState();
    _api = widget.api;
    WidgetsBinding.instance.addObserver(this);
    _bridge.setMethodCallHandler(_event);
    final initial = widget.initialKey;
    if (initial != null && initial.isNotEmpty) {
      mode = _Mode.local;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && epoch == 0) _openInitial(initial);
      });
    }
  }

  Future<void> _openInitial(String key) async {
    final ticket = epoch + 1;
    await _local();
    if (current(ticket) && mode == _Mode.local && !locked)
      await _reopen({'key': key});
  }

  @override
  void didChangeMetrics() {
    _syncBounds();
  }

  Future<_Data> _call(String op, [_Data values = const {}]) async {
    final value = await _api.postJson(
        '/api/desktop/references', {'action': 'rruff', 'op': op, ...values});
    if (value is! _Data)
      throw ApiError(t('无法读取 RRUFF 数据。', 'Invalid RRUFF response.'));
    return value;
  }

  Future<void> _release(String? id) async {
    if (id == null) return;
    _owned.remove(id);
    try {
      await _call('discard', {'handle': id});
    } catch (_) {}
  }

  void _forget(String? id) {
    if (id != null && !queue.any((row) => row['handle'] == id))
      unawaited(_release(id));
  }

  @override
  void dispose() {
    ++epoch;
    _handoff.reset();
    WidgetsBinding.instance.removeObserver(this);
    _deadline?.cancel();
    _cooldown?.cancel();
    _bridge.setMethodCallHandler(null);
    if (view.isNotEmpty) unawaited(_send('close'));
    for (final id in _owned.toList()) {
      unawaited(_release(id));
    }
    query.dispose();
    filter.dispose();
    focus.dispose();
    deskFocus.dispose();
    super.dispose();
  }

  void update(VoidCallback fn) {
    if (mounted) setState(fn);
  }

  void _fail(Object issue) {
    _endSelection();
    update(() {
      pending = false;
      writing = false;
      if (issue is ExportCancelled) {
        note = t('已取消保存。', 'Save cancelled.');
        error = '';
      } else {
        error = issue
            .toString()
            .replaceFirst(RegExp(r'^HTTP [0-9]+: (?:[A-Za-z]+Error: )?'), '');
        expired = error.contains('预览已过期') || error.contains('本次检索的记录');
        if (expired) {
          error = t('预览已过期或参考库已切换。请重新选择原件或检索。',
              'Preview expired or the library changed. Reopen the file or search again.');
        }
        final delay = RegExp(r'限流，请在 (\d+) 秒').firstMatch(error);
        if (delay != null || issue is ApiError && issue.status == 429) {
          final seconds = int.tryParse(delay?[1] ?? '') ?? 60;
          _pauseRequests(seconds);
          error = t('官网限流，请在 $seconds 秒后重试。可随时查看已下载资料。',
              'Rate limited. Retry in $seconds s or view your downloads.');
        }
        note = '';
      }
    });
  }

  void _recover() {
    if (locked || pending) return;
    final saved = preview?['existing'];
    if (saved is _Data && previous == _Mode.local) {
      _reopen(saved);
    } else if (mode == _Mode.local || session == null) {
      _local();
    } else {
      query.text = session!['query'] ?? session!['term'];
      dataset = session!['dataset'];
      _search(advanced: session!['advanced'] == true);
    }
  }

  void _show(_Mode next, {bool keepPreview = false}) {
    if (next == _Mode.basket && mode != _Mode.basket) {
      final origin = mode == _Mode.preview ? previous : mode;
      if (origin != _Mode.basket) basketOrigin = origin;
    }
    if (!keepPreview && preview != null) {
      _forget(preview!['handle']);
      preview = null;
    }
    if (next != _Mode.preview) {
      selected = null;
      for (final row in parents) {
        _forget(row['handle']);
      }
      parents.clear();
    }
    if (mode == _Mode.site && next != _Mode.site) {
      _handoff.stop();
      _handoff.resume=null;
      if(view.isNotEmpty) unawaited(_send('hide'));
    }
    if (mode == _Mode.preview && preview == null) _deadline?.cancel();
    update(() {
      mode = next;
      note = '';
      error = '';
      pending = false;
      bounds = null;
    });
    if (next == _Mode.site) _syncBounds();
    if (next != _Mode.start && mounted) deskFocus.requestFocus();
  }

  DateTime? _retryUntil;
  bool get _limited => _cooldown?.isActive == true;

  void _pauseRequests(int seconds) {
    final until =
        DateTime.now().add(Duration(seconds: seconds.clamp(1, 31536000)));
    if (_limited && _retryUntil!.isAfter(until)) return;
    _cooldown?.cancel();
    _retryUntil = until;
    if (view.isNotEmpty) {
      unawaited(_send('hide'));
      bounds = null;
    }
    _cooldown = Timer(until.difference(DateTime.now()), () {
      update(() {
        if (mode == _Mode.site)
          browserNote = t('可刷新重试。', 'You can now reload.');
      });
      _syncBounds();
    });
  }

  Future<void> _dismiss({_Data? toImport}) async {
    if (writing || confirming) return;
    final staged = {...queue, ...parents, if (preview != null) preview!}
        .where((v) => v['existing'] == null)
        .toList();
    if (staged.isNotEmpty || incoming != null) {
      final leave = await _popup<bool>((c) => AlertDialog(
              key: const Key('rruff-unsaved'),
              scrollable: true,
              title: Text(t('关闭参考资料？', 'Close references?')),
              content: Text(t(
                  '关闭将停止传输并清除临时预览和待保存列表。已保存的原件会保留。'
                      '${staged.any((v) => v["retry"] != null) ? "有原件尚未入库，可先重试入库。" : ""}',
                  'Closing stops transfers and clears previews and pending files. Saved originals stay on disk.'
                      '${staged.any((v) => v["retry"] != null) ? " Some files still need indexing." : ""}')),
              actions: [
                TextButton(
                    key: const Key('rruff-keep'),
                    onPressed: () => Navigator.pop(c, false),
                    child: Text(t('继续查看', 'Keep open'))),
                TextButton(
                    key: const Key('rruff-discard'),
                    onPressed: () => Navigator.pop(c, true),
                    child: Text(t('清除并关闭', 'Discard and close')))
              ]));
      if (leave != true || !mounted) return;
    }
    if (!mounted) return;
    final route = ModalRoute.of(context);
    if (route == null || !route.isCurrent) return;
    final callback = widget.onImport;
    ++epoch;
    Navigator.pop(context);
    if (toImport != null && callback != null) {
      await route.completed;
      callback(toImport['path'], toImport['sha256']);
    }
  }

  void _backOrClose() {
    if (writing || confirming) return;
    if (pending || incoming != null) {
      _cancel();
    } else if (mode == _Mode.preview || mode == _Mode.basket) {
      _return();
    } else if (mode == _Mode.site && _handoff.page==null && _handoff.list!=null) {
      _returnToRecords();
    } else if (mode == _Mode.site && hasOnlineResults) {
      _show(_Mode.results);
    } else if (mode == _Mode.results && _handoff.list != null) {
      _returnToRecords();
    } else {
      _dismiss();
    }
  }

  Future<void> _search({bool advanced = false}) async {
    if (locked || pending) return;
    if (_cooldown?.isActive == true) {
      _fail(t('官网正在限流，稍后再试。', 'Rate limit in effect. Please wait.'));
      return;
    }
    final typed = query.text.trim();
    final canonical = dataset=='samples' ? rruffCatalogSampleId(typed) : '';
    final q = canonical.isEmpty ? typed : canonical;
    if (dataset != 'packs' && q.isEmpty && !advanced) {
      _fail(t(
          '请输入矿物名、编号，或打开高级检索。', 'Enter a name or ID, or use advanced search.'));
      focus.requestFocus();
      return;
    }
    final ticket = ++epoch;
    final request = <String, dynamic>{
      'query': q,
      'dataset': dataset,
      'advanced': advanced
    };
    update(() {
      pending = true;
      error = '';
      note = '';
    });
    try {
      var plan = await _call('plan', request);
      if (!current(ticket)) return;
      if (plan['ambiguous'] == true) {
        final selected = await _popup<String>((c) => SimpleDialog(
                title: Text(t('选择矿物名称', 'Choose a mineral')),
                children: [
                  for (final a in plan['aliases'])
                    SimpleDialogOption(
                        onPressed: () => Navigator.pop(c, a), child: Text(a))
                ]));
        if (selected == null || !current(ticket)) return;
        request['alias'] = selected;
        plan = await _call('plan', request);
        if (!current(ticket)) return;
      }
      final translated = plan['term'] as String;
      final accepted = await _popup<bool>((c) => AlertDialog(
              key: const Key('rruff-consent'),
              scrollable: true,
              title: Text(t('核对联网检索', 'Review online search')),
              content: SizedBox(
                  width: 440,
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('www.rruff.net  ·  ${group(plan["dataset"])}',
                            style: Theme.of(c).textTheme.titleMedium),
                        if (q.isNotEmpty) ...[
                          const SizedBox(height: 10),
                          SelectableText(
                              q == translated ? q : '$q  →  $translated')
                        ],
                        const SizedBox(height: 12),
                        Text(t('仅发送上方检索条件。官网要求验证时将在工具内打开，登录和验证信息保留在官网会话中。',
                            'Only the terms above are sent. Verification stays in the website session.')),
                      ])),
              actions: [
                TextButton(
                    onPressed: () => Navigator.pop(c, false),
                    child: Text(t('取消', 'Cancel'))),
                FilledButton(
                    key: const Key('rruff-confirm'),
                    onPressed: () => Navigator.pop(c, true),
                    child: Text(t('开始检索', 'Search')))
              ]));
      if (accepted != true || !current(ticket)) return;
      update(() {
        pending = true;
        note = t('正在连接 RRUFF…', 'Contacting RRUFF…');
      });
      final result = await _call(
          'search', {...request, 'term': translated, 'confirm': true});
      if (!current(ticket)) {
        await _release(result['session']);
        return;
      }
      await _closeSite();
      if (!current(ticket)) {
        await _release(result['session']);
        return;
      }
      _forget(session?['session']);
      _owned.add(result['session']);
      session = result;
      dataset = result['dataset'];
      filter.clear();
      results = _uniqueFiles([], result['items']);
      _show(_Mode.results);
      if (result['access'] != 'direct' && result['access'] != 'empty') {
        await _openSite(result['url'], access: result['access']);
      }
    } catch (e) {
      if (current(ticket)) _fail(e);
    } finally {
      if (current(ticket))
        update(() {
          pending = false;
        });
    }
  }

  List<_Data> _uniqueFiles(List<_Data> current, List values) {
    final ids = current.map((row) => row['id']).toSet();
    return [
      ...current,
      for (final row in values.whereType<_Data>())
        if (ids.add(row['id'])) row
    ];
  }

  Future<T?> _popup<T>(WidgetBuilder builder) async {
    confirming = true;
    covered = true;
    if (view.isNotEmpty) await _send('hide');
    try {
      if (!mounted) return null;
      return await showDialog<T>(
          context: context, barrierDismissible: false, builder: builder);
    } finally {
      confirming = false;
      covered = false;
      bounds = null;
      if (mounted) {
        update(() {});
        _syncBounds();
      }
    }
  }

  Future<void> _downloadLink(_Data entry) async {
    if (locked || pending || _limited) return;
    final ticket = ++epoch;
    update(() {
      pending = true;
      error = '';
      note = t('正在获取所选原件…', 'Getting selected file…');
    });
    try {
      final row = await _call('fetch',
          {'session': session!['session'], 'id': entry['id'], 'confirm': true});
      if (!current(ticket)) {
        await _release(row['handle']);
        return;
      }
      if (row['access'] == 'browser') {
        await _openSite(row['page'] ?? session!['url'],
            access: row['reason'], expected: entry['name'], id: entry['id']);
      } else {
        if (row['name'] != entry['name'] ||
            row['dataset'] != session!['dataset']) {
          await _release(row['handle']);
          if (!current(ticket)) return;
          throw ApiError(t('返回的记录与所选附件不符。',
              'The received file does not match the selection.'));
        }
        _preview(row, from: _Mode.results, selection: entry['id']);
      }
    } catch (e) {
      if (current(ticket)) _fail(e);
    } finally {
      if (current(ticket))
        update(() {
          pending = false;
        });
    }
  }

  Future<void> _nextPage() async {
    if (locked || pending || _limited || session?['next'] == null) return;
    final s = session!, ticket = ++epoch;
    update(() {
      pending = true;
      error = '';
    });
    try {
      final row = await _call(
          'page', {'session': s['session'], 'id': s['next'], 'confirm': true});
      if (!current(ticket)) return;
      if (row['access'] != 'direct' && row['access'] != 'empty') {
        await _openSite(row['url'] ?? s['url'], access: row['access']);
        return;
      }
      update(() {
        session = row;
        final before = results.length;
        results = _uniqueFiles(results, row['items']);
        note = before == results.length
            ? t('本页没有新增附件。', 'No additional files on this page.')
            : '';
      });
    } catch (e) {
      if (current(ticket)) _fail(e);
    } finally {
      if (current(ticket))
        update(() {
          pending = false;
        });
    }
  }

  void _preview(_Data data,
      {_Mode? from, String? selection, bool child = false}) {
    _owned.add(data['handle']);
    if (mode != _Mode.preview || from != null) previous = from ?? mode;
    if (child && preview != null) {
      parents.add(preview!);
    } else {
      selected = selection;
      if (preview != null && !identical(preview, data))
        _forget(preview!['handle']);
      for (final parent in parents) {
        _forget(parent['handle']);
      }
      parents.clear();
    }
    _show(_Mode.preview, keepPreview: true);
    update(() {
      preview = data;
    });
  }

  Future<void> _local({bool append = false}) async {
    if (locked) return;
    final ticket = ++epoch;
    if (!append) {
      localQuery = query.text.trim();
      local = [];
      more = false;
      _show(_Mode.local);
    }
    update(() {
      pending = true;
      error = '';
    });
    try {
      final list = await _call(
          'list', {'query': localQuery, 'offset': local.length, 'limit': 24});
      if (current(ticket))
        update(() {
          final keys = local.map((v) => v['key']).toSet();
          local = [
            ...local,
            for (final item in (list['items'] as List).cast<_Data>())
              if (keys.add(item['key'])) item
          ];
          more = list['more'] == true;
        });
    } catch (e) {
      if (current(ticket)) _fail(e);
    } finally {
      if (current(ticket))
        update(() {
          pending = false;
        });
    }
  }

  Future<void> _reopen(_Data item, {String op = 'open'}) async {
    if (locked || pending) return;
    final ticket = ++epoch;
    if (op == 'remove') {
      final yes = await _popup<bool>((c) => AlertDialog(
              title: Text(t('移除这条索引？', 'Remove this entry?')),
              content:
                  Text(t('原件会保留在已选位置。', 'The original will stay on disk.')),
              actions: [
                TextButton(
                    onPressed: () => Navigator.pop(c),
                    child: Text(t('取消', 'Cancel'))),
                FilledButton(
                    onPressed: () => Navigator.pop(c, true),
                    child: Text(t('移除索引', 'Remove')))
              ]));
      if (!current(ticket) || yes != true) return;
    }
    update(() {
      pending = true;
      error = '';
    });
    try {
      final row =
          await _call(op, {'key': item['key'], 'sha256': item['sha256']});
      if (!current(ticket)) {
        await _release(row['handle']);
        return;
      }
      if (op == 'open') {
        if (row['key'] != null &&
            (row['key'] != item['key'] ||
                item['sha256'] != null && row['sha256'] != item['sha256'])) {
          await _release(row['handle']);
          if (!current(ticket)) return;
          throw ApiError(
              t('原件已改变，请刷新列表。', 'Original changed. Refresh your downloads.'));
        }
        _preview(row, from: _Mode.local, selection: item['key']);
      } else if (row['cancelled'] != true) await _local();
    } catch (e) {
      if (current(ticket)) _fail(e);
    } finally {
      if (current(ticket))
        update(() {
          pending = false;
        });
    }
  }

  _Data _reference(_Data item) => {
        for (final k in ['handle', 'name', 'sha256']) k: item[k]
      };
  void _receipt(_Data row, _Data saved) {
    if (saved['registered'] == true) {
      final item = saved['item'];
      if (item is! _Data ||
          saved['handle'] != row['handle'] ||
          item['sha256'] != row['sha256'] ||
          item['path'] != saved['path'] ||
          item['name'] != row['name'] ||
          item['dataset'] != row['dataset'] ||
          (saved['sha256'] != null && saved['sha256'] != row['sha256'])) {
        throw ApiError(
            t('保存回执与预览不符，请核对原件。', 'Save receipt does not match the preview.'));
      }
      row['existing'] = saved['item'];
      row.remove('retry');
      row.remove('error');
      if (row['details']['kind'] == 'pdf')
        row['details']['previewPath'] = saved['path'];
      queue.removeWhere((r) => r['handle'] == row['handle']);
      if (!identical(row, preview) && !parents.contains(row))
        _forget(row['handle']);
    } else if (saved['registered'] == false) {
      row['retry'] = saved['path'];
      if (!queue.contains(row) && queue.length < 32) queue.add(row);
    }
  }

  Future<void> _save({_Data? item, bool many = false}) async {
    if (locked || pending) return;
    update(() {
      error = '';
      note = '';
      writing = true;
    });
    try {
      if (many) {
        final group = List<_Data>.from(queue);
        final done =
            await _call('saveMany', {'items': group.map(_reference).toList()});
        if (!mounted) return;
        for (final receipt in done['items']) {
          final row = group.firstWhere((r) => r['handle'] == receipt['handle']);
          _receipt(row, receipt);
          if (receipt['error'] != null) row['error'] = receipt['error'];
        }
        update(() {
          note = t('已入库 ${group.length - queue.length} 份，剩余 ${queue.length} 份。',
              '${group.length - queue.length} saved, ${queue.length} pending.');
        });
      } else {
        final row = item ?? preview!;
        final result = await _call(
            row.containsKey('retry') ? 'retry' : 'save', _reference(row));
        if (!mounted) return;
        _receipt(row, result);
        update(() {
          note = result['registered'] == true
              ? t('已加入参考库，可离线打开。', 'Added to your offline library.')
              : t('原件已保存，请重试入库。', 'Saved. Retry indexing.');
        });
      }
    } catch (e) {
      _fail(e);
    } finally {
      update(() {
        writing = false;
      });
    }
  }

  Future<void> _cancel() async {
    if (writing || confirming) return;
    final ticket = ++epoch;
    if(mode==_Mode.site) ++pageRevision;
    if (loadingSite) navigation = -1;
    final handle = incoming;
    _deadline?.cancel();
    final hasRequest = _handoff.request!=null;
    _handoff.resume=null;
    _endSelection();
    _handoff.stop();
    if (view.isNotEmpty && (mode == _Mode.site || hasRequest))
      await _send(handle == null ? 'stop' : 'cancel', {'serial': serial});
    if (handle != null) await _release(handle);
    if (!current(ticket)) return;
    update(() {
      incoming = null;
      checkingFile = false;
      pending = false;
      resumable = false;
      loadingSite = false;
      error = '';
      note = t('已取消，未保存新文件。', 'Cancelled. No new file saved.');
    });
  }

  @override
  Widget build(BuildContext context) => _layout(context);
}
