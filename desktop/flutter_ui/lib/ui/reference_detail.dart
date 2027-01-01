part of 'reference_desk.dart';

extension _Detail on _ReferenceDeskState {
  String? _downloadId(_Row item) {
    if (item['kind'] != 'package' || item['source'] != 'rruff') return null;
    final fields = item['fields'];
    if (fields is! Map ||
        !const {'samples', 'amcsd', 'ima', 'references', 'cells', 'packs'}
            .contains(fields['数据集'])) return null;
    return RegExp(r'^download-([a-f0-9]{32})$').firstMatch(item['id']?.toString() ?? '')?[1];
  }

  String? _packageMember(_Row item) {
    final id = item['id'];
    return item['kind']=='package' && item['source']=='rruff' && id is String &&
        RegExp(r'^pack-[a-f0-9]{16}-[0-9]{1,7}-[a-f0-9]{64}$').hasMatch(id) ? id : null;
  }

  Future<void> _recent() async {
    final next = await showDialog<_Row>(
        context: context,
        builder: (ctx) => AlertDialog(
                title: Text(t('本次浏览', 'Read this session')),
                content: SizedBox(
                    width: 560,
                    height: MediaQuery.sizeOf(ctx).height * .52,
                    child: ListView(children: [
                      for (final item in _history)
                        ListTile(
                            leading: Icon(_kindIcon(item)),
                            title: Text(item['title']),
                            subtitle: Text(_sourceName(item['source'])),
                            onTap: () => Navigator.pop(ctx, item))
                    ])),
                actions: [
                  TextButton(
                      onPressed: () {
                        _refresh(_history.clear);
                        Navigator.pop(ctx);
                      },
                      child: Text(t('清空记录', 'Clear history'))),
                  TextButton(
                      onPressed: () => Navigator.pop(ctx),
                      child: Text(t('关闭', 'Close'))),
                ]));
    if (mounted && next != null) await _read(next);
  }

  Widget _field(String label, String value) => Padding(
      padding: const EdgeInsets.only(top: 10),
      child: Builder(builder: (ctx) {
        final title = Text(label,
            style: Theme.of(ctx)
                .textTheme
                .bodySmall
                ?.copyWith(color: colors.onSurfaceVariant));
        final digest = label == 'SHA-256';
        final data = SelectableText(value,
            style: digest
                ? const TextStyle(
                    fontSize: 12, fontFamily: 'Consolas', height: 1.45)
                : null);
        if (digest || MediaQuery.sizeOf(ctx).width < 520)
          return Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [title, data]);
        return Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          SizedBox(width: 128, child: title),
          const SizedBox(width: 8),
          Expanded(child: data)
        ]);
      }));

  void _remember(_Row item) => _refresh(() {
        _history.removeWhere((row) => row['key'] == item['key']);
        _history.insert(0, item);
        if (_history.length > 50) _history.removeLast();
      });

  String _lookupTerm(_Row item) =>
      item['fields']['DOI']?.toString() ??
      (item['kind'] == 'mineral'
          ? (item['title'] as String).split(' · ').last
          : current.query);

  Future<void> _read(_Row item) async {
    final page = current;
    _remember(item);
    bool turning = false;
    final next = await showDialog<String>(
        context: context,
        builder: (ctx) => StatefulBuilder(builder: (ctx, update) {
              final shown = item;
              final kind = shown['kind'] as String;
              final id = shown['source'] as String;
              final source = _sources[id];
              final fields = shown['fields'] as Map;
              final bands = (shown['bands'] as List?)?.cast<num>() ?? [];
              final title = shown['title'] as String;
              final external = kind == 'online';
              final downloadable =
                  external && (shown['format'] as String).isNotEmpty;
              final term = _lookupTerm(shown);
              final index =
                  page.rows.indexWhere((e) => e['key'] == shown['key']);
              final back = index > 0;
              final forward = index >= 0 &&
                  (index + 1 < page.rows.length || page.next != null);
              Future<void> move(int delta) async {
                if (turning ||
                    !identical(item, shown) ||
                    !ctx.mounted ||
                    (delta < 0 ? !back : !forward)) return;
                final dest = index + delta;
                if (dest >= page.rows.length) {
                  // Only local feeds have pagination. Never repeat an external
                  // search, or open a website, when swiping a card.
                  if (online || page.loading) return;
                  update(() => turning = true);
                  await _fetch(page, more: true);
                  if (!ctx.mounted || !mounted) return;
                  update(() => turning = false);
                }
                if (page != current ||
                    index >= page.rows.length ||
                    page.rows[index]['key'] != shown['key'] ||
                    dest >= page.rows.length) return;
                update(() => item = page.rows[dest]);
                _remember(item);
              }

              final card = AlertDialog(
                  key: ValueKey(shown['key']),
                  scrollable: true,
                  insetPadding: const EdgeInsets.all(12),
                  title: Row(children: [
                    Icon(_kindIcon(item), color: colors.primary),
                    const SizedBox(width: 9),
                    Expanded(
                        child: Text(_sourceName(id),
                            style: Theme.of(context).textTheme.titleSmall)),
                    IconButton(
                        tooltip: item['saved'] == true
                            ? t('取消收藏', 'Remove bookmark')
                            : t('收藏', 'Bookmark'),
                        icon: Icon(item['saved'] == true
                            ? Icons.bookmark
                            : Icons.bookmark_outline),
                        onPressed: () async {
                          await _favorite(shown);
                          if (ctx.mounted) update(() {});
                        }),
                    IconButton(
                        key: const Key('ref-detail-close'),
                        tooltip: t('关闭', 'Close'),
                        onPressed: () => Navigator.pop(ctx),
                        icon: const Icon(Icons.close)),
                  ]),
                  content: SizedBox(
                      width: 640,
                      child: Column(
                          mainAxisSize: MainAxisSize.min,
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            if (index >= 0 &&
                                (back || forward || page.rows.length > 1))
                              Padding(
                                  padding: const EdgeInsets.only(bottom: 8),
                                  child: Row(children: [
                                    IconButton(
                                        key: const Key('ref-detail-previous'),
                                        tooltip: t(
                                            '上一条 · Alt+←', 'Previous · Alt+←'),
                                        icon: const Icon(Icons.chevron_left),
                                        onPressed: !turning && back
                                            ? () => move(-1)
                                            : null),
                                    Expanded(
                                        child: Center(
                                            child: Text(
                                                t('第 ${index + 1} 条',
                                                    'Item ${index + 1}'),
                                                style: Theme.of(ctx)
                                                    .textTheme
                                                    .labelMedium))),
                                    IconButton(
                                        key: const Key('ref-detail-next'),
                                        tooltip:
                                            t('下一条 · Alt+→', 'Next · Alt+→'),
                                        icon: turning
                                            ? const SizedBox.square(
                                                dimension: 17,
                                                child:
                                                    CircularProgressIndicator(
                                                        strokeWidth: 2))
                                            : const Icon(Icons.chevron_right),
                                        onPressed: !turning && forward
                                            ? () => move(1)
                                            : null),
                                  ])),
                            if (page.problem != null &&
                                page.next != null &&
                                index + 1 == page.rows.length)
                              Text(page.problem!,
                                  style: TextStyle(color: colors.error)),
                            SelectableText(title,
                                style: Theme.of(context)
                                    .textTheme
                                    .titleLarge
                                    ?.copyWith(fontWeight: FontWeight.w600)),
                            const SizedBox(height: 12),
                            if ((item['summary'] as String).isNotEmpty)
                              SelectableText(item['summary'],
                                  style: Theme.of(context)
                                      .textTheme
                                      .bodyLarge
                                      ?.copyWith(height: 1.6)),
                            if (bands.isNotEmpty) _marks(bands, item['unit']),
                            const Divider(height: 20),
                            if (external)
                              _field(t('记录编号', 'Record ID'), item['id']),
                            for (final field in fields.entries)
                              if (field.value.toString().isNotEmpty)
                                _field(field.key, field.value.toString()),
                            if (item['savedAt'] != null)
                              _field(t('收藏时间', 'Saved'), item['savedAt']),
                            if (source != null) ...[
                              const Divider(height: 24),
                              Text(_access(source),
                                  style:
                                      Theme.of(context).textTheme.labelMedium),
                              SelectableText(item['url'] ?? source['url'],
                                  style: Theme.of(context)
                                      .textTheme
                                      .bodySmall
                                      ?.copyWith(color: colors.primary)),
                            ],
                            if (fields['DOI'] != null)
                              TextButton.icon(
                                  icon: const Icon(Icons.copy, size: 16),
                                  label: const Text('DOI'),
                                  onPressed: () async {
                                    try {
                                      await Clipboard.setData(
                                          ClipboardData(text: fields['DOI']));
                                    } catch (_) {
                                      _message(t('请选中 DOI 手动复制。',
                                          'Select and copy the DOI.'));
                                    }
                                  }),
                          ])),
                  actions: [
                    if (kind == 'guide')
                      TextButton.icon(
                          onPressed: () => Navigator.pop(ctx, 'courses'),
                          icon: const Icon(Icons.school_outlined),
                          label: Text(t('实操课程', 'Hands-on courses'))),
                    if (_downloadId(shown) != null)
                      TextButton.icon(
                          key: const Key('ref-open-rruff-original'),
                          onPressed: () => Navigator.pop(ctx, 'original'),
                          icon: const Icon(Icons.offline_pin_outlined),
                          label: Text(t('打开原件', 'Open original')))
                    else if (_packageMember(shown) != null)
                      TextButton.icon(
                          key: const Key('ref-open-rruff-member'),
                          onPressed: () => Navigator.pop(ctx, 'member'),
                          icon: const Icon(Icons.preview_outlined),
                          label: Text(t('预览包内原件', 'Preview package file')))
                    else if (kind == 'package')
                      TextButton.icon(
                          onPressed: () => Navigator.pop(ctx, 'package'),
                          icon: const Icon(Icons.folder_copy_outlined),
                          label: Text(t('打开参考谱库', 'Open spectrum library'))),
                    if (kind == 'mineral') ...[
                      TextButton.icon(
                          onPressed: () => Navigator.pop(ctx, 'rruff'),
                          icon: const Icon(Icons.graphic_eq),
                          label: Text(t('查 RRUFF', 'Find in RRUFF'))),
                      if (_sources.containsKey('cod'))
                        FilledButton.icon(
                            key: const Key('ref-detail-cod'),
                            onPressed: () => Navigator.pop(ctx, 'cod'),
                            icon: const Icon(Icons.view_in_ar_outlined),
                            label: Text(t('查晶体结构', 'Find structures'))),
                    ],
                    if (source != null)
                      TextButton.icon(
                          key: const Key('ref-detail-reader'),
                          onPressed: () async {
                            if (_rruffSource(source) && !external) {
                              await _rruff(term: term, dataset: source['id'] == 'rruff'
                                  ? 'samples' : source['id']);
                              return;
                            }
                            if(_hasPortal(source)){
                              Navigator.pop(ctx,'portal');
                              return;
                            }
                            await _reader(source,
                                term: term,
                                address: external ? shown['url'] : null);
                          },
                          icon: const Icon(Icons.open_in_browser, size: 18),
                          label: Text(t('在工具内打开官网', 'Open site in app'))),
                    if (source != null && !external && _direct(source))
                      FilledButton.icon(
                          onPressed: () => Navigator.pop(ctx, 'search'),
                          icon: const Icon(Icons.search),
                          label: Text(t('查这个库', 'Search source'))),
                    if (downloadable)
                      FilledButton.icon(
                          key: const Key('ref-get'),
                          onPressed: _retrieving
                              ? null
                              : () => Navigator.pop(ctx, 'get'),
                          icon: const Icon(Icons.download_outlined),
                          label: Text(t('获取并预览', 'Get and preview'))),
                  ]);
              return CallbackShortcuts(
                  bindings: {
                    const SingleActivator(LogicalKeyboardKey.arrowLeft,
                        alt: true): () => move(-1),
                    const SingleActivator(LogicalKeyboardKey.arrowRight,
                        alt: true): () => move(1),
                  },
                  child: Focus(
                      autofocus: true,
                      child: ReferenceSwipe(
                          key: ValueKey('ref-swipe-${shown["key"]}'),
                          onTurn: move,
                          child: card)));
            }));
    if (!mounted || next == null) return;
    final fields = item['fields'] as Map;
    final source = _sources[item['source']];
    final term = _lookupTerm(item);
    switch (next) {
      case 'portal':
        return _reader(source!,term:term,address:item['kind']=='online'?item['url']:null);
      case 'get':
        return _getRecord(item);
      case 'courses':
        return _exit(const ReferenceExit.open('learn'));
      case 'package':
        return _exit(ReferenceExit.open('library', term: fields['编号']));
      case 'member':
        final member = _packageMember(item);
        if (member == null) return;
        return _rruff(term: fields['编号']?.toString() ?? '', initialKey: member);
      case 'original':
        final key = _downloadId(item);
        if (key == null) return;
        return _rruff(term: fields['编号']?.toString() ?? '',
            dataset: fields['数据集']?.toString() ?? 'samples', initialKey: key);
      case 'rruff':
        return _rruff(term: term);
      case 'search':
        return _chooseProvider(source!);
      case 'cod':
        _go('sources', term: term);
        _chooseProvider(_sources['cod']!);
    }
  }

  Future<void> _getRecord(_Row item, {bool refresh = false, _Row? fromWebsite}) async {
    final source = item['source'] as String, id = item['id'] as String;
    if (_retrieving ||
        fromWebsite==null && !await _allow([source], id, single: true, refresh: refresh)) return;
    final page = current, generation = current.generation, epoch = _searchEpoch;
    _refresh(() => _retrieving = true);
    try {
      final response = fromWebsite ?? await _withAccess('preview', {
        'source': source,
        'id': id,
        'confirm': true,
        if (item['catalogDigest'] is String)
          'catalogDigest': item['catalogDigest'],
        if (refresh) 'refresh': true
      },()=>mounted && page==current && generation==page.generation &&
           (!online || epoch==_searchEpoch));
      if (!mounted ||
          (fromWebsite==null && ModalRoute.of(context)?.isCurrent != true) ||
          page != current ||
          generation != page.generation ||
          (online && epoch != _searchEpoch)) return;
      if (response['source'] != source ||
          response['id'] != id ||
          response['catalogDigest'] != item['catalogDigest']) {
        throw ApiError(t('记录编号已变，请重新核对。', 'The record has changed.'));
      }
      final choices = (response['choices'] as List).cast<_Row>();
      final formats = <String>{};
      // Optical records are indexed as YAML. A tabulated record may be
      // converted on fetch, after we have checked its columns and grid.
      final mode = fromWebsite != null ? 'website' : _sources[source]?['mode'];
      final primary = response['format'];
      final derived = switch (mode) {
        'optimade' => 'cif',
        'compound' => 'csv',
        _ => null,
      };
      final validPrimary = switch (mode) {
        'website' => response['website']==true && const {'ris','csv','cif'}.contains(primary),
        'optics' => const {'csv', 'yml'}.contains(primary),
        'cod' || 'heas' => primary == 'cif',
        'optimade' || 'compound' => primary == 'json',
        _ => false,
      };
      if (!validPrimary ||
          (primary != item['format'] &&
              !(mode == 'optics' &&
                  item['format'] == 'yml' &&
                  primary == 'csv')) ||
          choices.isEmpty ||
          response['handle'] is! String ||
          !RegExp(r'^[0-9a-f]{32}$')
              .hasMatch(response['handle']?.toString() ?? '') ||
          choices.any((entry) =>
              !const {'csv', 'cif', 'json', 'yml', 'ris'}.contains(entry['format']) ||
              !formats.add(entry['format']) ||
              (entry['format'] != primary && entry['format'] != derived) ||
              entry['derived'] != (entry['format'] != primary) ||
              entry['size'] is! int ||
              entry['size'] <= 0 ||
              entry['sha256'] is! String ||
              !RegExp(r'^[0-9a-f]{64}$').hasMatch(entry['sha256'])) ||
          !formats.contains(response['format'])) {
        throw ApiError(t('记录格式或文件摘要无效，请重新获取。',
            'Invalid format or digest. Fetch the record again.'));
      }
      final details = response['details'] as _Row;
      // A completed preview has no background activity while being reviewed.
      _refresh(() => _retrieving = false);
      final checked =
          DateTime.tryParse(response['checkedAt']?.toString() ?? '')?.toLocal();
      var reload = false;
      final canImport = ModalRoute.of(context)?.isCurrent == true;
      final chosen = await showDialog<(_Row, bool)>(
          context: context,
          builder: (ctx) => AlertDialog(
                  scrollable: true,
                  insetPadding: const EdgeInsets.all(12),
                  title: Text(t('核对记录', 'Review record')),
                  content: SizedBox(
                      width: 645,
                      child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text('${_sourceName(source)}  ·  $id',
                                style: Theme.of(ctx).textTheme.titleMedium),
                            if(mode=='website')
                              Text(t('来自官网导出。请核对记录及保存权限。','Website export. Check the record and your permission to save it.')),
                            if (mode == 'heas')
                              Text(t('计算结构 · 请注明 HEAS 和原数据库。实测样品需另行核对。',
                                  'Computed structure. Cite HEAS and the original database. Verify measured samples separately.')),
                            if (checked != null ||
                                response['transport'] is String)
                              Text(
                                  [
                                    if (response['cached'] == true)
                                      t('复用预览', 'Reused preview'),
                                    if (checked != null)
                                      checked.toString().split('.').first,
                                    if ((response['transport'] ?? '') != '')
                                      response['transport'].toString(),
                                  ].join(' · '),
                                  style: Theme.of(ctx).textTheme.bodySmall),
                            if (mode == 'heas' &&
                                item['fields']?['化学式'] is String &&
                                item['fields']['化学式'] != details['formula'])
                              _field(t('条目化学式', 'Listed formula'),
                                  item['fields']['化学式']),
                            if (details['formula'] != null)
                              _field(
                                  mode == 'heas'
                                      ? t('CIF 所列组成', 'Formula in CIF')
                                      : t('化学式', 'Formula'),
                                  details['formula']),
                            if (details['spaceGroup'] != null)
                              _field(t('空间群', 'Space group'),
                                  details['spaceGroup']),
                            if (details['cell'] case final List c) ...[
                              _field(
                                  'a, b, c / Å',
                                  c
                                      .take(3)
                                      .map((x) =>
                                          (x as num).toStringAsPrecision(7))
                                      .join('    ')),
                              _field(
                                  'α, β, γ / °',
                                  c
                                      .skip(3)
                                      .map((x) =>
                                          (x as num).toStringAsPrecision(7))
                                      .join('    ')),
                            ],
                            if (details['cell_volume'] case final num v)
                              _field('V / Å³', v.toStringAsPrecision(8)),
                            if (details['nsites'] != null)
                              _field(t('晶胞内位点', 'Cell sites'),
                                  "${details['nsites']}"),
                            if (details['asymmetricSites'] != null)
                              _field(t('列出的位点', 'Listed sites'),
                                  "${details['asymmetricSites']}"),
                            if (details['sites'] case final List sites)
                              ExpansionTile(
                                  title: Text(t('分数坐标预览',
                                      'Fractional coordinate preview')),
                                  subtitle: Text(t(
                                      '显示前 ${sites.length} 个位点，共 ${details['nsites']} 个',
                                      'First ${sites.length} of ${details['nsites']} sites')),
                                  children: [
                                    for (final (i, site) in sites.indexed)
                                      _field(
                                          '${i + 1} · ${site['label']}',
                                          [
                                            (site['frac'] as List)
                                                .map((x) => (x as num)
                                                    .toStringAsFixed(6))
                                                .join('   '),
                                            if (site['occupancy']
                                                case final num occ)
                                              t('占位率 ${occ.toStringAsPrecision(6)}',
                                                  'Occupancy ${occ.toStringAsPrecision(6)}'),
                                            if (site['probability']
                                                case final num prob)
                                              t('组合概率 $prob',
                                                  'Group probability $prob'),
                                            if (site['components']
                                                case final List parts
                                                when parts.isNotEmpty)
                                              t('组分占比 ',
                                                      'Component fractions ') +
                                                  parts
                                                      .map((p) =>
                                                          "${p['element']} ${p['occupancy']}")
                                                      .join('  ·  '),
                                          ].join('\n'))
                                  ]),
                            if (details['fields'] case final Map props)
                              for (final x in props.entries)
                                _field(x.key, x.value),
                            if (details['excerpt'] case final List rows)
                              _field(t('文件开头', 'Preview'), rows.join('\n')),
                            if (details['warnings'] case final List messages)
                              for (final notice in messages)
                                Text('$notice',
                                    style: TextStyle(color: colors.error)),
                            if (details['limitation'] != null)
                              _field(t('转换限制', 'Conversion limit'),
                                  details['limitation']),
                            for (final choice in choices) ...[
                              const Divider(height: 24),
                              Text(
                                  '${_formatLabel(choice)}  ·  ${choice["size"]} B',
                                  style: Theme.of(ctx).textTheme.titleSmall),
                              _field('SHA-256', choice['sha256']),
                              if (choice['derived'] == true &&
                                  choice['format'] == 'cif')
                                Text(t('由完整晶胞显式坐标生成，P 1 仅为交换设置，不能当作原始空间群。',
                                    'P 1 describes the explicit-cell exchange file, not a space-group determination.')),
                              Wrap(spacing: 10, runSpacing: 6, children: [
                                OutlinedButton.icon(
                                    key: Key("ref-save-${choice['format']}"),
                                    onPressed: () =>
                                        Navigator.pop(ctx, (choice, false)),
                                    icon: const Icon(Icons.save_alt, size: 18),
                                    label: Text(t('选择位置另存', 'Save as'))),
                                if (canImport && const ['cif', 'csv']
                                    .contains(choice['format']))
                                  FilledButton.icon(
                                      key:
                                          Key("ref-import-${choice['format']}"),
                                      onPressed: () =>
                                          Navigator.pop(ctx, (choice, true)),
                                      icon: const Icon(Icons.file_open_outlined,
                                          size: 18),
                                      label: Text(
                                          t('另存并导入样品', 'Save and import'))),
                              ]),
                            ],
                          ])),
                  actions: [
                    if (response['cached'] == true)
                      TextButton.icon(
                          key: const Key('ref-refresh-preview'),
                          icon: const Icon(Icons.refresh, size: 18),
                          onPressed: () {
                            reload = true;
                            Navigator.pop(ctx);
                          },
                          label: Text(t('从来源重新获取', 'Fetch from source'))),
                    TextButton(
                        onPressed: () => Navigator.pop(ctx),
                        child: Text(t('关闭', 'Close')))
                  ]));
      if (!mounted) return;
      if (reload) {
        if (page == current &&
            generation == page.generation &&
            (!online || epoch == _searchEpoch)) {
          await _getRecord(item, refresh: true);
        }
        return;
      }
      if (chosen == null) return;
      _refresh(() => _retrieving = true);
      final saved = await _call('save', {
        'source': source,
        'id': id,
        'format': chosen.$1['format'],
        'handle': response['handle'],
        'sha256': chosen.$1['sha256']
      });
      if (!mounted) return;
      final path = saved['path'];
      if (saved['source'] != source ||
          saved['id'] != id ||
          saved['format'] != chosen.$1['format'] ||
          saved['sha256'] != chosen.$1['sha256'] ||
          saved['size'] != chosen.$1['size'] ||
          path is! String ||
          path.trim().isEmpty ||
          RegExp(r'[\x00-\x1f]').hasMatch(path) ||
          !path.toLowerCase().endsWith(".${chosen.$1['format']}")) {
        throw ApiError(t('保存回执不一致，请核对文件。', 'Save confirmation mismatch.'));
      }
      if (chosen.$2 && ModalRoute.of(context)?.isCurrent == true) {
        _exit(ReferenceExit.takeFile(path, chosen.$1['sha256']));
      } else {
        _message(t('已保存到 ', 'Saved to ') + path);
      }
    } on ExportCancelled {
      _message(t('已取消保存', 'Save cancelled'));
    } catch (e) {
      _message(chartMessage('$e'));
    } finally {
      _refresh(() => _retrieving = false);
    }
  }

  String _formatLabel(_Row choice) {
    final ext = (choice['format'] as String).toUpperCase();
    if (choice['derived'] == true)
      return ext == 'CIF'
          ? t('派生 CIF · P 1', 'Derived CIF · P 1')
          : t('物性表 CSV', 'Property table CSV');
    return ext == 'CSV'
        ? t('光学常数表 CSV', 'Optical constants CSV')
        : t('来源记录 $ext', 'Source $ext');
  }
}
