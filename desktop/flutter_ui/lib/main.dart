import 'dart:async';
import 'dart:ui' show AppExitResponse;
import 'dart:convert';
import 'dart:io';
import 'dart:math' show Random;

import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'api.dart';
import 'ui/crystal_window.dart';
import 'ui/crystal_window_view.dart';
import 'geom.dart';
import 'ui/tool_session.dart';
import 'ui/tool_windows.dart';
import 'ui/tool_window_view.dart';
import 'ui/research_navigation.dart';
import 'ui/view_math.dart';
import 'ui/hit_test.dart';
import 'ui/api_payloads.dart';
import 'ui/mol3d.dart';
import 'ui/periodic_table.dart';
import 'ui/molecule3d_view.dart';
import 'ui/workbench.dart';
import 'ui/desktop_shell.dart';
import 'ui/first_run.dart';
import 'ui/data_recovery.dart';
import 'ui/desktop_language.dart';
import 'ui/updates.dart';
import 'ui/projects.dart';
import 'ui/project_protection.dart';
import 'ui/learning_center.dart';
import 'ui/research_assistant.dart';
import 'ui/action_bar.dart';
import 'ui/crystal_viewer.dart';
import 'ui/crystal_measure.dart';
import 'ui/crystal_snapshot.dart';
import 'ui/mol_editor.dart';
import 'theme.dart';
import 'ui/theme_preference.dart';

/// 后端地址。
///
/// - 开发：--dart-define=API_BASE=http://127.0.0.1:8770（外起服务，热重载友好）
/// - 发布：--dart-define=API_BASE=__AUTO__（自己拉起同目录的 CrystalServer.exe）
const String kApiBase =
    String.fromEnvironment('API_BASE', defaultValue: '__AUTO__');
const String kAutoBase = '__AUTO__';

void main(List<String> args) {
  if (args.length==1 && args.first==toolArgument) {
    unawaited(runToolWindow());
    return;
  }
  if (args.isNotEmpty && args.first == panelArgument) {
    runCrystalWindow(args);
    return;
  }
  runApp(const CrystalApp());
}

class CrystalApp extends StatefulWidget {
  const CrystalApp({super.key});
  @override
  State<CrystalApp> createState() => _CrystalAppState();
}

class _CrystalAppState extends State<CrystalApp> {
  bool dark = false;

  @override
  Widget build(BuildContext context) {
    final tok = dark ? Tok.dark : Tok.light;
    return MaterialApp(
      title: '晶体数据处理工具',
      debugShowCheckedModeBanner: false,
      theme: buildTheme(tok, dark ? Brightness.dark : Brightness.light),
      home: HomePage(tok: tok, onSetTheme: (value) => setState(() => dark = value)),
    );
  }
}

/// 一次预览的结果：图片字节 + 绘图区几何（缩放/选区都靠它换算）。
class _PaletteDialog extends StatefulWidget {
  final Tok tok;
  final TextEditingController controller;
  final List<Map<String, Object>> items;
  final bool english;
  const _PaletteDialog(
      {required this.tok, required this.controller, required this.items,this.english=false});

  @override
  State<_PaletteDialog> createState() => _PaletteDialogState();
}

class _PaletteDialogState extends State<_PaletteDialog> {
  String q = '';

  @override
  Widget build(BuildContext context) {
    final tok = widget.tok;
    final list = widget.items
        .where((e) => q.isEmpty ||
            (e['t'] as String).toLowerCase().contains(q.toLowerCase()))
        .toList();
    return Dialog(
      backgroundColor: tok.panel,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
      child: SizedBox(
        width: 520,
        height: 420,
        child: Column(children: [
          Padding(
            padding: const EdgeInsets.all(10),
            child: TextField(
              controller: widget.controller,
              autofocus: true,
              style: TextStyle(fontSize: 12.5, color: tok.text),
              decoration: InputDecoration(
                isDense: true,
                hintText: widget.english?'Search commands (Ctrl+K)':'输入命令…（Ctrl+K）',
                hintStyle: TextStyle(fontSize: 12, color: tok.dim2),
                prefixIcon: Icon(Icons.search, size: 16, color: tok.dim2),
                border: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(6),
                  borderSide: BorderSide(color: tok.line),
                ),
              ),
              onChanged: (v) => setState(() => q = v),
              onSubmitted: (_) {
                if (list.isNotEmpty) Navigator.pop(context, list.first);
              },
            ),
          ),
          Expanded(
            child: ListView.builder(
              itemCount: list.length,
              itemBuilder: (c, i) {
                final e = list[i];
                return InkWell(
                  onTap: () => Navigator.pop(context, e),
                  child: Container(
                    padding:
                        const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                    child: Row(children: [
                      Icon(Icons.chevron_right, size: 14, color: tok.dim2),
                      const SizedBox(width: 6),
                      Expanded(child:Text(e['t'] as String,
                          style: TextStyle(fontSize: 12, color: tok.text))),
                    ]),
                  ),
                );
              },
            ),
          ),
          Padding(
            padding: const EdgeInsets.all(8),
            child: Text(list.isEmpty?(widget.english?'No matches · clear the search to retry':'无匹配项 · 清空后重试或搜索学习中心'):widget.english?'Enter to run · Esc to close':'回车执行第一条 ・ Esc 关闭',
                style: TextStyle(fontSize: 9.5, color: tok.dim2)),
          ),
        ]),
      ),
    );
  }
}

class Preview {
  Preview(this.png, this.geom);
  final Uint8List png;
  final PlotGeom geom;
}

class FileItem {
  FileItem(this.path, this.name, this.kind, this.dir);
  final String path;
  final String name;
  final String kind;
  final String dir;

  static FileItem fromJson(Map<String, dynamic> j) => FileItem(
        (j['path'] ?? '') as String,
        (j['name'] ?? '') as String,
        (j['kind'] ?? '') as String,
        (j['dir'] ?? '') as String,
      );
}

class HomePage extends StatefulWidget {
  const HomePage({super.key, required this.tok, required this.onSetTheme, this.service});
  final Api? service;
  final Tok tok;
  final ValueChanged<bool> onSetTheme;

  @override
  State<HomePage> createState() => _HomePageState();
}

/**
 * 检查器标题。**不要写成 const ['光谱','结构','图形'][tab]** ——
 * 页签从 3 个加到 5 个之后，切到「检索/分析」会 RangeError，
 * 整个页面变成灰块（release 下没有错误页，用户看到的就是全灰）。
 */
String inspectorTitle(int tab) {
  const names = ['光谱', '结构', '图形', '矿物检索', '分析工具'];
  if (tab < 0 || tab >= names.length) return '未知';
  return names[tab];
}

class _SearchCommands extends Intent { const _SearchCommands(); }
class _ImportFiles extends Intent { const _ImportFiles(); }

class _HomePageState extends State<HomePage> {
  late Api api;
  String apiBase = kApiBase;
  Process? _serverProc;
  String? _desktopToken;
  final _recovery = RecoverySession();
  static const _sessionChannel = MethodChannel('crystal/workspace');
  Future<bool>? _exitWork;
  int _stage=0;
  String? _sampleKind;
  Map<String,dynamic>? _projectOrigin, _spectrumOrigin, _geometryPayload;
  late final _windows=ToolWindows((s){if(mounted)_notify(s);});
  bool get _nativeTools=>Platform.isWindows && widget.service==null &&
      !Platform.resolvedExecutable.toLowerCase().endsWith('flutter_tester.exe');
  Directory get _preferencesRoot=>Directory(
      (Platform.environment['LOCALAPPDATA']??File(Platform.resolvedExecutable).parent.path)+'/CrystalDataToolkit');
  ToolWindows? get _editors=>_nativeTools?_windows:null;
  Future<bool> _prepareClose() => _exitWork ??= Future.microtask(_requestExit);
  Future<bool> _requestExit() async {
    bool approved=false;
    try {
      var dialogOpen=false;
      Navigator.of(context).popUntil((route){
        dialogOpen=route is DialogRoute;
        return true; // Inspect only. Never dismiss a modal on the user's behalf.
      });
      if(dialogOpen||_library.currentState?.working==true||batching||_batchStarting||
          _structBusy||fitting||_openingCrystal){
        _notify('请先完成正在进行的操作或返回工作台，然后再退出。');
        return false;
      }
      if(!await _windows.shutdown(context))return false;
      await _flushSession();
      approved=true;
      return true;
    }finally{
      if(!approved)_exitWork=null;
    }
  }



  Future<void> _flushSession() async {
    try {
      await _library.currentState?.flushLayout().timeout(const Duration(seconds: 4));
      _recovery.close();
    } catch (_) {
      // A timed-out layout write must leave recovery enabled on next start.
      _recovery.close(clean: false);
    }
  }
  late final AppLifecycleListener _exitListener;
  bool _booting = false;
  Map? _startupIssue;
  bool _english=false;
  bool _setupOpen=false;
  bool _research = true;
  GlobalKey<ProjectsState> _library = GlobalKey<ProjectsState>();

  void _importCurrent() {
    if (_research) {
      _library.currentState?.importToSample();
    } else if (tab == 1) {
      importCif();
    } else {
      addFiles();
    }
  }
  String _tr(String value)=>navigationLabel(value,_english);

  final _themePreference = ThemePreference();

  Future<void> _toggleTheme() async {
    if (!_apiReady || !mounted) return;
    final saved = await _themePreference.toggle(api, widget.onSetTheme);
    if (!saved && mounted) {
      _fail(_english ? 'Theme applied for this session. Could not save the preference.'
          : '主题已在本次会话生效，未能保存，请检查设置目录的写入权限。');
    }
  }

  Future<void> _setup({bool startup=false}) async {
    if(_setupOpen||!_apiReady||!mounted)return;
    _setupOpen=true;
    try{
      final result=await openSetup(context,api,startup:startup,
        applyEnglish:(english)=>setState(()=>_english=english));
      if(!mounted||result==null)return;
      final track=result['track'];
      if(track is String&&track.isNotEmpty)await _learning(track:track);
    }catch(e){
      if(mounted)_notify('启动向导 / Setup · $e');
    }finally{
      _setupOpen=false;
    }
  }
  bool _apiReady = false;
  bool _autoLaunch = false;
  String? _structurePath;
  String? get _workspacePath => tab == 1 ? _structurePath : active;
  final _archiveLabels = <String,String>{};
  final _archiveRequests = <String,int>{};
  int _archiveSequence = 0;

  Future<void> _checkArchive(String? path) async {
    if(path==null || !mounted)return;
    final request=++_archiveSequence;
    _archiveRequests[path]=request;
    _archiveLabels.removeWhere((key,_)=>key!=active && key!=_structurePath);
    _archiveLabels.remove(path);
    String label;
    try {
      final data=await api.postJson('/api/desktop/project/identity', {'path':path});
      final links=data['links'] as List;
      final origin=links.where((e)=>e['id']==data['origin']).firstOrNull;
      label=origin!=null ? '样品 · ${origin["sample"]}'
          : links.isEmpty ? '未归档'
          : links.length==1 ? '已归档 · ${links.first["sample"]}' : '已有 ${links.length} 条同内容记录';
    } catch (_) {
      label='归档状态未知';
    }
    if(!mounted || _archiveRequests[path]!=request)return;
    _archiveRequests.remove(path);
    if(path==active || path==_structurePath)setState(()=>_archiveLabels[path]=label);
  }

  Future<void> _archiveCurrent() async {
    final path=_workspacePath;
    if(path==null)return;
    try {
      final source=await api.postJson('/api/desktop/project/identity',{'path':path}) as Map<String,dynamic>;
      if(!mounted || path!=_workspacePath)return;
      await _projectDialog(source);
    }catch(e){
      if(mounted)_fail('无法归档工作区文件 · $e');
    }
  }

  String _fileFilter = '';
  bool _showFiles = true;
  bool _showInspector = true;
  final _scaffold = GlobalKey<ScaffoldState>();

  List<FileItem> files = <FileItem>[];
  String treeMode = 'folder';   // folder = 按文件夹，type = 按格式
  String? active;
  List<Map<String, dynamic>> peaks = <Map<String, dynamic>>[];
  int tab = 0; // 0 文件  1 结构  2 绘图
  String status = '就绪';
  int seq = 0;
  int _selectionId = 0, _previewId = 0, _peakId = 0;
  int _tableId = 0, _toolId = 0, _fitId = 0, _moleculeId = 0;
  int _compareId = 0, _altId = 0, _batchId = 0;
  String _xUnit = '单位未标明';
  String _axisLabel = '';
  String _tableError = '', _peakError = '';
  bool _readingTable = false;
  String? _tableOwner;
  PeakSettings _peakSettings = const PeakSettings();
  String get _expectedCurve => '&expected=' + Uri.encodeQueryComponent(active ?? '');
  String get _axisText => _axisLabel.isEmpty || _axisLabel.contains(_xUnit)
      ? (_axisLabel.isEmpty ? _xUnit : _axisLabel)
      : '$_axisLabel · $_xUnit';
  String _rangeLabel(List<double>? interval) => interval == null
      ? '全谱' : '${interval.first} – ${interval.last} $_xUnit';

  void _clearTool() {
    ++_toolId;
    _toolResult.clear();
    _toolNote = '';
    _toolPng = null;
    _toolSource = '';
    _toolInputs = const [];
    _rodQuery = '';
  }

  void _invalidateComparison() {
    ++_compareId;
    comparing = false;
    xrdCmp = null;
    cmpView = false;
    xrdView = false;
    if (tab == 1) {
      ++_altId;
      _alt = null;
      _altNote = '';
    }
  }

  void _leaveQuickView() {
    ++_moleculeId;
    ++_altId;
    ++_fitId;
    _moleculePng = null;
    _moleculeInfo = '';
    _alt = null;
    _altErr = '';
    _altNote = '';
    opView = false;
    fitView = false;
    fitting = false;
    _invalidateComparison();
    _clearTool();
  }

  void _clearCurveResults() {
    _leaveQuickView();
    ++_previewId;
    ++_peakId;
    ++_tableId;
    _tableOwner = null;
    _readingTable = false;
    tableHead = [];
    tableRows = [];
    _tableError = '';
    _peakError = '';
    _xUnit = '单位未标明';
    _axisLabel = '';
    _fitLo.clear();
    _fitHi.clear();
    _loCtrl.clear();
    _hiCtrl.clear();
    sel = view = null;
    dragStart = dragCur = null;
    geom = null;
    _prev = null;
    peaks = [];
    fit = null;
    fitPng = null;
    picked = null;
    _lastExport = _lastReport = null;
    final present = files.map((f) => f.path).toSet();
    pickedPaths.removeWhere((p) => !present.contains(p));
  }

  Future<Preview?>? _prev;
  String _prevErr = '';
  PlotGeom? geom;
  List<double>? view; // [xmin, xmax]，null = 全谱
  List<double>? sel; // 拖选区间
  Map<String, dynamic>? picked; // 选中的峰
  Map<String, dynamic>? fit; // 最近一次拟合结果
  Uint8List? fitPng; // 拟合叠图
  bool fitView = false;
  int fitN = 4;
  bool fitting = false;
  int chartType = 0; // 0 折线 1 峰棒 2 散点 3 峰强柱 4 箱线 5 瀑布 6 镜像
  Future<Uint8List?>? _alt; // 结构预览 / 图型 PNG
  String _altErr = '';
  bool xrdView = false; // 结构页签里看 XRD 模拟而不是三维模型
  bool cmpView = false; // 看实测/模拟比对图
  bool comparing = false;
  bool batching = false;
  int bDone = 0, bTotal = 0, bFailed = 0;
  String bCurrent = '';
  List<String> bLog = <String>[];
  Timer? _poll;
  Map<String, dynamic>? xrdCmp;
  String? cifName;
  bool opView = false;
  Set<String> pickedPaths = <String>{};
  final TextEditingController mineralQ = TextEditingController();
  double substK = 1.0;
  Uint8List? structPng;
  List<Map<String, dynamic>> structAtoms = <Map<String, dynamic>>[];
  int structW = 900, structH = 700;
  Uint8List? _toolPng;
  final TextEditingController _fitLo = TextEditingController();
  final TextEditingController _fitHi = TextEditingController();
  final TextEditingController _calCtrl = TextEditingController();
  final TextEditingController _tabCtrl = TextEditingController();
  final TextEditingController _loCtrl = TextEditingController();
  final TextEditingController _hiCtrl = TextEditingController();

  Widget _windowControls(TextEditingController lo, TextEditingController hi, String purpose) =>
      Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text('$purpose范围 · $_xUnit', style: TextStyle(fontSize: 10.5, color: tok.dim)),
        const SizedBox(height: 5),
        Row(children: [
          for (final entry in {'下限': lo, '上限': hi}.entries) ...[
            if (entry.value == hi) const SizedBox(width: 6),
            Expanded(child: TextField(
              key: ValueKey('$purpose${entry.key}'),
              controller: entry.value, style: const TextStyle(fontSize: 11),
              decoration: InputDecoration(isDense: true, border: const OutlineInputBorder(),
                  labelText: entry.key),
            )),
          ],
        ]),
      ]);
  Uint8List? _moleculePng;
  String _moleculeInfo = '';
  final TextEditingController _smiCtrl =
      TextEditingController(text: 'CC(=O)Oc1ccccc1C(=O)O');
  final ViewAngles _viewAngles = ViewAngles();
  Timer? _viewTimer;
  bool _structBusy = false;  // 结构重绘是否在飞
  bool _structQuick = false; // 本次是否低分辨率
  int _structSeq = 0;        // 丢弃过期回包
  StructGeometry? _geom3;      // 本地渲染用的几何
  Camera3 _cam3 = Camera3();     // 本地相机
  StructStyle _structStyle = StructStyle.ballStick;
  int? editSel;
  int _geometryRequest = 0, _atomRequest = 0;
  bool _openingCrystal = false;
  Future<void>? _geometryFlight;
  String? _geometryProblem;
  bool _showCrystalCell = true, _showCrystalAxes = true;
  bool _geometryPending = false, _geometryTried = false, _fallbackTried = false;

  void _invalidateStructure() {
    _invalidateComparison();
    _geometryRequest++;
    _atomRequest++;
    _geometryFlight = null;
    _geometryProblem = null;
    _structSeq++;
    _geometryPending = _geometryTried = _fallbackTried = false;
    _viewTimer?.cancel();
    _geometryPayload = null;
    _geom3 = null;
    structPng = null;
    structAtoms = [];
    _siteRows = [];
    _selectedSite = null;
    editSel = null;
    _measure.reset(notify: false);
  }
  List<Map<String,dynamic>> _siteRows = [];
  Map<String,dynamic>? _selectedSite;
  final TextEditingController _elCtrl = TextEditingController(text: 'Si');
  final TextEditingController _fxCtrl = TextEditingController(text: '0');
  final TextEditingController _fyCtrl = TextEditingController(text: '0');
  final TextEditingController _fzCtrl = TextEditingController(text: '0');
  int scA = 1, scB = 1, scC = 1;
  late final _measure = CrystalMeasure((url) => api.getJson(url))
    ..addListener(_measureChanged);
  List<int> get pickedAtomIdx => _measure.order;
  Map<String,dynamic>? get measureResult => _measure.result;

  void _measureChanged() {
    if (mounted) setState(() {});
  }

  void _clearMeasurement() {
    _atomRequest++;
    editSel = null;
    _selectedSite = null;
    _measure.reset();
  }
  bool serverDown = false;
  final FocusNode keyFocus = FocusNode();
  final TextEditingController cmdQ = TextEditingController();
  bool advOpen = false;
  bool advGrid = true;
  bool advTitle = true;
  bool advYTicks = true;
  String advPalette = 'okabe';
  String advPreset = '双栏';
  final List<ElementInfo> elemPicked = <ElementInfo>[];
  bool advTickIn = false;
  bool advMinor = false;
  bool advFrame = false;
  final TextEditingController advPthr = TextEditingController();
  final TextEditingController advPdist = TextEditingController();
  final TextEditingController advYmin = TextEditingController();
  final TextEditingController advYmax = TextEditingController();
  final TextEditingController advTtl = TextEditingController();
  String _altNote = '';
  String bottomTab = '峰表';
  List<List<String>> tableRows = <List<String>>[];
  List<String> tableHead = <String>[];

  Future<void> loadTable() async {
    final source = active;
    if (source == null) return;
    final request = ++_tableId;
    setState(() {
      tableHead = [];
      tableRows = [];
      _readingTable = true;
      _tableOwner = null;
      _tableError = '';
    });
    try {
      final reply = await api.getJson(ToolCall('/api/table', {
        'path': source, 'expected': source, 'rows': '500',
      }).url) as Map;
      if (!mounted || request != _tableId || source != active) return;
      final columns = (reply['header'] as List).map((v) => v?.toString() ?? '').toList();
      final rows = (reply['rows'] as List)
          .map((r) => (r as List).map((v) => v?.toString() ?? '').toList())
          .toList();
      setState(() {
        _tableOwner = source;
        tableHead = columns;
        tableRows = rows;
        _readingTable = false;
      });
    } catch (e) {
      if (!mounted || request != _tableId || source != active) return;
      setState(() {
        _readingTable = false;
        _tableError = status = '读取 ${leafName(source)} 失败 · $e';
      });
    }
  }
  String? _lastExport;
  String? _lastReport;
  bool fitBand = true;
  bool fitShare = false;
  Offset? dragStart;
  Offset? dragCur;
  bool panMode = false;

  Tok get tok => widget.tok;

  @override
  void initState() {
    super.initState();

    _sessionChannel.setMethodCallHandler((call) async {
      if (call.method != 'prepareClose') throw MissingPluginException();
      return _prepareClose();
    });
    _exitListener=AppLifecycleListener(onExitRequested:()async{
      return await _prepareClose()?AppExitResponse.exit:AppExitResponse.cancel;
    });
    _boot();
  }

  void _log(String message) {
    try {
      final dir = File(Platform.resolvedExecutable).parent.path;
      File('$dir/_server_spawn.log').writeAsStringSync(
        '${DateTime.now()} $message\n', mode: FileMode.append,
      );
    } catch (_) {}
  }

  Future<void> _prepareApi() async {
    _autoLaunch = kApiBase == kAutoBase;
    if (!_autoLaunch) {
      apiBase = kApiBase;
      return;
    }
    _serverProc?.kill();
    final dir = File(Platform.resolvedExecutable).parent.path;
    final exe = File('$dir/CrystalServer/CrystalServer.exe');
    if (!exe.existsSync()) throw StateError('发布目录缺少 CrystalServer.exe，请保留发布包的目录结构。');
    final random = Random.secure();
    _desktopToken = base64Url.encode(List<int>.generate(32, (_) => random.nextInt(256)));
    final process = await Process.start(
      exe.path, ['--port', '0', '--watch-parent'],
      workingDirectory: exe.parent.path,
      environment: {'CRYSTAL_DESKTOP_TOKEN': _desktopToken!},
    );
    _serverProc = process;
    final portReady = Completer<int>();
    process.stdout.transform(utf8.decoder).transform(const LineSplitter()).listen((line) {
      final match = RegExp(r'^PORT ([0-9]+)$').firstMatch(line);
      if (match == null) {
        _log(line);
      } else if (!portReady.isCompleted) {
        portReady.complete(int.parse(match.group(1)!));
      }
    });
    process.stderr.transform(const Utf8Decoder(allowMalformed: true)).transform(const LineSplitter()).listen(_log);
    unawaited(process.exitCode.then((code) {
      if (!portReady.isCompleted) portReady.completeError(StateError('分析引擎提前退出（$code）。'));
      _log('分析引擎退出（$code）');
    }));
    final port = await portReady.future.timeout(const Duration(seconds: 25));
    apiBase = 'http://127.0.0.1:$port';
  }

  String? _newVersion;
  String? _installedVersion;

  Future<void> _checkAtStartup() async {
    try {
      final info=await updateRequest(api,'startup');
      if (!mounted || info['available']!=true) return;
      setState(()=>_newVersion=info['release']['tag']);
      ScaffoldMessenger.maybeOf(context)?.showSnackBar(SnackBar(
        content: Text('发现新版本 $_newVersion'),
        action: SnackBarAction(label:'查看下载',onPressed:_showUpdates)));
    } catch (_) {
      // Network and update failures must never block an offline session.
    }
  }

  Future<void> _showUpdates() async {
    if(!_apiReady || !mounted) return;
    await showDialog<void>(context:context,builder:(_)=>UpdateDialog(api:api,
      onVersion:(tag){if(mounted)setState(()=>_newVersion=tag);}));
  }

  Future<void> _boot() async {
    if (_booting) return;
    _booting = true;
    late final Map<String, dynamic> st;
    if (mounted) setState(() => serverDown = false);
    try {
      if (widget.service == null) await _prepareApi();
      if (!mounted) {
        _serverProc?.kill();
        return;
      }
      if (_apiReady) api.close();
      api = widget.service ?? Api(apiBase, token: _desktopToken);
      st = await api.getJson('/api/state').timeout(const Duration(seconds: 12)) as Map<String, dynamic>;
      if (!mounted) return;
      if (st['data_issue'] != null) {
        _restoreTheme(st);
        setState(() => _startupIssue = st['data_issue'] as Map);
        return;
      }
    } catch (e) {
      _serverProc?.kill();
      _log('启动失败：$e');
      if (mounted) setState(() { serverDown = true; _apiReady = false; status = e.toString(); });
      return;
    } finally {
      _booting = false;
    }
    await _startWorkspace(st);
  }

  void _restoreTheme(Map state) {
    final dark = _themePreference.restore(state['theme']);
    if (dark != (widget.tok == Tok.dark)) widget.onSetTheme(dark);
  }

  Future<void> _startWorkspace(Map<String, dynamic> state) async {
    if (!mounted || _apiReady) return;
    _restoreTheme(state);
    setState(() {
      _startupIssue = null;
      _installedVersion = state['version'] as String?;
      _apiReady = true;
    });
    await loadState(snapshot: state);
    if (!mounted) return;
    await _setup(startup:true);
    if(!mounted)return;
    await _beginProtection();
    if(!mounted)return;
    unawaited(_checkAtStartup());
    // 测试钩子：设了 CRYSTAL_TEST_DIR 就在启动后直接导入该目录（自动化验收用）
    final probe = Platform.environment['CRYSTAL_TEST_DIR'];
    if (probe != null && probe.isNotEmpty) {
      await _addAndRefresh([probe], remember: false);
    }
    final testMol = Platform.environment['CRYSTAL_TEST_MOL3D'];
    if (testMol != null && testMol.isNotEmpty && mounted) {
      setState(() {
        _research = false;
        tab = 2;
        _smiCtrl.text = testMol;
      });
      await Future.delayed(const Duration(milliseconds: 900));
      if (mounted) await _openMolecule3d();
    }
    final testTree = Platform.environment['CRYSTAL_TEST_TREE'];
    if (testTree != null && testTree.isNotEmpty && mounted) {
      setState(() => treeMode = testTree);
    }
    // 测试钩子：指定初始标签页（可用性审查时逐页截图用）
    final testTab = Platform.environment['CRYSTAL_TEST_TAB'];
    if (testTab != null && testTab.isNotEmpty) {
      final i = int.tryParse(testTab);
      if (i != null && mounted) {
        setState(() { _research = false; tab = i.clamp(0, 4); });
        await Future.delayed(const Duration(milliseconds: 400));
        _refreshPreview(
            w: _lastCanvasSize?.width ?? 1200,
            h: _lastCanvasSize?.height ?? 700);
      }
    }
    final testOp = Platform.environment['CRYSTAL_TEST_OP'];
    if (testOp != null && testOp.isNotEmpty) {
      await runOp(testOp);
    }
    final testTool = Platform.environment['CRYSTAL_TEST_TOOL'];
    if (testTool != null && testTool.isNotEmpty) {
      await runTool(testTool);
    }
    final testCal = Platform.environment['CRYSTAL_TEST_CAL'];
    if (testCal != null && testCal.isNotEmpty) {
      _calCtrl.text = testCal;
      await runTool('quant');
    }
    final testStyle = Platform.environment['CRYSTAL_TEST_STYLE'];
    if (testStyle != null && testStyle.isNotEmpty) {
      setState(() {
        tab = 1;
        _structStyle = StructStyle.values.firstWhere(
          (e) => e.name == testStyle,
          orElse: () => StructStyle.polyhedra,
        );
      });
      await Future.delayed(const Duration(milliseconds: 600));
      await _loadGeometry3();
    }
    if (Platform.environment['CRYSTAL_TEST_HEALTH'] == '1') {
      await Future.delayed(const Duration(milliseconds: 900));
      if (mounted) await showHealth();
    }
    if (Platform.environment['CRYSTAL_TEST_PALETTE'] == '1') {
      await Future.delayed(const Duration(milliseconds: 800));
      if (mounted) await openPalette();
    }
  }

  @override
  void dispose() {
    ++_batchId;
    _stopPoll();
    _viewTimer?.cancel();
    _measure.dispose();
    if (_apiReady || _startupIssue != null) api.close();
    _serverProc?.kill();
    _sessionChannel.setMethodCallHandler(null);
    _exitListener.dispose();
    _recovery.close();
    keyFocus.dispose();
    super.dispose();
  }

  Future<void> loadState({Map<String, dynamic>? snapshot}) async {
    final selection = ++_selectionId;
    try {
      final j = snapshot ?? await api.getJson('/api/state') as Map<String, dynamic>;
      if(!mounted || selection!=_selectionId)return;
      if (j['data_issue'] != null) {
        throw ApiError(_english
            ? 'Data folder unavailable. Open Tools and settings → Data directory to reconnect.'
            : '数据目录不可用，请在“工具与设置 → 数据目录”中重新连接。');
      }
      final list = (j['files'] as List? ?? <dynamic>[])
          .map((e) => FileItem.fromJson(e as Map<String, dynamic>))
          .toList();
      setState(() {
        files = list;
        _clearCurveResults();
        final source = j['active'] as String?;
        active = isStructurePath(source) ? null : source;
        unawaited(_checkArchive(active));
        view = null;
        sel = null;
        picked = null;
        _prev = null;
        seq++;
      });
      await _loadCurve();
      if (!mounted || selection != _selectionId) return;
      try {
        final c = await api.getJson('/api/cif') as Map<String, dynamic>;
        if(!mounted || selection!=_selectionId)return;
        if (_structurePath != c['path']) _invalidateStructure();
        _structurePath=c['path'] as String?;
        cifName = c['name'] as String?;
        if (_structurePath!=active) unawaited(_checkArchive(_structurePath));
      } catch (_) {}
      if (!mounted || selection != _selectionId) return;
      setState(() => status = files.isEmpty ? '还没有载入文件' : '已载入 ${files.length} 个文件');
    } catch (e) {
      if (mounted && selection == _selectionId) _fail('连接失败：$e', retry: loadState);
    }
  }

  Future<void> selectFile(FileItem f,{Map<String,dynamic>? origin}) async {
    final request = ++_selectionId;
    // 沿用当前实测谱，CIF 只切换结构对象。
    if (isStructurePath(f.path)) {
      try {
        final r = await api.postJson('/api/cif', {'path': f.path})
            as Map<String, dynamic>;
        if (!mounted || request != _selectionId) return;
        setState(() {
          _leaveQuickView();
          _projectOrigin=origin;
          _structurePath=f.path;
          unawaited(_checkArchive(f.path));
          cifName = (r['name'] as String?) ?? f.name;
          xrdView = false;
          cmpView = false;
          tab = 1;
          _alt = null;
          seq++;
          status = '已载入 CIF：' + (cifName ?? '');
          _invalidateStructure();
        });
        await _loadGeometry3();
        if (!mounted || request != _selectionId || tab != 1) return;
        if(origin==null)unawaited(_openCurrentCrystal());
        _refreshAlt(_lastCanvasSize?.width ?? 1200,
            _lastCanvasSize?.height ?? 700);
      } catch (e) {
        if (mounted && request == _selectionId) _fail('CIF 打不开：$e', retry: importCif);
      }
      return;
    }
    try {
      final reply = await api.postJson('/api/active', {'path': f.path});
      if (!mounted || request != _selectionId) return;
      if (reply['active'] != f.path) throw const FormatException('文件已移除，请刷新列表。');
      setState(() {
        _clearCurveResults();
        _spectrumOrigin=origin;
        active = f.path;
        unawaited(_checkArchive(f.path));
        tab = 0;
        view = null;
        sel = null;
        picked = null;
        _prev = null;
        opView = false;
        seq++;
      });
      await _loadCurve();
    } catch (e) {
      if (!mounted || request != _selectionId) return;
      final msg = e.toString();
      setState(() => status = msg.contains('数值数据') || msg.contains('HTTP 400')
          ? '这个文件不是光谱数据（' + f.name + '）'
          : '切换失败：' + msg);
    }
  }

  Future<void> _loadCurve() async {
    if (active == null) return;
    _refreshPreview(w: _lastCanvasSize?.width ?? 1200, h: _lastCanvasSize?.height ?? 700);
    if (bottomTab == '数据表') unawaited(loadTable());
    await loadPeaks();
  }

  Future<void> loadPeaks() async {
    final source = active;
    if (source == null) return;
    final request = ++_peakId;
    final query = _peakSettings.analysis(source, sel);
    try {
      final j = await api.getJson(ToolCall('/api/peaks', query).url) as Map<String, dynamic>;
      if (!mounted || request != _peakId || active != source) return;
      setState(() {
        _xUnit = axisUnit(j);
        _axisLabel = j['xlabel']?.toString().trim() ?? '';
        _peakError = '';
        peaks = (j['peaks'] as List).cast<Map<String, dynamic>>();
      });
    } catch (e) {
      if (!mounted || request != _peakId || active != source) return;
      setState(() {
        peaks = [];
        _peakError = '找峰失败 · $e';
      });
    }
  }

  static Color _hexColor(String s) {
    final v = s.replaceFirst('#', '');
    final n = int.tryParse(v, radix: 16) ?? 0x999999;
    return Color(0xFF000000 | n);
  }

  static Color _onColor(String s) {
    final c = _hexColor(s);
    final l = 0.299 * c.r + 0.587 * c.g + 0.114 * c.b;
    return l > 0.62 ? const Color(0xFF111827) : Colors.white;
  }

  /// 放大版元素表：窗口里点一个元素直接返回（比横向滚动的小表好用）。
  Future<ElementInfo?> _pickElementBig() {
    return showDialog<ElementInfo>(
      context: context,
      builder: (c) => Dialog(
        child: SizedBox(
          width: 640,
          height: 460,
          child: Column(children: [
            Container(
              height: 34,
              padding: const EdgeInsets.symmetric(horizontal: 10),
              alignment: Alignment.centerLeft,
              child: Row(children: const [
                Text('元素周期表',
                    style:
                        TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600)),
                SizedBox(width: 8),
                Text('色块＝该元素出图配色',
                    style: TextStyle(fontSize: 10.5, color: Color(0xFF7B8794))),
              ]),
            ),
            const Divider(height: 1),
            Expanded(
              child: SingleChildScrollView(
                padding: const EdgeInsets.all(10),
                child: PeriodicTableGrid(
                  cellWidth: 29,
                  selected: elemPicked.map((e) => e.symbol).toSet(),
                  onPick: (e) => Navigator.pop(c, e),
                ),
              ),
            ),
            Align(
              alignment: Alignment.centerRight,
              child: Padding(
                padding: const EdgeInsets.all(8),
                child: TextButton(
                    onPressed: () => Navigator.pop(c), child: const Text('关闭')),
              ),
            ),
          ]),
        ),
      ),
    );
  }

  /// 选了元素就用元素色（"#aabbcc,#ddeeff"），否则用下拉里的色板名。
  String _paletteArg() {
    if (elemPicked.isEmpty) return advPalette;
    return elemPicked.map((e) => e.color).join(',');
  }

  void _toggleElem(ElementInfo e) {
    setState(() {
      final i = elemPicked.indexWhere((x) => x.symbol == e.symbol);
      if (i >= 0) {
        elemPicked.removeAt(i);
      } else {
        if (elemPicked.length >= 8) elemPicked.removeAt(0);
        elemPicked.add(e);
      }
    });
    _refreshPreview(
        w: _lastCanvasSize?.width ?? 1200, h: _lastCanvasSize?.height ?? 700);
  }

  Map<String,String> _appliedLabels = const {};
  Map<String,String> _plotOptions() => {
    ...rangeQuery(view, axis: true),
    ..._peakSettings.query,
    ..._appliedLabels,
    'grid': advGrid ? '1' : '0',
    'title': advTitle ? '1' : '0',
    'yticks': advYTicks ? '1' : '0',
    'palette': _paletteArg(),
    'preset': advPreset,
    'tickin': advTickIn ? '1' : '0',
    'minor': advMinor ? '1' : '0',
    'frame': advFrame ? '1' : '0',
  };

  String _viewQuery() => '&${Uri(queryParameters: _plotOptions()).query}';

  void _applyAdvanced() {
    try {
      final settings = PeakSettings.read(advPthr.text, advPdist.text);
      final lower = advYmin.text.trim(), upper = advYmax.text.trim();
      final lo = double.tryParse(lower), hi = double.tryParse(upper);
      if ((lower.isNotEmpty && (lo == null || !lo.isFinite)) ||
          (upper.isNotEmpty && (hi == null || !hi.isFinite)) ||
          (lo != null && hi != null && lo >= hi)) {
        throw const FormatException('Y 轴范围无效，请检查上下限。');
      }
      setState(() {
        _peakSettings = settings;
        _appliedLabels = {
          if (lo != null) 'ymin': '$lo',
          if (hi != null) 'ymax': '$hi',
          if (advTtl.text.trim().isNotEmpty) 'ttl': advTtl.text.trim(),
        };
        picked = null;
        peaks = [];
        _leaveQuickView();
        seq++;
        status = '已应用 · 峰阈值 ${settings.threshold}% · 最小间距 ${settings.distance} $_xUnit';
      });
      if (active == null) return;
      final box = _lastCanvasSize ?? const Size(1200, 700);
      _refreshPreview(w: box.width, h: box.height);
      if (tab == 2) _refreshAlt(box.width, box.height);
      unawaited(loadPeaks());
    } on FormatException catch (e) {
      _fail(e.message);
    }
  }

  static const List<String> chartNames = [
    '折线', '峰棒', '散点', '峰强柱', '分段箱线', '瀑布', '镜像',
    '极坐标', '衍射图', '强度热图', '三元图',
  ];
  static const List<String> chartKeys = [
    'line', 'stem', 'scatter', 'bar', 'box', 'waterfall', 'mirror',
    'polar', 'diffraction', 'heatmap', 'ternary',
  ];

  Future<Uint8List?> _safeBytes(String path) async {
    final request = ++_altId;
    try {
      final bytes = await api.getBytes(path);
      if (!mounted || request != _altId) return null;
      return bytes;
    } catch (e) {
      if (mounted && request == _altId) _altErr = e.toString();
      return null;
    }
  }

  Future<void> _withCsv(String name, TextEditingController field) async {
    if (active == null) {
      _fail('请先在文件列表中选一条光谱。');
      return;
    }
    final selection = _selectionId;
    try {
      final j = await api.getJson('/api/pick?kind=csv');
      if (!mounted || selection != _selectionId) return;
      final paths = (j['paths'] as List? ?? const []).cast<String>();
      if (paths.isEmpty) {
        _notify('已取消选择。');
        return;
      }
      if (paths.length != 1 || !paths.single.toLowerCase().endsWith('.csv')) {
        _fail('请只选一份 CSV。');
        return;
      }
      field.text = paths.single;
      await runTool(name);
    } catch (e) {
      if (mounted && selection == _selectionId) _fail('读取 CSV 失败 · $e');
    }
  }

  Future<void> runQuant() => _withCsv('quant', _calCtrl);
  Future<void> runPeakSearch() => _withCsv('peak_search', _tabCtrl);
  Future<void> runSubtractK(double k) => _runAnalysis('subtract_k', k: k);
  Future<void> runReplace() => _runAnalysis('replace', useSelection: true);
  Future<void> _researchAssistant() async {
    await showDialog<void>(context:context,builder:(_)=>ResearchAssistant(api:api));
  }

  Future<void> showManual() => _learning(manual:true);

  Future<void> _learning({bool manual=false,String? track}) async {
    await showDialog<void>(context:context,builder:(_)=>LearningCenter(
      api:api,manual:manual,track:track,legacy:_legacyManual,
      launch:(practice)=>_projectDialog(null,practice:practice)));
  }

  Future<void> _legacyManual() async {
    try {
      setState(() => status = '取说明书…');
      final j = await api.getJson('/api/manual') as Map<String, dynamic>;
      final text = (j['text'] as String?) ?? '';
      if (!mounted) return;
      await showDialog<void>(
        context: context,
        builder: (c) => AlertDialog(
          title: Text('使用说明书', style: TextStyle(fontSize: 13, color: tok.text)),
          content: SizedBox(
            width: 720,
            height: 520,
            child: SingleChildScrollView(
              child: SelectableText(text,
                  style: TextStyle(fontSize: 11, color: tok.text, height: 1.5)),
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c), child: const Text('关闭')),
          ],
        ),
      );
      setState(() => status = '说明书 ' + text.length.toString() + ' 字');
    } catch (e) {
      setState(() => status = '说明书取不到：' + e.toString());
    }
  }

  Future<void> searchMineral() async {
    _mineralCtrl.text = mineralQ.text.trim();
    await _runMineralSearch();
  }

  int _beginTool(String source, List<String> inputs, {int area = 4}) {
    if (tab != area || _research) _switchTab(area);
    setState(() {
      _clearTool();
      _toolSource = source;
      _toolInputs = List.unmodifiable(inputs);
      _toolNote = '处理中…';
      status = '$source · $_toolNote';
    });
    return _toolId;
  }

  void _toolFailure(int request, String message) {
    if (!mounted || request != _toolId) return;
    setState(() {
      _toolNote = message;
      status = message;
    });
  }

  Uint8List? _resultImage(Map<String, dynamic> result) {
    final encoded = result.remove('png_b64') ?? result.remove('png');
    result.remove('png');
    if (encoded is! String || encoded.isEmpty) return null;
    return base64Decode(encoded);
  }

  Future<void> _analysisAction(AnalysisAction action) async {
    final call = action.call();
    if (call.path == '/api/fit') {
      await runFit(requireRange: action.label == '对选区拟合');
    } else if (call.path == '/api/report') {
      await makeReport();
    } else {
      await _runAnalysis(call.query['name'] ?? 'peaks');
    }
  }

  Future<void> runTool(String name) => _runAnalysis(name);
  Future<void> runOp(String op) => _runAnalysis(op, operation: true);

  Future<void> _runAnalysis(String name, {bool operation = false,
      bool useSelection = false, double? k}) async {
    const labels = {
      'cluster': '聚类分析', 'map': '二维成像热图', 'overlay': '多谱叠加',
      'grid': '拼版 A/B/C', 'identify': '定性鉴定', 'pair': '配对比较',
      'identify_batch': '批量鉴定', 'pair_batch': '批量配对',
      'quant': '标定曲线预览', 'peak_search': '峰位检索', 'peaks': '峰位表',
      'average': '平均光谱', 'subtract': 'A−B', 'similarity': '相似度矩阵',
      'concat': '拼接', 'replace': '用 B 替换 A 的选区', 'subtract_k': 'A−k·B',
    };
    const single = {'identify', 'pair', 'quant', 'peak_search', 'peaks'};
    const pairs = {'replace', 'subtract_k', 'subtract'};
    final source = active;
    final multi = !single.contains(name);
    final selected = pickedPaths.toList();
    final inputs = <String>[];
    final query = <String, String>{
      if (name != 'peaks') (operation ? 'op' : 'name'): name,
      ..._peakSettings.query,
    };
    var window = sel;
    try {
      if (multi) {
        query['paths'] = selectedCurves(selected, maximum: pairs.contains(name) ? 2 : null);
        inputs.addAll(selected);
      } else {
        if (source == null) throw const FormatException('请先在文件列表中选一条光谱。');
        inputs.add(source);
        query['expected'] = source;
      }
      if (name == 'quant' || name == 'peak_search') {
        final calibration = name == 'quant';
        final field = calibration ? _calCtrl : _tabCtrl;
        final csv = field.text.trim();
        if (csv.isEmpty) {
          await _withCsv(name, field);
          return;
        }
        if (!csv.toLowerCase().endsWith('.csv')) {
          throw const FormatException('请在参数栏选择 CSV 文件。');
        }
        inputs.add(csv);
        query[calibration ? 'cal' : 'table'] = csv;
        if (calibration) window = null;
      }
      if (name == 'subtract_k') query['k'] = (k ?? substK).toString();
      if (name == 'replace') {
        if (!useSelection) window = manualWindow(_loCtrl.text, _hiCtrl.text) ?? window;
        if (window == null) throw const FormatException('请先拖选要替换的谱段，或填写两个替换端点。');
      }
      query.addAll(rangeQuery(window, axis: multi && name != 'replace'));
    } on FormatException catch (e) {
      _fail(e.message);
      return;
    }
    final endpoint = operation ? '/api/ops' : name == 'peaks' ? '/api/peaks' : '/api/tool';
    final label = name == 'subtract_k' ? 'A − ${query['k']}·B' : labels[name] ?? name;
    final selection = name == 'quant' ? '仅标定数据' :
        (multi && window == null ? '勾选的 ${inputs.length} 条光谱' : _rangeLabel(window));
    final request = _beginTool('$label · $selection', inputs);
    try {
      final raw = await api.getJson(ToolCall(endpoint, query).url);
      if (!mounted || request != _toolId) return;
      final result = Map<String,dynamic>.from(raw as Map);
      final image = _resultImage(result);
      final rows = result['rows'];
      var note = '已完成';
      if (name == 'quant') {
        result.remove('predict');
        final warning = result['warning'] ?? '未核对响应来源、单位和标定条件。';
        note = '浓度列 ${result['concentration_column'] ?? '未标明'} · 响应列 ${result['response_column'] ?? '未标明'}'
            ' · R² = ${measurementText(result['r2'], digits: 5)} · $warning'
            ' 正式定量请前往科研工作台，核对响应和质控。';
      } else if (name == 'map') {
        note = '${result['rows'] ?? '—'} × ${result['cols'] ?? '—'} · ${result['count'] ?? '—'} 个点位'
            ' · 缺峰 ${result['missing'] ?? '—'}';
      } else if (name == 'peaks') {
        note = '${(result['peaks'] as List?)?.length ?? 0} 个峰 · ${axisUnit(result)}';
      } else if (result['verdict'] != null) {
        note = result['verdict'].toString();
      } else if (rows is List) {
        note = rows.isEmpty ? '没有匹配结果' : '${rows.length} 条结果';
      } else if (result['worst'] is Map) {
        final worst = result['worst'] as Map;
        note = '最低相关系数 r = ${measurementText(worst['r'])} · ${worst['a']} / ${worst['b']}';
      } else if (result['points'] != null) {
        note = '${result['points']} 点';
      } else if (result['count'] != null) {
        note = '${result['count']} 条光谱';
      }
      setState(() {
        _toolPng = image;
        _toolResult.addAll(result);
        _toolNote = note;
        status = '$label · $note';
      });
    } catch (e) {
      _toolFailure(request, exportFailure(e, '$label 失败 · '));
    }
  }
  Map<String, String> get _comparisonSources => {
    'expected': active!, 'expected_cif': _structurePath!,
  };

  Future<void> runXrdCompare() async {
    final source = active, cif = _structurePath;
    if (source == null || cif == null) {
      _fail('请先选择实测衍射谱，再载入要比较的 CIF。');
      return;
    }
    if (comparing) return;
    if (_xUnit != '°' && _xUnit != '单位未标明') {
      _fail('实测谱横轴为 $_xUnit，XRD 比对需要 2θ（°）。');
      return;
    }
    if (_xUnit != '°') {
      final confirmed = await showDialog<bool>(context: context, builder: (c) => AlertDialog(
        title: const Text('请核对实测谱的横轴'),
        content: Text('${leafName(source)} 未标明轴单位。请确认横轴是 2θ，单位为度。'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c), child: const Text('取消')),
          FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('确认是 2θ（°）')),
        ],
      ));
      if (!mounted || confirmed != true || source != active || cif != _structurePath) return;
    }
    if (tab != 1 || _research) _switchTab(1);
    final request = ++_compareId;
    setState(() {
      comparing = true;
      cmpView = false;
      xrdCmp = null;
      status = '正在比对 ${leafName(source)} 和 ${leafName(cif)}…';
    });
    try {
      final url = ToolCall('/api/xrd/compare', _comparisonSources).url;
      final j = await api.getJson(url) as Map<String, dynamic>;
      if (!mounted || request != _compareId || active != source || _structurePath != cif) return;
      setState(() {
        xrdCmp = j;
        cmpView = true;
        xrdView = false;
        _alt = null;
        seq++;
        status = '比对完成 · r = ${measurementText(j['r'])} · 命中 ${j['hit'] ?? '—'}'
            '/${j['total'] ?? '—'} · ${j['verdict'] ?? ''}';
      });
      _refreshAlt(_lastCanvasSize?.width ?? 1200, _lastCanvasSize?.height ?? 700);
    } catch (e) {
      if (mounted && request == _compareId) _fail('比对失败 · $e');
    } finally {
      if (mounted && request == _compareId) setState(() => comparing = false);
    }
  }

  List<String> get _visibleCurves => files.where((f) => isCurvePath(f.path) &&
      f.name.toLowerCase().contains(_fileFilter.trim().toLowerCase())).map((f) => f.path).toList();

  void _changeSelection(Iterable<String> changes) {
    final updated = changes.toSet();
    setState(() {
      pickedPaths = updated;
      _clearTool();
      if (tab == 2 && {'waterfall', 'mirror'}.contains(chartKeys[chartType])) {
        ++_altId;
        _alt = null;
        _altErr = '';
        seq++;
      }
      status = '已勾选 ${pickedPaths.length} 条光谱 · 按勾选顺序计算';
    });
  }

  void _togglePath(String path) {
    if (!isCurvePath(path)) {
      _fail('多谱分析仅支持光谱文件。');
      return;
    }
    final next = pickedPaths.toSet();
    if (!next.add(path)) next.remove(path);
    _changeSelection(next);
  }

  Future<bool> _inputList(String title, List<String> inputs, {String? confirm, String? note}) async {
    final ok = await showDialog<bool>(context: context, builder: (c) => AlertDialog(
      title: Text(title),
      content: SizedBox(width: 520, height: 290, child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          if (note != null) Padding(padding: const EdgeInsets.only(bottom: 8), child: Text(note)),
          Expanded(child: ListView.builder(itemCount: inputs.length,
            itemBuilder: (context, i) => Padding(padding: const EdgeInsets.symmetric(vertical: 4),
                child: SelectableText('${i + 1}.  ${inputs[i]}')))),
        ],
      )),
      actions: [
        TextButton(onPressed: () => Navigator.pop(c), child: Text(confirm == null ? '关闭' : '取消')),
        if (confirm != null)
          FilledButton(onPressed: () => Navigator.pop(c, true), child: Text(confirm)),
      ],
    ));
    return ok == true;
  }

  Widget _selectionControls() => Wrap(spacing: 6, runSpacing: 4,
    crossAxisAlignment: WrapCrossAlignment.center, children: [
      _actionBtn('已选 ${pickedPaths.length} 条', () =>
          _inputList('计算顺序 · 第 1 条为 A，第 2 条为 B', pickedPaths.toList()),
          enabled: pickedPaths.isNotEmpty),
      _actionBtn(_fileFilter.trim().isEmpty ? '全选光谱' : '全选筛选结果',
          () => _changeSelection(_visibleCurves), enabled: _visibleCurves.isNotEmpty),
      _actionBtn('清空勾选', () => _changeSelection(const []), enabled: pickedPaths.isNotEmpty),
    ],
  );

  void _stopPoll() {
    _poll?.cancel();
    _poll = null;
  }

  String _batchFolder = '';
  bool _batchStarting = false;
  void _batchSummary() {
    _inputList('批处理记录 · 成功 $bDone · 失败 $bFailed', bLog.toList(),
        note: _batchFolder.isEmpty ? null : '保存位置 · $_batchFolder');
  }

  void _applyBatch(Map<String, dynamic> j, int request) {
    if (!mounted || request != _batchId) return;
    _stopPoll();
    setState(() {
      batching = j['running'] == true;
      bTotal = (j['total'] as int?) ?? 0;
      bDone = (j['done'] as int?) ?? 0;
      bFailed = (j['failed'] as int?) ?? 0;
      bCurrent = (j['current'] as String?) ?? '';
      _batchFolder = (j['out'] as String?) ?? '';
      bLog = ((j['log'] as List?) ?? <dynamic>[]).cast<String>();
      final stage = j['cancel'] == true ? (batching ? '正在取消' : '已取消') :
          (batching ? '批处理中' : '批处理完成');
      status = '$stage · ${bDone + bFailed}/$bTotal · 成功 $bDone · 失败 $bFailed';
    });
    if (batching) _scheduleBatchPoll(request);
  }

  void _scheduleBatchPoll(int request) {
    _poll = Timer(const Duration(milliseconds: 800), () async {
      try {
        final state = await api.getJson('/api/batch/status') as Map<String, dynamic>;
        _applyBatch(state, request);
      } catch (e) {
        if (!mounted || request != _batchId) return;
        _notify('批处理状态暂时不可用，正在重试 · $e');
        _scheduleBatchPoll(request);
      }
    });
  }

  Set<String> batchFmts = {'csv', 'png'};
  bool batchSkip = true;

  Future<void> startBatch() async {
    if (batching || _batchStarting) return;
    final pending = pickedPaths.isEmpty;
    final paths = pending ? _visibleCurves : pickedPaths.toList();
    final formats = batchFmts.toList();
    final skip = batchSkip;
    final generation = _selectionId;
    if (paths.isEmpty) {
      _fail('请先导入光谱，或调整文件筛选条件。');
      return;
    }
    if (formats.any((f) => !{'csv','png'}.contains(f)) &&
        paths.any((p) => !RegExp(r'\.j(ws|rs)$',caseSensitive: false).hasMatch(p))) {
      _fail('XLSX 和峰表批处理仅支持 JWS/JRS。当前列表包含其他格式，请仅勾选 JWS/JRS 或改用 CSV、PNG。');
      return;
    }
    _batchStarting = true;
    try {
      final confirmed = await _inputList('批量导出 · ${paths.length} 份', paths,
        note: '${pending ? '尚未勾选。将全选当前列表内可用的光谱。' : '仅处理已勾选的光谱。'}'
          '\n格式 · ${formats.join('、').toUpperCase()} · ${skip ? '跳过已有文件' : '允许覆盖同名文件'}',
        confirm: pending ? '全选并选择保存目录' : '选择保存目录');
      if (!mounted || !confirmed || generation != _selectionId) return;
      if (pending) _changeSelection(paths);
      final request = ++_batchId;
      _stopPoll();
      final j = await api.postJson('/api/batch/start', {
        'paths': paths, 'formats': formats, 'skip_existing': skip,
      }) as Map<String, dynamic>;
      _applyBatch(j, request);
    } catch (e) {
      if (mounted) _notify(exportFailure(e, '批处理启动失败 · '));
    } finally {
      _batchStarting = false;
    }
  }

  Future<void> cancelBatch() async {
    if (!batching) return;
    _stopPoll();
    final request = ++_batchId;
    try {
      final j = await api.postJson('/api/batch/cancel', {}) as Map<String, dynamic>;
      _applyBatch(j, request);
    } catch (e) {
      if (!mounted || request != _batchId) return;
      _fail('取消失败 · $e');
      _scheduleBatchPoll(request);
    }
  }

  Future<void> importCif() async {
    final request = ++_selectionId;
    setState(() => status = '选择 CIF…');
    try {
      final j = await api.getJson('/api/pick?kind=cif') as Map<String, dynamic>;
      final paths = (j['paths'] as List? ?? <dynamic>[]).cast<String>();
      if (!mounted || request != _selectionId) return;
      if (paths.isEmpty) {
        setState(() => status = '已取消');
        return;
      }
      final r = await api.postJson('/api/cif', {'path': paths.first})
          as Map<String, dynamic>;
      if (!mounted || request != _selectionId) return;
      setState(() {
        _research = false;
        tab = 1;
        _invalidateStructure();
        _leaveQuickView();
        _projectOrigin=null;
        _stage=2;
        _structurePath=paths.first;
        unawaited(_checkArchive(_structurePath));
        cifName = (r['name'] as String?) ?? paths.first.split(RegExp(r'[\\/]')).last;
        xrdView = false;
        _alt = null;
        seq++;
        status = '已载入 CIF：' + (cifName ?? '');
      });
      _refreshAlt(_lastCanvasSize?.width ?? 1200, _lastCanvasSize?.height ?? 700);
      await _loadGeometry3();
      if(mounted&&request==_selectionId)await _openCurrentCrystal();
    } catch (e) {
      if (!mounted || request != _selectionId) return;
      setState(() => status = '导入失败：' + e.toString());
    }
  }

  Future<void> makeReport() async {
    final source = active;
    if (source == null) {
      _fail('请先选择一条光谱。');
      return;
    }
    final selection = _selectionId;
    final interval = sel;
    final settings = _peakSettings;
    _notify('正在生成报告 · ${_rangeLabel(interval)}…');
    try {
      final url = ToolCall('/api/report', settings.analysis(source, interval)).url;
      final j = await api.getJson(url);
      if (!mounted || selection != _selectionId || source != active) return;
      setState(() {
        _lastReport = (j['path'] ?? j['saved']) as String?;
        status = '已生成 ${leafName(source)} 的报告 · ${_rangeLabel(interval)}'
            ' · ${j["peaks"] ?? "—"} 个峰 · ${_lastReport ?? ""}';
      });
    } catch (e) {
      if (mounted && selection == _selectionId) _notify(exportFailure(e, '生成报告失败 · '));
    }
  }

  Map<String, String> _chartOptions() => chartParameters(
    type: chartKeys[chartType], source: active ?? '',
    title: advTitle ? (_appliedLabels['ttl'] ?? '') : '',
    window: sel ?? view, selected: pickedPaths, peaks: _peakSettings,
  );

  Future<void> _saveChart(String url) async {
    final selection = _selectionId;
    final j = await api.getJson(url);
    if (!mounted || selection != _selectionId) return;
    setState(() {
      _lastExport = (j['path'] ?? j['saved']) as String?;
      _lastReport = null;
      status = '已导出 · ${_lastExport ?? ""}';
    });
  }

  Future<void> doExport(String fmt) async {
    final source = active;
    if (source == null) {
      _fail('请先选择一条光谱。');
      return;
    }
    const figures = {'png', 'svg', 'pdf'};
    final selection = _selectionId;
    try {
      if (tab == 2 && _moleculePng != null && figures.contains(fmt)) {
        _fail('当前显示分子图。请使用分子图导出，或返回光谱后导出图表。');
        return;
      }
      if (fitView && figures.contains(fmt)) {
        _fail('当前显示拟合结果。请先返回光谱后导出原图。');
        return;
      }
      final custom = tab == 2 && chartType > 0 && figures.contains(fmt);
      final interval = fmt == 'peaks' ? sel : (custom || !figures.contains(fmt)) ? sel ?? view : view;
      final request = custom
          ? ToolCall('/api/chart/export', {..._chartOptions(), 'fmt': fmt})
          : ToolCall('/api/export', {
              ...(_plotOptions()..remove('xmin')..remove('xmax')),
              'fmt': fmt, 'save': '1', 'expected': source,
              ...rangeQuery(interval, axis: true),
              if (fmt == 'peaks') ...rangeQuery(interval),
            });
      _notify('导出 ${fmt.toUpperCase()} · ${_rangeLabel(interval)}…');
      await _saveChart(request.url);
    } on FormatException catch (e) {
      _fail(e.message);
    } catch (e) {
      if (!mounted || selection != _selectionId) return;
      if (e is ExportCancelled) {
        _notify(e.toString());
      } else {
        _fail('导出失败 · $e');
      }
    }
  }

  void _refreshAlt(double w, double h) {
    _altErr = '';
    if (opView) return;
    if (tab == 1 && cmpView && active != null && _structurePath != null) {
      _altNote = 'XRD 比对 · ${leafName(active!)} × ${leafName(_structurePath!)}';
      _alt = _safeBytes(ToolCall('/api/xrd/compare', {
        ..._comparisonSources, 'fmt': 'png', 't': '$seq',
      }).url);
      return;
    }
    if (tab == 1 && xrdView) {
      _altNote = 'XRD 模拟 · ${cifName ?? ''}';
      _alt = _safeBytes(ToolCall('/api/xrd', {
        'fmt': 'png', 't': '$seq', if (_structurePath != null) 'expected_cif': _structurePath!,
      }).url);
      return;
    }
    if (tab == 2 && chartType > 0 && active != null) {
      _altNote = '${chartNames[chartType]} · ${leafName(active!)}';
      try {
        final q = _chartOptions();
        if (q.containsKey('paths')) {
          _altNote = '${chartNames[chartType]} · 按勾选顺序 ${pickedPaths.length} 条';
        }
        _alt = _safeBytes(ToolCall('/api/chart', {...q, 'fmt': 'png', 't': '$seq'}).url);
      } on FormatException catch (e) {
        ++_altId;
        _altErr = e.message;
        _alt = Future.value(null);
      }
      return;
    }
    ++_altId;
    _alt = null;
    _altNote = tab == 1 ? '结构预览' : '';
  }

  void _refreshPreview({double w = 1200, double h = 700}) {
    if (active == null) {
      ++_previewId;
      _prev = null;
      geom = null;
      return;
    }
    final mode = tab == 2 ? 'figure' : 'spectrum';
    final request = ++_previewId;
    final q = '/api/preview?w=' +
        w.round().toString() +
        '&h=' +
        h.round().toString() +
        '&mode=' +
        mode +
        '&meta=1' +
        _expectedCurve +
        _viewQuery() +
        '&t=' +
        seq.toString();
    _prevErr = '';
    _prev = () async {
      try {
        final m = await api.getJson(q) as Map<String, dynamic>;
        if (!mounted || request != _previewId) return null;
        final g = PlotGeom.fromJson(m['geom'] as Map<String, dynamic>);
        geom = g;
        return Preview(base64Decode(m['png'] as String), g);
      } catch (e) {
        // 在这里吞掉：否则 future 在 FutureBuilder 挂上监听前就抛错，控制台会刷 Unhandled Exception
        if (mounted && request == _previewId) _prevErr = e.toString();
        return null;
      }
    }();
  }

  Future<void> runFit({bool requireRange = false}) async {
    if (fitting) return;
    final source = active;
    if (source == null) {
      _fail('请先选择一条光谱。');
      return;
    }
    final ToolCall call;
    final List<double>? interval;
    try {
      call = fitRequest(source: source, lower: _fitLo.text, upper: _fitHi.text,
          count: fitN, shared: fitShare, band: fitBand, requireRange: requireRange);
      interval = manualWindow(_fitLo.text, _fitHi.text);
    } on FormatException catch (e) {
      _fail(e.message);
      return;
    }
    final panel = _research || (tab != 0 && (tab != 2 || chartType != 0 || _moleculePng != null));
    final detail = '${_rangeLabel(interval)} · 最多 $fitN 峰${fitShare ? ' · 同宽' : ''}';
    final ticket = panel ? _beginTool('分峰拟合 · $detail', [source]) : null;
    final request = ++_fitId;
    final selection = _selectionId;
    bool current() => mounted && request == _fitId && selection == _selectionId &&
        active == source && (ticket == null || ticket == _toolId);
    setState(() {
      fitting = true;
      fit = null;
      fitPng = null;
      fitView = false;
      picked = null;
      sel = interval;
      peaks = [];
      status = '拟合中 · $detail';
    });
    unawaited(loadPeaks());
    try {
      final raw = await api.getJson(call.url);
      if (!current()) return;
      final result = Map<String,dynamic>.from(raw as Map);
      final image = _resultImage(result);
      final note = 'R² = ${measurementText(result['r2'], digits: 5)} · ${(result['peaks'] as List?)?.length ?? 0} 个峰';
      setState(() {
        fit = result;
        fitPng = image;
        fitView = !panel && image != null;
        status = '拟合完成 · $note · $detail';
        if (panel) {
          _toolPng = image;
          _toolResult.addAll(result);
          _toolNote = note;
        }
      });
    } catch (e) {
      if (!current()) return;
      if (ticket != null) {
        _toolFailure(ticket, '拟合失败 · $e');
      } else {
        _fail('拟合失败 · $e');
      }
    } finally {
      if (mounted && request == _fitId) setState(() => fitting = false);
    }
  }

  Future<void> addFolder() async {
    setState(() => status = '选择目录…');
    try {
      final j = await api.getJson('/api/pick?kind=dir') as Map<String, dynamic>;
      final paths = (j['paths'] as List? ?? <dynamic>[]).cast<String>();
      if (paths.isEmpty) {
        setState(() => status = '已取消');
        return;
      }
      await _addAndRefresh(paths);
    } catch (e) {
      setState(() => status = '添加失败：' + e.toString());
    }
  }

  Future<void> _addAndRefresh(List<String> paths,
      {String? recentRevision, bool remember = true}) async {
    final request = ++_selectionId;
    final owner = _library;
    final r = await api.postJson('/api/add', {
      'paths': paths,
      if (!remember) 'remember': false,
      if (recentRevision != null) 'recent_revision': recentRevision,
    }) as Map<String, dynamic>;
    if (!mounted || owner != _library || request != _selectionId) return;
    final list = (r['files'] as List? ?? <dynamic>[])
        .map((e) => FileItem.fromJson(e as Map<String, dynamic>))
        .toList();
    if (recentRevision != null) {
      final target = list.where((file) => file.path == paths.single).firstOrNull;
      if (target == null || r['active'] != paths.single) {
        throw const FormatException('最近文件不可用，请重新选择。');
      }
      setState(() {
        files = list;
        _fileFilter = '';
        _research = false;
      });
      await selectFile(target);
      return;
    }
    if (paths.length == 1) {
      final target = list.where((file) => file.path == paths.single).firstOrNull;
      if (target != null && !target.path.toLowerCase().endsWith('.zip')) {
        setState(() {
          files = list;
          _fileFilter = '';
          _research = false;
        });
        await selectFile(target);
        return;
      }
    }
    final notes = ((r['notes'] as List?) ?? <dynamic>[]).cast<String>();
    setState(() {
      if (list.isNotEmpty && (_research || tab == 1)) {
        _research = false;
        tab = 0;
      }
      files = list;
      _clearCurveResults();
      final source = r['active'] as String?;
      active = isStructurePath(source) ? null : source;
      unawaited(_checkArchive(active));
      view = null;
      sel = null;
      picked = null;
      _prev = null;
      seq++;
      status = '已加入 ' + (r['added'] ?? 0).toString() + ' 个文件' +
          (notes.isEmpty ? '' : '（' + notes.join('；') + '）');
    });
    await _loadCurve();
  }

  Future<void> addFiles() async {
    setState(() => status = '选择文件…');
    try {
      final j = await api.getJson('/api/pick') as Map<String, dynamic>;
      final paths = (j['paths'] as List? ?? <dynamic>[]).cast<String>();
      if (paths.isEmpty) {
        setState(() => status = '已取消');
        return;
      }
      await _addAndRefresh(paths);
    } catch (e) {
      setState(() => status = '选择失败：' + e.toString());
    }
  }

  void _zoomAt(Offset local, double factor) {
    if (fitView) return;
    final g = geom;
    if (g == null) return;
    final box = _lastCanvasSize;
    if (box == null) return;
    final fit = Fit.contain(box.width, box.height, g.width, g.height);
    final px = fit.toImgX(local.dx);
    if (px < g.ml || px > g.ml + g.pw) return;
    final cur = view ?? [g.xmin, g.xmax];
    final center = dataX(px, g, view);
    final next = zoomRange(cur, center, factor);
    if (next == cur) return;
    setState(() {
      view = next;
      seq++;
      _refreshPreview(w: box.width, h: box.height);
    });
  }

  void _endDrag() {
    if (fitView) {
      setState(() {
        dragStart = null;
        dragCur = null;
      });
      return;
    }
    final a = dragStart;
    final b = dragCur;
    final g = geom;
    setState(() {
      dragStart = null;
      dragCur = null;
    });
    if (a == null || b == null || g == null) return;
    final box = _lastCanvasSize;
    if (box == null) return;
    final fit = Fit.contain(box.width, box.height, g.width, g.height);
    final dx = (b.dx - a.dx).abs();
    final dy = (b.dy - a.dy).abs();

    if (panMode) {
      final shiftPx = b.dx - a.dx;
      if (shiftPx.abs() < 2) return;
      final cur = view ?? [g.xmin, g.xmax];
      setState(() {
        view = panRange(cur, g, shiftPx / fit.scale);
        seq++;
        _refreshPreview(w: box.width, h: box.height);
      });
      return;
    }
    if (dx < 6 && dy < 6) {
      // 当作点击：选最近的峰
      final x = dataX(fit.toImgX(b.dx), g, view);
      final tol = (view == null ? (g.xmax - g.xmin) : (view![1] - view![0])) / g.pw * 14;
      final hit = nearestPeak(peaks, x, tol);
      setState(() {
        picked = hit;
        status = hit == null
            ? '没点中峰（吸附半径 ${tol.toStringAsPrecision(3)} $_xUnit）'
            : '选中峰 ${measurementText(hit['x'])} $_xUnit';
      });
      return;
    }
    final x1 = dataX(fit.toImgX(a.dx), g, view);
    final x2 = dataX(fit.toImgX(b.dx), g, view);
    if (x1 == x2 || !x1.isFinite || !x2.isFinite) return;
    setState(() {
      sel = orderedRange(x1, x2);
      _fitLo.text = _loCtrl.text = sel!.first.toString();
      _fitHi.text = _hiCtrl.text = sel!.last.toString();
      picked = null;
      this.fit = null;
      peaks = [];
      ++_fitId;
      fitting = false;
      status = '已选 ${_rangeLabel(sel)}（可点「对选区拟合」）';
    });
    loadPeaks();
  }

  Size? _lastCanvasSize;

  @override
  Widget build(BuildContext context) {
    if (_startupIssue != null) {
      return Scaffold(
        backgroundColor: tok.bg,
        body: SafeArea(child: Center(child: Card(
          margin: const EdgeInsets.all(12),
          child: DataRecovery(
            api: api,
            directory: _startupIssue!,
            english: _english,
            onReady: (result) => _startWorkspace(result.state),
          ),
        ))),
      );
    }
    _trackStatus();
    return LayoutBuilder(builder: (context, bounds) {
      final compact = bounds.maxWidth < 900;
      final tight = bounds.maxWidth < 500;
      return Shortcuts(
        shortcuts: _apiReady ? {
          const SingleActivator(LogicalKeyboardKey.keyK, control: true): const _SearchCommands(),
          const SingleActivator(LogicalKeyboardKey.keyO, control: true): const _ImportFiles(),
        } : const {},
        child: Actions(
          actions: {
            _SearchCommands: CallbackAction<_SearchCommands>(onInvoke: (_) { openPalette(); return null; }),
            _ImportFiles: CallbackAction<_ImportFiles>(onInvoke: (_) { _importCurrent(); return null; }),
          },
          child: Focus(
            focusNode: keyFocus, autofocus: true,
            child: Scaffold(
              key: _scaffold,
              backgroundColor: tok.bg,
              drawer: !_research && compact ? Drawer(child: _leftTree()) : null,
              endDrawer: !_research && compact ? Drawer(width: Dim.right, child: _rightInspector()) : null,
              body: SafeArea(
                child: !_apiReady
                  ? Center(child: Column(mainAxisSize: MainAxisSize.min, children: [
                      Image.asset('assets/logo.png', key: const Key('loading-logo'),
                          width: 88, height: 88, fit: BoxFit.contain,
                          semanticLabel: '晶体数据处理工具标志'),
                      const SizedBox(height: 8),
                      Text(serverDown ? '分析引擎启动失败' : '正在加载晶体数据处理工具',
                        style: Theme.of(context).textTheme.titleMedium),
                      const SizedBox(height: 10),
                      if (!serverDown) const CircularProgressIndicator()
                      else ...[
                        Padding(padding: const EdgeInsets.all(8), child: Text(status, textAlign: TextAlign.center)),
                        FilledButton(onPressed: _boot, child: const Text('重试')),
                      ],
                    ]))
                  : Column(children: [
                      _topBar(tight),
                      _tabs(compact),
                      Expanded(child: IndexedStack(
                        sizing: StackFit.expand,
                        index: _research ? 0 : 1,
                        children: [
                          ExcludeFocus(excluding: !_research, child: TickerMode(enabled: _research,
                            child: ProjectsDialog(key: _library, api: api, english: _english,
                              windows:_editors,onKind:(kind){
                                if(mounted&&_sampleKind!=kind)setState(()=>_sampleKind=kind);
                              },
                              onLearn: _learning, onOpenTool: _openProjectFile))),
                          if (!_research) Column(children: [
                            DesktopTaskBar(english:_english,tok: tok, actions: _quickActions(compact)),
                            Expanded(child: Row(
                              crossAxisAlignment: CrossAxisAlignment.stretch,
                              children: [
                                if (!compact && _showFiles) SizedBox(width: Dim.left, child: _leftTree()),
                                Expanded(child: tab == 0 && files.isEmpty
                                  ? DesktopWelcome(english:_english,tok: tok, tutorials: [
                                      DesktopAction('学习中心 · 互动课程',Icons.auto_stories_outlined,_learning),
                                      for (final entry in tutorialTitles.entries)
                                        DesktopAction(entry.value, Icons.school_outlined,
                                            () => _projectDialog(null, tutorialKind: entry.key)),
                                    ], actions: [
                                      DesktopAction('导入数据', Icons.note_add_outlined, addFiles),
                                      DesktopAction('打开样品', Icons.science_outlined, _showProjects),
                                      DesktopAction('打开 CIF', Icons.view_in_ar_outlined, importCif),
                                    ])
                                  : _center()),
                                if (!compact && _showInspector) SizedBox(width: Dim.right, child: _rightInspector()),
                              ],
                            )),
                            _statusBar(),
                          ]),
                        ],
                      )),
                    ]),
              ),
            ),
          ),
        ),
      );
    });
  }

  Widget _topBar(bool compact) {
    final path=_research ? null : _workspacePath;
    final archive=path==null ? null : _archiveLabels[path]??_tr('核对归档中');
    final filename = path?.split(RegExp(r'[\\/]')).last;
    return DesktopHeader(english:_english,
      tok: tok, compact: compact,
      subtitle: _research ? [
        if (_installedVersion?.isNotEmpty == true) 'v$_installedVersion',
        _tr('科研工作台'),
      ].join('  /  ') : [archive, filename].whereType<String>().join(' / ').isEmpty
        ? _tr('光谱、衍射与结构') : [archive, filename].whereType<String>().join(' / '),
      importFiles: DesktopAction('导入数据', Icons.note_add_outlined, _importCurrent),
      commands: DesktopAction('搜索工具', Icons.search, openPalette),
      menu: [
        if(path!=null) DesktopAction('归档当前文件 / 查看来源', Icons.inventory_2_outlined, _archiveCurrent),
        DesktopAction('样品与分析记录', Icons.science_outlined, _showProjects),
        DesktopAction('导入文件夹或数据包', Icons.create_new_folder_outlined, addFolder),
        DesktopAction('项目保护与迁移', Icons.health_and_safety_outlined, _protect),
        DesktopAction('数据目录', Icons.storage_outlined, _chooseDataRoot),
        DesktopAction('环境自检', Icons.verified_outlined, showHealth),
        DesktopAction(_newVersion==null?'检查更新':_english?'Download $_newVersion':'下载新版本 $_newVersion', Icons.system_update_alt, _showUpdates),
        DesktopAction('学习中心',Icons.school_outlined,_learning),
        DesktopAction('使用说明', Icons.menu_book_outlined, showManual),
        DesktopAction('语言与可选组件',Icons.language,_setup),
        DesktopAction('切换主题', Icons.brightness_6_outlined, _toggleTheme),
      ],
    );
  }

  List<DesktopAction> _quickActions(bool compact) => [
    DesktopAction('样品', Icons.science_outlined, _showProjects),
    DesktopAction('文件', Icons.folder_outlined, () {
      if (compact) { _scaffold.currentState?.openDrawer(); }
      else { setState(() => _showFiles = !_showFiles); }
    }),
    DesktopAction('参数', Icons.tune, () {
      if (compact) { _scaffold.currentState?.openEndDrawer(); }
      else { setState(() => _showInspector = !_showInspector); }
    }),
    ...switch (tab) {
      1 => [
        DesktopAction('导入 CIF', Icons.add_box_outlined, importCif),
        if(cifName==null)DesktopAction('三维测量', Icons.view_in_ar_outlined, _openCrystalWalk),
        DesktopAction('XRD 模拟', Icons.stacked_line_chart, _quickXrd),
        if(_geom3!=null) DesktopAction('另存当前视角',Icons.add_photo_alternate_outlined,_saveCurrentView),
        DesktopAction('多面体出版图', Icons.photo_outlined, exportFigure),
        DesktopAction('导出 CIF', Icons.download_outlined, () => _exportStruct('cif')),
      ],
      2 => [
        DesktopAction('绘图工作台', Icons.bar_chart, _openWorkbench),
        DesktopAction('导出 SVG', Icons.download_outlined, () => doExport('svg')),
        DesktopAction('导出 PDF', Icons.picture_as_pdf_outlined, () => doExport('pdf')),
      ],
      3 => [
        DesktopAction('RRUFF 本地检索', Icons.storage_outlined, () => _runRruff()),
        DesktopAction('搜索命令', Icons.search, openPalette),
      ],
      4 => [
        DesktopAction('分峰拟合', Icons.multiline_chart, runFit),
        DesktopAction('批处理', Icons.play_circle_outline, startBatch),
        DesktopAction('分析报告', Icons.description_outlined, makeReport),
      ],
      _ => [
        if (compact) DesktopAction('峰表与数据', Icons.table_rows_outlined, _openPeakTable),
        DesktopAction('导入文件夹', Icons.create_new_folder_outlined, addFolder),
        DesktopAction('打开工作表', Icons.table_chart_outlined, _showSheet),
        DesktopAction('绘图工作台', Icons.bar_chart, _openWorkbench),
      ],
    },
  ];

  Future<void> _openPeakTable() async {
    await showDialog<void>(context: context, builder: (dialogContext) => AlertDialog(
      title: const Text('峰表与数据'),
      contentPadding: const EdgeInsets.fromLTRB(18, 6, 18, 8),
      content: SizedBox(width: 640, height: MediaQuery.sizeOf(dialogContext).height * .45,
        child: StatefulBuilder(builder: (context, refresh) =>
          _peaksTable(onChanged: () { if (context.mounted) refresh(() {}); }))),
      actions: [TextButton(onPressed: () => Navigator.pop(dialogContext), child: const Text('关闭'))],
    ));
  }

  void _quickXrd() {
    final box = _lastCanvasSize ?? const Size(1000, 600);
    setState(() {
      tab = 1;
      xrdView = true;
      cmpView = false;
    });
    _refreshAlt(box.width, box.height);
  }

  Future<void> _showProjects() async {
    if (mounted && !_research) setState(() {_leaveQuickView();_research = true;});
  }

  Future<void> _projectDialog(Map<String,dynamic>? source, {String? tutorialKind,Map? practice,Map? recent}) async {
    final reply = await showDialog<Map<String, dynamic>>(
      context: context, builder: (_) => ProjectsDialog(api: api, workspace:source, tutorialKind:tutorialKind,practice:practice,recent:recent),
    );
    if (!mounted) return;
    await _library.currentState?.reloadLibrary();
    if (!mounted) return;
    if (reply == null) {
      unawaited(_checkArchive(_workspacePath));
      return;
    }
    await _openProjectFile(reply);
  }

  Future<void> _openProjectFile(Map<String, dynamic> reply) async {
    await loadState();
    if (!mounted) return;
    final file = files.where((item) => item.path == reply['active']).firstOrNull;
    if (file == null) {
      _notify('未找到选定原件，请重新核对样品。');
      return;
    }
    await selectFile(file,origin:reply);
    if (!mounted) return;
    final cif = isStructurePath(file.path);
    if (cif ? (_structurePath != file.path || tab != 1) : active != file.path) return;
    setState(() {
      _research = false;
      if(cif)_projectOrigin = reply;
      _stage=cif?2:1;
    });
    if (cif) await _openCurrentCrystal();
  }

  Future<void> _protect({Map? initial,bool interrupted=false}) async {
    if(!_apiReady||!mounted)return;
    final recent=await showDialog<Map>(context:context,barrierDismissible:false,
      builder:(_)=>ProjectProtection(api:api,initial:initial,interrupted:interrupted));
    if(mounted&&recent!=null)await _projectDialog(null,recent:recent);
  }

  Future<void> _beginProtection() async {
    final client=api;
    Future<void> tick()async{
      if(!mounted||client!=api)return;
      try{
        final r=await client.postJson(protectionPath,{'action':'tick'});
        if(mounted&&(r['unavailable']??0)>0)_notify('自动快照有未收录的导出文件，请查看项目保护与迁移。');
      }catch(e){
        if(mounted&&client==api)_notify('自动快照未完成 · $e');
      }
    }
    try{
      final status=await client.postJson(protectionPath,{'action':'catalog'}) as Map;
      if(!mounted||client!=api||_exitWork!=null)return;
      if(_nativeTools&&!_windows.active)_windows.root=Directory(status['folder']+'/tool-drafts');
      final interrupted=_recovery.begin(status['folder'],tick:tick);
      if(!_recovery.owner)return;
      if(interrupted||status['unreadable']==true){
        await _protect(initial:status,interrupted:interrupted);
      }
      if(status['unreadable']!=true&&status['automatic']==true)unawaited(tick());
    }catch(e){
      if(mounted)_notify('无法启动项目保护 · $e');
    }
  }

  Future<void> _chooseDataRoot() async {
    if(_windows.active){_notify('请先保留草稿并关闭编辑窗口，再切换数据目录。');return;}
    try {
      await _library.currentState?.flushLayout();
      if (!mounted) return;
      final current = await api.getJson('/api/desktop/data') as Map<String, dynamic>;
      if (!mounted) return;
      final result = await showDialog<ReconnectedData>(
        context: context,
        barrierDismissible: false,
        builder: (c) => Dialog(
          insetPadding: const EdgeInsets.all(12),
          child: DataRecovery(
            api: api,
            directory: current,
            english: _english,
            onClose: () => Navigator.pop(c),
            onReady: (result) => Navigator.pop(c, result),
          ),
        ),
      );
      if (!mounted || result == null) return;
      final path = result.switchedTo;
      if (path == null) {
        _notify(_english ? 'Data folder reconnected.' : '数据目录已重新连接。');
        return;
      }
      _recovery.close();
      _windows.root=null;
      setState(() {
        _library = GlobalKey<ProjectsState>();
        _research = true;
        _archiveLabels.clear();
        _archiveRequests.clear();
        _fileFilter = '';
        pickedPaths.clear();
        _spectrumOrigin=_projectOrigin=null;
        _structurePath = null;
        _invalidateStructure();
        cifName = null;
      });
      await loadState(snapshot: result.state);
      if (!mounted) return;
      _notify(_english ? 'Current data folder · $path' : '当前数据目录 · $path');
      await _beginProtection();
    } catch (e) {
      if (mounted) _fail(_english ? 'Could not switch folders · $e' : '无法切换数据目录 · $e');
    }
  }

  Widget _tabs(bool compact) => ResearchNavigation(
    tok:tok,stage:_stage,kind:_research?_sampleKind:tab==1&&_structurePath!=null?'structure':
        files.where((f)=>f.path==active).firstOrNull?.kind,
    english:_english,changeStage:(i)=>setState(()=>_stage=i),run:_navigate,
    windows:_editors,preferences:_nativeTools?File(_preferencesRoot.path+'/navigation.json'):null);

  Future<void> _navigate(String action) async {
    switch(action){
      case 'home':await _showProjects();return;
      case 'learn':_learning();return;
      case 'library':_switchTab(3);return;
      case 'structure':
        if (_research && _sampleKind != null) {
          await _library.currentState?.navigate('crystal');
          return;
        }
        _switchTab(1);return;
      case 'data':
        if (_research && _sampleKind != null) {
          final curve = const {'ir', 'raman', 'uvvis', 'xrd'}.contains(_sampleKind);
          await _library.currentState?.navigate(curve ? 'open' : 'source');
          return;
        }
        _switchTab(0);return;
      case 'open':
      case 'plot':
        if(_research){await _library.currentState?.navigate('open');if(!mounted||_research)return;}
        if(tab!=1)_switchTab(2);
        return;
      case 'quick':
        if(_research&&_sampleKind!=null){
          if(!const {'ir','raman','uvvis','xrd'}.contains(_sampleKind)){
            _notify('快速分析需要一份光谱或衍射原件。');return;
          }
          await _library.currentState?.navigate('open');
          if(!mounted||_research)return;
        }
        _switchTab(4);return;
      case 'cif':await importCif();return;
      case 'crystal':
        if(!_research){if(cifName==null){await importCif();}else{await _openCrystalWalk();}return;}
        break;
      case 'spectrumReport':
        if(_research){
          if(!const {'ir','raman','uvvis','xrd'}.contains(_sampleKind)){
            _notify('请先选择光谱或衍射原件。');return;
          }
          await _library.currentState?.navigate('open');
          if(!mounted||_research)return;
        }
        if(tab!=1&&active!=null){await makeReport();return;}
        _notify('请先打开要报告的光谱。');return;
    }
    if(!_research&&action!='import'){
      // Never apply a quick file command to an unrelated background project.
      if(action=='fit'||action=='peaks'||action=='preprocess'||action=='quant'||action=='pls'||action=='table'||action=='xrd'||action=='color'||action=='section'){
        final origin=tab==1?_projectOrigin:_spectrumOrigin;
        if(_library.currentState?.matches(origin,_workspacePath)!=true){
          _notify('请先将当前原件归档到样品，然后选择对应的分析工具。');
          await _archiveCurrent();return;
        }
      }
      await _showProjects();
    }
    if(action=='import'&&!_research){_importCurrent();return;}
    await _library.currentState?.navigate(action);
  }

  Widget _treeModeBtn(String label, String mode) {
    final on = treeMode == mode;
    return InkWell(
      onTap: () => setState(() => treeMode = mode),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
        decoration: BoxDecoration(
          color: on ? tok.accentBg : Colors.transparent,
          border: Border.all(color: on ? tok.accent : tok.line),
          borderRadius: BorderRadius.circular(3),
        ),
        child: Text(label,
            style: TextStyle(
                fontSize: 9.5, color: on ? tok.accent : tok.dim2)),
      ),
    );
  }

  Widget _leftTree() {
    // 两种分组：按文件夹（默认，看得到数据包结构）/ 按格式（找同类文件快）
    final groups = <String, List<FileItem>>{};
    final labels = <String, String>{};
    final query = _fileFilter.trim().toLowerCase();
    final filtered = files.where((file) =>
        query.isEmpty || file.name.toLowerCase().contains(query)).toList();
    if (treeMode == 'type') {
      for (final f in filtered) {
        var ext = f.name.contains('.')
            ? f.name.split('.').last.toUpperCase()
            : '其他';
        if (ext.length > 6) ext = '其他';
        groups.putIfAbsent('type:' + ext, () => <FileItem>[]).add(f);
        labels['type:' + ext] = ext;
      }
    } else {
      for (final f in filtered) {
        groups.putIfAbsent(f.dir, () => <FileItem>[]).add(f);
        final parts = f.dir.split(RegExp(r'[\\/]')).where((x) => x.isNotEmpty).toList();
        labels[f.dir] = parts.isEmpty ? '(根目录)' : parts.last;
      }
    }
    return Container(
      decoration: BoxDecoration(
        color: tok.panel2,
        border: Border(right: BorderSide(color: tok.line)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
            decoration: BoxDecoration(border: Border(bottom: BorderSide(color: tok.line))),
            child: Row(
              children: [
                Text(_tr('数据文件'),
                    style: TextStyle(fontSize: 9.5, letterSpacing: 1.2, color: tok.dim2)),
                const Spacer(),
                _treeModeBtn(_tr('按文件夹'), 'folder'),
                const SizedBox(width: 6),
                _treeModeBtn(_tr('按类型'), 'type'),
                const SizedBox(width: 8),
                Text(files.length.toString() + (_english?'':' 文件'),
                    style: TextStyle(fontSize: 10, color: tok.dim2)),
              ],
            ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(10, 7, 10, 5),
            child: TextFormField(
              initialValue: _fileFilter,
              onChanged: (value) => setState(() => _fileFilter = value),
              decoration: const InputDecoration(isDense: true, prefixIcon: Icon(Icons.search, size: 16),
                hintText: '筛选文件名', border: OutlineInputBorder()),
            ),
          ),
          if (files.isNotEmpty)
            Padding(padding: const EdgeInsets.fromLTRB(8, 2, 8, 4),
              child: _selectionControls()),
          Expanded(
            child: filtered.isEmpty
                ? Center(
                    child: Text(files.isEmpty ? '还没有文件' : '未找到匹配文件',
                        textAlign: TextAlign.center,
                        style: TextStyle(fontSize: 11, color: tok.dim2, height: 1.8)),
                  )
                : ListView(
                    children: [
                      for (final dir in groups.keys) ...[
                        Padding(
                          padding: const EdgeInsets.fromLTRB(10, 6, 10, 3),
                          child: Row(children: [
                            Expanded(
                              child: Text(
                                (labels[dir] ?? dir) +
                                    '  ·  ' +
                                    groups[dir]!.length.toString(),
                                overflow: TextOverflow.ellipsis,
                                style: TextStyle(
                                    fontSize: 10,
                                    fontWeight: FontWeight.w600,
                                    color: tok.dim),
                              ),
                            ),
                          ]),
                        ),
                        for (final f in groups[dir]!)
                          InkWell(
                            onTap: () {
                              // Ctrl 或 Shift 按住时是多选：把这条加进运算集合
                              final keys = HardwareKeyboard.instance.logicalKeysPressed;
                              final multi = keys.contains(LogicalKeyboardKey.controlLeft) ||
                                  keys.contains(LogicalKeyboardKey.controlRight) ||
                                  keys.contains(LogicalKeyboardKey.shiftLeft) ||
                                  keys.contains(LogicalKeyboardKey.shiftRight);
                              if (multi) {
                                _togglePath(f.path);
                                return;
                              }
                              if (_scaffold.currentState?.isDrawerOpen == true) Navigator.of(context).pop();
                              selectFile(f);
                            },
                            child: Container(
                              padding: const EdgeInsets.fromLTRB(22, 6, 10, 6),
                              decoration: BoxDecoration(
                                color: pickedPaths.contains(f.path)
                                    ? tok.accentBg
                                    : (f.path == _workspacePath
                                        ? tok.accentBg
                                        : Colors.transparent),
                                border: Border(
                                  left: BorderSide(
                                    color: f.path == _workspacePath ? tok.accent : Colors.transparent,
                                    width: 2,
                                  ),
                                ),
                              ),
                              child: Row(
                                children: [
                                  Expanded(
                                    child: Text(f.name,
                                        overflow: TextOverflow.ellipsis,
                                        style: TextStyle(
                                          fontSize: 11.5,
                                          color: f.path == _workspacePath ? tok.accent : tok.dim,
                                          fontWeight: f.path == _workspacePath
                                              ? FontWeight.w600
                                              : FontWeight.normal,
                                        )),
                                  ),
                                  if (pickedPaths.contains(f.path))
                                    Padding(padding: const EdgeInsets.only(right: 4),
                                      child: Text('#${pickedPaths.toList().indexOf(f.path) + 1}',
                                        style: TextStyle(fontSize: 11, color: tok.accent))),
                                  if (f.path == _structurePath)
                                    Container(
                                      margin: const EdgeInsets.only(right: 4),
                                      padding: const EdgeInsets.symmetric(
                                          horizontal: 4, vertical: 1),
                                      decoration: BoxDecoration(
                                        color: tok.accent,
                                        borderRadius: BorderRadius.circular(2),
                                      ),
                                      child: Text('结构',
                                          style: TextStyle(
                                              fontSize: 8.5,
                                              color: tok.panel)),
                                    ),
                                  Text(f.kind, style: TextStyle(fontSize: 9.5, color: tok.dim2)),
                                ],
                              ),
                            ),
                          ),
                      ],
                    ],
                  ),
          ),
        ],
      ),
    );
  }

  // ---------------- 检索 / 分析（后端已有端点，这里补界面） ----------------
  final Map<String, dynamic> _toolResult = <String, dynamic>{};
  String _toolNote = '', _toolSource = '', _rodQuery = '';
  List<String> _toolInputs = const [];
  final TextEditingController _mineralCtrl = TextEditingController(text: '石英');
  final TextEditingController _rruffCtrl = TextEditingController(text: 'quartz');
  final TextEditingController _rodCtrl = TextEditingController(text: 'quartz');
  final TextEditingController _packCtrl = TextEditingController();

  Widget _searchField(TextEditingController controller, String label,
      {VoidCallback? submit}) => SizedBox(
    width: 218,
    child: TextField(
      controller: controller, style: const TextStyle(fontSize: 12),
      decoration: InputDecoration(labelText: label, isDense: true,
          border: const OutlineInputBorder()),
      onSubmitted: submit == null ? null : (_) => submit(),
    ),
  );

  Widget _searchTools() => Column(crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Wrap(crossAxisAlignment: WrapCrossAlignment.center, spacing: 8, runSpacing: 5, children: [
        _searchField(_mineralCtrl, '本地矿物名称或元素', submit: _runMineralSearch),
        _actionBtn('矿物检索', _runMineralSearch),
      ]),
      const SizedBox(height: 10),
      Wrap(crossAxisAlignment: WrapCrossAlignment.center, spacing: 8, runSpacing: 5, children: [
        _searchField(_rruffCtrl, 'RRUFF 本地矿物名', submit: () => _runRruff()),
        _actionBtn('RRUFF 检索', () => _runRruff()),
        _actionBtn('导入到参考谱库', () => _runRruff(export: true)),
      ]),
      const SizedBox(height: 10),
      Wrap(crossAxisAlignment: WrapCrossAlignment.center, spacing: 8, runSpacing: 5, children: [
        _searchField(_packCtrl, '数据包标识，可从清单点选'),
        for (final action in buildPackActions())
          _actionBtn(action.label, () => _managePack(action.label)),
      ]),
      const SizedBox(height: 10),
      Wrap(crossAxisAlignment: WrapCrossAlignment.center, spacing: 8, runSpacing: 5, children: [
        _searchField(_rodCtrl, 'ROD 在线矿物名或编号', submit: _searchRod),
        _actionBtn('ROD 检索', _searchRod),
        _actionBtn('按编号下载 ROD 谱', _downloadRod),
      ]),
    ],
  );

  Widget _analysisTools() => Wrap(spacing: 6, runSpacing: 6, children: [
    for (final a in buildAnalysisActions())
      _actionBtn(a.label == '定量标定' ? '标定曲线预览' :
          a.label == '聚类 + 主成分' ? '聚类分析' : a.label, () => _analysisAction(a)),
    _actionBtn('批处理', startBatch, enabled: !batching),
    _actionBtn('图注清单', _genFigureList),
    _actionBtn('BibTeX', _genBibtex),
  ]);

  Widget _toolPanel() => LayoutBuilder(builder: (context, box) {
    final search = tab == 3;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      ConstrainedBox(constraints: BoxConstraints(maxHeight: box.maxHeight * .48),
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(10),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            if (!search) ...[
              _selectionControls(),
              const SizedBox(height: 8),
            ],
            search ? _searchTools() : _analysisTools(),
            if (!search && (batching || bTotal > 0)) ...[
              const SizedBox(height: 8),
              Wrap(spacing: 8, crossAxisAlignment: WrapCrossAlignment.center, children: [
                Text('批处理 ${bDone + bFailed}/$bTotal · 失败 $bFailed · $bCurrent'),
                if (batching) _actionBtn('取消批处理', cancelBatch),
                if (!batching) _actionBtn('查看批次记录', _batchSummary),
              ]),
            ],
          ]),
        ),
      ),
      const Divider(height: 1),
      Expanded(child: Container(
        color: tok.panel,
        padding: const EdgeInsets.all(10),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          if (_toolSource.isNotEmpty)
            ConstrainedBox(constraints: BoxConstraints(maxHeight: box.maxHeight * .20),
              child: SingleChildScrollView(child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  SelectableText(_toolSource,
                      style: TextStyle(fontSize: 12, color: tok.text, fontWeight: FontWeight.w600)),
                  if (_toolInputs.isNotEmpty)
                    InkWell(onTap: () => _inputList(_toolSource, _toolInputs),
                      child: Text('输入 · ${_toolInputs.map(leafName).join('  →  ')}',
                        maxLines: 1, overflow: TextOverflow.ellipsis,
                        style: TextStyle(color: tok.accent, fontSize: 11))),
                  SelectableText(_toolNote, style: TextStyle(color: tok.dim, fontSize: 12)),
                ],
              )),
            ),
          Expanded(child: _toolOutput()),
        ]),
      )),
    ]);
  });

  Widget _toolOutput() {
    final result = _toolResult;
    final image = _toolPng;
    if (result.isEmpty && image == null) {
      return Center(child: Text(_toolSource.isNotEmpty ? '' :
          (tab == 3 ? '选择检索来源后，结果将在这里显示。' : '单谱分析使用当前光谱，多谱分析仅使用勾选列表。'),
          style: TextStyle(color: tok.dim)));
    }
    if (result['op'] == 'list' && result['packages'] is List) {
      return _packTable(result['packages'] as List);
    }
    if (result['rows'] is List && result['packages'] is List) {
      return _rruffTable(result['rows'] as List);
    }
    if (result['工作表'] is Map) {
      return _sheetTable((result['工作表'] as Map).cast<String,dynamic>());
    }
    if (result['candidates'] is List) return _candidatesTable(result['candidates'] as List);
    final fitRows = result['peaks'] is List && result['range'] != null &&
        (result['r2'] != null || _toolSource.startsWith('分峰拟合'));
    final data = result['items'] ?? result['rows'] ?? result['peaks'];
    final text = result['表格导出'] ?? result['图注清单'] ?? result['BibTeX'] ?? result['text'];
    Widget? details;
    if (fitRows) {
      details = _fitTable(result['peaks'] as List);
    } else if (text is String) {
      details = SingleChildScrollView(child: SelectableText(text));
    } else if (data is List && data.isNotEmpty) {
      details = ListView.separated(
        key: ValueKey(_toolId), itemCount: data.length,
        separatorBuilder: (_, i) => const Divider(height: 1),
        itemBuilder: (context, i) {
          final row = data[i];
          if (row is! Map) return SelectableText('$row');
          final entries = row.entries.where((e) => e.value != null && e.value != '');
          final label = entries.map((e) => '${_resultKeys[e.key] ?? e.key} ${e.value}').join('  ·  ');
          return Padding(padding: const EdgeInsets.symmetric(vertical: 6),
            child: Wrap(spacing: 8, runSpacing: 5, children: [
              SelectableText(label, style: TextStyle(fontSize: 12, color: tok.text)),
              if (_rodQuery.isNotEmpty && row['id'] != null && row['id'] != '')
                _actionBtn('下载 ${row['id']}', () => _downloadRod(row['id'].toString())),
            ]));
        },
      );
    } else if (result['matrix'] is List) {
      details = _sheetTable({'header': result['names'] ?? _toolInputs.map(leafName).toList(),
        'rows': result['matrix']});
    } else if (image == null) {
      final lines = result.entries.where((e) => e.value != null && e.value is! Map &&
          !{'rows', 'items', 'peaks', 'query', 'op', 'count', 'packages'}.contains(e.key));
      details = SingleChildScrollView(child: SelectableText(lines.map((e) =>
          '${_resultKeys[e.key] ?? e.key}  ${e.value}').join('\n')));
    }
    if (image == null) return details ?? const SizedBox.shrink();
    final picture = InteractiveViewer(key: ValueKey(_toolId), maxScale: 8,
        child: Center(child: Image.memory(image, fit: BoxFit.contain, errorBuilder: (c, e, stack) =>
            const Text('无法显示结果图片，请重新计算。'))));
    if (details == null) return picture;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Expanded(flex: 3, child: picture),
      Expanded(flex: 2, child: details),
    ]);
  }

  static const _resultKeys = {
    'cn':'中文名', 'en':'英文名', 'name':'名称', 'file':'文件', 'formula':'化学式',
    'system':'晶系', 'bands':'特征带', 'id':'编号', 'wavelength':'波长', 'type':'类型',
    'score':'得分', 'matched':'匹配', 'best':'最佳候选', 'saved':'保存路径',
    'removed':'已移除', 'x':'峰位', 'y':'强度', 'area':'面积', 'fwhm':'半高宽',
  };

  Future<void> _runMineralSearch() async {
    final q = _mineralCtrl.text.trim();
    if (q.isEmpty) {
      _fail('请输入矿物名或元素符号。');
      return;
    }
    await _runSearchUrl(ToolCall('/api/mineral', {'q': q}).url);
  }

  Widget _center() {
    if (tab >= 3) {
      return Container(color: tok.canvas, child: _toolPanel());
    }
    final structure = tab == 1 && !xrdView && !cmpView;
    final offerInteractive = structure && _geom3 == null;
    return Container(
      color: tok.canvas,
      child: Column(
        children: [
          Container(
            height: 28,
            padding: const EdgeInsets.symmetric(horizontal: 10),
            decoration: BoxDecoration(
              color: tok.panel2,
              border: Border(bottom: BorderSide(color: tok.line)),
            ),
            child: Row(
              children: [
                Expanded(child: Text(
                    (tab == 1 || (tab == 2 && chartType > 0))
                        ? (_altNote.isEmpty ? (cifName ?? '预览') : _altNote)
                        : active == null ? '暂无预览' : '${leafName(active!)} · $_axisText',
                    maxLines: 1, overflow: TextOverflow.ellipsis,
                    style: TextStyle(fontSize: 10.5, color: tok.text, fontWeight: FontWeight.w600))),
                if (offerInteractive)
                  InkWell(onTap: _loadGeometry3,
                    child: Text('启用交互 3D', style: TextStyle(fontSize: 10, color: tok.accent)))
                else
                  Text(structure ? '拖动旋转 · 点击原子测量' : '数据预览',
                    style: TextStyle(fontSize: 10, color: tok.dim2)),
              ],
            ),
          ),
          Expanded(child: _canvas()),
          // 审查：结构页底下还挂着"峰表 0 个峰"，白占 1/4 高度。
          // 只在有光谱语义的页签（文件/绘图）显示；其余页签收起。
          if ((tab == 0 || tab == 2) && MediaQuery.sizeOf(context).height >= 540)
            SizedBox(height: Dim.bottom, child: _peaksTable())
          else
            const SizedBox.shrink(),
        ],
      ),
    );
  }

  /// 重新拉结构图（带当前视角）。拖动/缩放都走这里。
  /// 拖动/缩放时重绘结构图。
  ///
  /// 原实现每动一下就发一次全尺寸渲染（1440×1120），服务端算 + base64 回传 +
  /// 客户端解码，三步叠加导致明显发涩。三条措施：
  ///   1) 拖动中只渲染 55% 尺寸，松手后再补一张全尺寸；
  ///   2) 防抖 120 ms（原来 70 ms，仍然一步一请求）；
  ///   3) 一次只允许一个请求在飞，回包按序号丢弃过期的。
  void _scheduleStructureRefresh({bool quick = false}) {
    _structQuick = quick;
    _viewTimer?.cancel();
    _viewTimer = Timer(const Duration(milliseconds: 120), _fireStructureRefresh);
  }

  /// 一次性取回三维几何；之后旋转/缩放全在本地，不发请求。
  Future<void> _loadGeometry3() {
    if (_geometryPending && _geometryFlight != null) return _geometryFlight!;
    return _geometryFlight = _requestGeometry3();
  }

  Future<void> _requestGeometry3() async {
    final request = ++_geometryRequest;
    _geometryPending = _geometryTried = true;
    _fallbackTried = false;
    _geometryProblem = null;
    final source = _structurePath;
    _measure.reset(notify: false);
    _atomRequest++;
    try {
      final j = await api.getJson('/api/structure/geometry')
          as Map<String, dynamic>;
      if (!mounted || request != _geometryRequest || source != _structurePath) return;
      if (source != null && j['source_path'] != null && source != j['source_path']) {
        throw StateError('当前 CIF 已更改，请重新打开所需文件。');
      }
      final g = StructGeometry.fromJson(j);
      if (g.isEmpty) throw StateError('没有可显示的原子');
      setState(() {
        _geometryPayload = j;
        _geom3 = g;
        _siteRows = (j['atoms'] as List).cast<Map<String,dynamic>>();
        _selectedSite = null;
        editSel = null;
        _measure.reset(notify: false);
      });
    } catch (e) {
      if (mounted && request == _geometryRequest && source == _structurePath) {
        setState(() {
          _geometryProblem = e.toString();
          status = '结构几何加载失败：$e';
        });
      }
    } finally {
      if (request == _geometryRequest) _geometryPending = false;
    }
  }

  Future<void> _fireStructureRefresh() async {
    if (_structBusy) return;
    final box = _lastCanvasSize;
    _structBusy = true;
    try {
      await loadStructureMeta(box?.width ?? 1200, box?.height ?? 700,
          quick: _structQuick);
    } finally {
      _structBusy = false;
    }
  }

  Future<void> loadStructureMeta(double w, double h,
      {bool quick = false}) async {
    _fallbackTried = true;
    final mySeq = ++_structSeq;
    try {
      // 拖动中降分辨率：渲染时间大致与像素数成正比，55% 尺寸约省一半
      final factor = quick ? 1.6 * 0.55 : 1.6;
      final m = await api.getJson('/api/structure?w=' +
              (w * factor).round().toString() +
              '&h=' +
              (h * factor).round().toString() +
              '&meta=1&' +
              _viewAngles.query() +
              '&t=' +
              seq.toString()) as Map<String, dynamic>;
      if (!mounted || mySeq != _structSeq || _geom3 != null) return;   // 已有更新的请求，丢弃这张
      final g = (m['geom'] as Map<String, dynamic>?) ?? {};
      setState(() {
        structPng = base64Decode(m['png'] as String);
        structAtoms = ((g['atoms'] as List?) ?? <dynamic>[])
            .map((e) => (e as Map).cast<String, dynamic>())
            .toList();
        structW = (g['width'] as int?) ?? 900;
        structH = (g['height'] as int?) ?? 700;
        _measure.reset(notify: false);
      });
    } catch (e) {
      if (mounted && mySeq == _structSeq && _geom3 == null) {
        setState(() => status = '结构加载失败：' + e.toString());
      }
    }
  }




  final TextEditingController _bibCtrl = TextEditingController(
      text: 'author=Zhang, San|title=Raman study|journal=J. Raman|year=2020|' +
          'type=article|key=zhang2020');

  Future<void> _genFigureList() async {
    final inputs = pickedPaths.isNotEmpty ? pickedPaths.toList() : [if (active != null) active!];
    if (inputs.isEmpty) {
      _fail('请先选择要生成图注的光谱。');
      return;
    }
    final request = _beginTool('图注清单 · 草稿', inputs);
    try {
      final r = await api.postJson('/api/lists', {
        'op': 'figure', 'items': [
          for (var i = 0; i < inputs.length; i++)
            {'key': 'fig_${i + 1}', 'caption': leafName(inputs[i])},
        ],
      }) as Map<String, dynamic>;
      if (!mounted || request != _toolId) return;
      setState(() {
        _toolResult['图注清单'] = r['text'];
        _toolNote = '图注 ${r['count'] ?? inputs.length} 条 · 请核对样品和实验条件。';
      });
    } catch (e) {
      _toolFailure(request, '生成失败 · $e');
    }
  }

  Future<void> _genBibtex() async {
    final entries = <Map<String, dynamic>>[];
    for (final line in _bibCtrl.text.split(RegExp(r'[\n;]'))) {
      if (line.trim().isEmpty) continue;
      final e = <String, dynamic>{};
      for (final part in line.split('|')) {
        final i = part.indexOf('=');
        if (i > 0) e[part.substring(0, i).trim()] = part.substring(i + 1).trim();
      }
      if (e.isNotEmpty) entries.add(e);
    }
    final request = _beginTool('BibTeX · 文献条目', []);
    try {
      final r = await api.postJson('/api/lists', {'op': 'bibtex', 'entries': entries});
      if (!mounted || request != _toolId) return;
      setState(() {
        _toolResult['BibTeX'] = r['text'];
        _toolNote = 'BibTeX 已生成';
      });
    } catch (e) {
      _toolFailure(request, '生成失败 · $e');
    }
  }

  Future<void> _saveMolecule(ExportAction action) async {
    final smi = _smiCtrl.text.trim();
    if (smi.isEmpty) {
      setState(() => status = '先填一个 SMILES');
      return;
    }
    try {
      final r = await api.getJson(action.withInput(smi)) as Map<String, dynamic>;
      if (!mounted) return;
      setState(() => status = '已保存：' + (r['saved'] ?? '').toString());
    } catch (e) {
      if (mounted) setState(() => status = exportFailure(e, '保存失败：'));
    }
  }

  /// 工作表网格：把 /api/table 的 header/rows 画成表格，而不是一串 JSON。
  Widget _sheetTable(Map<String, dynamic> sheet) {
    final head = ((sheet['header'] as List?) ?? <dynamic>[]).cast<dynamic>();
    final rows = ((sheet['rows'] as List?) ?? <dynamic>[]).cast<dynamic>();
    if (head.isEmpty) {
      return Padding(
        padding: const EdgeInsets.all(12),
        child: Text('这个文件没有表头', style: TextStyle(fontSize: 11, color: tok.dim2)),
      );
    }
    return SingleChildScrollView(
      padding: const EdgeInsets.all(8),
      child: SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        child: DataTable(
          headingRowHeight: 30,
          dataRowMinHeight: 24,
          dataRowMaxHeight: 26,
          columnSpacing: 18,
          headingTextStyle: TextStyle(
              fontSize: 10.5, color: tok.text, fontWeight: FontWeight.w600),
          dataTextStyle: TextStyle(fontSize: 10, color: tok.dim),
          columns: [
            for (var i = 0; i < head.length; i++)
              DataColumn(label: Text(head[i].toString())),
          ],
          rows: [
            for (final row in rows.take(200))
              DataRow(cells: [
                for (var i = 0; i < head.length; i++)
                  DataCell(Text(i < (row as List).length ? row[i].toString() : '')),
              ]),
          ],
        ),
      ),
    );
  }

  /// RRUFF 命中表：名称 / 编号 / 波长 / 类型。
  /// 数据包清单表：key / 名称 / 类型 / 已下载 / 体积。
  Widget _packTable(List<dynamic> packs) {
    final rows = packs.whereType<Map>().toList();
    if (rows.isEmpty) {
      return Padding(
        padding: const EdgeInsets.all(12),
        child: Text('没有数据包', style: TextStyle(fontSize: 11, color: tok.dim2)),
      );
    }
    return SingleChildScrollView(
      padding: const EdgeInsets.all(8),
      child: SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        child: DataTable(
          headingRowHeight: 30,
          dataRowMinHeight: 24,
          dataRowMaxHeight: 26,
          columnSpacing: 16,
          headingTextStyle: TextStyle(
              fontSize: 10.5, color: tok.text, fontWeight: FontWeight.w600),
          dataTextStyle: TextStyle(fontSize: 10, color: tok.dim),
          columns: const [
            DataColumn(label: Text('key')),
            DataColumn(label: Text('名称')),
            DataColumn(label: Text('类型')),
            DataColumn(label: Text('已下载')),
            DataColumn(label: Text('已索引')),
            DataColumn(label: Text('MB')),
          ],
          rows: [
            for (final r in rows)
              DataRow(cells: [
                DataCell(Text((r['key'] ?? '').toString()), onTap: () {
                  _packCtrl.text = r['key']?.toString() ?? '';
                  _notify('已选数据包 · ${_packCtrl.text}');
                }),
                DataCell(Text((r['label'] ?? '').toString())),
                DataCell(Text((r['kind'] ?? '').toString())),
                DataCell(Text(r['downloaded'] == true ? '是' : '否')),
                DataCell(Text(r['indexed'] == true ? '是' : '否')),
                DataCell(Text((r['zip_mb'] ?? 0).toString())),
              ]),
          ],
        ),
      ),
    );
  }

  Widget _rruffTable(List<dynamic> rows) {
    final items = rows.whereType<Map>().toList();
    if (items.isEmpty) {
      return const SizedBox.shrink();
    }
    return SingleChildScrollView(
      padding: const EdgeInsets.all(8),
      child: SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        child: DataTable(
          headingRowHeight: 30,
          dataRowMinHeight: 24,
          dataRowMaxHeight: 26,
          columnSpacing: 18,
          headingTextStyle: TextStyle(
              fontSize: 10.5, color: tok.text, fontWeight: FontWeight.w600),
          dataTextStyle: TextStyle(fontSize: 10, color: tok.dim),
          columns: const [
            DataColumn(label: Text('名称')),
            DataColumn(label: Text('编号')),
            DataColumn(label: Text('波长')),
            DataColumn(label: Text('类型')),
          ],
          rows: [
            for (final r in items.take(200))
              DataRow(cells: [
                DataCell(Text((r['name'] ?? '').toString())),
                DataCell(Text((r['id'] ?? '').toString())),
                DataCell(Text((r['wavelength'] ?? '').toString())),
                DataCell(Text((r['type'] ?? '').toString())),
              ]),
          ],
        ),
      ),
    );
  }

  Future<void> _searchRod() async {
    final q = _rodCtrl.text.trim();
    if (q.isEmpty) {
      _fail('请填写 ROD 矿物名或编号。');
      return;
    }
    await _runSearchUrl(ToolCall('/api/rod/search', {'q': q}).url);
  }

  Future<void> _downloadRod([String? rowId]) async {
    final query = _rodCtrl.text.trim();
    final id = rowId ?? query;
    if ((rowId != null && query != _rodQuery) ||
        !RegExp(r'^[Rr]?\d+$').hasMatch(id)) {
      _fail('请填写有效的 ROD 编号，或从当前检索结果中选择一条谱。');
      return;
    }
    final request = _beginTool('ROD 下载 · $id', [], area: 3);
    try {
      final r = await api.postJson('/api/rod/download', {'id': id});
      if (!mounted || request != _toolId) return;
      setState(() => status = _toolNote = '已保存 · ${r['saved'] ?? ''}');
    } catch (e) {
      _toolFailure(request, '下载失败 · $e');
    }
  }

  Future<void> _managePack(String label) async {
    final key = _packCtrl.text.trim();
    final generation = _toolId;
    if ((label == '删除数据包' || label == '下载数据包') && key.isEmpty) {
      _fail('请先从数据包清单点选标识，或在输入框填写标识。');
      return;
    }
    if (label == '删除数据包') {
      final ok = await showDialog<bool>(context: context, builder: (c) => AlertDialog(
        title: const Text('删除本地 RRUFF 数据包？'),
        content: SelectableText('将移除数据包「$key」的压缩包和本地索引。此操作无法撤销。'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c), child: const Text('取消')),
          FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('确认删除')),
        ],
      ));
      if (!mounted || ok != true || key != _packCtrl.text.trim() || generation != _toolId) return;
    }
    final action = buildPackActions(key: key).firstWhere((a) => a.label == label);
    await _runSearchUrl(action.url);
  }

  /// Interactive entries share the same dialogs as the main menu.
  Future<void> _runFileAction(FileAction a) async {
    if (a.url == '/api/manual') return showManual();
    if (a.url == '/api/recent') return showRecent();
    try {
      if (a.method == 'POST') {
        await api.postJson(a.url, {});
        await loadState();
        setState(() => status = a.label + '：完成');
        return;
      }
      final r = await api.getJson(a.url);
      if (a.url.contains('/api/openfolder')) {
        final m2 = r is Map ? r : const <String, dynamic>{};
        setState(() => status =
            '已打开：' + ((m2['opened'] ?? m2['path'] ?? '') as Object).toString());
        return;
      }
      final items = (r is Map ? (r['items'] as List?) : null) ?? <dynamic>[];
      setState(() => status = a.label + '：' + items.length.toString() + ' 条');
    } catch (e) {
      setState(() => status = a.label + '失败：' + e.toString());
    }
  }

  Future<void> _pickInto(TextEditingController c, String kind) async {
    final selection = _selectionId;
    try {
      final r = await api.getJson('/api/pick?kind=$kind');
      if (!mounted || selection != _selectionId) return;
      final paths = (r['paths'] as List?) ?? <dynamic>[];
      if (paths.isEmpty) return;
      if (paths.length != 1 || (kind == 'csv' && !paths.single.toString().toLowerCase().endsWith('.csv'))) {
        _fail('请只选择一份 $kind 文件。');
        return;
      }
      setState(() => c.text = paths.single.toString());
    } catch (e) {
      if (mounted && selection == _selectionId) _fail('选文件失败 · $e');
    }
  }

  Future<void> _openWorkbench() async {
    if (active == null) {
      _fail('请先选择一条光谱。');
      return;
    }
    await showDialog<void>(context: context, builder: (c) => WorkbenchDialog(
      initialType: chartKeys[chartType], source: active!,
      selected: pickedPaths.toList(), peaks: _peakSettings,
      initialWindow: sel ?? view, axisUnit: _xUnit,
      initialTitle: advTitle ? (_appliedLabels['ttl'] ?? '') : '',
      loader: api.getBytes, onExportUrl: _saveChart,
    ));
  }

  Future<void> _runSearchUrl(String url) async {
    final uri = Uri.parse(url);
    final q = uri.queryParameters;
    final query = q['q'] ?? q['key'] ?? '';
    final table = uri.path.startsWith('/api/table/');
    if (table && active == null) {
      _fail('请先选择一个表格文件。');
      return;
    }
    final source = switch (uri.path) {
      '/api/rruff' => '本地 RRUFF', '/api/rruff/packs' => 'RRUFF 数据包',
      '/api/rod/search' => 'ROD 在线谱库', '/api/mineral' => '本地矿物库',
      _ => '表格转换',
    };
    final request = _beginTool(query.isEmpty ? source : '$source · $query',
        [if (table) active!], area: table ? 4 : 3);
    try {
      final result = await api.getJson(table ? '$url$_expectedCurve' : url) as Map<String,dynamic>;
      if (!mounted || request != _toolId) return;
      final packages = result['packages'];
      final rows = result['rows'];
      final count = result['count'] ?? (rows is List ? rows.length : 0);
      String note;
      if (result['exported_count'] != null) {
        note = '已导入 ${result['exported_count']} 条到参考谱库';
      } else if (table) {
        note = '已完成 · ${result['rows'] is num ? result['rows'] : '可选中复制'}';
      } else if (q['op'] == 'list' && packages is List) {
        final ready = packages.whereType<Map>().where((e) => e['indexed'] == true && e['downloaded'] == true).length;
        note = '共 ${packages.length} 个数据包 · $ready 个已下载并建索引 · 点击标识选择';
      } else if (q['op'] == 'rebuild' && packages is List) {
        note = '索引处理完成 · ${packages.join('，')}';
      } else if (q['op'] == 'delete') {
        note = (result['removed'] as List?)?.isNotEmpty == true ? '已删除本地文件' : '没有对应的本地文件';
      } else if (q['op'] == 'download') {
        note = '数据包已保存';
      } else if (count == 0 && packages is List &&
          !packages.whereType<Map>().any((p) => p['downloaded'] == true && p['indexed'] == true)) {
        note = '没有可用的本地索引。请查看数据包清单，核对下载和索引状态。';
      } else {
        note = count == 0 ? '已检索，未找到匹配结果。' : '命中 $count 条';
        if (rows is List && count is int && count > rows.length) note += ' · 显示前 ${rows.length} 条';
      }
      setState(() {
        if (uri.path == '/api/rod/search') _rodQuery = query;
        _toolResult.addAll(result);
        status = _toolNote = note;
      });
    } catch (e) {
      _toolFailure(request, '$source 失败 · $e');
    }
  }

  Future<void> _runRruff({bool export = false}) async {
    final query = _rruffCtrl.text.trim();
    if (query.isEmpty) {
      _fail('请填写 RRUFF 矿物名。');
      return;
    }
    await _runSearchUrl(rruffCall(query, export: export).url);
  }

  /// 分峰拟合结果表：/api/fit 返回每个峰的 center/height/fwhm 及各自的误差。
  /// 之前这些数字全挤在一串 JSON 里，用户读不到"第 2 个峰多宽、误差多大"。
  Widget _fitTable(List<dynamic> peaks) {
    final rows = peaks.whereType<Map>().toList();
    if (rows.isEmpty) {
      return Padding(
        padding: const EdgeInsets.all(12),
        child: Text('拟合没有返回峰', style: TextStyle(fontSize: 11, color: tok.dim2)),
      );
    }
    String fmtNum(Map m, String k, [int d = 2]) {
      final v = m[k];
      if (v is num) return v.toStringAsFixed(d);
      return v == null ? '' : v.toString();
    }

    return SingleChildScrollView(
      padding: const EdgeInsets.all(8),
      child: SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        child: DataTable(
          headingRowHeight: 30,
          dataRowMinHeight: 24,
          dataRowMaxHeight: 26,
          columnSpacing: 16,
          headingTextStyle: TextStyle(
              fontSize: 10.5, color: tok.text, fontWeight: FontWeight.w600),
          dataTextStyle: TextStyle(fontSize: 10, color: tok.dim),
          columns: [
            const DataColumn(label: Text('#')),
            DataColumn(label: Text('峰位 · $_xUnit')),
            DataColumn(label: Text('±')),
            DataColumn(label: Text('高度')),
            DataColumn(label: Text('±')),
            DataColumn(label: Text('半高宽 · $_xUnit')),
            DataColumn(label: Text('±')),
          ],
          rows: [
            for (var i = 0; i < rows.length; i++)
              DataRow(cells: [
                DataCell(Text('${i + 1}')),
                DataCell(Text(fmtNum(rows[i], 'center'))),
                DataCell(Text(fmtNum(rows[i], 'center_err'))),
                DataCell(Text(fmtNum(rows[i], 'height'))),
                DataCell(Text(fmtNum(rows[i], 'height_err'))),
                DataCell(Text(fmtNum(rows[i], 'fwhm'))),
                DataCell(Text(fmtNum(rows[i], 'fwhm_err'))),
              ]),
          ],
        ),
      ),
    );
  }

  /// 鉴定候选表：/api/tool?name=identify 返回 candidates 列表。
  /// 之前整段结果只丢进 SelectableText，用户看不到"前 8 名各得多少分"。
  Widget _candidatesTable(List<dynamic> cands) {
    final rows = cands.whereType<Map>().toList();
    if (rows.isEmpty) {
      return Padding(
        padding: const EdgeInsets.all(12),
        child: Text('没有候选', style: TextStyle(fontSize: 11, color: tok.dim2)),
      );
    }
    return SingleChildScrollView(
      padding: const EdgeInsets.all(8),
      child: DataTable(
        headingRowHeight: 30,
        dataRowMinHeight: 24,
        dataRowMaxHeight: 26,
        columnSpacing: 18,
        headingTextStyle:
            TextStyle(fontSize: 10.5, color: tok.text, fontWeight: FontWeight.w600),
        dataTextStyle: TextStyle(fontSize: 10, color: tok.dim),
        columns: const [
          DataColumn(label: Text('名称')),
          DataColumn(label: Text('化学式')),
          DataColumn(label: Text('匹配数')),
          DataColumn(label: Text('分数')),
        ],
        rows: [
          for (final c in rows)
            DataRow(cells: [
              DataCell(Text((c['name'] ?? '').toString())),
              DataCell(Text((c['chemistry'] ?? '').toString())),
              DataCell(Text((c['matched'] ?? '').toString())),
              DataCell(Text(((c['score'] as num?) ?? 0).toStringAsFixed(3))),
            ]),
        ],
      ),
    );
  }

  /// 表格接口只返回文本，在结果面板提供原文，便于直接复制。
  Future<void> _exportTable(ExportAction action) async {
    final path = active;
    if (path == null || path.isEmpty) {
      setState(() => status = '先选择表格文件');
      return;
    }
    final request = _beginTool('${action.label} · 复制文本', [path]);
    try {
      final r = await api.getJson('${action.withInput(path)}$_expectedCurve');
      if (!mounted || active != path || request != _toolId) return;
      setState(() {
        _toolResult['表格导出'] = r['text'];
        status = _toolNote = '${action.label} · ${r['rows']} 行（最多前 80 行），可选中复制';
      });
    } catch (e) {
      _toolFailure(request, '表格导出失败 · $e');
    }
  }

  /// Present current CIF geometry first. The standalone designer starts empty
  /// and is deliberately reachable only from the explicit design action.
  Future<void> _openCurrentCrystal() async {
    if(_nativeTools&&!_openingCrystal)await _openCrystalWalk();
  }
  Future<void> _openCrystalWalk() async {
    if (_openingCrystal) return;
    _openingCrystal = true;
    try {
      while (mounted) {
        final source = _structurePath;
        final name = cifName;
        if (name != null && _geom3 == null) await _loadGeometry3();
        if (!mounted || source != _structurePath || name != cifName) return;
        final model = _geom3;
        if(_nativeTools&&name!=null&&source!=null&&model!=null&&_geometryPayload!=null){
          final origin=_projectOrigin?['active']==source?_projectOrigin:null;
          final key=ToolWindowKey('crystal',origin?['originProject']??'local',
            origin?['originAsset']??source,jsonEncode([origin?['originHash'],model.viewId,source]));
          try{
            await _windows.launch(api,key,['三维测量',origin?['originName']??'未归档',name,source].join(' · '),
              {'name':name,'geometry':_geometryPayload,'dark':tok==Tok.dark},(_){});
            return;
          }catch(e){
            if(!mounted||source!=_structurePath)return;
            _notify('独立窗口无法打开，已改为当前窗口查看。$e');
          }
        }
        final retry = await showDialog<bool>(
          context: context,
          builder: (c) => CrystalViewer(
            tok: tok, name: name, model: model, sites: _siteRows,
            measure: _measure, error: _geometryProblem,
            exeDir: File(Platform.resolvedExecutable).parent.path,
            onPick: (index) {
              if (mounted && identical(model,_geom3)) _pickAtom(index);
            },
            onClear: _clearMeasurement,
          ),
        );
        if (retry != true || !mounted) return;
        if (name == null) {
          await importCif();
          if (!mounted || cifName == null) return;
        }
      }
    } finally {
      _openingCrystal = false;
    }
  }

  /// 2D 分子编辑器：画完把 MOL 块发给后端换成 SMILES。
  Future<void> _openMolEditor() async {
    final key = GlobalKey<MolEditorState>();
    await showDialog<void>(
      context: context,
      builder: (c) => Dialog(
        insetPadding: const EdgeInsets.all(18),
        child: SizedBox(
          width: 760,
          height: 620,
          child: Column(
            children: [
              Container(
                height: 32,
                padding: const EdgeInsets.symmetric(horizontal: 10),
                decoration: BoxDecoration(
                  color: tok.panel2,
                  border: Border(bottom: BorderSide(color: tok.line)),
                ),
                child: Row(children: [
                  Text('画分子',
                      style: TextStyle(
                          fontSize: 11.5,
                          color: tok.text,
                          fontWeight: FontWeight.w600)),
                  const Spacer(),
                  _actionBtn('生成 SMILES', () async {
                    final st = key.currentState;
                    if (st == null || st.graph.isEmpty) {
                      setState(() => status = '画布还是空的');
                      return;
                    }
                    try {
                      final r = await api.postJson('/api/mol',
                          {'mol': st.graph.toMolBlock()}) as Map<String, dynamic>;
                      final smi = (r['smiles'] ?? '').toString();
                      setState(() {
                        _smiCtrl.text = smi;
                        status = 'SMILES：' + smi +
                            ((r['formula'] == null) ? '' : ' · ' + r['formula'].toString());
                      });
                      if (c.mounted) Navigator.pop(c);
                    } catch (e) {
                      setState(() => status = '生成 SMILES 失败：' + e.toString());
                    }
                  }),
                  const SizedBox(width: 6),
                  _actionBtn('关闭', () => Navigator.pop(c)),
                ]),
              ),
              Expanded(child: MolEditor(key: key)),
            ],
          ),
        ),
      ),
    );
  }

  Future<void> _genMolecule(String style) async {
    final smi = _smiCtrl.text.trim();
    if (smi.isEmpty) {
      setState(() => status = '先填一个 SMILES');
      return;
    }
    if (tab != 2 || _research) _switchTab(2);
    final request = ++_moleculeId;
    setState(() {
      _moleculePng = null;
      _moleculeInfo = '';
      status = '生成分子图…';
    });
    try {
      final r = await api.getJson('/api/molecule?smiles=' +
          Uri.encodeComponent(smi) +
          '&style=' +
          style) as Map<String, dynamic>;
      if (!mounted || request != _moleculeId || tab != 2 || _smiCtrl.text.trim() != smi) return;
      setState(() {
        _moleculePng = base64Decode(r['png_b64'] as String);
        _moleculeInfo = (r['formula'] ?? '').toString() +
            ' · MW ' +
            (r['mw'] ?? '').toString() +
            ' · ' +
            (r['atoms'] ?? 0).toString() +
            ' 原子';
        status = '分子图已生成：' + _moleculeInfo;
      });
    } catch (e) {
      if (mounted && request == _moleculeId) _fail('生成失败 · $e');
    }
  }

  Future<void> _showSheet() async {
    final path = active;
    if (path == null) {
      _fail('请先选择一个表格文件。');
      return;
    }
    final request = _beginTool('工作表预览 · 最多前 80 行', [path]);
    try {
      final url = ToolCall('/api/table', {'path': path, 'expected': path, 'rows': '80'}).url;
      final r = await api.getJson(url);
      if (!mounted || request != _toolId || path != active) return;
      final rows = (r['rows'] as List?) ?? <dynamic>[];
      setState(() {
        _toolResult['工作表'] = {'header': r['header'], 'rows': rows, 'shown': r['shown']};
        _toolNote = '工作表 · ${rows.length} 行';
      });
    } catch (e) {
      _toolFailure(request, '表格失败 · $e');
    }
  }

  Future<void> _fetchAtomInfo(int index) async {
    final request = ++_atomRequest;
    final source = cifName;
    try {
      final r = await api.getJson('/api/structure/pick?index=$index${_geom3?.viewQuery??""}') as Map<String, dynamic>;
      if (!mounted || request != _atomRequest || source != cifName ||
          editSel != index || r['index'] != index) return;
      setState(() {
        _selectedSite = r;
        final f = (r['frac'] as List?) ?? <dynamic>[];
        if (f.length >= 3) {
          _fxCtrl.text = f[0].toString();
          _fyCtrl.text = f[1].toString();
          _fzCtrl.text = f[2].toString();
        }
        if (r['element'] != null) _elCtrl.text = r['element'].toString();
      });
    } catch (e) {
      if (!mounted || request != _atomRequest || source != cifName || editSel != index) return;
      setState(() => status = '读取原子信息失败：' + e.toString());
    }
  }

  Future<void> _applyEdit(String op, Map<String, dynamic> payload,
      {String url = '/api/structure/edit'}) async {
    try {
      final body = editBody(
        op,
        index: payload['index'] as int?,
        element: payload['element'] as String?,
        x: (payload['x'] as num?)?.toDouble(),
        y: (payload['y'] as num?)?.toDouble(),
        z: (payload['z'] as num?)?.toDouble(),
        a: (payload['a'] as int?) ?? 1,
        b: (payload['b'] as int?) ?? 1,
        c: (payload['c'] as int?) ?? 1,
        w: structW,
        h: structH,
      );
      await api.postJson(url, body);
      setState(_invalidateStructure);
      await _loadGeometry3();
      if (_geom3 == null && !_fallbackTried) await loadStructureMeta(_lastCanvasSize?.width ?? 900,
          _lastCanvasSize?.height ?? 640);
      setState(() => status = '已应用：' + op);
    } catch (e) {
      setState(() => status = '编辑失败：' + e.toString());
    }
  }

  Future<void> _undoEdit() async {
    try {
      await api.postJson('/api/structure/undo', {});
      setState(_invalidateStructure);
      await _loadGeometry3();
      if (_geom3 == null && !_fallbackTried) await loadStructureMeta(_lastCanvasSize?.width ?? 900,
          _lastCanvasSize?.height ?? 640);
      setState(() => status = '已撤销');
    } catch (e) {
      setState(() => status = '撤销失败：' + e.toString());
    }
  }

  Future<void> _redoEdit() async {
    try {
      await api.postJson('/api/structure/redo', {});
      setState(_invalidateStructure);
      await _loadGeometry3();
      if (_geom3 == null && !_fallbackTried) await loadStructureMeta(_lastCanvasSize?.width ?? 900,
          _lastCanvasSize?.height ?? 640);
      setState(() => status = '已重做');
    } catch (e) {
      setState(() => status = '重做失败：' + e.toString());
    }
  }

  Future<void> _exportStruct(String fmt) async {
    try {
      final r = await api.getJson('/api/structure/export?fmt=' +
          fmt + '&save=1&name=edited') as Map<String, dynamic>;
      setState(() => status = '已导出：' + (r['saved'] ?? '').toString());
    } catch (e) {
      if (mounted) setState(() => status = exportFailure(e, '导出失败：'));
    }
  }

  Future<void> exportAnim() async {
    setState(() => status = '正在生成旋转图（16 帧）…');
    try {
      final j = await api.getJson(
              '/api/structure/anim?w=560&h=460&frames=16&pitch=16')
          as Map<String, dynamic>;
      setState(() => status = '旋转图已保存：' + (j['path'] ?? '').toString());
    } catch (e) {
      if (e is ExportCancelled) {
        if (mounted) setState(() => status = e.toString());
      } else {
        _fail('旋转图失败：' + e.toString());
      }
    }
  }

  Future<void> exportPanels() async {
    if (cifName == null || cifName!.isEmpty) {
      setState(() => status = '先导入一个 CIF');
      return;
    }
    setState(() => status = '生成多面板图（Small / Large cluster）…');
    try {
      final j = await api.getJson(
              '/api/structure/panels?w=1600&h=800&element=Si&shells=2')
          as Map<String, dynamic>;
      setState(() => status =
          '多面板图已保存：' + (j['path'] ?? '').toString());
    } catch (e) {
      if (e is ExportCancelled) {
        if (mounted) setState(() => status = e.toString());
      } else {
        _fail('多面板图失败：' + e.toString());
      }
    }
  }

  final _crystalCanvas=GlobalKey();
  Future<void> _saveCurrentView()async{
    try{
      final path=await saveCrystalSnapshot(_crystalCanvas);
      _notify('当前视角已保存 · $path');
    }catch(e){_notify(exportFailure(e,'另存失败，请重选位置 · '));}
  }
  Future<void> exportFigure() async {
    if (cifName == null || cifName!.isEmpty) {
      setState(() => status = '先导入一个 CIF');
      return;
    }
    setState(() => status = '渲染出版图（2400×1800）…');
    try {
      final j = await api.getJson('/api/structure/figure?w=2400&h=1800')
          as Map<String, dynamic>;
      setState(() => status = '出版图已保存：' + (j['path'] ?? '').toString());
    } catch (e) {
      if (mounted) setState(() => status = exportFailure(e, '导出失败：'));
    }
  }

  void _pickAtom(int index) {
    final g = _geom3;
    if (index < 0 || (g != null && index >= g.atoms.length)) return;
    final removing = pickedAtomIdx.contains(index);
    final nextSite = removing
        ? pickedAtomIdx.where((n) => n != index).lastOrNull : index;
    editSel = nextSite;
    _selectedSite = null;
    _atomRequest++;
    unawaited(_measure.pick(index, g));
    if (nextSite != null) unawaited(_fetchAtomInfo(nextSite));
  }

  /// SMILES → 可交互三维（对照 chemistry.ink/mol 的用法）。
  /// 拖拽旋转、滚轮缩放，点原子测距/键角/扭转角。
  Future<void> _openMolecule3d() async {
    final smi = _smiCtrl.text.trim();
    if (smi.isEmpty) {
      _fail('先填一个 SMILES');
      return;
    }
    setState(() => status = '正在生成三维构象…');
    try {
      final j = await api.getJson(
              '/api/molecule/geometry?smiles=' + Uri.encodeQueryComponent(smi))
          as Map<String, dynamic>;
      final g = StructGeometry.fromJson(j);
      if (g.isEmpty) throw StateError('没有原子');
      setState(() => status =
          '三维构象已生成：' + g.atoms.length.toString() + ' 个原子（拖拽旋转，点原子测量）');
      if (!mounted) return;
      await showDialog<void>(
        context: context,
        builder: (c) => Molecule3dDialog(
          geometry: g,
          title: smi.length > 46 ? smi.substring(0, 46) + '…' : smi,
          tok: tok,
        ),
      );
      setState(() => status = '三维：' + g.atoms.length.toString() + ' 个原子');
    } catch (e) {
      _fail('三维生成失败：' + e.toString());
    }
  }

  Widget _structureCanvas() {
    // 有本地几何就直接画（拖动零延迟）；没有才退回后端 PNG
    if (_geom3 == null && !_geometryTried && cifName != null) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && !_geometryTried && _geom3 == null && cifName != null) _loadGeometry3();
      });
    }
    final g3 = _geom3;
    if (g3 != null && !g3.isEmpty) {
      return Padding(
        padding: const EdgeInsets.all(6),
        child: Column(children: [
          Expanded(child: RepaintBoundary(key:_crystalCanvas,
          child: ColoredBox(color:tok.canvas,child:StatefulBuilder(
            builder: (context, redraw) => Struct3View(
              geometry: g3,
              camera: _cam3,
              selected: {
                if (editSel != null) editSel!,
                ...pickedAtomIdx,
              },
              order: pickedAtomIdx,
              showCell: _showCrystalCell,
              showAxes: _showCrystalAxes,
              onPick: _pickAtom,
              // Only the viewport depends on the camera. Keep the project
              // tree and the full site list out of each drag frame.
              onDrag: (dx, dy) => redraw(() => _cam3.drag(dx, dy)),
              onWheel: (dy) => redraw(() => _cam3.wheel(dy)),
              onReset: () => redraw(_cam3.reset),
              style: _structStyle,
            ),
          )),
        )),
        CrystalMeasureBar(measure: _measure, tok: tok, onClear: _clearMeasurement,
            onUndo: () { if (pickedAtomIdx.isNotEmpty) _pickAtom(pickedAtomIdx.last); }),
        ]),
      );
    }
    if (structPng == null) {
      if (cifName == null) {
        return Center(child: FilledButton.icon(onPressed: importCif, icon: const Icon(Icons.file_open_outlined), label: const Text('导入 CIF')));
      }
      if (_geometryTried && !_geometryPending && _fallbackTried) {
        return Center(child: TextButton(onPressed: _loadGeometry3, child: const Text('重新载入结构')));
      }
      final box = _lastCanvasSize ?? const Size(1200, 700);
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && structPng == null && _geom3 == null && _geometryTried && !_geometryPending && !_fallbackTried) {
          loadStructureMeta(box.width, box.height);
        }
      });
      return Center(
        child: Text('加载结构…', style: TextStyle(fontSize: 11, color: tok.dim2)),
      );
    }
    return LayoutBuilder(builder: (c, cons) {
      final iw = structW.toDouble(), ih = structH.toDouble();
      final s = (cons.maxWidth / iw < cons.maxHeight / ih)
          ? cons.maxWidth / iw
          : cons.maxHeight / ih;
      final w = iw * s, h = ih * s;
      final dx = (cons.maxWidth - w) / 2, dy = (cons.maxHeight - h) / 2;
      return GestureDetector(
        // 拖动 = 旋转（此前结构页只有点选，没有旋转 —— 用户实测"拖不动"）
        onPanUpdate: (d) {
          _viewAngles.applyDrag(d.delta.dx, d.delta.dy);
          _scheduleStructureRefresh(quick: true); // 拖动中先看低分辨率
        },
        onPanEnd: (_) {
          _scheduleStructureRefresh(); // 松手补一张全尺寸
        },
        onPanCancel: () {
          _scheduleStructureRefresh();
        },
        onDoubleTap: () {
          _viewAngles.reset();
          _scheduleStructureRefresh();
        },
        child: Listener(
          onPointerSignal: (e) {
            if (e is PointerScrollEvent) {
              _viewAngles.applyWheel(e.scrollDelta.dy);
              _scheduleStructureRefresh();
            }
          },
          child: GestureDetector(
            onTapUp: (d) {
          final c = toImageCoords(d.localPosition.dx, d.localPosition.dy,
              scale: s, dx: dx, dy: dy);
          final hit = pickAtomInImage(
            [
              for (final a in structAtoms)
                HitAtom(
                  a['i'] as int,
                  (a['x'] as num).toDouble(),
                  (a['y'] as num).toDouble(),
                  (a['r'] as num).toDouble(),
                ),
            ],
            c.x,
            c.y,
          );
          if (hit != null) {
            _pickAtom(hit);
          }
        },
        child: Stack(children: [
          Positioned(
            left: dx,
            top: dy,
            width: w,
            height: h,
            child: Image.memory(structPng!, fit: BoxFit.fill, gaplessPlayback: true),
          ),
          for (final idx in pickedAtomIdx)
            for (final a in structAtoms.where((e) => e['i'] == idx))
              Positioned(
                left: dx + (a['x'] as num) * s - 9,
                top: dy + (a['y'] as num) * s - 9,
                child: IgnorePointer(
                  child: Container(
                    width: 18,
                    height: 18,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      border: Border.all(color: const Color(0xFFFFC107), width: 2),
                    ),
                  ),
                ),
              ),
        ]),
          ),
        ),
      );
    });
  }

  Widget _altCanvas() {
    return Padding(
      padding: const EdgeInsets.all(6),
      child: FutureBuilder<Uint8List?>(
        future: _alt,
        builder: (c, snap) {
          if (snap.connectionState != ConnectionState.done) {
            return Center(
              child: Text('加载中…', style: TextStyle(fontSize: 11, color: tok.dim2)),
            );
          }
          if (snap.data == null) {
            final msg = _altErr.isEmpty
                ? '加载失败'
                : (_altErr.contains('no cif')
                    ? '还没有导入 CIF —— 点右栏「导入 CIF…」选一个 .cif 文件'
                    : _altErr);
            return Center(
              child: Text(msg,
                  style: TextStyle(fontSize: 11.5, color: tok.dim2)),
            );
          }
          return Image.memory(snap.data!, fit: BoxFit.contain, gaplessPlayback: true);
        },
      ),
    );
  }

  Widget _canvas() {
    if (_moleculePng != null && tab == 2) {
      return Column(children: [
        Row(children: [
          const SizedBox(width: 8),
          Expanded(child: Text('分子图 · $_moleculeInfo', overflow: TextOverflow.ellipsis)),
          TextButton.icon(onPressed: () => setState(_leaveQuickView),
              icon: const Icon(Icons.close, size: 16), label: const Text('返回光谱图')),
        ]),
        Expanded(child: InteractiveViewer(
          key: ValueKey(_moleculeId),
          child: Center(child: Image.memory(_moleculePng!)),
        )),
      ]);
    }
    if (opView && _alt != null) {
      return _altCanvas();
    }
    // 结构页（三维 / XRD 模拟 / 比对之外）走可点选原子的专用画布
    if (tab == 1 && !xrdView && !cmpView) {
      return _structureCanvas();
    }
    if (tab == 1 || (tab == 2 && chartType > 0 && active != null)) {
      if (_alt == null) {
        final box = _lastCanvasSize ?? const Size(1200, 700);
        _refreshAlt(box.width, box.height);
      }
      return _altCanvas();
    }
    if (active == null) {
      return Center(
        child: SingleChildScrollView(child: Column(mainAxisSize: MainAxisSize.min, children: [
          Text('还没有载入光谱\n① 点右上「添加文件」  ② 在左侧选中一条谱',
            textAlign: TextAlign.center,
            style: TextStyle(fontSize: 12, color: tok.dim2, height: 1.9)),
          const SizedBox(height: 18),
          LearningWelcome(open:(track)=>_learning(track:track),manual:showManual),
          const SizedBox(height:18),
          const Text('合成数据教学 · 开始或继续'),
          Wrap(alignment: WrapAlignment.center, spacing: 8, runSpacing: 6, children: [
            for (final entry in tutorialTitles.entries)
              OutlinedButton(
                onPressed: () => _projectDialog(null, tutorialKind: entry.key),
                child: Text(entry.value)),
          ]),
        ])),
      );
    }
    return Padding(
      padding: const EdgeInsets.all(6),
      child: LayoutBuilder(builder: (ctx, c) {
        final box = Size(c.maxWidth, c.maxHeight);
        final prevBox = _lastCanvasSize;
        _lastCanvasSize = box;
        if (_prev == null ||
            prevBox == null ||
            (prevBox.width - box.width).abs() > 40 ||
            (prevBox.height - box.height).abs() > 40) {
          _prev = null;
          _refreshPreview(w: box.width, h: box.height);
        }
        return Listener(
          onPointerSignal: (e) {
            if (e is PointerScrollEvent) {
              _zoomAt(e.localPosition, e.scrollDelta.dy > 0 ? 1.25 : 0.8);
            }
          },
          child: GestureDetector(
            onPanStart: (d) {
              panMode = HardwareKeyboard.instance.isShiftPressed;
              setState(() {
                dragStart = d.localPosition;
                dragCur = d.localPosition;
              });
            },
            onPanUpdate: (d) {
              setState(() => dragCur = d.localPosition);
            },
            onPanEnd: (_) => _endDrag(),
            child: Stack(
              fit: StackFit.expand,
              children: [
                FutureBuilder<Preview?>(
                  future: _prev,
                  builder: (c2, snap) {
                    if (snap.hasError || (snap.connectionState ==
                                ConnectionState.done &&
                            snap.data == null &&
                            _prevErr.isNotEmpty)) {
                      return Center(
                        child: Text('预览失败：' + _prevErr,
                            style: TextStyle(fontSize: 11, color: tok.dim2)),
                      );
                    }
                    if (fitView && fitPng != null) {
                      return Image.memory(fitPng!, fit: BoxFit.contain,
                          gaplessPlayback: true);
                    }
                    if (snap.connectionState != ConnectionState.done || !snap.hasData) {
                      return Center(
                        child: Text('渲染中…',
                            style: TextStyle(fontSize: 11, color: tok.dim2)),
                      );
                    }
                    return Image.memory(snap.data!.png, fit: BoxFit.contain,
                        gaplessPlayback: true);
                  },
                ),
                if (dragStart != null && dragCur != null && !panMode)
                  Positioned(
                    left: (dragStart!.dx < dragCur!.dx ? dragStart!.dx : dragCur!.dx),
                    top: (dragStart!.dy < dragCur!.dy ? dragStart!.dy : dragCur!.dy),
                    width: (dragStart!.dx - dragCur!.dx).abs(),
                    height: (dragStart!.dy - dragCur!.dy).abs(),
                    child: IgnorePointer(
                      child: Container(
                        decoration: BoxDecoration(
                          color: tok.accent.withValues(alpha: 0.10),
                          border: Border.all(color: tok.accent, width: 1),
                        ),
                      ),
                    ),
                  ),
                Positioned(
                  left: 8,
                  bottom: 8,
                  child: Text(
                    (sel == null ? '滚轮缩放 · Shift 拖动平移 · 拖出选区 · $_xUnit'
                        : '选区 ${measurementText(sel!.first)} – ${measurementText(sel!.last)} $_xUnit') +
                        (view == null ? '' : ' · 已缩放'),
                    style: TextStyle(fontSize: 10, color: tok.dim2),
                  ),
                ),
              ],
            ),
          ),
        );
      }),
    );
  }

  Widget _peaksTable({VoidCallback? onChanged}) {
    return Container(
      decoration: BoxDecoration(
        color: tok.panel,
        border: Border(top: BorderSide(color: tok.line)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Container(
            height: 26,
            padding: const EdgeInsets.symmetric(horizontal: 10),
            decoration: BoxDecoration(
              color: tok.panel2,
              border: Border(bottom: BorderSide(color: tok.line)),
            ),
            child: Row(
              children: [
                for (final t in const ['峰表', '数据表'])
                  InkWell(
                    onTap: () async {
                      setState(() => bottomTab = t);
                      onChanged?.call();
                      if (t == '数据表' && _tableOwner != active && !_readingTable) {
                        await loadTable();
                        if (mounted) onChanged?.call();
                      }
                    },
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                      decoration: BoxDecoration(
                        border: Border(
                          bottom: BorderSide(
                              color: bottomTab == t ? tok.accent : Colors.transparent,
                              width: 2),
                        ),
                      ),
                      child: Text(t,
                          style: TextStyle(
                              fontSize: 10.5,
                              color: bottomTab == t ? tok.accent : tok.dim,
                              fontWeight: FontWeight.w600)),
                    ),
                  ),
                Expanded(child: Text(
                    bottomTab == '峰表'
                        ? (_peakError.isEmpty ? '${peaks.length} 个峰 · $_axisText' : '找峰未完成')
                        : '${tableRows.length} 行 · 最多显示前 500 行',
                    maxLines: 1, overflow: TextOverflow.ellipsis, textAlign: TextAlign.right,
                    style: TextStyle(fontSize: 10, color: tok.dim2))),
              ],
            ),
          ),
          Expanded(
            child: bottomTab == '峰表'
                ? _peakError.isNotEmpty ? Center(child: Text(_peakError))
                  : SingleChildScrollView(child: SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: DataTable(
                      headingRowHeight: 26,
                      dataRowMinHeight: 22,
                      dataRowMaxHeight: 24,
                      horizontalMargin: 12,
                      columnSpacing: 24,
                      headingTextStyle: TextStyle(fontSize: 9.5, color: tok.dim),
                      dataTextStyle: TextStyle(fontSize: 10.5, color: tok.text),
                      columns: [
                        const DataColumn(label: Text('#'), numeric: true),
                        DataColumn(label: Text('峰位 · $_xUnit'), numeric: true),
                        DataColumn(label: Text('相对强度'), numeric: true),
                      ],
                      rows: [
                        for (var i = 0; i < peaks.length; i++)
                          DataRow(cells: [
                            DataCell(Text((i + 1).toString())),
                            DataCell(Text(measurementText(peaks[i]['x']))),
                            DataCell(Text(measurementText(peaks[i]['rel'], digits: 2))),
                          ]),
                      ],
                    ),
                  ))
                : (_tableOwner != active || tableRows.isEmpty || tableHead.isEmpty
                    ? Center(child: Text(_tableError.isNotEmpty ? _tableError :
                          active == null ? '先选一条谱' : _readingTable ? '正在载入数据…' : '没有可显示的行',
                          style: TextStyle(fontSize: 11, color: tok.dim2)))
                    : SingleChildScrollView(
                        scrollDirection: Axis.vertical,
                        child: SingleChildScrollView(
                          scrollDirection: Axis.horizontal,
                          child: DataTable(
                            headingRowHeight: 24,
                            dataRowMinHeight: 18,
                            dataRowMaxHeight: 20,
                            horizontalMargin: 10,
                            columnSpacing: 18,
                            headingTextStyle:
                                TextStyle(fontSize: 9, color: tok.dim),
                            dataTextStyle:
                                TextStyle(fontSize: 10, color: tok.text),
                            columns: [
                              for (var c = 0; c < tableHead.length; c++)
                                DataColumn(
                                    label: Text(tableHead[c]),
                                    numeric: c > 0),
                            ],
                            rows: [
                              for (final row in tableRows.take(500))
                                DataRow(cells: [
                                  for (var c = 0; c < tableHead.length; c++)
                                    DataCell(Text(c < row.length ? row[c] : '')),
                                ]),
                            ],
                          ),
                        ),
                      )),
          ),
        ],
      ),
    );
  }

  Widget _miniBtn(String label, VoidCallback onTap) {
    return InkWell(
      onTap: onTap,
      child: Container(
        width: 20,
        height: 20,
        alignment: Alignment.center,
        decoration: BoxDecoration(
          color: tok.panel,
          border: Border.all(color: tok.line),
          borderRadius: BorderRadius.circular(4),
        ),
        child: Text(label, style: TextStyle(fontSize: 12, color: tok.dim)),
      ),
    );
  }

  List<Map<String, Object>> _commands() {
    return [
      for(final entry in tasks.entries)
        {'t':entry.value.$1+' · '+entry.value.$2,'r':()=>_navigate(entry.key)},
      {'t': '语言与可选组件 · 首次启动向导 · Language and components · Setup', 'r': _setup},
      {'t': '样品与分析记录', 'r': _showProjects},
      {'t': '科研术语卡 · 归一化 峰面积 拟合误差 匹配分数 离线说明', 'r': () => showResearchTerms(context)},
      for (final entry in tutorialTitles.entries)
        {'t': '教学示例 · ${entry.value} · ${const {"raman":"拉曼光谱 寻峰 峰表","xrd":"晶体 衍射 粉末比对 合成谱","gem":"宝石学 相对密度 观察统计"}[entry.key]}',
         'r': () => _projectDialog(null, tutorialKind:entry.key)},
      {'t': '项目保护与迁移 · 增量快照 · 项目包', 'r': _protect},
      {'t': '数据目录', 'r': _chooseDataRoot},
      if (_research) ...[
        {'t': '导入数据 · 光谱、CIF 或表格', 'r': _importCurrent},
        {'t': '检索 · 矿物和参考峰', 'r': () => _switchTab(3)},
        {'t': '分析 · 光谱处理与批量任务', 'r': () => _switchTab(4)},
      ],
      // A project document and a tool file may refer to different samples.
      // Expose file operations only while their target is visible.
      if (!_research) ...[
      {'t': '绘图工作台', 'r': _openWorkbench},
      {'t': '打开工作表', 'r': _showSheet},
      {'t': '导入 CIF', 'r': importCif},
      {'t': 'XRD 模拟', 'r': _quickXrd},
      {'t': 'RRUFF 本地检索', 'r': _runRruff},
      {'t': 'ROD 在线检索', 'r': _searchRod},
      {'t': '添加文件', 'r': addFiles},
      {'t': '添加文件夹 / 数据包', 'r': addFolder},
      {'t': '标定曲线（定量）', 'r': runQuant},
      {'t': '未知鉴定（全库检索）', 'r': () => runTool('identify')},
      {'t': '批量鉴定', 'r': () => runTool('identify_batch')},
      {'t': '配对比较', 'r': () => runTool('pair')},
      {'t': '批量配对', 'r': () => runTool('pair_batch')},
      {'t': '峰位检索（参考峰表）', 'r': runPeakSearch},
      {'t': '聚类分析', 'r': () => runTool('cluster')},
      {'t': '二维成像热图', 'r': () => runTool('map')},
      {'t': '多谱叠加', 'r': () => runTool('overlay')},
      {'t': '拼版 A/B/C', 'r': () => runTool('grid')},
      {'t': '平均光谱', 'r': () => runOp('average')},
      {'t': '相减 A−B', 'r': () => runOp('subtract')},
      {'t': '拼接', 'r': () => runOp('concat')},
      {'t': '相似度矩阵', 'r': () => runOp('similarity')},
      {'t': '谱段替换', 'r': runReplace},
      {'t': '峰拟合（选中峰）', 'r': runFit},
      {'t': '元素周期表（选元素给曲线配色）', 'r': () async {
          setState(() { _research = false; tab = 2; });
          final e = await _pickElementBig();
          if (e != null) _toggleElem(e);
        }},
      {'t': '清空元素配色', 'r': () async {
          setState(() => elemPicked.clear());
          _refreshPreview(
              w: _lastCanvasSize?.width ?? 1200,
              h: _lastCanvasSize?.height ?? 700);
        }},
      {'t': '配色：色盲友好 / 莫兰迪 / Nature', 'r': () async {
          const seq = ['okabe', 'morandi', 'npg', 'tableau', 'mono'];
          final i = seq.indexOf(advPalette);
          setState(() => advPalette = seq[(i + 1) % seq.length]);
          _refreshPreview(
              w: _lastCanvasSize?.width ?? 1200,
              h: _lastCanvasSize?.height ?? 700);
        }},
      {'t': '切换文件树分组（文件夹 / 格式）', 'r': () async {
          setState(() => treeMode = treeMode == 'folder' ? 'type' : 'folder');
        }},
      {'t': '导出出版图（多面体）', 'r': exportFigure},
      {'t': '导出多面板图 A/B/C/D', 'r': exportPanels},
      {'t': '导出旋转 GIF', 'r': exportAnim},
      {'t': '导出 PNG', 'r': () => doExport('png')},
      {'t': '导出 SVG', 'r': () => doExport('svg')},
      {'t': '导出 PDF', 'r': () => doExport('pdf')},
      {'t': '导出 CSV', 'r': () => doExport('csv')},
      {'t': '导出 Excel（带图表）', 'r': () => doExport('xlsx')},
      {'t': '导出峰表 CSV', 'r': () => doExport('peaks')},
      {'t': '生成 HTML 报告', 'r': makeReport},
      {'t': '开始批处理', 'r': startBatch},
      {'t': '查矿物信息库', 'r': searchMineral},
      ],
      {'t':'科研助手 · 查功能与参数','r':_researchAssistant},
      {'t':'学习中心 · 互动课程 · 新手引导','r':_learning},
      {'t': '使用说明书', 'r': showManual},
      {'t': '环境自检（数据目录/库/可写）', 'r': showHealth},
      {'t': '检查更新 · 下载新版本 · 安装包与绿色包', 'r': _showUpdates},
      if (!_research) {'t': '最近打开', 'r': showRecent},
      {'t': '打开数据文件夹', 'r': () async {
        try {
          await api.getJson('/api/openfolder?which=data');
        } catch (_) {}
      }},
      {'t': '切换主题（浅/深）', 'r': _toggleTheme},
      {'t': '切换到「结构」页', 'r': () => _switchTab(1)},
      {'t': '切换到「绘图」页', 'r': () => _switchTab(2)},
      {'t': '切换到「文件」页', 'r': () => _switchTab(0)},
    ];
  }

  void _switchTab(int i) {
    if(_research||tab!=i)_leaveQuickView();
    _stage=const [0,2,3,2,2][i];
    _research = false;
    setState(() {
      tab = i;
      _prev = null;
      _alt = null;
      opView = false;
      seq++;
    });
    if (i == 0 || i == 2) {
      _refreshPreview(w: _lastCanvasSize?.width ?? 1200, h: _lastCanvasSize?.height ?? 700);
    }
  }

  Future<void> openPalette() async {
    cmdQ.clear();
    if (!mounted) return;
    final chosen = await showDialog<Map<String, Object>>(
      context: context,
      builder: (c) => _PaletteDialog(
        tok: tok,
        controller: cmdQ,
        english:_english,
        items: _commands().map((item){
          final label=item['t'] as String;
          final name=_tr(label);
          return name==label?item:<String,Object>{...item,'t':'$name · $label'};
        }).toList(),
      ),
    );
    if (chosen != null) {
      (chosen['r'] as void Function())();
    }
  }

  Widget _advCheck(String label, bool value, ValueChanged<bool> onChanged) {
    return Row(children: [
      SizedBox(
        width: 16,
        height: 16,
        child: Checkbox(
          value: value,
          onChanged: (v) => onChanged(v ?? false),
          materialTapTargetSize: MaterialTapTargetSize.shrinkWrap,
        ),
      ),
      const SizedBox(width: 4),
      Text(label, style: TextStyle(fontSize: 10, color: tok.dim2)),
    ]);
  }

  Widget _advSelect(String label, String value, List<List<String>> items,
      ValueChanged<String> onChanged) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 3),
      child: Row(children: [
        SizedBox(
          width: 58,
          child: Text(label, style: TextStyle(fontSize: 10, color: tok.dim2)),
        ),
        Expanded(
          child: SizedBox(
            height: 24,
            child: DropdownButtonHideUnderline(
              child: DropdownButton<String>(
                value: value,
                isDense: true,
                isExpanded: true,
                dropdownColor: tok.panel2,
                style: TextStyle(fontSize: 10.5, color: tok.text),
                items: [
                  for (final it in items)
                    DropdownMenuItem<String>(
                      value: it[0],
                      child: Text(it[1],
                          style: TextStyle(fontSize: 10.5, color: tok.text)),
                    ),
                ],
                onChanged: (v) {
                  if (v != null) onChanged(v);
                },
              ),
            ),
          ),
        ),
      ]),
    );
  }

  Widget _advField(String label, TextEditingController c) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 3),
      child: Row(children: [
        SizedBox(
          width: 58,
          child: Text(label, style: TextStyle(fontSize: 10, color: tok.dim2)),
        ),
        Expanded(
          child: SizedBox(
            height: 22,
            child: TextField(
              controller: c,
              style: TextStyle(fontSize: 10.5, color: tok.text),
              decoration: InputDecoration(
                isDense: true,
                contentPadding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                border: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(4),
                  borderSide: BorderSide(color: tok.line),
                ),
              ),
            ),
          ),
        ),
      ]),
    );
  }

  Future<void> showHealth() async {
    try {
      final h = await api.getJson('/api/health') as Map<String, dynamic>;
      setState(() => serverDown = false);
      if (!mounted) return;
      final rows = <String, String>{
        '版本': (h['version'] ?? '').toString() +
            (h['frozen'] == true ? '（打包版）' : '（源码运行）'),
        '后端': apiBase,
        '数据目录': (h['data_root'] ?? '').toString(),
        '可写': h['writable'] == true ? '是' : '否 —— 换一个可写目录',
        '参考谱库': (h['refs'] ?? 0).toString() + ' 条',
        'RRUFF 数据包': (h['rruff'] ?? 0).toString() + ' 个',
        '结构库 CIF': (h['cif'] ?? 0).toString() + ' 个',
        '当前文件': (h['active'] ?? '无').toString(),
        '文件总数': (h['files'] ?? 0).toString(),
        '导出目录': (h['export_dir'] ?? '').toString(),
        '报告目录': (h['report_dir'] ?? '').toString(),
      };
      await showDialog<void>(
        context: context,
        builder: (c) => AlertDialog(
          backgroundColor: tok.panel,
          title: Text('环境自检', style: TextStyle(fontSize: 13, color: tok.text)),
          content: SizedBox(
            width: 620,
            child: SingleChildScrollView(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  for (final e in rows.entries)
                    Padding(
                      padding: const EdgeInsets.symmetric(vertical: 3),
                      child: Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          SizedBox(
                            width: 92,
                            child: Text(e.key,
                                style: TextStyle(fontSize: 11, color: tok.dim2)),
                          ),
                          Expanded(
                            child: SelectableText(e.value,
                                style: TextStyle(fontSize: 11, color: tok.text)),
                          ),
                        ],
                      ),
                    ),
                ],
              ),
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(c), child: const Text('关闭')),
          ],
        ),
      );
    } catch (e) {
      setState(() => status = '自检失败：' + e.toString());
    }
  }

  Future<void> showRecent() async {
    final owner = _library;
    try {
      final j = await api.getJson('/api/recent') as Map<String, dynamic>;
      if (!mounted || owner != _library) return;
      final items = (j['items'] as List? ?? <dynamic>[]).cast<String>();
      if (items.isEmpty) {
        _notify(_english ? 'No recently opened files in this data folder.'
            : '当前数据目录还没有最近打开的文件。');
        return;
      }
      final revision = j['revision'] as String;
      String basename(String p) => p.split(RegExp(r'[\\/]')).last;
      final picked = await showDialog<String>(
        context: context,
        builder: (c) => SimpleDialog(
          title: Text(_tr('最近打开'), style: TextStyle(fontSize: 12, color: tok.text)),
          children: [
            for (final p in items.take(15))
              SimpleDialogOption(
                onPressed: () => Navigator.pop(c, p),
                child: Text(items.where((other) => basename(other) == basename(p)).length > 1
                    ? p : basename(p), style: TextStyle(fontSize: 12, color: tok.text)),
              ),
          ],
        ),
      );
      if (picked != null && mounted && owner == _library) {
        await _addAndRefresh([picked], recentRevision: revision);
      }
    } catch (e) {
      if (mounted && owner == _library) {
        _fail((_english ? 'Could not reopen file · ' : '最近打开失败 · ') + e.toString());
      }
    }
  }

  Widget _chip(String label, bool on, VoidCallback onTap) {
    return InkWell(
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
        decoration: BoxDecoration(
          color: on ? tok.accentBg : tok.panel,
          border: Border.all(color: on ? tok.accent : tok.line),
          borderRadius: BorderRadius.circular(4),
        ),
        child: Text(label,
            style: TextStyle(fontSize: 10.5, color: on ? tok.accent : tok.dim)),
      ),
    );
  }

  Widget _actionBtn(String label, VoidCallback onTap, {bool enabled = true}) {
    return InkWell(
      onTap: enabled ? onTap : null,
      child: Container(
        height: 22,
        padding: const EdgeInsets.symmetric(horizontal: 10),
        alignment: Alignment.center,
        decoration: BoxDecoration(
          color: enabled ? tok.panel : tok.panel2,
          border: Border.all(color: tok.line),
          borderRadius: BorderRadius.circular(4),
        ),
        child: Text(label,
            style: TextStyle(fontSize: 10.5, color: enabled ? tok.dim : tok.dim2)),
      ),
    );
  }

  Widget _check(String label, bool value, ValueChanged<bool> onChanged) {
    return InkWell(
      onTap: () => onChanged(!value),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        Icon(value ? Icons.check_box : Icons.check_box_outline_blank,
            size: 13, color: value ? tok.accent : tok.dim2),
        const SizedBox(width: 3),
        Text(label, style: TextStyle(fontSize: 10, color: tok.dim)),
      ]),
    );
  }

  Widget _th(String s) => Padding(
        padding: const EdgeInsets.only(bottom: 2),
        child: Text(s, style: TextStyle(fontSize: 9, color: tok.dim2)),
      );

  Widget _td(String s) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 2),
        child: Text(s,
            style: TextStyle(fontSize: 10, color: tok.text),
            overflow: TextOverflow.ellipsis),
      );

  Widget _section(String title, List<Widget> children) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(11, 9, 11, 9),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(title,
              style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: tok.dim)),
          const SizedBox(height: 6),
          ...children,
        ],
      ),
    );
  }

  /// 普通提示：只更新状态栏。
  void _notify(String msg) {
    if (!mounted) return;
    setState(() => status = msg);
    if(_research&&msg.isNotEmpty){
      ScaffoldMessenger.maybeOf(context)?..hideCurrentSnackBar()..showSnackBar(SnackBar(content:Text(msg)));
    }
    if (_research) {
      ScaffoldMessenger.maybeOf(context)?.showSnackBar(SnackBar(content: Text(msg)));
    }
  }

  /// 出错：状态栏 + 底部 SnackBar（可选重试）。审查里最集中的问题是
  /// "错误只在状态栏一行小字，几秒后被别的消息冲掉"。
  void _fail(String msg, {VoidCallback? retry}) {
    if (!mounted) return;
    setState(() => status = msg);
    final short = msg.length > 120 ? msg.substring(0, 120) + '…' : msg;
    ScaffoldMessenger.maybeOf(context)?.showSnackBar(
      SnackBar(
        content: Text(short, style: const TextStyle(fontSize: 12)),
        duration: const Duration(seconds: 6),
        backgroundColor: const Color(0xFFB3261E),
        action: retry == null
            ? null
            : SnackBarAction(
                label: '重试',
                textColor: Colors.white,
                onPressed: retry,
              ),
      ),
    );
  }

  Widget _kv(String k, String v) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 4),
      child: Row(
        children: [
          SizedBox(width: 66, child: Text(k, style: TextStyle(fontSize: 10.5, color: tok.dim))),
          Expanded(
            child: Container(
              height: 22,
              padding: const EdgeInsets.symmetric(horizontal: 6),
              alignment: Alignment.centerLeft,
              decoration: BoxDecoration(
                color: tok.panel,
                border: Border.all(color: tok.line),
                borderRadius: BorderRadius.circular(4),
              ),
              child: Text(v, style: TextStyle(fontSize: 11, color: tok.text)),
            ),
          ),
        ],
      ),
    );
  }



  Widget _paramRow(String label, TextEditingController c, String hint) {
    return Row(children: [
      SizedBox(
        width: 74,
        child: Text(label, style: TextStyle(fontSize: 10, color: tok.dim2)),
      ),
      Expanded(
        child: TextField(
          controller: c,
          style: const TextStyle(fontSize: 11),
          decoration: InputDecoration(
              isDense: true,
              border: const OutlineInputBorder(),
              hintText: hint,
              hintStyle: const TextStyle(fontSize: 10)),
        ),
      ),
    ]);
  }

  Widget _stepBtn(String label, int Function() get, void Function(int) set) {
    return Padding(
      padding: const EdgeInsets.only(right: 4),
      child: InkWell(
        onTap: () => set((get() % 4) + 1),
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 3),
          decoration: BoxDecoration(
            color: tok.panel,
            border: Border.all(color: tok.line),
            borderRadius: BorderRadius.circular(4),
          ),
          child: Text(label + ' ' + get().toString(),
              style: TextStyle(fontSize: 10.5, color: tok.dim)),
        ),
      ),
    );
  }

  Widget _rightInspector() {
    return Material(
      color: tok.panel2,
      shape: Border(left: BorderSide(color: tok.line)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Container(
            padding: const EdgeInsets.fromLTRB(11, 8, 11, 8),
            decoration: BoxDecoration(
              color: tok.panel,
              border: Border(bottom: BorderSide(color: tok.line)),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('检查器 · ' + inspectorTitle(tab),
                    style: TextStyle(fontSize: 12.5, color: tok.text, fontWeight: FontWeight.w600)),
                const SizedBox(height: 2),
                if(_workspacePath!=null)
                  TextButton.icon(onPressed:_archiveCurrent,icon:const Icon(Icons.inventory_2_outlined,size:15),
                    label:Text(_archiveLabels[_workspacePath]=='未归档'?'未归档 · 保存到样品':'归档与来源'))
                else Text('当前对象：无',
                    style: TextStyle(fontSize: 10.5, color: tok.dim2)),
              ],
            ),
          ),
          Expanded(
            child: SingleChildScrollView(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [

                  if (tab == 1)
                    _section('结构来源', [
                      _kv('当前结构', cifName == null || cifName!.isEmpty
                          ? '未导入（点下方「导入 CIF…」）'
                          : cifName!),
                      _kv('实测谱', active == null ? '未选择' : leafName(active!)),
                      const SizedBox(height: 2),
                      Text('晶体与实测谱分别选择。比对前请核对两份文件和衍射角单位。',
                          style: TextStyle(fontSize: 11, color: tok.dim2)),
                    ]),
                  if (tab == 1 && _geom3 != null)
                    _section('晶胞参数', [
                      CrystalParameters(model:_geom3!, tok:tok),
                      const SizedBox(height: 6),
                      Wrap(spacing: 4, runSpacing: 4, children:[
                        _actionBtn(_showCrystalCell?'隐藏晶胞':'显示晶胞',
                            () => setState(()=>_showCrystalCell=!_showCrystalCell)),
                        _actionBtn(_showCrystalAxes?'隐藏晶轴':'显示晶轴',
                            () => setState(()=>_showCrystalAxes=!_showCrystalAxes)),
                        _actionBtn('复位视角', () => setState(_cam3.reset)),
                      ]),
                    ]),
                  if (tab == 1)
                    _section('显示样式', [
                      Wrap(spacing: 5, runSpacing: 5, children: [
                        for (final st in StructStyle.values)
                          _actionBtn(
                              st.label,
                              () => setState(() => _structStyle = st)),
                      ]),
                    ]),
                  if (tab == 1)
                    _section('导入 / 导出', [
                      _actionBtn('导入 CIF…', importCif),
                      _actionBtn('导出出版图', exportFigure),
                      _actionBtn('多面板图', exportPanels),
                      _actionBtn('旋转图', exportAnim),
                    ]),
                  if (tab == 1)
                    _section('编辑（点原子后操作）', [
                      if (_geom3 != null && _siteRows.isNotEmpty)
                        ExpansionTile(
                          tilePadding: EdgeInsets.zero,
                          title: Text('晶胞位点 · ${_siteRows.length} 个原子', style: const TextStyle(fontSize: 12)),
                          children: [SizedBox(height: 160, child: ListView.builder(
                            primary: false, itemCount: _siteRows.length,
                            itemBuilder: (context, i) {
                              final row = _siteRows[i];
                              return ListTile(
                                dense: true, selected: editSel == i, contentPadding: EdgeInsets.zero,
                                title: Text('${i+1} · ${row['label']}  对称操作 ${row['symmetry_op'] ?? '—'}'),
                                subtitle: Text((row['frac'] as List).map((v)=>(v as num).toStringAsFixed(4)).join('  ')),
                                onTap: () => _pickAtom(i));
                            }))],
                        ),
                      if (_selectedSite != null)
                        SelectableText(
                          "${_selectedSite!['label']} · 来源位点 ${_selectedSite!['source_site'] ?? '—'} · 对称操作 ${_selectedSite!['symmetry_op'] ?? '—'}"
                          "\n占位 ${_selectedSite!['source_values']?[3] ?? _selectedSite!['occupancy']}"
                          "${(_selectedSite!['alternatives'] as List? ?? []).isEmpty ? '' : ' · 混占 ${_selectedSite!['alternatives']}'}",
                          style: const TextStyle(fontSize: 12)),

                      Row(children: [
                        SizedBox(
                          width: 54,
                          child: TextField(
                            controller: _elCtrl,
                            style: const TextStyle(fontSize: 11),
                            decoration: const InputDecoration(
                                isDense: true,
                                border: OutlineInputBorder(),
                                hintText: '元素'),
                          ),
                        ),
                        const SizedBox(width: 4),
                        for (final c in [_fxCtrl, _fyCtrl, _fzCtrl]) ...[
                          SizedBox(
                            width: 50,
                            child: TextField(
                              controller: c,
                              style: const TextStyle(fontSize: 11),
                              decoration: const InputDecoration(
                                  isDense: true, border: OutlineInputBorder()),
                            ),
                          ),
                          const SizedBox(width: 3),
                        ],
                      ]),
                      const SizedBox(height: 5),
                      // 编辑按钮由动作表生成（与测试共用同一份定义）
                      Wrap(spacing: 5, runSpacing: 5, children: [
                        ActionBar(items: [
                          for (final act in buildEditActions(
                            index: editSel,
                            element: _elCtrl.text.trim(),
                            x: double.tryParse(_fxCtrl.text) ?? 0,
                            y: double.tryParse(_fyCtrl.text) ?? 0,
                            z: double.tryParse(_fzCtrl.text) ?? 0,
                            a: scA,
                            b: scB,
                            c: scC,
                            w: structW,
                            h: structH,
                          ))
                            ActionDef(act.label, () {
                              if (act.needsSelection && (editSel == null || _selectedSite == null)) {
                                setState(() => status = '先在三维视图里点一个原子');
                                return;
                              }
                              _applyEdit(
                                  (act.body()['op'] ?? 'reset') as String,
                                  act.body(),
                                  url: act.url);
                            }),
                        ]),
                      ]),
                      const SizedBox(height: 4),
                      Row(children: [
                        _stepBtn('a', () => scA, (v) => setState(() => scA = v)),
                        _stepBtn('b', () => scB, (v) => setState(() => scB = v)),
                        _stepBtn('c', () => scC, (v) => setState(() => scC = v)),
                      ]),
                      const SizedBox(height: 4),
                      Wrap(spacing: 5, runSpacing: 5, children: [
                        _actionBtn('撤销', _undoEdit),
                        _actionBtn('重做', _redoEdit),
                        _actionBtn('导出 CIF', () => _exportStruct('cif')),
                        _actionBtn('导出 3D HTML', () => _exportStruct('html')),
                      ]),
                    ]),
                  if (tab == 1)
                    _section('结构', [
                      Text(cifName ?? '（未载入 CIF）',
                          style: TextStyle(fontSize: 10, color: tok.dim2),
                          overflow: TextOverflow.ellipsis),
                      const SizedBox(height: 6),
                      Wrap(spacing: 5, runSpacing: 5, children: [
                        _actionBtn('导入 CIF…', importCif),
                        _actionBtn('导出出版图', exportFigure),
                        _actionBtn('多面板图', exportPanels),
                        _actionBtn('旋转图', exportAnim),
                        _actionBtn('CrystalWalk 三维', _openCrystalWalk),
                        _actionBtn(xrdView || cmpView ? '看三维' : 'XRD 模拟', () {
                          setState(() {
                            final simulate = !(xrdView || cmpView);
                            _invalidateComparison();
                            xrdView = simulate;
                            seq++;
                          });
                          _refreshAlt(_lastCanvasSize?.width ?? 1200,
                              _lastCanvasSize?.height ?? 700);
                        }),
                        _actionBtn('比对实测谱', runXrdCompare, enabled: !comparing),
                        if (comparing) ...[
                          const SizedBox(width: 4),
                          SizedBox(
                            width: 12,
                            height: 12,
                            child: CircularProgressIndicator(
                                strokeWidth: 1.6, color: tok.accent),
                          ),
                        ],
                      ]),
                      if (measureResult != null) ...[
                        const SizedBox(height: 6),
                        SelectableText(_measure.message, style:TextStyle(fontSize:11.5,color:tok.text)),
                      ],
                      const SizedBox(height: 6),
                      Text('实测谱 · ${active == null ? '尚未选择' : leafName(active!)}  $_axisText',
                          style: TextStyle(fontSize: 11, color: tok.dim)),
                      if (xrdCmp != null) ...[
                        const SizedBox(height: 6),
                        SelectableText('r = ${measurementText(xrdCmp!['r'])}'
                            ' · 命中 ${xrdCmp!['hit'] ?? '—'}/${xrdCmp!['total'] ?? '—'}'
                            '\n零点 ${measurementText(xrdCmp!['shift'], suffix: '°')}'
                            ' · 平均偏差 ${measurementText(xrdCmp!['mean_delta'], suffix: '°')}'
                            '\n${xrdCmp!['verdict'] ?? ''}',
                            style: TextStyle(fontSize: 11, color: tok.text)),
                      ],
                    ]),

                  if (tab == 4)
                    _section('参数（标定 / 峰位检索 / 谱段替换）', [
                      Text('快速标定仅预览曲线。请在科研工作台核对响应来源、单位和质控后定量。',
                          style: TextStyle(fontSize: 10.5, color: tok.dim)),
                      Row(children: [
                        Expanded(
                            child: _paramRow('标定 CSV', _calCtrl, '两列：浓度, 响应')),
                        _actionBtn('选择…', () => _pickInto(_calCtrl, 'csv')),
                      ]),
                      const SizedBox(height: 4),
                      Row(children: [
                        Expanded(
                            child: _paramRow('峰位表 CSV', _tabCtrl, '名称,峰位1,峰位2,…')),
                        _actionBtn('选择…', () => _pickInto(_tabCtrl, 'csv')),
                      ]),
                      const SizedBox(height: 4),
                      _windowControls(_loCtrl, _hiCtrl, '替换'),
                    ]),
                  if (tab == 2)
                    _section('绘图工作台', [
                      Wrap(spacing: 5, runSpacing: 5, children: [
                        _actionBtn('打开工作台…', _openWorkbench),
                      ]),
                    ]),
                  if (tab == 2)
                    _section('导出图像', [
                      Wrap(spacing: 5, runSpacing: 5, children: [
                        ActionBar(items: [
                          for (final a in buildExportActions()
                              .where((x) => x.group == '曲线'))
                            ActionDef(a.label, () => doExport(a.format)),
                        ]),
                      ]),
                    ]),
                  if (tab == 2)
                    _section('分子结构图（SMILES → 2D/3D）', [
                      TextField(
                        controller: _smiCtrl,
                        style: const TextStyle(fontSize: 11),
                        decoration: const InputDecoration(
                            isDense: true,
                            border: OutlineInputBorder(),
                            hintText: 'SMILES，如 CC(=O)Oc1ccccc1C(=O)O'),
                      ),
                      const SizedBox(height: 5),
                      Wrap(spacing: 5, runSpacing: 5, children: [
                        _actionBtn('画分子…', _openMolEditor),
                        _actionBtn('生成 2D', () => _genMolecule('2d')),
                        _actionBtn('生成 3D', () => _genMolecule('3d')),
                        _actionBtn('交互 3D', _openMolecule3d),
                        ActionBar(items: [
                          for (final a in buildExportActions()
                              .where((x) => x.group == '分子'))
                            ActionDef(a.label, () => _saveMolecule(a)),
                        ]),
                      ]),
                      if (_moleculeInfo.isNotEmpty) ...[
                        const SizedBox(height: 4),
                        Text(_moleculeInfo,
                            style: TextStyle(fontSize: 10, color: tok.dim2)),
                      ],
                    ]),
                  if (tab >= 0)
                    _section('工作表', [
                      Wrap(spacing: 5, runSpacing: 5, children: [
                        _actionBtn('载入当前文件前 80 行', _showSheet),
                        ActionBar(items: [
                          for (final a in buildExportActions()
                              .where((x) => x.group == '表格'))
                            ActionDef(a.label, () => _exportTable(a)),
                          ActionDef('长→宽', () => _runSearchUrl(
                              '/api/table/reshape?mode=long2wide&path=' +
                                  Uri.encodeQueryComponent(active ?? ''))),
                          ActionDef('宽→长', () => _runSearchUrl(
                              '/api/table/reshape?mode=wide2long&path=' +
                                  Uri.encodeQueryComponent(active ?? ''))),
                          ActionDef('多级表头', () => _runSearchUrl(
                              '/api/table/grouped?path=' +
                                  Uri.encodeQueryComponent(active ?? ''))),
                        ]),
                      ]),
                    ]),
                  if (tab == 2)
                    _section('图面样式', [
                      _advSelect('配色', advPalette, const [
                        ['okabe', '色盲友好'],
                        ['morandi', '莫兰迪'],
                        ['npg', 'Nature 系'],
                        ['tableau', 'Tableau 10'],
                        ['mono', '单色系'],
                      ], (v) {
                        setState(() => advPalette = v);
                        _refreshPreview(
                            w: _lastCanvasSize?.width ?? 1200,
                            h: _lastCanvasSize?.height ?? 700);
                      }),
                      _advSelect('版式', advPreset, const [
                        ['单栏', '单栏 83mm'],
                        ['双栏', '双栏 171mm'],
                        ['全页', '全页 171×210'],
                        ['方形', '方形 120mm'],
                        ['幻灯片', '幻灯片 254mm'],
                      ], (v) {
                        setState(() => advPreset = v);
                        _refreshPreview(
                            w: _lastCanvasSize?.width ?? 1200,
                            h: _lastCanvasSize?.height ?? 700);
                      }),
                      Padding(
                        padding: const EdgeInsets.only(top: 2),
                        child: Text('切换后画布立即重绘；导出用同一套设置。',
                            style: TextStyle(fontSize: 9, color: tok.dim2)),
                      ),
                    ]),
                  if (tab == 2)
                    _section('元素色板', [
                      Row(children: [
                        Text('点元素 → 曲线用它上色（最多 8 个）',
                            style: TextStyle(fontSize: 9.5, color: tok.dim2)),
                        const Spacer(),
                        InkWell(
                          onTap: () async {
                            final e = await _pickElementBig();
                            if (e != null) _toggleElem(e);
                          },
                          child: Text('放大',
                              style: TextStyle(
                                  fontSize: 10, color: tok.accent)),
                        ),
                        const SizedBox(width: 8),
                        InkWell(
                          onTap: elemPicked.isEmpty
                              ? null
                              : () {
                                  setState(() => elemPicked.clear());
                                  _refreshPreview(
                                      w: _lastCanvasSize?.width ?? 1200,
                                      h: _lastCanvasSize?.height ?? 700);
                                },
                          child: Text('清空',
                              style: TextStyle(
                                  fontSize: 10,
                                  color: elemPicked.isEmpty
                                      ? tok.dim2
                                      : tok.accent)),
                        ),
                      ]),
                      const SizedBox(height: 4),
                      // 右栏只有 ~290px，18 族放不下：用可横向滑动的表格，
                      // 单元保持可读字号；要看整张表点「放大」。
                      const SizedBox(height: 4),
                      SizedBox(
                        height: 9 * 20,
                        child: SingleChildScrollView(
                          scrollDirection: Axis.horizontal,
                          child: PeriodicTableGrid(
                            cellWidth: 22,
                            selected: elemPicked.map((e) => e.symbol).toSet(),
                            onPick: _toggleElem,
                          ),
                        ),
                      ),
                      Padding(
                        padding: const EdgeInsets.only(top: 2),
                        child: Text('← 左右滑动看全 18 族；点「放大」看整张表 →',
                            style: TextStyle(fontSize: 9, color: tok.dim2)),
                      ),
                      if (elemPicked.isNotEmpty) ...[
                        const SizedBox(height: 4),
                        Wrap(
                          spacing: 4,
                          runSpacing: 4,
                          children: [
                            for (final e in elemPicked)
                              InkWell(
                                onTap: () => _toggleElem(e),
                                child: Container(
                                  padding: const EdgeInsets.symmetric(
                                      horizontal: 6, vertical: 2),
                                  decoration: BoxDecoration(
                                    color: _hexColor(e.color),
                                    borderRadius: BorderRadius.circular(3),
                                  ),
                                  child: Text(
                                    e.symbol + ' ' + e.color,
                                    style: TextStyle(
                                        fontSize: 9.5,
                                        color: _onColor(e.color)),
                                  ),
                                ),
                              ),
                          ],
                        ),
                      ],
                    ]),
                  if (tab == 2)
                    _section('图型', [
                      Wrap(
                        spacing: 5,
                        runSpacing: 5,
                        children: [
                          for (var i = 0; i < chartNames.length; i++)
                            InkWell(
                              onTap: () {
                                setState(() {
                                  _leaveQuickView();
                                  chartType = i;
                                  seq++;
                                });
                                _refreshAlt(
                                    _lastCanvasSize?.width ?? 1200,
                                    _lastCanvasSize?.height ?? 700);
                              },
                              child: Container(
                                padding: const EdgeInsets.symmetric(
                                    horizontal: 8, vertical: 3),
                                decoration: BoxDecoration(
                                  color: chartType == i ? tok.accentBg : tok.panel,
                                  border: Border.all(
                                      color: chartType == i ? tok.accent : tok.line),
                                  borderRadius: BorderRadius.circular(4),
                                ),
                                child: Text(chartNames[i],
                                    style: TextStyle(
                                        fontSize: 10.5,
                                        color: chartType == i ? tok.accent : tok.dim)),
                              ),
                            ),
                        ],
                      ),
                    ]),
                  if (active != null && tab != 1 && tab != 3)
                    _section('当前光谱', [
                      _kv('横轴', _axisText),
                      _kv('范围', _rangeLabel(sel)),
                      _kv('峰阈值', '${_peakSettings.threshold} %'),
                      _kv('最小间距', '${_peakSettings.distance} $_xUnit'),
                    ]),
                  Divider(height: 1, color: tok.line),
                  if (tab != 1 && tab != 3)
                  _section('分峰拟合', [
                    _windowControls(_fitLo, _fitHi, '拟合'),
                    const SizedBox(height: 8),
                    Row(
                      children: [
                        SizedBox(
                            width: 66,
                            child: Text('峰数上限',
                                style: TextStyle(fontSize: 10.5, color: tok.dim))),
                        _miniBtn('-', () {
                          if (fitN > 1) setState(() => fitN--);
                        }),
                        SizedBox(
                          width: 34,
                          child: Text(fitN.toString(),
                              textAlign: TextAlign.center,
                              style: TextStyle(fontSize: 11, color: tok.text)),
                        ),
                        _miniBtn('+', () {
                          if (fitN < 8) setState(() => fitN++);
                        }),
                        const Spacer(),
                        _check('±1σ', fitBand, (v) => setState(() => fitBand = v)),
                        const SizedBox(width: 6),
                        _check('同宽', fitShare, (v) => setState(() => fitShare = v)),
                      ],
                    ),
                    const SizedBox(height: 6),
                    Wrap(runSpacing: 4, crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        _actionBtn('拟合选区', () => runFit(requireRange: true), enabled: !fitting),
                        const SizedBox(width: 6),
                        _actionBtn('全谱', () {
                          setState(() {
                            _leaveQuickView();
                            fit = null;
                            fitPng = null;
                            _fitLo.clear();
                            _fitHi.clear();
                            _loCtrl.clear();
                            _hiCtrl.clear();
                            view = sel = null;
                            picked = null;
                            peaks = [];
                            _prev = null;
                            seq++;
                            status = '已回到全谱';
                          });
                          _refreshPreview(
                              w: _lastCanvasSize?.width ?? 1200,
                              h: _lastCanvasSize?.height ?? 700);
                          loadPeaks();
                        }),
                        if (fitting) ...[
                          const SizedBox(width: 6),
                          SizedBox(
                            width: 12,
                            height: 12,
                            child: CircularProgressIndicator(
                                strokeWidth: 1.6, color: tok.accent),
                          ),
                        ],
                        const SizedBox(width: 6),
                        _actionBtn('返回光谱', () {
                          fitView = false;
                          _switchTab(0);
                        }),
                      ],
                    ),
                    const SizedBox(height: 6),
                    if (fit == null)
                      Text('拖选光谱或输入两端后点「拟合选区」。清空两端后，可用「分峰拟合」处理全谱。',
                          style: TextStyle(fontSize: 10.5, color: tok.dim2))
                    else
                      Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'R² = ${measurementText(fit!['r2'], digits: 4)}'
                            ' · 自由度 ${fit!['dof'] ?? '—'}'
                            ' · 背景 ${measurementText((fit!['background'] as Map?)?['c0'])}'
                            '\n峰位及半高宽 · $_xUnit',
                            style: TextStyle(fontSize: 10.5, color: tok.text),
                          ),
                          const SizedBox(height: 4),
                          Table(
                            columnWidths: const {
                              0: FixedColumnWidth(20),
                              1: FlexColumnWidth(1.2),
                              2: FlexColumnWidth(1.1),
                              3: FlexColumnWidth(1),
                            },
                            defaultVerticalAlignment:
                                TableCellVerticalAlignment.middle,
                            children: [
                              TableRow(children: [
                                _th('#'),
                                _th('中心'),
                                _th('半高宽'),
                                _th('峰高'),
                              ]),
                              for (var i = 0;
                                  i < (fit!['peaks'] as List).length;
                                  i++)
                                TableRow(children: [
                                  _td((i + 1).toString()),
                                  _td('${measurementText(fit!['peaks'][i]['center'])}'
                                      ' ± ${measurementText(fit!['peaks'][i]['center_err'])}'),
                                  _td('${measurementText(fit!['peaks'][i]['fwhm'])}'
                                      ' ± ${measurementText(fit!['peaks'][i]['fwhm_err'])}'),
                                  _td(measurementText(fit!['peaks'][i]['height'])),
                                ]),
                            ],
                          ),
                        ],
                      ),
                  ]),
                  Divider(height: 1, color: tok.line),
                  _section('高级设置', [
                    InkWell(
                      onTap: () => setState(() => advOpen = !advOpen),
                      child: Row(children: [
                        Icon(advOpen ? Icons.expand_less : Icons.expand_more,
                            size: 14, color: tok.dim),
                        Text(advOpen ? '收起' : '展开（坐标轴 / 峰参数 / 图面）',
                            style: TextStyle(fontSize: 9.5, color: tok.dim2)),
                      ]),
                    ),
                    if (advOpen) ...[
                      const SizedBox(height: 4),
                      _advCheck('网格', advGrid, (v) {
                        setState(() => advGrid = v);
                        _refreshPreview(w: _lastCanvasSize?.width ?? 1200,
                            h: _lastCanvasSize?.height ?? 700);
                      }),
                      Wrap(spacing: 10, children: [
                        _advCheck('刻度朝内', advTickIn, (v) {
                          setState(() => advTickIn = v);
                          _refreshPreview(
                              w: _lastCanvasSize?.width ?? 1200,
                              h: _lastCanvasSize?.height ?? 700);
                        }),
                        _advCheck('次刻度', advMinor, (v) {
                          setState(() => advMinor = v);
                          _refreshPreview(
                              w: _lastCanvasSize?.width ?? 1200,
                              h: _lastCanvasSize?.height ?? 700);
                        }),
                        _advCheck('闭合框', advFrame, (v) {
                          setState(() => advFrame = v);
                          _refreshPreview(
                              w: _lastCanvasSize?.width ?? 1200,
                              h: _lastCanvasSize?.height ?? 700);
                        }),
                      ]),
                      _advCheck('标题', advTitle, (v) {
                        setState(() => advTitle = v);
                        _refreshPreview(w: _lastCanvasSize?.width ?? 1200,
                            h: _lastCanvasSize?.height ?? 700);
                      }),
                      _advCheck('Y 刻度', advYTicks, (v) {
                        setState(() => advYTicks = v);
                        _refreshPreview(w: _lastCanvasSize?.width ?? 1200,
                            h: _lastCanvasSize?.height ?? 700);
                      }),
                      const SizedBox(height: 4),
                      _advField('峰阈值 %', advPthr),
                      _advField('最小间距', advPdist),
                      _advField('Y 下限', advYmin),
                      _advField('Y 上限', advYmax),
                      _advField('图标题', advTtl),
                      const SizedBox(height: 4),
                      Wrap(spacing: 5, children: [
                        _actionBtn('应用', _applyAdvanced),
                        for (final a in buildFileActions())
                _actionBtn(a.label, () => _runFileAction(a)),
                        _actionBtn('数据文件夹', () async {
                          try {
                            await api.getJson('/api/openfolder?which=data');
                            setState(() => status = '已打开数据文件夹');
                          } catch (e) {
                            setState(() => status = '打开失败：' + e.toString());
                          }
                        }),
                      ]),
                    ],
                  ]),
                  _section('分析工具', [
                    Builder(builder: (_) {
                      final n = pickedPaths.isEmpty
                          ? (active == null ? 0 : 1)
                          : pickedPaths.length;
                      return Padding(
                        padding: const EdgeInsets.only(bottom: 4),
                        child: Text(
                          n == 0
                              ? '未选中光谱：先在左侧点一条谱，或 Ctrl+点选多条'
                              : '将对 $n 条谱执行（Ctrl+点可多选）',
                          style: TextStyle(
                              fontSize: 9.5,
                              color: n == 0
                                  ? const Color(0xFFB3261E)
                                  : tok.dim2),
                        ),
                      );
                    }),
                    Wrap(spacing: 5, runSpacing: 5, children: [
                      _actionBtn('平均', () => runOp('average')),
                      _actionBtn('相减 A−B', () => runOp('subtract')),
                      _actionBtn('拼接', () => runOp('concat')),
                      _actionBtn('相似度', () => runOp('similarity')),
                    ]),
                    const SizedBox(height: 5),
                    Wrap(spacing: 5, runSpacing: 5, children: [
                      _actionBtn('聚类分析', () => runTool('cluster')),
                      _actionBtn('二维热图', () => runTool('map')),
                      _actionBtn('多谱叠加', () => runTool('overlay')),
                      _actionBtn('拼版 A/B/C', () => runTool('grid')),
                    ]),
                    const SizedBox(height: 5),
                    Wrap(spacing: 5, runSpacing: 5, children: [
                      _actionBtn('定量标定', runQuant),
                      _actionBtn('未知鉴定', () => runTool('identify')),
                      _actionBtn('配对比较', () => runTool('pair')),
                    ]),
                    const SizedBox(height: 5),
                    Wrap(spacing: 5, runSpacing: 5, children: [
                      _actionBtn('批量鉴定', () => runTool('identify_batch')),
                      _actionBtn('批量配对', () => runTool('pair_batch')),
                      _actionBtn('峰位检索', runPeakSearch),
                      _actionBtn('谱段替换', runReplace),
                      _actionBtn('说明书', showManual),
                    ]),
                    const SizedBox(height: 4),
                    Row(children: [
                      Text('A−k·B  k=' + substK.toStringAsFixed(2),
                          style: TextStyle(fontSize: 9.5, color: tok.dim2)),
                      Expanded(
                        child: Slider(
                          value: substK,
                          min: 0,
                          max: 2,
                          divisions: 40,
                          onChanged: (v) => setState(() => substK = v),
                          onChangeEnd: (v) => runSubtractK(v),
                        ),
                      ),
                    ]),
                    const SizedBox(height: 5),
                    Row(children: [
                      Expanded(
                        child: SizedBox(
                          height: 24,
                          child: TextField(
                            controller: mineralQ,
                            style: TextStyle(fontSize: 10.5, color: tok.text),
                            decoration: InputDecoration(
                              isDense: true,
                              hintText: '矿物名 / 元素（如 石英、Zr）',
                              hintStyle:
                                  TextStyle(fontSize: 10, color: tok.dim2),
                              contentPadding: const EdgeInsets.symmetric(
                                  horizontal: 6, vertical: 4),
                              border: OutlineInputBorder(
                                borderRadius: BorderRadius.circular(4),
                                borderSide: BorderSide(color: tok.line),
                              ),
                            ),
                            onSubmitted: (_) => searchMineral(),
                          ),
                        ),
                      ),
                      const SizedBox(width: 5),
                      _actionBtn('查矿物库', searchMineral),
                    ]),
                    const SizedBox(height: 4),
                    Text('Ctrl 或 Shift 依次勾选光谱，先选 A，再选 B。未勾选时不会自动计算。',
                        style: TextStyle(fontSize: 10.5, color: tok.dim2)),
                    const SizedBox(height: 4),
                    _selectionControls(),
                  ]),
                  _section('批处理', [
                    Text('XLSX、峰表仅适用于 JWS/JRS。', style: TextStyle(fontSize: 10, color: tok.dim2)),
                    Wrap(spacing: 5, runSpacing: 5, children: [
                      for (final f in const ['csv', 'png', 'xlsx', 'peaks'])
                        _chip(f.toUpperCase(),
                            batchFmts.contains(f),
                            () => setState(() {
                                  if (batchFmts.contains(f)) {
                                    if (batchFmts.length > 1) batchFmts.remove(f);
                                  } else {
                                    batchFmts.add(f);
                                  }
                                })),
                    ]),
                    const SizedBox(height: 6),
                    Row(children: [
                      SizedBox(
                        width: 14,
                        height: 14,
                        child: Checkbox(
                          value: batchSkip,
                          onChanged: (v) => setState(() => batchSkip = v ?? true),
                        ),
                      ),
                      const SizedBox(width: 4),
                      Text('跳过已存在', style: TextStyle(fontSize: 10, color: tok.dim2)),
                    ]),
                    const SizedBox(height: 6),
                    Wrap(spacing: 5, runSpacing: 5, children: [
                      _actionBtn('开始批处理', startBatch, enabled: !batching),
                      _actionBtn('取消', cancelBatch, enabled: batching),
                      if (bTotal > 0) _actionBtn('查看记录', _batchSummary),
                    ]),
                    if (bTotal > 0) ...[
                      const SizedBox(height: 6),
                      LinearProgressIndicator(
                        value: bTotal == 0 ? 0 : (bDone + bFailed) / bTotal,
                        minHeight: 4,
                        color: tok.accent,
                        backgroundColor: tok.line,
                      ),
                      const SizedBox(height: 3),
                      Text(
                        (bDone + bFailed).toString() +
                            '/' +
                            bTotal.toString() +
                            '  成功 ' +
                            bDone.toString() +
                            ' 失败 ' +
                            bFailed.toString() +
                            (bCurrent.isEmpty ? '' : '  ·  ' + bCurrent),
                        style: TextStyle(fontSize: 9.5, color: tok.dim2),
                      ),
                    ],
                    if (bLog.isNotEmpty) ...[
                      const SizedBox(height: 4),
                      for (final line in bLog.reversed.take(3))
                        Text(line,
                            style: TextStyle(fontSize: 9, color: tok.dim2),
                            overflow: TextOverflow.ellipsis),
                    ],
                  ]),
                  _section('导出', [
                    Wrap(
                      spacing: 5,
                      runSpacing: 5,
                      children: [
                        for (final f in const ['png', 'svg', 'pdf', 'csv', 'xlsx'])
                          _actionBtn(f.toUpperCase(), () => doExport(f)),
                        _actionBtn('峰表 CSV', () => doExport('peaks')),
                        _actionBtn('HTML 报告', makeReport),
                      ],
                    ),
                    const SizedBox(height: 5),
                    Text(
                      _lastReport ??
                          _lastExport ??
                          '导出前会询问保存位置，批量导出请先选择文件夹。',
                      style: TextStyle(fontSize: 9.5, color: tok.dim2),
                    ),
                  ]),
                  _section('选中峰', [
                    if (picked == null)
                      Text('在画布上点一下峰顶，这里显示半高宽与基线。',
                          style: TextStyle(fontSize: 10.5, color: tok.dim2))
                    else ...[
                      _kv('峰位', '${measurementText(picked!['x'])} $_xUnit'),
                      _kv('半高宽', ((picked!['fwhm'] as num?) ?? 0).toStringAsFixed(1)),
                      _kv('净峰高', ((picked!['prominence'] as num?) ?? 0).toStringAsFixed(1)),
                      _kv('基线', ((picked!['base'] as num?) ?? 0).toStringAsFixed(1)),
                    ],
                  ]),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  final List<String> statusLog = <String>[];
  String _lastStatusSeen = '';

  /// 状态一变就记一条：这样"被下一条消息冲掉"的内容还能翻回来。
  void _trackStatus() {
    if (status == _lastStatusSeen) return;
    _lastStatusSeen = status;
    if (status.isEmpty) return;
    statusLog.add(status);
    if (statusLog.length > 30) statusLog.removeAt(0);
  }

  Future<void> _showStatusLog() async {
    await showDialog<void>(
      context: context,
      builder: (c) => AlertDialog(
        backgroundColor: tok.panel,
        title: Text('最近的状态消息',
            style: TextStyle(fontSize: 13, color: tok.text)),
        content: SizedBox(
          width: 620,
          height: 320,
          child: statusLog.isEmpty
              ? Text('还没有消息', style: TextStyle(color: tok.dim2))
              : ListView.builder(
                  itemCount: statusLog.length,
                  itemBuilder: (_, i) {
                    final idx = statusLog.length - 1 - i;
                    return Padding(
                      padding: const EdgeInsets.symmetric(vertical: 2),
                      child: Text(statusLog[idx],
                          style: TextStyle(fontSize: 11, color: tok.dim)),
                    );
                  },
                ),
        ),
        actions: [
          TextButton(
              onPressed: () => setState(statusLog.clear),
              child: const Text('清空')),
          TextButton(
              onPressed: () => Navigator.pop(c), child: const Text('关闭')),
        ],
      ),
    );
  }

  Widget _statusBar() {
    return Container(
      height: Dim.status,
      padding: const EdgeInsets.symmetric(horizontal: 10),
      decoration: BoxDecoration(
        color: tok.panel2,
        border: Border(top: BorderSide(color: tok.line)),
      ),
      child: Row(
        children: [
          Container(
            width: 5,
            height: 5,
            decoration: const BoxDecoration(color: Color(0xFF1A7F37), shape: BoxShape.circle),
          ),
          const SizedBox(width: 6),
          Expanded(
            child: InkWell(
              onTap: _showStatusLog,
              child: Text(status,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(fontSize: 9.5, color: tok.dim2)),
            ),
          ),
          Text(pickedPaths.isEmpty ? '文件 ' + files.length.toString() : '已选 ' + pickedPaths.length.toString(),
              style: TextStyle(fontSize: 9.5, color: tok.dim2)),
        ],
      ),
    );
  }
}
