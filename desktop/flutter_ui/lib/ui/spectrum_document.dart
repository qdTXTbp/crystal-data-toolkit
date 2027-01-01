import 'dart:async';
import 'dart:convert';
import 'dart:math' as math;
import 'package:flutter/foundation.dart';

import '../api.dart';
import 'tool_session.dart';

typedef JsonMap = Map<String, dynamic>;
typedef AxisRange = (double, double);

String spectrumNumber(num value, [int digits = 7]) {
  if (value == 0) return '0';
  if (value.abs() >= 1e7 || value.abs() < .0001)
    return value.toStringAsExponential(digits - 1);
  return double.parse(value.toStringAsPrecision(digits))
      .toString()
      .replaceFirst(RegExp(r'\.0$'), '');
}

/// Half-open row indices for a closed physical interval. The order of the
/// original rows is retained, including descending axes and non-uniform grids.
(int, int) spectrumRows(List<num> axis, num a, num b) {
  if (axis.isEmpty) return (0, 0);
  final ascending = axis.first <= axis.last;
  final low = ascending ? math.min(a, b) : -math.max(a, b);
  final high = ascending ? math.max(a, b) : -math.min(a, b);
  int bound(num value, bool inclusive) {
    int left = 0, right = axis.length;
    while (left < right) {
      final i = (left + right) >> 1;
      final x = ascending ? axis[i] : -axis[i];
      if (x < value || (inclusive && x == value)) {
        left = i + 1;
      } else {
        right = i;
      }
    }
    return left;
  }

  return (bound(low, false), bound(high, true));
}

class SpectrumTrace {
  SpectrumTrace.from(Map series)
      : role = series['role'] as String,
        name = series['label']?.toString() ?? series['role'],
        unit = series['unit']?.toString() ?? '',
        x = (series['x'] as List).cast<num>(),
        y = (series['y'] as List).cast<num>() {
    if (x.isEmpty || x.length != y.length)
      throw const FormatException('谱线点数不一致。');
    final indexed = x.length >= 16384;
    int low = 0, high = 0;
    for (var i = 0; i < x.length; i++) {
      if (!x[i].isFinite || !y[i].isFinite || (i > 0 && x[i] <= x[i - 1])) {
        throw const FormatException('光谱序列含无效数据或坐标顺序不一致。');
      }
      if (indexed) {
        if (i % _block == 0) low = high = i;
        if (y[i] < y[low]) low = i;
        if (y[i] > y[high]) high = i;
        if ((i + 1) % _block == 0) _envelope.add((low, high));
      }
    }
  }
  final String role, name, unit;
  final List<num> x, y;
  // An exact index into the immutable input. Partial blocks are scanned, so
  // narrow maxima and minima at either edge of a pixel cannot be dropped.
  static const _block = 64;
  final _envelope = <(int,int)>[];
  (int,int) extrema(int start, int end) {
    assert(start >= 0 && start < end && end <= y.length);
    int low = start, high = start;
    for (int i = start; i < end;) {
      if (_envelope.isNotEmpty && i % _block == 0 && i + _block <= end) {
        final (a,b) = _envelope[i ~/ _block];
        if (y[a] < y[low]) low = a;
        if (y[b] > y[high]) high = b;
        i += _block;
      } else {
        if (y[i] < y[low]) low = i;
        if (y[i] > y[high]) high = i;
        ++i;
      }
    }
    return (low,high);
  }
  AxisRange get range => (x.first.toDouble(), x.last.toDouble());
  int nearest(double target) {
    final at = spectrumRows(x, target, target).$1;
    if (at == 0) return 0;
    if (at == x.length || (x[at] - target).abs() >= (x[at - 1] - target).abs())
      return at - 1;
    return at;
  }

  int? exact(num position) {
    final r = spectrumRows(x, position, position);
    return r.$1 == r.$2 ? null : r.$1;
  }
}

class SpectrumPacket {
  SpectrumPacket(this.raw)
      : source = Map<String, dynamic>.unmodifiable(raw['source'] as Map),
        traces = (raw['series'] as List)
            .map((item) => SpectrumTrace.from(item))
            .toList(growable: false) {
    if (traces.where((c) => c.role == 'input').length != 1 ||
        !range.$1.isFinite ||
        !range.$2.isFinite ||
        range.$1 >= range.$2) {
      throw const FormatException('无法确认光谱范围或输入曲线。');
    }
  }
  final JsonMap raw;
  final JsonMap source;
  final List<SpectrumTrace> traces;
  SpectrumTrace get input => traces.firstWhere((s) => s.role == 'input');
  SpectrumTrace get processed =>
      traces.where((s) => s.role == 'processed').firstOrNull ?? input;
  AxisRange get range => (
        (raw['range'][0] as num).toDouble(),
        (raw['range'][1] as num).toDouble()
      );
  String? get operation => raw['operation'];
  String? get result => raw['result'];
  String get xUnit => source['x_unit'] ?? '';
  String get yUnit => input.unit;
  List<Map> get rows => (raw['rows'] as List? ?? []).whereType<Map>().toList();
  List<String> get warnings =>
      (raw['warnings'] as List? ?? []).map((e) => '$e').toList();
  bool get locked => raw['read_only'] == true;
  Map<String, dynamic> get recipe => {
        'range': raw['range'],
        'options': raw['options'],
        'review_sha256': raw['review_sha256'],
      };
}

class SpectrumActivity {
  SpectrumActivity(
      this.action,
      this.name,
      this.request,
      this.project,
      this.asset,
      this.operation,
      this.range,
      this.unit,
      this.channel,
      this.parameters);
  final String action, name, request, project, asset, operation, unit;
  final int channel;
  final AxisRange? range;
  final JsonMap parameters;
  final DateTime started = DateTime.now();
  String state = 'running', message = '';
  String? result;
  DateTime? finished;
  bool get running => finished == null;
  Duration get elapsed => (finished ?? DateTime.now()).difference(started);
}

/// All numerical state is isolated by immutable project / asset / SHA / result.
/// Callers may switch documents while a calculation runs. A reply can mutate
/// only its own document and only the exact request that produced it.
class SpectrumDocument extends ChangeNotifier {
  SpectrumDocument(
      {required this.api,
      required this.project,
      required this.asset,
      this.result,
      this.draftFile,
      this.onArchived,
      this.onActivity});
  final Api api;
  final String project;
  final Map asset;
  final String? result;
  ToolDraftFile? draftFile;
  final ValueChanged<SpectrumPacket>? onArchived;
  final ValueChanged<SpectrumActivity>? onActivity;

  static const path = '/api/desktop/spectroscopy/workspace';
  static int _sequence = 0;
  static String _next() =>
      'desk-${DateTime.now().microsecondsSinceEpoch}-${++_sequence}';
  String get key => asset['id'];
  String get kind => asset['kind'];
  bool get xrd => kind == 'xrd';
  bool get frozen => result != null;
  bool _closed = false;
  SpectrumPacket? original, preview, applied, preparation;
  SpectrumTrace? reference;
  String? referenceName, referenceId;
  String? error, notice, persistenceError;
  SpectrumActivity? task;
  bool get running => task?.running == true;
  // Only ordinary, read-only calculations can be replaced by a new edit.
  // Recovery, imported methods and archival transactions remain exclusive.
  SpectrumActivity? _livePreview;
  int _previewRevision = 0;
  bool get controlsLocked => running &&
      (!identical(task, _livePreview) || task!.state != 'running');
  SpectrumPacket? _previousPlot;
  SpectrumTrace? _previousInput;
  SpectrumPacket? get lastPlot => !frozen && preview == null &&
      _previousPlot?.operation == operation && identical(_previousInput, input) &&
      (applied == null || pending) ? _previousPlot : null;

  void _supersede() {
    _lightTimer?.cancel();
    ++_previewRevision;
    final a = _livePreview;
    _livePreview = null;
    if (a == null || !identical(a, task) || !a.running) return;
    // Invalidate locally first, even if the server has already finished.
    a.state = 'cancelled';
    a.message = '参数已更改，旧预览已失效。';
    a.finished = DateTime.now();
    if (!_closed) onActivity?.call(a);
    unawaited(_stopOld(a.request));
  }

  Future<void> _stopOld(String id) async {
    try {
      await api.postJson(path, {..._envelope('cancel', _next()), 'target_id': id});
    } catch (_) {
      // The superseded request can no longer change any visible state.
    }
  }
  bool get cancellable =>
      running &&
      const {'preview', 'archive'}.contains(task!.action) &&
      task!.state != 'cancelling';
  bool get mustWait =>
      running && const {'archive', 'export'}.contains(task!.action);
  int channel = 0;
  int? cursor;
  bool tableOpen = false;
  // Automatic row highlighting must never cover the only visible plot.
  bool sheetRequested = false;
  bool showsSheet(bool roomForBoth) =>
      tableOpen && (roomForBoth || sheetRequested);
  void requestSheet(bool show, {String? tab}) {
    tableOpen = sheetRequested = show;
    if (tab != null) tableTab = tab;
    update();
  }

  String tableTab = 'input';
  String mode = 'range';
  final hidden = <String>{};
  AxisRange? selection, zoom;
  JsonMap options = {};
  String operation = 'peaks';
  String? inspectTool;
  int editVersion = 0;
  bool autoPreview = false;
  // Unconfirmed text belongs to the live source tab, not to the inspector.
  // Keep it out of saved recipes, requests, archives and numeric history.
  (String, String)? _rangeInput;
  (String, String)? get rangeInput => _rangeInput;
  final _fieldIssues = <String, ({String text, String message})>{};
  ({String text, String message})? issue(String key) => _fieldIssues[key];
  Set<String> get invalid => {
        if (_rangeInput != null) 'range',
        ..._fieldIssues.keys,
      };

  void editBounds(String a, String b) {
    if (_closed || controlsLocked || frozen || _recovery != null) return;
    _supersede();
    final first = _rangeInput == null;
    _rangeInput = (a, b);
    _lightTimer?.cancel();
    if (first) update();
  }

  void fieldError(String key, ({String text, String message})? issue) {
    if (_closed || controlsLocked || frozen || _recovery != null) return;
    final hadIssue = _fieldIssues.containsKey(key);
    if (issue == null) {
      _fieldIssues.remove(key);
    } else {
      _supersede();
      _fieldIssues[key] = issue;
    }
    if (hadIssue != (issue != null)) update();
  }

  void _resetInput() {
    _rangeInput = null;
    _fieldIssues.clear();
  }

  bool _insideHistory = false;
  String? _appliedSignature, _submission;
  bool get hasDraft => applied != null && !frozen;
  bool get pending => hasDraft && _appliedSignature != _signature;
  bool get canApply =>
      !frozen &&
      invalid.isEmpty &&
      !running &&
      preview != null &&
      preview != applied;
  bool get canArchive =>
      !frozen &&
      _recovery == null &&
      invalid.isEmpty &&
      !running &&
      applied != null &&
      !pending &&
      (preview == null || preview == applied);
  bool get hasChanges =>
      !frozen &&
      (hasDraft ||
          preview != null ||
          invalid.isNotEmpty ||
          selection != null ||
          _undo.isNotEmpty ||
          original?.source['parent'] != null);
  bool get fromParent => !frozen && original?.source['parent'] != null;
  bool get canUndo => !controlsLocked && _undo.isNotEmpty;
  bool get canRedo => !controlsLocked && _redo.isNotEmpty;
  AxisRange get full => preparation?.processed.range ?? original!.input.range;
  AxisRange get range => frozen ? original!.range : (selection ?? full);
  SpectrumTrace get input => preparation?.processed ?? original!.input;
  SpectrumPacket? get displayed =>
      preview ?? (pending ? null : applied) ?? original;
  String get xUnit => original?.xUnit ?? '';
  int get selectedCount {
    if (original == null) return 0;
    final positions = spectrumRows(input.x, range.$1, range.$2);
    return positions.$2 - positions.$1;
  }

  JsonMap get edit => {
        'channel': channel,
        'operation': operation,
        'options': options,
        if (original?.source['parent'] != null)
          'parent': original!.source['parent'],
        if (original?.source['parent'] != null)
          'parent_sha256': original!.source['parent_sha256'],
        if (selection != null) 'range': [selection!.$1, selection!.$2],
        if (preparation != null) 'preparation': preparation!.recipe,
      };
  String get _signature => jsonEncode(edit);
  JsonMap? _recovery;
  JsonMap? get recovery => _recovery;
  bool _draftBlocked = false;
  Timer? _saveTimer;
  Timer? _lightTimer;
  final _undo = <_History>[], _redo = <_History>[];
  int _referenceGeneration = 0;
  void update() {
    if (!_closed) notifyListeners();
  }

  /// The protection catalog may become ready after the startup tab has
  /// loaded. Bind it once, checking on-disk revision before the first write.
  void attachDraft(ToolDraftFile file) {
    if (_closed || draftFile != null || frozen) return;
    draftFile = file;
    _readDraft();
    if (hasChanges && _recovery == null) _saveSoon();
    update();
  }

  void _readDraft() {
    if (frozen || draftFile == null || _draftBlocked || _recovery != null)
      return;
    try {
      final saved = draftFile!.open();
      if (saved.isNotEmpty) {
        if (saved['v'] != 1 || saved['edit'] is! Map)
          throw const FormatException('无法恢复此版本的草稿。');
        _recovery = saved;
        _lightTimer?.cancel();
      }
    } catch (e) {
      _draftBlocked = true;
      persistenceError = '$e';
    }
  }

  void _saveSoon() {
    if (_closed ||
        frozen ||
        draftFile == null ||
        _draftBlocked ||
        _recovery != null ||
        original == null) return;
    _saveTimer?.cancel();
    _saveTimer = Timer(const Duration(milliseconds: 350), flush);
  }

  void flush() {
    if (_saveTimer == null) return;
    _saveTimer!.cancel();
    _saveTimer = null;
    if (frozen ||
        draftFile == null ||
        _draftBlocked ||
        _recovery != null ||
        original == null) return;
    try {
      draftFile!.update({
        'v': 1,
        'edit': edit,
        'method': original!.source['algorithm'],
        if (_appliedSignature != null)
          'applied': jsonDecode(_appliedSignature!),
        if (applied != null) 'review': applied!.raw['review_sha256'],
        if (applied != null && _submission != null) 'submission_id': _submission,
      });
      persistenceError = null;
    } catch (e) {
      persistenceError = '$e';
      _draftBlocked = true;
      update();
    }
  }

  JsonMap defaults(String op) => switch (op) {
        'preprocess' => {
            'baseline': 'linear',
            'smooth': 'none',
            'window': 7,
            'normalize': 'none',
            'spikes': 'none',
            'sigma': 8.0,
            'degree': 2,
            'step': 0.0,
            'derivative': 0
          },
        'fit' => {
            'threshold': 7.0,
            'distance': xrd ? 0.15 : 12.0,
            'max_peaks': 4,
            'shape': 'pseudo_voigt',
            'background': 'const',
            'share_width': false
          },
        _ => {
            'threshold': 7.0,
            'distance': xrd ? 0.15 : 12.0,
            'baseline': 'none'
          }
      };
  void _remember() {
    _lightTimer?.cancel();
    if (_insideHistory || frozen || original == null) return;
    _undo.add(_History(this));
    var count = 0;
    for (int i = _undo.length - 1; i >= 0; i--) {
      count += _undo[i].weight;
      if (i < _undo.length - 1 && (count > 500000 || _undo.length - i > 32)) {
        _undo.removeRange(0, i + 1);
        break;
      }
    }
    _redo.clear();
  }

  void history(bool redo) {
    if (controlsLocked || frozen) return;
    final source = redo ? _redo : _undo;
    if (source.isEmpty) return;
    _supersede();
    _previousPlot = null;
    _previousInput = null;
    (redo ? _undo : _redo).add(_History(this));
    source.removeLast().restore(this);
    _resetInput();
    editVersion++;
    cursor = null;
    zoom = null;
    error = notice = null;
    _saveSoon();
    update();
  }

  void _edited({bool resetControls = false}) {
    _supersede();
    if (preview != null && preview!.operation == operation) {
      _previousPlot = preview;
      _previousInput = input;
    } else if (_previousPlot?.operation != operation || !identical(_previousInput, input)) {
      _previousPlot = null;
      _previousInput = null;
    }
    preview = null;
    error = notice = null;
    if (resetControls) editVersion++;
    _saveSoon();
    update();
    if (autoPreview &&
        invalid.isEmpty &&
        operation != 'fit' &&
        selectedCount < 5001 &&
        original != null &&
        inspectTool != null &&
        !_insideHistory) {
      _lightTimer?.cancel();
      _lightTimer = Timer(const Duration(milliseconds: 650), () => calculate());
    }
  }

  /// Keep errors in unrelated fields across a combo-box or slider edit.
  /// Discard an input only when it was replaced or its control no longer
  /// applies. A sorted list of anchors/peaks no longer has stable row IDs.
  bool _retireFields(JsonMap change, JsonMap next, bool remap) {
    final before = _fieldIssues.length;
    if (before == 0) return false;
    _fieldIssues.removeWhere((key, _) {
      if (change.containsKey(key)) return true;
      if (key.startsWith('anchor-')) {
        return next['baseline'] != 'anchors' ||
            remap && change.containsKey('anchors');
      }
      if (key.startsWith('seed-')) {
        return remap && change.containsKey('initial_peaks');
      }
      if (key == 'degree') {
        return !const {'poly', 'adaptive'}.contains(next['baseline']);
      }
      if (key == 'sigma') return next['spikes'] == 'none';
      if (key == 'window') {
        const methods = {'sg', 'mean', 'median'};
        return !methods.contains(next['smooth']) &&
            !methods.contains(next['compare']);
      }
      return false;
    });
    return _fieldIssues.length != before;
  }

  void configure(JsonMap change, {bool resetControls = false}) {
    if (_closed || frozen || controlsLocked || original == null || _recovery != null) return;
    final merged = {...options, ...change}..removeWhere((k, v) => v == null);
    final cleared = _retireFields(change, merged, resetControls);
    if (jsonEncode(options) == jsonEncode(merged)) {
      if (cleared) {
        editVersion++;
        update();
      }
      return;
    }
    _remember();
    options = merged;
    _edited(resetControls: resetControls);
  }

  bool setRange(num a, num b, {bool fromText = false}) {
    if (_closed || controlsLocked || frozen || original == null || _recovery != null)
      return false;
    final lo = math.min(a.toDouble(), b.toDouble());
    final hi = math.max(a.toDouble(), b.toDouble());
    if (!lo.isFinite ||
        !hi.isFinite ||
        lo >= hi ||
        lo < full.$1 ||
        hi > full.$2) {
      error = '范围必须在 ${full.$1} – ${full.$2} $xUnit 内，且两端不同。';
      update();
      return false;
    }
    final rows = spectrumRows(input.x, lo, hi);
    if (rows.$2 == rows.$1) {
      error = '这段范围没有实测点，请扩大选区。';
      update();
      return false;
    }
    final edited = _rangeInput != null;
    _rangeInput = null;
    if (range == (lo, hi)) {
      if (edited) editVersion++;
      error = null;
      update();
      return true;
    }
    _remember();
    selection = (lo, hi) == full ? null : (lo, hi);
    cursor = rows.$1;
    if (!fromText) tableOpen = true;
    tableTab = 'input';
    editVersion++;
    _edited();
    return true;
  }

  void focusRow(int row, {bool showTable = true}) {
    if (original == null || row < 0 || row >= input.x.length) return;
    cursor = row;
    if (showTable) tableOpen = true;
    final x = input.x[row];
    if (zoom != null && (x < zoom!.$1 || x > zoom!.$2)) zoom = null;
    update();
  }

  void choose(String op, {JsonMap? overrides, bool raw = false}) {
    if (_closed || frozen || controlsLocked || original == null || _recovery != null) return;
    _lightTimer?.cancel();
    final base = !raw && op != 'preprocess'
        ? (applied?.operation == 'preprocess' && !pending
            ? applied
            : preparation)
        : null;
    final changed = op != operation || overrides != null || base != preparation;
    if (changed) {
      _remember();
      if (base != preparation) {
        preparation = base;
        selection = base?.processed.range ?? selection;
        cursor = null;
        zoom = null;
        reference = null;
        referenceId = referenceName = null;
        _referenceGeneration++;
      }
      // Null overrides remove an option, exactly as in configure(). A null
      // anchor field would be submitted as a manual-baseline request.
      final keep = op == operation && base == null && !raw;
      options = {...(keep ? options : defaults(op)), ...?overrides}
        ..removeWhere((_, value) => value == null);
      if (keep) {
        _retireFields(overrides ?? const {}, options, true);
      } else {
        _fieldIssues.clear();
      }
      operation = op;
    }
    inspectTool = op;
    mode = 'range';
    if (changed)
      _edited(resetControls: true);
    else
      update();
  }

  /// Copy exactly one request, never merge a live peak seed or anchor list
  /// into it. History treats the bounds and options as one reversible edit.
  bool copyPreview(SpectrumActivity a) {
    final p = a.parameters;
    final bounds = a.range;
    if (_closed ||
        frozen ||
        running ||
        original == null ||
        _recovery != null ||
        hasDraft ||
        invalid.isNotEmpty ||
        a.running ||
        a.action != 'preview' ||
        a.project != project ||
        a.asset != key ||
        a.channel != channel ||
        a.unit != xUnit ||
        !const {'preprocess', 'peaks', 'fit'}.contains(a.operation) ||
        a.operation != p['operation'] ||
        p['options'] is! Map ||
        jsonEncode(p['source']) != jsonEncode(original!.source) ||
        jsonEncode(p['preparation']) != jsonEncode(preparation?.recipe) ||
        bounds == null ||
        !(bounds.$1 >= full.$1 &&
            bounds.$2 <= full.$2 &&
            bounds.$1 < bounds.$2)) {
      return false;
    }
    final rows = spectrumRows(input.x, bounds.$1, bounds.$2);
    if (rows.$1 == rows.$2) return false;
    final snapshot = jsonDecode(jsonEncode(p['options'])) as JsonMap;
    _remember();
    operation = a.operation;
    inspectTool = operation;
    mode = 'range';
    options = snapshot;
    selection = bounds == full ? null : bounds;
    zoom = null;
    cursor = rows.$1;
    tableTab = 'input';
    _edited(resetControls: true);
    return true;
  }

  Future<void> open(
      {int channelIndex = 0,
      bool restoreDraft = true,
      String? parent,
      String? parentDigest,
      bool rememberChange = true}) async {
    if (_closed || running) return;
    _lightTimer?.cancel();
    if (restoreDraft && original == null) _readDraft();
    final data = await _invoke(
        frozen ? 'restore' : 'read',
        {
          if (frozen) 'result': result else 'channel': channelIndex,
          if (parent != null) 'parent': parent,
        },
        checkIdentity: false);
    if (_closed || data == null) return;
    if (data.source['channel'] is! int ||
        (!frozen && data.source['channel'] != channelIndex) ||
        data.source['parent'] != parent && !frozen ||
        frozen && data.result != result ||
        parentDigest != null && data.source['parent_sha256'] != parentDigest) {
      error = '恢复的通道或版本不匹配，请重新选择原件。';
      update();
      return;
    }
    _saveTimer?.cancel();
    _saveTimer = null;
    _previousPlot = null;
    _previousInput = null;
    original = data;
    channel = data.source['channel'];
    _resetInput();
    hidden.clear();
    mode = 'range';
    tableTab = 'input';
    tableOpen = sheetRequested = false;
    operation = data.operation ?? 'peaks';
    options = {...defaults(operation), ...?data.raw['options'] as Map?};
    _undo.clear();
    _redo.clear();
    selection = zoom = null;
    reference = null;
    referenceId = referenceName = null;
    _referenceGeneration++;
    applied = preview = preparation = null;
    _submission = null;
    _appliedSignature = null;
    cursor = null;
    inspectTool = frozen ? 'archive' : null;
    editVersion++;
    if (!restoreDraft && rememberChange) _saveSoon();
    update();
  }

  Future<void> discard() async {
    if (_closed || frozen || running || _recovery != null || original == null)
      return;
    await open(
        channelIndex: channel, restoreDraft: false, rememberChange: false);
    if (_closed || error != null || fromParent) return;
    try {
      if (!_draftBlocked) draftFile?.update(null);
    } catch (e) {
      persistenceError = '$e';
      _draftBlocked = true;
    }
    update();
  }

  void skipRecovery() {
    if (_recovery == null || running) return;
    try {
      draftFile?.update(null);
      _recovery = null;
      persistenceError = null;
    } catch (e) {
      persistenceError = '$e';
    }
    update();
  }

  /// Only parameters and review digests are persisted. Do not display stale
  /// points as an accepted calculation after a restart or a method upgrade.
  Future<void> recover() async {
    final saved = _recovery;
    if (saved == null || running || frozen || original == null) return;
    try {
      if (saved['method'] != original!.source['algorithm']) {
        throw const FormatException('算法版本已更改，请核对原始参数并重新计算。');
      }
      final current = JsonMap.from(saved['edit']);
      final accepted = saved['applied'] as Map?;
      final ch = current['channel'] as int;
      if (ch != channel || current['parent'] != original!.source['parent']) {
        await open(
            channelIndex: ch, restoreDraft: false, parent: current['parent']);
        if (_closed || ch != channel || error != null) return;
      }
      if (current['parent_sha256'] != original!.source['parent_sha256'])
        throw const FormatException('上游版本摘要不一致。');
      _insideHistory = true;
      Future<void> loadEdit(Map editState, {bool evaluate = false}) async {
        if (editState['channel'] != channel)
          throw const FormatException('草稿通道异常。');
        final prep = editState['preparation'];
        preparation = null;
        if (prep != null) {
          final computed = await _invoke('preview', {
            'source': original!.source,
            'operation': 'preprocess',
            'range': prep['range'],
            'options': prep['options']
          });
          if (computed == null ||
              computed.raw['review_sha256'] != prep['review_sha256']) {
            throw const FormatException('预处理结果与上次不符，请保留并复核草稿。');
          }
          preparation = computed;
        }
        if (_closed) return;
        final bounds = editState['range'];
        selection = bounds == null
            ? null
            : ((bounds[0] as num).toDouble(), (bounds[1] as num).toDouble());
        if (!(range.$1 >= full.$1 &&
            range.$2 <= full.$2 &&
            range.$1 < range.$2 &&
            selectedCount >= 1)) {
          throw const FormatException('草稿选区与原件不符。');
        }
        operation = editState['operation'];
        if (!const {'preprocess', 'fit', 'peaks'}.contains(operation))
          throw const FormatException('草稿操作未知。');
        options = JsonMap.from(editState['options'])
          ..removeWhere((_, value) => value == null);
        if (evaluate) {
          final data = await _invoke('preview', _calculation);
          if (data == null || data.raw['review_sha256'] != saved['review']) {
            throw const FormatException('已应用的试算与上次不符，请核对方法、单位和原件。');
          }
          preview = applied = data;
          _submission = saved['submission_id'] as String? ?? data.raw['request_id'];
          _appliedSignature = _signature;
        }
      }

      if (accepted != null) await loadEdit(accepted, evaluate: true);
      if (_closed) return;
      if (accepted == null || jsonEncode(current) != _appliedSignature) {
        await loadEdit(current);
        preview = null;
      }
      if (_closed) return;
      inspectTool = operation;
      _recovery = null;
      editVersion++;
      notice = '已恢复草稿，尚未归档。';
    } catch (e) {
      preparation = preview = applied = null;
      _submission = null;
      _appliedSignature = null;
      selection = null;
      operation = 'peaks';
      options = defaults('peaks');
      error = '恢复中止 · $e';
    } finally {
      _insideHistory = false;
      update();
    }
  }

  JsonMap get _calculation => {
        'source': original!.source,
        'operation': operation,
        'range': [range.$1, range.$2],
        'options': options,
        if (preparation != null) 'preparation': preparation!.recipe,
      };
  Future<void> calculate() async {
    if (_closed || original == null || frozen || running || _recovery != null)
      return;
    if (invalid.isNotEmpty) {
      error = '请先修正标红的参数或确认数值范围。';
      update();
      return;
    }
    _lightTimer?.cancel();
    final version = ++_previewRevision, request = _signature;
    final data = await _invoke('preview', _calculation, replaceable: true);
    if (_closed || data == null || version != _previewRevision ||
        request != _signature || invalid.isNotEmpty || running) return;
    _previousPlot = null;
    _previousInput = null;
    preview = data;
    if (data.rows.isNotEmpty && operation != 'preprocess') {
      tableOpen = true;
      tableTab = 'peaks';
    }
    inspectTool = operation;
    update();
  }

  void apply() {
    if (!canApply || _recovery != null) return;
    _remember();
    applied = preview;
    _submission = preview!.raw['request_id'];
    _appliedSignature = _signature;
    notice = '已应用至当前草稿。归档后可在结果历史中查看。';
    _saveSoon();
    update();
  }

  Future<void> archive() async {
    if (!canArchive || _recovery != null) return;
    // Save the same submission identity before a network interruption or
    // restart can separate a successful commit from its acknowledgement.
    flush();
    final data = await _invoke('archive', {
      ..._calculation,
      if (_submission != null) 'submission_id': _submission,
      'review_sha256': applied!.raw['review_sha256'],
      if (applied!.raw['method'] != null) 'method': applied!.raw['method']
    });
    if (_closed || data == null) return;
    if (data.result == null || data.result!.isEmpty) {
      error = '未收到归档版本，请在样品中核对。';
      update();
      return;
    }
    _saveTimer?.cancel();
    _saveTimer = null;
    try {
      if (!_draftBlocked) draftFile?.update(null);
    } catch (e) {
      persistenceError = '$e';
    }
    notice = '已归档 · v${data.raw['version']}';
    preview = applied = preparation = null;
    _submission = null;
    selection = zoom = null;
    cursor = null;
    _appliedSignature = null;
    _undo.clear();
    _redo.clear();
    update();
    onArchived?.call(data);
    // An analysis on a frozen preprocessing result must not silently
    // become the input the next time the researcher chooses the raw tab.
    if (fromParent && !_closed)
      await open(
          channelIndex: channel, restoreDraft: false, rememberChange: false);
  }

  Future<void> export(String format) async {
    if (_closed ||
        running ||
        original == null ||
        _recovery != null ||
        invalid.isNotEmpty ||
        (!frozen && (hasDraft || preview != null || fromParent))) return;
    final a = _start('export');
    try {
      final response = await api.postJson(path, {
        ..._envelope('export', a.request),
        'source': original!.source,
        'format': format,
        'range': [range.$1, range.$2],
        if (frozen) 'result': result,
      });
      if (_closed || task != a) return;
      _assertReply(response, a);
      if (response['path'] is! String ||
          response['path'].isEmpty ||
          response['result'] != result ||
          !_sameBounds(response['range']) ||
          response['points'] != selectedCount) {
        throw const FormatException('输出版本或范围不一致，请核对目标文件。');
      }
      notice = '已导出 ${response['points']} 点 · ${response['path']}';
      _finish(a, 'done', notice!);
    } on ExportCancelled {
      notice = '已取消导出';
      _finish(a, 'cancelled', notice!);
    } catch (e) {
      _failed(a, e);
    }
  }

  /// A reference is an overlay only. Never align by index, silently rescale
  /// intensity, or let an overlay add inputs to the current computation.
  Future<void> overlay(String sample, Map other, String label,
      {int otherChannel = 0, bool english = false}) async {
    String t(String zh, String en) => english ? en : zh;
    if (_closed || original == null || running) return;
    final target = original;
    final currentInput = input;
    final generation = ++_referenceGeneration;
    bool stale() => _closed || generation != _referenceGeneration || target != original || currentInput != input;
    final request = _next();
    try {
      final reply = await api.postJson(path, {
        'action': 'read',
        'project': sample,
        'asset': other['id'],
        'request_id': request,
        'channel': otherChannel,
      });
      if (stale()) return;
      final candidate = SpectrumPacket(JsonMap.from(reply));
      if (reply['request_id'] != request ||
          reply['project'] != sample ||
          reply['asset'] != other['id'] ||
          candidate.source['sha256'] != other['sha256'] ||
          candidate.source['channel'] != otherChannel) {
        throw FormatException(t('对照谱的来源或通道已变，请重新选择。', 'Source or channel changed. Select the reference again.'));
      }
      if (candidate.source['kind'] != kind) {
        throw FormatException(t('测量技术不同。请选择同一技术的对照谱。', 'Choose a reference measured with the same technique.'));
      }
      if (candidate.xUnit.trim().isEmpty || xUnit.trim().isEmpty) {
        throw FormatException(t('横轴单位未确认。请核对两条谱的测量技术和单位。', 'Check the technique and X units of both spectra.'));
      }
      if (candidate.xUnit != xUnit) {
        throw FormatException(t('横轴单位不一致（$xUnit 和 ${candidate.xUnit}）。请核对横坐标。', 'X units differ ($xUnit and ${candidate.xUnit}). Check the X axes.'));
      }
      final missing = input.unit.trim().isEmpty;
      final refMissing = candidate.yUnit.trim().isEmpty;
      if (missing || refMissing) {
        final which = missing && refMissing ? t('两条谱', 'Both spectra')
            : missing ? t('当前谱', 'Current spectrum') : t('对照谱', 'Reference spectrum');
        throw FormatException(t('${which}的强度单位未确认。请核对原件，重新导入时填写“强度单位”。',
            '$which · unknown intensity unit. Check the source and specify the intensity unit on import.'));
      }
      if (candidate.yUnit != input.unit) {
        throw FormatException(t('强度单位不一致（${input.unit} 和 ${candidate.yUnit}）。请选择相同单位的对照谱。',
            'Intensity units differ (${input.unit} and ${candidate.yUnit}). Choose matching units.'));
      }
      if (candidate.input.range.$2 <= full.$1 || candidate.input.range.$1 >= full.$2) {
        throw FormatException(t('两条谱没有重叠区间。请选择横轴范围有交集的对照谱。',
            'No overlapping interval. Choose a reference with a shared X range.'));
      }
      reference = candidate.input;
      referenceId =
          jsonEncode([sample, other['id'], other['sha256'], otherChannel]);
      referenceName = label;
      error = null;
      notice = t('仅叠加显示，保留原始采样点。对照谱不参与计算。', 'Display only. Original sampling retained. The reference is excluded from analysis.');
    } catch (e) {
      if (stale()) return;
      error = e is FormatException ? e.message : e.toString();
    }
    update();
  }

  void clearReference() {
    _referenceGeneration++;
    reference = null;
    referenceId = referenceName = null;
    notice = null;
    update();
  }

  JsonMap _envelope(String action, String request) => {
        'action': action,
        'project': project,
        'asset': key,
        'request_id': request
      };
  SpectrumActivity _start(String action, [JsonMap? request, bool replaceable = false]) {
    error = notice = null;
    // A replay during recovery can describe the intermediate preprocessing
    // step, not the tool currently displayed by the inspector.
    final sent = action == 'preview' ? request : null;
    final bounds = sent?['range'];
    final a = SpectrumActivity(
        action,
        asset['name']?.toString() ?? key,
        _next(),
        project,
        key,
        sent?['operation'] ?? operation,
        bounds == null
            ? (original == null ? null : range)
            : ((bounds[0] as num).toDouble(), (bounds[1] as num).toDouble()),
        xUnit,
        channel,
        sent == null ? edit : jsonDecode(jsonEncode(sent)) as JsonMap);
    task = a;
    _livePreview = replaceable ? a : null;
    onActivity?.call(a);
    update();
    return a;
  }

  void _finish(SpectrumActivity a, String state, String message) {
    a.state = state;
    a.message = message;
    a.finished = DateTime.now();
    if (!_closed) onActivity?.call(a);
    update();
  }

  void _failed(SpectrumActivity a, Object e) {
    if (a.state == 'cancelling') {
      notice = '操作已取消。';
      _finish(a, 'cancelled', notice!);
    } else {
      error = e is FormatException ? e.message : e.toString();
      _finish(a, 'failed', error!);
    }
  }

  void _assertReply(Map reply, SpectrumActivity a) {
    if (reply['request_id'] != a.request ||
        reply['project'] != project ||
        reply['asset'] != key) {
      throw const FormatException('收到不匹配的任务或样品，已忽略。');
    }
  }

  bool _sameBounds(dynamic pair) =>
      pair is List &&
      pair.length == 2 &&
      pair[0] == range.$1 &&
      pair[1] == range.$2;

  Future<SpectrumPacket?> _invoke(String action, JsonMap params,
      {bool checkIdentity = true, bool replaceable = false}) async {
    if (_closed || running) return null;
    final a = _start(action, params, replaceable);
    if (_closed || task != a || !a.running) return null;
    try {
      final reply = await api
          .postJson(path, {..._envelope(action, a.request), ...params});
      if (_closed || task != a || !a.running) return null;
      _assertReply(reply, a);
      if (reply['cancelled'] == true ||
          a.state == 'cancelling' && action != 'archive') {
        _finish(a, 'cancelled', '试算已取消');
        return null;
      }
      final data = SpectrumPacket(JsonMap.from(reply));
      if (action == 'archive' &&
          (data.result == null || data.result!.trim().isEmpty ||
           reply['version'] is! int || reply['version'] < 1 ||
           reply['review_sha256'] != params['review_sha256'] ||
           reply['output_sha256'] is! String ||
           !RegExp(r'^[0-9a-f]{64}$').hasMatch(reply['output_sha256']))) {
        throw const FormatException('归档回执与已确认的预览不匹配，请保留草稿并核对历史版本。');
      }
      final s = data.source;
      if (s['sha256'] != asset['sha256'] ||
          asset['sha256'] == null ||
          s['kind'] != kind ||
          s['asset'] != key ||
          s['project'] != project ||
          s['x_unit'] !=
              switch (kind) { 'xrd' => '°', 'uvvis' => 'nm', _ => 'cm⁻¹' } ||
          params['origin'] != null &&
              (s['channel'] != channel ||
                  data.raw['method']?['method_sha256'] !=
                      params['method_sha256'] ||
                  data.raw['method']?['project'] !=
                      params['origin']['project'] ||
                  data.raw['method']?['result'] !=
                      params['origin']['result']) ||
          checkIdentity &&
              (s['channel'] != channel ||
                  data.operation != params['operation'] ||
                  data.range.$1 != params['range'][0] ||
                  data.range.$2 != params['range'][1] ||
                  data.raw['review_sha256'] is! String ||
                  (params['preparation'] == null &&
                      s['parent'] != original!.source['parent']))) {
        throw const FormatException('来源、单位、方法或范围已改变。请重新打开原件核对。');
      }
      a.result = data.result;
      _finish(a, 'done', '${data.input.x.length} 点');
      return data;
    } catch (e) {
      if (!_closed && task == a && a.running) _failed(a, e);
      return null;
    }
  }

  Future<JsonMap?> inspectMethod(String sample, String version) async {
    if (running || original == null || frozen || _closed || _recovery != null)
      return null;
    final a = _start('method');
    try {
      final source = original!.source;
      final data = JsonMap.from(await api.postJson(path, {
        ..._envelope('method', a.request),
        'source': source,
        'origin': {'project': sample, 'result': version}
      }));
      if (_closed || task != a) return null;
      _assertReply(data, a);
      if (data['source']?['sha256'] != source['sha256'] ||
          data['source']?['channel'] != channel ||
          data['origin']?['project'] != sample ||
          data['origin']?['result'] != version ||
          data['method_sha256'] is! String)
        throw const FormatException('待复用方法的来源不一致。');
      _finish(a, 'done', data['summary'] ?? '');
      return data;
    } catch (e) {
      _failed(a, e);
      return null;
    }
  }

  Future<void> previewMethod(JsonMap descriptor) async {
    if (_closed || running || frozen || original == null || _recovery != null)
      return;
    final data = await _invoke(
        'preview',
        {
          'source': original!.source,
          'origin': descriptor['origin'],
          'method_sha256': descriptor['method_sha256']
        },
        checkIdentity: false);
    if (_closed || data == null) return;
    final before = data.raw['preparation_preview'];
    final prep = before == null ? null : SpectrumPacket(JsonMap.from(before));
    if (data.operation != descriptor['operation'] ||
        data.range.$1 != descriptor['range'][0] ||
        data.range.$2 != descriptor['range'][1] ||
        (prep == null) != (descriptor['preparation'] == null) ||
        prep != null &&
            (prep.source['sha256'] != original!.source['sha256'] ||
                prep.source['channel'] != channel)) {
      error = '已拒绝不一致的复用方法或预处理版本。';
      update();
      return;
    }
    _remember();
    operation = data.operation!;
    inspectTool = operation;
    options = JsonMap.from(data.raw['options']);
    preparation = prep;
    selection = data.range;
    cursor = null;
    zoom = null;
    mode = 'range';
    preview = data;
    clearReference();
    _resetInput();
    editVersion++;
    tableOpen = data.rows.isNotEmpty;
    tableTab = tableOpen ? 'peaks' : 'input';
    _saveSoon();
    update();
  }

  Future<void> cancel() async {
    final a = task;
    if (a == null || !cancellable) return;
    a.state = 'cancelling';
    update();
    try {
      final reply = await api.postJson(
          path, {..._envelope('cancel', _next()), 'target_id': a.request});
      if (!_closed && a.running && reply['cancelled'] != true) {
        a.state = 'running';
        notice = '尚未停止，正在核对任务状态。';
        update();
      }
    } catch (e) {
      if (!_closed && a.running) {
        a.state = 'running';
        error = '未能取消 · $e';
        update();
      }
    }
  }

  @override
  void dispose() {
    _closed = true;
    _supersede();
    flush();
    super.dispose();
  }
}

class _History {
  _History(SpectrumDocument doc)
      : op = doc.operation,
        options = doc.options,
        range = doc.selection,
        preview = doc.preview,
        applied = doc.applied,
        prep = doc.preparation,
        submission = doc._submission,
        signature = doc._appliedSignature,
        tool = doc.inspectTool;
  final JsonMap options;
  final String op;
  final String? signature, tool, submission;
  final AxisRange? range;
  final SpectrumPacket? preview, applied, prep;
  int get weight => {preview, applied, prep}
      .whereType<SpectrumPacket>()
      .fold(0, (n, p) => n + p.traces.fold<int>(0, (m, t) => m + t.x.length));
  void restore(SpectrumDocument doc) {
    doc.operation = op;
    doc.options = options;
    doc.selection = range;
    doc.preview = preview;
    doc.applied = applied;
    doc.preparation = prep;
    doc._appliedSignature = signature;
    doc._submission = submission;
    doc.inspectTool = tool;
    doc.clearReference();
  }
}
