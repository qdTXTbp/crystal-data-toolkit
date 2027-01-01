part of 'projects.dart';

extension StudioMicro on ProjectsState {
  Map? _microParent(Map asset) {
    if (_result?['asset'] == asset['id'] && _result?['operation'] == microOp)
      return _result;
    final observation = _records
        .whereType<Map>()
        .where((r) => r['asset'] == asset['id'] && r['operation'] == 'gem')
        .firstOrNull;
    if (_result?['asset'] == asset['id'] && _result?['operation'] == 'gem')
      return _result;
    return observation;
  }

  bool get _microHasPhoto {
    final asset = _source(_assetId);
    if (id == null || asset?['kind'] != 'gem') return false;
    if (asset?['metadata']?['has_photo']==true ||
        _result?['data']?['photo_preview'] != null ||
        _result?['data']?['microscopy'] != null) return true;
    final key = MicroStudioSessions.key(id!, asset!, _microParent(asset));
    return _microSessions.items[key]?.hasPhoto ?? false;
  }

  bool _microCurrent(MicroDocument d) {
    if (!mounted || id != d.project || _assetId != d.asset['id']) return false;
    final asset = _source(_assetId);
    if (asset == null || asset['sha256'] != d.asset['sha256']) return false;
    return _microParent(asset)?['id'] == d.record?['id'];
  }

  MicroDocument _microDocument(Map asset) =>
      _microSessions.obtain(id!, asset, _microParent(asset));

  Widget _microEditor(Map<String, dynamic> asset) {
    final d = _microDocument(asset);
    return _trackHistory(d, MicroStudioView(
        key: ObjectKey(d),
        doc: d,
        english: widget.english,
        run: _hub.run,
        inspect: () => _frame.currentState?.showInfo(),
        compare: () => _microCompare(d),
        activateOther: () {
          final other = d.companion;
          if (other != null && _microCurrent(d)) _chooseFile(other.asset['id']);
        },
        archive: () => _archiveMicro(d),
        discard: () => _discardMicro(d)));
  }

  Widget _microInspector(Map<String, dynamic> asset, Widget info) {
    final d = _microDocument(asset);
    // The shared inspector is reparented with a GlobalKey when it moves
    // between the drawer and dock. Recheck after the frame has laid out,
    // even when the two panels happen to have the same width.
    return LayoutBuilder(builder: (ctx, _) {
      MediaQuery.sizeOf(ctx);
      return MicroStudioInspector(
          showEditorActions: _frame.currentState?.rightVisible != true,
          key: ObjectKey(d),
          doc: d,
          english: widget.english,
          run: _hub.run,
          openRelated: (file) {
            if (!_microCurrent(d)) return;
            final source = _source(file['id']);
            if (source == null ||
                source['sha256'] != file['sha256'] ||
                source['kind'] != file['kind']) {
              ScaffoldMessenger.of(context).showSnackBar(SnackBar(
                  content: Text(_t('关联原件缺失或版本不符，请检查该样品的原件记录。',
                      'The linked source is missing or changed. Check this sample.'))));
              return;
            }
            _chooseFile(source['id']);
          },
          info: info,
          archive: () => _archiveMicro(d),
          discard: () => _discardMicro(d));
    });
  }

  Future<void> _microCompare(MicroDocument d) async {
    final candidates = _assets
        .where((a) => a['kind'] == 'gem' && a['id'] != d.asset['id'])
        .toList();
    final selected = await showDialog<String>(
        context: context,
        builder: (ctx) => SimpleDialog(
                title: Text(
                    _t('选择同一样品的另一张照片', 'Choose another photo in this sample')),
                children: [
                  Padding(
                      padding: const EdgeInsets.fromLTRB(22, 4, 22, 10),
                      child: Text(_t('只联动画面位置和缩放，各图使用各自标尺。',
                          'Zoom and position can be linked. Calibration stays separate.'))),
                  for (final asset in candidates)
                    SimpleDialogOption(
                        onPressed: () => Navigator.pop(ctx, asset['id']),
                        child: Text([
                          asset['metadata']?['observation']?['显微条件'],
                          asset['metadata']?['observation']?['测点'],
                          asset['name'],
                          shortId(asset['id'])
                        ].whereType<String>().join(' · '))),
                  SimpleDialogOption(
                      onPressed: () => Navigator.pop(ctx, '+'),
                      child: Text(_t('导入另一张照片', 'Import another photo'))),
                  SimpleDialogOption(
                      onPressed: () => Navigator.pop(ctx),
                      child: Text(_t('取消', 'Cancel'))),
                ]));
    if (!_microCurrent(d) || selected == null) return;
    if (selected == '+') {
      await _hub.run('sample.importPhoto');
      if (!mounted || id != d.project || _assetId == d.asset['id']) return;
      final other = _source(_assetId);
      if (other?['kind'] == 'gem') _microDocument(other!).setComparison(d);
      return;
    }
    final asset = _source(selected);
    if (asset == null || asset['kind'] != 'gem') return;
    d.setComparison(_microDocument(asset));
  }

  Future<void> _discardMicro(MicroDocument d) async {
    final revision = d.revision;
    final accepted = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
                title: Text(_t(
                    '放弃当前照片的测量草稿？', 'Discard this photo’s measurement draft?')),
                content: Text(_t('${d.photoName} 的未归档更改将被清除，保留原件和历史版本。',
                    'Unsaved changes to ${d.photoName} will be cleared. Sources and archived versions are retained.')),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(ctx),
                      child: Text(_t('继续编辑', 'Keep editing'))),
                  FilledButton(
                      onPressed: () => Navigator.pop(ctx, true),
                      child: Text(_t('放弃草稿', 'Discard draft'))),
                ]));
    if (accepted == true && _microCurrent(d) && d.revision == revision)
      d.discard();
  }

  Future<void> _archiveMicro(MicroDocument d) async {
    if (!d.canArchive || !_microCurrent(d)) return;
    final revision = d.revision;
    final accepted = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
                title: Text(_t('归档显微测量', 'Archive measurements')),
                scrollable: true,
                content: SizedBox(
                    width: 425,
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          StudioValue(_t('样品', 'Sample'), sampleTitle),
                          StudioValue(_t('照片', 'Photo'), d.photoName),
                          StudioValue(_t('照片 SHA-256', 'SHA-256'), d.photoHash,
                              copy: true),
                          StudioValue(_t('来源', 'Scale source'), d.source),
                          StudioValue(
                              _t('倍率 · 方向', 'Magnification · direction'),
                              '${d.magnification} · ${d.direction}'),
                          StudioValue(_t('校准比例', 'Calibration'),
                              '${d.scale} ${d.unit}/px'),
                          StudioValue(_t('测量对象', 'Objects'), d.items.length),
                          StudioNotice(_t(
                              '保存为可追溯的新版本，保留原件和既有测量。所有对象均会保存，包括当前隐藏的图层。',
                              'Save a new version and keep existing measurements. All objects are included, even on hidden layers.')),
                        ])),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(ctx),
                      child: Text(_t('取消', 'Cancel'))),
                  FilledButton(
                      key: const Key('micro-save-version'),
                      onPressed: () => Navigator.pop(ctx, true),
                      child: Text(_t('保存新版本', 'Save version'))),
                ]));
    if (accepted != true ||
        !_microCurrent(d) ||
        revision != d.revision ||
        !d.canArchive) return;
    await _work(() async {
      final saved = await d.archive();
      if (saved == null || !mounted || id != d.project) return;
      final fresh =
          await api.getJson('${ProjectsState.base}/project?id=${d.project}')
              as Map<String, dynamic>;
      if (!mounted || id != d.project || fresh['id'] != d.project) return;
      final current = _microCurrent(d);
      _studioChanged(() {
        _project = fresh;
        if (current) _showResult(saved);
        _notice = _t('显微测量已归档 · ${shortId(saved['id'])}',
            'Microscopy archived · ${shortId(saved['id'])}');
      });
    });
  }

  Future<void> _importPhoto({String? droppedPath, String? expected}) async {
    final before = id;
    String? path = droppedPath;
    if (path == null) {
      final picked = await api.getJson('/api/pick?kind=photo');
      if (!mounted || id != before) return;
      path = (picked['paths'] as List).whereType<String>().firstOrNull;
    }
    if (path == null || path.trim().isEmpty) return;
    final file = path;
    final inspected = await api
        .postJson(microPath, {'action': 'inspect', 'photo': file}) as Map;
    if (!mounted || id != before) return;
    if(expected!=null && expected!=inspected['photo_sha256']) {
      throw FormatException(_t('照片已变化，请重新选择。','The photo changed. Open it again.'));
    }
    final saved = await showDialog<Map<String, dynamic>>(
        context: context,
        barrierDismissible: false,
        builder: (_) => MicroImportDialog(
            api: api,
            path: file,
            inspected: inspected,
            samples: _projects,
            current: before,
            english: widget.english));
    if (!mounted || id != before || saved == null) return;
    final target = saved['project'] as String;
    await _refresh(target);
    if (mounted && id == target) _studioChanged(() => _showResult(saved));
  }
}
