import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'drag_guard.dart';

/// Reorders the visible, movable slots of a preflight list. Hidden rows,
/// unavailable sources and the reference retain their actual queue indices.
/// Submitted and running jobs are deliberately not accepted by this widget.
class OrderedSources extends StatefulWidget {
  const OrderedSources({
    super.key,
    required this.rows,
    required this.visible,
    required this.header,
    required this.field,
    required this.enabled,
    required this.buildRow,
    required this.changed,
    this.anchor,
  });
  final List rows, visible;
  final Widget header;
  final String field;
  final bool enabled;
  final Widget Function(Map row) buildRow;
  final ValueChanged<List> changed;
  final String? anchor;

  @override
  State<OrderedSources> createState() => _OrderedSourcesState();
}

class _OrderedSourcesState extends State<OrderedSources> {
  final _sliver = GlobalKey<SliverReorderableListState>();
  final _focus = FocusNode();
  final _guard = DragGuard();
  final _undo = <(int,int)>[], _redo = <(int,int)>[];
  List? _origin, _expected;
  bool _aborted = false;
  bool _movable(Map row) => row['reason'] == '' && row[widget.field] != widget.anchor;

  @override
  void didUpdateWidget(OrderedSources oldWidget) {
    super.didUpdateWidget(oldWidget);
    final changed = oldWidget.rows != widget.rows ||
        !listEquals(oldWidget.visible, widget.visible);
    if ((changed || !widget.enabled) && _origin != null) {
      _origin = null;
      _aborted = true;
      _guard.end();
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && _aborted) _sliver.currentState?.cancelReorder();
      });
    }
    if (changed && widget.rows != _expected) {
      _undo.clear();
      _redo.clear();
    }
    _expected = null;
  }

  void _start(int _) {
    _aborted = false;
    _origin = widget.rows;
    _focus.requestFocus();
    _guard.begin(context, () {
      _aborted = true;
      _origin = null;
      _sliver.currentState?.cancelReorder();
    });
  }

  void _commit(int from, int to) {
    _guard.end();
    if (_aborted || (_origin != null && _origin != widget.rows)) return;
    _origin = null;
    if (!widget.enabled || from == to ||
        !_movable(widget.visible[from])) return;
    // Drop on a pinned row puts the source in the nearest available slot.
    final view = widget.visible;
    while (from != to && !_movable(view[to])) {
      to += from < to ? -1 : 1;
    }
    if (from == to) return;
    if (_apply(from, to)) {
      _undo.add((to,from));
      if (_undo.length > 64) _undo.removeAt(0);
      _redo.clear();
    }
  }

  bool _apply(int from,int to) {
    final subset = widget.visible;
    if (!widget.enabled || from >= subset.length || to >= subset.length) return false;
    final moving = subset[from];
    final movable = [for (final r in subset) if (_movable(r)) r];
    final start = movable.indexOf(moving), end = movable.indexOf(subset[to]);
    if (start < 0 || end < 0 || start == end) return false;
    final eligible = movable.toSet();
    if (eligible.length != movable.length) return false;
    movable.insert(end,movable.removeAt(start));
    final full = List.of(widget.rows);
    var next = 0;
    for (var i = 0; i < full.length; i++) {
      if (eligible.contains(full[i])) {
        if (next >= movable.length) return false;
        full[i] = movable[next++];
      }
    }
    if (next != movable.length) return false;
    _expected = full;
    widget.changed(full);
    return true;
  }

  KeyEventResult _key(FocusNode node, KeyEvent e) {
    if (e is! KeyDownEvent || !HardwareKeyboard.instance.isControlPressed ||
        !node.hasPrimaryFocus || _guard.active || !widget.enabled) {
      return KeyEventResult.ignored;
    }
    final z = e.logicalKey == LogicalKeyboardKey.keyZ;
    if (!z && e.logicalKey != LogicalKeyboardKey.keyY) return KeyEventResult.ignored;
    final back = z && !HardwareKeyboard.instance.isShiftPressed;
    final src = back ? _undo : _redo, dst = back ? _redo : _undo;
    if (src.isNotEmpty) {
      final (from,to) = src.last;
      if (_apply(from,to)) {
        src.removeLast();
        dst.add((to,from));
      }
    }
    return KeyEventResult.handled;
  }

  @override
  void dispose() {
    _guard.end();
    _focus.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Focus(
    focusNode: _focus,
    onKeyEvent: _key,
    child: CustomScrollView(slivers: [
      SliverToBoxAdapter(child: widget.header),
      SliverReorderableList(
        key: _sliver,
        itemCount: widget.visible.length,
        onReorderStart: _start,
        onReorderEnd: (_) => _guard.end(),
        onReorderItem: _commit,
        itemBuilder: (ctx,i) {
          final row = widget.visible[i] as Map;
          return ReorderableDragStartListener(
            key: ValueKey(('order',row[widget.field])),
            index: i,
            enabled: widget.enabled && _movable(row),
            child: Material(
              type: MaterialType.transparency,
              child: widget.buildRow(row),
            ),
          );
        },
      ),
    ]),
  );
}
