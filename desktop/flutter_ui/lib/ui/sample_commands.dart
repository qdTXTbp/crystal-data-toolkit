part of 'projects.dart';

extension SampleCommands on ProjectsState {
  Future<void> reviewDrop(List<String> paths, {String? expectedSha256}) async {
    final sample = id;
    if (_busy || working) return;
    final selected = await showDialog<IntakeSelection>(
        context: context,
        builder: (_) => DropReview(
            api: api,
            paths: paths,
            automatic: expectedSha256 != null,
            expectedSha256: expectedSha256,
            english: widget.english,
            sample: sampleTitle));
    if (!mounted || selected == null) return;
    if (sample != id || _busy || working) {
      _studioChanged(() => _notice = _hub.tr(
          '导入目标已变更或正忙，未写入文件。请核对样品后重试。',
          'The destination changed or is busy. No files were saved. Check the sample and try again.'));
      return;
    }
    if (selected.kind == 'photo')
      return _work(() => _importPhoto(droppedPath: paths.single, expected:selected.reviewed[paths.single]));
    await _work(() async {
      if (id == null) await _newSample();
      if (!mounted || id == null) return;
      await _reviewedImport(paths, selected);
    });
  }

  Future<void> runStudio(String action) async {
    final h = _hub;
    final reason = commandById(action).disabled(commandContext, english: h.en);
    if (reason != null) {
      _studioChanged(() => _notice = reason);
      return;
    }
    if (action == 'table' && _source(_assetId)?['kind'] == 'table') {
      if (_result != null) _chooseFile(_assetId!);
      _sheetDock.focus();
      _frame.currentState?.showInfo();
      return;
    }
    if (action == 'data') {
      _frame.currentState?.showTree(toggle: false);
      return;
    }
    if (action == 'sample.tasks') return _openTasks();
    if (action == 'quick.ternary' && _source(_assetId)?['kind'] == 'table') {
      if (sheetActive && _sheetDock.dirty) {
        throw FormatException(h.tr('请先保存派生版本，再从该表绘图。', 'Save a derived version before plotting this table.'));
      }
      return _work(() => _open(_assetId, composition: true));
    }
    final a = _source(_assetId);
    final record = _result;
    final trace = record?['params']?['provenance'];
    final d = _scope;
    if (researchLabels.containsKey(action)) {
      if (a == null) return;
      return _work(() => _analyze(a, action, parent: record?['operation'] == action ? record : null));
    }
    if (action == 'import') return importToSample();
    if (action == 'sample.importPhoto') return _work(_importPhoto);
    if (action == 'source' && a != null) {
      _chooseFile(a['id']);
      return;
    }
    if (action.startsWith('doc.')) return _documents(action);
    if ((action.startsWith('spectrum.') ||
            const {'peaks', 'fit', 'preprocess'}.contains(action)) &&
        !action.startsWith('spectrum.advanced')) {
      if (d == null || d.original == null) {
        if (a != null &&
            record != null &&
            SpectrumSessions.compatible(a, null)) {
          _chooseFile(a['id']);
          _studioChanged(() => _notice = _t('已返回原件，请核对来源后再执行。',
              'Source restored. Verify the file and repeat your action.'));
        } else {
          _studioChanged(() => _notice =
              _t('请先核对原件是否已成功读取。', 'Check that the source has loaded.'));
        }
        return;
      }
      if (d.recovery != null) {
        _studioChanged(() => _notice =
            _t('请先恢复或删除保留的草稿。', 'Restore or discard the saved draft first.'));
        return;
      }
      switch (action) {
        case 'spectrum.continuePeaks':
        case 'spectrum.continueFit':
          return _continueAnalysis(
              d, action == 'spectrum.continueFit' ? 'fit' : 'peaks');
        case 'spectrum.discard':
          final ok = await studioConfirm(context,
              title: _t('放弃本次编辑？', 'Discard these edits?'),
              body: Text(_t('仅清除这个文档的预览、参数、选区与未归档草稿。原件和归档结果保持不变。',
                  'Only the preview, adjustments, interval and unarchived draft on this tab will be cleared. The source and archives are preserved.')),
              accept: _t('放弃并返回原件', 'Discard and open source'),
              cancel: _t('继续编辑', 'Keep editing'));
          if (ok && mounted && d == _scope) await d.discard();
          return;
        case 'spectrum.range':
          d.mode = 'range';
          d.inspectTool = null;
          d.update();
          break;
        case 'preprocess':
          d.choose('preprocess');
          break;
        case 'spectrum.baseline':
          d.choose('preprocess',
              overrides: {'baseline': 'linear', 'anchors': null});
          break;
        case 'spectrum.smooth':
          d.choose('preprocess', overrides: {'smooth': 'sg', 'window': 7});
          break;
        case 'spectrum.normalize':
          d.choose('preprocess', overrides: {'normalize': 'max'});
          break;
        case 'peaks':
        case 'fit':
          d.choose(action);
          break;
        case 'spectrum.preview':
          return d.calculate();
        case 'spectrum.apply':
          d.apply();
          return;
        case 'spectrum.archive':
          return d.archive();
        case 'spectrum.undo':
          d.history(false);
          return;
        case 'spectrum.redo':
          d.history(true);
          return;
        case 'spectrum.export':
          return chooseSpectrumExport(context, d, sampleTitle!, widget.english);
        case 'spectrum.compare':
          return _overlay(d);
        case 'spectrum.recipe':
          return _reuse(d);
        case 'spectrum.reference':
          if (record != null &&
              const {'fit', 'peaks'}.contains(record['operation'])) {
            if (a?['kind'] == 'raman') return _savedReferences(d,record);
            return runStudio('result.peakLibrary');
          }
          return _referenceChoices(d);
      }
      _frame.currentState?.showInfo();
      return;
    }
    if (action == 'result.repeat' || action == 'result.edit') {
      if (record?['params']?['workspace'] != null && d != null)
        return _reuse(d, adjust: action == 'result.edit');
    }
    if (action == 'sample.resume') return _resumeSample();
    if (action == 'sample.new') return _work(_newSample);
    if (action.startsWith('example.')) {
      await _work(() => _tutorial(action.split('.').last));
      if (mounted && _project?['tutorial']?['kind'] == action.split('.').last) {
        _studioChanged(() {
          final asset = _project!['tutorial']['asset'];
          if (_source(asset) != null) _selectSource(asset);
        });
      }
      return;
    }
    if (action == 'micro' && record == null && a != null) {
      final existing = _records
          .where((r) => r['asset'] == a['id'] && r['operation'] == 'gem')
          .firstOrNull;
      if (existing != null) {
        await _work(() => _readResult(existing['id']));
        if (!mounted || _result?['id'] != existing['id']) return;
      }
    }
    switch (action) {
      case 'stats':
      case 'inbox':
      case 'observe':
      case 'micro':
      case 'assistant':
      case 'outputs':
      case 'report':
      case 'batch':
      case 'workflow':
      case 'quant':
      case 'pls':
      case 'publication':
      case 'panels':
      case 'crystal':
        return navigate(action);
    }
    await _work(() async {
      Map<String, dynamic>? same(String op) =>
          record?['operation'] == op ? record : null;
      switch (action) {
        case 'index':
          return _cifIndex();
        case 'peak.library':
          return _peakLibrary();
        case 'gem.library':
          await showDialog<void>(
              context: context, builder: (_) => GemLibraryDialog(api: api));
          return;
        case 'extensions':
          return _extensions();
        case 'inbox.watch':
        case 'inbox.profiles':
          return _instruments(watch: action == 'inbox.watch');
        case 'sample.restore':
        case 'sample.backup':
        case 'sample.diagnostics':
          return _archive(action.split('.').last);
        case 'source.signals':
          return _exportSignals(a!['id']);
        case 'source.jws':
          return _exportSignals(a!['id'], jws: true);
        case 'source.reread':
          return _rereadJws(a!);
        case 'source.opus':
          return _exportOpusSeries(a!['id']);
        case 'source.spc':
          return _exportSpc(a!['id']);
        case 'source.jcamp':
          return _exportJcampBlock(a!['id']);
        case 'instrument_method':
          return _instrumentMethod(a!);
        case 'spectrum.advancedPreprocess':
          return _analyze(a!, 'preprocess');
        case 'spectrum.advancedFit':
        case 'spectrum.advancedPeaks':
          return _analyze(
              a!, action == 'spectrum.advancedFit' ? 'fit' : 'peaks',
              parent: same('preprocess'));
        case 'absorption':
        case 'baselines':
        case 'beam_correction':
        case 'series_trend':
        case 'spectral_map':
        case 'sheet_plot':
        case 'sheet_grid':
        case 'sheet_table':
        case 'cell':
        case 'sites':
        case 'simulate':
          return _analyze(a!, action);
        case 'xrd.compare':
          return _analyze(a!, 'compare');
        case 'xrd':
          return _phases(a!, previous: same('multiphase'));
        case 'xrd.annotate':
          return _phases(a!, previous: record!, annotate: true);
        case 'xrd.difference':
          return _difference(record!);
        case 'gsas_refine':
          return _openRefinement(a!, previous: same('gsas_refine'));
        case 'gsas_profile':
          return _gsas(a!);
        case 'cell_refine':
          return _refine(a!, same('cell_refine') ?? same('multiphase'));
        case 'crystal_view':
          return _crystalView(a!, same('crystal_view'));
        case 'lattice':
          return _lattice(
              a?['kind'] == 'structure' ? a : null, same('lattice'));
        case 'section':
          return _section(a!, same('section'));
        case 'width_standard':
          return _lineWidth(a!, widthStandard, same(widthStandard));
        case 'crystallite':
          return _lineWidth(a!, widthSample,
              same(widthSample) ?? (a['kind'] == 'xrd' ? same('fit') : null));
        case 'color':
          return _colorimetry(a!, same(colorOp));
        case 'compare':
          return _gemReport(same(gemReportOp));
        case 'result.extension':
          return _extensionOutput(record!);
        case 'result.diff':
          await showDialog<void>(
              context: context,
              builder: (_) => ResultDiffDialog(
                  api: api,
                  current: record!,
                  choices: versionChoices(record, _records),
                  labels: parameterNames));
          return;
        case 'result.parent':
          return _readResult(trace['parent']);
        case 'result.sheetSource':
          return _readResult(trace['sheet_reference']['result']);
        case 'result.repeat':
          return _repeat(record!);
        case 'result.edit':
          return _analyze(a!, record!['operation'], parent: record);
        case 'result.template':
          return _saveTemplate(record!);
        case 'result.csv':
        case 'result.json':
          return _export(action.split('.').last);
        case 'result.methodJson':
        case 'result.methodOriginal':
          final project = id;
          final reply = await api
              .postJson('${ProjectsState.base}/instruments/method/export', {
            'project': project,
            'result': record!['id'],
            'format': action == 'result.methodJson' ? 'json' : 'original',
          });
          if (mounted && id == project && _result?['id'] == record['id']) {
            _studioChanged(() =>
                _notice = _t('已导出 ', 'Saved to ') + reply['path'].toString());
          }
          return;
        case 'result.methods':
          return _compareMethods(record!, a!);
        case 'result.baselines':
          return _derivePeaks(record!);
        case 'result.peaks.none':
        case 'result.peaks.linear':
        case 'result.peaks.snip':
        case 'result.peaks.asls':
          return _derivePeaks(record!, action.split('.').last);
        case 'result.seriesTable':
        case 'result.derived':
          return _deriveSeriesOutput(record!);
        case 'result.evidence':
          return _evidence(record!);
        case 'result.peakLibrary':
          return _peakLibrary(record!, a!['kind']);
        case 'result.predict':
          return _analyze(a!, record!['operation'],
              parent: record, locked: true);
        case 'result.reconstruct':
          return _analyze(a!, quantitationOp, instrument: record!);
        case 'result.vendor':
          return _compareVendor(record!);
        case 'result.drift':
          await showDialog<void>(
              context: context,
              builder: (_) => DriftDialog(
                  api: api, record: record!, english: widget.english));
          return;
        case 'paper_table':
          return _paperTable(record!);
        case 'spectral_stats':
          return _editStats(record!, a!);
        case 'joint_fit':
          return _jointFit(record!);
        case 'absorption_bands':
          return _absorptionBands(record!);
        default:
          throw FormatException('当前编辑器不支持此操作 · $action');
      }
    });
  }

  Future<void> _documents(String action) async {
    final current = layout.find(layout.active);
    switch (action) {
      case 'doc.tree':
        _frame.currentState?.showTree();
        return;
      case 'doc.info':
        _frame.currentState?.showInfo(toggle: true);
        return;
      case 'doc.swap':
        _layoutChange(layout.swapPanels);
        return;
      case 'doc.reset':
        _layoutChange(layout.resetPanels);
        return;
      case 'doc.reopen':
        if (layout.closed.isNotEmpty)
          await _work(() => _activate(layout.closed.last));
        return;
    }
    if (current == null) return;
    final at = layout.tabs.indexOf(current);
    switch (action) {
      case 'doc.pin':
        _layoutChange(
            () => layout.pinned = layout.pinned == null ? current.id : null);
        return;
      case 'doc.close':
        return _work(() => _closeDocument(current));
      case 'doc.previous':
      case 'doc.next':
        final next =
            (at + (action == 'doc.next' ? 1 : -1)) % layout.tabs.length;
        return _work(() => _activate(layout.tabs[next]));
    }
  }

  Future<void> _newSample() async {
    final accepted = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
                title: Text(_t('新建样品', 'New sample')),
                content: SizedBox(
                    width: 380,
                    child: TextField(
                        controller: _name,
                        maxLength: 100,
                        autofocus: true,
                        decoration: InputDecoration(
                            labelText: _t('样品名称', 'Sample name')),
                        onSubmitted: (_) => Navigator.pop(ctx, true))),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(ctx),
                      child: Text(_t('取消', 'Cancel'))),
                  FilledButton(
                      onPressed: () => Navigator.pop(ctx, true),
                      child: Text(_t('新建样品', 'Create')))
                ]));
    if (mounted && accepted == true) await _create();
  }

  Future<void> _resumeSample() async {
    if (_projects.isEmpty) {
      await _hub.run('protect');
      return;
    }
    final selected = await showDialog<String>(
        context: context,
        builder: (ctx) =>
            SimpleDialog(title: Text(_t('打开样品', 'Open sample')), children: [
              for (final item in _projects)
                SimpleDialogOption(
                    onPressed: () => Navigator.pop(ctx, item['id']),
                    child: Text('${item['name']} · ${shortId(item['id'])}')),
              SimpleDialogOption(
                  onPressed: () => Navigator.pop(ctx, '+'),
                  child: Text(_t('新建样品', 'New sample')))
            ]));
    if (!mounted || selected == null) return;
    if (selected == '+') {
      await _work(_newSample);
      return;
    }
    await _work(() => _pick(selected));
    if (mounted && id == selected && _assetId == null && _assets.isNotEmpty)
      _chooseFile(_assets.first['id']);
  }

  Future<void> _reviewChecks() async {
    final selected = await showDialog<String>(
        context: context,
        builder: (ctx) => AlertDialog(
                scrollable: true,
                title: Text(_t('核对批量集合', 'Review batch')),
                content: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(_t('仅用于显式批量任务，单谱计算与图层不受影响。',
                          'Single-source analysis and overlays are unchanged.')),
                      for (final a
                          in _assets.where((a) => _checked.contains(a['id'])))
                        SelectableText(
                            '${a['name']}  ·  ${_kinds[a['kind']] ?? a['kind']} · ${shortId(a['id'])}')
                    ]),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(ctx, 'clear'),
                      child: Text(_t('清空勾选', 'Clear'))),
                  FilledButton(
                      onPressed: () => Navigator.pop(ctx, 'batch'),
                      child: Text(_t('批量分析', 'Batch')))
                ]));
    if (!mounted || selected == null) return;
    if (selected == 'batch') {
      await _hub.run('batch');
    } else {
      _studioChanged(_checked.clear);
    }
  }

  Future<void> _sourceMenu(Map a, Offset offset) async {
    final key = a['id'];
    final sample = id;
    final commands = [
      'source',
      'open',
      ...switch (a['kind']) {
        'table' => ['table', 'sheet_plot'],
        'structure' => ['crystal', 'section', 'simulate'],
        'gem' => ['observe', 'compare'],
        'xrd' => ['xrd', 'peaks'],
        _ => ['preprocess', 'peaks', 'fit']
      }
    ];
    final screen = Offset.zero & MediaQuery.sizeOf(context);
    final item = await showMenu<String>(
        context: context,
        position: RelativeRect.fromRect(offset & const Size(1, 1), screen),
        items: [
          for (final name in commands)
            PopupMenuItem(
                value: name,
                enabled: commandById(name)
                        .disabled(CommandContext(sample: true, asset: a)) ==
                    null,
                child: Text(commandById(name).label(widget.english)))
        ]);
    if (!mounted ||
        sample != id ||
        item == null ||
        _busy ||
        _source(key)?['sha256'] != a['sha256']) return;
    _chooseFile(key);
    if (item == 'source') return;
    await WidgetsBinding.instance.endOfFrame;
    if (!mounted || _assetId != key || id != sample) return;
    final doc = _scope;
    if (doc != null) await _awaitDocument(doc);
    if (mounted && _assetId == key && id == sample) await _hub.run(item);
  }

  Future<void> _awaitDocument(SpectrumDocument doc) async {
    if (doc.original != null || doc.error != null) return;
    final ready = Completer<void>();
    void changed() {
      if ((doc.original != null || doc.error != null) && !ready.isCompleted)
        ready.complete();
    }

    doc.addListener(changed);
    try {
      await ready.future.timeout(const Duration(seconds: 60));
    } finally {
      doc.removeListener(changed);
    }
  }

  Future<void> _overlay(SpectrumDocument d) async {
    final other = await chooseCompanion(
        context, api, _projects, d.project, d.asset, _hub.en);
    if (!mounted || other == null || d != _scope) return;
    final (sample, file) = other;
    final channel = file['selectedChannel'] as int;
    await d.overlay(sample['id'], file,
        '${sample['name']} / ${file['name']} #${channel + 1} · ${shortId(file['id'])}',
        otherChannel: channel, english: _hub.en);
  }

  Future<void> _evidence(Map record) async {
    await showDialog<void>(
        context: context,
        builder: (_) => ReferenceDialog(
            api: api,
            project: id!,
            result: record['id'],
            english: widget.english,
            sample: sampleTitle,
            digest: record['params']?['provenance']?['output_sha256']));
  }

  Future<void> _savedReferences(SpectrumDocument d, Map record) async {
    final en = widget.english;
    final choice = await showDialog<String>(
      context: context, builder: (ctx) {
        Widget option(String id) {
          final cmd = commandById(id);
          final reason = cmd.disabled(commandContext, english: en);
          return ListTile(leading: Icon(commandIcon(id)),
            enabled: reason == null,
            title: Text(cmd.label(en)),
            subtitle: Text(reason ?? cmd.helpText(en)),
            onTap: reason == null ? () => Navigator.pop(ctx,id) : null);
        }
        return AlertDialog(scrollable:true,
          title: Text(_t('参考匹配', 'Reference matching')),
          content: SizedBox(width:440,child:Column(mainAxisSize:MainAxisSize.min,
            children:[option('result.peakLibrary'), option('result.evidence')])),
          actions:[TextButton(onPressed:()=>Navigator.pop(ctx), child:Text(_t('取消','Cancel')))]);
      });
    if (!mounted || choice == null || d != _scope || _result?['id'] != record['id']) return;
    await runStudio(choice);
  }

  Future<void> _referenceChoices(SpectrumDocument d) async {
    final meta = d.asset['metadata'] as Map? ?? {};
    final conditions = meta['conditions'] as Map? ?? {};
    final find = d.frozen ? 'spectrum.continuePeaks' : 'peaks';
    final blocked =
        commandById(find).disabled(commandContext, english: widget.english);
    final choice = await showDialog<String>(
        context: context,
        builder: (ctx) => AlertDialog(
                title: Text(_t('参考匹配', 'Reference matching')),
                scrollable: true,
                content: SizedBox(
                    width: 425,
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          StudioValue(_t('样品', 'Sample'), sampleTitle),
                          StudioValue(_t('原件', 'Source'), d.asset['name']),
                          StudioValue(
                              _t('坐标', 'Axis'), d.original!.source['axis']),
                          StudioValue(
                              _t('激光波长', 'Laser wavelength'),
                              conditions['laser_nm'] == null
                                  ? null
                                  : '${conditions['laser_nm']} nm'),
                          StudioValue(
                              _t('方向', 'Direction'), conditions['direction']),
                          StudioValue(_t('范围', 'Range'),
                              '${d.range.$1} – ${d.range.$2} ${d.xUnit}'),
                          const SizedBox(height: 10),
                          StudioNotice(_t(
                              '先核对当前谱并归档峰表，再查看参考峰的容差、命中依据与文献来源。匹配不能确定产地、天然性或处理方式。',
                              'Archive a peak table to inspect tolerances, matches and citations. A match does not establish origin or treatment.')),
                        ])),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(ctx, 'peak.library'),
                      child: Text(_t('自建特征峰库', 'Peak library'))),
                  if (d.kind == 'raman')
                    TextButton(
                        onPressed: () => Navigator.pop(ctx, 'rruff-window'),
                        child: Text(_t('按选区查 RRUFF', 'Browse RRUFF in range'))),
                  if (blocked != null) Text(blocked),
                  FilledButton(
                      onPressed: blocked != null
                          ? null
                          : () => Navigator.pop(ctx, find),
                      child: Text(_t('当前选区找峰', 'Find peaks')))
                ]));
    if (!mounted || d != _scope || choice == null) return;
    if (choice == 'rruff-window') {
      final packet = d.original!;
      await showDialog<void>(
          context: context,
          builder: (_) => ReferenceDialog(
              api: api,
              project: id!,
              result: d.result,
              browse: true,
              english: widget.english,
              sample: sampleTitle,
              source: packet.source,
              digest: packet.raw['output_sha256'],
              range: [d.range.$1, d.range.$2]));
      return;
    }
    await _hub.run(choice);
  }

  Future<void> _continueAnalysis(
      SpectrumDocument archived, String operation) async {
    final digest = _result?['params']?['provenance']?['output_sha256'];
    if (!archived.frozen ||
        archived.operation != 'preprocess' ||
        digest is! String ||
        archived.result != _result?['id'] ||
        archived.original?.raw['output_sha256'] != digest) {
      _studioChanged(() => _notice = _t('上游处理版本未通过核对，请重新打开结果。',
          'Reopen the processed result to verify the parent version.'));
      return;
    }
    final target = _sessions.obtain(archived.project, archived.asset, null);
    if (target.original == null) await _awaitDocument(target);
    if (!mounted || archived != _scope) return;
    if (target.running ||
        target.original == null ||
        target.recovery != null ||
        target.hasChanges ||
        target.persistenceError != null) {
      _studioChanged(() => _notice = _t('原件标签存在未完成工作，请先核对、归档或放弃草稿。',
          'Open the source tab to review, archive or discard its draft before continuing.'));
      return;
    }
    await target.open(
        channelIndex: archived.channel,
        restoreDraft: false,
        parent: archived.result,
        parentDigest: digest);
    if (!mounted || archived != _scope || _busy) return;
    if (target.error != null ||
        target.original?.source['parent'] != archived.result) {
      _studioChanged(() => _notice = target.error ??
          _t('未能核对上游版本。', 'Could not verify the source revision.'));
      return;
    }
    _chooseFile(target.key);
    target.choose(operation);
    _frame.currentState?.showInfo();
  }

  Future<void> _reuse(SpectrumDocument d, {bool adjust = false}) async {
    String? sample = d.project, key = d.result;
    if (!d.frozen) {
      final chosen = await chooseCompanion(
          context, api, _projects, d.project, d.asset, _hub.en,
          method: true);
      if (!mounted || chosen == null || d != _scope) return;
      sample = chosen.$1['id'];
      key = chosen.$2['id'];
    }
    final raw = _sessions.obtain(d.project, d.asset, null);
    if (raw.original == null) await _awaitDocument(raw);
    if (!mounted || d != _scope || sample == null || key == null) return;
    if (raw.original == null ||
        raw.recovery != null ||
        raw.hasDraft ||
        raw.preview != null ||
        raw.running) {
      _studioChanged(() => _notice = _t('原件文档有未完成的工作。请先核对并归档草稿。',
          'Check and archive any outstanding work on the source first.'));
      return;
    }
    final description = await raw.inspectMethod(sample, key);
    if (!mounted || d != _scope) return;
    if (description == null) {
      _studioChanged(() => _notice = raw.error ?? '未读取到可复用方法。');
      return;
    }
    final labels = SpectrumLabels(widget.english);
    final accepted = await studioConfirm(context,
        title: adjust ? _t('载入并调整参数', 'Load settings for editing') :
            _t('复用方法至当前原件', 'Reuse method on this source'),
        body: SizedBox(
            width: 460,
            child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  StudioValue(_t('方法来源', 'Origin'),
                      '${shortId(sample)} › ${shortId(key)}'),
                  StudioValue(_t('目标', 'Target'),
                      '${d.asset['name']} · #${raw.channel + 1}'),
                  StudioValue(
                      _t('操作', 'Operation'),
                      _methods[description['operation']] ??
                          description['operation']),
                  StudioValue(_t('范围', 'Range'),
                      labels.range(description['range'],raw.xUnit)),
                  StudioValue(_t('信号单位', 'Signal unit'), signalUnitLabel(raw.input.unit,widget.english)),
                  if (description['preparation'] != null)
                    StudioValue(_t('预处理', 'Preparation'), [
                        labels.range(description['preparation']['range'],raw.xUnit),
                        labels.summary(description['preparation']['options']??{}, raw.xUnit)
                      ].join('\n')),
                  StudioValue(_t('参数', 'Parameters'), labels.summary(description['options']??{},raw.xUnit)),
                  for (final warning in description['warnings'] ?? [])
                    StudioNotice('$warning', warning: true),
                  Text(_t('将在原件文档更新选区和试算参数，不覆盖任何归档。',
                      'Updates the source draft and range only. Archives will be preserved.')),
                ])),
        accept: _t('预览', 'Preview'),
        cancel: _t('返回', 'Back'));
    if (!mounted || !accepted || d != _scope) return;
    _chooseFile(d.key);
    await raw.previewMethod(description);
    if (adjust && mounted && raw == _scope) _frame.currentState?.showInfo();
  }

  Future<void> _locateSelection(Map<String, dynamic> saved) async {
    final source = saved['source'] as Map;
    final sample = source['project'], key = source['asset'] as String;
    final asset = _source(key);
    if (sample != id ||
        asset == null ||
        asset['sha256'] != source['sha256'] ||
        source['parent'] != null ||
        saved['result'] != null ||
        !SpectrumSessions.compatible(asset, null)) {
      throw FormatException(_t('原件或版本与导出记录不符。',
          'The original or version does not match the export.'));
    }
    final d = _sessions.obtain(sample, asset, null);
    if (d.original == null) await _awaitDocument(d);
    if (!mounted || id != sample) return;
    if (d.running ||
        d.recovery != null ||
        d.hasDraft ||
        d.preview != null ||
        d.persistenceError != null ||
        d.invalid.isNotEmpty ||
        d.fromParent ||
        d.channel != source['channel'] &&
            (d.hasChanges || d.canRedo || d.reference != null)) {
      _chooseFileWhileWorking(key);
      throw FormatException(_t('该原件已有未完成的工作，已保留。请核对草稿后再定位。',
          'The source has unfinished work. Review the existing draft first.'));
    }
    if (d.channel != source['channel'])
      await d.open(
          channelIndex: source['channel'],
          restoreDraft: false,
          rememberChange: false);
    if (!mounted || id != sample) return;
    final current = d.original?.source;
    final range = (saved['range'] as List).cast<num>();
    if (d.error != null && current == null) throw FormatException(d.error!);
    if (current == null ||
        const [
          'project',
          'asset',
          'channel',
          'sha256',
          'metadata_sha256',
          'x_unit',
          'kind',
          'y_unit',
          'direction'
        ].any((k) => current[k] != source[k]) ||
        range.length != 2) {
      throw FormatException(_t('原件通道、映射或单位已变化。',
          'The source channel, mapping or units have changed.'));
    }
    final rows =
        spectrumRows(d.input.x, range[0].toDouble(), range[1].toDouble());
    if (rows.$2 - rows.$1 != saved['points'] ||
        !d.setRange(range[0], range[1], fromText: true)) {
      throw FormatException(
          _t('未能核对选区与采样点。', 'Cannot verify the interval and point count.'));
    }
    _chooseFileWhileWorking(key);
    _studioChanged(() => _notice = _t(
        '已定位原件 · 通道 ${d.channel + 1} · ${saved['points']} 点',
        'Source located · channel ${d.channel + 1} · ${saved['points']} points'));
  }

  Future<void> _openTasks() async {
    final project = id;
    final sampleNames = <String, String>{
      for (final p in _projects.whereType<Map>())
        if (p['id'] is String && p['name'] is String) p['id']: p['name'],
      if (project != null && _project?['name'] is String)
        project: _project!['name'],
    };
    final selected = await showDialog<Object>(
        context: context,
        builder: (_) => StudioTasks(
            hub: _hub,
            sessions: _sessions,
            names: _methods,
            sampleNames: sampleNames,
            project: project,
            history: _records,
            messages: _messages.recent(project)));
    if (!mounted || selected == null || id != project) return;
    if (selected is String) {
      await _hub.run(selected);
      return;
    }
    if (selected case ('workflow', final String run)) {
      if (id != null) await _work(() => _workflow(null, run));
      return;
    }
    if (selected case ('batch', final String job)) {
      if (id != null) await _work(() => _batch(job));
      return;
    }
    if (selected case ('record', final String record)) {
      await _work(() => _readResult(record));
      return;
    }
    final copy = selected is (String, SpectrumActivity);
    final a = copy ? selected.$2 : selected as SpectrumActivity;
    await _work(() async {
      if (id != a.project) await _pick(a.project);
      if (!mounted || id != a.project || _source(a.asset) == null)
        throw const FormatException('当前样品库缺少任务来源。');
      if (a.result != null && !copy) {
        await _readResult(a.result!);
        return;
      }
      _chooseFileWhileWorking(a.asset);
    });
    if (!mounted || !copy || id != a.project || _assetId != a.asset) return;
    final d = _sessions.obtain(a.project, _source(a.asset)!, null);
    if (d.original == null) await _awaitDocument(d);
    if (!mounted || d != _scope || d.original == null) return;
    if (!d.copyPreview(a)) {
      _studioChanged(() => _notice = _t('请先核对来源、通道、上游处理及当前草稿，再复制试算。',
          'Check the source, channel, prior processing and draft before copying.'));
      return;
    }
    _frame.currentState?.showInfo();
  }

  void _chooseFileWhileWorking(String file) {
    _studioChanged(() => _selectSource(file));
  }
}
