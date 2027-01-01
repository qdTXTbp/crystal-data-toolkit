import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;
import 'dart:typed_data';

import 'package:flutter/foundation.dart' show listEquals, mapEquals;
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'command_icons.dart';
import 'drag_guard.dart';

import '../api.dart';
import 'gem_dialog.dart' show gemLabel, GemLinks;
import 'microscopy.dart'
    show MicroAnnotations, microOp, microPath, microWarning;
import 'studio_controls.dart';
import 'tool_session.dart';

part 'micro_import.dart';
part 'micro_geometry.dart';
part 'micro_studio_view.dart';

const _kinds = {'scale', 'length', 'angle', 'area'};
const _units = {'μm', 'mm', 'nm'};
const _layers = {
  'image',
  'scale',
  'length',
  'angle',
  'area',
  'labels',
  'markers'
};
const _analysisPath = '/api/desktop/project/analyze';

/// Keep calibration and view state per observation, even for duplicate images.
/// The independent tool owns its own draft. Neither editor replaces the other.
class MicroStudioSessions {
  MicroStudioSessions(this.api, this.directory);
  final Api api;
  final Directory? Function() directory;
  final Map<ToolWindowKey, MicroDocument> items = {};
  bool get working => items.values.any((d) => d.saving);
  bool _closed = false;

  static ToolWindowKey key(String project, Map asset, Map? record) =>
      ToolWindowKey(
          'micro-studio',
          project,
          asset['id'],
          jsonEncode([
            asset['sha256'],
            record?['id'],
            record?['params']?['provenance']?['output_sha256'],
          ]));

  MicroDocument obtain(String project, Map asset, Map? record) {
    final id = key(project, asset, record);
    final existing = items.remove(id);
    if (existing != null) {
      items[id] = existing;
      return existing;
    }
    // A full-resolution display copy can be large. Release inactive clean
    // documents first, never in-progress drafts or a paired reference pane.
    while (items.length >= 6) {
      final victim = items.entries
          .where((e) =>
              e.value._idle && !items.values.any((d) => d.companion == e.value))
          .firstOrNull;
      if (victim == null) break;
      items.remove(victim.key)?.dispose();
    }
    final root = directory();
    final doc = MicroDocument(
        api: api,
        project: project,
        asset: asset,
        record: record,
        draft: root == null ? null : ToolDraftFile(root, id));
    items[id] = doc;
    scheduleMicrotask(() {
      if (!_closed && items[id] == doc) unawaited(doc.open());
    });
    return doc;
  }

  void flush() {
    for (final doc in items.values) {
      doc.flush();
    }
  }

  void dispose() {
    _closed = true;
    for (final doc in items.values) {
      doc.dispose();
    }
    items.clear();
  }
}

List<List<double>> _encode(Iterable<Offset> points) => [
      for (final p in points) [p.dx, p.dy]
    ];
int _maxPoints(String kind) =>
    switch (kind) { 'angle' => 3, 'area' => 128, _ => 2 };
int _minPoints(String kind) => kind == 'area' ? 3 : _maxPoints(kind);
bool _validReference(double? value) =>
    value != null && value.isFinite && value >= 1e-9 && value <= 1e12;
String _value(num value) {
  final text = value.toStringAsPrecision(7);
  if (text.contains('e') || !text.contains('.')) return text;
  return text.replaceFirst(RegExp(r'\.?0+$'), '');
}

String _microLabel(String key, bool english) {
  final names = <String, (String, String)>{
    'image': ('原图', 'Source image'),
    'scale': ('校准标尺', 'Calibration'),
    'length': ('长度', 'Length'),
    'angle': ('夹角', 'Angle'),
    'area': ('投影面积 ROI', 'ROI area'),
    'labels': ('注释', 'Labels'),
    'markers': ('顶点标记', 'Vertices'),
  };
  return english ? names[key]!.$2 : names[key]!.$1;
}

class MicroRegion {
  const MicroRegion(this.kind, this.points, this.label);
  final String kind, label;
  final List<Offset> points;
  Map<String, dynamic> get json =>
      {'kind': kind, 'label': label, 'points': _encode(points)};
}

/// A viewport is relative to the fitted display. It is never part of a
/// calibration and cannot enter the persisted scientific parameters.
class MicroCamera {
  double zoom = 1;
  Offset center = const Offset(.5, .5);
  Rect destination(Size size, Size pixels) {
    final fit =
        math.min(size.width / pixels.width, size.height / pixels.height);
    final scaled = pixels * (fit * zoom);
    return Rect.fromLTWH(
        size.width / 2 - center.dx * scaled.width,
        size.height / 2 - center.dy * scaled.height,
        scaled.width,
        scaled.height);
  }

  Offset? pixelAt(Offset p, Size size, Size pixels) {
    final rect = destination(size, pixels);
    if (!rect.contains(p)) return null;
    return Offset((p.dx - rect.left) * pixels.width / rect.width,
        (p.dy - rect.top) * pixels.height / rect.height);
  }

  void update(num factor, Offset location) {
    zoom = factor.clamp(1, 48).toDouble();
    center = zoom == 1
        ? const Offset(.5, .5)
        : Offset(location.dx.clamp(0, 1).toDouble(),
            location.dy.clamp(0, 1).toDouble());
  }

  void focus(List<Offset> points, Size pixels) {
    double x = 1, y = 1, right = 0, bottom = 0;
    for (final p in points) {
      x = math.min(x, p.dx / pixels.width);
      y = math.min(y, p.dy / pixels.height);
      right = math.max(right, p.dx / pixels.width);
      bottom = math.max(bottom, p.dy / pixels.height);
    }
    update(
        (.68 / math.max(.025, math.max(right - x, bottom - y)))
            .clamp(1.0, 16.0),
        Offset((x + right) / 2, (y + bottom) / 2));
  }
}

class MicroDocument extends ChangeNotifier {
  MicroDocument(
      {required this.api,
      required this.project,
      required this.asset,
      Map? record,
      this.draft})
      : record = record == null
            ? null
            : {
                'id': record['id'], 'asset': record['asset'],
                'project': record['project'],
                'operation': record['operation'], 'params': record['params'],
                // Do not retain a second image from a full analysis result.
                'data': {
                  for (final key in ['rows', 'warnings', 'photo_sha256'])
                    key: record['data']?[key]
                },
              };
  final Api api;
  final String project;
  final Map asset;
  final Map? record;
  final ToolDraftFile? draft;
  final camera = MicroCamera();
  final layers = Set<String>.of(_layers);
  MicroDocument? companion;
  bool linked = false;

  bool loaded = false, loading = false, saving = false, calculating = false;
  bool dirty = false,
      restored = false,
      stale = false,
      confirmed = false,
      _closed = false;
  bool _blocked = false, _needsSave = false;
  String? error, persistenceError, recordedAt;
  Timer? _timer;
  int _revision = 0, _request = 0;
  Uint8List? image;
  Size native = Size.zero;
  String? photoHash;
  String photoName = '';
  Map fields = {};
  List<Map> related = [];
  String length = '',
      source = '',
      magnification = '',
      direction = '',
      unit = 'μm';
  String tool = 'scale', label = '';
  List<Offset> bar = [], points = [];
  List<MicroRegion> items = [];
  final _undo = <_MicroGeometry>[], _redo = <_MicroGeometry>[];
  int? chosen, editing;
  Map? preview;
  bool get hasPhoto => image != null && photoHash != null;
  bool get frozen => record?['operation'] == microOp && !dirty;
  bool get editable => hasPhoto && !frozen && !saving;
  int get revision => _revision;
  bool get _idle =>
      !hasListeners &&
      !dirty &&
      !saving &&
      !loading &&
      !calculating &&
      !_blocked &&
      !_needsSave;
  bool get inProgress =>
      points.isNotEmpty || editing != null || label.trim().isNotEmpty;
  bool get validBar => bar.length == 2 && (bar.last - bar.first).distance >= 2;
  double? get reference => double.tryParse(length.trim());
  double? get scale => validBar && _validReference(reference)
      ? reference! / (bar.last - bar.first).distance
      : null;
  bool get validCalibration =>
      scale != null &&
      source.trim().isNotEmpty &&
      source.trim().length <= 200 &&
      magnification.trim().isNotEmpty &&
      magnification.trim().length <= 80 &&
      direction.trim().isNotEmpty &&
      direction.trim().length <= 80;
  bool get canApply =>
      editable &&
      points.length >= _minPoints(tool) &&
      (tool == 'scale' || editing != null || items.length < 64);
  bool get canPreview =>
      editable &&
      !calculating &&
      !inProgress &&
      confirmed &&
      validCalibration &&
      items.isNotEmpty &&
      recordedAt != null;
  bool get canArchive => canPreview && preview != null;
  bool get savedDraft => dirty && draft != null && !_needsSave && !_blocked;
  List get rows =>
      (frozen ? record?['data']?['rows'] : preview?['data']?['rows'])
          as List? ??
      const [];
  List get warnings =>
      (frozen ? record?['data']?['warnings'] : preview?['data']?['warnings'])
          as List? ??
      const [];
  String get version =>
      '${record?['params']?['provenance']?['version'] ?? '—'}';
  Map<String, dynamic> get _identity => {
        'project': project,
        'asset': asset['id'],
        'asset_sha256': asset['sha256']
      };

  void _notify() {
    if (!_closed) notifyListeners();
  }

  Future<void> open() async {
    if (_closed || loaded || loading) return;
    loading = true;
    error = null;
    final request = ++_request;
    _notify();
    try {
      final r = await api
          .postJson(microPath, {..._identity, 'action': 'document'}) as Map;
      if (_closed || request != _request) return;
      if (r['project'] != project ||
          r['asset'] != asset['id'] ||
          r['asset_sha256'] != asset['sha256'] ||
          (record != null &&
              (record!['asset'] != asset['id'] ||
                  (record!['project'] != null &&
                      record!['project'] != project)))) {
        throw const FormatException('观察记录已更改，请重新打开当前照片。');
      }
      fields = r['fields'] as Map;
      related = List<Map>.from(r['related'] ?? const []);
      if (r['has_photo'] == true) {
        final digest = r['photo_sha256'];
        final expected = record?['params']?['photo_sha256'] ??
            record?['data']?['photo_sha256'];
        if (digest is! String ||
            digest.isEmpty ||
            (expected != null && expected != digest)) {
          throw const FormatException('照片版本与观察记录不一致。');
        }
        native = Size(
            (r['width'] as num).toDouble(), (r['height'] as num).toDouble());
        if (native.isEmpty || !native.isFinite)
          throw const FormatException('无效的照片尺寸。');
        photoName = r['photo_name'] ?? asset['name'];
        photoHash = digest;
        image = base64Decode(r['image'] as String);
        _reset();
        _restoreDraft();
      } else if (record?['operation'] == microOp ||
          record?['data']?['photo_sha256'] != null) {
        throw const FormatException('无法核对显微测量对应的照片。');
      }
      loaded = true;
    } catch (e) {
      image = null;
      photoHash = null;
      error = e.toString();
    } finally {
      if (!_closed && request == _request) {
        loading = false;
        _notify();
      }
    }
  }

  bool _inside(Offset p) =>
      p.dx.isFinite &&
      p.dy.isFinite &&
      p.dx >= 0 &&
      p.dy >= 0 &&
      p.dx <= native.width &&
      p.dy <= native.height;
  List<Offset> _decode(dynamic input, String kind, {bool complete = true}) {
    if (input is! List ||
        input.length > _maxPoints(kind) ||
        (complete && input.length < _minPoints(kind))) {
      throw const FormatException('请检查图像测量的点数。');
    }
    final decoded = <Offset>[];
    for (final p in input) {
      if (p is! List || p.length != 2 || p[0] is! num || p[1] is! num) {
        throw const FormatException('测量点格式错误。');
      }
      final point = Offset(p[0].toDouble(), p[1].toDouble());
      if (!_inside(point) || decoded.contains(point))
        throw const FormatException('测量点越界或重复。');
      decoded.add(point);
    }
    return decoded;
  }

  List<MicroRegion> _regions(dynamic list) {
    if (list is! List || list.length > 64)
      throw const FormatException('测量列表无效。');
    return [for (final item in list) _region(item)];
  }

  MicroRegion _region(Map item) {
    final k = item['kind'];
    if (!_kinds.contains(k) ||
        k == 'scale' ||
        item['label'] is! String ||
        (item['label'] as String).length > 60) {
      throw const FormatException('测量类型或名称无效。');
    }
    return MicroRegion(k, _decode(item['points'], k), item['label']);
  }

  void _reset() {
    _undo.clear();
    _redo.clear();
    final archived = record?['operation'] == microOp;
    final params = archived ? record!['params'] as Map : const {};
    final c = params['calibration'] as Map? ?? const {};
    if (archived &&
        (!_units.contains(c['unit']) ||
            params['photo_sha256'] != photoHash ||
            (params['asset_sha256'] != null &&
                params['asset_sha256'] != asset['sha256']))) {
      throw const FormatException('测量与原图的标尺来源不符。');
    }
    bar = archived ? _decode(c['points'], 'scale') : [];
    items = _regions(params['items'] ?? []);
    length = c['length']?.toString() ?? '';
    source = c['source'] ?? '';
    unit = c['unit'] ?? 'μm';
    direction = c['direction'] ?? '';
    magnification = c['magnification'] ?? '';
    recordedAt = c['recorded_at'];
    confirmed = archived;
    tool = archived ? 'length' : 'scale';
    points = [];
    label = '';
    editing = chosen = null;
    preview = null;
    stale = false;
    dirty = false;
    restored = false;
    error = null;
  }

  Map<String, dynamic> get _snapshot => {
        'schema': 1,
        ..._identity,
        'photo_sha256': photoHash,
        'width': native.width,
        'height': native.height,
        'parent': record?['id'],
        'length': length,
        'unit': unit,
        'source': source,
        'magnification': magnification,
        'direction': direction,
        'recorded_at': recordedAt,
        'bar': _encode(bar),
        'tool': tool,
        'label': label,
        'points': _encode(points),
        'editing': editing,
        'items': [for (final item in items) item.json],
      };

  void _restoreDraft() {
    if (draft == null) return;
    try {
      final saved = draft!.open();
      if (saved.isEmpty) return;
      final mode = saved['tool'];
      final index = saved['editing'];
      if (saved['schema'] != 1 ||
          saved['project'] != project ||
          saved['asset'] != asset['id'] ||
          saved['asset_sha256'] != asset['sha256'] ||
          saved['parent'] != record?['id'] ||
          saved['photo_sha256'] != photoHash ||
          saved['width'] != native.width ||
          saved['height'] != native.height ||
          !_kinds.contains(mode) ||
          !_units.contains(saved['unit']) ||
          (saved['recorded_at'] != null &&
              (saved['recorded_at'] is! String ||
                  DateTime.tryParse(saved['recorded_at']) == null))) {
        throw const FormatException('草稿与原件、照片、尺寸或方法不匹配。');
      }
      for (final field in const {
        'length': 48,
        'source': 200,
        'magnification': 80,
        'direction': 80,
        'label': 60
      }.entries) {
        final value = saved[field.key];
        if (value is! String || value.length > field.value)
          throw const FormatException('草稿字段无效。');
      }
      final regions = _regions(saved['items']);
      final scale = _decode(saved['bar'], 'scale', complete: false);
      final pending = _decode(saved['points'], mode, complete: false);
      if (scale.length == 1 ||
          scale.length == 2 && (scale.first - scale.last).distance < 2 ||
          (index != null &&
              (index is! int ||
                  index < 0 ||
                  index >= regions.length ||
                  regions[index].kind != mode))) {
        throw const FormatException('草稿标尺或对象无效。');
      }
      tool = mode;
      editing = index;
      chosen = index;
      length = saved['length'];
      unit = saved['unit'];
      source = saved['source'];
      magnification = saved['magnification'];
      direction = saved['direction'];
      recordedAt = saved['recorded_at'];
      label = saved['label'];
      bar = scale;
      points = pending;
      items = regions;
      // Restoring a draft never restores a computed row or a previous consent.
      confirmed = false;
      dirty = restored = true;
      stale = items.isNotEmpty;
    } catch (e) {
      persistenceError = '未采用异常草稿，原文件已保留。$e';
      _blocked = true;
    }
  }

  void flush() {
    _timer?.cancel();
    _timer = null;
    if (draft == null || _blocked || !_needsSave) return;
    try {
      draft!.update(dirty ? _snapshot : null);
      _needsSave = false;
      persistenceError = null;
    } catch (e) {
      persistenceError = '未能写入草稿，请先核对存储位置或其他窗口。$e';
      _blocked = true;
    }
  }

  void _store() {
    if (draft == null || _blocked) return;
    _needsSave = true;
    _timer?.cancel();
    _timer = Timer(const Duration(milliseconds: 320), () {
      flush();
      _notify();
    });
  }

  void _invalidate({bool calibration = false}) {
    if (_closed || saving) return;
    _revision++;
    if (calibration) {
      confirmed = false;
      recordedAt = null;
    }
    if (items.isNotEmpty && (preview != null || calibration || frozen))
      stale = true;
    dirty = true;
    preview = null;
    error = null;
    calculating = false;
    _store();
    _notify();
  }

  void revise() {
    if (!frozen || !hasPhoto) return;
    confirmed = false;
    stale = true;
    _invalidate();
  }

  void discard() {
    if (!dirty || saving) return;
    _revision++;
    calculating = false;
    _reset();
    _needsSave = true;
    flush();
    _notify();
  }

  void configure(String field, String text) {
    if (!editable) return;
    switch (field) {
      case 'length':
        length = text;
      case 'source':
        source = text;
      case 'magnification':
        magnification = text;
      case 'direction':
        direction = text;
      case 'unit':
        if (!_units.contains(text)) return;
        unit = text;
      case 'label':
        label = text;
      default:
        return;
    }
    // Text editing has its own IME undo. Do not replay a confirmation or
    // length measured under a different unit or imaging condition.
    _undo.clear();
    _redo.clear();
    _invalidate(calibration: field != 'label');
  }

  void confirm(bool checked) {
    if (!editable || !validCalibration) return;
    _rememberGeometry();
    confirmed = checked;
    recordedAt = checked ? DateTime.now().toUtc().toIso8601String() : null;
    restored = false;
    _invalidate();
  }

  void selectTool(String next) {
    if (!editable || !_kinds.contains(next) || inProgress || tool == next)
      return;
    tool = next;
    chosen = null;
    label = '';
    error = null;
    if (dirty) _store();
    _notify();
  }

  void pick(Offset point) {
    if (!editable ||
        points.length >= _maxPoints(tool) ||
        !_inside(point) ||
        points.contains(point)) return;
    _rememberGeometry();
    points = [...points, point];
    layers.add(tool);
    layers.add('markers');
    _invalidate(calibration: tool == 'scale');
  }

  void undoPoint() {
    if (!editable || points.isEmpty) return;
    _rememberGeometry();
    points = points.sublist(0, points.length - 1);
    _invalidate(calibration: tool == 'scale');
  }

  void cancelPoints() {
    if (!editable || !inProgress) return;
    _rememberGeometry();
    _clearCursor();
    _invalidate();
  }

  void _clearCursor() {
    points = [];
    editing = null;
    label = '';
  }

  void applyPoints() {
    if (!canApply) return;
    final calibration = tool == 'scale';
    if (calibration) {
      if ((points.first - points.last).distance < 2) {
        error = '标尺至少需要两个原图像素。';
        _notify();
        return;
      }
      _rememberGeometry();
      bar = List.unmodifiable(points);
      tool = 'length';
      chosen = null;
    } else {
      _rememberGeometry();
      final next = MicroRegion(tool, List.unmodifiable(points), label.trim());
      final index = editing;
      if (index == null) {
        items = [...items, next];
        chosen = items.length - 1;
      } else {
        items = [...items]..[index] = next;
        chosen = index;
      }
    }
    _clearCursor();
    _invalidate(calibration: calibration);
  }

  void editRegion(int index) {
    if (!editable || inProgress || index < 0 || index >= items.length) return;
    _rememberGeometry();
    final region = items[index];
    chosen = editing = index;
    tool = region.kind;
    label = region.label;
    points = List.of(region.points);
    layers.add(tool);
    layers.add('markers');
    _invalidate();
  }

  void removeRegion(int index) {
    if (!editable || inProgress || index < 0 || index >= items.length) return;
    _rememberGeometry();
    items = [...items]..removeAt(index);
    chosen = null;
    if (items.isEmpty) stale = false;
    _invalidate();
  }

  void focusRegion(int index, {bool fit = true}) {
    if (index < 0 || index >= items.length) return;
    chosen = index;
    layers.addAll([items[index].kind, 'markers', 'labels']);
    if (!fit) {
      _notify();
      return;
    }
    camera.focus(items[index].points, native);
    if (linked && companion != null) {
      companion!.camera.update(camera.zoom, camera.center);
      companion!._notify();
    }
    _notify();
  }

  void toggleLayer(String layer) {
    if (!_layers.contains(layer)) return;
    if (!layers.remove(layer)) layers.add(layer);
    _notify();
  }

  void setComparison(MicroDocument? other) {
    if (other != null &&
        (other == this ||
            other.project != project ||
            other.asset['id'] == asset['id'])) return;
    companion = other;
    linked = false;
    _notify();
  }

  void link(bool value) {
    linked = value && companion != null;
    if (linked) companion!.camera.update(camera.zoom, camera.center);
    _notify();
    companion?._notify();
  }

  Map<String, dynamic> get _options => {
        'confirmed': confirmed,
        'asset_sha256': asset['sha256'],
        'photo_sha256': photoHash,
        'calibration': {
          'length': reference,
          'source': source.trim(),
          'unit': unit,
          'points': _encode(bar),
          'direction': direction.trim(),
          'magnification': magnification.trim(),
          'recorded_at': recordedAt,
        },
        'items': [for (final item in items) item.json],
      };
  void _checkOutput(Map result) {
    final params = result['params'] as Map;
    final cal = params['calibration'] as Map;
    final validated = _regions(params['items']);
    final rows = result['data']?['rows'];
    if (params['photo_sha256'] != photoHash ||
        params['asset_sha256'] != asset['sha256'] ||
        params['confirmed'] != true ||
        cal['unit'] != unit ||
        cal['length'] != reference ||
        cal['magnification'] != magnification.trim() ||
        cal['direction'] != direction.trim() ||
        cal['source'] != source.trim() ||
        cal['recorded_at'] != recordedAt ||
        !listEquals(_decode(cal['points'], 'scale'), bar) ||
        validated.length != items.length ||
        rows is! List ||
        rows.length != items.length) {
      throw const FormatException('计算结果与当前照片、校准或对象不匹配。');
    }
    for (int i = 0; i < items.length; i++) {
      final before = items[i], after = validated[i];
      final u = switch (before.kind) {
        'area' => '${unit}²',
        'angle' => '°',
        _ => unit
      };
      final value = rows[i]['数值'];
      if (before.kind != after.kind ||
          !listEquals(before.points, after.points) ||
          before.label.isNotEmpty && before.label != after.label ||
          rows[i]['编号'] != i + 1 ||
          rows[i]['对象'] != after.label ||
          rows[i]['单位'] != u ||
          value is! num ||
          !value.isFinite) {
        throw const FormatException('对象、单位或计算数值与测量记录不符。');
      }
    }
  }

  Future<void> calculate() async {
    if (!canPreview) return;
    final current = ++_revision;
    preview = null;
    calculating = true;
    error = null;
    _notify();
    try {
      final result = await api.postJson(microPath,
          {..._identity, 'action': 'preview', 'options': _options}) as Map;
      if (_closed || _revision != current) return;
      _checkOutput(result);
      preview = result;
      stale = false;
    } catch (e) {
      if (!_closed && _revision == current) error = e.toString();
    } finally {
      if (!_closed && _revision == current) {
        calculating = false;
        _notify();
      }
    }
  }

  Future<Map<String, dynamic>?> archive() async {
    if (!canArchive) return null;
    final checked = preview!;
    saving = true;
    error = null;
    _notify();
    try {
      final saved =
          Map<String, dynamic>.from(await api.postJson(_analysisPath, {
        'project': project,
        'asset': asset['id'],
        'operation': microOp,
        if (record != null) 'parent': record!['id'],
        'options': checked['params'],
      }) as Map);
      if (_closed) return null;
      _checkOutput(saved);
      if (saved['asset'] != asset['id'] ||
          saved['project'] != project ||
          saved['operation'] != microOp ||
          saved['id'] == null ||
          saved['params']?['provenance']?['parent'] != record?['id'] ||
          !List.generate(
              items.length,
              (i) => mapEquals(saved['data']['rows'][i] as Map,
                  checked['data']['rows'][i] as Map)).every((ok) => ok)) {
        throw const FormatException('归档回执不匹配，请检查分析记录后再操作。');
      }
      _reset();
      _needsSave = true;
      flush();
      return saved;
    } catch (e) {
      if (!_closed) {
        // A timeout or invalid receipt can follow a successful server write.
        // Never allow a second submission against the same preview.
        preview = null;
        stale = true;
        error = '归档未核实，请先检查版本记录，再决定是否重新计算。$e';
      }
      return null;
    } finally {
      if (!_closed) {
        saving = false;
        _notify();
      }
    }
  }

  @override
  void dispose() {
    _closed = true;
    flush();
    image = null;
    companion = null;
    super.dispose();
  }
}
