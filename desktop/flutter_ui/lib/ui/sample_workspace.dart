part of 'projects.dart';

/// Project documents and temporary quick files never share a selection. All
/// state below is owned by the library instance, not by the application theme.
extension SampleWorkspace on ProjectsState {
  StudioHub get _hub => widget.studio!;
  String _t(String zh, String en) => widget.english ? en : zh;
  void bindDraftFolder() => _sessions.bindDraftFolder();
  String? get sampleTitle => _project?['name']?.toString();
  bool get sheetActive =>
      _sheetDock.asset != null &&
      _sheetDock.asset == _assetId &&
      _result == null;
  MicroDocument? get _photoTarget {
    final asset = _source(_assetId);
    if (id == null || asset == null || asset['kind'] != 'gem' ||
        !const {null,'gem',microOp}.contains(_result?['operation'])) return null;
    return _microSessions.items[MicroStudioSessions.key(id!,asset,_microParent(asset))];
  }

  CrystalDocument? get _crystalTarget {
    final asset = _source(_assetId);
    if (id == null || asset == null || asset['kind'] != 'structure' ||
        !const {null,'section','cell','sites'}.contains(_result?['operation'])) return null;
    return _crystalSessions.items[CrystalStudioSessions.identity(id!,asset,_result,_inLesson)];
  }

  bool editorHistory(bool redo) {
    if (_busy) return true;
    final photo = _photoTarget, crystal = _crystalTarget;
    if (sheetActive) {
      _sheetDock.history(redo);
    } else if (photo != null) {
      photo.geometryHistory(redo);
    } else if (crystal != null) {
      redo ? crystal.redoPick() : crystal.undoPick();
    } else if (_scope case final SpectrumDocument spectrum when !spectrum.controlsLocked) {
      spectrum.history(redo);
    } else {
      return false;
    }
    return true;
  }

  Set<String> get _checked =>
      id == null ? <String>{} : _sessions.checks.putIfAbsent(id!, () => {});
  List<Map<String, dynamic>> get _assets =>
      (_project?['assets'] as List? ?? []).cast<Map<String, dynamic>>();
  List get _records => _project?['results'] as List? ?? [];
  SpectrumDocument? get _scope {
    final a = _source(_assetId);
    if (id == null || a == null || !SpectrumSessions.compatible(a, _result))
      return null;
    return _sessions.items[SpectrumSessions.identity(id!, a, _result)];
  }

  ({double value, String unit})? get referenceCursor {
    final doc = _scope;
    final i = doc?.cursor;
    if (doc == null || doc.original == null || doc.kind != 'raman' ||
        doc.running || i == null || i < 0 || i >= doc.input.x.length) return null;
    return (value: doc.input.x[i].toDouble(), unit: doc.xUnit);
  }

  CommandContext get commandContext {
    final doc = _scope;
    final photo = _photoTarget, crystal = _crystalTarget;
    return CommandContext(
        projectId: id,
        documentId: layout.active,
        selectionId: jsonEncode([
          _checked.toList()..sort(),
          if (sheetActive) _sheetDock.selectionId,
          if (photo != null) [photo.photoHash,photo.revision,photo.chosen,photo.editing,photo.tool],
          if (crystal != null) [crystal.viewId,crystal.picks,crystal.paths.length,
              crystal.tool,crystal.objectKind,crystal.objectIndex,crystal.element],
          if (doc != null) [
            doc.channel, doc.editVersion, doc.selection?.$1, doc.selection?.$2,
            doc.operation, doc.cursor, doc.applied?.raw['output_sha256']
          ],
        ]),
        sample: id != null,
        hasPhoto: _microHasPhoto,
        asset: _source(_assetId),
        result: _result,
        busy: _busy || doc?.running == true,
        selection: doc?.selection != null,
        checked: _checked.length,
        draft: doc?.hasDraft ?? false,
        preview: doc?.canApply ?? false,
        pending: doc != null &&
            !doc.frozen &&
            (doc.fromParent ||
                doc.hasDraft ||
                doc.preview != null ||
                doc.invalid.isNotEmpty),
        frozen: doc?.frozen ?? false,
        canFreeze: doc?.canArchive ?? false,
        locked: doc?.original?.locked ?? false,
        exportable: doc?.original?.raw['exportable'] != false,
        undo: !_busy && (sheetActive ? _sheetDock.canUndo :
            photo?.canUndoGeometry ?? crystal?.canUndoPoint ?? doc?.canUndo ?? false),
        redo: !_busy && (sheetActive ? _sheetDock.canRedo :
            photo?.canRedoGeometry ?? crystal?.canRedoPoint ?? doc?.canRedo ?? false),
        reopen: layout.closed.isNotEmpty,
        versions:
            _result != null && versionChoices(_result!, _records).isNotEmpty);
  }

  /// The result is allowed to enter its own library record even if the user
  /// has already left. Never change the new active document on completion.
  Future<void> _afterFreeze(SpectrumPacket packet) async {
    final sample = packet.source['project'], file = packet.source['asset'];
    if (!mounted || sample != id) return;
    final before = layout.active;
    try {
      final result = await api.getJson(
              '${ProjectsState.base}/project/result?id=$sample&result=${packet.result}')
          as Map<String, dynamic>;
      final refreshed =
          await api.getJson('${ProjectsState.base}/project?id=$sample')
              as Map<String, dynamic>;
      if (!mounted || id != sample) return;
      if (refreshed['id'] != sample ||
          result['project'] != sample ||
          result['asset'] != file ||
          result['id'] != packet.result ||
          result['params']?['provenance']?['output_sha256'] !=
              packet.raw['output_sha256']) {
        throw const FormatException('刷新时版本校验不一致，请在任务中心核对。');
      }
      _studioChanged(() {
        if (_busy) {
          _notice = '归档成功 · ${packet.result}，完成当前任务后可在任务中心打开。';
          return;
        }
        _project = refreshed;
        if (before == file &&
            before == layout.active &&
            _assetId == file &&
            _result == null) {
          _showResult(result);
        }
        _notice = _t(
            '已归档 · v${packet.raw['version']} · ${shortId(packet.result)}',
            'Archived · v${packet.raw['version']} · ${shortId(packet.result)}');
      });
    } catch (e) {
      if (mounted && id == sample)
        _studioChanged(() => _notice = '已完成归档，请刷新核对 · $e');
    }
  }

  Widget _trackHistory(Listenable doc, Widget content) =>
      ListenableBuilder(listenable: doc, child: content, builder: (_, child) {
        _signal(_scope);
        return child!;
      });

  void _signal(SpectrumDocument? d) {
    final stamp = (
      id,
      _assetId,
      _result?['id'],
      _busy,
      d?.running,
      d?.canUndo,
      d?.canRedo,
      d?.hasDraft,
      d?.pending,
      _sheetDock.canUndo,
      _sheetDock.canRedo,
      _sheetDock.dirty,
      _photoTarget?.canUndoGeometry, _photoTarget?.canRedoGeometry,
      _crystalTarget?.canUndoPoint, _crystalTarget?.canRedoPoint
    );
    if (stamp == _lastSignal) return;
    _lastSignal = stamp;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) widget.onStudioChange?.call();
    });
  }

  String _label(OpenDocument doc) {
    final asset = _source(doc.asset);
    final file = asset?['name']?.toString() ?? shortId(doc.asset);
    final record = _records.where((r) => r['id'] == doc.result).firstOrNull;
    final live = asset == null || doc.result != null
        ? null
        : _sessions.items[SpectrumSessions.identity(id!, asset, null)];
    final name = _assets.where((f) => f['name'] == file).length > 1
        ? '${shortId(doc.asset)} · $file'
        : file;
    if (record == null) {
      if (live?.fromParent == true)
        return '${_t('预处理', 'Processed')} v${live!.original!.source['parent_version']} · $name';
      if (asset?['kind'] == 'gem') return '${_t('原件', 'Source')} · $name';
      return live?.hasDraft == true ? '${_t('草稿', 'Draft')} · $name' : name;
    }
    final method = switch (record['operation']) {
      'gem' => _t('观察', 'Observation'),
      'microscopy' => _t('显微测量', 'Microscopy'),
      'section' => _t('切片测量', 'Section'),
      'preprocess' => _t('预处理', 'Processed'),
      'peaks' => _t('找峰', 'Peaks'),
      'fit' => _t('拟合', 'Fit'),
      _ => resultOperationLabel(record['operation'], _methods, widget.english)
    };
    return 'v${record['params']?['provenance']?['version'] ?? "?"} · $method · $name';
  }

  void _chooseFile(String file) {
    if (_busy || _source(file) == null) return;
    _frame.currentState?.dismiss();
    _studioChanged(() => _selectSource(file));
  }

  String _mark(String text) => text == '未标注' ? _t('未标注', 'Unspecified') : text;

  String _sourceDetails(Map? asset, SpectrumDocument? doc) {
    final packet = doc?.original;
    final metadata = asset?['metadata'];
    final resultChannel = _result?['params']?['channel'];
    return [
      if (asset != null)
        '${_t('测点', 'Point')}  ${_mark(pointOf(asset))}  ·  ${_t('测次', 'Run')}  ${_mark(runOf(asset))}',
      if (doc != null &&
          packet != null &&
          packet.source['channel'] == doc.channel) ...[
        '${_t('通道', 'Channel')} ${doc.channel + 1}  ·  ${packet.source['channel_name'] ?? packet.input.name}',
        '${doc.rangeInput == null ? _t('当前范围', 'Current range') : _t('已确认范围', 'Confirmed range')}  ${doc.range.$1} – ${doc.range.$2} ${packet.xUnit}',
        if (packet.yUnit.isNotEmpty)
          '${_t('原信号单位', 'Input signal unit')}  ${packet.yUnit}',
        if (packet.source['parent'] != null)
          '${_t('上游结果', 'Parent result')}  ${packet.source['parent']}',
      ] else ...[
        if (resultChannel is int && resultChannel >= 0)
          '${_t('通道', 'Channel')} ${resultChannel + 1}',
        if (metadata?['axis'] != null)
          '${_t('横轴', 'Axis')}  ${metadata['axis']}',
        if (metadata?['conditions']?['intensity_unit'] != null)
          '${_t('原信号单位', 'Input signal unit')}  ${signalUnitLabel(metadata['conditions']['intensity_unit'].toString(), widget.english)}',
      ],
      if (doc != null && doc.invalid.isNotEmpty)
        _t('还有未确认的输入。以上为上次确认的数值。',
            'Pending inputs are excluded. Values above are the last confirmed ones.'),
      if (id != null) '${_t('样品', 'Sample')}  $id',
      if (asset?['id'] != null) '${_t('原件', 'Asset')}  ${asset!['id']}',
      if (_result?['id'] != null) '${_t('结果', 'Result')}  ${_result!['id']}',
      if (asset?['sha256'] != null) 'SHA-256  ${asset!['sha256']}',
    ].join('\n');
  }

  Widget _studioWorkspace(List<Map<String, dynamic>> assets, List records,
      Map<String, dynamic>? active, Widget info, String? derivedLabel) {
    final h = _hub;
    final project = id;
    final sourceId = active?['id'];
    final doc = project != null &&
            active != null &&
            SpectrumSessions.compatible(active, _result)
        ? _sessions.obtain(project, active, _result)
        : null;
    final current = layout.find(layout.active);
    final pin = layout.find(layout.pinned);
    final canPin = pin != null && pin.id != current?.id;
    return ListenableBuilder(
        listenable: Listenable.merge([_sessions, h, _sheetDock]),
        builder: (ctx, _) {
          _signal(doc);
          final version = _result?['params']?['provenance']?['version'];
          final savedSheet = active?['kind'] == 'table' &&
              active?['metadata']?['sheet'] is Map;
          final crumb = [
            if (project != null) ...[
              _t('样品库', 'Library'),
              sampleTitle ?? shortId(project)
            ],
            if (active != null) ...[
              if (active['name'] != null) '${active['name']}',
              if (_result != null)
                '${resultOperationLabel(_result!['operation'], _methods, widget.english)} v${version ?? '—'}'
              else if (doc?.fromParent == true)
                '${_t('预处理', 'Processed')} v${doc!.original!.source['parent_version']} › ${_t('派生编辑', 'New analysis')}'
              else if (savedSheet)
                _t('派生版本', 'Derived version')
              else
                derivedLabel ?? _t('原件', 'Source'),
              if (_kinds.containsKey(active['kind']))
                widget.english
                    ? kindLabel(active['kind'], true)
                    : _kinds[active['kind']],
            ]
          ].whereType<String>().join('  ›  ');
          final tree = StudioSources(
              hub: h,
              samples: _projects,
              selected: project,
              assets: assets,
              active: sourceId,
              record: _result?['id'],
              records: records,
              pinned: layout.pinned,
              operationNames: _methods,
              busy: _busy,
              checked: _checked,
              pickProject: (value) {
                _frame.currentState?.dismiss();
                _work(() => _pick(value));
              },
              pickSource: _chooseFile,
              pickResult: (key) {
                _frame.currentState?.dismiss();
                _work(() => _readResult(key));
              },
              popMenu: _sourceMenu,
              reviewChecks: _reviewChecks,
              check: (key) => _studioChanged(() {
                    if (!_checked.remove(key)) _checked.add(key);
                  }));
          final op = _result?['operation'];
          final diffraction =
              const {'structure', 'xrd'}.contains(active?['kind']) &&
                  const {'multiphase', 'compare', 'difference', 'simulate'}
                      .contains(op);
          // A crystal_view is a saved [uvw] projection in its own reference
          // frame. Its result preview and CrystalSync reopen that exact pose.
          // The 3D studio instead edits a cell or a saved (hkl) section.
          final crystal = active?['kind'] == 'structure' &&
              const {null, 'section', 'cell', 'sites'}
                  .contains(op);
          final worksheet = active?['kind'] == 'table' && _result == null;
          final model = const {quantitationOp, plsOp}.contains(op);
          final photo = active?['kind'] == 'gem' &&
              const {null, 'gem', 'microscopy'}.contains(op);
          final editor = active == null
              ? StudioWelcome(
                  hub: h,
                  hasSample: project != null,
                  canResume: _projects.isNotEmpty)
              : worksheet
                  ? _worksheet(active)
                  : doc != null
                      ? _spectrumPane(doc, info)
                      : diffraction
                          ? _xrdEditor(active)
                          : model
                              ? _modelEditor(active, _result!)
                              : photo
                                  ? _microEditor(active)
                                  : crystal
                                      ? _crystalEditor(active)
                                      : _otherEditor(active);
          final properties = active == null
              ? null
              : worksheet
                  ? _sheetProperties(active, info)
                  : diffraction
                      ? _xrdInspector(active, info)
                      : photo
                          ? _microInspector(active, info)
                          : crystal
                              ? _crystalInspector(active, info)
                              : doc == null
                                  ? _assetInspector(active, info)
                                  : SpectrumInspector(
                                      key: ValueKey((doc, doc.inspectTool)),
                                      doc: doc,
                                      english: widget.english,
                                      expert: h.expert,
                                      run: h.run,
                                      metadata: info);
          final message = h.warning ?? _notice;
          final toolbar = worksheet
              ? _sheetDock.asset == sourceId && _sheetDock.dirty
                  ? _t('工作表草稿 · 未归档', 'Worksheet draft')
                  : savedSheet
                      ? _t('派生表只读 · 修改后另存', 'Read-only version · save edits as new')
                      : _t('原件只读 · 可另存派生表', 'Read-only source · save a derived table')
              : doc == null
                  ? null
                  : doc.frozen
                      ? '${_t('已归档', 'Archived')} · v${version ?? '—'}'
                      : spectrumState(doc, widget.english);
          final status = Material(
              color: Theme.of(context).colorScheme.surface,
              child: Row(children: [
                StudioAction(_t('任务', 'Tasks'), commandIcon('sample.tasks'), _openTasks),
                const SizedBox(width: 5),
                Expanded(
                    child: Tooltip(
                        message: message,
                        child: InkWell(
                            onTap: _openTasks,
                            child: Text(
                                message.isNotEmpty
                                    ? message.replaceAll('\n', '  ·  ')
                                    : [
                                        if (project != null) ...[
                                          '${assets.length} ${_t('份原件', 'files')}',
                                          '${records.length} ${_t('项结果', 'results')}'
                                        ],
                                        if (_checked.isNotEmpty)
                                          '${_t('批量已选', 'Batch')} ${_checked.length}',
                                        if (canPin)
                                          _t('分屏对照', 'Split comparison'),
                                        if (active?['metadata']?['quality']
                                                ?['points']
                                            case final int n)
                                          '$n ${_t('点', 'points')}',
                                        if (project == null)
                                          _t('本机工作台 · 数据仅保存在本地',
                                              'Local workspace'),
                                      ].join('   ·   '),
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: TextStyle(
                                    fontSize: 12.5,
                                    color: Theme.of(context)
                                        .colorScheme
                                        .onSurfaceVariant))))),
                if (doc?.running == true && doc?.cancellable == true)
                  StudioAction(
                      _t('取消', 'Cancel'), Icons.cancel_outlined, doc!.cancel),
                if (project != null)
                  StudioAction(_t('导出历史', 'Exports'), commandIcon('outputs'),
                      () => h.run('outputs')),
                StudioAction(_t('引导', 'Guide'), Icons.route_outlined,
                    () => h.change(() => h.guide = !h.guide),
                    selected: h.guide),
              ]));
          return DocumentShortcuts(
              key: const Key('research-workspace'),
              layout: layout,
              busy: _busy,
              select: (d) => _work(() => _activate(d)),
              close: (d) => _work(() => _closeDocument(d)),
              child: StudioFrame(
                  key: _frame,
                  hub: h,
                  layout: layout,
                  tree: tree,
                  editor: canPin ? _split(editor, pin) : editor,
                  inspector: properties,
                  save: _saveLayout,
                  change: _layoutChange,
                  caption: crumb.isEmpty ? _t('工作台', 'Workspace') : crumb,
                  contextTip: crumb,
                  sourceDetails: _sourceDetails(active, doc),
                  enabled: !_busy,
                  status: toolbar ??
                      (active == null
                          ? ''
                          : _result == null
                              ? _t('原件只读', 'Read only')
                              : _t('已归档', 'Archived')),
                  busy: _taskRunning,
                  hasTabs: assets.isNotEmpty,
                  childBar:
                      _guiding && _project?['tutorial'] != null && !h.recipe
                          ? _exampleBar(_project!['tutorial'])
                          : h.guide || h.recipe
                              ? _steps(active)
                              : null,
                  actions: [
                    if (_project?['tutorial'] != null)
                      StudioAction(
                          _t('示例步骤', 'Tutorial'),
                          Icons.school_outlined,
                          () => _guidePopup(_project!['tutorial']),
                          iconOnly: true,
                          key: const Key('lesson-open')),
                    if (_result != null)
                      StudioAction(
                          _t('版本详情', 'Archive details'),
                          Icons.description_outlined,
                          () => _recordDetails(_result!),
                          iconOnly: true),
                  ],
                  footer: status,
                  tabs: DocumentBar(
                      layout: layout,
                      english: widget.english,
                      toggleTree: () => _frame.currentState?.showTree(),
                      toggleInspector: () =>
                          _frame.currentState?.showInfo(toggle: true),
                      label: _label,
                      busy: _busy,
                      select: (d) => _work(() => _activate(d)),
                      close: (d) => _work(() => _closeDocument(d)),
                      change: _layoutChange)));
        });
  }

  Widget _worksheet(Map<String, dynamic> asset) {
    final sample = id!;
    final key = asset['id'] as String;
    return SheetEditor(
        key: ValueKey((sample, key, asset['sha256'])),
        api: api,
        project: sample,
        asset: asset,
        dock: _sheetDock,
        english: widget.english,
        inspect: () => _frame.currentState?.showInfo(),
        onCommand: _hub.run,
        initialView: layout.sheetViews[key],
        pinnedSource: layout.find(layout.pinned)?.asset,
        references: [
          for (final a in _assets)
            if (a['kind'] == 'table' && a['id'] != key) a
        ],
        onViewport: (position) {
          if (!mounted || id != sample) return;
          layout.rememberSheet(key, position);
          _saveLayout();
        },
        onDerived: (saved) async {
          if (!mounted || id != sample) return;
          final canSwitch = _assetId == key && _result == null;
          await _work(() async {
            await _pick(sample);
            if (!mounted || id != sample) return;
            if (_source(saved)?['kind'] != 'table')
              throw const FormatException('未找到保存的工作表，请刷新样品。');
            _studioChanged(() {
              if (canSwitch && _assetId == key && _result == null)
                _selectSource(saved);
              _notice = _t('已保存派生版本，原件与旧结果保持不变。',
                  'Derived version saved. Source and older results are preserved.');
            });
          });
        });
  }

  Widget _sheetProperties(Map<String, dynamic> asset, Widget info) =>
      _sheetDock.inspector(
          asset['id'],
          Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            SheetRevisions(
                project: _project!,
                active: asset['id'],
                busy: _busy,
                recalculate: (task) => _work(() => _recalculateSheet(task)),
                openResult: (key) => _work(() => _readResult(key))),
            _assetInspector(asset, info)
          ]));
  Widget _spectrumPane(SpectrumDocument doc, Widget info) {
    if (doc.original == null &&
        doc.error != null &&
        doc.frozen &&
        _result != null) {
      return Material(
          child: ListView(padding: const EdgeInsets.all(12), children: [
        StudioNotice(doc.error!, error: true),
        _resultView(_result!)
      ]));
    }
    final guide = _project?['tutorial'];
    return SpectrumView(
        recommended: guide is Map && _guiding && !_hub.recipe
            ? _guideTarget(guide, _nextLesson(guide)) : null,
        key: ValueKey((doc.project, doc.key, doc.result)),
        doc: doc,
        english: widget.english,
        run: _hub.run,
        onInspector: () => _frame.currentState?.showInfo(),
        onCommands: () => _hub.directory(area: 'tools'),
        contextFor: () => commandContext,
        expert: _hub.expert,
        tableHeight: _hub.tableHeight,
        resizeTable: (v) => _hub.change(() => _hub.tableHeight = v));
  }

  Widget _split(Widget main, OpenDocument pin) =>
      LayoutBuilder(builder: (ctx, box) {
        final other = _source(pin.asset);
        final result = pin.result == null
            ? null
            : _records
                .whereType<Map>()
                .where((r) => r['id'] == pin.result)
                .firstOrNull;
        Widget reference = ReferencePane(
            key: ValueKey((id, pin.id, pin.view)),
            english: widget.english,
            api: api,
            project: id!,
            doc: pin,
            title: _label(pin),
            source: pin.view == 'source' && other?['metadata']?['large'] == true
                ? ListenableBuilder(
                    listenable: _spectrumChanges,
                    builder: (_, __) => SpectrumReference(
                        key: ValueKey((id, pin.id, layout.active)),
                        api: api,
                        project: id!,
                        source: other!,
                        original: SourceView(
                            api: api, project: id!, asset: pin.asset),
                        initial: pin.spectrum,
                        primary: _tab == '原始数据' ? _source(_assetId) : null,
                        viewport: layout.find(layout.active)?.spectrum ??
                            (_result?['operation'] == 'spectrum_window'
                                ? _result!['params']
                                : null)))
                : null);
        if (other != null &&
            (pin.result == null || result != null) &&
            SpectrumSessions.compatible(other, result)) {
          final side = _sessions.obtain(id!, other, result);
          final child = side.original == null
              ? Center(
                  child: side.error == null
                      ? const CircularProgressIndicator()
                      : Text(side.error!))
              : SpectrumCanvas(
                  key: ValueKey(side),
                  doc: side,
                  english: widget.english,
                  lines: plotLines(
                      side, widget.english, Theme.of(ctx).colorScheme),
                  axisTitle: '${side.original!.source['axis']}',
                  onContextMenu: (_) {});
          reference = Material(
              child: Column(children: [
            Row(children: [
              Expanded(
                  child: Text(_label(pin),
                      maxLines: 1, overflow: TextOverflow.ellipsis)),
              StudioAction(_t('切换到对照文档', 'Activate comparison'),
                  Icons.open_in_new, () => _work(() => _activate(pin)),
                  iconOnly: true)
            ]),
            Expanded(child: IgnorePointer(child: child))
          ]));
        }
        if (box.maxWidth < 640) {
          if (box.maxHeight >= 550)
            return Column(children: [
              Expanded(child: main),
              const Divider(height: 2),
              Expanded(child: reference)
            ]);
          return _CompactComparison(
              key: ValueKey((pin.id, layout.active)),
              english: widget.english,
              main: main,
              reference: reference,
              clear: () => _layoutChange(() => layout.pinned = null));
        }
        final width = math.max(622.0, box.maxWidth - 12);
        return Row(children: [
          SizedBox(
              width: (width * layout.ratio).clamp(310, width - 310).toDouble(),
              child: main),
          PanelGrip(
              move: (d) => _studioChanged(() =>
                  layout.ratio = (layout.ratio + d / width).clamp(.3, .7)),
              save: _saveLayout),
          Expanded(child: reference)
        ]);
      });

  Widget _steps(Map? active) {
    final h = _hub;
    final commands = h.recipe
        ? ['workflow', 'batch', 'sample.tasks', 'result.template', 'outputs']
        : [
            'import',
            switch (active?['kind']) {
              'structure' => 'crystal',
              'table' => 'table',
              'gem' => 'observe',
              'xrd' => 'xrd',
              _ => 'preprocess'
            },
            switch (active?['kind']) {
              'structure' => 'section',
              'table' => 'sheet_plot',
              'gem' => 'micro',
              'xrd' => 'width_standard',
              _ => 'peaks'
            },
            'publication',
            'report'
          ];
    return Material(
        child: Wrap(spacing: 6, children: [
      for (final (i, key) in commands.indexed)
        StudioAction('${i + 1} · ${commandById(key).label(h.en)}',
            commandIcon(key), () => h.run(key),
            tip: commandById(key).disabled(commandContext, english: h.en) ??
                commandById(key).helpText(h.en))
    ]));
  }

  Future<void> _recordDetails(Map<String, dynamic> version) async {
    await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
                title: Text(resultOperationLabel(
                    version['operation'], _methods, widget.english)),
                insetPadding: const EdgeInsets.all(16),
                content: SizedBox(
                    width: 960,
                    height: 660,
                    child: ListView(children: [_resultView(version)])),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(ctx),
                      child: Text(_t('关闭', 'Close')))
                ]));
  }

  Widget _assetInspector(Map<String, dynamic> active, Widget info) {
    final kind = active['kind'];
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      StudioHeading(_t('当前对象', 'Selection'), icon: sourceIcon(kind)),
      SelectableText(active['name'] ?? shortId(active['id']),
          style: const TextStyle(fontWeight: FontWeight.w600)),
      StudioValue(
          _t('数据类型', 'Type'),
          widget.english && kind is String
              ? kindLabel(kind, true)
              : _kinds[kind] ?? kind),
      if (sourceConditions(active, widget.english) case final conditions when conditions.isNotEmpty)
        StudioValue(_t('采集信息', 'Acquisition'), conditions.join(' · ')),
      if (_result != null) ...[
        StudioValue(
            _t('结果', 'Result'),
            resultOperationLabel(
                _result!['operation'], _methods, widget.english)),
        StudioValue(
            _t('版本', 'Version'), _result!['params']?['provenance']?['version']),
      ],
      const Divider(),
      info,
    ]);
  }

  Widget _otherEditor(Map<String, dynamic> active) {
    final rec = _result;
    final h = _hub;
    final meta = active['metadata'] as Map? ?? {};
    final ids = <String>[
      if (rec != null) ...[
        'source',
        'publication',
        'result.csv',
        'result.json',
        'result.diff'
      ] else if (meta['large'] == true) ...[
        'open',
        'source.signals'
      ] else
        ...switch (active['kind']) {
          'structure' => [
              'crystal',
              'crystal_view',
              'adp_ellipsoids',
              'section',
              'lattice',
              'simulate',
              'sites'
            ],
          'xrd' => ['xrd', 'gsas_refine', 'gsas_profile', 'open'],
          'gsas_cif' => ['index', 'inbox'],
          'gem' => ['observe', 'compare', 'micro', 'gem.library'],
          'table' => [
              'table',
              'sheet_plot',
              'sheet_table',
              'sheet_grid',
              'spectral_map'
            ],
          _ => ['open', 'source.reread', 'stats']
        }
    ];
    Widget tools() => Wrap(spacing: 5, children: [
          for (final key in ids)
            if (commandById(key).disabled(commandContext) == null || h.expert)
              StudioAction(
                  commandById(key).label(h.en),
                  commandIcon(key),
                  _busy ? null : () => h.run(key),
                  tip: commandById(key)
                          .disabled(commandContext, english: h.en) ??
                      commandById(key).helpText(h.en)),
          StudioAction(_t('专业工具', 'Tools'), areaIcons['tools']!,
              () => h.directory(area: 'tools')),
        ]);
    final current = layout.find(layout.active);
    return Material(
        child: ListView(
            key: ValueKey((id, _assetId, rec?['id'], _tab)),
            padding: const EdgeInsets.all(12),
            children: [
          tools(),
          if (active['kind'] == 'table' || rec?['operation'] == 'paper_table')
            SheetRevisions(
                project: _project!,
                active: active['id'],
                record: rec,
                busy: _busy,
                recalculate: (task) => _work(() => _recalculateSheet(task)),
                openResult: (key) => _work(() => _readResult(key))),
          if (rec != null) ...[
            Wrap(spacing: 8, children: [
              for (final view in views.entries)
                ChoiceChip(
                    label: Text(view.value),
                    selected: _tab == view.value,
                    onSelected: _busy
                        ? null
                        : (_) => _layoutChange(() {
                              _tab = view.value;
                              current?.view = view.key;
                            }))
            ]),
          ],
          if (_tab == '原始数据' && meta['large'] == true)
            LargeSpectrum(
                key: ValueKey((id, active['id'], current?.id)),
                api: api,
                project: id!,
                asset: active['id'],
                sha: active['sha256'],
                initial: current?.spectrum,
                onViewport: (window) {
                  if (!mounted ||
                      current == null ||
                      current != layout.find(layout.active) ||
                      _assetId != active['id']) return;
                  current.spectrum = window;
                  _spectrumChanges.value++;
                  _saveLayout();
                },
                derived: (file) => _work(() async {
                      final sample = id!;
                      await _pick(sample);
                      if (mounted && id == sample)
                        _studioChanged(() => _selectSource(file));
                    }),
                saved: (result) {
                  if (!mounted || id != result['project']) return;
                  if (!_records.any((r) => r['id'] == result['id']))
                    _studioChanged(() => _records.insert(0, result));
                }),
          if (rec == null || _tab == '原始数据')
            SourceView(
                key: ValueKey(active['id']),
                api: api,
                project: id!,
                asset: active['id'])
          else if (_tab == '结果表') ...[
            if (rec['operation'] == seriesTrendOp)
              SeriesTrendView(
                  key: ValueKey(rec['id']),
                  data: rec['data'],
                  english: h.en,
                  tableOnly: true)
            else if (rec['operation'] == beamCorrectionOp)
              BeamSummary(
                  key: ValueKey(rec['id']), data: rec['data'], english: h.en)
            else ...[
              if (rec['data']?['site_differences'] case final List rows)
                SiteDifferences(rows: rows, english: h.en),
              if (rec['operation'] == colorOp)
                ColorCoordinates(rows: rec['data']?['rows'] ?? [])
              else
                RecordTable(rows: rec['data']?['rows'] ?? [])
            ]
          ] else
            _resultView(rec),
        ]));
  }
}

/// Very narrow screens keep both document states, with one full-size view
/// available at a time instead of two clipped inspectors.
class _CompactComparison extends StatefulWidget {
  const _CompactComparison(
      {super.key,
      required this.english,
      required this.main,
      required this.reference,
      required this.clear});
  final Widget main, reference;
  final bool english;
  final VoidCallback clear;
  @override
  State<_CompactComparison> createState() => _ComparisonState();
}

class _ComparisonState extends State<_CompactComparison> {
  bool comparison = false;
  @override
  Widget build(BuildContext context) => Column(children: [
        Row(children: [
          Flexible(
              child: StudioAction(widget.english ? 'A · Current' : 'A · 当前文档',
                  Icons.edit_outlined, () => setState(() => comparison = false),
                  selected: !comparison, key: const Key('split-active'))),
          Flexible(
              child: StudioAction(
                  widget.english ? 'B · Reference' : 'B · 固定对照',
                  Icons.push_pin_outlined,
                  () => setState(() => comparison = true),
                  selected: comparison,
                  key: const Key('split-reference'))),
          const Spacer(),
          StudioAction(
              widget.english ? 'Unpin' : '取消固定', Icons.close, widget.clear,
              iconOnly: true)
        ]),
        Expanded(
            child: IndexedStack(
                index: comparison ? 1 : 0,
                sizing: StackFit.expand,
                children: [
              ExcludeFocus(
                  excluding: comparison,
                  child: TickerMode(enabled: !comparison, child: widget.main)),
              ExcludeFocus(
                  excluding: !comparison,
                  child:
                      TickerMode(enabled: comparison, child: widget.reference)),
            ]))
      ]);
}
