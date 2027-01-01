part of 'projects.dart';

extension StudioCrystal on ProjectsState {
  CrystalPanel _crystalPanel(Map<String, dynamic> asset) {
    final record = _result;
    final doc = _crystalSessions.obtain(id!, asset, record, lesson: _inLesson);
    return CrystalPanel(doc,
        english: widget.english,
        busy: _busy,
        command: (key) => _hub.run(key),
        archive: () => _archiveCrystal(doc),
        details: record == null ? null : () => _recordDetails(record));
  }

  Widget _crystalEditor(Map<String, dynamic> asset) {
    final panel = _crystalPanel(asset);
    return _trackHistory(panel.d,
        CrystalStudioView(panel, key: ValueKey(panel.d.key)));
  }

  Widget _crystalInspector(Map<String, dynamic> asset, Widget info) =>
      CrystalStudioInspector(
          _crystalPanel(asset), _assetInspector(asset, info));

  Future<void> _archiveCrystal(CrystalDocument doc) => _work(() async {
        final project = doc.key.project,
            file = doc.key.asset,
            source = doc.owner['result'];
        if (project != id || file != _assetId || source != _result?['id'])
          return;
        final saved = await doc.archive();
        if (saved == null || !mounted || id != project) return;
        final version = saved['params']?['provenance']?['version'];
        try {
          final fresh =
              await api.getJson('${ProjectsState.base}/project?id=$project')
                  as Map<String, dynamic>;
          if (!mounted || id != project) return;
          if (fresh['id'] != project ||
              !(fresh['results'] as List)
                  .any((r) => r['id'] == saved['id'] && r['asset'] == file)) {
            throw const FormatException('归档后刷新不一致 / Archive refresh mismatch');
          }
          _studioChanged(() {
            _project = fresh;
            if (_assetId == file && source == _result?['id'])
              _showResult(saved);
            _notice =
                _t('晶体测量已归档 · v$version', 'Structure archived · v$version');
          });
        } catch (e) {
          if (mounted && id == project)
            _studioChanged(() => _notice = _t('已归档 · v$version，请刷新核对 · $e',
                'Saved v$version. Refresh to verify · $e'));
        }
      });
}
