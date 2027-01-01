part of 'reference_desk.dart';

extension _Cards on _ReferenceDeskState {
  List<(String, String, IconData)> get _destinations => [
        ('discover', t('发现', 'Discover'), Icons.explore_outlined),
        ('learn', t('学习', 'Learn'), Icons.school_outlined),
        ('local', t('本机库', 'Local'), Icons.storage_outlined),
        ('sources', t('在线库', 'Online'), Icons.language_outlined),
        ('saved', t('收藏', 'Saved'), Icons.bookmark_outline),
      ];

  Widget _layout(BuildContext context, bool small) {
    final screen = MediaQuery.sizeOf(context);
    final wide = screen.width > 1020;
    final narrow = screen.width < 510;
    Widget nav((String, String, IconData) d) {
      final selected = d.$1 == tab;
      return Semantics(
          selected: selected,
          button: true,
          child: Material(
              color: selected ? colors.primaryContainer : Colors.transparent,
              borderRadius: BorderRadius.circular(12),
              child: InkWell(
                  key: Key('ref-tab-${d.$1}'),
                  borderRadius: BorderRadius.circular(12),
                  onTap: () => _go(d.$1),
                  child: Padding(
                      padding: EdgeInsets.symmetric(
                          vertical: wide ? 14 : 9, horizontal: wide ? 14 : 2),
                      child: Row(
                          mainAxisAlignment: wide
                              ? MainAxisAlignment.start
                              : MainAxisAlignment.center,
                          children: [
                            if (!narrow) ...[
                              Icon(d.$3,
                                  size: 20,
                                  color: selected
                                      ? colors.primary
                                      : colors.onSurfaceVariant),
                              SizedBox(width: wide ? 10 : 5)
                            ],
                            Flexible(
                                child: Text(d.$2,
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: TextStyle(
                                        color: selected
                                            ? colors.primary
                                            : colors.onSurface,
                                        fontWeight: selected
                                            ? FontWeight.bold
                                            : FontWeight.w500))),
                          ])))));
    }

    final panel = ColoredBox(
        color: colors.surfaceContainerLowest,
        child: Padding(
            padding: EdgeInsets.symmetric(horizontal: small ? 8 : 16),
            child: Column(children: [
              SizedBox(height: small ? 6 : 14),
              LayoutBuilder(builder: (_, box) => _searchBar(box.maxWidth)),
              if (screen.height >= 365 || (online && _records)) ...[
                const SizedBox(height: 4),
                _facets(small)
              ],
              if (_retrieving)
                const LinearProgressIndicator(minHeight: 2)
              else if (online && _submitting)
                LinearProgressIndicator(
                    minHeight: 2,
                    value: _lookups.values.where((s) => !s.waiting).length /
                        _lookups.length),
              Expanded(
                  child: online && !_records ? _sourceCatalog() : _timeline()),
            ])));
    if (!wide) {
      return Column(children: [
        Padding(
            padding: const EdgeInsets.all(5),
            child: Row(children: [
              for (final d in _destinations) Expanded(child: nav(d))
            ])),
        Expanded(child: panel)
      ]);
    }
    return Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      SizedBox(
          width: 184,
          child: ListView(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 16),
              children: [
                for (final d in _destinations) ...[
                  nav(d),
                  const SizedBox(height: 4)
                ],
                const Divider(height: 30),
                Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 12),
                    child: Text(t('常用工具', 'Quick tools'),
                        style: Theme.of(context)
                            .textTheme
                            .labelMedium
                            ?.copyWith(color: colors.onSurfaceVariant))),
                for (final pair in [
                  ('library', t('参考谱检索', 'Spectra'), Icons.graphic_eq_outlined),
                  (
                    'index',
                    t('CIF 索引', 'CIF index'),
                    Icons.view_in_ar_outlined
                  ),
                  (
                    'gem.library',
                    t('宝石参考库', 'Gem library'),
                    Icons.diamond_outlined
                  ),
                  ('learn', t('实操课程', 'Courses'), Icons.play_lesson_outlined),
                  (
                    'import',
                    t('导入文件', 'Import a file'),
                    Icons.file_open_outlined
                  )
                ])
                  ListTile(
                      dense: true,
                      contentPadding:
                          const EdgeInsets.symmetric(horizontal: 12),
                      horizontalTitleGap: 8,
                      minLeadingWidth: 18,
                      leading: Icon(pair.$3, size: 18),
                      title: Text(pair.$2),
                      onTap: () => _exit(ReferenceExit.open(pair.$1))),
              ])),
      const VerticalDivider(width: 1),
      Expanded(child: panel),
      if (screen.width >= 1260 && !online) ...[
        const VerticalDivider(width: 1),
        SizedBox(width: 244, child: _highlights()),
      ],
    ]);
  }

  Widget _highlights() {
    final styles = Theme.of(context).textTheme;
    return ListView(padding: const EdgeInsets.all(16), children: [
      Text(t('继续探索', 'Explore more'),
          style: styles.titleSmall?.copyWith(fontWeight: FontWeight.bold)),
      const SizedBox(height: 12),
      Wrap(spacing: 6, runSpacing: 5, children: [
        for (final q in ['石英', 'SiO₂', '拉曼', '折射率', '晶胞', 'XRD', '包裹体'])
          ActionChip(label: Text(q), onPressed: () => _go('discover', term: q))
      ]),
      const Divider(height: 34),
      Text(t('常用数据库', 'Featured sources'),
          style: styles.titleSmall?.copyWith(fontWeight: FontWeight.bold)),
      const SizedBox(height: 6),
      for (final key in [
        'cod',
        'heas',
        'pubchem',
        'refractiveindex',
        'rruff',
        'gg',
        'gemdat'
      ])
        if (_sources.containsKey(key))
          ListTile(
              key: Key('ref-featured-$key'),
              dense: true,
              contentPadding: EdgeInsets.zero,
              title: Text(_sourceName(key), maxLines: 2),
              subtitle: Text(_mode(_sources[key]!),
                  style: styles.bodySmall
                      ?.copyWith(color: colors.onSurfaceVariant)),
              trailing: const Icon(Icons.chevron_right, size: 18),
              onTap: () => _chooseProvider(_sources[key]!)),
    ]);
  }

  Widget _problem(String message, VoidCallback retry) => Padding(
      padding: const EdgeInsets.all(10),
      child: Wrap(
          spacing: 12,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            Icon(Icons.info_outline, color: colors.primary, size: 20),
            Text(message),
            TextButton.icon(
                onPressed: retry,
                icon: const Icon(Icons.refresh, size: 18),
                label: Text(t('重试', 'Retry'))),
          ]));

  Widget _sourceStatus(String id, _ProviderSearch lookup) {
    final matches =
        current.rows.where((r) => r['source'] == id).toList(growable: false);
    final n = matches.length;
    final (icon, status) = switch (lookup.phase) {
      _SearchPhase.waiting => (
          Icons.hourglass_top_rounded,
          n == 0 ? t('检索中', 'Searching') : t('刷新中 · $n 条', 'Refreshing · $n')
        ),
      _SearchPhase.stopped => (
          Icons.pause_circle_outline,
          t('已停止等待', 'Stopped')
        ),
      _SearchPhase.failed => (Icons.error_outline, lookup.error!),
      _SearchPhase.complete when lookup.stale => (
          Icons.cloud_off_outlined,
          t('连接失败 · 沿用缓存 $n 条', 'Offline · $n cached')
        ),
      _SearchPhase.complete when lookup.cached => (
          Icons.history,
          t('缓存 $n 条', 'Cached · $n')
        ),
      _SearchPhase.complete => (
          Icons.check_circle_outline,
          n == 0 ? t('无匹配记录', 'No matches') : t('$n 条', '$n results')
        ),
    };
    final failed = lookup.phase == _SearchPhase.failed;
    final retry = failed || lookup.phase == _SearchPhase.stopped;
    final color = failed || lookup.stale ? colors.error : colors.primary;
    final time = lookup.checkedAt ?? t('时间未知', 'Time unavailable');
    final note = [
      if (retry && n > 0) t('保留上次 $n 条', 'Kept $n previous results'),
      if (lookup.cached || retry && n > 0) time,
      if (lookup.host != null) lookup.host!,
    ].join(' · ');
    final action = lookup.waiting
        ? 'stop'
        : retry
            ? 'retry'
            : 'refresh';
    final caption = ConstrainedBox(
        constraints: const BoxConstraints(minHeight: 44),
        child: Row(children: [
          Icon(icon, size: 17, color: color),
          const SizedBox(width: 6),
          Expanded(
              child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  mainAxisSize: MainAxisSize.min,
                  children: [
                Text('${_sourceName(id)} · $status',
                    style: Theme.of(context).textTheme.bodySmall?.copyWith(
                        color: failed || lookup.stale
                            ? colors.error
                            : colors.onSurface,
                        fontWeight: FontWeight.w600)),
                if (note.isNotEmpty)
                  Text(note,
                      style: Theme.of(context)
                          .textTheme
                          .labelSmall
                          ?.copyWith(color: colors.onSurfaceVariant)),
              ])),
          if (n > 0) Icon(Icons.chevron_right, size: 18, color: colors.primary),
        ]));
    return Material(
        key: Key('ref-status-$id'),
        color: Color.alphaBlend(color.withValues(alpha: .055), colors.surface),
        borderRadius: BorderRadius.circular(8),
        child: Padding(
            padding:
                const EdgeInsets.only(left: 8, right: 3, top: 2, bottom: 2),
            child: Row(children: [
              Expanded(
                  child: n == 0
                      ? caption
                      : Tooltip(
                          message: t('打开该库第一条结果',
                              'Open the first result from this source'),
                          child: InkWell(
                              key: Key('ref-first-$id'),
                              onTap: () {
                                if (online &&
                                    current.rows.contains(matches.first)) {
                                  unawaited(_read(matches.first));
                                }
                              },
                              child: caption))),
              if (lookup.waiting)
                IconButton(
                    key: Key('ref-$action-$id'),
                    tooltip: t('停止等待', 'Stop waiting'),
                    icon: const Icon(Icons.close, size: 18),
                    onPressed: () =>
                        _refresh(() => lookup.phase = _SearchPhase.stopped))
              else
                TextButton(
                    key: Key('ref-$action-$id'),
                    onPressed: () => _retry(id),
                    child: Text(retry ? t('重试', 'Retry') : t('刷新', 'Refresh'))),
            ])));
  }

  Widget _onlineHeader() =>
      Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Wrap(
            crossAxisAlignment: WrapCrossAlignment.center,
            spacing: 8,
            children: [
              TextButton.icon(
                  key: const Key('ref-all-sources'),
                  onPressed: _clearResults,
                  icon: const Icon(Icons.arrow_back, size: 17),
                  label: Text(t('所有来源', 'All sources'))),
              Text(
                  t('共 ${current.rows.length} 条',
                      '${current.rows.length} results'),
                  style: Theme.of(context).textTheme.labelMedium),
            ]),
        const SizedBox(height: 4),
        LayoutBuilder(builder: (context, box) {
          final width =
              box.maxWidth >= 760 ? (box.maxWidth - 8) / 2 : box.maxWidth;
          return Wrap(spacing: 8, runSpacing: 5, children: [
            for (final entry in _lookups.entries)
              SizedBox(
                  width: width, child: _sourceStatus(entry.key, entry.value))
          ]);
        }),
        const SizedBox(height: 9),
      ]);

  Widget _timeline() {
    final p = current;
    final noResults =
        !online && p.rows.isEmpty && !p.loading && p.problem == null;
    final intro = tab == 'discover' && p.query.isEmpty && p.filters.isEmpty;
    return Scrollbar(
        controller: p.controller,
        child: ListView.builder(
          key: PageStorageKey<String>('ref-list-$tab'),
          controller: p.controller,
          padding: const EdgeInsets.only(bottom: 18, top: 4, right: 7),
          itemCount: p.rows.length + 2,
          itemBuilder: (context, index) {
            if (index == 0)
              return Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    if (intro)
                      Padding(
                          padding: const EdgeInsets.fromLTRB(3, 4, 0, 8),
                          child: Text(
                              t('下滑读知识卡，点开查看数据与来源。',
                                  'Scroll for new cards. Open one to see data and sources.'),
                              style: Theme.of(context)
                                  .textTheme
                                  .bodySmall
                                  ?.copyWith(color: colors.onSurfaceVariant))),
                    if (online) _onlineHeader(),
                    if (p.problem != null)
                      _problem(
                          p.problem!, () => _fetch(p, more: p.next != null)),
                    if (tab == 'local' && p.scope == 'rruff')
                      Align(
                          alignment: Alignment.centerLeft,
                          child: TextButton.icon(
                              onPressed: () => _exit(
                                  ReferenceExit.open('library', term: p.query)),
                              icon: const Icon(Icons.inventory_2_outlined),
                              label: Text(t(
                                  '数据包、索引与导入', 'Packages, index and import')))),
                    if (noResults) _empty(p),
                  ]);
            if (index > p.rows.length) {
              if (p.loading)
                return const Padding(
                    padding: EdgeInsets.all(18),
                    child: Center(child: CircularProgressIndicator()));
              if (p.next != null)
                return TextButton(
                    key: const Key('ref-more'),
                    onPressed: () => _fetch(p, more: true),
                    child: Text(t('继续浏览', 'Show more')));
              if (p.rows.isNotEmpty &&
                  p.query.isNotEmpty &&
                  !online &&
                  tab != 'saved') {
                return TextButton.icon(
                    onPressed: () => _go('sources', term: p.query),
                    icon: const Icon(Icons.language),
                    label: Text(t('到在线库继续查', 'Search online sources')));
              }
              return const SizedBox.shrink();
            }
            final item = p.rows[index - 1];
            return _story(item);
          },
        ));
  }

  Widget _empty(_Page p) {
    final first = p.query.isEmpty && p.filters.isEmpty;
    final (message, action, label) = switch (p.scope) {
      'saved' when first => (
          t('点击卡片右上角书签，收藏后可离线阅读。', 'Bookmark a card for offline reading.'),
          'discover',
          t('浏览推荐', 'Discover')
        ),
      'cif' when first => (
          t('还没有已索引的结构。', 'No indexed structures.'),
          'index',
          t('建立 CIF 索引', 'Index CIFs')
        ),
      'gem' when first => (
          t('添加有来源和适用条件的宝石学数据。', 'Add sourced gem data and conditions.'),
          'gem.library',
          t('打开宝石参考库', 'Open gem library')
        ),
      'peak' when first => (
          t('先保存参考峰位及测量条件。', 'Save reference peaks and conditions first.'),
          'peak.library',
          t('添加参考峰', 'Add peaks')
        ),
      _ => (
          t('没有符合条件的记录。请检查名称、单位或筛选范围。',
              'No matches. Check names, units or filters.'),
          'sources',
          t('浏览在线库', 'Explore databases')
        ),
    };
    return Padding(
        padding: const EdgeInsets.all(18),
        child: Column(children: [
          Icon(first ? Icons.bookmarks_outlined : Icons.search_off,
              size: 36, color: colors.primary),
          const SizedBox(height: 10),
          Text(message, textAlign: TextAlign.center),
          const SizedBox(height: 10),
          OutlinedButton(
              onPressed: () => _tabs.containsKey(action)
                  ? _go(action, term: p.query)
                  : _exit(ReferenceExit.open(action)),
              child: Text(label)),
        ]));
  }

  String _kind(_Row item) => switch (item['kind']) {
        'guide' => t('操作指南', 'How to'),
        'lesson' => t('知识卡', 'Lesson'),
        'mineral' => t('矿物卡', 'Mineral'),
        'online' => t('在线记录', 'Database'),
        'package' when _downloadId(item) != null => t('已下载原件', 'Downloaded original'),
        'package' => t('本机数据包', 'Package'),
        'cif' => t('已索引', 'Indexed'),
        'source' => t('数据源', 'Source'),
        _ => t('自建条目', 'My record'),
      };
  IconData _kindIcon(_Row it) => switch (it['kind']) {
        'mineral' => Icons.diamond_outlined,
        'lesson' => Icons.lightbulb_outline,
        'guide' => Icons.menu_book_outlined,
        'cif' => Icons.view_in_ar,
        'package' when _downloadId(it) != null => Icons.offline_pin_outlined,
        'package' || 'peak' => Icons.graphic_eq,
        'online' || 'source' => Icons.public,
        _ => Icons.collections_bookmark_outlined,
      };
  Widget _bookmark(_Row item) {
    final keep = item['saved'] == true;
    return IconButton(
        key: Key('ref-pin-${item['key']}'),
        tooltip: keep ? t('取消收藏', 'Remove bookmark') : t('收藏', 'Bookmark'),
        icon: Icon(keep ? Icons.bookmark : Icons.bookmark_outline,
            color: keep ? colors.primary : colors.onSurfaceVariant),
        onPressed:
            _pending.contains(item['key']) ? null : () => _favorite(item));
  }

  Widget _story(_Row item) {
    final style = Theme.of(context).textTheme;
    final bands = (item['bands'] as List?)?.cast<num>() ?? [];
    final summary = item['summary'] as String;
    final lesson = item['kind'] == 'lesson';
    final source = online ? _lookups[item['source']] : null;
    final kind = source?.cached == true ? t('缓存', 'Cached') : _kind(item);
    final compact = MediaQuery.sizeOf(context).width < 690;
    return Padding(
        padding: const EdgeInsets.only(bottom: 12),
        child: Material(
            color: lesson
                ? Color.alphaBlend(
                    colors.primary.withValues(alpha: .045), colors.surface)
                : colors.surface,
            clipBehavior: Clip.antiAlias,
            shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(14),
                side: BorderSide(
                    color: colors.outlineVariant.withValues(alpha: .7))),
            child: InkWell(
                key: Key('ref-story-${item['key']}'),
                onTap: () => _read(item),
                child: Padding(
                    padding: EdgeInsets.fromLTRB(
                        compact ? 12 : 18, 4, compact ? 8 : 14, 12),
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(children: [
                            Icon(_kindIcon(item),
                                size: 18, color: colors.primary),
                            const SizedBox(width: 6),
                            Expanded(
                                child: Text(
                                    '$kind  ·  ${_sourceName(item['source'])}',
                                    maxLines: online ? 3 : 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: style.labelMedium?.copyWith(
                                        color: colors.primary,
                                        fontWeight: FontWeight.w600))),
                            _bookmark(item)
                          ]),
                          Text(item['title'],
                              style: style.titleMedium?.copyWith(
                                  fontWeight: FontWeight.bold, height: 1.4),
                              maxLines: 3,
                              overflow: TextOverflow.ellipsis),
                          const SizedBox(height: 6),
                          if (summary.isNotEmpty)
                            Text(summary,
                                maxLines: lesson ? 6 : 3,
                                overflow: TextOverflow.ellipsis,
                                style: style.bodyMedium?.copyWith(
                                    height: 1.55,
                                    color: colors.onSurfaceVariant)),
                          if (bands.isNotEmpty) _marks(bands, item['unit']),
                          if (item['kind'] == 'online' &&
                              (item['fields'] as Map).isNotEmpty)
                            Padding(
                                padding: const EdgeInsets.only(top: 8),
                                child:
                                    Wrap(spacing: 6, runSpacing: 4, children: [
                                  for (final pair in (item['fields'] as Map)
                                      .entries
                                      .where((e) =>
                                          e.value.toString().length <= 32)
                                      .take(4))
                                    Container(
                                        decoration: BoxDecoration(
                                            color: colors.surfaceContainer,
                                            borderRadius:
                                                BorderRadius.circular(5)),
                                        padding: const EdgeInsets.symmetric(
                                            horizontal: 8, vertical: 4),
                                        child: Text(
                                            '${pair.key}  ${pair.value}',
                                            style: style.bodySmall))
                                ])),
                          Padding(
                              padding: const EdgeInsets.only(top: 7),
                              child: Row(children: [
                                Expanded(
                                    child: Text(
                                        lesson
                                            ? item['fields']['试一试'] ??
                                                t('看练习', 'Exercise')
                                            : item['kind'] == 'guide'
                                                ? item['fields']['章节'] ?? ''
                                                : item['kind'] == 'online' &&
                                                        item['format'] != ''
                                                    ? t('核对并获取记录',
                                                        'Review and get record')
                                                    : t('查看详情', 'View details'),
                                        style: style.labelMedium
                                            ?.copyWith(color: colors.primary),
                                        maxLines: 2,
                                        overflow: TextOverflow.ellipsis)),
                                const SizedBox(width: 6),
                                Icon(Icons.chevron_right,
                                    size: 18, color: colors.primary)
                              ])),
                        ])))));
  }

  Widget _marks(List<num> values, String unit) {
    final labels = values.map((x) => x.toDouble()).toList()..sort();
    return Padding(
        padding: const EdgeInsets.only(top: 12, bottom: 5),
        child: Semantics(
            label: t('等高线仅标记参考峰位', 'Markers show reference positions only'),
            child: Column(children: [
              CustomPaint(
                  painter:
                      _PeakMarks(labels, colors.primary, colors.outlineVariant),
                  size: const Size(double.infinity, 37)),
              const SizedBox(height: 4),
              Row(children: [
                Text('${labels.first}',
                    style: Theme.of(context).textTheme.bodySmall),
                Expanded(
                    child: Text('${t("参考峰位", "Positions")} / $unit',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        textAlign: TextAlign.center,
                        style: Theme.of(context)
                            .textTheme
                            .bodySmall
                            ?.copyWith(color: colors.onSurfaceVariant))),
                if (labels.length > 1)
                  Text('${labels.last}',
                      style: Theme.of(context).textTheme.bodySmall)
              ]),
            ])));
  }
}

class _PeakMarks extends CustomPainter {
  const _PeakMarks(this.values, this.accent, this.line);
  final List<double> values;
  final Color accent, line;
  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()
      ..color = line
      ..strokeWidth = 1;
    canvas.drawLine(
        Offset(0, size.height), Offset(size.width, size.height), paint);
    final span = values.last - values.first;
    paint
      ..color = accent
      ..strokeCap = StrokeCap.round
      ..strokeWidth = 2;
    for (final point in values) {
      final x = span <= 0
          ? size.width / 2
          : 2 + (point - values.first) / span * math.max(0.0, size.width - 4);
      canvas.drawLine(Offset(x, size.height - 1), Offset(x, 3), paint);
    }
  }

  @override
  bool shouldRepaint(_PeakMarks old) =>
      old.values != values || old.accent != accent || old.line != line;
}
