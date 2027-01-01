import 'dart:ui' show ViewFocusEvent, ViewFocusState;
import 'package:flutter/gestures.dart';
import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';

/// Only installed during a gesture. Releasing a handle commits in its owner,
/// whereas unattributed pointer loss, Escape or an inactive window rolls back.
/// No application shortcut or popup should also consume that Escape.
class DragGuard extends WidgetsBindingObserver {
  VoidCallback? _rollback;
  int? _viewId;
  bool get active => _rollback != null;

  void begin(BuildContext context, VoidCallback rollback) {
    cancel();
    _rollback = rollback;
    _viewId = View.of(context).viewId;
    final binding = WidgetsBinding.instance;
    binding.addObserver(this);
    binding.pointerRouter.addGlobalRoute(_pointer);
    FocusManager.instance.addEarlyKeyEventHandler(_key);
  }

  void _pointer(PointerEvent event) {
    if (event.viewId != _viewId) return;
    if (event is PointerCancelEvent ||
        (event.buttons & kSecondaryMouseButton) != 0) {
      cancel();
    }
  }

  KeyEventResult _key(KeyEvent event) {
    if (active && event is KeyDownEvent &&
        event.logicalKey == LogicalKeyboardKey.escape) {
      cancel();
      return KeyEventResult.handled;
    }
    return KeyEventResult.ignored;
  }

  @override
  void didChangeViewFocus(ViewFocusEvent event) {
    if (event.viewId == _viewId && event.state == ViewFocusState.unfocused) {
      cancel();
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state != AppLifecycleState.resumed) cancel();
  }

  void cancel() {
    final rollback = _rollback;
    end();
    rollback?.call();
  }

  /// Called on successful commit and on disposal (where setState is unsafe).
  void end() {
    if (!active) return;
    _rollback = null;
    _viewId = null;
    final binding = WidgetsBinding.instance;
    binding.removeObserver(this);
    binding.pointerRouter.removeGlobalRoute(_pointer);
    FocusManager.instance.removeEarlyKeyEventHandler(_key);
  }
}

/// Dialog history only. A focused text editor owns its own IME and undo chain.
class EditHistoryKeys extends StatelessWidget {
  const EditHistoryKeys({super.key, this.focusNode, required this.onHistory, required this.child});
  final FocusNode? focusNode;
  final ValueChanged<bool> onHistory;
  final Widget child;

  @override
  Widget build(BuildContext context) => Focus(
    focusNode: focusNode,
    autofocus: true,
    onKeyEvent: (_, event) {
      final keyboard = HardwareKeyboard.instance;
      final focus = FocusManager.instance.primaryFocus?.context;
      if (event is! KeyDownEvent || !keyboard.isControlPressed ||
          keyboard.isAltPressed || keyboard.isMetaPressed ||
          focus?.widget is EditableText ||
          focus?.findAncestorWidgetOfExactType<EditableText>() != null) {
        return KeyEventResult.ignored;
      }
      final key = event.logicalKey;
      if (key != LogicalKeyboardKey.keyZ && key != LogicalKeyboardKey.keyY) {
        return KeyEventResult.ignored;
      }
      onHistory(key == LogicalKeyboardKey.keyZ && !keyboard.isShiftPressed);
      return KeyEventResult.handled;
    },
    child: child,
  );
}
