import 'dart:async';
import 'dart:convert';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../api.dart';
import 'mcp_link.dart';
import 'reference_reader.dart';
import 'reference_swipe.dart';
import 'rruff_dialog.dart';
import 'workbench.dart' show chartMessage;

part 'reference_cards.dart';
part 'reference_access.dart';
part 'reference_context.dart';
part 'reference_detail.dart';
part 'reference_search.dart';

typedef _Row = Map<String, dynamic>;

class ReferenceExit {
  final String? file, command, term, sha256;
  const ReferenceExit.open(String this.command, {this.term})
      : file = null,
        sha256 = null;
  const ReferenceExit.takeFile(String this.file, String this.sha256)
      : command = null,
        term = null;
}

Future<ReferenceExit?> showReferenceDesk(BuildContext context, Api api,
        {required bool english, ReferenceView? view}) =>
    showDialog<ReferenceExit>(
        context: context,
        builder: (_) => ReferenceDesk(api: api, english: english, view: view));

class ReferenceDesk extends StatefulWidget {
  const ReferenceDesk({super.key, required this.api, required this.english, this.view});
  final ReferenceView? view;
  final Api api;
  final bool english;
  @override
  State<ReferenceDesk> createState() => _ReferenceDeskState();
}

class _Page {
  final rows = <_Row>[];
  String query = '', group = '', scope;
  Map<String, num> filters = {};
  final controller = ScrollController();
  String? problem;
  int? next;
  int generation = 0;
  bool loading = false, started = false;
  _Page(this.scope);
}

// A fresh object represents each authorized request. Replacing it invalidates
// late completions for this source without cancelling the other providers.
enum _SearchPhase { waiting, complete, failed, stopped }

class _ProviderSearch {
  _SearchPhase phase = _SearchPhase.waiting;
  String? error, checkedAt, host;
  bool cached = false, stale = false;
  _ProviderSearch();
  _ProviderSearch.refresh(_ProviderSearch previous)
      : checkedAt = previous.checkedAt,
        host = previous.host,
        cached = previous.cached,
        stale = previous.stale;
  bool get waiting => phase == _SearchPhase.waiting;
}

class _ReferenceDeskState extends State<ReferenceDesk> {
  final _tabs = {
    'discover': _Page('discover'),
    'learn': _Page('learn'),
    'local': _Page('mineral'),
    'sources': _Page('sources'),
    'saved': _Page('saved'),
  };
  final _messenger = GlobalKey<ScaffoldMessengerState>();
  final _query = TextEditingController();
  final _catalogScroll = ScrollController();
  final _focus = FocusNode();
  final _sources = <String, _Row>{};
  final _pending = <String>{};
  final _selected = <String>{};
  final _lookups = <String, _ProviderSearch>{};
  final _history = <_Row>[];
  Future<void> _gateTail=Future<void>.value();
  String tab = 'discover';
  int _minerals = 0, _topics = 0, _searchEpoch = 0;
  bool _retrieving = false, _confirming = false;
  bool get _records => _lookups.isNotEmpty;
  bool get _submitting => _lookups.values.any((s) => s.waiting);
  String? _error;
  Timer? _debounce;
  _Page get current => _tabs[tab]!;
  bool get online => tab == 'sources';
  String t(String zh, String en) => widget.english ? en : zh;

  Future<void> _rruff({String? term, String dataset = 'samples', String? initialKey}) async {
      await showRruffDesk(context, widget.api, english: widget.english,
          query: term ?? current.query, dataset: dataset, initialKey: initialKey,
          onImport: (path, digest) {
            if (mounted) _exit(ReferenceExit.takeFile(path, digest));
          });
      if (mounted && _tabs['local']!.scope == 'rruff' && initialKey == null) {
        _tabs['local']!.started = false;
      }
  }
  ColorScheme get colors => Theme.of(context).colorScheme;

  @override
  void initState() {
    super.initState();
    final memory = widget.view;
    if (memory != null) {
      memory._restore(_tabs);
      if (_tabs.containsKey(memory.tab)) tab = memory.tab;
      _query.text = current.query;
    }
    for (final p in _tabs.values) {
      p.controller.addListener(() {
        if (p == current &&
            p.next != null &&
            !p.loading &&
            !online &&
            p.controller.hasClients &&
            p.controller.position.extentAfter < 420 &&
            p.problem == null) {
          unawaited(_fetch(p, more: true));
        }
      });
    }
    unawaited(_init());
  }

  @override
  void dispose() {
    widget.view?._capture(tab, _tabs);
    _debounce?.cancel();
    _focus.dispose();
    _query.dispose();
    _catalogScroll.dispose();
    for (final page in _tabs.values) {
      page.controller.dispose();
    }
    super.dispose();
  }

  Future<_Row> _call(String action, [_Row values = const {}]) async {
    final data = await widget.api
        .postJson('/api/desktop/references', {'action': action, ...values});
    if (data is! _Row)
      throw ApiError(t('无法读取返回记录。', 'Unexpected reference response.'));
    return data;
  }

  Future<void> _init() async {
    try {
      final cfg = await _call('catalog');
      if (!mounted) return;
      final list = (cfg['sources'] as List).cast<_Row>();
      if (list.isEmpty) throw ApiError(t('未找到来源目录。', 'No source directory.'));
      setState(() {
        _sources.addEntries(list.map((s) => MapEntry(s['id'] as String, s)));
        _topics = cfg['topics'] as int;
        _minerals = cfg['mineralCount'] as int;
        _error = null;
      });
      if (!online) await _fetch(current);
    } catch (e) {
      if (mounted) setState(() => _error = chartMessage('$e'));
    }
  }

  Future<void> _fetch(_Page page, {bool more = false}) async {
    if (more && (page.loading || page.next == null)) return;
    final token = ++page.generation;
    final offset = more ? page.next! : 0;
    setState(() {
      page.started = true;
      page.loading = true;
      page.problem = null;
      if (!more) {
        page.next = null;
        page.rows.clear();
      }
    });
    if (!more && page.controller.hasClients) page.controller.jumpTo(0);
    try {
      final data = await _call('feed', {
        'scope': page.scope,
        if (page.scope == 'rruff') 'includeFiles': true,
        'query': page.query,
        'offset': offset,
        'limit': 12,
        if (page.group.isNotEmpty) 'group': page.group,
        if (page.filters.isNotEmpty) 'filters': page.filters,
      });
      if (!mounted || page.generation != token) return;
      final rows = (data['items'] as List).cast<_Row>();
      final next = data['next'] as int?;
      setState(() {
        page.rows.addAll(rows);
        page.next =
            next != null && next > offset && rows.isNotEmpty ? next : null;
        if ((data['unindexed'] ?? 0) > 0) {
          page.problem = t(
              '有本机包尚未建立索引，当前仅列出已索引的记录。', 'Only indexed packages are included.');
        }
      });
    } catch (e) {
      if (mounted && page.generation == token)
        setState(() => page.problem = chartMessage('$e'));
    } finally {
      if (mounted && page.generation == token)
        setState(() => page.loading = false);
    }
  }

  void _go(String name, {String? term, String? scope}) {
    _debounce?.cancel();
    final previous = current;
    final page = _tabs[name]!;
    final changed = (scope != null && scope != page.scope) ||
        (term != null && term != page.query);
    setState(() {
      if (online && name != tab) {
        ++_searchEpoch;
        for (final s in _lookups.values.where((s) => s.waiting)) {
          s.phase = _SearchPhase.stopped;
        }
      }
      tab = name;
      if (scope != null && page.scope != scope) {
        page.scope = scope;
        page.filters = {};
      }
      if (term != null) page.query = term;
      if (name == 'sources' &&
          term == null &&
          !page.started &&
          previous.query.isNotEmpty) page.query = previous.query;
      if (name == 'sources') page.started = true;
      _query.value = TextEditingValue(
          text: page.query,
          selection: TextSelection.collapsed(offset: page.query.length));
    });
    if (online) {
      if (changed) _clearResults();
    } else if (!page.started || changed || tab == 'saved' || page.loading) {
      unawaited(_fetch(page));
    }
  }

  void _textChanged(String value) {
    _debounce?.cancel();
    if (online) {
      current.query = value.trim();
      if (_records) {
        _clearResults();
      } else {
        setState(() {});
      }
      return;
    }
    final page = current;
    setState(() {
      ++page.generation;
      page.query = value.trim();
      page.started = false;
      page.loading = true;
      page.problem = null;
      page.rows.clear();
      page.next = null;
    });
    _debounce = Timer(const Duration(milliseconds: 260), () {
      if (mounted && page == current) unawaited(_fetch(page));
    });
  }

  void _submit() {
    _debounce?.cancel();
    current.query = _query.text.trim();
    if (online) {
      if (_selected.isNotEmpty) {
        unawaited(_runSelected());
      } else {
        unawaited(_pickSources());
      }
    } else {
      unawaited(_fetch(current));
    }
  }

  void _message(String text) {
    if (!mounted) return;
    final messenger = _messenger.currentState;
    messenger?.hideCurrentSnackBar();
    messenger?.showSnackBar(
        SnackBar(content: Text(text), behavior: SnackBarBehavior.floating));
  }

  Future<void> _favorite(_Row item) async {
    final k = item['key'] as String;
    if (!_pending.add(k)) return;
    final keep = item['saved'] != true;
    setState(() {});
    try {
      final result = await _call(
          'mark', {'saved': keep, 'key': k, if (keep) 'item': item});
      if (!mounted) return;
      if (result['key'] != k || result['saved'] != keep)
        throw ApiError(t('请刷新后再试。', 'Please refresh.'));
      setState(() {
        for (final page in _tabs.values) {
          for (final row in page.rows) {
            if (row['key'] == k) row['saved'] = keep;
          }
        }
        item['saved'] = keep;
        final bookmark = _sources[item['source']]?['bookmark'];
        if (bookmark is _Row && bookmark['key'] == k) bookmark['saved'] = keep;
        for (final row in _history) {
          if (row['key'] == k) row['saved'] = keep;
        }
        if (!keep && tab == 'saved') {
          current.rows.removeWhere((row) => row['key'] == k);
          if (current.next != null) current.next = current.rows.length;
        }
      });
    } catch (e) {
      _message(chartMessage('$e'));
    } finally {
      if (mounted) setState(() => _pending.remove(k));
    }
  }

  void _refresh(VoidCallback change) {
    if (mounted) setState(change);
  }

  void _exit(ReferenceExit next) => Navigator.of(context).pop(next);
  Future<void> _export() async {
    try {
      final result = await _call('export');
      _message(t('收藏已保存到 ', 'Saved to ') + result['path']);
    } on ExportCancelled {
      return;
    } catch (e) {
      _message(chartMessage('$e'));
    }
  }

  String _sourceName(String id) =>
      _sources[id]?['title'] ??
      switch (id) {
        'guide' => t('使用手册', 'Handbook'),
        'mineral' => t('矿物信息库', 'Minerals'),
        'cif' => t('样品 CIF', 'Sample CIFs'),
        'peak' => t('自建特征峰库', 'My peak library'),
        'gem' => t('宝石参考库', 'Gem library'),
        _ => id,
      };

  @override
  Widget build(BuildContext context) {
    final size = MediaQuery.sizeOf(context);
    final small = size.width < 760 || size.height < 510;
    return Dialog(
      insetPadding: EdgeInsets.all(small ? 4 : 20),
      clipBehavior: Clip.antiAlias,
      shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(small ? 10 : 20)),
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 1390, maxHeight: 1060),
        child: ScaffoldMessenger(
            key: _messenger,
            child: Scaffold(
              backgroundColor: colors.surface,
              body: Builder(builder: (ctx) {
                final s = Theme.of(context).textTheme;
                return Column(children: [
                  Padding(
                      padding: EdgeInsets.fromLTRB(
                          small ? 12 : 22, small ? 0 : 8, 6, small ? 0 : 6),
                      child: Row(children: [
                        Icon(Icons.web_stories_outlined, color: colors.primary),
                        const SizedBox(width: 10),
                        Expanded(
                            child: Text(t("数据库与学习", "Explore databases"),
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: s.titleMedium
                                    ?.copyWith(fontWeight: FontWeight.bold))),
                        if (size.width > 1000 && _sources.isNotEmpty)
                          Text(
                              t("$_minerals 条矿物资料    $_topics 个手册主题    ${_sources.length} 个来源",
                                  "$_minerals minerals    $_topics topics    ${_sources.length} sources"),
                              style: s.bodySmall
                                  ?.copyWith(color: colors.onSurfaceVariant)),
                        if (_history.isNotEmpty)
                          IconButton(
                              key: const Key('ref-history'),
                              tooltip: t("本次浏览", "Read this session"),
                              onPressed: _recent,
                              icon: const Icon(Icons.history)),
                        if (tab == 'saved')
                          IconButton(
                              key: const Key('ref-export'),
                              tooltip: t('导出全部收藏', 'Export bookmarks'),
                              onPressed: current.rows.isEmpty ? null : _export,
                              icon: const Icon(Icons.file_download_outlined)),
                        IconButton(
                            key: const Key('ref-close'),
                            tooltip: t("关闭", "Close"),
                            onPressed: () => Navigator.pop(context),
                            icon: const Icon(Icons.close))
                      ])),
                  const Divider(height: 1),
                  Expanded(
                      child: _error != null
                          ? _problem(_error!, _init)
                          : _sources.isEmpty
                              ? const Center(child: CircularProgressIndicator())
                              : _layout(ctx, small)),
                ]);
              }),
            )),
      ),
    );
  }
}
