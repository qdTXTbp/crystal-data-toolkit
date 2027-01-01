part of '../main.dart';

extension _HomeCommands on _HomePageState {
  Future<void> _handleDrop(Object? packet, {String? expectedSha256}) async {
    if (!mounted ||
        !_apiReady ||
        _setupOpen ||
        _receivingDrop ||
        _exitWork != null) return;
    final library = _library.currentState;
    if (library == null ||
        library.working ||
        ModalRoute.isCurrentOf(context) != true ||
        batching ||
        _batchStarting ||
        _structBusy ||
        fitting) {
      _notify(_studio.tr('请完成当前操作，再将文件拖入主窗口。',
          'Finish the current task, then drop files into the main window.'));
      return;
    }
    _receivingDrop = true;
    try {
      final project = library.id;
      final originalTarget = _commandContext().targetStamp;
      if (packet is! Map ||
          packet['paths'] is! List ||
          packet['count'] is! int) {
        throw const FormatException('文件清单无效。');
      }
      final paths = (packet['paths'] as List).whereType<String>().toList();
      if (paths.isEmpty ||
          paths.length > 500 ||
          packet['count'] != paths.length ||
          paths.toSet().length != paths.length) {
        throw FormatException(_studio.tr(
            '请一次拖入 1–500 个不重复的文件。', 'Drop 1–500 distinct files at a time.'));
      }
      for (final path in paths) {
        if (!RegExp(r'^[A-Za-z]:[\\/]').hasMatch(path) ||
            path.contains('\x00') ||
            await FileSystemEntity.type(path, followLinks: false) !=
                FileSystemEntityType.file) {
          throw FormatException(_studio.tr('拖放仅接受本机文件。请使用添加文件夹或常规导入。',
              'Drop local files only. Use Add folder or the normal file picker for other sources.'));
        }
      }
      if (!mounted ||
          _library.currentState != library ||
          ModalRoute.isCurrentOf(context) != true) return;
      if (project != library.id || originalTarget != _commandContext().targetStamp) {
        _notify(_studio.tr('拖入期间样品或文档已切换，请核对目标后重新拖入。',
            'The target changed. Check the sample and drop the files again.'));
        return;
      }
      if (!_research) await _showProjects();
      if (!mounted || _library.currentState != library) return;
      if (library.id != project || library.working) {
        _notify(_studio.tr('导入目标已变更或正忙，请核对目标后重新拖入。',
            'The destination changed or is busy. Check the sample and try again.'));
        return;
      }
      await library.reviewDrop(paths, expectedSha256: expectedSha256);
    } catch (e) {
      if (mounted) _notify('$e');
    } finally {
      _receivingDrop = false;
    }
  }

  CommandContext _commandContext() {
    final library = _library.currentState;
    if (_research) return library?.commandContext ?? const CommandContext();
    final path = _workspacePath;
    final selected = files.where((item) => item.path == path).firstOrNull;
    return CommandContext(
        projectId: library?.id,
        documentId: jsonEncode([tab, path, active]),
        selectionId: jsonEncode([pickedPaths.toList(), sel,
          _loCtrl.text, _hiCtrl.text, _fitLo.text, _fitHi.text]),
        quick: true,
        busy: batching ||
            _batchStarting ||
            _structBusy ||
            _structureChanging ||
            fitting,
        checked: pickedPaths.length,
        selection: sel != null,
        sample: library?.id != null,
        quickVisible: _visibleCurves.length,
        quickMeasured: !_compositionView && active != null && isCurvePath(active!),
        quickFirst: pickedPaths.firstOrNull,
        replacementLimits:
            _loCtrl.text.trim().isNotEmpty && _hiCtrl.text.trim().isNotEmpty,
        fitLimits:
            _fitLo.text.trim().isNotEmpty && _fitHi.text.trim().isNotEmpty,
        asset: path == null
            ? null
            : {
                'id': path,
                'name': selected?.name ?? path.split(RegExp(r'[\\/]')).last,
                'kind': tab == 1 ? 'structure' : _compositionView ? 'table' : selected?.kind,
                if (_compositionView) 'composition': true,
                if (tab == 1) ...{
                  'modelReady': _geom3 != null,
                  'polyhedra': _geom3?.polys.isNotEmpty == true,
                },
              });
  }

  /// Entry point for top-level, directory, lesson and keyboard commands.
  /// File-only commands never read files from an invisible project document.
  Future<void> _dispatch(String action) async {
    if (!mounted || !_apiReady) return;
    switch (action) {
      case 'command.search':
        return openPalette();
      case 'home':
        return _showProjects();
      case 'learn':
        return _learning();
      case 'manual':
        return showManual();
      case 'reference.explore':
        final source = _commandContext();
        final stamp = source.targetStamp;
        final cursor = _research ? _library.currentState?.referenceCursor : null;
        final owner = source.quick ? (true, _selectionId, tab) :
            (source.projectId, source.documentId, source.asset?['id'],
             source.asset?['sha256'], source.result?['id']);
        final next = await showReferenceDesk(context, api, english: _studio.en,
            view: _referenceViews.open(owner, asset: source.asset,
                unit: cursor?.unit, cursor: cursor?.value));
        if (!mounted || next == null) return;
        if (stamp != _commandContext().targetStamp) {
          _notify(_studio.tr('来源已切换。请回到原样品，再从参考库继续。',
              'The source changed. Return to the original sample and try again.'));
          return;
        }
        if (next.file != null) {
          return _handleDrop({'paths': [next.file!], 'count': 1},
              expectedSha256: next.sha256!);
        }
        if (next.command == 'import') {
          await _showProjects();
          if (mounted) _importCurrent();
          return;
        }
        if (next.command == 'library' && next.term != null) {
          _rruffCtrl.text = next.term!;
        }
        if (next.command != null) return _dispatch(next.command!);
        return;
      case 'mcp':
        return showMcpAccess(context, _mcp, english:_studio.en);
      case 'components':
        return showProfessionalComponents(context, api, english: _studio.en);
      case 'setup':
        return _setup();
      case 'terms':
        return showResearchTerms(context);
      case 'protect':
        return _protect();
      case 'health':
        return showHealth();
      case 'updates':
        return _showUpdates();
      case 'data.folder':
        await api.getJson('/api/openfolder?which=data');
        return;
      case 'data.root':
        return _chooseDataRoot();
      case 'theme':
        return _toggleTheme();
      case 'files':
        _switchTab(0);
        return;
      case 'quick.ternary':
        if (_research && _commandContext().asset?['kind'] == 'table') {
          return _library.currentState!.runStudio(action);
        }
        if (!_research && tab != 1 && active != null &&
            RegExp(r'\.(csv|tsv|txt|dat)$', caseSensitive: false).hasMatch(active!)) {
          if (_compositionView) return _openWorkbench();
          _showComposition();
          return;
        }
        return addFiles(composition: true);
      case 'quick.add':
        await addFiles();
        return;
      case 'quick.folder':
        await addFolder();
        return;
      case 'quick.recent':
        return showRecent();
      case 'import':
        _importCurrent();
        return;
      case 'library':
      case 'cif':
      case 'structure':
      case 'data':
      case 'open':
      case 'plot':
      case 'quick':
      case 'spectrumReport':
        return _navigate(action);
      case 'assistant':
        if (!_research || _library.currentState?.id == null)
          return _researchAssistant();
      case 'crystal':
        if (!_research) return _navigate(action);
    }
    if (action.startsWith('quick.') || action == 'rruff' || action == 'rod') {
      if (_research) throw const FormatException('请先在快速文件工作区打开对应的原件。');
      switch (action) {
        case 'quick.workbench':
          return _openWorkbench();
        case 'quick.sheet':
          return _showSheet();
        case 'quick.xrd':
          return _quickXrd();
        case 'quick.xrdCompare':
          return runXrdCompare();
        case 'quick.archive':
          return _archiveCurrent();
        case 'quick.quant':
          return runQuant();
        case 'quick.peakSearch':
          return runPeakSearch();
        case 'quick.replace':
          return runReplace();
        case 'quick.fit':
          return runFit();
        case 'quick.fitRange':
          return runFit(requireRange: true);
        case 'quick.peakTable':
          return _openPeakTable();
        case 'quick.snapshot':
          return _saveCurrentView();
        case 'quick.molecule':
          return _openMolEditor();
        case 'quick.element':
          _shellChange(() {
            _research = false;
            tab = 2;
          });
          final element = await _pickElementBig();
          if (mounted && element != null) _toggleElem(element);
          return;
        case 'quick.clearElements':
          _shellChange(elemPicked.clear);
          _refreshPreview(
              w: _lastCanvasSize?.width ?? 1200,
              h: _lastCanvasSize?.height ?? 700);
          return;
        case 'quick.palette':
          const seq = ['okabe', 'morandi', 'npg', 'tableau', 'mono'];
          _shellChange(() =>
              advPalette = seq[(seq.indexOf(advPalette) + 1) % seq.length]);
          _refreshPreview(
              w: _lastCanvasSize?.width ?? 1200,
              h: _lastCanvasSize?.height ?? 700);
          return;
        case 'quick.group':
          _shellChange(
              () => treeMode = treeMode == 'folder' ? 'type' : 'folder');
          return;
        case 'quick.figure':
          return exportFigure();
        case 'quick.panels':
          return exportPanels();
        case 'quick.animation':
          return exportAnim();
        case 'quick.export.cif':
        case 'quick.export.html':
          return _exportStruct(action.split('.').last);
        case 'quick.export.png':
        case 'quick.export.svg':
        case 'quick.export.pdf':
        case 'quick.export.csv':
        case 'quick.export.xlsx':
        case 'quick.export.peaks':
          return doExport(action.split('.').last);
        case 'quick.report':
          return makeReport();
        case 'quick.batch':
          return startBatch();
        case 'quick.mineral':
          return _runMineralSearch();
        case 'rruff':
          return _runRruff();
        case 'rod':
          return _searchRod();
        case 'quick.average':
        case 'quick.subtract':
        case 'quick.concat':
        case 'quick.similarity':
          return runOp(action.substring(6));
        case 'quick.identify':
        case 'quick.identify_batch':
        case 'quick.pair':
        case 'quick.pair_batch':
        case 'quick.cluster':
        case 'quick.map':
        case 'quick.overlay':
        case 'quick.grid':
        case 'quick.peaks':
        case 'quick.subtract_k':
          return runTool(action.substring(6));
        default:
          throw FormatException('快速工具不可用 · $action');
      }
    }
    if (!_research) {
      if (!const {
        'sample.backup',
        'sample.restore',
        'sample.diagnostics',
        'sample.new',
        'sample.resume',
        'sample.tasks',
        'sample.importPhoto',
        'index',
        'gem.library',
        'peak.library',
        'lattice',
        'example.gem',
        'example.raman',
        'example.xrd'
      }.contains(action)) {
        final origin = tab == 1 ? _projectOrigin : _spectrumOrigin;
        if (_library.currentState?.matches(origin, _workspacePath) != true) {
          _notify(_studio.tr('请先选择当前原件的样品，或归档临时文件。',
              'Select the matching sample or archive this file.'));
          if (_workspacePath != null) await _archiveCurrent();
          return;
        }
      }
      await _showProjects();
    }
    if (mounted) await _library.currentState?.runStudio(action);
  }

  void _historyAction(bool redo) {
    if (_research && _library.currentState?.editorHistory(redo) == true) return;
    _studio.run(redo ? 'spectrum.redo' : 'spectrum.undo');
  }

  Widget _headerActions() {
    return ListenableBuilder(
        listenable: Listenable.merge(
            [_studio, _studioSignal, _mcp, if (_editors != null) _editors!]),
        builder: (context, _) {
          final width = MediaQuery.sizeOf(context).width;
          final input = _commandContext();
          final windows = _editors?.titles ?? const <ToolWindowKey, String>{};
          return Row(mainAxisSize: MainAxisSize.min, children: [
            if (_mcp.enabled)
              IconButton(
                key:const Key('mcp-active'),
                tooltip:_mcp.waiting?_studio.tr('AI 请求连接 · 请核对配对码','AI pairing requested'):
                  _mcp.connected?_studio.tr('AI 已连接 · 点击管理或断开','AI connected · Manage or disconnect'):
                  _studio.tr('AI 接入 · 等待连接','AI access · Listening'),
                icon:Badge(isLabelVisible:_mcp.waiting || _mcp.connected,
                  backgroundColor:_mcp.connected?tok.accent:Colors.orange,
                  child: Icon(commandIcon('mcp'))),
                onPressed:()=>showMcpAccess(context,_mcp,english:_studio.en)),
            if (width >= 785 && _research) ...[
              if (width >= 1160 && _library.currentState?.sampleTitle != null)
                ConstrainedBox(
                    constraints: BoxConstraints(
                        maxWidth: (width * .19).clamp(140.0, 320.0)),
                    child: Text(_library.currentState!.sampleTitle!,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                            fontWeight: FontWeight.w600,
                            color: tok.dim,
                            fontSize: 13))),
              if (input.undo || input.redo) ...[
                StudioAction(_studio.tr('撤销', 'Undo'), Icons.undo,
                    input.undo ? () => _historyAction(false) : null,
                    iconOnly: true),
                StudioAction(_studio.tr('重做', 'Redo'), Icons.redo,
                    input.redo ? () => _historyAction(true) : null,
                    iconOnly: true),
              ],
            ],
            if (width >= 560) StudioMode(hub: _studio, compact: width < 950),
            if (windows.isNotEmpty)
              PopupMenuButton<ToolWindowKey>(
                  tooltip: _studio.tr('打开的独立窗口', 'Open windows'),
                  onSelected: _editors!.focus,
                  itemBuilder: (_) => [
                        for (final e in windows.entries)
                          PopupMenuItem(
                              value: e.key,
                              child: Row(children: [
                                Icon(
                                    commandIcons[e.key.tool] ??
                                        Icons.open_in_new,
                                    size: 18),
                                const SizedBox(width: 10),
                                Flexible(
                                    child: Text(e.value,
                                        maxLines: 2,
                                        overflow: TextOverflow.ellipsis)),
                              ]))
                      ],
                  icon: Badge.count(
                      count: windows.length,
                      child: const Icon(Icons.picture_in_picture_alt_outlined,
                          size: 19))),
            if (width >= 720) const SizedBox(width: 10),
          ]);
        });
  }

  List<DesktopAction> _quickActions(bool compact) {
    final ctx = _commandContext();
    DesktopAction command(String name) {
      final cmd = commandById(name);
      return DesktopAction(
          cmd.label(_english), commandIcon(cmd.id), () => _studio.run(cmd.id),
          id: cmd.id,
          hint: cmd.helpText(_english),
          blocked: cmd.disabled(ctx, english: _english));
    }

    final tools = switch (tab) {
      1 => [
          'crystal',
          if (!xrdView && !cmpView && _geom3?.isEmpty == false) 'quick.snapshot',
          'quick.xrd',
          'quick.figure',
          'quick.export.cif',
        ],
      2 when _compositionView => ['quick.workbench', 'quick.export.png', 'quick.export.svg', 'quick.export.pdf'],
      2 => ['quick.workbench', 'quick.export.svg', 'quick.export.pdf'],
      3 => ['rruff', 'rod'],
      4 => ['quick.fit', 'quick.batch', 'quick.report'],
      _ => [
          if (files.isEmpty) 'quick.folder' else 'quick.archive',
          'quick.sheet',
          'quick.workbench',
          if (active != null) 'quick.peakTable'
        ]
    };
    return [
      if (compact) command('home'),
      if (compact)
        DesktopAction(
            _studio.areaLabel(tab == 3 ? 'references' : 'tools'),
            areaIcons[tab == 3 ? 'references' : 'tools']!,
            () => _studio.directory(area: tab == 3 ? 'references' : 'tools'),
            id: 'tools'),
      DesktopAction(_studio.tr('文件', 'Files'), commandIcon('files'), () {
        if (compact) {
          _scaffold.currentState?.openDrawer();
        } else {
          _shellChange(() => _showFiles = !_showFiles);
        }
      }, id: 'files'),
      DesktopAction(_studio.tr('参数', 'Inspector'), Icons.tune, () {
        if (compact) {
          _scaffold.currentState?.openEndDrawer();
        } else {
          _shellChange(() => _showInspector = !_showInspector);
        }
      }, id: 'inspector'),
      for (final name in tools) command(name)
    ];
  }

  Widget _quickNavigation(bool compact) {
    if (!compact)
      return StudioNavigation(
          hub: _studio,
          tree: const SizedBox.shrink(),
          small: true,
          quick: true,
          selected: tab == 3
              ? 'references'
              : tab == 2
                  ? 'report'
                  : tab == 0
                      ? 'data'
                      : 'tools',
          close: () {},
          toggleTree: () {});
    return const SizedBox.shrink();
  }

  KeyEventResult _studioKey(FocusNode node, KeyEvent event) {
    final keyboard = HardwareKeyboard.instance;
    if (event is! KeyDownEvent ||
        !keyboard.isControlPressed ||
        keyboard.isAltPressed ||
        !_research ||
        FocusManager.instance.primaryFocus?.context
                ?.findAncestorWidgetOfExactType<EditableText>() !=
            null) {
      return KeyEventResult.ignored;
    }
    final key = event.logicalKey;
    if (key == LogicalKeyboardKey.keyZ || key == LogicalKeyboardKey.keyY) {
      final redo = key == LogicalKeyboardKey.keyY || keyboard.isShiftPressed;
      final current = _commandContext();
      if (redo ? current.redo : current.undo) {
        _historyAction(redo);
        return KeyEventResult.handled;
      }
    }
    return KeyEventResult.ignored;
  }
}
