import 'package:flutter/foundation.dart' show listEquals;
import 'package:flutter/widgets.dart';

/// A standalone tool owns the document identity, storage and close prompt.
/// Inline tools have no scope and keep the original navigation behavior.
class ToolDraftScope extends InheritedWidget {
  const ToolDraftScope({
    super.key,
    required super.child,
    required this.initial,
    required this.onChanged,
    required this.onClose,
    this.onViewChanged,
    this.onBusy,
  });

  final Map<String, dynamic> initial;
  final ValueChanged<Map<String, dynamic>?> onChanged;
  /// In-memory only. An explicit Keep decision may attach camera preferences
  /// to a matching measurement, never create a draft from a view change.
  final ValueChanged<Map<String, dynamic>>? onViewChanged;
  final VoidCallback onClose;
  final ValueChanged<bool>? onBusy;

  static Map<String, dynamic>? crystalViewForKeep(
      Map<String, dynamic>? draft, Map<String, dynamic>? view) {
    if (draft == null || view == null || draft['tool'] != 'crystal' ||
        draft['version'] != 1 || draft['order'] is! List || view['order'] is! List ||
        !listEquals(draft['order'] as List, view['order'] as List)) {
      return null;
    }
    for (final id in ['tool', 'version', 'viewId', 'atomCount']) {
      if (draft[id] != view[id]) return null;
    }
    // A reset camera omits the legacy optional roll. Preserve all other
    // experiment fields from the measurement snapshot, not the observer.
    final next = Map<String, dynamic>.of(draft);
    for (final key in const ['yaw', 'pitch', 'roll', 'zoom', 'panX', 'panY',
        'panMode', 'perspective', 'style', 'cell', 'axes', 'compactDetails']) {
      if (view.containsKey(key)) {
        next[key] = view[key];
      } else if (key == 'roll') {
        next.remove(key);
      }
    }
    return next;
  }

  // Non-listening lookup: consume the initial draft once at mount. A host
  // rebuild (for example to display "saved") must never overwrite live edits.
  static ToolDraftScope? read(BuildContext context) =>
      context.getInheritedWidgetOfExactType<ToolDraftScope>();

  static Map<String, dynamic>? restore(BuildContext context, String tool) {
    final data = read(context)?.initial;
    return data != null && data['tool'] == tool && data['version'] == 1
        ? data
        : null;
  }

  static bool requestClose(BuildContext context) {
    final scope = read(context);
    if (scope == null) return false;
    scope.onClose();
    return true;
  }

  static Future<T> whileBusy<T>(
      BuildContext context, Future<T> Function() operation) async {
    final notify = read(context)?.onBusy;
    notify?.call(true);
    try {
      return await operation();
    } finally {
      if (context.mounted) notify?.call(false);
    }
  }

  @override
  bool updateShouldNotify(ToolDraftScope oldWidget) =>
      initial != oldWidget.initial ||
      onChanged != oldWidget.onChanged ||
      onViewChanged != oldWidget.onViewChanged ||
      onClose != oldWidget.onClose ||
      onBusy != oldWidget.onBusy;
}
