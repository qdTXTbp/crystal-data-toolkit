import 'package:flutter/material.dart';

/// Keep review actions available when the keyboard takes part of the window.
/// The body and footer have separate scroll areas at very low heights.
class WorkflowReportFrame extends StatelessWidget {
  const WorkflowReportFrame({
    super.key,
    required this.title,
    required this.english,
    required this.busy,
    required this.body,
    required this.actions,
    this.progress,
    this.maxWidth = 900,
    this.scrollBody = true,
    this.icon = Icons.description_outlined,
  });

  final String title;
  final bool english, busy, scrollBody;
  final IconData icon;
  final Widget body;
  final List<Widget> actions;
  final Widget? progress;
  final double maxWidth;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context), c = theme.colorScheme;
    final close = english ? 'Close' : '关闭';
    return PopScope(
      canPop: !busy,
      child: Dialog(
        insetPadding: const EdgeInsets.all(12),
        clipBehavior: Clip.antiAlias,
        child: ConstrainedBox(
          constraints: BoxConstraints(maxWidth: maxWidth, maxHeight: 900),
          child: LayoutBuilder(builder: (context, size) {
            final compact = size.maxHeight < 530 || size.maxWidth < 720;
            final pad = compact ? 10.0 : 22.0;
            final small = size.maxHeight < 230;
            return Column(mainAxisSize: MainAxisSize.min, children: [
              Padding(
                padding: EdgeInsets.fromLTRB(
                    pad, compact ? 0 : 8, 6, compact ? 0 : 8),
                child: Row(children: [
                  if (size.maxWidth >= 480) ...[
                    Icon(icon, color: c.primary),
                    const SizedBox(width: 10),
                  ],
                  Expanded(
                      child: Semantics(
                          header: true,
                          child: Tooltip(
                              message: title,
                              child: Text(title,
                                  maxLines: small ? 1 : 2,
                                  overflow: TextOverflow.ellipsis,
                                  style: compact
                                      ? theme.textTheme.titleMedium
                                      : theme.textTheme.titleLarge)))),
                  if (size.maxWidth < 430)
                    IconButton(
                        key: const Key('workflow-report-close'),
                        tooltip: close,
                        icon: const Icon(Icons.close),
                        onPressed: busy ? null : () => Navigator.pop(context))
                  else
                    TextButton(
                        key: const Key('workflow-report-close'),
                        onPressed: busy ? null : () => Navigator.pop(context),
                        child: Text(close)),
                ]),
              ),
              const Divider(height: 1),
              Expanded(
                child: scrollBody
                    ? SingleChildScrollView(
                        key: const Key('workflow-report-body'),
                        padding: EdgeInsets.symmetric(
                            horizontal: pad, vertical: compact ? 8 : 16),
                        child: body,
                      )
                    : Padding(
                        padding: EdgeInsets.symmetric(
                            horizontal: pad, vertical: compact ? 3 : 12),
                        child: body,
                      ),
              ),
              if (actions.isNotEmpty || progress != null) ...[
                const Divider(height: 1),
                ConstrainedBox(
                  constraints: BoxConstraints(maxHeight: size.maxHeight * .4),
                  child: SingleChildScrollView(
                    primary: false,
                    padding: EdgeInsets.symmetric(
                        horizontal: pad, vertical: compact ? 3 : 9),
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          if (progress != null) progress!,
                          if (actions.isNotEmpty)
                            Wrap(
                              alignment: WrapAlignment.end,
                              crossAxisAlignment: WrapCrossAlignment.center,
                              spacing: 8,
                              runSpacing: 4,
                              children: actions,
                            )
                        ]),
                  ),
                ),
              ],
            ]);
          }),
        ),
      ),
    );
  }
}
