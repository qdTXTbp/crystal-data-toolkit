part of 'rruff_dialog.dart';

extension _RruffPreview on _Desk {
  bool _canImport(_Data row, _Data saved) {
    final path = saved['path'], digest = saved['sha256'];
    if (widget.onImport == null ||
        row['details']['origin'] == 'conflict' ||
        path is! String ||
        path.isEmpty ||
        RegExp(r'[\x00-\x1f]').hasMatch(path) ||
        digest is! String ||
        !RegExp(r'^[0-9a-f]{64}$').hasMatch(digest) ||
        digest != row['sha256'] ||
        saved['name'] != row['name'] ||
        saved['dataset'] != row['dataset']) return false;
    final options = compatibleInputs(path);
    return switch (row['details']['kind']) {
      'structure' => options.contains('structure'),
      'spectrum' => options.contains('raman'),
      'table' => options.contains('table'),
      _ => false,
    };
  }

  String _caption(String value) {
    if (!widget.english) return value;
    return const {
          '粉末衍射 · 实验峰表': 'Powder XRD · Experimental peak list',
          '粉末衍射 · 计算谱': 'Powder XRD · Calculated pattern',
          '粉末衍射 · 实验谱': 'Powder XRD · Experimental pattern',
          '粉末衍射 · 来源冲突': 'Powder XRD · Conflicting source labels',
          '粉末衍射 · 未标明实验或计算': 'Powder XRD · Pattern origin unspecified',
          '实验谱与计算谱标识冲突，仅供核对原文，请勿直接用于对照。':
              'Experimental and calculated labels disagree. Check the source before comparison.',
          'AMCSD · DIF 表': 'AMCSD · DIF table',
          'DIF 表 · 来源待核对': 'DIF table · Source unspecified',
          'AMCSD · AMC 晶体数据': 'AMCSD · AMC crystal data',
          '晶胞精修输出': 'Cell refinement report',
          '晶胞精修 · 反射数据': 'Cell refinement · Reflections',
          '数据表': 'Data table',
          '拉曼位移 / cm⁻¹': 'Raman shift / cm⁻¹',
          'X · 未标单位': 'X · Unit unspecified',
          'Y · 未标单位': 'Y · Unit unspecified',
          '原始文本': 'Source text',
          '仅显示前 36 列及每格前 300 个字符，下载保留原文。':
              'Preview limited to 36 columns and 300 characters per cell. Downloads retain all values.',
          '仅预览单元格原值与已缓存的数值，不执行公式或宏。':
              'Only original cell values and cached results are shown. Macros and formulas stay inactive.',
          '缺少原子坐标，仅显示 CIF 原文。': 'No atomic coordinates. Showing CIF text only.',
          '结构超出交互预览范围，已保留晶胞参数和原文。':
              'Large structure. Cell data and CIF text remain available.',
        }[value] ??
        value;
  }

  Future<void> _columns(_Data row) async {
    if (locked || pending || row['dataset'] != 'ima') return;
    final d = row['details'] as _Data;
    final names = (d['columns'] as List).cast<String>();
    final selected = <int>{
      ...(row['selectedColumns'] as List<int>? ??
          List.generate(names.length, (i) => i))
    };
    final query = d['query'] as String;
    final ticket = ++epoch;
    final columns = await _popup<List<int>>((c) => StatefulBuilder(
        builder: (c, redraw) => Dialog(
            insetPadding: const EdgeInsets.all(14),
            child: ConstrainedBox(
                constraints:
                    const BoxConstraints(maxWidth: 560, maxHeight: 640),
                child: Column(children: [
                  Expanded(
                      child: ListView.builder(
                          itemCount: names.length + 1,
                          itemBuilder: (context, i) {
                            if (i == 0)
                              return Padding(
                                  padding:
                                      const EdgeInsets.fromLTRB(18, 14, 18, 4),
                                  child: Column(
                                      crossAxisAlignment:
                                          CrossAxisAlignment.start,
                                      children: [
                                        Text(
                                            t('IMA 选列导出', 'Choose IMA columns'),
                                            style: Theme.of(c)
                                                .textTheme
                                                .titleMedium),
                                        Text(t(
                                            '导出符合当前筛选的全部 ${d["count"]} 条记录。原件保持不变。',
                                            'Export all ${d["count"]} matching records. The original stays unchanged.')),
                                        if (query.isNotEmpty)
                                          Text(t('当前筛选 · $query',
                                              'Active filter · $query')),
                                        Text(
                                            t('UTF-8 CSV 会为可能执行公式的文本补保护单引号。',
                                                'The UTF-8 CSV protects formula-like text with a leading apostrophe.'),
                                            style: Theme.of(c)
                                                .textTheme
                                                .bodySmall),
                                        TextButton(
                                            key: const Key('rruff-columns-all'),
                                            onPressed: () => redraw(() {
                                                  if (selected.length ==
                                                      names.length) {
                                                    selected.clear();
                                                  } else {
                                                    selected.addAll(
                                                        List.generate(
                                                            names.length,
                                                            (i) => i));
                                                  }
                                                }),
                                            child: Text(
                                                selected.length == names.length
                                                    ? t('取消全选', 'Clear all')
                                                    : t('全选', 'Select all')))
                                      ]));
                            final index = i - 1;
                            return CheckboxListTile(
                                key: ValueKey('rruff-column-$index'),
                                value: selected.contains(index),
                                title: Text(
                                    '$i  ${names[index].isEmpty ? t("未命名", "Unnamed") : names[index]}'),
                                onChanged: (value) => redraw(() {
                                      if (value == true) {
                                        selected.add(index);
                                      } else {
                                        selected.remove(index);
                                      }
                                    }));
                          })),
                  Padding(
                      padding: const EdgeInsets.all(10),
                      child: Wrap(spacing: 8, children: [
                        TextButton(
                            onPressed: () => Navigator.pop(c),
                            child: Text(t('取消', 'Cancel'))),
                        FilledButton(
                            key: const Key('rruff-columns-save'),
                            onPressed: selected.isEmpty
                                ? null
                                : () =>
                                    Navigator.pop(c, selected.toList()..sort()),
                            child: Text(t('导出 ${selected.length} 列',
                                'Export ${selected.length} ${selected.length == 1 ? "column" : "columns"}')))
                      ]))
                ])))));
    if (columns == null || !current(ticket) || !identical(row, preview)) return;
    update(() {
      writing = true;
      error = '';
      note = '';
      row['selectedColumns'] = columns;
    });
    try {
      final output = await _call('columns', {
        'handle': row['handle'],
        'sha256': row['sha256'],
        'query': query,
        'columns': columns
      });
      if (!current(ticket)) return;
      final path = output['path'];
      if (output['source_sha256'] != row['sha256'] ||
          path is! String ||
          !path.toLowerCase().endsWith('.csv') ||
          output['size'] is! int ||
          (output['size'] as int) <= 0 ||
          !RegExp(r'^[0-9a-f]{64}$').hasMatch(output['sha256'] ?? '')) {
        throw ApiError(
            t('下载回执与原表不符。', 'Export receipt does not match the source table.'));
      }
      update(() {
        note = t(
            '已导出 ${columns.length} 列，${d["count"]} 条记录 · $path',
            'Exported ${columns.length} ${columns.length == 1 ? "column" : "columns"}, '
                '${d["count"]} ${d["count"] == 1 ? "record" : "records"} · $path');
      });
    } catch (e) {
      if (current(ticket)) _fail(e);
    } finally {
      if (current(ticket))
        update(() {
          writing = false;
        });
    }
  }

  String _conditions(_Data row) {
    final state = row['processing'];
    return [
      row['mineral'],
      row['record'],
      if ((row['amcsd'] ?? '') != '' && row['amcsd'] != row['record'])
        'AMCSD ${row["amcsd"]}',
      row['technique'],
      row['wavelength'],
      row['direction'],
      row['variant'],
      if (state == 'processed')
        t('处理数据', 'Processed')
      else if (state == 'raw')
        t('原始数据', 'Raw'),
      if (row['size'] is num) _size(row['size'])
    ].whereType<String>().where((s) => s.isNotEmpty).join('  ·  ');
  }

  Future<void> _more(_Data row, String action, _Data args) async {
    if (locked || pending) return;
    final ticket = ++epoch;
    update(() {
      pending = true;
      error = '';
      note = '';
    });
    try {
      final value = await _call(action, {..._reference(row), ...args});
      if (!current(ticket)) {
        if (value['handle'] != null) await _release(value['handle']);
        return;
      }
      if (action == 'member' || action == 'segment') {
        _preview(value, child: true);
      } else {
        update(() {
          if (action == 'rows') {
            row['rawRows'] = value;
          } else {
            row['details'] = value;
          }
        });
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

  void _enqueue(_Data row) {
    if (queue.length >= 32) {
      _fail(t('每次可选 32 份附件。', 'Choose up to 32 files.'));
      return;
    }
    if (queue.any((other) => const [
          'sha256',
          'source',
          'dataset',
          'locator',
          'name',
          'record',
          'member',
          'direction',
          'wavelength',
          'processing',
          'technique'
        ].every((key) => other[key] == row[key]))) {
      _fail(t('该附件已在待保存列表。', 'Already in the list.'));
      return;
    }
    update(() {
      queue.add(row);
    });
    _return();
  }

  Widget _showPreview(_Data row) {
    final title = Theme.of(context).textTheme.titleSmall;
    final details = row['details'] as _Data;
    final saved = row['existing'] as _Data?;
    final en = widget.english;
    final waiting = locked || pending;
    final meta = row['metadata'] as Map? ?? {};
    final extra = row['rawRows'] as _Data?;
    final kind = details['kind'];
    final notes = <String>[
      if (details['warning'] != null) _caption(details['warning']),
      if (details['limitedSites'] == true)
        t('仅预览前 500 个原始位点。', 'Showing the first 500 input sites.'),
      for (final code
          in (details['issues'] as List? ?? const []).whereType<String>())
        if (code == 'shared')
          t('重合位点在三维中合并显示。请逐行核对原始位点和占位率。',
              'Coincident sites share a 3D marker. Check each original site and occupancy.')
        else
          crystalIssueText(code, t)
    ];
    final large = MediaQuery.textScalerOf(context).scale(14) > 20;
    final compact = large || MediaQuery.sizeOf(context).width < 580;
    final axes = kind == 'spectrum'
        ? <String, dynamic>{
            ...details,
            'x': _caption(details['x']),
            'y': _caption(details['y'])
          }
        : details;
    final tabs = <String, Widget>{
      if (kind == 'spectrum') ...{
        t('谱图', 'Spectrum'): _Trace(axes, t,
            source: (
              row['source'],
              row['locator'],
              row['member'],
              row['name'],
              row['sha256']
            ),
            title: [
              _conditions(row),
              if (details['label'] != null) _caption(details['label']),
              row['name'],
              'SHA-256  ${row["sha256"]}'
            ].join('  ·  '),
            pinned: comparison,
            onPin: (value) => update(() => comparison = value)),
        t('原始数据', 'Data'): _RawData(
            details: axes,
            raw: extra,
            tr: t,
            fetch: waiting
                ? null
                : (offset) => _more(row, 'rows', {'offset': offset})),
      },
      if (kind == 'pdf') 'PDF': _Document(details['previewPath'], t),
      if (kind == 'image')
        t('照片', 'Image'): InteractiveViewer(
            maxScale: 12,
            child: Center(
                child: Image.memory(base64Decode(details['image']),
                    fit: BoxFit.contain))),
      if (kind == 'structure' && details['geometry'] != null)
        t('三维结构', '3D'): _Crystal(details, en),
      if (kind == 'structure' && details['siteRows'] != null)
        t('原子位点', 'Atom sites'): _Grid([
          ['Label', 'Element', 'x', 'y', 'z', 'Occ.'],
          ...details['siteRows']
        ]),
      if (kind == 'text' && details['labelledRows'] is List)
        t('表格', 'Table'): Column(children: [
          Text(t('按原表头预览前 100 行。完整内容请核对原件。',
              'Up to 100 rows under the source headings. Check the original for all records.')),
          Expanded(child: _Grid(details['labelledRows']))
        ]),
      if (kind == 'table' && details['pageSize'] != null)
        t('表格', 'Table'): _Members(
            details, t, waiting, (op, args) => _more(row, op, args),
            export: row['dataset'] == 'ima' && details['columns'] is List
                ? () => _columns(row)
                : null)
      else if (kind == 'table')
        t('表格', 'Table'): Column(children: [
          if (details['sheets'] != null)
            SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: Row(children: [
                  for (final sheet in (details['sheets'] as List).indexed)
                    Padding(
                        padding: const EdgeInsets.only(right: 6),
                        child: ChoiceChip(
                            label: Text(sheet.$2),
                            selected: sheet.$1 == details['sheet'],
                            onSelected: waiting
                                ? null
                                : (_) =>
                                    _more(row, 'sheet', {'sheet': sheet.$1})))
                ])),
          Text(t('预览前 100 行、36 列，原件保留全部数据。',
              'Preview up to 100 rows × 36 columns. Original is unchanged.')),
          Expanded(child: _Grid(details['rows'])),
        ]),
      if (kind == 'archive' || kind == 'collection')
        t('包内文件', 'Contents'):
            _Members(details, t, waiting, (op, args) => _more(row, op, args)),
      if (details['text'] != null) t('原文', 'Text'): _TextPage(details['text']),
      t('来源与校验', 'Provenance'): _TextPage([
        row['name'],
        _conditions(row),
        if (details['label'] != null) _caption(details['label']),
        ...notes,
        for (final original in (details['readerNotes'] as List? ?? const []))
          '·  $original',
        if (row['dataset'] != null) group(row['dataset']),
        if (kind == 'structure') ...[
          details['formula'] ?? '',
          details['group'] ?? '',
          'a, b, c / Å   ${((details["cellRaw"] ?? details["cell"]) as List).take(3).join(", ")}',
          'α, β, γ / °   ${((details["cellRaw"] ?? details["cell"]) as List).skip(3).join(", ")}',
        ],
        if (row['source'] != null) row['source'],
        if ((row['member'] ?? '') != '') row['member'],
        if (row['checkedAt'] != null) row['checkedAt'],
        'SHA-256  ${row["sha256"]}',
        if (saved != null) saved['path'],
        if (details['width'] != null)
          '${details["width"]} × ${details["height"]} px',
        '',
        for (final pair in meta.entries) '${pair.key}    ${pair.value}'
      ].join('\n')),
    };
    final inQueue = queue.contains(row);
    return DefaultTabController(
        key: ValueKey(row['handle']),
        length: tabs.length,
        child: _minHeight(
            large ? 460 : 310,
            Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              ConstrainedBox(
                  constraints: BoxConstraints(maxHeight: large ? 140 : 112),
                  child: SingleChildScrollView(
                      primary: false,
                      child: Padding(
                          padding: const EdgeInsets.fromLTRB(16, 8, 16, 4),
                          child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                SelectableText(row['name'],
                                    style: title, maxLines: compact ? 1 : 2),
                                Text([
                                  _fileInfo(row),
                                  if (details['label'] != null)
                                    _caption(details['label'])
                                ].where((s) => s != '').join('  ·  ')),
                                if (saved == null)
                                  Text(
                                      row.containsKey('retry')
                                          ? t('已保存，尚未入库',
                                              'Saved, awaiting indexing')
                                          : inQueue
                                              ? t('待保存列表中', 'In pending files')
                                              : t('临时预览，尚未保存',
                                                  'Temporary preview. Unsaved.'),
                                      key: const Key('rruff-temporary'),
                                      style: Theme.of(context)
                                          .textTheme
                                          .bodySmall),
                                if (notes.isNotEmpty)
                                  Text(
                                      notes.length == 1
                                          ? notes.single
                                          : '${notes.first}  ${t("全部提示见“来源与校验”", "Full notes in Provenance")} (${notes.length})',
                                      style: TextStyle(
                                          color: Theme.of(context)
                                              .colorScheme
                                              .error))
                              ])))),
              TabBar(
                  isScrollable: true,
                  tabAlignment: TabAlignment.start,
                  tabs: [
                    for (final name in tabs.keys)
                      Tab(text: name, height: large ? 52 : 36)
                  ]),
              // A focused field or a horizontally scrolled data grid must not
              // implicitly page the outer preview into a different tab.
              Expanded(child: Builder(builder: (context) {
                final controller = DefaultTabController.of(context);
                return ListenableBuilder(
                    listenable: controller,
                    builder: (_, __) {
                      final entry = tabs.entries.elementAt(controller.index);
                      final first = tabs.values.first;
                      if (first is _Crystal || first is _Trace) {
                        // Only the current attachment owns this state. Keep
                        // its viewport while consulting rows or provenance.
                        final sites = first is _Crystal && entry.value is _Grid;
                        final active = controller.index == 0 || sites;
                        return Stack(fit: StackFit.expand, children: [
                          Visibility(
                              visible: active,
                              maintainState: true,
                              child: sites
                                  ? _Crystal(details, en, sites: true)
                                  : first),
                          if (!active)
                            KeyedSubtree(
                                key: ValueKey(entry.key), child: entry.value)
                        ]);
                      }
                      return KeyedSubtree(
                          key: ValueKey(entry.key), child: entry.value);
                    });
              })),
              const Divider(height: 1),
              Padding(
                  padding:
                      const EdgeInsets.symmetric(vertical: 7, horizontal: 12),
                  child: saved != null
                      ? Row(children: [
                          const Icon(Icons.offline_pin_outlined),
                          const SizedBox(width: 8),
                          Expanded(
                              child:
                                  SelectableText(saved['path'], maxLines: 2)),
                          if (_canImport(row, saved))
                            if (compact)
                              IconButton(
                                  key: const Key('rruff-import'),
                                  icon: const Icon(Icons.input),
                                  tooltip: t('导入样品…', 'Import into sample…'),
                                  onPressed: waiting
                                      ? null
                                      : () => _dismiss(toImport: saved))
                            else
                              TextButton.icon(
                                  key: const Key('rruff-import'),
                                  icon: const Icon(Icons.input),
                                  label:
                                      Text(t('导入样品…', 'Import into sample…')),
                                  onPressed: waiting
                                      ? null
                                      : () => _dismiss(toImport: saved)),
                          if (row['offline'] != true)
                            TextButton.icon(
                                key: const Key('rruff-open-saved'),
                                onPressed: waiting
                                    ? null
                                    : () async {
                                        await _local();
                                        if (mounted &&
                                            mode == _Mode.local &&
                                            !pending) await _reopen(saved);
                                      },
                                label: Text(t('打开', 'Open')),
                                icon: const Icon(Icons.folder_open))
                        ])
                      : Wrap(
                          spacing: 10,
                          runSpacing: 4,
                          alignment: WrapAlignment.end,
                          crossAxisAlignment: WrapCrossAlignment.center,
                          children: [
                              if (row.containsKey('retry'))
                                SelectableText(row['retry'], maxLines: 2)
                              else if (!inQueue)
                                if (compact)
                                  IconButton.outlined(
                                      key: const Key('rruff-enqueue'),
                                      tooltip: t('加入待保存', 'Add to list'),
                                      onPressed:
                                          waiting ? null : () => _enqueue(row),
                                      icon: const Icon(Icons.playlist_add))
                                else
                                  OutlinedButton.icon(
                                      key: const Key('rruff-enqueue'),
                                      onPressed:
                                          waiting ? null : () => _enqueue(row),
                                      icon: const Icon(Icons.playlist_add),
                                      label: Text(t('加入待保存', 'Add to list'))),
                              FilledButton.icon(
                                  key: const Key('rruff-save'),
                                  onPressed: waiting ? null : () => _save(),
                                  icon: Icon(row.containsKey('retry')
                                      ? Icons.refresh
                                      : Icons.download),
                                  label: Text(row.containsKey('retry')
                                      ? t('重试入库', 'Retry indexing')
                                      : compact
                                          ? t('保存', 'Save')
                                          : t('选择位置并下载',
                                              'Choose location and save')))
                            ]))
            ])));
  }
}

Widget _minHeight(double height, Widget child) =>
    LayoutBuilder(builder: (_, box) {
      if (box.maxHeight >= height) return child;
      return SingleChildScrollView(
          primary: false, child: SizedBox(height: height, child: child));
    });

class _TextPage extends StatelessWidget {
  const _TextPage(this.body);
  final String body;
  @override
  Widget build(BuildContext context) => SingleChildScrollView(
      padding: const EdgeInsets.all(16),
      child: SelectionArea(
          child: Text(body, style: const TextStyle(height: 1.55))));
}

class _Grid extends StatefulWidget {
  const _Grid(this.rows,
      {super.key,
      this.selected = const {},
      this.focusRow,
      this.links = const {},
      this.locate});
  final List rows;
  final Set<int> selected, links;
  final int? focusRow;
  final ValueChanged<int>? locate;
  @override
  State<_Grid> createState() => _GridState();
}

class _GridState extends State<_Grid> {
  final x = ScrollController(), y = ScrollController();
  final target = GlobalKey();

  @override
  void initState() {
    super.initState();
    if (widget.focusRow != null) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        final cell = target.currentContext;
        if (mounted && cell != null) {
          Scrollable.ensureVisible(cell, alignment: .4);
        }
      });
    }
  }

  @override
  void dispose() {
    x.dispose();
    y.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final width =
        widget.rows.fold<int>(1, (v, r) => math.max(v, (r as List).length));
    return Scrollbar(
        controller: x,
        thumbVisibility: true,
        notificationPredicate: (e) => e.metrics.axis == Axis.horizontal,
        child: SingleChildScrollView(
            controller: x,
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.only(bottom: 14),
            child: Scrollbar(
                controller: y,
                child: SingleChildScrollView(
                    controller: y,
                    child: SelectionArea(
                        child: DataTable(
                            showCheckboxColumn: false,
                            horizontalMargin: 14,
                            columnSpacing: 24,
                            headingRowColor: WidgetStatePropertyAll(
                                cs.surfaceContainerHighest),
                            columns: List.generate(width,
                                (i) => DataColumn(label: Text('${i + 1}'))),
                            rows: [
                          for (final (index, row) in widget.rows.indexed)
                            DataRow(
                                selected: widget.selected.contains(index),
                                onSelectChanged: widget.links.contains(index)
                                    ? (_) => widget.locate?.call(index)
                                    : null,
                                cells: [
                                  for (var i = 0; i < width; i++)
                                    DataCell(Text(
                                        i < row.length ? '${row[i] ?? ''}' : '',
                                        key: i == 0 && index == widget.focusRow
                                            ? target
                                            : null))
                                ])
                        ]))))));
  }
}

class _Members extends StatefulWidget {
  const _Members(this.data, this.tr, this.disabled, this.perform,
      {this.export});
  final VoidCallback? export;
  final _Data data;
  final _Tr tr;
  final bool disabled;
  final void Function(String, _Data) perform;
  @override
  State<_Members> createState() => _MembersState();
}

class _MembersState extends State<_Members> {
  late final q = TextEditingController(text: widget.data['query'] ?? '');
  @override
  void dispose() {
    q.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final d = widget.data,
        t = widget.tr,
        segments = d['kind'] == 'collection',
        table = d['kind'] == 'table',
        busy = widget.disabled;
    final items = (d['members'] ?? const []) as List;
    final skip = d['offset'] as int;
    final int pageSize = d['pageSize'] ?? 80;
    void load(int offset, {bool filter = false}) => widget.perform(
        table
            ? 'table'
            : segments
                ? 'segments'
                : 'members',
        {'query': filter ? q.text : (d['query'] ?? ''), 'offset': offset});
    return _minHeight(
        240,
        Column(children: [
          Padding(
              padding: const EdgeInsets.all(7),
              child: Row(children: [
                Expanded(
                    child: TextField(
                        key: const Key('rruff-member-filter'),
                        controller: q,
                        enabled: !busy,
                        maxLength: 160,
                        decoration: InputDecoration(
                            counterText: '',
                            isDense: true,
                            hintText: t('按名称或编号筛选', 'Filter by name or ID')),
                        onSubmitted: (_) => load(0, filter: true))),
                IconButton(
                    tooltip: t('筛选', 'Filter'),
                    onPressed: busy ? null : () => load(0, filter: true),
                    icon: const Icon(Icons.search))
              ])),
          Row(mainAxisAlignment: MainAxisAlignment.center, children: [
            Flexible(
                child: Text('${d["count"]} / ${d["total"]}',
                    maxLines: 1, overflow: TextOverflow.ellipsis)),
            IconButton(
                key: const Key('rruff-member-previous'),
                tooltip: t('上一页', 'Previous'),
                onPressed: busy || skip < 1
                    ? null
                    : () => load(math.max(0, skip - pageSize)),
                icon: const Icon(Icons.chevron_left)),
            Text('${skip ~/ pageSize + 1}'),
            IconButton(
                key: const Key('rruff-member-next'),
                tooltip: t('下一页', 'Next'),
                onPressed:
                    busy || d['next'] == null ? null : () => load(d['next']),
                icon: const Icon(Icons.chevron_right)),
            if (widget.export != null)
              IconButton(
                  key: const Key('rruff-columns'),
                  tooltip: t('选择列并导出 CSV', 'Select columns and export CSV'),
                  onPressed: busy || d['count'] == 0 ? null : widget.export,
                  icon: const Icon(Icons.view_column_outlined)),
          ]),
          Expanded(
              child: d['count'] == 0
                  ? Center(child: Text(t('未找到匹配的条目。', 'No matching entries.')))
                  : table
                      ? _Grid(d['rows'], key: ValueKey((d['query'], skip)))
                      : ListView.builder(
                          key: PageStorageKey((d['query'], skip)),
                          itemCount: items.length,
                          itemBuilder: (_, i) {
                            final v = items[i];
                            return ListTile(
                                dense: true,
                                key: ValueKey('rruff-member-${v["index"]}'),
                                title: Text(v['name']),
                                subtitle: Text(_size(v['size'])),
                                onTap: busy
                                    ? null
                                    : () => widget.perform(
                                        segments ? 'segment' : 'member',
                                        {'index': v['index']}));
                          }))
        ]));
  }
}

class _Document extends StatefulWidget {
  const _Document(this.path, this.tr);
  final String path;
  final _Tr tr;
  @override
  State<_Document> createState() => _DocumentState();
}

class _DocumentState extends State<_Document> {
  int page = 0, pages = 0, revision = 0;
  Uint8List? png;
  bool loading = true;
  @override
  void initState() {
    super.initState();
    _read(0);
  }

  @override
  void didUpdateWidget(_Document oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.path != widget.path) _read(page);
  }

  Future<void> _read(int i) async {
    final r = ++revision;
    setState(() {
      loading = true;
      png = null;
      page = i;
    });
    try {
      final result = await _bridge.invokeMapMethod<String, dynamic>(
          'pdf', {'path': widget.path, 'page': i});
      if (mounted && revision == r && result != null)
        setState(() {
          pages = result['pages'];
          png = result['png'];
        });
    } on PlatformException {
      /* A locked or unsupported PDF is still a file. */
    } on MissingPluginException {
      /* Offline rendering is available on Windows. */
    } finally {
      if (mounted && revision == r)
        setState(() {
          loading = false;
        });
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = widget.tr;
    return Column(children: [
      Row(mainAxisAlignment: MainAxisAlignment.center, children: [
        IconButton(
            onPressed: loading || page < 1 ? null : () => _read(page - 1),
            icon: const Icon(Icons.chevron_left),
            tooltip: t('上一页', 'Previous')),
        Text(pages == 0 ? 'PDF' : '${page + 1} / $pages'),
        IconButton(
            onPressed:
                loading || page >= pages - 1 ? null : () => _read(page + 1),
            icon: const Icon(Icons.chevron_right),
            tooltip: t('下一页', 'Next'))
      ]),
      Expanded(
          child: loading
              ? const Center(child: CircularProgressIndicator())
              : png == null
                  ? Center(
                      child: TextButton(
                          onPressed: () => _read(page),
                          child: Text(
                              t('此页无法显示，点击重试', 'Cannot display page. Retry'))))
                  : InteractiveViewer(
                      key: ValueKey(page),
                      maxScale: 8,
                      child: Center(
                          child: Image.memory(png!, fit: BoxFit.contain))))
    ]);
  }
}

class _Crystal extends StatefulWidget {
  const _Crystal(this.data, this.en, {this.sites = false});
  final _Data data;
  final bool en, sites;
  @override
  State<_Crystal> createState() => _CrystalState();
}

class _CrystalState extends State<_Crystal> {
  late final model = StructGeometry.fromJson(widget.data['geometry']);
  late final ruler =
      CrystalMeasure((query) async => measureSnapshot(model, query));
  final camera = InteractiveCamera3();
  final keys = FocusNode();
  final undone = <int>[];
  // source_site is one-based. Expanded and translated sites must not be
  // equated with a CIF row by label, element, or position on the screen.
  late final Map<int, Set<int>> equivalents = _equivalents();
  late final sources = {
    for (final link in equivalents.entries)
      for (final index in link.value) index: link.key
  };
  int? highlighted;
  StructureFocus? inspect;
  bool polys = false;

  Map<int, Set<int>> _equivalents() {
    final atoms = widget.data['geometry']['atoms'] as List;
    final count = (widget.data['siteRows'] as List?)?.length ?? 0;
    final links = <int, Set<int>>{};
    for (var i = 0; i < model.pointCount; i++) {
      final index = model.isImage(i) ? model.imageAt(i).source : i;
      final source = atoms[index]['source_site'];
      if (source is int && source > 0 && source <= count) {
        (links[source] ??= <int>{}).add(i);
      }
    }
    return links;
  }

  void _pick(int index) {
    keys.requestFocus();
    highlighted = null;
    inspect = null;
    undone.clear();
    ruler.pick(index, model);
  }

  void _history(bool undo) {
    if (undo ? ruler.order.isEmpty : undone.isEmpty) return;
    highlighted = null;
    inspect = null;
    if (undo) undone.add(ruler.order.last);
    ruler.pick(undo ? ruler.order.last : undone.removeLast(), model);
  }

  @override
  void dispose() {
    keys.dispose();
    ruler.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final d = widget.data, cell = (d['cellRaw'] ?? d['cell']) as List;
    final tok =
        Theme.of(context).brightness == Brightness.dark ? Tok.dark : Tok.light;
    String t(String zh, String en) => widget.en ? en : zh;
    final tabs = DefaultTabController.of(context);
    if (widget.sites) {
      final selected =
          ruler.order.map((i) => sources[i]).whereType<int>().toSet();
      final position = highlighted ?? selected.lastOrNull;
      return _Grid([
        ['Label', 'Element', 'x', 'y', 'z', 'Occ.'],
        ...d['siteRows']
      ], selected: {
        ...selected,
        if (highlighted != null) highlighted!
      }, focusRow: position, links: equivalents.keys.toSet(), locate: (i) {
        highlighted = i;
        inspect = null;
        tabs.animateTo(0);
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted && !widget.sites) keys.requestFocus();
        });
      });
    }
    return EditHistoryKeys(
        focusNode: keys,
        onHistory: _history,
        child: ListenableBuilder(
            listenable: ruler,
            builder: (context, _) => _minHeight(
                MediaQuery.textScalerOf(context).scale(14) > 20 ? 460 : 270,
                Column(children: [
                  ConstrainedBox(
                      constraints: const BoxConstraints(maxHeight: 120),
                      child: SingleChildScrollView(
                          primary: false,
                          child: Padding(
                              padding: const EdgeInsets.fromLTRB(10, 4, 10, 3),
                              child: Row(children: [
                                Expanded(
                                    child: SelectableText([
                                  d['formula'],
                                  d['group'],
                                  'a, b, c  ${cell.take(3).join(", ")} Å',
                                  'α, β, γ  ${cell.skip(3).join(", ")}°',
                                  '${d["sites"]} ${t("个位点", "sites")} / ${model.atoms.length} ${t("个展开原子", "expanded atoms")}'
                                ]
                                        .where((v) => v != null && v != '')
                                        .join('  ·  '))),
                                if (model.polys.isNotEmpty)
                                  IconButton(
                                      isSelected: polys,
                                      tooltip: t('配位多面体', 'Polyhedra'),
                                      onPressed: () {
                                        setState(() {
                                          polys = !polys;
                                          inspect = null;
                                        });
                                      },
                                      icon:
                                          const Icon(Icons.category_outlined)),
                                IconButton(
                                    tooltip: t('切换平移或旋转', 'Pan or rotate'),
                                    isSelected: camera.panMode,
                                    onPressed: () => setState(() {
                                          camera.panMode = !camera.panMode;
                                        }),
                                    icon: Icon(camera.panMode
                                        ? Icons.pan_tool_outlined
                                        : Icons.threesixty)),
                                IconButton(
                                    tooltip: t('重置视图', 'Reset view'),
                                    onPressed: () => setState(camera.reset),
                                    icon:
                                        const Icon(Icons.center_focus_strong)),
                              ])))),
                  Expanded(
                      child: ColoredBox(
                          color: tok.canvas,
                          child: LayoutBuilder(
                              builder: (ctx, box) => Struct3View(
                                  key: const Key('rruff-crystal'),
                                  geometry: model,
                                  camera: camera,
                                  style: polys
                                      ? StructStyle.polyhedra
                                      : StructStyle.ballStick,
                                  selected: ruler.order.toSet(),
                                  highlight: inspect?.points ??
                                      equivalents[highlighted],
                                  order: ruler.order,
                                  onPick: _pick,
                                  onBond: (i) => setState(() {
                                        highlighted = null;
                                        inspect = inspect?.poly == false &&
                                                inspect?.index == i
                                            ? null
                                            : StructureFocus.bond(
                                                model, i, widget.en);
                                      }),
                                  onPoly: (i) => setState(() {
                                        highlighted = null;
                                        inspect = inspect?.poly == true &&
                                                inspect?.index == i
                                            ? null
                                            : StructureFocus.polyhedron(
                                                model, i, widget.en);
                                      }),
                                  onReset: () => setState(camera.reset),
                                  onDrag: (x, y) => setState(() =>
                                      camera.dragViewport(box.biggest, x, y)),
                                  onWheel: (dy) =>
                                      setState(() => camera.wheel(dy)))))),
                  ConstrainedBox(
                      constraints: const BoxConstraints(maxHeight: 140),
                      child: SingleChildScrollView(
                          primary: false,
                          child: CrystalMeasureBar(
                              measure: ruler,
                              tok: tok,
                              english: widget.en,
                              focusLabel: inspect?.caption,
                              onLocate: d['siteRows'] == null
                                  ? null
                                  : () => tabs.animateTo(1),
                              onClear: () {
                                highlighted = null;
                                inspect = null;
                                undone.clear();
                                ruler.reset();
                              },
                              onUndo: () => _history(true))))
                ]))));
  }
}

class _RawData extends StatelessWidget {
  const _RawData(
      {required this.details,
      required this.raw,
      required this.tr,
      required this.fetch});
  final _Data details;
  final _Data? raw;
  final _Tr tr;
  final void Function(int)? fetch;
  @override
  Widget build(BuildContext context) {
    final v = raw ?? details['rawRows'] as _Data?;
    if (v == null)
      return Center(
          child: TextButton(
              onPressed: fetch == null ? null : () => fetch!(0),
              child: Text(tr('查看全分辨率数据', 'View full-resolution data'))));
    final int offset = v['offset'], n = details['count'];
    final rows = v['rows'] as List;
    return _minHeight(
        170,
        Column(children: [
          Row(mainAxisAlignment: MainAxisAlignment.center, children: [
            IconButton(
                tooltip: tr('第一页', 'First'),
                onPressed:
                    offset == 0 || fetch == null ? null : () => fetch!(0),
                icon: const Icon(Icons.first_page)),
            IconButton(
                tooltip: tr('上一页', 'Previous'),
                onPressed: offset == 0 || fetch == null
                    ? null
                    : () => fetch!(math.max(0, offset - 100)),
                icon: const Icon(Icons.chevron_left)),
            Flexible(
                child: Text('${offset + 1}–${offset + rows.length} / $n',
                    maxLines: 1, overflow: TextOverflow.ellipsis)),
            IconButton(
                tooltip: tr('下一页', 'Next'),
                onPressed: v['next'] == null || fetch == null
                    ? null
                    : () => fetch!(v['next']),
                icon: const Icon(Icons.chevron_right)),
            IconButton(
                tooltip: tr('末页', 'Last'),
                onPressed: v['next'] == null || fetch == null
                    ? null
                    : () => fetch!(((n - 1) ~/ 100) * 100),
                icon: const Icon(Icons.last_page)),
          ]),
          Expanded(
              child: _Grid([
            ['#', details['x'], details['y']],
            for (final r in rows.indexed) [offset + r.$1 + 1, ...r.$2]
          ], key: ValueKey(offset)))
        ]));
  }
}

/// Only a display envelope lives for the lifetime of this dialog. No paths,
/// leases or save handles survive switching to a different attachment.
class _SpectrumPin {
  const _SpectrumPin(this.source, this.title, this.axis, this.wavelength,
      this.pts, this.limits, this.y, this.count);
  final Object source;
  final String title, axis, wavelength, y;
  final List<Offset> pts;
  final List<double> limits;
  final int count;
}

class _Trace extends StatefulWidget {
  const _Trace(this.data, this.tr,
      {required this.source,
      required this.title,
      required this.pinned,
      required this.onPin});
  final _Data data;
  final _Tr tr;
  final Object source;
  final String title;
  final _SpectrumPin? pinned;
  final ValueChanged<_SpectrumPin?> onPin;
  @override
  State<_Trace> createState() => _TraceState();
}

class _TraceState extends State<_Trace> {
  RangeValues range = const RangeValues(0, 1);
  int? selected;
  final _slider = DragGuard();
  bool _cancelled = false;

  @override
  void dispose() {
    _slider.end();
    super.dispose();
  }

  void _reset() {
    _slider.end();
    setState(() {
      range = const RangeValues(0, 1);
      selected = null;
    });
  }

  late final pts = [
    for (final p in widget.data['points'])
      Offset((p[0] as num).toDouble(), (p[1] as num).toDouble())
  ];
  late final limits = (widget.data['bounds'] as List)
      .map((v) => (v as num).toDouble())
      .toList();
  @override
  Widget build(BuildContext context) {
    final d = widget.data, t = widget.tr, cs = Theme.of(context).colorScheme;
    final asc = pts.first.dx <= pts.last.dx;
    final pin = widget.pinned, info = d['comparison'] as Map?;
    final same = pin?.source == widget.source;
    final issue = pin == null || same
        ? null
        : info == null || pin.axis != info['axis']
            ? t('来源或横轴单位不明或不一致，不能共用横轴。',
                'Source or X units missing or incompatible.')
            : pin.wavelength != info['wavelengthA']
                ? t('波长不一致，未叠加。', 'Wavelengths differ. Comparison unavailable.')
                : pin.limits[0] >= limits[2] || pin.limits[2] <= limits[0]
                    ? t('横轴范围没有重合。', 'No overlap in the X ranges.')
                    : null;
    final ref = issue == null && !same ? pin : null;
    final start = ref == null ? limits[0] : math.min(limits[0], ref.limits[0]);
    final end = ref == null ? limits[2] : math.max(limits[2], ref.limits[2]);
    final width = end - start;
    final lo = start + width * range.start, hi = start + width * range.end;
    final active = selected == null ? null : pts[selected!];
    final view =
        _TracePainter(pts, lo, hi, limits[1], limits[3], asc, cs, active);
    final large = MediaQuery.textScalerOf(context).scale(14) > 20;
    return _minHeight(
        (large ? 330.0 : 190.0) +
            (ref == null
                ? 0
                : large
                    ? 245
                    : 135),
        Padding(
            padding: const EdgeInsets.symmetric(horizontal: 15, vertical: 4),
            child: Column(children: [
              ConstrainedBox(
                  constraints: BoxConstraints(maxHeight: large ? 105 : 65),
                  child: SingleChildScrollView(
                      primary: false,
                      child: Wrap(runSpacing: 2, spacing: 18, children: [
                        Text('${d["y"]}   ${limits[1]} … ${limits[3]}'),
                        Text(
                            '${d["count"]} ${t("点", "points")}${pts.length == d["count"] ? "" : t(" · 预览抽稀", " · reduced preview")}'),
                        if (active != null)
                          Text('X  ${active.dx}    Y  ${active.dy}',
                              style: TextStyle(
                                  color: cs.primary,
                                  fontWeight: FontWeight.bold)),
                        if (same)
                          Text(t('已固定。返回并打开另一条谱图。',
                              'Pinned. Go back and open another spectrum.')),
                        if (issue != null)
                          Text(issue, style: TextStyle(color: cs.error)),
                      ]))),
              Expanded(child: LayoutBuilder(builder: (_, box) {
                final size = box.biggest;
                void select(Offset local) {
                  var nearest = double.infinity;
                  int? index;
                  for (var i = 0; i < pts.length; i++) {
                    if (pts[i].dx < lo || pts[i].dx > hi) continue;
                    final dist =
                        (view.place(pts[i], size) - local).distanceSquared;
                    if (dist < nearest) {
                      index = i;
                      nearest = dist;
                    }
                  }
                  if (index != selected)
                    setState(() {
                      selected = index;
                    });
                }

                return MouseRegion(
                    cursor: SystemMouseCursors.precise,
                    onHover: (event) => select(event.localPosition),
                    child: GestureDetector(
                        behavior: HitTestBehavior.opaque,
                        onTapDown: (event) => select(event.localPosition),
                        onDoubleTap: _reset,
                        child: CustomPaint(
                            key: const Key('rruff-trace'),
                            size: size,
                            painter: view)));
              })),
              if (ref != null) ...[
                Tooltip(
                    message: ref.title,
                    child: Text(
                        '${t("对照 · 独立纵轴", "Reference · separate Y")}  ${ref.y}  ${ref.limits[1]} … ${ref.limits[3]}'
                        '${ref.count > ref.pts.length ? t(" · 预览抽稀", " · reduced") : ""}',
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis)),
                Text(ref.title, maxLines: 1, overflow: TextOverflow.ellipsis),
                Expanded(
                    child: GestureDetector(
                        behavior: HitTestBehavior.opaque,
                        onDoubleTap: _reset,
                        child: CustomPaint(
                            key: const Key('rruff-reference-trace'),
                            size: Size.infinite,
                            painter: _TracePainter(ref.pts, lo, hi,
                                ref.limits[1], ref.limits[3], asc, cs, null)))),
              ],
              Row(children: [
                Expanded(
                    child: Text((asc ? lo : hi).toStringAsPrecision(6),
                        maxLines: 1, overflow: TextOverflow.ellipsis)),
                Expanded(
                    flex: 2,
                    child: Text(d['x'],
                        textAlign: TextAlign.center,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis)),
                Expanded(
                    child: Text((asc ? hi : lo).toStringAsPrecision(6),
                        textAlign: TextAlign.end,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis))
              ]),
              Row(children: [
                Expanded(
                    child: Directionality(
                        textDirection:
                            asc ? TextDirection.ltr : TextDirection.rtl,
                        child: RangeSlider(
                            values: range,
                            onChangeStart: (before) {
                              _cancelled = false;
                              _slider.begin(context, () {
                                _cancelled = true;
                                setState(() => range = before);
                              });
                            },
                            onChangeEnd: (_) => _slider.end(),
                            onChanged: width == 0
                                ? null
                                : (v) {
                                    if (!_cancelled && v.end - v.start > .001)
                                      setState(() {
                                        range = v;
                                        selected = null;
                                      });
                                  }))),
                if (pin != null || info != null && width > 0)
                  IconButton(
                      key: const Key('rruff-pin-trace'),
                      tooltip: pin == null
                          ? t('固定为对照谱', 'Pin as reference')
                          : t('移除对照谱', 'Unpin reference'),
                      icon: Icon(pin == null
                          ? Icons.compare_arrows
                          : Icons.layers_clear_outlined),
                      onPressed: () {
                        _reset();
                        widget.onPin(pin != null
                            ? null
                            : _SpectrumPin(
                                widget.source,
                                widget.title,
                                info!['axis'],
                                info['wavelengthA'],
                                pts,
                                limits,
                                d['y'],
                                d['count']));
                      }),
                IconButton(
                    tooltip: t('显示全谱', 'Full range'),
                    onPressed: _reset,
                    icon: const Icon(Icons.fit_screen_outlined))
              ])
            ])));
  }
}

class _TracePainter extends CustomPainter {
  _TracePainter(this.pts, this.lo, this.hi, this.y0, this.y1, this.asc, this.cs,
      this.active);
  final List<Offset> pts;
  final double lo, hi, y0, y1;
  final bool asc;
  final ColorScheme cs;
  final Offset? active;
  Offset place(Offset p, Size sz) {
    final fx = lo == hi ? 0.5 : (p.dx - lo) / (hi - lo),
        fy = y0 == y1 ? 0.5 : (p.dy - y0) / (y1 - y0);
    return Offset(6 + (asc ? fx : 1 - fx) * math.max(0, sz.width - 12),
        6 + (1 - fy) * math.max(0, sz.height - 12));
  }

  @override
  void paint(Canvas canvas, Size size) {
    if (size.width < 14 || size.height < 14) return;
    canvas.save();
    canvas.clipRect(Offset.zero & size);
    final grid = Paint()..color = cs.outlineVariant;
    for (var i = 0; i <= 4; i++) {
      final y = 6 + (size.height - 12) * i / 4;
      canvas.drawLine(Offset(6, y), Offset(size.width - 6, y), grid);
    }
    canvas.drawLine(const Offset(6, 6), Offset(6, size.height - 6),
        grid..color = cs.outline);
    final line = Path()
      ..addPolygon([for (final p in pts) place(p, size)], false);
    canvas.drawPath(
        line,
        Paint()
          ..style = PaintingStyle.stroke
          ..isAntiAlias = true
          ..strokeWidth = 1.6
          ..color = cs.primary);
    if (active != null) {
      final p = place(active!, size);
      canvas.drawLine(Offset(p.dx, 6), Offset(p.dx, size.height - 6), grid);
      canvas.drawCircle(p, 4, Paint()..color = cs.primary);
    }
    canvas.restore();
  }

  @override
  bool shouldRepaint(_TracePainter old) =>
      old.pts != pts ||
      lo != old.lo ||
      hi != old.hi ||
      active != old.active ||
      cs != old.cs;
}
