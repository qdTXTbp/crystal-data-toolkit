part of 'reference_desk.dart';

extension _Search on _ReferenceDeskState {
  static const _domestic = {'heas', 'nimrf', 'cugb_gem', 'jogg'};

  void _domesticCatalog() {
    current.group = current.group == 'cn' ? '' : 'cn';
    if (_catalogScroll.hasClients) _catalogScroll.jumpTo(0);
    _refresh(() {});
  }

  List<(String, String)> get _groups => [
        ('', t('全部', 'All')),
        ('gem', t('宝石与矿物', 'Gems')),
        ('crystal', t('晶体与材料', 'Crystals')),
        ('chem', t('化学与光谱', 'Chemistry')),
      ];
  List<(String, String)> get _localScopes => [
        ('mineral', t('矿物', 'Minerals')),
        ('gem', t('宝石物性', 'Gem data')),
        ('peak', t('特征峰', 'Peaks')),
        ('cif', t('结构', 'CIFs')),
        ('rruff', 'RRUFF')
      ];
  bool _rruffSource(_Row source) =>
      const {'rruff', 'amcsd', 'ima'}.contains(source['id']);
  String _mode(_Row source) => _rruffSource(source)
      ? t('在线检索与下载', 'Search and download')
      : switch (source['mode']) {
        'crossref' => t('论文检索 · Crossref', 'Articles · Crossref'),
        'cod' => t('结构直查 · CIF', 'Find structures · CIF'),
        'heas' => t('计算结构 · CIF', 'Computed structures · CIF'),
        'compound' => t('物性直查 · PubChem', 'Properties · PubChem'),
        'optics' => t('光学常数 · n / k', 'Optical data · n / k'),
        'optimade' => t('结构直查 · OPTIMADE', 'Structures · OPTIMADE'),
        'local' => t('本机数据包', 'Local packages'),
        _ => t('内置网页', 'In-app site')
      };
  String _access(_Row source) => switch (source['access']) {
        'subscription' => t('需机构授权或订阅', 'Institutional access or subscription'),
        'partial' =>
          t('部分服务需登录或授权', 'Some features require sign-in or permission'),
        _ => t('遵循来源使用条款', 'Source terms apply'),
      };
  String _hint(_Row source) => switch (source['mode']) {
        'crossref' => t('主题、作者、DOI', 'Topic, author or DOI'),
        'cod' => t('英文矿物名、化学式或 7 位编号', 'Mineral name, formula or 7-digit ID'),
        'heas' => t('化学式、mp-编号或 agm 编号', 'Formula, mp- ID or agm ID'),
        'compound' =>
          t('化合物名称、CID 或 formula:SiO2', 'Name, CID or formula:SiO2'),
        'optics' => t('材料、化学式或文献作者', 'Material, formula or author'),
        'optimade' => t('化学式或 id:记录编号', 'Formula or id:identifier'),
        'local' => t('本机数据包内的矿物名或编号', 'Name or ID in a local package'),
        _ => source['terms'],
      };
  bool _direct(_Row s) => !_rruffSource(s) &&
      !const {'reader', 'local'}.contains(s['mode']);

  Widget _searchBar(double width) {
    final hint = online
        ? _selected.length == 1
            ? _hint(_sources[_selected.first]!)
            : t('输入要查的物质、化学式或关键词', 'Name, formula or keyword')
        : switch (current.scope) {
            'mineral' =>
              t('矿物名称、化学式或 元素:Si O', 'Name, formula or element:Si O'),
            'rruff' => t('输入矿物名或 RRUFF 编号', 'Mineral or RRUFF ID'),
            'gem' => t('宝石名称、观察特征或来源', 'Gem, property or citation'),
            'peak' => t('条目名、实验条件或文献', 'Peak list, conditions or citation'),
            'cif' => t('化学式、空间群、样品名', 'Formula, space group or sample'),
            'learn' => t('搜索知识卡和手册', 'Find lessons and handbook topics'),
            'saved' => t('搜索我的收藏', 'Search saved cards'),
            _ => t('查矿物、化学式、方法或关键词', 'Mineral, formula, method or topic')
          };
    final canFilter =
        const {'discover', 'mineral', 'peak', 'gem'}.contains(current.scope);
    return Row(children: [
      Expanded(
          child: TextField(
              key: const Key('ref-query'),
              controller: _query,
              focusNode: _focus,
              maxLength: 160,
              textInputAction: TextInputAction.search,
              onChanged: _textChanged,
              onSubmitted: (_) => _submit(),
              decoration: InputDecoration(
                  hintText: hint,
                  hintMaxLines: 1,
                  counterText: '',
                  isDense: true,
                  prefixIcon: Icon(online ? Icons.travel_explore : Icons.search,
                      size: 20),
                  border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(12)),
                  suffixIcon: _query.text.isEmpty
                      ? null
                      : IconButton(
                          key: const Key('ref-clear'),
                          tooltip: t('清空检索词', 'Clear query'),
                          icon: const Icon(Icons.close, size: 17),
                          onPressed: () {
                            _query.clear();
                            _textChanged('');
                          })))),
      if (canFilter)
        IconButton(
            key: const Key('ref-filter'),
            tooltip: current.scope == 'gem'
                ? t('折射率、双折射率与相对密度', 'RI, birefringence and relative density')
                : t('按拉曼峰位筛选', 'Filter by Raman shift'),
            onPressed: _filters,
            icon: Badge(
                isLabelVisible: current.filters.isNotEmpty,
                child: const Icon(Icons.tune_outlined))),
      if (online) ...[
        IconButton(
            key: const Key('ref-pick'),
            tooltip: t('选库或查找来源', 'Select providers'),
            onPressed: _pickSources,
            icon: const Icon(Icons.add_circle_outline)),
        if (width >=
            280 +
                (widget.english ? 14 : 6) *
                    MediaQuery.textScalerOf(context).scale(14))
          FilledButton.icon(
              key: const Key('ref-search-online'),
              onPressed: _submitting ? null : _submit,
              icon: const Icon(Icons.search, size: 18),
              label: Text(_selected.isEmpty
                  ? t('选库查找', 'Choose sources')
                  : t('检索 ${_selected.length} 库',
                      'Search (${_selected.length})')))
        else
          IconButton.filled(
              key: const Key('ref-search-online'),
              onPressed: _submitting ? null : _submit,
              tooltip: t('检索', 'Search'),
              icon: const Icon(Icons.search)),
      ] else
        IconButton.filled(
            key: const Key('ref-search'),
            tooltip: t('检索', 'Search'),
            onPressed: _submit,
            icon: const Icon(Icons.arrow_forward, size: 19)),
    ]);
  }

  Widget _facets(bool small) {
    final page = current;
    final choices = tab == 'local'
        ? _localScopes
        : (tab == 'learn' || online && !_records)
            ? _groups
            : <(String, String)>[];
    Widget chip(String key, String label, bool checked, VoidCallback act) =>
        Padding(
            padding: const EdgeInsets.only(right: 5),
            child: ChoiceChip(
                key: Key('ref-filter-$key'),
                label: Text(label),
                showCheckmark: false,
                selected: checked,
                onSelected: (_) => act(),
                visualDensity: VisualDensity.compact));
    final actions = <Widget>[
      if (page.filters.isNotEmpty)
        Padding(
            padding: const EdgeInsets.only(right: 5),
            child: InputChip(
                label: Text(_filterLabel(page.filters)),
                onDeleted: () {
                  page.filters = {};
                  _fetch(page);
                })),
      if (online &&
          !_records &&
          _selected.isEmpty &&
          _sources.containsKey('heas'))
        Padding(
            padding: const EdgeInsets.only(right: 5),
            child: ActionChip(
                key: const Key('ref-heas'),
                label: Text(t('直查 HEAS', 'Search HEAS')),
                avatar: const Icon(Icons.hub_outlined, size: 16),
                onPressed: () {
                  if (page.group != 'cn') _domesticCatalog();
                  _chooseProvider(_sources['heas']!);
                })),
      if (online && !_records && _sources.keys.any(_domestic.contains))
        chip('cn', t('国内', 'China'), page.group == 'cn', _domesticCatalog),
      if (online)
        for (final id in _selected)
          Padding(
              padding: const EdgeInsets.only(right: 5),
              child: InputChip(
                  key: Key('ref-selected-$id'),
                  label: Text(_sourceName(id)),
                  tooltip:
                      _records ? t('回到来源状态', 'Back to source status') : null,
                  onPressed: !_records
                      ? null
                      : () {
                          if (page.controller.hasClients) {
                            page.controller.animateTo(0,
                                duration: const Duration(milliseconds: 220),
                                curve: Curves.easeOut);
                          }
                        },
                  onDeleted: () {
                    _selected.remove(id);
                    if (_lookups.length < 2) {
                      _clearResults();
                    } else {
                      _refresh(() {
                        _lookups.remove(id);
                        _tabs['sources']!
                            .rows
                            .removeWhere((r) => r['source'] == id);
                      });
                    }
                  })),
      for (final d in choices)
        chip(d.$1, d.$2, (tab == 'local' ? page.scope : page.group) == d.$1,
            () {
          if (tab == 'local') {
            _go('local', scope: d.$1);
          } else {
            page.group = d.$1;
            if (!online) {
              unawaited(_fetch(page));
            } else {
              if (_catalogScroll.hasClients) _catalogScroll.jumpTo(0);
              _refresh(() {});
            }
          }
        }),
      if (tab == 'local' && !small && page.scope != 'mineral')
        IconButton(
            tooltip: t('管理此库', 'Manage this library'),
            icon: const Icon(Icons.settings_outlined, size: 18),
            onPressed: () => _exit(ReferenceExit.open(
                {
                  'peak': 'peak.library',
                  'cif': 'index',
                  'gem': 'gem.library',
                  'rruff': 'library'
                }[page.scope]!,
                term: page.query))),
      if (!online && page.query.isNotEmpty && tab != 'saved')
        Padding(
            padding: const EdgeInsets.only(right: 5),
            child: ActionChip(
                label: Text(t('查在线库', 'Search online')),
                avatar: const Icon(Icons.public, size: 16),
                onPressed: () => _go('sources', term: page.query))),
      if (tab == 'discover' &&
          page.query.isEmpty &&
          MediaQuery.sizeOf(context).width < 1260)
        for (final q in ['石英', 'SiO₂', '拉曼', '折射率', '晶胞', 'XRD', '包裹体'])
          chip(q, q, false, () => _go('discover', term: q)),
      if (tab == 'saved')
        Text(
            t('收藏保存在本机，取消收藏不会删除原件。',
                'Saved locally. Removing a card leaves the source intact.'),
            style: Theme.of(context).textTheme.bodySmall),
    ];
    if (actions.isEmpty) return const SizedBox(height: 4);
    final chips = SingleChildScrollView(
        scrollDirection: Axis.horizontal, child: Row(children: actions));
    if (!online || !_records) return chips;
    return Row(children: [
      Tooltip(
          message: t('用当前检索词查本机矿物库', 'Search local minerals with this query'),
          child: FilledButton.tonalIcon(
              key: const Key('ref-local-same'),
              onPressed: () => _go('local', scope: 'mineral', term: page.query),
              icon: const Icon(Icons.storage_outlined, size: 16),
              label: Text(t('同词查本机', 'Local')))),
      const SizedBox(width: 6),
      Expanded(child: chips),
    ]);
  }

  String _filterLabel(Map<String, num> values) {
    if (values.containsKey('peak'))
      return "${values['peak']} ± ${values['tolerance'] ?? 5} cm⁻¹";
    return values.entries
        .map((e) => "${const {
              'ri': 'RI',
              'biref': 'Δn',
              'density': 'SG'
            }[e.key]} ${e.value}")
        .join(' · ');
  }

  Future<void> _filters() async {
    final page = current;
    final gem = page.scope == 'gem';
    final fields = gem
        ? [
            ('ri', t('折射率 RI', 'Refractive index')),
            ('biref', t('双折射率 Δn', 'Birefringence')),
            ('density', t('相对密度 SG', 'Relative density'))
          ]
        : [
            ('peak', t('拉曼位移 / cm⁻¹', 'Raman shift / cm⁻¹')),
            ('tolerance', t('容差 / cm⁻¹', 'Tolerance / cm⁻¹'))
          ];
    final form = GlobalKey<FormState>();
    final edited = {...page.filters};
    final cursor = gem || page.filters.containsKey('peak') ? null : widget.view?.raman;
    final selected = await showDialog<Map<String, num>>(
        context: context,
        builder: (ctx) => AlertDialog(
                scrollable: true,
                title: Text(gem
                    ? t('按实测值筛选', 'Filter by measured values')
                    : t('按拉曼峰位筛选', 'Filter by Raman shift')),
                content: SizedBox(
                    width: 380,
                    child: Form(
                        key: form,
                        child:
                            Column(mainAxisSize: MainAxisSize.min, children: [
                          Text(gem
                              ? t('留空的条件不参与检索。填入的实测值须同时落在条目参考范围内。',
                                  'All supplied values must lie inside the reference ranges.')
                              : cursor != null
                              ? t('已填入当前拉曼光标位置。请核对峰位和容差，仅用于筛选。',
                                  'From the Raman cursor. Check the shift and tolerance before filtering.')
                              : t('查找容差内的参考峰。仅用于筛选候选。',
                                  'Find candidate peaks within tolerance.')),
                          for (final field in fields)
                            Padding(
                                padding: const EdgeInsets.only(top: 14),
                                child: TextFormField(
                                    key: Key('ref-value-${field.$1}'),
                                    keyboardType:
                                        const TextInputType.numberWithOptions(
                                            decimal: true),
                                    initialValue: page.filters[field.$1]
                                            ?.toString() ??
                                        (field.$1 == 'tolerance' ? '5' :
                                         field.$1 == 'peak' ? cursor?.toString() ?? '' : ''),
                                    decoration: InputDecoration(
                                        labelText: field.$2,
                                        border: const OutlineInputBorder()),
                                    validator: (text) {
                                      if ((text ?? '').trim().isEmpty && gem)
                                        return null;
                                      final n =
                                          double.tryParse((text ?? '').trim());
                                      return n == null ||
                                              !n.isFinite ||
                                              n < 0 ||
                                              n >= 1e8 ||
                                              n == 0 &&
                                                  ['ri', 'density']
                                                      .contains(field.$1)
                                          ? t('请核对输入值。', 'Check this value.')
                                          : null;
                                    },
                                    onSaved: (text) {
                                      final v =
                                          double.tryParse((text ?? '').trim());
                                      if (v == null) {
                                        edited.remove(field.$1);
                                      } else {
                                        edited[field.$1] = v;
                                      }
                                    })),
                        ]))),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(ctx),
                      child: Text(t('取消', 'Cancel'))),
                  TextButton(
                      onPressed: () => Navigator.pop(ctx, <String, num>{}),
                      child: Text(t('重置', 'Reset'))),
                  FilledButton(
                      key: const Key('ref-filter-apply'),
                      onPressed: () {
                        if (form.currentState!.validate()) {
                          form.currentState!.save();
                          Navigator.pop(ctx, edited);
                        }
                      },
                      child: Text(t('应用', 'Apply'))),
                ]));
    if (mounted && selected != null) {
      page.filters = selected;
      await _fetch(page);
    }
  }

  void _clearResults() {
    _refresh(() {
      ++_searchEpoch;
      _lookups.clear();
      _tabs['sources']!.rows.clear();
    });
  }

  void _chooseProvider(_Row source) {
    final id = source['id'] as String;
    if (_rruffSource(source)) {
      unawaited(_rruff(dataset: id == 'rruff' ? 'samples' : id));
    } else if (source['mode'] == 'local') {
      _go('local', scope: 'rruff', term: current.query);
    } else if (!_direct(source)) {
      unawaited(_reader(source, term: current.query));
    } else {
      if (!online) _go('sources', term: current.query);
      _selected
        ..clear()
        ..add(id);
      _clearResults();
      if (current.query.isNotEmpty) {
        unawaited(_runSelected());
      } else {
        _focus.requestFocus();
      }
    }
  }

  Widget _sourceCatalog() {
    // At the bottom of a short window the header can be visible before
    // its action row. Both lead to the same review, with one keyboard stop.
    Widget header(_Row source, Widget content) => _rruffSource(source)
        ? InkWell(
            canRequestFocus: false,
            excludeFromSemantics: true,
            onTap: () => _chooseProvider(source),
            child: content)
        : content;

    final visible = current.group == 'cn'
        ? [
            for (final key in _domestic)
              if (_sources.containsKey(key)) _sources[key]!
          ]
        : _sources.values
            .where((s) => current.group.isEmpty || s['group'] == current.group)
            .toList();
    return ListView.builder(
        key: const PageStorageKey('ref-sources'),
        controller: _catalogScroll,
        padding: const EdgeInsets.only(top: 5, bottom: 20),
        itemCount: visible.length + 1,
        itemBuilder: (context, index) {
          if (index == 0)
            return Padding(
                padding: const EdgeInsets.fromLTRB(3, 6, 0, 10),
                child: Text(
                    t('可选最多 4 个库一起查。网站在工具内打开，登录与下载以来源授权为准。',
                        'Select up to 4 providers. Site access and downloads depend on your permissions.'),
                    style: Theme.of(context)
                        .textTheme
                        .bodySmall
                        ?.copyWith(color: colors.onSurfaceVariant)));
          final source = visible[index - 1];
          final id = source['id'] as String;
          final selected = _selected.contains(id);
          final direct = _direct(source);
          final rruff = _rruffSource(source);
          final local = !rruff && source['mode'] == 'local';
          final label = source['title'] as String;
          return Padding(
              padding: const EdgeInsets.only(bottom: 9),
              child: Material(
                  color: selected
                      ? colors.primaryContainer.withValues(alpha: .42)
                      : colors.surface,
                  clipBehavior: Clip.antiAlias,
                  shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(12),
                      side: BorderSide(
                          color: selected
                              ? colors.primary
                              : colors.outlineVariant)),
                  child: Padding(
                      padding: const EdgeInsets.fromLTRB(12, 10, 10, 7),
                      child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            header(source, Row(children: [
                              if (direct)
                                Tooltip(
                                    message: t('加入联合检索', 'Include in search'),
                                    child: Checkbox(
                                        key: Key('ref-select-$id'),
                                        value: selected,
                                        onChanged: (v) {
                                          if (v == true &&
                                              !selected &&
                                              _selected.length >= 4) {
                                            _message(t('一次最多选择 4 个库。',
                                                'Select up to 4 providers.'));
                                            return;
                                          }
                                          if (v == true) {
                                            _selected.add(id);
                                          } else {
                                            _selected.remove(id);
                                          }
                                          _clearResults();
                                        }))
                              else
                                Padding(
                                    padding: const EdgeInsets.symmetric(
                                        horizontal: 12),
                                    child: Icon(
                                        local
                                            ? Icons.folder_copy_outlined
                                            : Icons.web_outlined,
                                        size: 21,
                                        color: colors.primary)),
                              Expanded(
                                  child: Column(
                                      crossAxisAlignment:
                                          CrossAxisAlignment.start,
                                      children: [
                                    Text(label,
                                        style: Theme.of(context)
                                            .textTheme
                                            .titleSmall
                                            ?.copyWith(
                                                fontWeight: FontWeight.bold)),
                                    Text(
                                        id == 'heas'
                                            ? t('SiO2 查 Materials Project，alex:SiO2 查 Alexandria。也支持 mp- 和 agm 编号。',
                                                'SiO2 for Materials Project, alex:SiO2 for Alexandria. You can also use mp- or agm IDs.')
                                            : source['terms'],
                                        style: Theme.of(context)
                                            .textTheme
                                            .bodySmall
                                            ?.copyWith(
                                                color:
                                                    colors.onSurfaceVariant)),
                                  ])),
                              if (source['bookmark'] case final _Row item)
                                _bookmark(item),
                            ])),
                            Padding(
                                padding:
                                    const EdgeInsets.only(left: 10, top: 4),
                                child: Wrap(
                                    crossAxisAlignment:
                                        WrapCrossAlignment.center,
                                    spacing: 10,
                                    children: [
                                      if (direct || local || rruff)
                                        Text(_mode(source),
                                            style: TextStyle(
                                                color: colors.primary,
                                                fontSize: 12)),
                                      if (source['access'] != 'site')
                                        Text(_access(source),
                                            style: Theme.of(context)
                                                .textTheme
                                                .bodySmall),
                                      if (direct || local || rruff)
                                        TextButton.icon(
                                            key: Key('ref-find-$id'),
                                            onPressed: () =>
                                                _chooseProvider(source),
                                            icon: Icon(
                                                local
                                                    ? Icons.folder_outlined
                                                    : Icons.search,
                                                size: 16),
                                            label: Text(rruff
                                                ? t('在线检索', 'Search online')
                                                : local
                                                ? t('查本机', 'Search local')
                                                : t('单库检索', 'Search here'))),
                                      if (!rruff)
                                      OutlinedButton.icon(
                                          key: Key('ref-site-$id'),
                                          onPressed: () => _reader(source,
                                              term: current.query),
                                          icon: const Icon(
                                              Icons.open_in_browser,
                                              size: 17),
                                          label:Text(_hasPortal(source) ?
                                              t('官网与导出预览','Website & exports') :
                                              t('内置网页', 'Open in app'))),
                                    ])),
                          ]))));
        });
  }

  Future<void> _pickSources() async {
    final draft = {..._selected};
    String term = '';
    final chosen = await showDialog<Set<String>>(
        context: context,
        builder: (ctx) => StatefulBuilder(builder: (ctx, update) {
              final list = _sources.values
                  .where((s) => '${s['title']} ${s['terms']} ${s['id']}'
                      .toLowerCase()
                      .contains(term))
                  .toList();
              return AlertDialog(
                  insetPadding: const EdgeInsets.all(12),
                  title: Text(t('选择数据源', 'Choose sources')),
                  content: SizedBox(
                      width: 560,
                      height: MediaQuery.sizeOf(ctx).height * .55,
                      child: Column(children: [
                        TextField(
                            key: const Key('source-keyword'),
                            autofocus: true,
                            decoration: InputDecoration(
                                prefixIcon: const Icon(Icons.search),
                                hintText: t('来源名或用途，如 CIF',
                                    'Source name or topic, e.g. CIF')),
                            onChanged: (q) =>
                                update(() => term = q.toLowerCase().trim())),
                        const SizedBox(height: 6),
                        Expanded(
                            child: list.isEmpty
                                ? Center(
                                    child: Text(
                                        t('没有匹配的数据源', 'No providers match')))
                                : ListView.builder(
                                    itemCount: list.length,
                                    itemBuilder: (c, index) {
                                      final source = list[index];
                                      final id = source['id'] as String;
                                      if (!_direct(source)) {
                                        return ListTile(
                                            key: Key('ref-pick-$id'),
                                            title: Text(source['title']),
                                            subtitle: Text(_mode(source)),
                                            trailing:
                                                const Icon(Icons.chevron_right),
                                            onTap: () {
                                              Navigator.pop(ctx);
                                              _chooseProvider(source);
                                            });
                                      }
                                      return CheckboxListTile(
                                          key: Key('ref-pick-$id'),
                                          title: Text(source['title']),
                                          subtitle: Text(_hint(source)),
                                          value: draft.contains(id),
                                          onChanged: draft.length >= 4 &&
                                                  !draft.contains(id)
                                              ? null
                                              : (value) => update(() {
                                                    if (value == true) {
                                                      draft.add(id);
                                                    } else {
                                                      draft.remove(id);
                                                    }
                                                  }));
                                    })),
                      ])),
                  actions: [
                    TextButton(
                        onPressed: () => Navigator.pop(ctx),
                        child: Text(t('取消', 'Cancel'))),
                    FilledButton(
                        key: const Key('ref-pick-confirm'),
                        onPressed: draft.isEmpty
                            ? null
                            : () => Navigator.pop(ctx, draft),
                        child: Text(t('选用 ${draft.length} 个库',
                            'Use ${draft.length} sources'))),
                  ]);
            }));
    if (!mounted || chosen == null) return;
    _selected
      ..clear()
      ..addAll(chosen);
    _clearResults();
    if (current.query.isEmpty) {
      _focus.requestFocus();
    } else {
      await _runSelected();
    }
  }

  List<String> _hosts(String key) => switch (_sources[key]?['mode']) {
        'crossref' => const ['api.crossref.org'],
        'optics' => const ['raw.githubusercontent.com', 'refractiveindex.info'],
        'heas' => const ['heas.labs.gt.ac.cn'],
        'cod' => const ['www.crystallography.net'],
        'optimade' => [
            switch (key) {
              'materials_project' => 'optimade.materialsproject.org',
              'optimade' => 'www.crystallography.net',
              'nomad' => 'nomad-lab.eu',
              'oqmd' => 'oqmd.org',
              _ => 'aflow.org'
            }
          ],
        _ => [Uri.parse(_sources[key]!['url']).host],
      };

  Future<bool> _allow(List<String> providers, String query,
      {bool single = false, bool refresh = false}) async {
    if (_confirming || !mounted) return false;
    _confirming = true;
    try {
      final allowed = await McpLocalOnly.push(
          Navigator.of(context, rootNavigator: true),
          DialogRoute<bool>(
              context: context,
              builder: (ctx) => AlertDialog(
                      insetPadding: const EdgeInsets.all(16),
                      scrollable: true,
                      title: Text(single
                          ? t('获取这一条记录', 'Get this record')
                          : t('核对联网检索', 'Review online search')),
                      content: SizedBox(
                        width: 480,
                        child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Text(
                                  single
                                      ? t('发送记录编号', 'Record ID')
                                      : t('检索词', 'Query'),
                                  style: Theme.of(ctx).textTheme.labelMedium),
                              SelectableText(query,
                                  style: Theme.of(ctx)
                                      .textTheme
                                      .titleMedium
                                      ?.copyWith(fontWeight: FontWeight.bold)),
                              const Divider(height: 24),
                              for (final key in providers) ...[
                                Text(
                                    '${_sourceName(key)} · ${_hosts(key).join(" / ")}'),
                                if (_sources[key]?['mode'] == 'optics')
                                  Text(single
                                      ? t('从官方数据源获取选中的记录。',
                                          'Get the selected record from official sources.')
                                      : t('从官方数据源读取公开目录，检索词只在本机筛选。',
                                          'Load the official public catalog. Filtering stays local.')),
                                if (key == 'heas')
                                  Text(t('HEAS 会记录 API 请求。仅发送输入的公开检索词或编号。',
                                      'HEAS logs API requests. Only your public search term or ID is sent.')),
                                const SizedBox(height: 8),
                              ],
                              if (refresh)
                                Text(single
                                    ? t('从原来源重新获取这条记录，失败时不替换为旧预览。',
                                        'Fetch this record from its source. A failed request will not substitute an earlier preview.')
                                    : t('仅刷新以上来源。连接失败时会注明沿用的记录和时间。',
                                        'Refresh only the listed source. If offline, previous records are marked with their time.')),
                              Text(
                                  t('只按以上范围联网。请勿填写个人信息、未公开样品名或密钥。',
                                      'Do not include personal data, private sample names or secrets.'),
                                  style: Theme.of(ctx).textTheme.bodySmall),
                            ]),
                      ),
                      actions: [
                        TextButton(
                            key: const Key('ref-cancel-network'),
                            onPressed: () => Navigator.pop(ctx, false),
                            child: Text(t('取消', 'Cancel'))),
                        FilledButton(
                            key: const Key('ref-allow-network'),
                            onPressed: () => Navigator.pop(ctx, true),
                            child: Text(refresh
                                ? t('确认刷新', 'Refresh')
                                : single
                                    ? t('获取并预览', 'Get and preview')
                                    : t('开始检索', 'Search'))),
                      ])));
      return allowed == true && mounted;
    } finally {
      _confirming = false;
    }
  }

  Future<void> _runSelected() async {
    final p = _tabs['sources']!;
    final q = p.query;
    final ids = [..._selected];
    final before = _searchEpoch;
    if (_submitting || ids.isEmpty || !online) return;
    if (q.isEmpty) {
      _focus.requestFocus();
      _message(t('请先输入检索词。', 'Enter a keyword first.'));
      return;
    }
    if (!await _allow(ids, q)) return;
    if (!mounted || q != p.query || !online || before != _searchEpoch) return;
    if (p.controller.hasClients) p.controller.jumpTo(0);
    final stamp = ++_searchEpoch;
    _refresh(() {
      _lookups.clear();
      p.rows.clear();
      for (final key in ids) {
        _lookups[key] = _ProviderSearch();
      }
    });
    await Future.wait(ids.map(
        (key) => _querySource(key, q, stamp, _lookups[key]!, refresh: false)));
  }

  Future<void> _retry(String key) async {
    final previous = _lookups[key];
    if (!online || previous == null || previous.waiting) return;
    final stamp = _searchEpoch, q = current.query;
    if (!await _allow([key], q, refresh: true)) return;
    if (!mounted ||
        !online ||
        stamp != _searchEpoch ||
        current.query != q ||
        !identical(_lookups[key], previous)) return;
    final request = _ProviderSearch.refresh(previous);
    _refresh(() => _lookups[key] = request);
    await _querySource(key, q, stamp, request, refresh: true);
  }

  Future<void> _querySource(
      String key, String query, int stamp, _ProviderSearch request,
      {required bool refresh}) async {
    final p = _tabs['sources']!;
    bool active() =>
        mounted &&
        online &&
        _searchEpoch == stamp &&
        request.waiting &&
        identical(_lookups[key], request) &&
        query == p.query;
    try {
      final result = await _withAccess('online', {
        'source': key,
        'query': query,
        'limit': 18,
        'confirm': true,
        if (refresh) 'refresh': true
      },active);
      if (!active()) return;
      final rows = (result['items'] as List).cast<_Row>();
      final keys =
          p.rows.where((r) => r['source'] != key).map((r) => r['key']).toSet();
      final ids = <String>{};
      bool present(Object? value) => value is String && value.trim().isNotEmpty;
      if (result['source'] != key ||
          rows.length > 18 ||
          rows.any((r) =>
              r['source'] != key ||
              r['kind'] != 'online' ||
              !present(r['key']) ||
              !keys.add(r['key']) ||
              !present(r['id']) ||
              !ids.add(r['id']) ||
              !present(r['title']) ||
              r['summary'] is! String ||
              r['format'] is! String ||
              r['fields'] is! Map)) {
        throw ApiError(t('来源或记录编号不符。', 'Unexpected source or record ID.'));
      }
      final raw = result['checkedAt'];
      final time = raw is String ? DateTime.tryParse(raw)?.toLocal() : null;
      final reported = result['transport'];
      final host = reported is String && _hosts(key).contains(reported)
          ? reported
          : null;
      _refresh(() {
        // Preserve the position of other providers. A refresh replaces only
        // this provider, and only after its complete response was verified.
        final position = p.rows.indexWhere((r) => r['source'] == key);
        p.rows.removeWhere((r) => r['source'] == key);
        p.rows.insertAll(position < 0 ? p.rows.length : position, rows);
        request
          ..phase = _SearchPhase.complete
          ..cached = result['cached'] == true || result['stale'] == true
          ..stale = result['stale'] == true
          ..checkedAt = time?.toString().split('.').first
          ..host = host;
      });
    } catch (e) {
      if (active()) {
        _refresh(() {
          request
            ..phase = _SearchPhase.failed
            ..error = chartMessage('$e');
        });
      }
    }
  }

  Future<void> _reader(_Row source, {String term = '', String? address}) async {
    final key = source['id'] as String;
    try {
      final url = address ??
          (await _call('reader', {'source': key, 'query': term}))['url']
              as String;
      if (!mounted) return;
      if (key == 'nist' && term.isNotEmpty && !await _allow([key], term))
        return;
      if (!mounted) return;
      if (_hasPortal(source)) {
        await McpLocalOnly.during(()=>_portal(source,url,term));
        return;
      }
      await showReferenceReader(context,
          source: key,
          title: source['title'],
          url: url,
          hosts: (source['hosts'] as List).cast<String>(),
          english: widget.english,
          query: term);
    } catch (e) {
      _message(chartMessage('$e'));
    }
  }
}
