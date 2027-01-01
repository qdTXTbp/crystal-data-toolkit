part of 'rruff_dialog.dart';

extension _RruffBrowser on _Desk {
  Future<dynamic> _send(String op, [_Data args = const {}]) async {
    if (view.isEmpty) return null;
    final owner = view;
    try {
      return await _bridge.invokeMethod<dynamic>(op, {'view': view, ...args});
    } on PlatformException catch (e) {
      if (mounted && owner == view && op != 'close' && op != 'hide') {
        update(() {
          browserNote = e.message ?? e.code;
        });
      }
    } on MissingPluginException {
      if (mounted && owner == view && op != 'close') _runtimeError();
    }
    return null;
  }

  void _runtimeError([_Data? evidence]) {
    _deadline?.cancel();
    _handoff.stop();
    update(() {
      dead = true;
      loaded = false;
      loadingSite = false;
      error = t('内置官网启动失败。请检查 WebView2 运行时或查看已下载资料。',
          'WebView2 is unavailable. Check the runtime or view your downloads.');
      if (evidence?['code'] is int) {
        final code =
            (evidence!['code'] as int).toRadixString(16).padLeft(8, '0');
        error += ' (${evidence["stage"]} 0x$code)';
      }
    });
  }

  void _syncBounds() {
    if (!mounted || !native || _siteWaiting) return;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted || !native || _siteWaiting) return;
      final box = _surface.currentContext?.findRenderObject();
      if (box is! RenderBox || !box.attached || !box.hasSize) return;
      final d = View.of(context).devicePixelRatio;
      final r = (box.localToGlobal(Offset.zero) * d) & (box.size * d);
      if (bounds == r) return;
      bounds = r;
      unawaited(_send('bounds', {
        'left': r.left.ceil(),
        'top': r.top.ceil(),
        'right': r.right.floor(),
        'bottom': r.bottom.floor()
      }));
    });
  }

  Future<void> _closeSite() async {
    _deadline?.cancel();
    _handoff.reset();
    ++pageRevision;
    navigation = null;
    expectedFile = '';
    expectedId = null;
    if (view.isEmpty) return;
    final closing = _send('close');
    view = '';
    bounds = null;
    await closing;
  }

  void _watchSite() {
    _deadline?.cancel();
    _deadline = Timer(const Duration(seconds: 28), () {
      if (mounted && !loaded && incoming == null && mode == _Mode.site)
        update(() {
          browserNote = t('官网响应较慢，可重试或查看已下载资料。',
              'Slow response. Reload or view downloads.');
        });
    });
  }

  Future<void> _openSite(String address,
      {String? access, String? expected, String? id, bool manual=false}) async {
    if (_limited || locked) return;
    final ticket = epoch;
    await _closeSite();
    if (!current(ticket)) return;
    if(!manual && expected==null) _arm(reveal:session?['advanced']==true);
    _show(_Mode.site);
    update(() {
      view = '${DateTime.now().microsecondsSinceEpoch}-${++_Desk._views}';
      expectedFile = expected ?? '';
      expectedId = id;
      serial = 0;
      url = address;
      loaded = false;
      loadingSite = true;
      back = false;
      dead = false;
      filled = false;
      manualForm = session!['advanced'] == true;
      formTerm = session!['direct'] == true || dataset == _packs
          ? null
          : session!['term'];
      browserNote = switch (access) {
        'verification' => t('正在核对访问状态，验证后将自动显示结果。',
            'Checking access. Results will appear after verification.'),
        'network' =>
          t('直连失败，正在尝试内置官网。', 'Connection failed. Trying the in-app site.'),
        'lookup' => t('直达链接失效，已切换到官网检索。', 'Direct link expired. Trying the search form.'),
        'transfer' => t('请在官网选择同一附件并核对大小。', 'Select the same attachment and check its size.'),
        'page' => t('收到网页，未保存为附件。请在官网核对。', 'Received a page, not a file. Check the official site.'),
        _ => t('正在打开官网…', 'Opening RRUFF…'),
      };
    });
    _watchSite();
    _syncBounds();
    final owner = view;
    await _send('create', {'url': address});
    if (current(ticket) && owner == view) {
      bounds = null;
      _syncBounds();
      WidgetsBinding.instance.scheduleFrame();
    }
  }

  Future<_Data> _page(String op, {int index = -1, String filename = '',
      int offset = 0, int? revision}) async {
    final raw = await _send('page', {
      'script': rruffPageScript(
          dataset: dataset,
          term: session?['term'] ?? '',
          advanced: manualForm,
          operation: op,
          index: index,
          offset: offset,
          revision: revision,
          filename: filename)
    });
    if (raw is String) {
      try {
        final result = jsonDecode(raw);
        if (result is _Data) return result;
      } on FormatException {
        return {};
      }
    }
    return {};
  }

  Future<void> _assist(String owner, {int status = 0}) async {
    final revision = pageRevision, ticket = epoch;
    final fill = status < 400 && !filled && (formTerm ?? '').isNotEmpty;
    if (fill) await Future<void>.delayed(const Duration(milliseconds: 600));
    if (!current(ticket) ||
        view != owner ||
        !native ||
        revision != pageRevision ||
        !loaded && status < 400 ||
        session == null) return;
    final data = await _page(fill ? 'fill' : 'inspect');
    if (!current(ticket) ||
        view != owner ||
        !native ||
        revision != pageRevision ||
        !loaded && status < 400) return;
    if(_handoff.automatic && (data['verification']==true || status==401 || status==403)){
      _expose();
      _scheduleRead();
    }else if(_handoff.automatic && (data['manual']==true || data['filled']==true || status>=400)){
      _expose();
    }
    update(() {
      if (data['verification'] == true) {
        browserNote = t('请在官网完成真人验证，完成后自动返回结果。',
            'Finish the human check to return to results.');
      } else if (status == 403 || status == 401) {
        browserNote = t('官网拒绝访问（HTTP $status）。请查看官网提示或查看已下载资料。',
            'Access denied (HTTP $status). Check the page or view downloads.');
      } else if (status == 404 || status == 410) {
        browserNote = t('链接失效（HTTP $status）。请重新检索当前编号。',
            'Link expired (HTTP $status). Search for this ID again.');
      } else if (status >= 400) {
        browserNote = t('官网返回 HTTP $status。请稍后重试。',
            'RRUFF returned HTTP $status. Try again later.');
      } else if (data['empty'] == true) {
        browserNote = t('官网未找到匹配记录。可修改检索条件后重试。',
            'No matching records reported by RRUFF. Try different criteria.');
      } else if (data['filled'] == true || data['submitted'] == true) {
        filled = true;
        browserNote = data['submitted'] == true
            ? t('已提交检索。请核对编号和附件。',
                'Search submitted. Check the record and file.')
            : t('已填写检索词，请核对后点击官网 Search。',
                'Check the term, then click Search.');
      } else if (fill) {
        browserNote = t('可复制检索词到官网对应字段，再点 Search。',
            'Copy the term to the matching field and click Search.');
      } else {
        browserNote = t(
            '点击官网附件，或使用“本页文件”预览。', 'Click an attachment or choose Page files.');
      }
    });
  }

  Future<void> _files() async {
    if (!native || !loaded || locked || pending) return;
    final owner = view, ticket = epoch, revision = pageRevision;
    bool same() =>
        current(ticket) &&
        native &&
        loaded &&
        owner == view &&
        revision == pageRevision &&
        !locked;
    final list = <_Data>[];
    int? batch;
    var offset = 0;
    _Data result = {};
    update(() => pending = true);
    try {
      while (same()) {
        result = await _page('files', offset: offset, revision: batch);
        if (!same()) return;
        batch ??= result['revision'] as int?;
        if (result['changed'] == true || result['revision'] != batch ||
            offset > 0 && (result['files'] is! List || result['verification'] == true)) {
          update(() => browserNote = t('页面已变化，请重新选择。', 'Page changed. Choose again.'));
          return;
        }
        list.addAll((result['files'] as List? ?? const []).whereType<_Data>()
            .where((v) => v['name'] is String && v['index'] is int &&
                (expectedFile.isEmpty || expectedFile == v['name'])));
        final next = result['next'];
        if (next is! int || next <= offset) break;
        offset = next;
        update(() => browserNote = t('已找到 ${list.length} 个附件…', 'Found ${list.length} attachments…'));
      }
    } finally {
      if (current(ticket) && owner == view) update(() => pending = false);
    }
    if (!same()) return;
    if (list.isEmpty) {
      update(() {
        browserNote = result['verification'] == true
            ? t('请先完成官网验证。', 'Complete verification first.')
            : result['empty'] == true
                ? t('官网未找到匹配记录。', 'No matching records reported by RRUFF.')
                : t('未找到直接文件链接。请展开记录并点文件名或官网导出按钮。',
                    'Open the record, then click its filename or export control.');
      });
      return;
    }
    var shown = list;
    final choice = await _popup<_Data>((c) => StatefulBuilder(
        builder: (c, redraw) => AlertDialog(
                title: Text(t(
                    '本页文件 · ${shown.length}', 'Page files · ${shown.length}')),
                content: SizedBox(
                    width: 600,
                    height: 420,
                    child: Column(children: [
                      TextField(
                          key: const Key('rruff-page-filter'),
                          decoration: InputDecoration(
                              hintText: t('按编号、波长或方向筛选',
                                  'Filter by ID, wavelength or direction')),
                          onChanged: (value) =>
                              redraw(() => shown = _filtered(list, value))),
                      Expanded(
                          child: shown.isEmpty
                              ? Center(
                                  child:
                                      Text(t('没有匹配项。', 'No matching files.')))
                              : ListView.builder(
                                  itemCount: shown.length,
                                  itemBuilder: (_, i) => ListTile(
                                      title: Text(shown[i]['name']),
                                      subtitle: (shown[i]['variant'] ?? '') == ''
                                          ? null : Text(shown[i]['variant']),
                                      onTap: () =>
                                          Navigator.pop(c, shown[i])))),
                    ])),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(c),
                      child: Text(t('取消', 'Cancel')))
                ])));
    if (!same() || choice == null) return;
    expectedFile = choice['name'];
    final action = await _page('collect',
        index: choice['index'], filename: choice['name'], revision: batch);
    if (action['requested'] != true && same())
      update(() {
        if (expectedId == null) expectedFile = '';
        browserNote =
            t('页面内容已变化，请重新选择。', 'Page changed. Select the file again.');
      });
  }

  Future<void> _offer(_Data args) async {
    final id = args['serial'] as int;
    final picked = _handoff.request;
    if (!receiving || locked || pending && picked==null || session == null || id <= serial) {
      await _send('cancel', {'serial': id});
      return;
    }
    final owner = view, ticket = epoch, revision = pageRevision;
    final sourceSession = session!['session'], entry = expectedId;
    final filename = args['filename'] as String;
    if(picked!=null) {
      if(!_sameOffer(picked,args)){
        await _send('cancel', {'serial':id});
        if(current(ticket)&&identical(picked,_handoff.request)){
          _fail(t('官网返回的文件与所选附件不符，已取消。','The offered file does not match your selection.'));
        }
        return;
      }
      _handoff.wait?.cancel();
    }
    if (expectedFile.isNotEmpty && expectedFile != filename) {
      await _send('cancel', {'serial': id});
      if (mounted && view == owner) {
        _fail(t('与所选文件不符，已停止。请点选 $expectedFile。',
            'File mismatch. Select $expectedFile.'));
      }
      return;
    }
    final size = args['size'] as int;
    final accept = picked!=null && size>=0 && size<=2*1024*1024 && !filename.toLowerCase().endsWith('.zip')
        ? true : await _popup<bool>((c) => AlertDialog(
            scrollable: true,
            title: Text(t('预览官网附件', 'Preview official file')),
            content: SizedBox(
                width: 435,
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      SelectableText(filename,
                          style: Theme.of(c).textTheme.titleMedium),
                      const SizedBox(height: 10),
                      Text(
                          '${Uri.tryParse(args["origin"])?.host ?? "RRUFF"} · ${size >= 0 ? _size(size) : t("大小未知", "Size unknown")}'),
                      const SizedBox(height: 10),
                      Text(t('先在临时目录接收并校验，确认保存时再选择位置。',
                          'Temporary preview only. Choose a location when saving.')),
                    ])),
            actions: [
              TextButton(
                  onPressed: () => Navigator.pop(c, false),
                  child: Text(t('取消', 'Cancel'))),
              FilledButton(
                  key: const Key('rruff-take'),
                  onPressed: () => Navigator.pop(c, true),
                  child: Text(t('获取并预览', 'Fetch preview'))),
            ]));
    if (!mounted || view != owner) return;
    if (accept != true ||
        !current(ticket) ||
        revision != pageRevision ||
        !receiving ||
        sourceSession != session?['session']) {
      await _send('cancel', {'serial': id});
      if (current(ticket))
        update(() {
          if(picked!=null) {
            _endSelection();
            pending=false;
            note=t('已取消接收。','Transfer cancelled.');
          }
          if (expectedId == null) expectedFile = '';
          browserNote = accept == true
              ? t('页面已变化，请重新核对所选附件。',
                  'Page changed. Review the attachment again.')
              : t('已取消接收。', 'Transfer cancelled.');
        });
      return;
    }
    update(() {
      pending = true;
      serial = id;
      incomingName = filename;
      received = 0;
      total = size;
      resumable = false;
      error = '';
      note = '';
    });
    try {
      final slot = await _call('offer', {
        'session': sourceSession,
        if (entry != null) 'id': entry,
        if(picked!=null && picked['kind']!='link') 'officialFile':picked['number'],
        if(picked!=null && picked['kind']!='link') 'officialKind':picked['kind'],
        if(picked!=null && picked['record']!='' && session!['dataset']=='samples') 'selectedRecord':picked['record'],
        'confirm': true,
        'filename': filename,
        'origin': args['origin']
      });
      if (!current(ticket) ||
          view != owner ||
          revision != pageRevision ||
          !receiving) {
        await _release(slot['handle']);
        if (mounted && view == owner) await _send('cancel', {'serial': id});
        if (current(ticket) && view == owner)
          update(() {
            pending = false;
            _endSelection();
          });
        return;
      }
      final handle = slot['handle'] as String;
      _owned.add(handle);
      incoming = handle;
      if (slot['name'] != filename)
        throw ApiError(
            t('实际文件名有变化，请重新选择。', 'The filename changed. Choose again.'));
      if (size > (slot['maximum'] as int))
        throw ApiError(t('附件超过单件预览上限。', 'File exceeds preview size limit.'));
      if (await _send('accept', {'serial': id, ...slot}) != true &&
          current(ticket) &&
          incoming == handle)
        throw ApiError(t('无法接收此附件。', 'Could not start transfer.'));
    } catch (e) {
      if (view == owner && current(ticket)) {
        final handle = incoming;
        await _send('cancel', {'serial': id});
        await _release(handle);
        if (!current(ticket) || view != owner || incoming != handle) return;
        incoming = null;
        _fail(e);
      }
    }
  }

  Future<void> _event(MethodCall event) async {
    if (!mounted || event.arguments is! Map) return;
    final args = (event.arguments as Map).cast<String, dynamic>();
    final owner = view;
    if (owner.isEmpty || args['view'] != owner) return;
    final nav = args['navigation'];
    if (nav is int &&
        event.method != 'loading' &&
        navigation != null &&
        nav != navigation) return;
    switch (event.method) {
      case 'runtime':
        _runtimeError(args);
        return;
      case 'loading':
        if(_handoff.request!=null && incoming==null && !confirming) {
          _deferSelection();
        }
        update(() {
          ++pageRevision;
          if(_handoff.automatic) {
            _handoff.observed=null;
            _handoff.round=0;
          }
          if (nav is int) navigation = nav;
          loaded = false;
          loadingSite = true;
          if (mode == _Mode.site) error = '';
        });
        _watchSite();
        _scheduleRead(after:950);
        return;
      case 'recordsChanged':
        if(_handoff.automatic && !_limited && !dead && !locked &&
            _handoff.scan?.isActive!=true) _scheduleRead(after:380);
        return;
      case 'loaded':
        _deadline?.cancel();
        final status = args['status'] as int? ?? 0;
        update(() {
          if (nav is int) navigation = nav;
          loaded = status < 400;
          loadingSite = false;
          back = args['back'] == true;
          url = args['url'];
          if (mode == _Mode.site) error = '';
        });
        if (status == 429 || (status == 503 && (args['retryAfter'] ?? 0) > 0)) {
          _handoff.stop();
          final wait = (args['retryAfter'] as int? ?? 0);
          final seconds = wait > 0 ? wait : 60;
          _pauseRequests(seconds);
          update(() {
            browserNote = t('官网限流（HTTP $status），$seconds 秒后可刷新。可随时转到已下载。',
                'Rate limited (HTTP $status). Reload in $seconds s or view downloads.');
          });
          return;
        }
        if(_handoff.automatic && status<400) {
          _scheduleRead(after:300);
          if(filled||formTerm==null||formTerm!.isEmpty) return;
        }
        await _assist(owner, status: status);
        return;
      case 'blocked':
        _deadline?.cancel();
        _expose(manual:true);
        update(() {
          loadingSite = false;
          browserNote =
              t('已阻止非 RRUFF 官网跳转。', 'Only RRUFF destinations are allowed.');
        });
        return;
      case 'network':
        _deadline?.cancel();
        _expose(manual:true);
        update(() {
          ++pageRevision;
          loaded = false;
          loadingSite = false;
          final code = args['code'];
          final cause = switch (code) {
            1 || 2 || 3 || 4 || 5 => t('证书验证失败', 'Certificate check failed'),
            7 => t('官网连接超时', 'Site timed out'),
            11 => t('网络已断开', 'Disconnected'),
            13 => t('无法解析官网域名', 'Cannot resolve the site'),
            _ => t('未能加载官网', 'Cannot reach RRUFF')
          };
          browserNote = t('$cause（WebView2 $code）。可刷新重试或转到已下载。',
              '$cause (WebView2 $code). Reload or view downloads.');
        });
        return;
      case 'busy':
        update(() {
          browserNote = t('请先完成当前文件。', 'Finish the current file first.');
        });
        return;
      case 'offer':
        _deadline?.cancel();
        update(() {
          loadingSite = false;
        });
        await _offer(args);
        return;
    }
    if (incoming == null || args['serial'] != serial || checkingFile) return;
    final handle = incoming!;
    if (event.method == 'progress') {
      update(() {
        received = args['received'];
        total = args['total'];
        resumable = false;
      });
      return;
    }
    if (event.method == 'interrupted' && args['resumable'] == true) {
      update(() {
        resumable = true;
      });
      return;
    }
    if (event.method == 'interrupted' || event.method == 'limit') {
      await _release(handle);
      if (!mounted || incoming != handle) return;
      incoming = null;
      _fail(event.method == 'limit'
          ? t('附件过大，已安全停止。', 'Size limit reached.')
          : t('传输中断。请重新点选该文件。', 'Interrupted. Select the file again.'));
      return;
    }
    if (event.method != 'complete') return;
    final ticket = epoch;
    update(() {
      checkingFile = true;
      note = t('正在校验原件…', 'Verifying…');
    });
    try {
      final row =
          await _call('finish', {'handle': handle, 'size': args['received']});
      if (!current(ticket) || incoming != handle || view != owner) {
        await _release(handle);
        return;
      }
      if (row['name'] != incomingName ||
          row['dataset'] != session?['dataset'] ||
          row['handle'] != handle) {
        throw ApiError(t('原件与已核对的附件不符。请重新选择。',
            'The file does not match the reviewed attachment.'));
      }
      incoming = null;
      checkingFile = false;
      final chosen=_handoff.request;
      _endSelection();
      expectedFile = '';
      expectedId = null;
      if(chosen!=null) {
        _preview(row,from:_Mode.results,selection:chosen['id']);
      }else{
        _preview(row);
      }
    } catch (e) {
      if (current(ticket) && incoming == handle) {
        unawaited(_release(handle));
        incoming = null;
        checkingFile = false;
        _fail(e);
      }
    }
  }

  Widget _browser() {
    _syncBounds();
    if (_siteWaiting) return _waitingForRecords();
    if (dead)
      return Center(
          child: OutlinedButton.icon(
              onPressed: _limited
                  ? null
                  : () => _openSite(session!['url'],
                      expected: expectedFile.isEmpty?null:expectedFile, id: expectedId),
              icon: const Icon(Icons.refresh),
              label: Text(t('重试官网', 'Retry site'))));
    final blocked = locked || pending || _limited;
    final compact = MediaQuery.sizeOf(context).width < 720 ||
        MediaQuery.textScalerOf(context).scale(14) > 20;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Padding(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
          child: Wrap(
              spacing: 4,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                if(session!=null)
                  IconButton.filledTonal(
                      key: const Key('rruff-read-results'),
                      tooltip:t('读取到工具内','Show in the tool'),
                      onPressed:blocked||!loaded?null:_syncSite,
                      icon:const Icon(Icons.view_list_outlined)),
                IconButton(
                    tooltip: t('后退', 'Back'),
                    onPressed: !blocked && back ? () => _send('back') : null,
                    icon: const Icon(Icons.arrow_back)),
                IconButton(
                    tooltip: t('刷新官网', 'Reload'),
                    key: const Key('rruff-reload'),
                    onPressed: blocked
                        ? null
                        : loadingSite && navigation == null
                            ? () => _openSite(session!['url'],
                                expected: expectedFile.isEmpty?null:expectedFile, id: expectedId)
                            : () => _send('reload'),
                    icon: const Icon(Icons.refresh)),
                if (!compact)
                  Text(Uri.tryParse(url)?.host ?? 'www.rruff.net',
                      style: Theme.of(context).textTheme.bodySmall),
                if ((session?['term'] ?? '').isNotEmpty)
                  if (compact)
                    IconButton(
                        tooltip: t('复制检索词', 'Copy term'),
                        icon: const Icon(Icons.copy_outlined),
                        onPressed: () => Clipboard.setData(
                            ClipboardData(text: session!['term'])))
                  else
                    TextButton.icon(
                        onPressed: () => Clipboard.setData(
                            ClipboardData(text: session!['term'])),
                        icon: const Icon(Icons.copy_outlined, size: 16),
                        label: Text(t('复制检索词', 'Copy term'))),
                if (dataset != _packs)
                  if (compact)
                    IconButton(
                        key: const Key('rruff-form'),
                        tooltip: t('检索表单', 'Search form'),
                        icon: const Icon(Icons.manage_search),
                        onPressed: blocked ? null : _form)
                  else
                    TextButton.icon(
                        key: const Key('rruff-form'),
                        onPressed: blocked ? null : _form,
                        icon: const Icon(Icons.manage_search),
                        label: Text(t('检索表单', 'Search form'))),
                if (compact)
                  IconButton.filledTonal(
                      key: const Key('rruff-page-files'),
                      tooltip: t('本页文件', 'Page files'),
                      onPressed: blocked || !loaded ? null : _files,
                      icon: const Icon(Icons.file_present_outlined))
                else
                  FilledButton.tonalIcon(
                      key: const Key('rruff-page-files'),
                      onPressed: blocked || !loaded ? null : _files,
                      icon: const Icon(Icons.file_present_outlined),
                      label: Text(t('本页文件', 'Page files'))),
              ])),
      if (incoming == null && expectedFile.isNotEmpty)
        Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: Row(children: [
              Expanded(
                  child: Tooltip(
                      message: expectedFile,
                      child: Text(
                          t('待核对 · $expectedFile', 'Selected · $expectedFile'),
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis))),
              IconButton(
                  key: const Key('rruff-reselect'),
                  tooltip:
                      t('取消并从官网另选', 'Cancel and choose another file on RRUFF'),
                  icon: const Icon(Icons.close),
                  onPressed: locked || pending
                      ? null
                      : () => update(() {
                            expectedFile = '';
                            expectedId = null;
                            error = '';
                            browserNote = t('已取消选择。请重新点击官网附件。',
                                'Selection cleared. Choose a file on RRUFF.');
                          }))
            ])),
      if (incoming != null)
        Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: Row(children: [
              Expanded(
                  child: Text(incomingName, overflow: TextOverflow.ellipsis)),
              Flexible(
                  child: Text('${_size(received)} / ${_size(total)}',
                      maxLines: 2, overflow: TextOverflow.ellipsis)),
              if (resumable)
                TextButton(
                    onPressed: () => _send('resume', {'serial': serial}),
                    child: Text(t('继续传输', 'Resume'))),
            ]))
      else
        Padding(
            padding: const EdgeInsets.fromLTRB(16, 0, 16, 6),
            child: Text(browserNote,
                style: Theme.of(context).textTheme.bodySmall,
                maxLines: 3,
                overflow: TextOverflow.ellipsis)),
      if (loadingSite || incoming != null)
        LinearProgressIndicator(
            value: incoming != null && total > 0
                ? (received / total).clamp(0.0, 1.0)
                : null),
      Expanded(child: LayoutBuilder(builder: (c, box) {
        _syncBounds();
        return SizedBox.expand(
            key: _surface,
            child:
                ColoredBox(color: Theme.of(c).colorScheme.surfaceContainerLow));
      }))
    ]);
  }

  void _form() {
    _arm(reveal:true);
    _handoff.target='';
    formTerm = session?['term'];
    filled = false;
    manualForm = true;
    ++pageRevision;
    _send('navigate', {'url': session!['form']});
  }
}
