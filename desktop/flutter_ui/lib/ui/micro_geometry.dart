part of 'micro_studio_session.dart';

/// Retain the measurement geometry, never image bytes or comparison state.
/// Lists are replaced on edits. The immutable point coordinates are shared.
class _MicroGeometry {
  _MicroGeometry(MicroDocument d)
      : bar = d.bar, points = d.points, items = d.items, chosen = d.chosen,
        editing = d.editing, label = d.label, tool = d.tool,
        recordedAt = d.recordedAt, confirmed = d.confirmed, dirty = d.dirty,
        stale = d.stale, result = d.preview, photo = d.photoHash;
  final List<Offset> bar, points;
  final List<MicroRegion> items;
  final int? chosen, editing;
  final String tool, label;
  final String? recordedAt, photo;
  final bool dirty, confirmed, stale;
  final Map? result;

  void restore(MicroDocument d) {
    d._revision++;
    d.calculating = false;
    d.bar = bar;
    d.points = points;
    d.items = items;
    d.chosen = chosen;
    d.editing = editing;
    d.label = label;
    d.tool = tool;
    d.recordedAt = recordedAt;
    d.confirmed = confirmed;
    d.dirty = dirty;
    d.stale = stale;
    d.preview = result;
    d.error = null;
    d._store();
    d._notify();
  }
}

const _pendingRegion = -2, _scaleRegion = -1;
typedef _Handle = ({int region, int vertex});

extension MicroGeometryEditing on MicroDocument {
  bool get canUndoGeometry => editable && (_undo.isNotEmpty || points.isNotEmpty);
  bool get canRedoGeometry => editable && _redo.isNotEmpty;

  void _rememberGeometry() {
    _undo.add(_MicroGeometry(this));
    if (_undo.length > 64) _undo.removeAt(0);
    _redo.clear();
  }

  void geometryHistory(bool redo) {
    if (!editable || _closed) return;
    final from = redo ? _redo : _undo;
    if (from.isEmpty) {
      if (!redo && points.isNotEmpty) undoPoint();
      return;
    }
    if (from.last.photo != photoHash) return;
    final to = redo ? _undo : _redo;
    to.add(_MicroGeometry(this));
    from.removeLast().restore(this);
  }

  List<Offset> _vertices(int region) => switch(region) {
    _pendingRegion => points,
    _scaleRegion => bar,
    _ => items[region].points,
  };

  // Duplicated vertices and zero-length scales are refused before an edit
  // can invalidate a valid measurement. Detailed ROI checks stay server-side.
  bool _move(int region, List<Offset> next, int version) {
    if (_closed || !editable || version != revision ||
        region < _pendingRegion || region >= items.length ||
        (region != _pendingRegion && inProgress)) return false;
    final before = _vertices(region);
    if (next.isEmpty || before.length != next.length || listEquals(before,next)) return false;
    final calibration = region == _scaleRegion || (region == _pendingRegion && tool == 'scale');
    if (next.any((p) => !_inside(p)) || next.toSet().length != next.length ||
        calibration && next.length == 2 && (next.first - next.last).distance < 2) {
      error = calibration ? '标尺端点须在图内且至少相距 2 个原图像素。' : '顶点越界或重合，已保留原位置。';
      _notify();
      return false;
    }
    _rememberGeometry();
    final moved = List<Offset>.unmodifiable(next);
    if (region == _pendingRegion) {
      points = moved;
    } else if (region == _scaleRegion) {
      bar = moved;
    } else {
      final target = items[region];
      items = List.of(items)..[region] = MicroRegion(target.kind,moved,target.label);
      chosen = region;
    }
    _invalidate(calibration:calibration);
    return true;
  }

  _Handle? _hit(Offset position, Rect rect, {bool strokes=true}) {
    if (!layers.contains('image') || !rect.contains(position)) return null;
    Offset screen(Offset p) => Offset(rect.left + p.dx * rect.width/native.width,
        rect.top + p.dy * rect.height/native.height);
    final candidates = inProgress ? [_pendingRegion] : [
      if (chosen != null) chosen!,
      for (int i=items.length-1;i>=0;i--) if (i!=chosen) i,
      _scaleRegion,
    ];
    _Handle? target;
    var best = 10.0;
    for (final i in candidates) {
      final kind = i==_pendingRegion ? tool : i==_scaleRegion ? 'scale' : items[i].kind;
      if (!layers.contains(kind)) continue;
      final p = _vertices(i);
      if (!layers.contains('markers')) continue;
      for (int j=0;j<p.length;j++) {
        final gap=(position-screen(p[j])).distance;
        if (gap < best) {
          target=(region:i,vertex:j);
          best=gap;
        }
      }
    }
    if (target != null || !strokes) return target;
    best=5.0;
    for (final i in candidates) {
      final kind=i==_pendingRegion ? tool : i==_scaleRegion ? 'scale' : items[i].kind;
      if (!layers.contains(kind)) continue;
      final p=_vertices(i).map(screen).toList();
      for(int j=1;j<p.length + (kind=='area' && i>=0 ? 1:0);j++){
        final a = p[j-1], delta = p[j%p.length]-a, q = position-a;
        if (delta.distanceSquared == 0) continue;
        final ratio = ((q.dx*delta.dx+q.dy*delta.dy)/delta.distanceSquared).clamp(0.0,1.0);
        final gap=(q-delta*ratio).distance;
        if (gap<best) {
          target=(region:i,vertex:-1);
          best=gap;
        }
      }
    }
    return target;
  }
}

class _MicroMove {
  _MicroMove(this.doc, this.handle, this.rect, this.origin)
      : version=doc.revision, photo=doc.photoHash,
        original=doc._vertices(handle.region),
        moved=doc._vertices(handle.region);
  final MicroDocument doc;
  final int version;
  final String? photo;
  final _Handle handle;
  final Rect rect;
  final Offset origin;
  final List<Offset> original;
  List<Offset> moved;

  bool valid(MicroDocument current, Rect bounds) =>
    identical(doc,current) && doc.editable && photo == doc.photoHash &&
    version == doc.revision && rect == bounds && identical(original,doc._vertices(handle.region));

  void update(Offset position) {
    final change = position-origin;
    final pixels = Offset(change.dx*doc.native.width/rect.width,
        change.dy*doc.native.height/rect.height);
    moved = [for(int i=0;i<original.length;i++)
      i==handle.vertex || handle.vertex<0 ? original[i]+pixels : original[i]];
  }

  List<Offset> display(int region, List<Offset> fallback) =>
    handle.region == region ? moved : fallback;
}
