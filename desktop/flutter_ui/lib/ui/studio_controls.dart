import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../theme.dart' show Dim;

const studioActionText = TextStyle(
  fontFamily: Dim.font,
  fontFamilyFallback: Dim.fallback,
  fontSize: 13,
  height: 1.35,
  fontWeight: FontWeight.w600,
);

/// A text button uses 20 logical pixels of horizontal padding and 23 for
/// the glyph and its gap. Measure with the active locale, font and scale.
double studioBarSpace(BuildContext context, List<String> labels) {
  final style = DefaultTextStyle.of(context)
      .style
      .merge(studioActionText);
  final p = TextPainter(
      locale: Localizations.localeOf(context),
      textDirection: Directionality.of(context),
      textScaler: MediaQuery.textScalerOf(context),
      maxLines: 1);
  double size = 0;
  for (final label in labels) {
    p.text = TextSpan(text: label, style: style);
    p.layout();
    size += p.width.ceil() + 47;
  }
  p.dispose();
  return size;
}

/// Small shared controls. All sizes are logical pixels. The system text
/// scale, focus traversal, keyboard activation and high-contrast scheme apply.
class StudioAction extends StatelessWidget {
  const StudioAction(this.caption, this.icon, this.onPressed,
      {super.key,
      this.tip,
      this.primary = false,
      this.selected = false,
      this.iconOnly = false,
      this.focusNode});
  final String caption;
  final String? tip;
  final IconData icon;
  final bool primary, selected, iconOnly;
  final VoidCallback? onPressed;
  final FocusNode? focusNode;
  @override
  Widget build(BuildContext context) {
    final c = Theme.of(context).colorScheme;
    final style = TextButton.styleFrom(
      visualDensity: VisualDensity.standard,
      padding: EdgeInsets.symmetric(horizontal: iconOnly ? 7 : 10, vertical: 7),
      minimumSize: const Size(32, 32),
      tapTargetSize: MaterialTapTargetSize.shrinkWrap,
      foregroundColor: primary
          ? c.onPrimary
          : selected
              ? c.onPrimaryContainer
              : c.onSurface,
      disabledForegroundColor: c.onSurfaceVariant.withValues(alpha: MediaQuery.highContrastOf(context) ? .78 : .52),
      disabledBackgroundColor: primary ? c.surfaceContainerHighest : null,
      backgroundColor: primary
          ? c.primary
          : selected
              ? c.primaryContainer
              : null,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(7)),
      textStyle: studioActionText,
    );
    final child = TextButton(
        onPressed: onPressed,
        style: style,
        focusNode: focusNode,
        child: Row(mainAxisSize: MainAxisSize.min, children: [
          Icon(icon, size: 17),
          if (!iconOnly) ...[
            const SizedBox(width: 6),
            Flexible(child: Text(caption, softWrap: true))
          ],
        ]));
    final detail = tip?.trim() ?? '';
    final hint = detail.isEmpty || detail == caption ? caption :
        iconOnly && !detail.startsWith(caption) ? '$caption\n$detail' : detail;
    return Semantics(
        selected: selected,
        label: iconOnly ? caption : null,
      hint: detail.isNotEmpty && detail != caption ? detail : null,
        child: StudioHint(message: hint, iconOnly: iconOnly, excludeFromSemantics: true, child: child));
  }
}

/// Keep compact buttons discoverable by mouse, touch, and keyboard.
/// A mouse click must not leave a keyboard hint over the next dialog.
class StudioHint extends StatefulWidget {
  const StudioHint({super.key, required this.message, required this.child, this.iconOnly = true, this.excludeFromSemantics = false});
  final Widget child;
  final String message;
  final bool iconOnly, excludeFromSemantics;
  @override
  State<StudioHint> createState() => _StudioHintState();
}

class _StudioHintState extends State<StudioHint> {
  final _tip = GlobalKey<TooltipState>();
  bool _shown = false;
  bool _focused = false;

  void focus(bool active) {
    _focused = active;
    if (!active && _shown) {
      Tooltip.dismissAllToolTips();
      _shown = false;
    } else if (active &&
        widget.iconOnly &&
        HardwareKeyboard.instance.isLogicalKeyPressed(LogicalKeyboardKey.tab)) {
      // Focus notifications can arrive in either order. Let the previous
      // control dismiss its hint before showing the new keyboard target.
      Future<void>.microtask(() {
        if (!mounted || !_focused || !widget.iconOnly) return;
        _shown = _tip.currentState?.ensureTooltipVisible() ?? false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final tip = Tooltip(key: _tip, message: widget.message, excludeFromSemantics: widget.excludeFromSemantics,
        waitDuration: Duration(milliseconds: widget.iconOnly ? 260 : 480),
        child: widget.child);
    if (!widget.iconOnly) return tip;
    return Focus(canRequestFocus: false, skipTraversal: true, includeSemantics: false,
        onFocusChange: focus, child: tip);
  }
}

/// A single inspector is shared by all research editors. When it is present
/// the editor does not need a second copy of the same controls.
class StudioDock extends InheritedWidget {
  const StudioDock({super.key, required this.inspectorVisible, this.navigationVisible = false, this.statusVisible = false,
      required super.child});
  final bool inspectorVisible, navigationVisible, statusVisible;
  static StudioDock? of(BuildContext context) =>
      context.dependOnInheritedWidgetOfExactType<StudioDock>();
  @override
  bool updateShouldNotify(StudioDock oldWidget) =>
      inspectorVisible != oldWidget.inspectorVisible || navigationVisible != oldWidget.navigationVisible || statusVisible != oldWidget.statusVisible;
}

class StudioNotice extends StatelessWidget {
  const StudioNotice(this.text,
      {super.key,
      this.warning = false,
      this.error = false,
      this.onClose,
      this.action});
  final String text;
  final bool warning, error;
  final VoidCallback? onClose;
  final Widget? action;
  @override
  Widget build(BuildContext context) {
    final c = Theme.of(context).colorScheme;
    final color = error
        ? c.error
        : warning
            ? (c.brightness == Brightness.dark
                ? const Color(0xffffc670)
                : const Color(0xff89500a))
            : c.primary;
    return Semantics(
        liveRegion: true,
        child: DecoratedBox(
            decoration: BoxDecoration(
                color: color.withValues(alpha: .08),
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: color.withValues(alpha: .24))),
            child: Padding(
                padding:
                    const EdgeInsets.symmetric(vertical: 7, horizontal: 10),
                child: Row(children: [
                  Icon(
                      error
                          ? Icons.error_outline
                          : warning
                              ? Icons.warning_amber_rounded
                              : Icons.info_outline,
                      color: color,
                      size: 18),
                  const SizedBox(width: 8),
                  Expanded(
                      child: SelectableText(text,
                          style: TextStyle(color: color, fontSize: 13))),
                  if (action != null) action!,
                  if (onClose != null)
                    IconButton(
                        onPressed: onClose,
                        tooltip: MaterialLocalizations.of(context)
                            .closeButtonTooltip,
                        icon: const Icon(Icons.close, size: 16),
                        visualDensity: VisualDensity.compact),
                ]))));
  }
}

class StudioHeading extends StatelessWidget {
  const StudioHeading(this.label, {super.key, this.icon, this.action,
      this.operation = false});
  final bool operation;
  final IconData? icon;
  final String label;
  final Widget? action;
  @override
  Widget build(BuildContext context) {
    final c = Theme.of(context).colorScheme;
    return Semantics(header: true,
      child: Container(
        margin: const EdgeInsets.only(top: 9, bottom: 6),
        padding: operation ? const EdgeInsets.fromLTRB(7, 5, 5, 5) : const EdgeInsets.symmetric(vertical: 2),
        decoration: operation ? BoxDecoration(color: c.primaryContainer,
          borderRadius: BorderRadius.circular(6)) : null,
        child: Row(children: [
          if (icon != null) ...[
            Icon(icon, color: c.primary, size: 18),
            const SizedBox(width: 7)
          ],
          Expanded(
              child: Text(label,
                  style: const TextStyle(
                      fontWeight: FontWeight.w700, fontSize: 14))),
          if (action != null)
            ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 135),
                child: Semantics(container: true, child: action!)),
        ])));
  }
}

class StudioValue extends StatelessWidget {
  const StudioValue(this.name, this.value, {super.key, this.copy = false});
  final String name;
  final Object? value;
  final bool copy;
  @override
  Widget build(BuildContext context) {
    final c = Theme.of(context).colorScheme;
    final label = value == null || value == '' || (value is num && !(value as num).isFinite)
        ? '—' : '$value';
    const base = TextStyle(fontSize: 13, height: 1.4);
    final number = base.copyWith(fontWeight: FontWeight.w600,
        color: label == '—' ? c.onSurfaceVariant : c.onSurface,
        fontFeatures: const [FontFeature.tabularFigures()]);
    final title = Text(name, style: base.copyWith(color: c.onSurfaceVariant));
    Widget readout(TextAlign align) => copy
        ? SelectableText(label, style: number, textAlign: align)
        : Text(label, textAlign: align, style: number, softWrap: true);
    // Wrap uses the actual typeface, DPI and available width. It also
    // supports intrinsic layout in dialogs, where LayoutBuilder cannot.
    final stack = label.length > 34 || label.contains('\n');
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 3),
      child: stack
          ? Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [title, readout(TextAlign.start)])
          : Wrap(
              alignment: WrapAlignment.spaceBetween,
              crossAxisAlignment: WrapCrossAlignment.start,
              spacing: 8, runSpacing: 2,
              children: [title, readout(TextAlign.end)]),
    );
  }
}

class StudioNumber extends StatefulWidget {
  const StudioNumber(this.label, this.value, this.changed,
      {super.key,
      this.units,
      this.integer = false,
      this.min,
      this.max,
      this.validator,
      this.invalid,
      this.issue,
      this.onIssue,
      this.enabled = true,
      this.blur = true,
      this.explanation});
  final String label;
  final num value;
  final String? units, explanation;
  final bool integer, enabled, blur;
  final num? min, max;
  final String? Function(num)? validator;
  final ValueChanged<num> changed;
  final ValueChanged<bool>? invalid;
  final ({String text, String message})? issue;
  final ValueChanged<({String text, String message})?>? onIssue;
  @override
  State<StudioNumber> createState() => _StudioNumberState();
}

class _StudioNumberState extends State<StudioNumber> {
  late final ctrl =
      TextEditingController(text: widget.issue?.text ?? describe(widget.value));
  final focus = FocusNode();
  late String? error = widget.issue?.message;
  String describe(num n) => n.toString().replaceFirst(RegExp(r'\.0$'), '');
  @override
  void initState() {
    super.initState();
    focus.addListener(_blur);
  }

  @override
  void didUpdateWidget(StudioNumber old) {
    super.didUpdateWidget(old);
    if ((widget.value != old.value || old.issue != widget.issue) &&
        !focus.hasFocus) {
      ctrl.text = widget.issue?.text ?? describe(widget.value);
      error = widget.issue?.message;
    }
  }

  void _blur() {
    if (!focus.hasFocus && widget.blur && mounted) commit();
  }

  void commit({bool editing = false}) {
    if (!widget.enabled || !mounted) return;
    final value = widget.integer
        ? int.tryParse(ctrl.text.trim())
        : double.tryParse(ctrl.text.trim());
    final en = Localizations.localeOf(context).languageCode == 'en' &&
        !RegExp('[\u4e00-\u9fff]').hasMatch(widget.label);
    String? problem;
    if (value == null || !value.isFinite)
      problem = widget.integer
          ? (en ? 'Integer' : '请输入整数')
          : (en ? 'Number' : '请输入数值');
    else if (widget.min != null && value < widget.min!)
      problem = '≥ ${widget.min}';
    else if (widget.max != null && value > widget.max!)
      problem = '≤ ${widget.max}';
    else
      problem = widget.validator?.call(value);
    if (problem != null || error != null) {
      widget.onIssue
          ?.call(problem == null ? null : (text: ctrl.text, message: problem));
    }
    if (problem != error) {
      setState(() => error = problem);
      widget.invalid?.call(problem != null);
    }
    if (problem == null && value != null && value != widget.value)
      widget.changed(value);
  }

  @override
  void dispose() {
    focus.removeListener(_blur);
    focus.dispose();
    ctrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 6),
        child: TextField(
            controller: ctrl,
            focusNode: focus,
            enabled: widget.enabled,
            keyboardType: const TextInputType.numberWithOptions(
                decimal: true, signed: true),
            textAlign: TextAlign.end,
            style: const TextStyle(
                fontSize: 13, fontFeatures: [FontFeature.tabularFigures()]),
            onChanged: (_) => commit(editing: true),
            onSubmitted: (_) => commit(),
            decoration: InputDecoration(
                isDense: true,
                labelText: widget.label,
                suffixText: widget.units,
                errorText: error,
                helperText: widget.explanation,
                helperMaxLines: 4,
                contentPadding:
                    const EdgeInsets.symmetric(horizontal: 10, vertical: 12))),
      );
}

class StudioChoice<T> extends StatelessWidget {
  const StudioChoice(this.label, this.value, this.items, this.changed,
      {super.key, this.enabled = true});
  final String label;
  final T value;
  final Map<T, String> items;
  final ValueChanged<T> changed;
  final bool enabled;
  @override
  Widget build(BuildContext context) => Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: InputDecorator(
          decoration: InputDecoration(
              labelText: label,
              isDense: true,
              contentPadding:
                  const EdgeInsets.symmetric(horizontal: 10, vertical: 9)),
          child: DropdownButtonHideUnderline(
              child: DropdownButton<T>(
            value: items.containsKey(value) ? value : null,
            isDense: true,
            isExpanded: true,
            hint: Text('$value'),
            style:
                Theme.of(context).textTheme.bodyMedium?.copyWith(fontSize: 13),
            items: [
              for (final item in items.entries)
                DropdownMenuItem<T>(
                    value: item.key,
                    child: Tooltip(
                        message: item.value,
                        child: Text(item.value,
                            maxLines: 1, overflow: TextOverflow.ellipsis)))
            ],
            onChanged: enabled
                ? (v) {
                    if (v != null) changed(v);
                  }
                : null,
          ))));
}

Future<bool> studioConfirm(BuildContext context,
        {required String title,
        required Widget body,
        required String accept,
        required String cancel}) async =>
    await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
                scrollable: true,
                insetPadding: const EdgeInsets.all(16),
                title: Text(title),
                content: ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: 500),
                    child: body),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(ctx), child: Text(cancel)),
                  FilledButton(
                      onPressed: () => Navigator.pop(ctx, true),
                      child: Text(accept))
                ])) ??
    false;
