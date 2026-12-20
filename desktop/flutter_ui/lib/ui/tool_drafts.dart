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
    this.onBusy,
  });

  final Map<String, dynamic> initial;
  final ValueChanged<Map<String, dynamic>?> onChanged;
  final VoidCallback onClose;
  final ValueChanged<bool>? onBusy;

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
      onClose != oldWidget.onClose ||
      onBusy != oldWidget.onBusy;
}
