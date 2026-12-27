import 'dart:async';
import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'command_registry.dart';
import 'command_icons.dart';
import 'spectrum_canvas.dart';
import 'spectrum_document.dart';
import 'spectrum_sheet.dart';
import 'studio_controls.dart';

String spectrumState(SpectrumDocument d, bool en) {
  String t(String zh, String eng) => en ? eng : zh;
  if (d.error != null) return t('需核对', 'Check input');
  if (d.running)
    return d.task!.state == 'cancelling'
        ? t('正在取消', 'Cancelling')
        : t('正在处理', 'Running');
  if (d.frozen)
    return '${t('已归档', 'Archived')} · v${d.original?.raw['version'] ?? '–'}';
  if (d.recovery != null) return t('有待恢复草稿', 'Draft available');
  if (d.canApply) return t('预览 · 待应用', 'Preview · apply');
  if (d.rangeInput != null) return t('待确认范围', 'Confirm range');
  if (d.invalid.isNotEmpty) return t('核对参数', 'Check input');
  if (d.pending) return t('已变更 · 需重算', 'Changed · recalculate');
  if (d.hasDraft) return t('草稿 · 未归档', 'Draft · unarchived');
  if (d.fromParent) return t('预处理版本 · 派生编辑', 'Processed · new analysis');
  return t('只读原件', 'Read-only source');
}

class SpectrumView extends StatefulWidget {
  const SpectrumView(
      {super.key,
      required this.doc,
      required this.english,
      required this.run,
      required this.onInspector,
      required this.onCommands,
      this.recommended,
      required this.expert,
      required this.contextFor,
      required this.tableHeight,
      required this.resizeTable});
  final SpectrumDocument doc;
  final String? recommended;
  final bool english, expert;
  final ValueChanged<String> run;
  final VoidCallback onInspector, onCommands;
  final CommandContext Function() contextFor;
  final double tableHeight;
  final ValueChanged<double> resizeTable;
  @override
  State<SpectrumView> createState() => _SpectrumViewState();
}

class _SpectrumViewState extends State<SpectrumView> {
  SpectrumDocument get d => widget.doc;
  String t(String zh, String en) => widget.english ? en : zh;
  double? _dragHeight;

  Future<void> contextMenu(Offset position) async {
    final overlay = Overlay.of(context).context.findRenderObject() as RenderBox;
    final original = d;
    final ctx = widget.contextFor();
    final action = await showMenu<String>(
        context: context,
        position: RelativeRect.fromRect(
            Rect.fromLTWH(position.dx, position.dy, 1, 1),
            Offset.zero & overlay.size),
        items: [
          for (final id in [
            if (!d.frozen) ...[
              'spectrum.range',
              if (!d.xrd) 'spectrum.baseline',
              'peaks',
              'fit',
              'spectrum.preview',
              'spectrum.apply',
              'spectrum.archive'
            ],
            'spectrum.compare',
            'spectrum.export',
            'spectrum.undo',
            'spectrum.redo',
            if (!d.frozen) 'spectrum.discard'
          ])
            _menuItem(commandById(id), ctx)
        ]);
    if (mounted && action != null && d == original) widget.run(action);
  }

  PopupMenuItem<String> _menuItem(ResearchCommand cmd, CommandContext ctx) {
    final disabled = cmd.disabled(ctx, english: widget.english);
    return PopupMenuItem(
        value: cmd.id,
        enabled: disabled == null,
        child: Row(children: [
          Icon(commandIcon(cmd.id), size: 19),
          const SizedBox(width: 10),
          Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(cmd.label(widget.english)),
          if (disabled != null)
            Text(disabled, style: const TextStyle(fontSize: 12))
        ]))]));
  }

  Widget _action(String id, String zh, String en,
      {bool selected = false, bool primary = false, bool compact = false}) {
    final command = commandById(id);
    final disabled =
        command.disabled(widget.contextFor(), english: widget.english);
    return StudioAction(
        t(zh, en), commandIcon(command.id), disabled != null ? null : () => widget.run(id),
        key: ValueKey('run-$id'),
        selected: selected,
        primary: widget.recommended == null ? primary : widget.recommended == id,
        iconOnly: compact,
        tip: disabled ?? command.helpText(widget.english));
  }

  Widget _tools(double width, List<PlotLine> lines,
      {required bool short, required bool compactView}) {
    final tight = width < 545 || short;
    final showDirectory = StudioDock.of(context)?.navigationVisible != true;
    final textWidth = studioBarSpace(context, [
      if (!d.frozen) ...[
        if (!d.xrd) t('预处理', 'Process'),
        t('找峰', 'Peaks'),
        t('分峰拟合', 'Fit'),
        if (d.xrd) t('物相对照', 'Phases'),
        if (d.kind == 'uvvis') t('透射色度','Colorimetry')
      ] else ...[
        t('原件', 'Source'),
        if (d.operation == 'preprocess') ...[
          t('接着找峰', 'Find peaks'),
          t('接着拟合', 'Fit peaks')
        ] else
          t('排版出图', 'Publish')
      ],
      t('叠加', 'Overlay'),
      if (showDirectory) t('专业工具', 'Tools'),
      if (compactView) t('视图', 'View'),
      t(d.frozen ? '导出版本' : '选区导出', 'Export'),
    ]);
    final tiny = width < 380 || (short && width < textWidth - 135);
    final exportIcon = tiny || width < 490 || (short && width < textWidth - 65);
    final smallExtras = tiny || width < 490 || (tight && width < textWidth);
    final compactOverlay = tiny || (!short && width < textWidth - 80);
    final compactTools =
        tiny || (short && width < (widget.english ? 390 : 355));
    Widget tool(String id, String zh, String en, String op) =>
        _action(id, zh, en,
            selected: d.inspectTool == op, compact: compactTools);
    return Row(children: [
      Expanded(
          child: Wrap(spacing: 3, runSpacing: 2, children: [
        if (!d.frozen) ...[
          if (!d.xrd)
            tool('preprocess', '预处理', 'Process', 'preprocess'),
          tool('peaks', '找峰', 'Peaks', 'peaks'),
          tool('fit', '分峰拟合', 'Fit', 'fit'),
          if (d.xrd)
            tool('xrd', '物相对照', 'Phases', 'xrd'),
          if (d.kind == 'uvvis')
            _action('color', '透射色度', 'Colorimetry', compact: compactTools)
          else if (!tight && width > 660 && !d.xrd)
            _action('spectrum.reference', '参考匹配', 'Match'),
        ] else ...[
          _action('source', '原件', 'Source', compact: tiny),
          if (d.operation == 'preprocess') ...[
            _action('spectrum.continuePeaks', '接着找峰', 'Find peaks',
                compact: tiny),
            _action('spectrum.continueFit', '接着拟合', 'Fit peaks',
                compact: tiny),
          ] else
            _action('publication', '排版出图', 'Publish',
                compact: tiny),
          if (const {'fit','peaks'}.contains(d.operation) && !d.xrd)
            _action('spectrum.reference', '参考匹配', 'Match', compact: tiny)
          else if (!short && width > 550 && d.operation != 'preprocess')
            _action('result.json', '导出结果 JSON', 'Export JSON'),
        ],
        _action('spectrum.compare', '叠加', 'Overlay',
            compact: compactOverlay),
        if (compactView) _viewPopup(lines, label: !smallExtras),
        if (showDirectory) StudioAction(
            t('专业工具', 'Tools'), Icons.science_outlined, widget.onCommands,
            iconOnly: smallExtras)
      ])),
      _action('spectrum.export', d.frozen ? '导出版本' : '选区导出', 'Export',
          compact: exportIcon),
    ]);
  }

  List<(String, IconData, String)> get _modes => [
        if (!d.frozen) ('range', Icons.highlight_alt, t('框选', 'Range')),
        ('zoom', Icons.zoom_in, t('缩放', 'Zoom')),
        ('pan', Icons.pan_tool_alt_outlined, t('平移', 'Pan')),
        if (!d.frozen &&
            d.operation == 'preprocess' &&
            d.options['baseline'] == 'anchors')
          ('anchors', Icons.polyline_outlined, t('编辑锚点', 'Edit anchors')),
        if (!d.frozen && d.operation == 'fit')
          ('initial', scienceSeedPeak, t('图上设初峰', 'Pick seeds'))
      ];

  Widget _viewPopup(List<PlotLine> lines, {bool? label}) {
    final condensed = label != null;
    final doc = d;
    final title = condensed ? t('视图', 'View') : t('谱线图层', 'Layers');
    final glyph = condensed ? Icons.settings_overscan : Icons.layers_outlined;
    return PopupMenuButton<String>(
      key: const Key('spectrum-layers'),
      tooltip: title,
      icon: condensed ? null : Icon(glyph, size: 19),
      onSelected: (id) {
        if (!mounted || d != doc) return;
        if (id == 'drop') {
          d.clearReference();
          return;
        }
        if (id == 'reset') {
          d.zoom = null;
        } else if (id.startsWith('mode:')) {
          d.mode = id.substring(5);
        } else if (!d.hidden.remove(id)) {
          d.hidden.add(id);
        }
        d.update();
      },
      itemBuilder: (_) => [
        if (condensed) ...[
          PopupMenuItem(
              enabled: false,
              child: Text(
                  '${spectrumNumber(d.range.$1)} – ${spectrumNumber(d.range.$2)} ${d.xUnit} · ${d.selectedCount} ${t('点', 'pts')}')),
          for (final (id, icon, name) in _modes)
            CheckedPopupMenuItem(
                value: 'mode:$id', checked: d.mode == id, child: Row(children: [Icon(icon, size: 18), const SizedBox(width: 8), Flexible(child: Text(name))])),
          PopupMenuItem(value: 'reset', child: Text(t('复位视野', 'Reset view'))),
          const PopupMenuDivider(),
        ],
        for (final line in lines)
          CheckedPopupMenuItem(
              enabled: line.id != 'input',
              checked: !d.hidden.contains(line.id),
              value: line.id,
              child: Text('${line.label}  ${line.data.unit}')),
        if (d.reference != null)
          PopupMenuItem(
              value: 'drop', child: Text(t('移除对照谱', 'Remove overlay'))),
      ],
      child: !condensed
          ? null
          : SizedBox(
              height: 32,
              child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 7),
                  child: Row(mainAxisSize: MainAxisSize.min, children: [
                    Icon(glyph, size: 17),
                    if (label) ...[
                      const SizedBox(width: 6),
                      Text(title,
                          style: const TextStyle(
                              fontSize: 13, fontWeight: FontWeight.w600))
                    ],
                  ]))),
    );
  }

  Widget _views(double width, List<PlotLine> lines) {
    final compact = width < 525;
    return Row(children: [
      for (final (id, icon, label) in _modes)
        StudioAction(label, icon, () {
          d.mode = id;
          d.update();
        },
            key: ValueKey('trace-mode-$id'),
            iconOnly: compact || (width < 710 && (id == 'anchors' || id == 'initial')),
            selected: d.mode == id),
      StudioAction(t('复位视野', 'Reset view'), Icons.fit_screen_outlined, () {
        d.zoom = null;
        d.update();
      }, iconOnly: true),
      const Spacer(),
      if (width > 450)
        Expanded(
            flex: 15,
            child: Align(
                alignment: Alignment.centerRight,
                child: Tooltip(
                    message: _preciseLabel,
                    child: Text(_rangeLabel,
                        style: const TextStyle(
                            fontSize: 12.5,
                            fontFeatures: [FontFeature.tabularFigures()]),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis)))),
      _viewPopup(lines),
    ]);
  }

  String get _rangeLabel =>
      '${spectrumNumber(d.range.$1)} – ${spectrumNumber(d.range.$2)} ${d.xUnit}  ·  ${d.selectedCount} ${t('点', 'pts')}';

  String get _preciseLabel =>
      '${d.range.$1} – ${d.range.$2} ${d.xUnit}  ·  ${d.selectedCount} ${t('点', 'pts')}';

  Widget _alerts(List<String> warnings, {required bool small}) {
    final dark = Theme.of(context).brightness == Brightness.dark;
    final name = '${warnings.length} ${t('项需核对', 'alerts')}';
    final tint = dark ? Colors.amber.shade200 : Colors.brown.shade800;
    return Tooltip(
        message: name,
        child: InkWell(
            key: const Key('spectrum-alerts'),
            borderRadius: BorderRadius.circular(6),
            onTap: () async {
              final source = d;
              final scope = _preciseLabel;
              final inspect = await showDialog<bool>(
                  context: context,
                  builder: (ctx) => AlertDialog(
                          scrollable: true,
                          title: Text(name),
                          content: SizedBox(
                              width: 480,
                              child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    SelectableText(scope),
                                    for (final warning in warnings)
                                      Padding(
                                          padding:
                                              const EdgeInsets.only(top: 10),
                                          child: SelectableText(warning))
                                  ])),
                          actions: [
                            TextButton(
                                onPressed: () => Navigator.pop(ctx),
                                child: Text(t('关闭', 'Close'))),
                            FilledButton.tonal(
                                onPressed: () => Navigator.pop(ctx, true),
                                child: Text(t('查看参数', 'Inspect')))
                          ]));
              if (mounted && d == source && inspect == true)
                widget.onInspector();
            },
            child: Padding(
                padding: EdgeInsets.symmetric(
                    horizontal: 5, vertical: small ? 6 : 2),
                child: Row(mainAxisSize: MainAxisSize.min, children: [
                  Icon(Icons.warning_amber, color: tint, size: 16),
                  const SizedBox(width: 2),
                  Text(small ? '${warnings.length}' : name,
                      style: TextStyle(color: tint, fontSize: 12))
                ]))));
  }

  Widget _scopeStatus() {
    final state = spectrumState(d, widget.english);
    final c = Theme.of(context).colorScheme;
    final pending = d.rangeInput != null;
    final text = pending
        ? t('待确认范围', 'Confirm range')
        : d.invalid.isNotEmpty
            ? t('核对参数', 'Check input')
            : _rangeLabel;
    return Tooltip(
        message: '$state\n$_preciseLabel',
        child: InkWell(
            key: const Key('spectrum-range-open'),
            onTap: widget.onInspector,
            borderRadius: BorderRadius.circular(5),
            child: Padding(
                padding: const EdgeInsets.symmetric(vertical: 6),
                child: Text(text,
                    key: const Key('spectrum-visible-range'),
                    textAlign: TextAlign.end,
                    overflow: TextOverflow.ellipsis,
                    maxLines: 1,
                    style: TextStyle(
                        fontSize: 12,
                        fontFeatures: const [FontFeature.tabularFigures()],
                        color: d.invalid.isNotEmpty
                            ? c.error
                            : c.onSurfaceVariant)))));
  }

  Widget _footer(double width, bool tall, bool reduced, List<String> alerts) {
    final sheet = d.showsSheet(tall);
    final hasPeaks = d.displayed!.rows.isNotEmpty;
    final detached = StudioDock.of(context) == null;
    final button = sheet
        ? t('返回图谱', 'Back to plot')
        : t('数据表', 'Sheet');
    final fixed = studioBarSpace(
        context,
        d.frozen
            ? [t('复用参数', 'Reuse'), t('样品报告', 'Report')]
            : [t('预览', 'Preview'), t('应用', 'Apply'), t('归档', 'Archive')]);
    final accessories = studioBarSpace(context,
        [button, if (!sheet && hasPeaks) t('峰表', 'Peaks'), if (detached) t('参数', 'Inspector')]);
    final reserve = reduced && alerts.isNotEmpty ? 48.0 : 0.0;
    // Reserve the measured range width before reducing labels. This also
    // covers non-default fonts and Windows text-size preferences.
    final scopeWidth = reduced
        ? math.max(165.0, studioBarSpace(context, [_rangeLabel]) - 36)
        : 42.0;
    final tight = width < fixed + accessories + scopeWidth + reserve;
    final tiny = width <
        fixed + ((!sheet && hasPeaks) ? 74 : 42) + (detached ? 32 : 0) + reserve + (reduced ? scopeWidth : 0);
    return Row(children: [
      StudioAction(
          button,
          sheet ? Icons.keyboard_arrow_down : commandIcon('table'),
          () => d.requestSheet(!sheet, tab: sheet ? null : 'input'),
          key: const Key('trace-sheet'),
          tip: sheet ? t('收起数据表，返回图谱', 'Collapse sheet and return to plot') : null,
          iconOnly: tight || (sheet && tall)),
      if (!sheet && hasPeaks)
        StudioAction(t('峰表', 'Peaks'), commandIcon('quick.peakTable'),
          () => d.requestSheet(true, tab: 'peaks'),
          key: const Key('trace-peaks'), iconOnly: tight),
      if (reduced)
        Expanded(child: _scopeStatus())
      else if (!tight && StudioDock.of(context)?.statusVisible != true)
        Expanded(
            child: Text(spectrumState(d, widget.english),
                textAlign: TextAlign.end,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                    fontSize: 12,
                    color: Theme.of(context).colorScheme.onSurfaceVariant)))
      else
        const Spacer(),
      if (reduced && alerts.isNotEmpty) _alerts(alerts, small: true),
      const SizedBox(width: 5),
      if (d.running) ...[
        _Elapsed(d.task!),
        if (d.cancellable)
          StudioAction(t('取消', 'Cancel'), Icons.close, d.cancel),
      ] else if (d.frozen) ...[
        if (!d.original!.locked)
          _action('spectrum.recipe', '复用参数', 'Reuse',
              compact: tiny),
        _action('report', '样品报告', 'Report',
            compact: tiny),
      ] else ...[
        _action('spectrum.preview', '预览', 'Preview',
            primary: !d.canApply && !d.canArchive, compact: tiny),
        _action('spectrum.apply', '应用', 'Apply',
            primary: d.canApply, compact: tiny),
        _action('spectrum.archive', '归档', 'Archive',
            primary: d.canArchive, compact: tiny),
      ],
      if (detached) StudioAction(t('参数', 'Inspector'), Icons.tune, widget.onInspector,
          iconOnly: tight)
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final c = Theme.of(context).colorScheme;
    if (d.original == null)
      return Center(
          child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 420),
              child: SingleChildScrollView(
                  child: Column(mainAxisSize: MainAxisSize.min, children: [
                // Sessions defer the initial read until after the first
                // build. A pending first frame is not a failed restore.
                if (d.running ||
                    (d.error == null &&
                        (d.task == null || d.task?.state == 'done')))
                  CircularProgressIndicator(
                    semanticsLabel: t('正在读取光谱', 'Loading spectrum'),
                  )
                else ...[
                  StudioNotice(
                      d.error ?? d.notice ?? t('未能读取此版本。', 'Could not read this version.'),
                      error: true),
                  Wrap(children: [
                    StudioAction(
                        t('重新读取', 'Read again'), Icons.refresh, () => d.open()),
                    StudioAction(t('查看来源', 'Source'), Icons.reply,
                        () => widget.run('source')),
                    StudioAction(t('查看详情', 'Inspect'), Icons.info_outline,
                        widget.onInspector)
                  ])
                ]
              ]))));
    final lines = plotLines(d, widget.english, c);
    final shown = lines
        .where((s) => s.id == 'input' || !d.hidden.contains(s.id))
        .toList();
    final title = switch (d.kind) {
      'raman' => t('拉曼位移', 'Raman shift'),
      'ir' => t('波数', 'Wavenumber'),
      'uvvis' => t('波长', 'Wavelength'),
      'xrd' => '2θ',
      _ => 'X'
    };
    return Material(
        color: c.surface,
        child: LayoutBuilder(builder: (context, box) {
          final width = box.maxWidth;
          final warning = d.error ?? d.persistenceError ?? d.notice;
          final tall = box.maxHeight >=
              405 + (warning == null ? 0 : 82) + (d.recovery == null ? 0 : 74);
          final alerts =
              {...d.original!.warnings, ...d.displayed!.warnings}.toList();
          // When the view strip or on-plot legend is inaccessible, keep
          // the active interval and the warnings next to the action buttons.
          final reduced = box.maxHeight < 315 ||
              width <= 450 ||
              !tall &&
                  (warning != null || d.recovery != null || d.showsSheet(tall));
          return Column(children: [
            if (box.maxHeight >= 154)
              Padding(
                  padding: const EdgeInsets.fromLTRB(6, 4, 6, 3),
                  child: _tools(width - 12, lines,
                      short: box.maxHeight < 355,
                      compactView: box.maxHeight < 315)),
            const Divider(height: 1),
            if (d.recovery != null)
              Wrap(crossAxisAlignment: WrapCrossAlignment.center, children: [
                Text(t('发现同版本草稿', 'Draft found')),
                StudioAction(
                    t('核对并恢复', 'Restore'),
                    Icons.settings_backup_restore,
                    d.running ? null : d.recover),
                StudioAction(
                    t('删除草稿', 'Discard'),
                    Icons.delete_outline,
                    d.running
                        ? null
                        : () async {
                            if (await studioConfirm(context,
                                title: t('删除草稿？', 'Discard?'),
                                body: Text(t('只删除这份未归档草稿。',
                                    'Only this local draft will be removed.')),
                                accept: t('删除', 'Discard'),
                                cancel: t('取消', 'Cancel'))) d.skipRecovery();
                          })
              ]),
            if (warning != null)
              ConstrainedBox(
                  constraints: BoxConstraints(
                      maxHeight: math.min(82, box.maxHeight * .19)),
                  child: SingleChildScrollView(
                      child: StudioNotice(warning,
                          error: d.error != null || d.persistenceError != null,
                          onClose: d.persistenceError != null
                              ? null
                              : () {
                                  d.error = d.notice = null;
                                  d.update();
                                }))),
            if (box.maxHeight >= 315) _views(width, lines),
            if (d.running) const LinearProgressIndicator(minHeight: 2),
            Expanded(child: LayoutBuilder(builder: (context, v) {
              final showBoth = tall && v.maxHeight >= 255;
              final collapsed =
                  d.showsSheet(tall) && !showBoth && v.maxHeight > 100;
              final height = (_dragHeight ?? widget.tableHeight)
                  .clamp(112.0, math.max(112.0, v.maxHeight * .53))
                  .toDouble();
              return Column(children: [
                if (!collapsed) ...[
                  if (v.maxHeight >= 180)
                    Padding(
                        padding: const EdgeInsets.fromLTRB(12, 1, 10, 5),
                        child: Row(children: [
                          Expanded(
                              child:
                                  Wrap(spacing: 12, runSpacing: 3, children: [
                            for (final s in shown.take(width < 530 ? 3 : 6))
                              ConstrainedBox(
                                  constraints: BoxConstraints(
                                      maxWidth: math.min(160, width * .32)),
                                  child: Row(
                                      mainAxisSize: MainAxisSize.min,
                                      children: [
                                        Icon(Icons.horizontal_rule,
                                            color: s.color, size: 18),
                                        const SizedBox(width: 3),
                                        Flexible(
                                            child: Tooltip(
                                                message: s.label,
                                                child: Text(s.label,
                                                    maxLines: 1,
                                                    overflow:
                                                        TextOverflow.ellipsis,
                                                    style: const TextStyle(
                                                        fontSize: 12)))),
                                      ]))
                          ])),
                          if (!reduced && alerts.isNotEmpty)
                            _alerts(alerts, small: false),
                        ])),
                  Expanded(
                      child: ClipRect(
                          child: SpectrumCanvas(
                              doc: d,
                              english: widget.english,
                              lines: shown,
                              axisTitle: '$title (${d.xUnit})',
                              onContextMenu: contextMenu))),
                ],
                if (d.showsSheet(tall)) ...[
                  if (showBoth)
                    MouseRegion(
                        cursor: SystemMouseCursors.resizeRow,
                        child: GestureDetector(
                            behavior: HitTestBehavior.opaque,
                            onVerticalDragUpdate: (e) => setState(() =>
                                _dragHeight = (height - e.delta.dy)
                                    .clamp(112.0, v.maxHeight * .53)),
                            onVerticalDragEnd: (_) {
                              widget.resizeTable(height);
                              setState(() => _dragHeight = null);
                            },
                            child: Container(
                                height: 7,
                                color: c.surfaceContainer,
                                alignment: Alignment.center,
                                child: Container(
                                    width: 34, height: 2, color: c.outline)))),
                  if (v.maxHeight > 100)
                    SizedBox(
                        height: showBoth ? height : v.maxHeight,
                        child: SpectrumSheet(
                            key: ValueKey((d, d.channel)),
                            doc: d,
                            english: widget.english)),
                ]
              ]);
            })),
            const Divider(height: 1),
            Padding(
                padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 4),
                child: _footer(width - 10, tall, reduced, alerts))
          ]);
        }));
  }
}

class _Elapsed extends StatefulWidget {
  const _Elapsed(this.task);
  final SpectrumActivity task;
  @override
  State<_Elapsed> createState() => _ElapsedState();
}

class _ElapsedState extends State<_Elapsed> {
  late final Timer timer;
  @override
  void initState() {
    super.initState();
    timer = Timer.periodic(const Duration(seconds: 1), (_) {
      if (mounted) setState(() {});
    });
  }

  @override
  void dispose() {
    timer.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) =>
      Text('${widget.task.elapsed.inSeconds} s',
          style: const TextStyle(fontSize: 12));
}
