import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../api.dart';
import '../theme.dart';
import 'crystal_measure.dart';
import 'crystal_viewer.dart';
import 'fit_dialog.dart';
import 'figure_panels.dart';
import 'microscopy.dart';
import 'mcp_child.dart';
import 'mol3d.dart';
import 'pls.dart';
import 'publication.dart';
import 'quantitation.dart';
import 'tool_drafts.dart';
import 'tool_session.dart';
import 'xrd_phases.dart';

const _channel = MethodChannel('crystal/workspace');

class ToolBridge extends Api {
  ToolBridge() : super('');
  final _pending = <int, Completer<dynamic>>{};
  int _seq = 0;
  bool get working => _pending.isNotEmpty;
  void send(Map m) => stdout.add(toolFrame(m));
  Future<void> finish(dynamic result) async {
    send({'type': 'finished', 'result': result});
    await stdout.flush();
    exit(0);
  }

  Future<dynamic> call(String method, String path,
      [Map<String, dynamic>? value]) {
    final id = ++_seq;
    final c = _pending[id] = Completer<dynamic>();
    send({
      'type': 'request',
      'method': method,
      'id': id,
      'path': path,
      'value': value
    });
    return c.future;
  }

  void accept(Map m) {
    final pending = _pending.remove(m['id']);
    if (pending == null) return;
    if (m['cancelled'] == true) {
      pending.completeError(const ExportCancelled());
    } else if (m['error'] != null) {
      pending.completeError(ApiError(m['error'], m['status']));
    } else {
      pending.complete(m['value']);
    }
  }

  @override
  Future<dynamic> getJson(String path) => call('get', path);
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> payload) =>
      call('post', path, payload);
  @override
  Future<Uint8List> getBytes(String path) async =>
      base64Decode(await call('bytes', path));
}

Future<void> runToolWindow() async {
  WidgetsFlutterBinding.ensureInitialized();
  final api = ToolBridge();
  final state = GlobalKey<_EditorHostState>();
  bool started = false;
  await for (final m in toolPackets(stdin)) {
    switch (m['type']) {
      case 'open':
        if (started || !toolNames.containsKey(m['tool'])) exit(2);
        started = true;
        final dark = m['data']['dark'] == true;
        final tok = dark ? Tok.dark : Tok.light;
        runApp(MaterialApp(
            locale: DesktopLocale.resolve(m['data']['english'] == true),
            supportedLocales: DesktopLocale.supported,
            localizationsDelegates: DesktopLocale.delegates,
            title: m['label'],
            debugShowCheckedModeBanner: false,
            theme: buildTheme(tok, dark ? Brightness.dark : Brightness.light),
            home: ToolHost(key: state, api: api, request: m, tok: tok)));
      case 'mcpClear':
      case 'mcp':
        unawaited(state.currentState?._mcp.receive(m));
      case 'reply':
        api.accept(m);
      case 'focus':
        unawaited(_channel.invokeMethod<void>('focus'));
      case 'freeze':
        unawaited(state.currentState?.freeze());
      case 'resume':
        state.currentState?.resume();
      case 'quit':
        exit(0);
    }
  }
  // Never keep a detached writer alive after the owner has gone.
  exit(1);
}

class ToolHost extends StatefulWidget {
  const ToolHost(
      {super.key, required this.api, required this.request, required this.tok});
  final ToolBridge api;
  final Map request;
  final Tok tok;
  @override
  State<ToolHost> createState() => _EditorHostState();
}

class _EditorHostState extends State<ToolHost> {
  ToolBridge get api => widget.api;
  String get project => widget.request['project'];
  String get tool => widget.request['tool'];
  Map<String, dynamic> get data => widget.request['data'];
  String get label => widget.request['label'];
  String tr(String zh, String en) => data['english'] == true ? en : zh;
  late final Map<String, dynamic> initial = widget.request['initial'];
  late Map<String, dynamic>? _snapshot = initial.isEmpty ? null : initial;
  Map<String, dynamic>? _lastCrystalView;
  late final model = StructGeometry.fromJson(data['geometry']);
  late final measure =
      CrystalMeasure((url) async => measureSnapshot(model, url));
  late final Widget editor = _editor();
  bool _busy = false, _closing = false, _frozen = false, _failed = false;
  bool _ready = false;
  late final _mcp = McpChildBridge.forWindow(
      () => mounted && _ready && !_closing && !_frozen, api.send);
  bool? _crystalRestored;
  int _revision = 0, _saved = 0;
  dynamic _completedResult;
  Timer? _timer;
  Future<void> _queue = Future.value();
  void _status() => api.send(
      {'type': 'state', 'busy': _busy || _closing, 'closing': _closing,
        'dirty': _snapshot != null});
  @override
  void initState() {
    super.initState();
    _channel.setMethodCallHandler((call) async {
      if (call.method != 'prepareClose') throw MissingPluginException();
      await _close();
      return false;
    });
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      _ready = true;
      api.send({'type': 'ready'});
      unawaited(_channel.invokeMethod<void>('title', label));
    });
  }

  void _message(String s) {
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(s)));
  }

  String get _windowHint {
    if (_completedResult != null) {
      return tr('结果已保存，清理草稿失败。请再次关闭以重试清理。',
          'Result saved. Close again to retry removing the draft.');
    }
    if (_failed) return tr('草稿写入失败，请重试', 'Could not save the draft. Retry.');
    if (_frozen) return tr('正在保存并退出…', 'Saving and closing…');
    if (initial.isNotEmpty) {
      if (tool != 'crystal') {
        return tr('已恢复本机草稿 · 请复核后归档', 'Draft restored · Review your changes');
      }
      if (_crystalRestored == null) {
        return tr('正在核对视图草稿…', 'Checking the draft view…');
      }
      if (_crystalRestored == true) {
        return tr('已恢复晶体视图 · 可继续测量或另存图片',
            'View restored · Continue measuring or save an image');
      }
      if (_revision == 0) {
        return tr('视图草稿无法恢复 · 编辑将替换草稿',
            'View not restored · Editing will replace the draft');
      }
    }
    return tr('独立编辑 · 原件只读', 'Separate window · Read-only source');
  }

  void _change(Map<String, dynamic>? next) {
    if (_frozen || _completedResult != null) return;
    _lastCrystalView = null;
    if (_crystalRestored == false && _revision == 0) setState(() {});
    _snapshot = next == null ? null : jsonDecode(jsonEncode(next));
    _revision++;
    _timer?.cancel();
    _timer = Timer(const Duration(milliseconds: 350), _flush);
    _status();
  }

  Future<void> _flush() {
    _timer?.cancel();
    return _queue = _queue.then((_) async {
      if (_saved == _revision) return;
      final version = _revision;
      try {
        await api.call('draft', '', _snapshot);
        _saved = version;
        if (_failed && mounted) setState(() => _failed = false);
      } catch (_) {
        if (mounted) setState(() => _failed = true);
      }
    });
  }

  bool get _blocked =>
      _busy || _closing || _frozen || Navigator.of(context).canPop();
  Future<void> freeze() async {
    if (!_blocked && _completedResult == null) {
      setState(() => _frozen = true);
      await _flush();
    }
    api.send({
      'type': 'frozen',
      'ok': _frozen && !_busy && !api.working && _revision == _saved
    });
  }

  void resume() {
    if (mounted) setState(() => _frozen = false);
  }

  Future<void> _close([dynamic result]) async {
    if (_blocked) {
      _message(tr('请先完成当前任务或返回上一级。', 'Finish the current task or go back first.'));
      return;
    }
    if (api.working && result == null) {
      _message(tr('正在处理请求，请完成后关闭。', 'Wait for the request to finish before closing.'));
      return;
    }
    setState(() => _closing = true);
    _status();
    try {
      if (result == null && _snapshot != null) {
        final save = await showDialog<bool>(
            context: context,
            barrierDismissible: false,
            builder: (c) => AlertDialog(
                    title: Text(tool == 'crystal'
                        ? tr('保留晶体视图草稿？', 'Keep the crystal view draft?')
                        : tr('保留未归档的更改？', 'Keep unarchived changes?')),
                    content: Text(label),
                    actions: [
                      TextButton(
                          onPressed: () => Navigator.pop(c),
                          child: Text(tr('继续编辑', 'Continue editing'))),
                      TextButton(
                          onPressed: () => Navigator.pop(c, false),
                          child: Text(tr('放弃更改', 'Discard changes'))),
                      FilledButton(
                          onPressed: () => Navigator.pop(c, true),
                          child: Text(tr('保留草稿', 'Keep draft')))
                    ]));
        if (save == null) return;
        if (!save) {
          _change(null);
        } else if (tool == 'crystal' && _revision > 0) {
          final next = ToolDraftScope.crystalViewForKeep(_snapshot, _lastCrystalView);
          if (next != null) _change(next);
        }
      }
      if (_completedResult == null && result != null) {
        if (tool == 'xrd') {
          result = await api.postJson('/api/desktop/project/analyze', {
            'project': project,
            'asset': data['asset']['id'],
            'operation': 'multiphase',
            'options': result,
            if (data['parent'] != null) 'parent': data['parent']['id']
          });
        }
        if (_snapshot != null) _change(null);
        _completedResult = result;
      }
      await _flush();
      if (_saved != _revision) {
        _message(tr('草稿写入失败，窗口已保留，请检查磁盘与草稿版本。',
            'Draft not saved. Check disk space and draft version. The window is still open.'));
        return;
      }
      await api.finish(_completedResult);
    } catch (e) {
      if (mounted) _message(tr('操作未完成，已保留输入。$e', 'Request failed. Input retained. $e'));
    } finally {
      if (mounted) setState(() => _closing = false);
      _status();
    }
  }

  Widget _editor() {
    final asset = data['asset'], parent = data['parent'];
    switch (tool) {
      case 'crystal':
        return CrystalViewer(
            english: data['english'] == true,
            tok: widget.tok,
            name: data['name'],
            model: model,
            sites: (data['geometry']['atoms'] as List)
                .cast<Map<String, dynamic>>(),
            measure: measure,
            onPick: (i) => measure.pick(i, model),
            onClear: measure.reset,
            onDraftRestored: (ok) {
              if (mounted) setState(() => _crystalRestored = ok);
            },
            initialView: (data['initialView'] as Map?)?.cast<String, dynamic>(),
            markImageExport: data['markImageExport'] != false,
            onReviewPanels: (choice) async =>
                await api.call('coordination', '', choice) as Map,
            exeDir: File(Platform.resolvedExecutable).parent.path);
      case 'fit':
        return FitDialog(
            api: api, project: project, asset: asset, parent: parent);
      case 'micro':
        return MicroscopyDialog(english:data['english']==true,
            api: api, project: project, record: parent, source: data['source']);
      case 'xrd':
        return PhasesDialog(english:data['english']==true,
            api: api, asset: asset, catalog: data['catalog'], previous: parent);
      case 'panels':
        return FigurePanels(
            api: api,studio:true,english:data['english']==true,
            project: project,
            initial: parent['id'],
            records: data['history'],
            assets: data['assets'],
            methods: (data['methods'] as Map).cast<String, String>());
      case 'publication':
        return PublicationDialog(
            api: api,studio:true,english:data['english']==true,
            project: project,
            record: parent,
            records: data['history'],
            methods: (data['methods'] as Map).cast<String, String>());
      case 'pls':
        return PlsDialog(
            api: api,
            project: project,
            asset: asset,
            assets: data['assets'],
            english: data['english'],
            parent: parent,
            locked: data['locked'],
            history: data['history']);
      case 'quant':
        return QuantitationDialog(
            api: api,
            project: project,
            asset: asset,
            assets: data['assets'],
            english: data['english'],
            parent: parent,
            locked: data['locked'],
            history: data['history'],
            recipe: data['recipe']);
      default:
        throw StateError('未知的编辑工具');
    }
  }

  @override
  Widget build(BuildContext context) {
    return CallbackShortcuts(
        bindings: {
          const SingleActivator(LogicalKeyboardKey.escape): () {
            if (!Navigator.of(context).canPop()) _close();
          },
          const SingleActivator(LogicalKeyboardKey.keyW, control: true): _close
        },
        child: Focus(
            autofocus: true,
            child: Scaffold(
                body: Column(children: [
              Material(
                  color: widget.tok.accentBg,
                  child: ListTile(
                      dense: true,
                      leading: const Icon(Icons.open_in_new),
                      title: Text(label,
                          maxLines: 1, overflow: TextOverflow.ellipsis),
                      subtitle: Text(_windowHint),
                      trailing: IconButton(
                          tooltip: tr('关闭窗口', 'Close window'),
                          icon: const Icon(Icons.close),
                          onPressed: _close))),
              Expanded(
                  child: AbsorbPointer(
                      absorbing:
                          _frozen || _closing || _completedResult != null,
                      child: Navigator(
                          pages: [
                            MaterialPage<dynamic>(
                                child: PopScope(
                                    canPop: false,
                                    onPopInvokedWithResult: (didPop, result) {
                                      if (!didPop) _close();
                                    },
                                    child: ToolDraftScope(
                                        initial: initial,
                                        onChanged: _change,
                                        onViewChanged: tool != 'crystal' ? null : (view) {
                                          if (!_frozen && !_closing && _revision > 0 &&
                                              _snapshot != null && _completedResult == null) {
                                            _lastCrystalView = view;
                                          }
                                        },
                                        onClose: _close,
                                        onBusy: (b) {
                                          _busy = b;
                                          _status();
                                        },
                                        child: editor)))
                          ],
                          // A cancelled close or a failed archive must leave the route mounted.
                          // ignore: deprecated_member_use
                          onPopPage: (route, result) {
                            unawaited(_close(result));
                            return false;
                          })))
            ]))));
  }

  @override
  void dispose() {
    _mcp.close();
    _timer?.cancel();
    _channel.setMethodCallHandler(null);
    if (tool == 'crystal') measure.dispose();
    super.dispose();
  }
}
