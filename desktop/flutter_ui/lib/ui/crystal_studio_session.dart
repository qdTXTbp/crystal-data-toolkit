import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;

import 'package:flutter/foundation.dart';

import '../api.dart';
import 'mol3d.dart';
import 'tool_session.dart';

/// Every history entry gets its own working copy, including its own draft.
/// The library record itself is never changed by a view or measurement.
class CrystalStudioSessions {
  CrystalStudioSessions(this.api, this.directory);
  final Api api;
  final Directory? Function() directory;
  final items = <ToolWindowKey, CrystalDocument>{};

  static ToolWindowKey identity(String project, Map asset, Map? record, bool lesson) {
    final output = record?['params']?['provenance']?['output_sha256'];
    return ToolWindowKey('crystal-studio-1', project, asset['id'],
        jsonEncode([asset['sha256'], record?['id'], output, lesson]));
  }

  CrystalDocument obtain(
      String project, Map<String, dynamic> asset, Map<String, dynamic>? record,
      {bool lesson = false}) {
    final key = identity(project, asset, record, lesson);
    final output = record?['params']?['provenance']?['output_sha256'];
    final previous = items.remove(key);
    if (previous != null) {
      items[key] = previous;
      if (!lesson) previous.attach(directory());
      return previous;
    }
    // Bound clean scene retention. Never evict a live view, pending recovery
    // or an unsaved working copy.
    var sites = items.values
        .fold<int>(0, (n, v) => n + (v.geometry?.atoms.length ?? 0));
    for (final item in [...items.entries]) {
      if (items.length < 8 && sites < 90000) break;
      final old = item.value;
      if (!old.evictable) continue;
      items.remove(item.key);
      sites -= old.geometry?.atoms.length ?? 0;
      old.dispose();
    }
    final doc = items.putIfAbsent(key, () {
      final d = CrystalDocument(
          api,
          key,
          {
            'project': project,
            'asset': asset['id'],
            'sha256': asset['sha256'],
            if (record != null) ...{
              'result': record['id'],
              'output_sha256': output
            },
          },
          record?['operation']);
      scheduleMicrotask(d.open);
      return d;
    });
    if (!lesson) doc.attach(directory());
    return doc;
  }

  bool get working => items.values.any((v) => v.running);
  void flush() {
    for (final d in items.values) {
      d.flush();
    }
  }

  void dispose() {
    for (final d in items.values) {
      d.dispose();
    }
    items.clear();
  }
}

typedef _Json = Map<String, dynamic>;
_Json _map(dynamic j) => (j as Map).cast<String, dynamic>();
List<int> _numbers(dynamic j) => List<int>.from(j as List);

class CrystalDocument extends ChangeNotifier {
  CrystalDocument(this._api, this.key, this.owner, this.operation);
  static const endpoint = '/api/desktop/crystallography/workspace';
  final Api _api;
  final ToolWindowKey key;
  final _Json owner;
  final String? operation;
  final Camera3 camera = Camera3.interactive();
  final _cameraRevision = ValueNotifier<int>(0);
  Listenable get motion => _cameraRevision;
  ToolDraftFile? _draft;
  Timer? _write;
  _Json? _recovery;
  bool _closed = false, _opened = false, _needWrite = false;
  bool _emptyBaseline = false;
  int _request = 0;
  String? _pendingArchive;
  bool loading = true, saving = false, calculating = false, dirty = false;
  String? error, measureError, draftError;
  _Json raw = {}, summary = {}, options = {}, metrics = {};
  _Json? historical;
  String viewId = '', mode = 'space', tool = 'select';
  StructStyle style = StructStyle.ballStick;
  bool cell = true, axes = true, bonds = true;
  // Logical canvas dimensions at archive time. A resize is not an edit.
  List<double>? viewport;
  List<int> picks = [];
  final _undone = <(int,String?)>[];
  bool get canUndoPoint => canEdit && picks.isNotEmpty;
  bool get canRedoPoint => canEdit && _undone.isNotEmpty &&
      !picks.contains(_undone.last.$1) && _undone.last.$1 < atoms.length;
  // Camera navigation can pause a measurement without changing its point order.
  String? _pickTool;
  int? repeatedPoint;
  List<List<int>> paths = [];
  List<_Json> savedMetrics = [];
  StructGeometry? geometry, _plane;
  String? element;
  String? objectKind;
  int? objectIndex;
  Set<int> highlighted = {};
  bool get running => loading || saving || calculating;
  bool get evictable =>
      !hasListeners && !running && !hasDraft && !dirty && draftError == null;
  bool showTree = true;
  void toggleTree() {
    if (!_closed) {
      showTree = !showTree;
      notifyListeners();
    }
  }

  bool _archived = false;
  // Presentation changes may be archived deliberately, but are never drafts.
  bool _viewEdited = false;
  bool get ready => geometry != null;
  bool get hasDraft => _recovery != null;
  bool get canEdit => !_closed && ready && !hasDraft && !loading && !saving;
  bool get canPin =>
      canEdit &&
      !calculating &&
      measureError == null &&
      picks.length >= 2 &&
      metrics.isNotEmpty &&
      (paths.length < 256 || paths.any((path) => listEquals(path, picks)));
  bool get canArchive =>
      canEdit &&
      !calculating &&
      measureError == null &&
      (dirty || _viewEdited || operation != 'section' && !_archived);
  bool get canPersist => _draft != null;
  bool get planar => mode == 'projection';
  bool get perspective => !planar && mode != 'atoms' && camera.perspective;
  static const _measurements = {'distance': 2, 'angle': 3, 'dihedral': 4};
  int get maxPicks => _measurements[tool] ?? 4;
  bool get hasMarks => picks.isNotEmpty || paths.isNotEmpty;
  bool get sliced => options['thickness'] != null;
  List get atoms => raw['atoms'] as List;
  _Json atom(int i) => _map(atoms[i]);
  String label(int i) => '${atom(i)['label']} #${i + 1}';
  String shift(int i) => (atom(i)['shift'] as List).join(' ');
  String imageLabel(int i) => (atom(i)['shift'] as List).any((n) => n != 0)
      ? '${label(i)} [${shift(i)}]' : label(i);
  String symmetry(int i) =>
      summary['operations'][atom(i)['symmetry_op'] - 1].toString();
  String get plane => '(${(options['hkl'] as List).join(' ')})';
  String get replicas => (options['reps'] as List).join(' × ');
  String get digest => owner['sha256'] as String;
  List<String> get issues => (summary['issues'] as List).cast<String>();
  Camera3 get displayCamera => planar
      ? Camera3(
          yaw: 0,
          pitch: 0,
          zoom: camera.zoom,
          panX: camera.panX,
          panY: camera.panY)
      : camera;

  StructGeometry get visible {
    final g = planar ? (_plane ??= _projected()) : geometry!;
    return bonds
        ? g
        : StructGeometry(g.atoms, const [], g.polys, g.cell, g.viewId);
  }

  // Rotate all layers into one orthonormal (hkl) basis. Preserve the original
  // atom indices. Selection distances always refer to the 3D source geometry.
  StructGeometry _projected() {
    final g = geometry!;
    final axes =
        (summary['axes'] as List).map((a) => (a as List).cast<num>()).toList();
    List<double> rotate(List<double> v) =>
        [for (final a in axes) a[0] * v[0] + a[1] * v[1] + a[2] * v[2]];
    Atom3 point(Atom3 a) {
      final v = rotate([a.x, a.y, a.z]);
      return Atom3(a.element, v[0], v[1], v[2], a.radius, a.color);
    }

    final cell = CrystalCell.fromJson({
      'cell': g.cell!.parameters,
      'cell_corners': g.cell!.corners.map(rotate).toList(),
      'summary': summary
    });
    return StructGeometry(
        g.atoms.map(point).toList(),
        g.bonds,
        [
          for (final p in g.polys)
            MolPoly(p.element, p.centre, p.color,
                [for (final face in p.faces) face.map(rotate).toList()], p.edgeMasks),
        ],
        cell,
        g.viewId);
  }

  void attach(Directory? directory) {
    if (directory == null || _draft != null || draftError != null || _closed)
      return;
    _draft = ToolDraftFile(directory, key);
    try {
      final saved = _draft!.open();
      if (saved.isNotEmpty) {
        if (dirty) {
          draftError = '发现另一份草稿，已保留该文件。 / Existing draft preserved.';
          _draft = null;
        } else {
          _recovery = saved;
        }
      } else if (dirty) {
        _schedule();
      }
    } catch (e) {
      draftError = '$e';
      _draft = null;
    }
  }

  Future<void> open() async {
    if (_opened || _closed) return;
    _opened = true;
    await _read();
  }

  Future<void> retry() async {
    if (!loading && !ready && !_closed) await _read();
  }

  Future<void> recover() async {
    if (hasDraft && !running && !_closed) await _read(recovery: _recovery);
  }

  void discardRecovery() {
    if (running || !hasDraft || _closed) return;
    try {
      _draft?.update(null);
      _recovery = null;
      draftError = null;
      error = null;
    } catch (e) {
      draftError = '$e';
    }
    notifyListeners();
  }

  _Json get state => {
        'camera': {
          'yaw': camera.yaw,
          'pitch': camera.pitch,
          if (camera.roll != 0) 'roll': camera.roll,
          'zoom': camera.zoom,
          'pan_x': camera.panX,
          'pan_y': camera.panY,
          'perspective': camera.perspective,
        },
        'mode': mode,
        'style': style.name,
        'cell': cell,
        'axes': axes,
        'bonds': bonds,
        'tool': tool,
        if (pausedTool != null) 'paused_tool': pausedTool,
        'picks': picks,
        'paths': paths
      };
  _Json get snapshot => {'view_id': viewId, 'options': options, 'state': state};

  void _check(_Json response, {String? view}) {
    if (owner.entries.any((e) => response[e.key] != e.value) ||
        response['result'] != owner['result'] ||
        response['output_sha256'] != owner['output_sha256'] ||
        view != null && response['view_id'] != view) {
      throw const FormatException('结构或版本不符 / Wrong structure or version');
    }
  }

  Future<bool> apply(_Json next, {required String nextMode}) async {
    if (!canEdit) return false;
    if (listEquals(options['hkl'] as List, next['hkl'] as List) &&
        listEquals(options['reps'] as List, next['reps'] as List) &&
        options['offset'] == next['offset'] &&
        options['thickness'] == next['thickness']) {
      changeMode(nextMode);
      return true;
    }
    return _read(next: next, nextMode: nextMode);
  }

  Future<bool> _read({_Json? next, _Json? recovery, String? nextMode}) async {
    if (_closed) return false;
    final generation = ++_request;
    final wasCalculating = calculating;
    loading = true;
    calculating = false;
    error = null;
    notifyListeners();
    try {
      final packet = _map(await _api.postJson(endpoint, {
        ...owner,
        'action': 'read',
        if (next != null) 'options': next,
        if (recovery != null) ...{
          'options': recovery['options'],
          'view_id': recovery['view_id'],
          'state': recovery['state']
        },
      }));
      if (_closed || generation != _request) return false;
      _check(packet, view: recovery?['view_id']);
      final scene = _map(packet['geometry']);
      final g = StructGeometry.fromJson(scene);
      // The object tree and inspector index the original rows. Do not allow a
      // skipped edge or empty shell to shift a subsequent canvas selection.
      if (g.bonds.length != (scene['bonds'] as List? ?? const []).length ||
          g.polys.length != (scene['polys'] as List? ?? const []).length) {
        throw const FormatException('结构对象编号不符 / Invalid structure object indices');
      }
      if (g.cell?.corners.length != 8 ||
          g.isEmpty ||
          g.viewId == null ||
          g.viewId != packet['view_id'] ||
          g.viewId!.length != 64) {
        throw const FormatException('晶胞几何无效 / Invalid cell geometry');
      }
      final st = _map(packet['state']);
      final pose = _map(st['camera']);
      final saved = (packet['saved_metrics'] as List).map(_map).toList();
      final marks = (st['paths'] as List).map(_numbers).toList();
      final selected = _numbers(st['picks']);
      if (marks.length != saved.length ||
          [...marks, selected].any((p) =>
              p.length > 4 ||
              p.toSet().length != p.length ||
              p.any((i) => i < 0 || i >= g.atoms.length))) {
        throw const FormatException('选点编号不符 / Invalid atom numbers');
      }
      // Two picks could be a finished distance or an unfinished angle or
      // dihedral. Legacy records do not identify a paused tool.
      final paused = st['paused_tool'];
      if (st.containsKey('paused_tool') &&
          (!const {'select', 'rotate', 'pan'}.contains(st['tool']) ||
              paused is! String ||
              selected.isEmpty ||
              selected.length > (_measurements[paused] ?? 0))) {
        throw const FormatException(
            '暂停的测量工具与选点不符 / Invalid paused measurement');
      }
      final newStyle = StructStyle.values.byName(st['style']);
      // Geometry edits invalidate indices, but can keep the display choices.
      if (next == null) {
        camera.yaw = (pose['yaw'] as num).toDouble();
        camera.pitch = (pose['pitch'] as num).toDouble();
        camera.roll = (pose['roll'] as num?)?.toDouble() ?? 0;
        camera.zoom = (pose['zoom'] as num).toDouble();
        camera.panX = (pose['pan_x'] as num).toDouble();
        camera.panY = (pose['pan_y'] as num).toDouble();
        camera.perspective = pose['perspective'] as bool? ?? false;
        cell = st['cell'];
        axes = st['axes'];
        bonds = st['bonds'];
        style = newStyle;
        tool = st['tool'];
      } else {
        camera.panX = camera.panY = 0;
        camera.zoom = 1;
        if (style == StructStyle.polyhedra && g.polys.isEmpty)
          style = StructStyle.ballStick;
      }
      mode = nextMode ?? st['mode'];
      if (planar && tool == 'rotate') tool = 'pan';
      viewId = g.viewId!;
      geometry = g;
      _plane = null;
      raw = scene;
      summary = _map(scene['summary']);
      options = _map(packet['options']);
      metrics = _map(packet['metrics']);
      _undone.clear();
      picks = selected;
      repeatedPoint = null;
      _pickTool = guided && picks.isNotEmpty ? tool : paused as String?;
      paths = marks;
      savedMetrics = saved;
      measureError = null;
      historical = packet['historical_metrics'] == null
          ? null
          : _map(packet['historical_metrics']);
      _clearObject();
      // Only an initially clean, unmarked scene can return to a clean state
      // by undoing all measurements. A recovered or changed grid has its own
      // edits, even when its current selection is empty.
      _emptyBaseline = next == null && recovery == null && !hasMarks;
      if (recovery != null) _recovery = null;
      if (next != null || recovery != null) _schedule();
      return true;
    } catch (e) {
      if (!_closed && generation == _request) {
        error = '$e';
        if (wasCalculating && ready) scheduleMicrotask(_measure);
      }
      return false;
    } finally {
      if (!_closed && generation == _request) {
        loading = false;
        notifyListeners();
      }
    }
  }

  void _clearObject() {
    element = null;
    objectKind = null;
    objectIndex = null;
    highlighted = {};
  }

  void focus(String? kind, {int? index, String? symbol}) {
    if (!canEdit) return;
    if (kind == 'bond' || kind == 'poly') {
      final count = kind == 'bond' ? geometry!.bonds.length : geometry!.polys.length;
      if (index == null || index < 0 || index >= count) return;
    }
    _clearObject();
    objectKind = kind;
    objectIndex = index;
    element = symbol;
    if (symbol != null) {
      highlighted = {
        for (final a in atoms)
          if (a['element'] == symbol) a['index'] as int
      };
    } else if (kind == 'bond' && index != null) {
      final b = raw['bonds'][index];
      highlighted = {b['i'], b['j']};
    } else if (kind == 'poly' && index != null) {
      final p = raw['polys'][index];
      highlighted = {p['centre'], ...(p['neighbours'] as List).cast<int>()};
    }
    notifyListeners();
  }

  // Locating a point of an existing result must not toggle it or restart a
  // guided measurement. The table follows the highlight, keeping A–D intact.
  void locateSite(int index) {
    if (!canEdit || index < 0 || index >= atoms.length) return;
    _clearObject();
    highlighted = {index};
    if (mode != 'atoms') {
      changeMode('atoms');
    } else {
      notifyListeners();
    }
  }

  void changeMode(String next) {
    if (!canEdit || mode == next ||
        !const {'space','atoms','projection','slice'}.contains(next)) return;
    mode = next;
    if (planar && tool == 'rotate') tool = 'pan';
    _presentation();
  }

  bool startsNewPath(String next) =>
      picks.isNotEmpty && _measurements.containsKey(next) && next != _pickTool;

  // Never replace a result that is pending, invalid or cannot be kept.
  bool get canReplacePicks => picks.length < 2 || canPin;
  bool canChooseTool(String next) =>
      canEdit && (!startsNewPath(next) || canReplacePicks);

  void chooseTool(String next) {
    if (tool == next || !canChooseTool(next)) return;
    if (_measurements.containsKey(next) && _undone.lastOrNull?.$2 != next) _undone.clear();
    final restart = startsNewPath(next);
    repeatedPoint = null;
    tool = next;
    if (restart) {
      if (canPin) _pinCurrent();
      clearPicks();
      return;
    }
    if (next == 'rotate' && planar) mode = sliced ? 'slice' : 'space';
    _pendingArchive = null;
    notifyListeners();
  }

  void chooseStyle(StructStyle next) {
    if (!canEdit || next == style || next == StructStyle.polyhedra && geometry!.polys.isEmpty)
      return;
    style = next;
    _presentation();
  }

  void toggle(String name) {
    if (!canEdit) return;
    switch (name) {
      case 'cell':
        cell = !cell;
      case 'axes':
        axes = !axes;
      case 'bonds':
        bonds = !bonds;
      default:
        return;
    }
    _presentation();
  }

  void _presentation() {
    _pendingArchive = null;
    _viewEdited = true;
    notifyListeners();
  }

  // Within a continuous drag, invalidate the canvas only. Do not arm the
  // scientific autosave timer, even when a previous draft is open.
  void _moved() {
    final updateStatus = !_viewEdited;
    _viewEdited = true;
    _pendingArchive = null;
    _cameraRevision.value++;
    if (updateStatus) notifyListeners();
  }

  void zoom(double delta) {
    if (!canEdit) return;
    camera.wheel(delta);
    _moved();
  }

  VoidCallback beginCameraDrag() {
    final restore = camera.checkpoint();
    final initialGeometry = geometry;
    return () {
      if (_closed || !identical(initialGeometry, geometry)) return;
      restore();
      // A cancelled planar drag also needs to rebuild the 2D display camera.
      scheduleMicrotask(() {
        if (!_closed && identical(initialGeometry, geometry)) _cameraRevision.value++;
      });
    };
  }

  void confirmCameraDrag() {
    if (canEdit) _moved();
  }

  void drag(double dx, double dy, double width, double height,
      {bool pan = false, bool preview = false}) {
    if (!canEdit || !dx.isFinite || !dy.isFinite ||
        !width.isFinite || !height.isFinite || width <= 0 || height <= 0) return;
    if (planar || pan || tool == 'pan') {
      camera.panX = (camera.panX + dx / width).clamp(-1.0, 1.0);
      camera.panY = (camera.panY + dy / height).clamp(-1.0, 1.0);
    } else {
      camera.drag(dx, dy);
      camera.yaw = camera.yaw.remainder(2 * math.pi);
    }
    if (preview) {
      _cameraRevision.value++;
    } else {
      _moved();
    }
  }

  void setPerspective(bool value) {
    if (!canEdit || planar || mode == 'atoms' || value == camera.perspective)
      return;
    camera.perspective = value;
    _presentation();
  }

  void reset() {
    if (!canEdit) return;
    if (planar) {
      // Refit the 2D projection without discarding the chosen 3D camera.
      camera.zoom = 1;
      camera.panX = camera.panY = 0;
    } else {
      camera.reset();
    }
    _presentation();
  }

  void along(int axis) {
    if (!canEdit) return;
    if (planar || mode == 'atoms') mode = sliced ? 'slice' : 'space';
    camera.alignAxis(geometry!.cell!, axis);
    _presentation();
  }

  bool get guided => _measurements.containsKey(tool);
  String? get pausedTool => guided ? null : _pickTool;

  void pick(int index) {
    if (!canEdit || index < 0 || index >= atoms.length) return;
    final selectionOnly = !guided && picks.length < 2;
    if (!guided || picks.length >= maxPicks) {
      if (!canReplacePicks) return;
      if (canPin) _pinCurrent();
      picks = [index];
    } else {
      final repeat = picks.indexOf(index);
      if (repeat >= 0) {
        repeatedPoint = repeat;
        notifyListeners();
        return;
      }
      picks = [...picks, index];
    }
    _pickTool = guided ? tool : null;
    _undone.clear();
    _clearObject();
    unawaited(_measure(selectionOnly: selectionOnly));
  }

  void undoPick() {
    if (!canEdit || picks.isEmpty) return;
    _undone.add((picks.last,_pickTool));
    final selectionOnly = picks.length == 1 && _pickTool == null;
    picks = picks.sublist(0, picks.length - 1);
    _clearObject();
    unawaited(_measure(selectionOnly: selectionOnly));
  }

  void redoPick() {
    if (!canRedoPoint) return;
    final (index, sourceTool) = _undone.removeLast();
    _pickTool = sourceTool;
    picks = [...picks, index];
    _clearObject();
    unawaited(_measure(selectionOnly: sourceTool == null && picks.length == 1));
  }

  void clearPicks() {
    if (!canEdit) return;
    _undone.clear();
    final selectionOnly = picks.length < 2 && _pickTool == null;
    picks = [];
    _clearObject();
    unawaited(_measure(selectionOnly: selectionOnly));
  }

  void _pinCurrent() {
    if (paths.any((path) => listEquals(path, picks))) return;
    paths = [...paths, picks];
    savedMetrics = [...savedMetrics, metrics];
  }

  void pin() {
    if (!canPin) return;
    _pinCurrent();
    clearPicks();
  }

  void recall(int i) {
    if (!canEdit || !canReplacePicks || i < 0 || i >= paths.length) return;
    if (canPin) _pinCurrent();
    picks = paths[i];
    _undone.clear();
    metrics = savedMetrics[i];
    tool = switch (picks.length) {
      2 => 'distance',
      3 => 'angle',
      _ => 'dihedral'
    };
    _pickTool = tool;
    repeatedPoint = null;
    measureError = null;
    _clearObject();
    _changed();
  }

  void remove(int i) {
    if (!canEdit || i < 0 || i >= paths.length) return;
    paths = List.of(paths)..removeAt(i);
    savedMetrics = List.of(savedMetrics)..removeAt(i);
    _changed();
  }

  Future<void> _measure({bool selectionOnly = false}) async {
    if (!canEdit) return;
    repeatedPoint = null;
    if (picks.isEmpty) _pickTool = null;
    final generation = ++_request;
    error = null;
    measureError = null;
    metrics = {};
    calculating = picks.length >= 2;
    if (selectionOnly && !calculating) {
      _pendingArchive = null;
      notifyListeners();
    } else {
      _changed();
    }
    if (!calculating) return;
    try {
      final packet = _map(await _api.postJson(endpoint, {
        ...owner,
        'action': 'measure',
        'options': options,
        'picks': picks,
        'view_id': viewId
      }));
      if (_closed || generation != _request) return;
      _check(packet, view: viewId);
      metrics = _map(packet['metrics']);
      if (metrics.isEmpty) throw const FormatException('测量无效 / No measurement');
    } catch (e) {
      if (!_closed && generation == _request) measureError = '$e';
    } finally {
      if (!_closed && generation == _request) {
        calculating = false;
        if (measureError == null) _schedule();
        notifyListeners();
      }
    }
  }

  Future<_Json?> archive() async {
    if (!canArchive) return null;
    saving = true;
    error = null;
    flush();
    notifyListeners();
    // If the HTTP reply is lost, a retry of this exact state uses the same id.
    final request = _pendingArchive ??=
        'crystal-${DateTime.now().microsecondsSinceEpoch}-${math.Random.secure().nextInt(0x7fffffff)}';
    try {
      final record = _map(await _api.postJson(endpoint, {
        ...owner,
        ...snapshot,
        'action': 'archive',
        'request_id': request,
        if (mode != 'atoms' && viewport != null) 'viewport': viewport,
      }));
      if (_closed) return null;
      final saved = record['data']?['section']?['studio'];
      if (record['project'] != key.project ||
          record['asset'] != key.asset ||
          record['operation'] != 'section' ||
          record['id'] is! String ||
          record['params']?['provenance']?['request_id'] != request ||
          saved?['view_id'] != viewId ||
          saved?['source']?['project'] != key.project ||
          saved?['source']?['asset'] != key.asset ||
          saved?['source']?['result'] != owner['result'] ||
          saved?['source']?['sha256'] != owner['sha256'] ||
          saved?['source']?['output_sha256'] != owner['output_sha256']) {
        throw const FormatException('归档来源不符 / Invalid archive source');
      }
      _needWrite = false;
      dirty = false;
      _emptyBaseline = !hasMarks;
      _viewEdited = false;
      _archived = true;
      try {
        _draft?.update(null);
      } catch (e) {
        draftError = '$e';
      }
      return record;
    } catch (e) {
      if (!_closed) error = '$e';
      return null;
    } finally {
      if (!_closed) {
        saving = false;
        notifyListeners();
      }
    }
  }

  void _changed() {
    if (_emptyBaseline && !hasMarks) {
      _write?.cancel();
      _pendingArchive = null;
      _needWrite = dirty = false;
      // Remove only an autosave written by this document. ToolDraftFile also
      // checks the revision and leaves a conflicting file untouched.
      if ((_draft?.revision ?? 0) > 0 && draftError == null) {
        try {
          _draft!.update(null);
        } catch (e) {
          draftError = '$e';
        }
      }
    } else {
      _schedule();
    }
    notifyListeners();
  }

  void _schedule() {
    _pendingArchive = null;
    dirty = true;
    _needWrite = true;
    _write?.cancel();
    if (_draft != null && !calculating && measureError == null) {
      _write = Timer(const Duration(milliseconds: 400), saveDraft);
    }
  }

  void saveDraft() {
    if (!canEdit || calculating || measureError != null || !canPersist) return;
    flush();
    notifyListeners();
  }

  void flush() {
    _write?.cancel();
    if (_closed ||
        !_needWrite ||
        _draft == null ||
        hasDraft ||
        !ready ||
        calculating ||
        measureError != null) return;
    try {
      _draft!.update(snapshot);
      _needWrite = false;
      draftError = null;
    } catch (e) {
      draftError = '$e';
    }
  }

  bool get persisted =>
      dirty && !_needWrite && draftError == null && canPersist;
  @override
  void dispose() {
    flush();
    _closed = true;
    _request++;
    _cameraRevision.dispose();
    super.dispose();
  }
}
