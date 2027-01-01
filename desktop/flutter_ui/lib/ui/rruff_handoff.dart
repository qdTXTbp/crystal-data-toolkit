part of 'rruff_dialog.dart';

/// A catalogue belongs to one navigation of one in-app website, never to a
/// library record. A selected row can issue at most one active transfer.
class _SiteHandoff {
  Timer? scan, wait;
  int round = 0, generation = 0;
  bool automatic = false, reveal = false;
  String? observed;
  String target = '', category = '', listFilter = '';
  _Data? page, list, request, resume;
  void stop() {
    ++generation;
    scan?.cancel();
    scan = null;
    round = 0;
    automatic = false;
  }

  void reset() {
    stop();
    wait?.cancel();
    reveal = false;
    observed = null;
    target = category = listFilter = '';
    page = list = request = resume = null;
  }
}

extension _RruffHandoff on _Desk {
  String get _lookupTerm => _handoff.target.isNotEmpty
      ? _handoff.target
      : (session?['term'] as String? ?? '');
  bool get _siteWaiting =>
      mode == _Mode.site &&
      _handoff.automatic &&
      !_handoff.reveal &&
      !dead &&
      !_limited &&
      error.isEmpty;
  bool get _canRead =>
      mounted &&
      native &&
      _handoff.automatic &&
      !locked &&
      !pending &&
      session != null &&
      !checkingFile;

  void _arm({bool reveal = false}) {
    _handoff.stop();
    _handoff.automatic = true;
    _handoff.observed = null;
    _handoff.reveal = reveal;
  }

  void _expose({bool manual = false, String? message}) {
    if (!mounted || mode != _Mode.site) return;
    if (manual) {
      _handoff.stop();
      _handoff.resume = null;
    }
    update(() {
      _handoff.reveal = true;
      if (message != null) browserNote = message;
      bounds = null;
    });
    _syncBounds();
  }

  // Read only the current public DOM. There are no network retries or page
  // reloads here. Navigation and ODR response events restart the short scan.
  void _scheduleRead({int? after}) {
    if (!_handoff.automatic ||
        !mounted ||
        mode != _Mode.site ||
        view.isEmpty ||
        _limited ||
        dead) return;
    const pauses = [
      340,
      600,
      1050,
      1800,
      3100,
      5200,
      8000,
      12500,
      20000,
      30000
    ];
    final index = _handoff.round;
    if (after == null && index >= pauses.length) {
      if (!_handoff.reveal)
        update(() => browserNote = t('官网尚未提供可识别的数据，可查看官网或取消后重试。',
            'Data unavailable. Open the site or cancel and retry.'));
      return;
    }
    final gen = _handoff.generation;
    _handoff.scan?.cancel();
    _handoff.scan = Timer(Duration(milliseconds: after ?? pauses[index]), () {
      if (gen != _handoff.generation || !mounted || mode != _Mode.site) return;
      if (after == null) ++_handoff.round;
      if (_canRead) {
        unawaited(_capture());
      } else if (!locked && !_limited && !dead && _handoff.automatic) {
        _scheduleRead();
      }
    });
  }

  Future<_Data> _public(
      {String op = 'read', int offset = 0, int? revision, _Data? row}) async {
    final raw = await _send('page', {
      'script': rruffPublicScript(
          dataset: session!['dataset'],
          term: _lookupTerm,
          advanced: session!['advanced'] == true,
          op: op,
          offset: offset,
          revision: revision,
          index: row?['index'],
          name: row?['name'])
    });
    if (raw is String) {
      try {
        final v = jsonDecode(raw);
        if (v is _Data) return v;
      } on FormatException {
        return {};
      }
    }
    return {};
  }

  Future<void> _capture() async {
    if (!_canRead) return;
    final generation = ++_handoff.generation;
    final epochNow = epoch, nav = pageRevision, who = view;
    bool fresh() =>
        current(epochNow) &&
        view == who &&
        nav == pageRevision &&
        generation == _handoff.generation &&
        _canRead;
    final snapshot = await _public();
    if (!fresh()) return;
    final state = snapshot['state'];
    if (state != 'ready') _handoff.observed = null;
    if (state == 'verification') {
      _expose(
          message: t('请在官网完成真人验证，完成后自动返回结果。',
              'Finish the human check to return to results.'));
      _scheduleRead();
      return;
    }
    if (state == 'blocked' || state == 'manual') {
      _expose(
          message: t('请在官网核对访问条件。', 'Review the site access requirements.'));
      _scheduleRead();
      return;
    }
    if (state == 'empty') {
      if (!loaded || _handoff.round < 2) {
        _scheduleRead();
        return;
      }
      _handoff.page = {'records': <_Data>[], 'files': <_Data>[], 'empty': true};
      _show(_Mode.results);
      return;
    }
    if (state == 'mismatch' && _handoff.round >= 3) {
      _expose(
          manual: true,
          message: t(
              '当前记录和检索条件不符，已停止接收。', 'This record does not match the search.'));
      return;
    }
    if (state != 'ready' ||
        snapshot['records'] is! List ||
        snapshot['files'] is! List ||
        snapshot['revision'] is! int) {
      if (_handoff.round == 5 && !_handoff.reveal) {
        update(() => browserNote = t('等待官网返回资料。', 'Waiting for public data.'));
      }
      _scheduleRead();
      return;
    }
    final observed = jsonEncode([
      snapshot['records'],
      snapshot['files'],
      snapshot['next'],
      snapshot['detail']
    ]);
    if ((snapshot['complete'] != true && _handoff.round < 5) ||
        observed != _handoff.observed) {
      _handoff.observed = observed;
      _scheduleRead();
      return;
    }
    final data = _validateRecords(snapshot);
    if (data == null) {
      _expose(
          manual: true,
          message: t('记录字段或编号不一致，未导入。',
              'Unverified record fields. Nothing imported.'));
      return;
    }
    final rows = <_Data>[];
    final identities = <String>{};
    _Data chunk = snapshot;
    final rev = snapshot['revision'] as int;
    while (fresh()) {
      final records = chunk['files'];
      if (chunk['state'] != 'ready' ||
          chunk['revision'] != rev ||
          records is! List ||
          records.length > 64) {
        _expose(
            manual: true,
            message: t('官网资料已变化，请重新读取。', 'The page changed. Read it again.'));
        return;
      }
      for (final raw in records) {
        final file = _publicFile(raw, rev, rows.length);
        if (file == null || !identities.add(file['id'])) {
          _expose(
              manual: true,
              message: t('官网附件标识有误，未接收。', 'Invalid file selection.'));
          return;
        }
        rows.add(file);
      }
      final next = chunk['next'];
      if (next == null) break;
      if (next is! int ||
          next != rows.length ||
          records.isEmpty ||
          rows.length >= 10000) {
        _expose(
            manual: true,
            message: t('文件过多，请缩小检索范围。', 'Please narrow your search.'));
        return;
      }
      chunk = await _public(offset: next, revision: rev);
    }
    if (!fresh()) return;
    if (rows.isEmpty && data.isEmpty) {
      _scheduleRead();
      return;
    }
    final first = data.length == 1 ? data.first : null;
    final detail = snapshot['detail'] == true && first != null;
    if (session!['dataset'] == 'samples' && first != null && detail) {
      final actual = first['record'];
      if (rows.any((row) =>
          row['record'] != '' &&
          rruffCatalogSampleId(row['record']).split('-').first != actual)) {
        _expose(
            manual: true,
            message: t('样品与附件不符，请核对编号。', 'The sample and file IDs disagree.'));
        return;
      }
    }
    final page = <String, dynamic>{
      'records': data,
      'files': rows,
      'revision': rev,
      'detail': detail,
      'moreRecords': snapshot['moreRecords'] == true,
      'target': _lookupTerm,
      'view': who,
      'navigation': nav,
      'session': session!['session']
    };
    _deadline?.cancel();
    loadingSite = false;
    loaded = true;
    _handoff.page = page;
    _handoff.category = '';
    filter.clear();
    final resume = _handoff.resume;
    _handoff.resume = null;
    _show(_Mode.results);
    if (resume != null) {
      final same = rows.where((row) =>
          row['kind'] == resume['kind'] &&
          row['number'] == resume['number'] &&
          row['name'] == resume['name'] &&
          row['record'] == resume['record'] &&
          row['number'] != '');
      if (same.length == 1 && page['target'] == resume['target']) {
        await _choosePublic(same.single, restored: true);
      } else {
        _fail(t('授权后未找到同一附件，请重新选择。',
            'The selected file could not be verified. Select again.'));
      }
    }
  }

  List<_Data>? _validateRecords(_Data snapshot) {
    final list = <_Data>[];
    final required = rruffCatalogSampleId(_lookupTerm).split('-').first;
    final ids = <String>{};
    final entries = snapshot['records'] as List;
    if (entries.length > 64) return null;
    for (final raw in entries) {
      if (raw is! _Data) return null;
      final row = <String, dynamic>{};
      for (final key in const [
        'record',
        'mineral',
        'formula',
        'locality',
        'description',
        'source',
        'sourceId',
        'amcsd',
        'system',
        'spaceGroup',
        'title',
        'year',
        'journal',
        'doi'
      ]) {
        final value = raw[key];
        if (value is String &&
            value.isNotEmpty &&
            value.length <= 500 &&
            !RegExp(r'[\x00-\x1f\u202a-\u202e\u2066-\u2069]').hasMatch(value))
          row[key] = value;
      }
      if (session?['dataset'] == 'samples') {
        final id = row['record'];
        if (id is! String ||
            !RegExp(r'^[RX]\d{6}$').hasMatch(id) ||
            required.isNotEmpty && id != required ||
            !ids.add(id)) return null;
      }
      if (row.isNotEmpty) list.add(row);
    }
    return list;
  }

  _Data? _publicFile(dynamic file, int rev, int index) {
    if (file is! _Data || file['index'] != index) return null;
    final name = file['name'], kind = file['kind'], number = file['number'];
    if (name is! String ||
        name.length > 240 ||
        name.trim() != name ||
        RegExp(r'[\\/:*?"<>|\x00-\x1f\u202a-\u202e\u2066-\u2069]')
            .hasMatch(name) ||
        !RegExp(r'\.(?:amc|cif|dif|xy|dat|txt|tsv|csv|asc|jdx|dx|xls|xlsx|jpe?g|png|pdf|zip)$',
                caseSensitive: false)
            .hasMatch(name) ||
        number is! String ||
        !{'odr', 'image', 'link'}.contains(kind) ||
        (kind == 'link'
            ? number.isNotEmpty
            : !RegExp(r'^[1-9]\d{0,12}$').hasMatch(number))) return null;
    final result = rruffCatalogFile({
      'name': name,
      'kind': kind,
      'index': index,
      'number': number,
      'id': 'site-$rev-$kind-${number.isEmpty ? index : number}',
      'revision': rev,
      'dataset': session!['dataset']
    });
    final wanted = rruffCatalogSampleId(_lookupTerm);
    if (wanted.contains('-') && result['record'] != wanted) return null;
    return result;
  }

  void _returnToRecords() {
    if (locked || pending || _handoff.list == null) return;
    ++epoch;
    _handoff.page = _handoff.list;
    _handoff.list = null;
    _handoff.target = '';
    _handoff.category = '';
    filter.text = _handoff.listFilter;
    _show(_Mode.results);
  }

  Future<void> _openRecord(_Data sample) async {
    final id = sample['record'];
    if (locked ||
        pending ||
        _limited ||
        session?['dataset'] != 'samples' ||
        id is! String ||
        !RegExp(r'^[RX]\d{6}$').hasMatch(id) ||
        !inCatalogue ||
        view.isEmpty) return;
    ++epoch;
    ++pageRevision;
    _handoff.list = _handoff.page;
    _handoff.listFilter = filter.text;
    _handoff.page = null;
    _handoff.target = id;
    _arm();
    loaded = false;
    loadingSite = true;
    browserNote = t('正在读取 $id…', 'Reading $id…');
    _show(_Mode.site);
    _watchSite();
    await _send('navigate', {'url': 'https://www.rruff.net/$id'});
  }

  void _syncSite() {
    if (locked ||
        pending ||
        _limited ||
        session == null ||
        dead ||
        view.isEmpty) return;
    _arm();
    _show(_Mode.site);
    _scheduleRead(after: 0);
  }

  void _endSelection() {
    _handoff.wait?.cancel();
    if (_handoff.request != null) {
      _handoff.request = null;
      expectedFile = '';
      expectedId = null;
    }
  }

  void _deferSelection() {
    final row = _handoff.request;
    if (row != null && row['restored'] != true && row['kind'] != 'link') {
      _handoff.resume = {...row, 'target': _lookupTerm};
    }
    _endSelection();
    _arm(reveal: true);
    _show(_Mode.site);
    _scheduleRead();
  }

  Future<void> _choosePublic(_Data row, {bool restored = false}) async {
    if (!inCatalogue || locked || pending || _limited || session == null)
      return;
    final page = _handoff.page!;
    if (page['view'] != view ||
        page['navigation'] != pageRevision ||
        page['session'] != session?['session'] ||
        row['revision'] != page['revision'] ||
        page['files'] is! List ||
        !(page['files'] as List).contains(row)) {
      _fail(t('记录已更新，请刷新附件。', 'Refresh the file list for this record.'));
      return;
    }
    final ticket = ++epoch, who = view;
    final revision = pageRevision;
    final choice = {...row, 'restored': restored};
    update(() {
      _handoff.request = choice;
      expectedFile = row['name'];
      expectedId = null;
      pending = true;
      note = t('官网正在准备所选附件…', 'Preparing the selected file…');
      error = '';
    });
    bool live() =>
        current(ticket) &&
        view == who &&
        identical(choice, _handoff.request) &&
        incoming == null &&
        !confirming;
    _handoff.wait = Timer(const Duration(seconds: 35), () {
      if (live())
        _fail(t('附件尚未就绪，请刷新记录或查看官网访问权限。',
            'File unavailable. Refresh or check access.'));
    });
    final result =
        await _public(op: 'choose', revision: page['revision'], row: row);
    if (!live()) return;
    if (result['state'] == 'verification' || result['state'] == 'blocked') {
      _deferSelection();
    } else if (result['state'] != 'requested' || pageRevision != revision) {
      _fail(t('官网附件已更新，请刷新记录再选。',
          'The file list changed. Refresh before selecting.'));
    }
  }

  bool _sameOffer(_Data row, _Data args) {
    if (args['filename'] != row['name'] ||
        _handoff.page?['session'] != session?['session'] ||
        _handoff.page?['navigation'] != pageRevision ||
        args['origin'] is! String) return false;
    final target = Uri.tryParse(args['origin']);
    if (target == null ||
        target.scheme != 'https' ||
        target.userInfo.isNotEmpty ||
        target.port != 443 ||
        !{'www.rruff.net', 'rruff.net', 'rruff.info', 'www.rruff.info'}
            .contains(target.host)) return false;
    if (row['kind'] == 'link') return true;
    final endpoint = row['kind'] == 'image' ? 'downloadimage' : 'downloadfile';
    return target.path == '/odr/view/$endpoint/${row['number']}';
  }
}
