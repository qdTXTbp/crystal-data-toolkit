import 'dart:async';

import 'package:flutter/gestures.dart';
import 'package:flutter/widgets.dart';

/// Observe touch directly so selectable text can still handle selection and
/// vertical scrolling without taking horizontal swipes away from the card.
class ReferenceSwipe extends StatefulWidget {
  const ReferenceSwipe({super.key, required this.child, required this.onTurn});
  final Widget child;
  final Future<void> Function(int delta) onTurn;

  @override
  State<ReferenceSwipe> createState() => _ReferenceSwipeState();
}

class _ReferenceSwipeState extends State<ReferenceSwipe> {
  final _contacts = <int>{};
  PointerDownEvent? _start;
  Timer? _hold;

  void _reset() {
    _hold?.cancel();
    _hold = null;
    _start = null;
  }

  void _down(PointerDownEvent event) {
    _contacts.add(event.pointer);
    _reset();
    if (_contacts.length != 1 ||
        event.buttons != kPrimaryButton ||
        (event.kind != PointerDeviceKind.touch &&
            event.kind != PointerDeviceKind.stylus)) return;
    _start = event;
    _hold = Timer(kLongPressTimeout, _reset);
  }

  void _move(PointerMoveEvent event) {
    final start = _start;
    if (start == null || start.pointer != event.pointer) return;
    final shift = event.position - start.position;
    // Once a vertical scroll has begun, drifting sideways cannot turn a page.
    if (event.buttons != kPrimaryButton ||
        (shift.dy.abs() > kTouchSlop && shift.dy.abs() * 2 > shift.dx.abs())) {
      _reset();
    }
  }

  void _finish(PointerEvent event) {
    _contacts.remove(event.pointer);
    final start = _start;
    _reset();
    if (start == null ||
        start.pointer != event.pointer ||
        event is! PointerUpEvent ||
        event.timeStamp - start.timeStamp >= kLongPressTimeout ||
        ModalRoute.isCurrentOf(context) != true) return;
    final shift = event.position - start.position;
    if (shift.dx.abs() >= 56 && shift.dx.abs() > shift.dy.abs() * 2) {
      unawaited(widget.onTurn(shift.dx < 0 ? 1 : -1));
    }
  }

  @override
  void dispose() {
    _reset();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Listener(
      onPointerDown: _down,
      onPointerMove: _move,
      onPointerUp: _finish,
      onPointerCancel: _finish,
      child: widget.child);
}
