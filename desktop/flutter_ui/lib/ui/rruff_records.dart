part of 'rruff_dialog.dart';

extension _RruffRecords on _Desk {
  Widget _waitingForRecords() => Center(
      key: const Key('rruff-reading'),
      child: SingleChildScrollView(
          padding: const EdgeInsets.all(22),
          child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 450),
              child: Column(mainAxisSize: MainAxisSize.min, children: [
                const LinearProgressIndicator(),
                const SizedBox(height: 16),
                Text(_lookupTerm.isEmpty ? group(dataset) : _lookupTerm,
                    style: Theme.of(context).textTheme.titleMedium,
                    textAlign: TextAlign.center),
                const SizedBox(height: 6),
                Text(
                    browserNote.isEmpty
                        ? t('正在读取官网资料…', 'Reading official records…')
                        : browserNote,
                    textAlign: TextAlign.center),
                const SizedBox(height: 12),
                Wrap(alignment: WrapAlignment.center, spacing: 8, children: [
                  TextButton(
                      key: const Key('rruff-stop-reading'),
                      onPressed: () async {
                        await _cancel();
                        if (!mounted || mode != _Mode.site) return;
                        if (_handoff.page != null) {
                          _show(_Mode.results);
                        } else if (_handoff.list != null) {
                          _returnToRecords();
                        } else {
                          _show(
                              results.isNotEmpty ? _Mode.results : _Mode.start);
                        }
                      },
                      child: Text(t('取消', 'Cancel'))),
                  OutlinedButton.icon(
                      key: const Key('rruff-see-official'),
                      onPressed: () => _expose(manual: true),
                      icon: const Icon(Icons.public, size: 18),
                      label: Text(t('查看官网', 'Show website'))),
                ])
              ]))));

  Map<String, String> get _fieldTitles => {
        'record': t('样品编号', 'Sample ID'),
        'mineral': t('矿物', 'Mineral'),
        'formula': t('化学式', 'Formula'),
        'locality': t('样品产地', 'Locality'),
        'description': t('样品描述', 'Description'),
        'source': t('样品来源', 'Source'),
        'sourceId': t('来源编号', 'Source ID'),
        'amcsd': 'AMCSD',
        'system': t('晶系', 'Crystal system'),
        'spaceGroup': t('空间群', 'Space group'),
        'title': t('题名', 'Title'),
        'year': t('年份', 'Year'),
        'journal': t('期刊', 'Journal'),
        'doi': 'DOI'
      };

  Widget _overview(_Data page) {
    final rows = (page['records'] as List).cast<_Data>();
    final files = (page['files'] as List).length;
    final styles = Theme.of(context).textTheme;
    final colors = Theme.of(context).colorScheme;
    return ListView(
        key: ValueKey('rruff-info-${page["revision"]}'),
        padding: const EdgeInsets.all(18),
        children: [
          Text('RRUFF  ·  ${page["target"] ?? _lookupTerm}',
              style: styles.titleMedium),
          const SizedBox(height: 8),
          Text(
              page['empty'] == true
                  ? t('官网没有返回匹配记录。', 'No matching records.')
                  : files > 0
                      ? t('点击附件获取临时预览。选择保存位置后，原件将加入参考库。',
                          'Select a file to preview. Saving adds the original to your library.')
                      : dataset == 'samples' && page['detail'] != true
                          ? t('选择一个样品查看附件。', 'Select a sample to view files.')
                          : t('当前记录没有可识别的附件。',
                              'No supported files on this record.'),
              style:
                  styles.bodyMedium?.copyWith(color: colors.onSurfaceVariant)),
          if (page['moreRecords'] == true)
            Padding(
                padding: const EdgeInsets.only(top: 8),
                child: Text(t('仅列出前 64 条记录。请细化检索条件。',
                    'First 64 records. Narrow your search.'))),
          for (final row in rows) ...[
            const Divider(height: 26),
            for (final field in _fieldTitles.entries)
              if (row[field.key] != null)
                Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(field.value,
                              style: styles.labelMedium
                                  ?.copyWith(color: colors.primary)),
                          SelectableText(row[field.key],
                              style: styles.bodyMedium)
                        ]))
          ]
        ]);
  }

  Future<void> _showDetails(_Data page) => _popup<void>((c) => AlertDialog(
          title: Text(t('官网记录', 'Official record')),
          content: SizedBox(width: 530, height: 450, child: _overview(page)),
          actions: [
            TextButton(
                onPressed: () => Navigator.pop(c),
                child: Text(t('关闭', 'Close')))
          ]));

  Widget _recordTile(_Data record, bool busy) {
    final id = record['record'];
    final drill = dataset == 'samples' && id != null;
    final title = [record['mineral'], id, record['amcsd'], record['title']]
        .whereType<String>()
        .join(' · ');
    final fields = [
      record['formula'],
      record['locality'],
      record['description'],
      record['spaceGroup'],
      record['journal'],
      record['year']
    ].whereType<String>().where((v) => v.isNotEmpty).join(' · ');
    return ListTile(
      key: id == null ? null : ValueKey('rruff-record-$id'),
      title: Text(title.isEmpty ? group(dataset) : title),
      subtitle: fields.isEmpty
          ? null
          : Text(fields, maxLines: 3, overflow: TextOverflow.ellipsis),
      trailing: Icon(drill ? Icons.chevron_right : Icons.info_outline),
      enabled: !busy,
      onTap: drill
          ? () => _openRecord(record)
          : () => _showDetails({
                'records': [record],
                'files': const []
              }),
    );
  }

  Widget _fileTile(_Data file, bool busy) {
    final number = file['number'] as String;
    final name = file['name'] as String;
    final title = rruffCatalogLabel(file, widget.english);
    final hint = [
      if (file['record'] != '') file['record'],
      if (number.isNotEmpty) '#$number',
      name.split('.').last.toUpperCase()
    ].join(' · ');
    final active = selected == file['id'];
    return ListTile(
        key: ValueKey(
            'rruff-file-${number.isEmpty ? file["id"] : number}-${file["kind"]}'),
        title: Text(title),
        subtitle: Tooltip(
            message: name,
            child: Text(
                file['technique'] == 'other' || file['record'] == ''
                    ? '$hint\n$name'
                    : hint,
                maxLines: 3,
                overflow: TextOverflow.ellipsis)),
        selected: active,
        selectedTileColor: Theme.of(context)
            .colorScheme
            .primaryContainer
            .withValues(alpha: .46),
        enabled: !busy && !active,
        trailing: Tooltip(
            message: t('获取并预览原件', 'Fetch preview'),
            child: Icon(
                active ? Icons.check_circle_outline : Icons.preview_outlined)),
        onTap: () => _choosePublic(file));
  }

  Widget _publicList(_Data page) {
    final files = (page['files'] as List).cast<_Data>();
    final records = (page['records'] as List).cast<_Data>();
    final queryText = filter.text.trim().toLowerCase();
    final kinds = <String, int>{};
    for (final row in files) {
      final id = row['technique'] as String;
      kinds[id] = (kinds[id] ?? 0) + 1;
    }
    final cat = _handoff.category;
    final isFiles = files.isNotEmpty || page['detail'] == true;
    final visible = isFiles
        ? files
            .where((v) =>
                (cat.isEmpty || cat == v['technique']) &&
                (queryText.isEmpty ||
                    queryText == '#${v["number"]}' ||
                    queryText == v['number'] ||
                    rruffCatalogMatches(v, queryText)))
            .toList()
        : records
            .where((v) => v.values.join(' ').toLowerCase().contains(queryText))
            .toList();
    final busy = locked || pending || _limited || dead;
    final heading = isFiles
        ? t('${visible.length} 个附件', '${visible.length} files')
        : t('${visible.length} 条记录', '${visible.length} records');
    final sample = page['detail'] == true && records.isNotEmpty
        ? records.first['record']
        : null;
    final styles = Theme.of(context).textTheme;

    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Padding(
          padding: const EdgeInsets.only(left: 14, right: 4),
          child: Row(children: [
            Expanded(
                child: Text([sample, heading].whereType<String>().join('  ·  '),
                    style: styles.titleSmall,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis)),
            if (records.isNotEmpty)
              IconButton(
                  key: const Key('rruff-record-details'),
                  tooltip: t('查看记录详情', 'Record details'),
                  icon: const Icon(Icons.info_outline),
                  onPressed:
                      locked || pending ? null : () => _showDetails(page)),
            IconButton(
                key: const Key('rruff-read-again'),
                tooltip: t('重新读取记录', 'Read record again'),
                icon: const Icon(Icons.refresh),
                onPressed: busy ? null : _syncSite),
            IconButton(
                key: const Key('rruff-official-page'),
                tooltip: t('查看官网', 'Show website'),
                icon: const Icon(Icons.public),
                onPressed: busy
                    ? null
                    : () {
                        _handoff.stop();
                        _show(_Mode.site);
                      })
          ])),
      if (incoming != null) ...[
        Row(children: [
          const SizedBox(width: 14),
          Expanded(
              child: Text('${_size(received)} / ${_size(total)}',
                  maxLines: 1, overflow: TextOverflow.ellipsis)),
          if (resumable)
            TextButton(
                onPressed: () => _send('resume', {'serial': serial}),
                child: Text(t('继续传输', 'Resume')))
        ]),
        LinearProgressIndicator(
            value: total > 0 ? (received / total).clamp(0.0, 1.0) : null)
      ],
      Expanded(
          child: CustomScrollView(
              key: PageStorageKey(
                  'rruff-rows-${page["revision"]}-$cat-$queryText'),
              slivers: [
            if (isFiles ? files.isNotEmpty : records.length > 1)
              SliverToBoxAdapter(
                  child: Padding(
                      padding: const EdgeInsets.fromLTRB(12, 4, 12, 6),
                      child: TextField(
                          controller: filter,
                          key: const Key('rruff-filter'),
                          enabled: !pending && !locked,
                          decoration: InputDecoration(
                              isDense: true,
                              prefixIcon: const Icon(Icons.filter_alt_outlined),
                              hintText: isFiles
                                  ? t('编号、波长、方向或文件名',
                                      'ID, wavelength, direction or filename')
                                  : t('编号、产地或化学式', 'ID, locality or formula'),
                              suffixIcon: queryText.isEmpty
                                  ? null
                                  : IconButton(
                                      icon: const Icon(Icons.clear),
                                      tooltip: t('清除筛选', 'Clear filter'),
                                      onPressed: () => update(filter.clear))),
                          onChanged: (_) => update(() {})))),
            if (kinds.length > 1)
              SliverToBoxAdapter(
                  child: Padding(
                      padding: const EdgeInsets.fromLTRB(12, 0, 12, 4),
                      child: SingleChildScrollView(
                          scrollDirection: Axis.horizontal,
                          child: Row(children: [
                            for (final id in ['', ...kinds.keys])
                              Padding(
                                  padding: const EdgeInsets.only(right: 6),
                                  child: ChoiceChip(
                                      key: ValueKey('rruff-kind-$id'),
                                      label: Text(id.isEmpty
                                          ? t('全部', 'All')
                                          : '${rruffCatalogKind(id, widget.english)} ${kinds[id]}'),
                                      selected: cat == id,
                                      onSelected: busy
                                          ? null
                                          : (on) => update(() => _handoff
                                              .category = on ? id : '')))
                          ])))),
            if (page['moreRecords'] == true)
              SliverToBoxAdapter(
                  child: Padding(
                      padding: const EdgeInsets.all(12),
                      child: Text(t('仅列出前 64 条记录，请细化检索。',
                          'First 64 records. Narrow your search.')))),
            if (visible.isEmpty)
              SliverToBoxAdapter(
                  child: Padding(
                      padding: const EdgeInsets.all(14),
                      child: Text(page['empty'] == true
                          ? t('未找到匹配记录。', 'No matching records.')
                          : queryText.isNotEmpty || cat.isNotEmpty
                              ? t('没有匹配项。请调整筛选。',
                                  'No matches. Adjust the filter.')
                              : t('没有匹配的附件。可查看记录详情或官网。',
                                  'No matching files. Check the record or website.'))))
            else
              SliverList.separated(
                  itemCount: visible.length,
                  separatorBuilder: (_, i) => const Divider(height: 1),
                  itemBuilder: (_, i) => isFiles
                      ? _fileTile(visible[i], busy)
                      : _recordTile(visible[i], busy))
          ]))
    ]);
  }
}
