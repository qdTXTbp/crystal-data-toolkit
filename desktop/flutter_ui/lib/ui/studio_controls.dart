import 'package:flutter/material.dart';

/// A text button uses 20 logical pixels of horizontal padding and 23 for
/// the glyph and its gap. Measure with the active locale, font and scale.
double studioBarSpace(BuildContext context, List<String> labels) {
  final style = DefaultTextStyle.of(context)
      .style
      .merge(const TextStyle(fontSize: 13, fontWeight: FontWeight.w600));
  final p = TextPainter(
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
      disabledForegroundColor: c.onSurfaceVariant,
      disabledBackgroundColor: primary ? c.surfaceContainerHighest : null,
      backgroundColor: primary
          ? c.primary
          : selected
              ? c.primaryContainer
              : null,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(7)),
      textStyle: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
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
    return Semantics(
        selected: selected,
        child: Tooltip(
            message: tip ?? caption,
            waitDuration: const Duration(milliseconds: 400),
            child: child));
  }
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
  const StudioHeading(this.label, {super.key, this.icon, this.action});
  final IconData? icon;
  final String label;
  final Widget? action;
  @override
  Widget build(BuildContext context) {
    final c = Theme.of(context).colorScheme;
    return Padding(
        padding: const EdgeInsets.only(top: 8, bottom: 7),
        child: Row(children: [
          if (icon != null) ...[
            Icon(icon, color: c.primary, size: 18),
            const SizedBox(width: 7)
          ],
          Expanded(
              child: Text(label,
                  style: const TextStyle(
                      fontWeight: FontWeight.w700, fontSize: 14))),
          if (action != null) action!,
        ]));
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
    final label = value == null || value == '' ? '—' : '$value';
    const style =
        TextStyle(fontSize: 13, fontFeatures: [FontFeature.tabularFigures()]);
    return Padding(
        padding: const EdgeInsets.symmetric(vertical: 3),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Expanded(
              flex: 4,
              child: Text(name,
                  style: TextStyle(fontSize: 13, color: c.onSurfaceVariant))),
          const SizedBox(width: 7),
          Expanded(
              flex: 7,
              child: copy
                  ? SelectableText(label,
                      style: style, textAlign: TextAlign.end)
                  : Text(label,
                      textAlign: TextAlign.end, style: style, softWrap: true)),
        ]));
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
