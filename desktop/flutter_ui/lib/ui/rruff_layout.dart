part of 'rruff_dialog.dart';

extension _RruffLayout on _Desk {
  bool get _compactRows =>
      MediaQuery.sizeOf(context).width < 610 ||
      MediaQuery.textScalerOf(context).scale(14) > 20;

  Widget _filename(_Data row) => Tooltip(
      message: row['name'],
      child: Text(row['name'],
          maxLines: _compactRows ? 2 : 4, overflow: TextOverflow.ellipsis));

  String _fileInfo(_Data row) {
    if (!_compactRows) return _conditions(row);
    return [
      row['record'],
      row['direction'],
      row['variant'],
      row['wavelength'],
      row['technique'],
      if (row['processing'] == 'processed')
        t('处理数据', 'Processed')
      else if (row['processing'] == 'raw')
        t('原始数据', 'Raw')
    ].whereType<String>().where((s) => s.isNotEmpty).join('  ·  ');
  }

  Widget _layout(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final narrow = MediaQuery.sizeOf(context).width < 785 ||
        MediaQuery.textScalerOf(context).scale(14) > 18;
    final onSite = mode == _Mode.site;
    final origin = mode == _Mode.preview ? previous : mode;
    final split = !narrow &&
        MediaQuery.sizeOf(context).width >= 1000 &&
        (origin == _Mode.results || origin == _Mode.local);
    final showSearch = (mode != _Mode.preview || split) && mode != _Mode.basket;
    final disabled = locked || pending;
    Widget tool(String id, IconData icon, String title, VoidCallback action) =>
        narrow
            ? IconButton(
                key: Key(id),
                tooltip: title,
                icon: Icon(icon),
                onPressed: disabled ? null : action)
            : TextButton.icon(
                key: Key(id),
                icon: Icon(icon, size: 19),
                onPressed: disabled ? null : action,
                label: Text(title));
    final bar = Row(children: [
      if (mode == _Mode.preview ||
          mode == _Mode.basket ||
          onSite && (hasOnlineResults || _handoff.list!=null) || mode==_Mode.results && _handoff.list!=null)
        IconButton(
            key: const Key('rruff-return'),
            tooltip: t('返回列表', 'Return'),
            onPressed: disabled ? null : _backOrClose,
            icon: const Icon(Icons.arrow_back))
      else
        Icon(Icons.library_books_outlined, color: cs.primary),
      const SizedBox(width: 8),
      Expanded(
          child: Text(
              switch (mode) {
                _Mode.local => t('RRUFF · 已下载', 'RRUFF · Downloads'),
                _Mode.basket => t('待保存附件', 'Pending files'),
                _Mode.preview => t('参考资料 · 预览', 'Reference preview'),
                _ => 'RRUFF',
              },
              style: Theme.of(context).textTheme.titleMedium,
              maxLines: 1,
              overflow: TextOverflow.ellipsis)),
      if (queue.isNotEmpty && mode != _Mode.basket)
        TextButton.icon(
            key: const Key('rruff-basket'),
            onPressed: locked || pending ? null : () => _show(_Mode.basket),
            icon: const Icon(Icons.playlist_add_check),
            label: Text('${queue.length}')),
      if (origin != _Mode.local)
        tool('rruff-downloaded', Icons.offline_pin_outlined,
            t('已下载', 'Downloads'), () => _local()),
      if (!onSite &&
          session != null &&
          mode != _Mode.preview &&
          mode != _Mode.results)
        tool('rruff-last', Icons.history, t('上次检索', 'Last search'),
            _restoreSearch),
      IconButton(
          key: const Key('rruff-close'),
          tooltip: t('关闭', 'Close'),
          onPressed: writing || confirming ? null : _dismiss,
          icon: const Icon(Icons.close)),
    ]);
    return CallbackShortcuts(
        bindings: {
          const SingleActivator(LogicalKeyboardKey.escape): _backOrClose,
          if (showSearch)
            const SingleActivator(LogicalKeyboardKey.keyL, control: true): () {
              if (disabled) return;
              focus.requestFocus();
              query.selection =
                  TextSelection(baseOffset: 0, extentOffset: query.text.length);
            },
          if (mode == _Mode.preview && preview?['existing'] == null)
            const SingleActivator(LogicalKeyboardKey.keyS, control: true): () =>
                _save(),
        },
        child: Focus(
            focusNode: deskFocus,
            child: PopScope(
                canPop: false,
                onPopInvokedWithResult: (popped, _) {
                  if (!popped) _backOrClose();
                },
                child: Dialog(
                    insetPadding: EdgeInsets.all(narrow ? 6 : 18),
                    clipBehavior: Clip.antiAlias,
                    child: ConstrainedBox(
                        constraints: const BoxConstraints(
                            maxWidth: 1550, maxHeight: 1080),
                        child: Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              Padding(
                                  padding:
                                      const EdgeInsets.fromLTRB(16, 5, 6, 4),
                                  child: bar),
                              const Divider(height: 1),
                              if (showSearch)
                                Padding(
                                    padding: const EdgeInsets.fromLTRB(
                                        14, 10, 14, 8),
                                    child: _searchBar(narrow)),
                              if (error.isNotEmpty ||
                                  note.isNotEmpty ||
                                  pending ||
                                  writing)
                                ColoredBox(
                                    color: error.isNotEmpty
                                        ? cs.errorContainer
                                        : cs.primaryContainer
                                            .withValues(alpha: .45),
                                    child: Padding(
                                        padding: const EdgeInsets.symmetric(
                                            horizontal: 14, vertical: 5),
                                        child: Row(children: [
                                          if ((pending || writing) &&
                                              incoming == null) ...[
                                            const SizedBox.square(
                                                dimension: 15,
                                                child:
                                                    CircularProgressIndicator(
                                                        strokeWidth: 2)),
                                            const SizedBox(width: 10)
                                          ],
                                          Expanded(
                                              child: Semantics(
                                                  liveRegion: true,
                                                  child: Text(
                                                      error.isNotEmpty
                                                          ? error
                                                          : writing
                                                              ? t('请选择位置并等待校验…',
                                                                  'Choose a destination…')
                                                              : note.isNotEmpty
                                                                  ? note
                                                                  : incoming !=
                                                                          null
                                                                      ? t('正在接收附件',
                                                                          'Transferring')
                                                                      : t('正在读取…',
                                                                          'Loading…'),
                                                      maxLines: 3,
                                                      overflow:
                                                          TextOverflow.ellipsis,
                                                      style: TextStyle(
                                                          color: error
                                                                  .isNotEmpty
                                                              ? cs.onErrorContainer
                                                              : cs.onSurface)))),
                                          if (pending &&
                                              !writing &&
                                              !confirming)
                                            TextButton(
                                                key: const Key('rruff-stop'),
                                                onPressed: _cancel,
                                                child: Text(t('取消', 'Cancel'))),
                                          if (error.isNotEmpty &&
                                              !pending &&
                                              expired)
                                            IconButton(
                                                key: const Key('rruff-recover'),
                                                tooltip: t('重新打开或检索',
                                                    'Reopen or search again'),
                                                onPressed:
                                                    locked ? null : _recover,
                                                icon:
                                                    const Icon(Icons.refresh)),
                                          if (error.isNotEmpty && !pending)
                                            IconButton(
                                                tooltip: t('收起提示', 'Dismiss'),
                                                onPressed: () => update(() {
                                                      error = '';
                                                    }),
                                                icon: const Icon(Icons.close,
                                                    size: 16))
                                        ]))),
                              Expanded(
                                  child: split
                                      ? Row(
                                          key: const Key('rruff-split'),
                                          children: [
                                              Expanded(
                                                  flex: 4,
                                                  child: _pane(
                                                      'results',
                                                      origin == _Mode.local
                                                          ? _savedList()
                                                          : _filesList())),
                                              const VerticalDivider(width: 1),
                                              Expanded(
                                                  flex: 6,
                                                  child: _pane(
                                                      'preview',
                                                      preview == null
                                                          ? _handoff.page!=null && origin==_Mode.results
                                                            ? _overview(_handoff.page!)
                                                            : Center(
                                                              child: Padding(
                                                                  padding:
                                                                      const EdgeInsets
                                                                          .all(
                                                                          18),
                                                                  child: Text(t(
                                                                      '选择左侧附件查看原件。',
                                                                      'Choose a file on the left to preview it.'))))
                                                          : _showPreview(
                                                              preview!))),
                                            ])
                                      : switch (mode) {
                                          _Mode.site => _browser(),
                                          _Mode.start => _start(),
                                          _Mode.local => _savedList(),
                                          _Mode.results => _filesList(),
                                          _Mode.preview => preview == null
                                              ? const SizedBox.shrink()
                                              : _showPreview(preview!),
                                          _Mode.basket => _basket(),
                                        }),
                            ]))))));
  }

  Widget _searchBar(bool small) {
    final offline =
        mode == _Mode.local || mode == _Mode.preview && previous == _Mode.local;
    final disabled = locked || pending;
    final selector = TextButton.icon(
        key: const Key('rruff-dataset'),
        icon: const Icon(Icons.arrow_drop_down),
        label: Text(group(dataset)),
        onPressed: disabled
            ? null
            : () async {
                final chosen = await _popup<String>((c) => SimpleDialog(
                        title: Text(t('检索范围', 'Search in')),
                        children: [
                          for (final id in [
                            'samples',
                            'amcsd',
                            'ima',
                            'cells',
                            'references',
                            _packs
                          ])
                            SimpleDialogOption(
                                onPressed: () => Navigator.pop(c, id),
                                child: Row(children: [
                                  Icon(dataset == id ? Icons.check : null,
                                      size: 18),
                                  const SizedBox(width: 8),
                                  Expanded(child: Text(group(id)))
                                ]))
                        ]));
                if (chosen == null || chosen == dataset || !mounted) return;
                _show(_Mode.start);
                update(() {
                  dataset = chosen;
                });
              });
    final field = TextField(
        key: const Key('rruff-input'),
        controller: query,
        focusNode: focus,
        enabled: !locked,
        onChanged: (_) {
          if (pending && !locked) _cancel();
        },
        autofocus: mode == _Mode.start,
        decoration: InputDecoration(
            isDense: true,
            prefixIcon: const Icon(Icons.search_outlined),
            suffixIcon: IconButton(
                tooltip: t('清空', 'Clear'),
                icon: const Icon(Icons.clear, size: 17),
                onPressed: disabled
                    ? null
                    : () {
                        query.clear();
                        if (offline) _local();
                        // Local refresh focuses the results pane. A clear
                        // action must leave the next keystroke in the field.
                        focus.requestFocus();
                      }),
            hintText: offline
                ? t('检索已下载的原件', 'Search downloaded files')
                : dataset == 'amcsd'
                    ? t('矿物名或 AMCSD 编号', 'Mineral or AMCSD ID')
                    : dataset == 'references'
                        ? t('矿物名或关键词', 'Mineral or keyword')
                        : dataset == _packs
                            ? t('直接打开官网整包目录', 'Official download directory')
                            : t('堇青石、Cordierite 或 R040081-3',
                                'Mineral name or record ID'),
            border: const OutlineInputBorder()),
        onSubmitted: disabled ? null : (_) => offline ? _local() : _search());
    final submit = FilledButton.icon(
        key: const Key('rruff-search'),
        onPressed: disabled || !offline && _limited
            ? null
            : () => offline ? _local() : _search(),
        icon: Icon(offline ? Icons.search : Icons.travel_explore, size: 18),
        label: Text(offline
            ? t('查本机', 'Search files')
            : dataset == _packs
                ? t('查看整包', 'Packages')
                : t('在线检索', 'Search')));
    final extra = offline
        ? OutlinedButton.icon(
            key: const Key('rruff-online'),
            onPressed: disabled ? null : () => _show(_Mode.start),
            icon: const Icon(Icons.public, size: 18),
            label: Text(t('返回在线', 'Online')))
        : dataset == _packs
            ? const SizedBox.shrink()
            : TextButton.icon(
                key: const Key('rruff-advanced'),
                onPressed:
                    disabled || _limited ? null : () => _search(advanced: true),
                icon: const Icon(Icons.tune, size: 18),
                label: Text(t('高级检索', 'Advanced')));
    final compact = MediaQuery.sizeOf(context).width < 560 ||
        MediaQuery.textScalerOf(context).scale(14) > 22;
    final opts = <Widget>[
      if (!offline) selector,
      if (!compact)
        submit
      else
        IconButton.filled(
            key: const Key('rruff-search'),
            tooltip: offline ? t('查本机', 'Search files') : t('在线检索', 'Search'),
            onPressed: submit.onPressed,
            icon: const Icon(Icons.search)),
      if (!compact || offline)
        extra
      else if (dataset != _packs)
        IconButton(
            key: const Key('rruff-advanced'),
            tooltip: t('高级检索', 'Advanced'),
            icon: const Icon(Icons.tune),
            onPressed:
                disabled || _limited ? null : () => _search(advanced: true)),
    ];
    if (small)
      return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        field,
        const SizedBox(height: 6),
        Wrap(
            crossAxisAlignment: WrapCrossAlignment.center,
            spacing: 5,
            children: opts)
      ]);
    return Row(children: [
      if (!offline) ...[selector, const SizedBox(width: 13)],
      Expanded(child: field),
      const SizedBox(width: 10),
      submit,
      const SizedBox(width: 6),
      extra
    ]);
  }

  Widget _start() {
    final theme = Theme.of(context);
    return Center(
        child: SingleChildScrollView(
            padding: const EdgeInsets.all(22),
            child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 680),
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(t('从矿物名称或编号开始', 'Start with a mineral or record ID'),
                          style: theme.textTheme.titleLarge),
                      const SizedBox(height: 10),
                      Text(t('首次检索无需安装整库。选择示例可先核对联网范围。',
                          'No data package required. Choose an example to review the request.')),
                      const SizedBox(height: 14),
                      Wrap(spacing: 8, runSpacing: 8, children: [
                        for (final example in [
                          ('samples', '堇青石'),
                          ('samples', 'R040081-3'),
                          ('amcsd', '0000556')
                        ])
                          ActionChip(
                              key: Key('rruff-example-${example.$2}'),
                              avatar: Icon(
                                  example.$1 == 'amcsd'
                                      ? Icons.view_in_ar
                                      : Icons.graphic_eq,
                                  size: 17),
                              label: Text(example.$1 == 'amcsd'
                                  ? 'AMCSD ${example.$2}'
                                  : example.$2),
                              onPressed: pending
                                  ? null
                                  : () {
                                      update(() {
                                        dataset = example.$1;
                                        query.text = example.$2;
                                      });
                                      _search();
                                    })
                      ]),
                      const SizedBox(height: 21),
                      const Divider(),
                      for (final pair in [
                        (
                          'samples',
                          t('拉曼、红外、粉末衍射、化学成分、照片',
                              'Raman, IR, powder XRD, chemistry, photos')
                        ),
                        (
                          'amcsd',
                          t('晶胞、原子坐标、CIF、AMC 与 DIF',
                              'Structures, CIF, AMC and DIF')
                        ),
                        (
                          'ima',
                          t('按元素筛选，选择字段导出',
                              'Element filters and selected columns')
                        ),
                        (
                          'cells',
                          t('按晶系、空间群或晶胞尺寸筛选', 'Symmetry and unit cell filters')
                        ),
                        (
                          'references',
                          t('作者、期刊、年份和公开全文',
                              'Authors, journals, years and public full text')
                        ),
                        (_packs, t('按类别查找官方数据包', 'Browse official ZIP files')),
                      ])
                        ListTile(
                            dense: true,
                            contentPadding: EdgeInsets.zero,
                            leading: Icon(switch (pair.$1) {
                              'samples' => Icons.multiline_chart,
                              'amcsd' => Icons.view_in_ar,
                              'cells' => Icons.grid_on,
                              'references' => Icons.article_outlined,
                              'ima' => Icons.list_alt,
                              _ => Icons.folder_zip_outlined
                            }),
                            title: Text(group(pair.$1)),
                            subtitle: Text(pair.$2),
                            trailing: const Icon(Icons.chevron_right),
                            onTap: pending
                                ? null
                                : () {
                                    update(() {
                                      dataset = pair.$1;
                                    });
                                    _search(advanced: true);
                                  })
                    ]))));
  }

  void _restoreSearch() {
    if (session == null) {
      _show(_Mode.start);
      return;
    }
    query.text = session!['query'] ?? session!['term'];
    dataset = session!['dataset'];
    _show(view.isNotEmpty && _handoff.page==null ? _Mode.site : _Mode.results);
  }

  void _return() {
    if (mode == _Mode.preview) {
      if (parents.isNotEmpty) {
        final row = parents.removeLast();
        _forget(preview?['handle']);
        update(() {
          preview = row;
          note = '';
          error = '';
        });
      } else if (previous == _Mode.basket && queue.isEmpty) {
        _show(basketOrigin);
      } else {
        _show(previous);
      }
    } else if (mode == _Mode.basket) {
      _show(basketOrigin);
    } else {
      _restoreSearch();
    }
  }

  Widget _savedList() {
    if (local.isEmpty)
      return pending
          ? const SizedBox.shrink()
          : Center(
              child: SingleChildScrollView(
                  padding: const EdgeInsets.all(18),
                  child: Column(mainAxisSize: MainAxisSize.min, children: [
                    const Icon(Icons.folder_open, size: 32),
                    const SizedBox(height: 8),
                    Text(localQuery.isEmpty
                        ? t('还没有下载的原件。', 'No downloads yet.')
                        : t('未找到匹配的原件。', 'No matching downloads.')),
                    if (localQuery.isNotEmpty)
                      TextButton(
                          onPressed: () {
                            query.clear();
                            _local();
                          },
                          child: Text(t('查看全部', 'View all')))
                  ])));
    return ListView.separated(
        key: PageStorageKey('rruff-saved-$localQuery'),
        padding: const EdgeInsets.all(10),
        itemCount: local.length + (more ? 1 : 0),
        separatorBuilder: (_, __) => const Divider(height: 1),
        itemBuilder: (c, i) {
          if (i == local.length)
            return TextButton(
                key: const Key('rruff-more-local'),
                onPressed:
                    pending || locked ? null : () => _local(append: true),
                child: Text(t('加载更多', 'More')));
          final row = local[i];
          return ListTile(
              key: ValueKey<String>(row['key']),
              selected: selected == row['key'],
              leading:
                  _compactRows ? null : const Icon(Icons.offline_pin_outlined),
              title: _filename(row),
              subtitle: Tooltip(
                  message: row['path'],
                  child: Text(
                      [_fileInfo(row), row['path']]
                          .where((v) => v != '')
                          .join('\n'),
                      maxLines: _compactRows ? 4 : 6,
                      overflow: TextOverflow.ellipsis)),
              onTap: pending || locked ? null : () => _reopen(row),
              trailing: PopupMenuButton<String>(
                  tooltip: t('管理原件', 'Manage'),
                  enabled: !pending && !locked,
                  onSelected: (op) => _reopen(row, op: op),
                  itemBuilder: (_) => [
                        PopupMenuItem(
                            value: 'open', child: Text(t('打开', 'Open'))),
                        PopupMenuItem(
                            value: 'locate',
                            child: Text(t('重新定位原件', 'Relink original'))),
                        PopupMenuItem(
                            value: 'remove',
                            child: Text(t('仅移除索引', 'Remove index only')))
                      ]));
        });
  }

  // Give MSAA independent parents for the filter/list and the dynamic
  // preview. Otherwise Windows can keep announcing the previous controls
  // after the preview has already painted and replaced its placeholder.
  Widget _pane(String id, Widget child) => Semantics(
      key: Key('rruff-pane-$id'),
      container: true,
      explicitChildNodes: true,
      child: child);

  Widget _filesList() {
    if(_handoff.page!=null)return _publicList(_handoff.page!);
    final s = session;
    if (s == null) return const SizedBox.shrink();
    final blocked = locked || pending || _limited;
    final shown = _filtered(results, filter.text);
    final siteLabel = t('浏览官网记录', 'Official records');
    final description =
        '${group(s["dataset"])} · ${s["term"]} · ${shown.length} / ${results.length}';
    final empty = results.isNotEmpty
        ? t('本次筛选没有匹配项。', 'No matching files in this list.')
        : s['access'] == 'empty'
            ? t('官网未找到匹配记录。请核对编号或修改检索条件。',
                'No matching records reported by RRUFF. Check the ID or revise your search.')
            : t('本页没有匹配的公开附件。可加载更多或浏览官网记录。',
                'No matching public files here. Load more or browse the official records.');
    return Column(children: [
      Padding(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 2),
          child: Row(children: [
            Expanded(
                child: Tooltip(
                    message: description,
                    child: Text(description,
                        maxLines: 2, overflow: TextOverflow.ellipsis))),
            IconButton(
                key: const Key('rruff-site'),
                tooltip: siteLabel,
                onPressed: blocked
                    ? null
                    : () {
                        if (view.isNotEmpty && !dead) {
                          _show(_Mode.site);
                        } else {
                          _openSite(s['url'],manual:true);
                        }
                      },
                icon: const Icon(Icons.public))
          ])),
      if (results.isNotEmpty)
        Padding(
            padding: const EdgeInsets.fromLTRB(12, 0, 12, 4),
            child: TextField(
                key: const Key('rruff-filter'),
                controller: filter,
                maxLength: 160,
                decoration: InputDecoration(
                    counterText: '',
                    isDense: true,
                    prefixIcon: const Icon(Icons.filter_alt_outlined),
                    hintText: t(
                        '按编号、波长或方向筛选', 'Filter by ID, wavelength or direction'),
                    suffixIcon: filter.text.isEmpty
                        ? null
                        : IconButton(
                            icon: const Icon(Icons.clear),
                            tooltip: t('清空筛选', 'Clear filter'),
                            onPressed: () => update(filter.clear))),
                onChanged: (_) {
                  if (pending && !locked) _cancel();
                  update(() {});
                })),
      Expanded(
          child: ListView.builder(
              key: PageStorageKey('rruff-results-${s["session"]}'),
              itemCount:
                  math.max(shown.length, 1) + (s['next'] != null ? 1 : 0),
              itemBuilder: (_, i) {
                if (i == 0 && shown.isEmpty) {
                  return Padding(
                      padding: const EdgeInsets.all(20),
                      child: Text(empty, key: const Key('rruff-empty')));
                }
                if (i >= shown.length)
                  return TextButton(
                      key: const Key('rruff-more'),
                      onPressed: blocked ? null : _nextPage,
                      child: Text(t('加载更多', 'Load more')));
                final row = shown[i];
                final conditions = _fileInfo(row);
                return ListTile(
                    key: ValueKey<String>(row['id']),
                    selected: selected == row['id'],
                    leading: _compactRows
                        ? null
                        : const Icon(Icons.file_present_outlined),
                    title: _filename(row),
                    subtitle: conditions.isEmpty
                        ? null
                        : Text(conditions,
                            maxLines: _compactRows ? 4 : 6,
                            overflow: TextOverflow.ellipsis),
                    trailing: _compactRows
                        ? null
                        : const Icon(Icons.preview_outlined),
                    onTap: blocked ? null : () => _downloadLink(row));
              }))
    ]);
  }

  List<_Data> _filtered(List<_Data> values, String text) {
    if (text.trim().isEmpty) return values;
    final terms = text
        .trim()
        .toLowerCase()
        .replaceAll(RegExp(r'(?<=\d)\s*nm\b'), '')
        .split(RegExp(r'\s+'));
    final expressions = <RegExp>[];
    for (final word in terms) {
      final token = RegExp.escape(word);
      if (RegExp(r'^[rx]\d{6}(-\d+)?$').hasMatch(word)) {
        final suffix = word.contains('-') ? '' : r'(?:-\d+)?';
        expressions.add(RegExp('(?<![a-z0-9])$token$suffix(?![a-z0-9-])'));
      } else if (RegExp(r'^\d{7}$').hasMatch(word)) {
        expressions.add(RegExp('(?<![0-9])$token(?![0-9])'));
      } else if (RegExp(r'^\d+(?:\.\d+)?$').hasMatch(word)) {
        final number = token + (word.contains('.') ? '' : r'(?:\.0+)?');
        expressions.add(
            RegExp(r'(?<![a-z0-9])(?<!\d\.)' + number + r'(?![a-z0-9]|\.\d)'));
      } else if (RegExp(r'^(?:\d{1,3}-\d{3}|c?cw)$').hasMatch(word)) {
        expressions.add(RegExp('(?<![a-z0-9])$token(?![a-z0-9])'));
      } else {
        expressions.add(RegExp(
            word == '堇青石' || word == '菫青石' ? '(?:$token|cordierite)' : token));
      }
    }
    return values.where((row) {
      final hay = '${row["name"]} ${_conditions(row)}'.toLowerCase();
      return expressions.every((p) => p.hasMatch(hay));
    }).toList();
  }

  Widget _basket() {
    return Column(children: [
      Expanded(
          child: queue.isEmpty
              ? Center(child: Text(t('没有待保存的附件。', 'No pending files.')))
              : ListView.separated(
                  padding: const EdgeInsets.all(10),
                  itemCount: queue.length,
                  separatorBuilder: (_, __) => const Divider(height: 1),
                  itemBuilder: (_, i) {
                    final row = queue[i];
                    return ListTile(
                        key: ValueKey<String>(row['handle']),
                        onTap: locked || pending ? null : () => _preview(row),
                        title: _filename(row),
                        subtitle: Text([
                          _fileInfo(row),
                          if (row.containsKey('error')) row['error'],
                          if (row.containsKey('retry'))
                            t('已保存，请重试入库', 'Saved, retry indexing')
                        ].join('\n')),
                        trailing: IconButton(
                            tooltip: t('移出列表', 'Remove'),
                            icon: const Icon(Icons.remove_circle_outline),
                            onPressed: locked || pending
                                ? null
                                : () {
                                    update(() {
                                      queue.removeAt(i);
                                    });
                                    _forget(row['handle']);
                                  }));
                  })),
      Padding(
          padding: const EdgeInsets.all(14),
          child: Wrap(
              spacing: 12,
              runSpacing: 6,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                Text(
                    '${queue.length} / 32  ·  ${_size(queue.fold<int>(0, (n, item) => n + (item["size"] as int)))}'),
                FilledButton.icon(
                    key: const Key('rruff-save-many'),
                    onPressed: locked || pending || queue.isEmpty
                        ? null
                        : () => _save(many: true),
                    icon: const Icon(Icons.drive_folder_upload_outlined),
                    label: Text(t('选择目录并下载', 'Choose a folder and save')))
              ]))
    ]);
  }
}
