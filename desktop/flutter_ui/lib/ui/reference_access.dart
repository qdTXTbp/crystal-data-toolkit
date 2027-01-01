part of 'reference_desk.dart';

/// Only an already confirmed request can open a gate. Concurrent providers
/// finish independently and any necessary human prompts appear one at a time.
extension _Access on _ReferenceDeskState {
  bool _hasPortal(_Row source) =>
      const {'partial', 'subscription'}.contains(source['access']) &&
      const {
        'gema',
        'materials_project',
        'mindat',
        'ccdc',
        'cas',
        'chemspider',
        'icsd',
        'icdd',
        'scifinder',
        'reaxys'
      }.contains(source['id']);

  Future<void> _portal(_Row source, String url, String term) async {
    final uri = Uri.tryParse(url);
    final hosts = (source['hosts'] as List).cast<String>();
    if (uri == null ||
        uri.scheme != 'https' ||
        uri.userInfo.isNotEmpty ||
        uri.port != 443 ||
        !hosts.contains(uri.host) ||
        !url.startsWith('https://${uri.host}/')) {
      throw ApiError(t('没有登记此来源。', 'The source is not registered.'));
    }
    final key = source['id'] as String;
    final page = current, generation = page.generation, before = _searchEpoch;
    bool active() =>
        mounted &&
        page == current &&
        generation == page.generation &&
        before == _searchEpoch;
    final prior = _gateTail, done = Completer<void>();
    _gateTail = done.future;
    _Row? offer, record;
    String? ticket;
    bool abandoned = false;
    Future<void> cancel(String token) async {
      try {
        await _call('resume', {
          'source': key,
          'operation': 'website',
          'ticket': token,
          'cancel': true
        });
      } catch (_) {}
    }

    Future<_Row> reserve(_Row details) async {
      if (!active() || abandoned || offer != null)
        throw ApiError(t('附件选择已变化。', 'The selection changed.'));
      offer = details;
      final slot = await _call('website', {
        'source': key,
        'name': details['name'],
        'host': details['host'],
        'confirm': true
      });
      final token = slot['ticket'] as String;
      if (abandoned || !active()) {
        await cancel(token);
        throw ApiError(t('已取消。', 'Cancelled.'));
      }
      ticket = token;
      return {
        'stage': slot['stage'],
        'handle': slot['handle'],
        'maximum': slot['maximum']
      };
    }

    try {
      await prior;
      if (!active()) return;
      final value = await McpLocalOnly.push<_Row>(
          Navigator.of(context, rootNavigator: true),
          DialogRoute<_Row>(
              context: context,
              barrierDismissible: false,
              builder: (_) => _AccessDialog(
                      gate: {
                        'url': url,
                        'host': uri.host,
                        'hosts': hosts,
                        'provider': key
                      },
                      name: source['title'],
                      target: term,
                      english: widget.english,
                      reserve: reserve)));
      if (!active() || value == null) return;
      if (value['error'] is String) throw ApiError(value['error']);
      final size = value['size'];
      if (offer == null ||
          ticket == null ||
          size is! int ||
          size <= 0 ||
          (offer!['size'] >= 0 && offer!['size'] != size)) {
        throw ApiError(t('传输不完整。', 'Incomplete transfer.'));
      }
      record = await _call('resume', {
        'operation': 'website',
        'source': key,
        'confirm': true,
        'ticket': ticket,
        'size': size
      });
      ticket = null;
      if (!active()) return;
      final name = offer!['name'] as String;
      final id = name.substring(0, name.lastIndexOf('.')).trim();
      final format = name.split('.').last.toLowerCase();
      if (record['filename'] != name ||
          record['transport'] != offer!['host'] ||
          record['website'] != true ||
          record['choices'] is! List ||
          (record['choices'] as List).length != 1 ||
          record['choices'][0]['size'] != size) {
        throw ApiError(
            t('官网附件与选择不符。', 'The attachment did not match your selection.'));
      }
      await _getRecord({'source': key, 'id': id, 'format': format},
          fromWebsite: record);
    } finally {
      abandoned = true;
      if (ticket != null) await cancel(ticket!);
      if (record?['handle'] is String) {
        try {
          await _call('website',
              {'source': key, 'handle': record!['handle'], 'discard': true});
        } catch (_) {}
      }
      done.complete();
    }
  }

  Future<_Row> _withAccess(
      String action, _Row params, bool Function() active) async {
    final first = await _call(action, {...params, 'interactive': true});
    final gate = first['gate'];
    if (gate == null) return first;
    final source = params['source'] as String;
    final uri = gate is _Row && gate['url'] is String
        ? Uri.tryParse(gate['url'])
        : null;
    if (gate is! _Row ||
        first['source'] != source ||
        gate['source'] != source ||
        gate['operation'] != action ||
        gate['ticket'] is! String ||
        !RegExp(r'^[0-9a-f]{48}$').hasMatch(gate['ticket']) ||
        uri == null ||
        uri.scheme != 'https' ||
        uri.userInfo.isNotEmpty ||
        uri.hasFragment ||
        uri.port != 443 ||
        uri.host != gate['host'] ||
        !_hosts(source).contains(uri.host) ||
        !(gate['url'] as String).startsWith('https://${uri.host}/')) {
      throw ApiError(
          t('官网验证来源与请求不符。', 'The access request does not match the provider.'));
    }
    final prior = _gateTail;
    final done = Completer<void>();
    _gateTail = done.future;
    final proof = {
      'ticket': gate['ticket'],
      'operation': action,
      'source': source
    };
    bool consumed = false;
    try {
      await prior;
      if (!active() || ModalRoute.of(context)?.isCurrent != true) {
        throw ApiError(t('操作已取消。', 'Cancelled.'));
      }
      Future<_Row> reserve(_Row _) =>
          _call('resume', {...proof, 'confirm': true, 'reserve': true});
      final value = await McpLocalOnly.push<_Row>(
          Navigator.of(context, rootNavigator: true),
          DialogRoute<_Row>(
              context: context,
              barrierDismissible: false,
              builder: (_) => _AccessDialog(
                  gate: gate,
                  reserve: reserve,
                  english: widget.english,
                  name: _sourceName(source),
                  target:
                      params[action == 'online' ? 'query' : 'id'] as String)));
      if (!active() || value == null)
        throw ApiError(t('验证已取消，原有资料已保留。', 'Verification cancelled.'));
      if (value['error'] is String) throw ApiError(value['error']);
      final data = value['data'];
      final response = await _call('resume', {
        ...proof,
        'confirm': true,
        if (data is Uint8List)
          'data': base64Encode(data)
        else
          'size': value['size']
      });
      consumed = true;
      return response;
    } finally {
      if (!consumed) {
        try {
          await _call('resume', {...proof, 'cancel': true});
        } catch (_) {}
      }
      done.complete();
    }
  }
}

class _AccessDialog extends StatefulWidget {
  final _Row gate;
  final String name, target;
  final bool english;
  final Future<_Row> Function(_Row) reserve;
  const _AccessDialog(
      {required this.gate,
      required this.name,
      required this.target,
      required this.english,
      required this.reserve});
  @override
  State<_AccessDialog> createState() => _AccessState();
}

class _AccessState extends State<_AccessDialog> with WidgetsBindingObserver {
  static const channel = MethodChannel('crystal/reference-access');
  final _surface = GlobalKey();
  final _id = DateTime.now().microsecondsSinceEpoch.toString();
  int? _navigation, _serial;
  bool _visible = false, _closed = false, _busy = false;
  Timer? _deadline, _delay;
  Rect? _bounds;
  String? _host;
  _Row? _offered;
  bool get _portal => widget.gate['provider'] != null;
  String _message = '';
  String t(String zh, String en) => widget.english ? en : zh;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    channel.setMethodCallHandler(_event);
    _deadline = Timer(const Duration(minutes: 9),
        () => _fail(t('验证已超时，请重新选择。', 'Verification expired.')));
    unawaited(_send('create', {
      'url': widget.gate['url'],
      if (_portal) 'provider': widget.gate['provider']
    }));
  }

  Future<dynamic> _send(String command, [_Row args = const {}]) async {
    if (_closed && command != 'close') return null;
    try {
      return await channel.invokeMethod(command, {'view': _id, ...args});
    } on Exception {
      if (!_closed)
        _fail(t('官网会话不可用，请检查 WebView2。', 'WebView2 is unavailable.'));
    }
  }

  void _finish(_Row? result) {
    if (_closed || !mounted) return;
    _closed = true;
    _delay?.cancel();
    _deadline?.cancel();
    unawaited(_send('close'));
    if (ModalRoute.of(context)?.isCurrent == true)
      Navigator.pop(context, result);
  }

  void _fail(String message) => _finish({'error': message});

  @override
  void didChangeMetrics() => _position();
  void _position() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted || _closed || !_visible) return;
      final box = _surface.currentContext?.findRenderObject();
      if (box is! RenderBox || !box.attached || !box.hasSize) return;
      final d = View.of(context).devicePixelRatio;
      final r = (box.localToGlobal(Offset.zero) * d) & (box.size * d);
      if (_bounds == r) return;
      _bounds = r;
      unawaited(_send('bounds', {
        'left': r.left.ceil(),
        'top': r.top.ceil(),
        'right': r.right.floor(),
        'bottom': r.bottom.floor()
      }));
    });
  }

  void _reveal() {
    if (!mounted || _closed || _busy || _offered != null) return;
    setState(() => _visible = true);
    _position();
  }

  Future<void> _event(MethodCall event) async {
    if (_closed || !mounted || event.arguments is! Map) return;
    final args = event.arguments as Map;
    if (args['view'] != _id) return;
    final nav = args['navigation'];
    if (event.method == 'loading') {
      if (_portal && args['host'] is String) {
        if (_offered != null || _busy) {
          _fail(t(
              '页面已切换，请重新核对附件。', 'Page changed. Review the attachment again.'));
          return;
        }
        setState(() => _host = args['host']);
      }
      _navigation = nav;
      _delay?.cancel();
      return;
    }
    if (nav != null && nav != _navigation) return;
    switch (event.method) {
      case 'loaded':
        final status = args['status'] as int? ?? 0;
        if (status == 429 || (status == 503 && (args['retryAfter'] ?? 0) > 0)) {
          final wait = args['retryAfter'] as int? ?? 0;
          _fail(t('官网限流，请在 ${wait > 0 ? wait : 60} 秒后重试。',
              'Rate limited. Retry in ${wait > 0 ? wait : 60} s.'));
          return;
        }
        if (status >= 400 && status != 401 && status != 403) {
          _fail(t(
              '来源返回 HTTP $status，未读取记录。', 'HTTP $status. No record received.'));
          return;
        }
        // Give the actual document response time to arrive first. The title,
        // URL and a successful navigation alone never grant access.
        _delay?.cancel();
        if (status == 200 && args['atTarget'] == true) {
          _delay = Timer(const Duration(milliseconds: 700), _reveal);
        } else {
          _reveal();
        }
        return;
      case 'response':
        if (_portal) return;
        final bytes = args['data'];
        if (!_busy &&
            bytes is Uint8List &&
            bytes.isNotEmpty &&
            bytes.length <= 8388608) {
          _finish({'data': bytes});
        } else {
          _fail(t('官网记录无效，未保存。', 'Invalid provider response.'));
        }
        return;
      case 'offer':
        if (_busy ||
            args['serial'] is! int ||
            args['size'] is! int ||
            args['size'] > 8388608) {
          _fail(t('附件超过 8 MiB 或已有传输。',
              'File exceeds 8 MiB or another transfer is in progress.'));
          return;
        }
        _serial = args['serial'];
        if (_portal) {
          final name = args['filename'], host = args['host'];
          if (_offered != null ||
              host is! String ||
              !(widget.gate['hosts'] as List).contains(host) ||
              name is! String ||
              name.length > 180 ||
              RegExp(r'[\\/:*?"<>|\x00-\x1f\u202a-\u202e\u2066-\u2069]')
                  .hasMatch(name) ||
              !RegExp(r'\.(cif|csv|ris)$', caseSensitive: false)
                  .hasMatch(name)) {
            await _send('cancel', {'serial': _serial});
            if (!_closed)
              setState(() => _message = t('此处仅接收官网 CIF、CSV 或 RIS。',
                  'Only CIF, CSV or RIS exports are supported.'));
            return;
          }
          await _send('hide');
          if (!_closed)
            setState(() {
              _visible = false;
              _bounds = null;
              _message = '';
              _offered = {'name': name, 'host': host, 'size': args['size']};
            });
          return;
        }
        await _receive();
        return;
      case 'complete':
        if (_busy && _serial == args['serial'])
          _finish({'size': args['received']});
        return;
      case 'blocked':
        _fail(t('官网要求前往其他域名，请通过来源支持的授权入口继续。',
            'This sign-in needs another domain. Use the supported provider flow.'));
        return;
      case 'network':
      case 'runtime':
      case 'interrupted':
      case 'limit':
        _fail(t(
            '读取中断，请重试或在来源核对访问权限。', 'Interrupted. Retry or check your access.'));
    }
  }

  Future<void> _receive() async {
    if (_busy || _closed) return;
    final offer = _offered;
    setState(() {
      _busy = true;
      _visible = false;
      _offered = null;
      _message = t('正在接收所选记录…', 'Receiving the selected record…');
    });
    await _send('hide');
    if (_closed) return;
    try {
      final slot = await widget.reserve(offer ?? {});
      if (_closed) return;
      if (await _send('accept', {'serial': _serial, ...slot}) != true) {
        _fail(t('未能接收所选附件。', 'Could not receive the attachment.'));
      }
    } catch (_) {
      _fail(t('临时接收位置不可用，请重新选择。', 'Unable to prepare preview.'));
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _delay?.cancel();
    _deadline?.cancel();
    channel.setMethodCallHandler(null);
    if (!_closed) {
      _closed = true;
      unawaited(_send('close'));
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final host = _offered?['host'] ?? _host ?? widget.gate['host'];
    return Dialog(
        clipBehavior: Clip.antiAlias,
        insetPadding: const EdgeInsets.all(12),
        child: ConstrainedBox(
            constraints: BoxConstraints(
                maxWidth: _visible ? 1080 : 500,
                maxHeight: _visible
                    ? 860
                    : _offered != null
                        ? 380
                        : 250),
            child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Padding(
                      padding: const EdgeInsets.fromLTRB(14, 6, 6, 6),
                      child: Row(children: [
                        const Icon(Icons.lock_outline, size: 20),
                        const SizedBox(width: 8),
                        Expanded(
                            child: Text('${widget.name}  ·  $host',
                                maxLines: 2, overflow: TextOverflow.ellipsis)),
                        IconButton(
                            tooltip: t('取消', 'Cancel'),
                            key: const Key('reference-gate-cancel'),
                            onPressed: () => _finish(null),
                            icon: const Icon(Icons.close))
                      ])),
                  if (widget.target.isNotEmpty)
                    Padding(
                        padding: const EdgeInsets.symmetric(horizontal: 14),
                        child: Text(widget.target,
                            maxLines: 1, overflow: TextOverflow.ellipsis)),
                  if (_offered != null)
                    Expanded(
                        child: SingleChildScrollView(
                            padding: const EdgeInsets.all(16),
                            child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  SelectableText(_offered!['name'],
                                      style: Theme.of(context)
                                          .textTheme
                                          .titleMedium),
                                  const SizedBox(height: 8),
                                  if (_offered!['size'] >= 0)
                                    Text('${_offered!["size"]} B'),
                                  Text(t('确认你有权获取此文件。只接收临时预览，保存时再选择位置。',
                                      'Confirm permission to receive this file. Choose a location only when saving.')),
                                  const SizedBox(height: 12),
                                  Wrap(spacing: 8, children: [
                                    TextButton(
                                        onPressed: () async {
                                          await _send(
                                              'cancel', {'serial': _serial});
                                          if (!_closed) {
                                            _offered = null;
                                            _reveal();
                                          }
                                        },
                                        child:
                                            Text(t('返回官网', 'Back to website'))),
                                    FilledButton.icon(
                                        key: const Key('portal-preview'),
                                        onPressed: _receive,
                                        icon:
                                            const Icon(Icons.preview_outlined),
                                        label:
                                            Text(t('获取并预览', 'Fetch preview')))
                                  ])
                                ])))
                  else if (_visible) ...[
                    Padding(
                        padding: const EdgeInsets.fromLTRB(14, 6, 12, 6),
                        child: Wrap(
                            crossAxisAlignment: WrapCrossAlignment.center,
                            spacing: 8,
                            children: [
                              if (_portal) ...[
                                Text(_message.isNotEmpty
                                    ? _message
                                    : t('在官网选择有权导出的 CIF、CSV 或 RIS，确认后返回预览。',
                                        'Choose a permitted CIF, CSV or RIS export to preview.')),
                                IconButton(
                                    tooltip: t('后退', 'Back'),
                                    onPressed: () => _send('back'),
                                    icon: const Icon(Icons.arrow_back)),
                                IconButton(
                                    tooltip: t('刷新', 'Refresh'),
                                    onPressed: () => _send('reload'),
                                    icon: const Icon(Icons.refresh)),
                                if (widget.target.isNotEmpty)
                                  IconButton(
                                      tooltip: t('复制检索词', 'Copy search'),
                                      onPressed: () => Clipboard.setData(
                                          ClipboardData(text: widget.target)),
                                      icon: const Icon(Icons.content_copy))
                              ] else ...[
                                Text(t('请在官网验证或登录，收到对应资料后自动返回。',
                                    'Verify or sign in here. Results return automatically.')),
                                TextButton.icon(
                                    key: const Key('reference-gate-retry'),
                                    onPressed: () => _send('retry'),
                                    icon: const Icon(Icons.refresh),
                                    label: Text(t('重试原请求', 'Retry request')))
                              ]
                            ])),
                    Expanded(child: LayoutBuilder(builder: (context, box) {
                      _position();
                      return SizedBox.expand(key: _surface);
                    }))
                  ] else ...[
                    const SizedBox(height: 14),
                    const LinearProgressIndicator(),
                    Expanded(
                        child: Center(
                            child: Text(_message.isEmpty
                                ? t('正在核对官网访问权限…', 'Checking website access…')
                                : _message)))
                  ]
                ])));
  }
}
