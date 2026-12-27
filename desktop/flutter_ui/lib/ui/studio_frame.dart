import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'command_registry.dart';
import 'command_icons.dart';
import 'studio_controls.dart';
import 'studio_hub.dart';
import 'documents.dart';

class StudioFrame extends StatefulWidget {
  const StudioFrame(
      {super.key,
      required this.hub,
      required this.layout,
      required this.tree,
      required this.editor,
      required this.inspector,
      required this.save,
      required this.change,
      required this.caption,
      required this.status,
      required this.enabled,
      required this.busy,
      required this.footer,
      required this.tabs,
      this.actions = const [],
      this.active = 'home',
      this.contextTip = '',
      this.sourceDetails = '',
      this.childBar,
      this.hasTabs = true});
  final StudioHub hub;
  final DocumentLayout layout;
  final Widget tree, editor, footer;
  final DocumentBar tabs;
  final Widget? inspector, childBar;
  final String caption, contextTip, sourceDetails, status, active;
  final bool enabled, busy, hasTabs;
  final List<Widget> actions;
  final VoidCallback save;
  final ValueChanged<VoidCallback> change;
  @override
  State<StudioFrame> createState() => StudioFrameState();
}

class StudioFrameState extends State<StudioFrame> {
  String? overlay;
  bool mini = false, narrow = false;
  final _panel = GlobalKey();
  final _scroll = ScrollController(keepScrollOffset: false);

  @override
  void dispose() {
    _scroll.dispose();
    super.dispose();
  }

  void _top() {
    if (_scroll.hasClients && _scroll.positions.length == 1) {
      _scroll.jumpTo(0);
    }
  }
  late bool rightVisible;
  StudioHub get hub => widget.hub;
  DocumentLayout get layout => widget.layout;
  String t(String zh, String en) => hub.tr(zh, en);
  void showInfo({bool toggle = false}) {
    if (!toggle) _top();
    if (narrow) {
      setState(() => overlay = toggle && overlay == 'info' ? null : 'info');
    } else if (toggle || layout.hideInfo) {
      widget.change(() => layout.hideInfo = !layout.hideInfo);
    }
  }

  void showTree({bool toggle = true}) {
    if (mini)
      setState(() => overlay = 'tree');
    else if (toggle || layout.hideTree)
      widget.change(() => layout.hideTree = !layout.hideTree);
  }

  void dismiss() {
    if (overlay != null) setState(() => overlay = null);
  }

  @override
  void didUpdateWidget(StudioFrame old) {
    super.didUpdateWidget(old);
    if (widget.caption != old.caption || widget.layout != old.layout) {
      overlay = null;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) _top();
      });
    }
  }

  Widget _nav(bool small, {bool quick = false}) {
    return StudioNavigation(
        hub: hub,
        tree: widget.tree,
        small: small,
        selected: widget.active,
        close: dismiss,
        toggleTree: showTree,
        quick: quick);
  }

  // Build the jump list only on request, in the order the sections are
  // actually displayed. Skip hidden/collapsed children and empty headings.
  List<PopupMenuEntry<BuildContext>> _locations(BuildContext ctx) {
    final menu = <PopupMenuEntry<BuildContext>>[];
    void collect(Element item) {
      final widget = item.widget;
      if (widget is Offstage && widget.offstage) return;
      if (widget is StudioHeading) {
        final box = item.findRenderObject();
        if (box is RenderBox && box.hasSize && !box.size.isEmpty) {
          menu.add(PopupMenuItem<BuildContext>(
              value: item, child: Row(children: [
                Icon(widget.icon ?? (widget.operation ? Icons.tune : Icons.subject),
                    size: 18, color: Theme.of(ctx).colorScheme.primary),
                const SizedBox(width: 9), Expanded(child: Text(widget.label)),
              ])));
        }
        return;
      }
      item.visitChildren(collect);
    }
    final body = _panel.currentContext;
    if (body != null) {
      menu.add(PopupMenuItem<BuildContext>(
        value: body, child: Row(children: [
          const Icon(Icons.vertical_align_top, size: 18), const SizedBox(width: 9),
          Expanded(child: Text(t('回到顶部', 'Back to top')))
        ])));
      body.visitChildElements(collect);
    }
    return menu;
  }

  Widget _properties({bool popup = false}) {
    final c = Theme.of(context).colorScheme;
    return Material(
        color: c.surface,
        child: Column(children: [
          Container(
              constraints: const BoxConstraints(minHeight: 40),
              padding: const EdgeInsets.symmetric(horizontal: 9),
              decoration: BoxDecoration(
                  color: c.surfaceContainer, border: Border(bottom: BorderSide(color: c.outlineVariant))),
              child: Row(children: [
                Icon(Icons.info_outline, color: c.primary, size: 18),
                const SizedBox(width: 7),
                Expanded(child: Text(t('检查器', 'Inspector'),
                    style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14))),
                PopupMenuButton<BuildContext>(
                    key: const Key('inspector-jump'),
                    tooltip: t('定位分区', 'Jump to section'),
                    icon: Icon(Icons.format_list_bulleted, size: 19, color: c.primary),
                    padding: EdgeInsets.zero,
                    constraints: const BoxConstraints(maxWidth: 270),
                    onSelected: (where) {
                      if (!mounted || !where.mounted) return;
                      if (where == _panel.currentContext) {
                        _top();
                      } else {
                        Scrollable.ensureVisible(where, duration: const Duration(milliseconds: 180));
                      }
                    },
                    itemBuilder: _locations),
                StudioAction(t('收起', 'Collapse'),
                    popup ? Icons.close : layout.treeRight ? Icons.first_page : Icons.last_page,
                    popup ? dismiss : () => showInfo(toggle: true), iconOnly: true)
              ])),
          Expanded(
              child: SingleChildScrollView(
                  controller: _scroll,
                  key: ValueKey(widget.caption),
                  padding: const EdgeInsets.fromLTRB(14, 5, 14, 24),
                  child: KeyedSubtree(key: _panel, child: widget.inspector!))),
        ]));
  }

  void _openSource() {
    final text = [
      widget.contextTip.isEmpty ? widget.caption : widget.contextTip,
      if (widget.status.isNotEmpty) widget.status,
      if (widget.sourceDetails.isNotEmpty) widget.sourceDetails,
    ].join('\n\n');
    showDialog<void>(
        context: context,
        builder: (context) => AlertDialog(
                scrollable: true,
                title: Text(t('完整来源', 'Source details')),
                content: SizedBox(
                    width: 540,
                    child:
                        SelectableText(text, key: const Key('source-details'))),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.of(context).pop(),
                      child: Text(t('关闭', 'Close')))
                ]));
  }

  Widget _trail(bool tiny, bool collapsed, bool hiddenTabs) {
    final c = Theme.of(context).colorScheme;
    final caption = Text(widget.caption,
        key: const Key('sample-context'),
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
        style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600));
    return Container(
        padding: const EdgeInsets.only(left: 9, right: 6, top: 3, bottom: 3),
        decoration: BoxDecoration(
            color: c.surface,
            border: Border(bottom: BorderSide(color: c.outlineVariant))),
        child: Row(children: [
          if (collapsed)
            StudioAction(t('导航与样品', 'Navigation'), Icons.menu_open, showTree,
                iconOnly: true),
          if (!tiny && !collapsed)
            Icon(Icons.folder_open, size: 18, color: c.primary),
          const SizedBox(width: 7),
          if (hiddenTabs)
            widget.tabs.allDocuments(tools: true, withClose: true),
          Expanded(
              child: widget.sourceDetails.isEmpty
                  ? caption
                  : Tooltip(
                      message:
                          '${widget.contextTip.isEmpty ? widget.caption : widget.contextTip}\n'
                          '${t("查看完整来源", "View full source")}',
                      child: InkWell(
                          key: const Key('source-details-open'),
                          onTap: _openSource,
                          borderRadius: BorderRadius.circular(5),
                          child: Padding(
                              padding: const EdgeInsets.symmetric(vertical: 8),
                              child: Row(children: [
                                Flexible(child: caption),
                                const SizedBox(width: 5),
                                Icon(Icons.info_outline,
                                    size: 15, color: c.primary),
                              ]))))),
          if (!tiny && widget.status.isNotEmpty) ...[
            const SizedBox(width: 8),
            Tooltip(
                message: widget.status,
                child: ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: 195),
                    child: Text(widget.status,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                            color: c.onSurfaceVariant, fontSize: 12.5))))
          ],
          ...widget.actions,
          if (widget.inspector != null && !rightVisible)
            StudioAction(
                t('检查器', 'Inspector'), Icons.tune, () => showInfo(toggle: true),
                iconOnly: tiny),
        ]));
  }

  @override
  Widget build(BuildContext context) => LayoutBuilder(builder: (context, box) {
        final c = Theme.of(context).colorScheme;
        final w = box.maxWidth;
        final left = layout.left
            .clamp(210.0, math.max(210.0, math.min(350, w * .25)))
            .toDouble();
        final right = layout.right < 280
            ? 306.0
            : layout.right.clamp(280.0, 360.0).toDouble();
        final collapseBar = w < 635 || box.maxHeight < 470;
        mini = w < 940 || collapseBar;
        final skinny = mini || layout.hideTree;
        final treeWidth = collapseBar
            ? 0.0
            : skinny
                ? 52.0
                : left;
        narrow = w - treeWidth - right < 518;
        rightVisible = !narrow && !layout.hideInfo && widget.inspector != null;
        // Resizing a drawer into a dock must not mount one editor twice.
        if (overlay == 'info' && (!narrow || widget.inspector == null) ||
            overlay == 'tree' && !mini) overlay = null;
        Widget grip(bool tree) => MouseRegion(
            cursor: SystemMouseCursors.resizeColumn,
            child: GestureDetector(
                behavior: HitTestBehavior.opaque,
                onHorizontalDragUpdate: (e) {
                  final dx = layout.treeRight ? -e.delta.dx : e.delta.dx;
                  setState(() {
                    if (tree)
                      layout.left = (left + dx).clamp(210.0, 350.0);
                    else
                      layout.right = (right - dx).clamp(280.0, 360.0);
                  });
                },
                onHorizontalDragEnd: (_) => widget.save(),
                child: Container(
                    width: 6,
                    color: c.surfaceContainer,
                    alignment: Alignment.center,
                    child: Container(
                        width: 2, height: 29, color: c.outlineVariant))));
        final l = <Widget>[
          if (!collapseBar) SizedBox(width: treeWidth, child: _nav(skinny)),
          if (!skinny && !collapseBar) grip(true)
        ];
        final r = <Widget>[
          if (rightVisible) ...[
            grip(false),
            SizedBox(width: right, child: _properties())
          ]
        ];
        return Stack(children: [
          Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            if (widget.busy && ModalRoute.isCurrentOf(context) != false)
              const LinearProgressIndicator(minHeight: 2),
            Expanded(
                child: Row(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                  if (layout.treeRight) ...r.reversed else ...l,
                  Expanded(
                      child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                        if (widget.hasTabs && box.maxHeight >= 395) widget.tabs,
                        _trail(
                            w < 795,
                            collapseBar,
                            widget.hasTabs &&
                                box.maxHeight < 395 &&
                                (layout.tabs.isNotEmpty ||
                                    layout.closed.isNotEmpty)),
                        if (widget.childBar != null && box.maxHeight > 525)
                          widget.childBar!,
                        Expanded(child: StudioDock(inspectorVisible: rightVisible, navigationVisible: !collapseBar,
                            statusVisible: w >= 795 && widget.status.isNotEmpty,
                      child: widget.editor)),
                      ])),
                  if (layout.treeRight) ...l.reversed else ...r,
                ])),
            const Divider(height: 1),
            if (box.maxHeight > 315) widget.footer,
          ]),
          if (overlay != null && (overlay == 'tree' || (!rightVisible && widget.inspector != null))) ...[
            Positioned.fill(
                child: ModalBarrier(
                    color: Colors.black26,
                    dismissible: true,
                    onDismiss: dismiss,
                    semanticsLabel: t('返回画布', 'Back to canvas'))),
            Align(
                alignment: overlay == 'tree'
                    ? Alignment.centerLeft
                    : Alignment.centerRight,
                child: Material(
                    elevation: 9,
                    child: SizedBox(
                        width: math.min(w, overlay == 'tree' ? 302 : 358),
                        child: overlay == 'tree'
                            ? StudioNavigation(
                                hub: hub,
                                tree: widget.tree,
                                small: false,
                                selected: widget.active,
                                close: dismiss,
                                toggleTree: dismiss)
                            : _properties(popup: true))))
          ]
        ]);
      });
}

class StudioNavigation extends StatelessWidget {
  const StudioNavigation(
      {super.key,
      required this.hub,
      required this.tree,
      required this.small,
      required this.selected,
      required this.close,
      required this.toggleTree,
      this.quick = false});
  final StudioHub hub;
  final Widget tree;
  final bool small, quick;
  final String selected;
  final VoidCallback close, toggleTree;
  String t(String zh, String en) => hub.tr(zh, en);
  void visit(String key) {
    close();
    if (key == 'home') {
      hub.run('home');
      return;
    }
    hub.directory(area: key);
  }

  Widget _item(BuildContext context, String key,
      {VoidCallback? onTap, String? label, IconData? icon}) {
    final c = Theme.of(context).colorScheme;
    final active = key == selected;
    final text = label ?? hub.areaLabel(key);
    final ink = active ? c.primary : c.onSurface;
    return StudioHint(
        message: text,
        excludeFromSemantics: true,
        iconOnly: small,
        child: Material(
            color: active ? c.primaryContainer : Colors.transparent,
            borderRadius: BorderRadius.circular(8),
            child: InkWell(
                key: ValueKey('area-$key'),
                onTap: onTap ?? () => visit(key),
                borderRadius: BorderRadius.circular(8),
                child: Semantics(
                    selected: active,
                    button: true,
                    label: small ? text : null,
                    child: Padding(
                        padding: EdgeInsets.symmetric(
                            horizontal: small ? 0 : 10, vertical: 8),
                        child: Row(
                            mainAxisAlignment: small
                                ? MainAxisAlignment.center
                                : MainAxisAlignment.start,
                            children: [
                              Icon(icon ?? areaIcons[key],
                                  size: 18, color: ink),
                              if (!small) ...[
                                const SizedBox(width: 9),
                                Expanded(
                                    child: Text(text,
                                        style: TextStyle(
                                            color: ink,
                                            fontSize: 13.5,
                                            fontWeight: active
                                                ? FontWeight.w700
                                                : FontWeight.w500))),
                                if (!active && onTap == null && key != 'home')
                                  Icon(Icons.chevron_right,
                                      color: c.outline, size: 16),
                              ]
                            ]))))));
  }

  @override
  Widget build(BuildContext context) => Material(
      color: Theme.of(context).colorScheme.surface,
      child: Padding(
          padding: EdgeInsets.symmetric(horizontal: small ? 5 : 8, vertical: 5),
          child: LayoutBuilder(builder: (context, box) {
            final main = [
              if (!quick && small)
                _item(context, 'tree',
                    icon: Icons.menu,
                    label: t('样品树', 'Sample tree'),
                    onTap: toggleTree),
              for (final key in [
                'home',
                'data',
                'tools',
                'workflow',
                'report',
                'references'
              ])
                _item(context, key),
              if (!small && hub.pinned.isNotEmpty)
                ...hub.pinned
                    .where((id) => resolveCommandId(id) != null)
                    .take(4)
                    .map((id) {
                  final cmd = commandById(id);
                  return _item(context, 'pin-$id',
                      icon: commandIcon(cmd.id),
                      label: cmd.label(hub.en), onTap: () {
                    close();
                    hub.run(id);
                  });
                }),
            ];
            final bottom = [
              _item(context, 'help'),
              if (quick)
                _item(context, 'tasks',
                    icon: commandIcon('sample.tasks'),
                    label: t('任务中心', 'Tasks'), onTap: () {
                  close();
                  hub.run('sample.tasks');
                }),
              _item(context, 'settings')
            ];
            if (small)
              return ListView(children: [...main, const Divider(), ...bottom]);
            return Column(children: [
              ConstrainedBox(
                  constraints: BoxConstraints(
                      maxHeight: box.maxHeight * (quick ? .48 : .5)),
                  child: ListView(shrinkWrap: true, children: main)),
              if (!quick)
                Row(children: [
                  Expanded(
                      child: Text(t('样品树', 'Sample tree'),
                          style: const TextStyle(
                              fontSize: 13, fontWeight: FontWeight.w600))),
                  StudioAction(t('收起样品树', 'Collapse sample tree'),
                      Icons.menu_open, toggleTree,
                      iconOnly: true, key: const Key('area-tree'))
                ])
              else
                const Divider(height: 11),
              Expanded(child: tree),
              const Divider(height: 9),
              ...bottom,
            ]);
          })));
}

class StudioMode extends StatelessWidget {
  const StudioMode({super.key, required this.hub, required this.compact});
  final StudioHub hub;
  final bool compact;
  @override
  Widget build(BuildContext context) {
    final options = {
      'normal': hub.tr('普通模式', 'Standard'),
      'expert': hub.tr('专业模式', 'Expert'),
      'workflow': hub.tr('工作流模式', 'Workflow')
    };
    return PopupMenuButton<String>(
        tooltip: hub.tr('工作模式与引导', 'Modes and guide'),
        onSelected: (mode) => hub.change(() {
              if (mode == 'guide') {
                hub.guide = !hub.guide;
              } else {
                hub.mode = mode;
              }
            }),
        itemBuilder: (_) => [
              for (final entry in options.entries)
                CheckedPopupMenuItem(
                    value: entry.key,
                    checked: hub.mode == entry.key,
                    child: Text(entry.value)),
              const PopupMenuDivider(),
              CheckedPopupMenuItem(
                  value: 'guide',
                  checked: hub.guide,
                  child: Text(hub.tr('显示操作引导', 'Show steps')))
            ],
        child: Padding(
            padding: const EdgeInsets.all(8),
            child: Row(mainAxisSize: MainAxisSize.min, children: [
              const Icon(Icons.dashboard_customize_outlined, size: 17),
              if (!compact) ...[
                const SizedBox(width: 5),
                Text(options[hub.mode]!, style: const TextStyle(fontSize: 13))
              ],
              const Icon(Icons.arrow_drop_down, size: 18)
            ])));
  }
}
