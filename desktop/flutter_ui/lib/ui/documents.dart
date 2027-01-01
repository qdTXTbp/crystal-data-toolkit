import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter/foundation.dart' show listEquals;
import 'drag_guard.dart';
import '../api.dart';
import 'sample_browser.dart';
import 'site_differences.dart';
import 'peak_review.dart';
import 'comparison.dart';
import 'beam_correction.dart' show beamCorrectionOp, BeamSummary;
import 'pls.dart' show plsOp, PlsResults;
import 'quantitation.dart' show quantitationOp, QuantitationTable;
import 'series_trend.dart' show seriesTrendOp, SeriesTrendView;
import 'vendor_comparison.dart' show vendorComparisonOp;

const views = {'source': '原始数据', 'plot': '图与分析', 'table': '结果表'};

class OpenDocument {
  OpenDocument(this.asset, this.result, this.view,
      {Map? spectrum, this.closedAt}) {
    this.spectrum = spectrum;
  }
  int? closedAt;
  Map? _spectrum;
  Map? get spectrum => _spectrum;
  set spectrum(Map? value) {
    // Queued autosaves and simultaneous source/result tabs must never share
    // a mutable comparison-channel list with a live spectrum widget.
    _spectrum = value == null
        ? null
        : Map.unmodifiable({
            ...value,
            if (value['compare'] is List)
              'compare': List.unmodifiable(value['compare'] as List)
          });
  }
  final String asset;
  final String? result;
  String view;
  String get id => result ?? asset;
  Map<String, dynamic> snapshot() =>
      {'asset': asset, 'result': result, 'view': view,
       if (closedAt != null) 'closedAt': closedAt,
       if(spectrum!=null)'spectrum':spectrum};
}

class DocumentLayout {
  final tabs = <OpenDocument>[];
  final closed = <OpenDocument>[];
  final sheetViews = <String, Map>{};
  void rememberSheet(String asset, Map? location) {
    sheetViews.remove(asset);
    if (location == null) return;
    sheetViews[asset] = Map.unmodifiable(location);
    if (sheetViews.length > 256) sheetViews.remove(sheetViews.keys.first);
  }
  String? active, pinned;
  double left = 248, right = 218, ratio = .5;
  // Legacy width fields belong to the tree and properties respectively.
  bool hideTree = false, hideInfo = false, treeRight = false;

  void swapPanels() => treeRight = !treeRight;
  void resetPanels() {
    left = 248;
    right = 218;
    ratio = .5;
    treeRight = hideTree = hideInfo = false;
  }
  OpenDocument? find(String? id) => tabs.where((e) => e.id == id).firstOrNull;

  DocumentLayout([Map? state]) {
    if (state == null) return;
    for (final e in (state['sheetViews'] as Map? ?? {}).entries) {
      rememberSheet(e.key, e.value);
    }
    for (final item in state['tabs'] ?? []) {
      tabs.add(OpenDocument(item['asset'], item['result'], item['view'],spectrum:item['spectrum']));
    }
    for (final item in state['closed'] ?? []) {
      closed.add(OpenDocument(item['asset'], item['result'], item['view'],
          spectrum: item['spectrum'], closedAt: item['closedAt']));
    }
    active = state['active'];
    pinned = state['pinned'];
    left = (state['left'] ?? left).toDouble();
    right = (state['right'] ?? right).toDouble();
    ratio = (state['ratio'] ?? ratio).toDouble();
    treeRight = state['treeRight'] == true;
    hideTree = state['hideTree'] ?? false;
    hideInfo = state['hideInfo'] ?? false;
  }
  Map<String, dynamic> snapshot() => {
        'tabs': [for (final t in tabs) t.snapshot()],
        'closed': [for (final t in closed) t.snapshot()],
        if (sheetViews.isNotEmpty) 'sheetViews': {...sheetViews},
        'active': active,
        'pinned': pinned,
        'left': left,
        'right': right,
        'ratio': ratio,
        'hideTree': hideTree,
        'treeRight': treeRight,
        'hideInfo': hideInfo
      };

  void open(OpenDocument doc) {
    final old = find(doc.id);
    if (old == null) {
      if (tabs.length >= 256) throw const FormatException('请先关闭部分文档。');
      final recent = closed
          .where((t) => t.id == doc.id && t.asset == doc.asset)
          .firstOrNull;
      doc.spectrum ??= recent?.spectrum;
      final index = recent?.closedAt ?? tabs.length;
      doc.closedAt = null;
      tabs.insert(index.clamp(0, tabs.length), doc);
    } else {
      old.view = doc.view;
    }
    active = doc.id;
    closed.removeWhere((t) => t.id == doc.id);
  }

  void close(OpenDocument doc) {
    final i = tabs.indexOf(doc);
    if (i < 0) return;
    tabs.removeAt(i);
    doc.closedAt = i;
    closed.add(doc);
    if (closed.length > 32) closed.removeAt(0);
    if (pinned == doc.id) pinned = null;
    if (active == doc.id)
      active = tabs.isEmpty ? null : tabs[i.clamp(0, tabs.length - 1)].id;
  }
}

class PanelGrip extends StatelessWidget {
  const PanelGrip({super.key, required this.move, required this.save});
  final ValueChanged<double> move;
  final VoidCallback save;
  @override
  Widget build(BuildContext context) => MouseRegion(
      cursor: SystemMouseCursors.resizeColumn,
      child: GestureDetector(
          behavior: HitTestBehavior.opaque,
          onHorizontalDragUpdate: (d) => move(d.delta.dx),
          onHorizontalDragEnd: (_) => save(),
          onHorizontalDragCancel: save,
          child: const SizedBox(width: 12, child: VerticalDivider(width: 12))));
}

class DocumentShortcuts extends StatelessWidget {
  const DocumentShortcuts(
      {super.key,
      required this.layout,
      required this.busy,
      required this.select,
      required this.close,
      required this.child});
  final DocumentLayout layout;
  final bool busy;
  final ValueChanged<OpenDocument> select, close;
  final Widget child;

  @override
  Widget build(BuildContext context) => Focus(
      autofocus: true,
      onKeyEvent: (_, event) {
        final keyboard = HardwareKeyboard.instance;
        if (busy ||
            event is! KeyDownEvent ||
            !keyboard.isControlPressed ||
            keyboard.isAltPressed ||
            keyboard.isMetaPressed ||
            FocusManager.instance.primaryFocus?.context
                    ?.findAncestorWidgetOfExactType<EditableText>() !=
                null) {
          return KeyEventResult.ignored;
        }
        final key = event.logicalKey;
        final shift = keyboard.isShiftPressed;
        final current = layout.find(layout.active);
        if (shift &&
            key == LogicalKeyboardKey.keyT &&
            layout.closed.isNotEmpty) {
          select(layout.closed.last);
        } else if (current != null && key == LogicalKeyboardKey.tab) {
          final index = layout.tabs.indexOf(current);
          select(layout.tabs[(index + (shift ? -1 : 1)) % layout.tabs.length]);
        } else if (!shift &&
            key == LogicalKeyboardKey.keyW &&
            current != null) {
          close(current);
        } else {
          return KeyEventResult.ignored;
        }
        return KeyEventResult.handled;
      },
      child: child);
}

class DocumentBar extends StatelessWidget {
  const DocumentBar({
    super.key,
    required this.layout,
    required this.label,
    required this.select,
    required this.close,
    required this.change,
    required this.busy,
    this.english = false,
    this.toggleTree,
    this.toggleInspector,
  });
  final DocumentLayout layout;
  final String Function(OpenDocument) label;
  final ValueChanged<OpenDocument> select, close;
  final ValueChanged<VoidCallback> change;
  final VoidCallback? toggleTree, toggleInspector;
  final bool busy, english;

  String _t(String zh, String en) => english ? en : zh;
  String get _pinLabel => layout.pinned == null
      ? _t('固定当前文档作对照', 'Pin current document for comparison')
      : _t('取消固定', 'Unpin');
  String get _restoreLabel =>
      _t('恢复关闭的文档 (Ctrl+Shift+T)', 'Restore closed document (Ctrl+Shift+T)');
  String get _closeLabel => _t('关闭文档 (Ctrl+W)', 'Close document (Ctrl+W)');

  void _pin(OpenDocument current) {
    if (!busy && current == layout.find(layout.active)) {
      change(() => layout.pinned = layout.pinned == null ? current.id : null);
    }
  }

  void _restore() {
    if (!busy && layout.closed.isNotEmpty) select(layout.closed.last);
  }

  /// Keep the same document actions available when a short window has
  /// no space for the tab row, or a narrow pane would clip the active tab.
  Widget allDocuments({bool tools = false, bool withClose = false}) {
    final current = layout.find(layout.active);
    return PopupMenuButton<VoidCallback>(
        tooltip: _t('全部文档 (Ctrl+Tab / Ctrl+Shift+Tab)',
            'All documents (Ctrl+Tab / Ctrl+Shift+Tab)'),
        enabled: !busy,
        icon:
            Icon(withClose ? Icons.tab_outlined : Icons.expand_more, size: 20),
        onSelected: (action) => action(),
        itemBuilder: (_) => [
              if (tools) ...[
                if (current != null)
                  PopupMenuItem(
                      value: () => _pin(current), child: Text(_pinLabel)),
                PopupMenuItem(
                    value: _restore,
                    enabled: layout.closed.isNotEmpty,
                    child: Text(_restoreLabel)),
                if (withClose && current != null)
                  PopupMenuItem(
                      value: () => close(current), child: Text(_closeLabel)),
                if (layout.tabs.isNotEmpty) const PopupMenuDivider(),
              ],
              for (final tab in layout.tabs)
                CheckedPopupMenuItem(
                    value: () => select(tab),
                    checked: tab == current,
                    child: Text(label(tab))),
            ]);
  }

  @override
  Widget build(BuildContext context) {
    final current = layout.find(layout.active);
    Widget button(String tip, IconData icon, VoidCallback? action) =>
        IconButton(
            tooltip: tip,
            icon: Icon(icon, size: 18),
            onPressed: busy ? null : action);
    void tree() => change(() => layout.hideTree = !layout.hideTree);
    void info() => change(() => layout.hideInfo = !layout.hideInfo);
    final showTree = toggleTree ?? tree;
    final showInfo = toggleInspector ?? info;
    final treeTip = _t('显示或收起样品树', 'Show or hide sample tree');
    final infoTip = _t(toggleInspector == null ? '显示或收起属性' : '显示或收起检查器',
        'Show or hide inspector');
    return LayoutBuilder(builder: (_, size) {
      final compact = size.maxWidth < 600;
      final small = size.maxWidth < 450;
      final menuOnly = size.maxWidth < 240;
      final move = _t(
        '${size.maxWidth < 900 ? "宽屏时" : ""}样品树移至${layout.treeRight ? "左" : "右"}侧',
        (layout.treeRight
                ? 'Move sample tree to the left'
                : 'Move sample tree to the right') +
            (size.maxWidth < 900 ? ' on wide screens' : ''),
      );
      return SizedBox(
          height: 46,
          child: Row(children: [
            if (!compact) ...[
              button(treeTip, Icons.account_tree_outlined, showTree),
              button(infoTip, Icons.tune, showInfo),
            ],
            PopupMenuButton<String>(
                tooltip: _t('侧栏布局', 'Sidebar layout'),
                enabled: !busy,
                icon: const Icon(Icons.view_sidebar_outlined, size: 18),
                onSelected: (action) {
                  switch (action) {
                    case 'tree':
                      showTree();
                    case 'info':
                      showInfo();
                    case 'swap':
                      change(layout.swapPanels);
                    case 'reset':
                      change(layout.resetPanels);
                  }
                },
                itemBuilder: (_) => [
                      if (compact) ...[
                        PopupMenuItem(
                            value: 'tree',
                            child: Text(toggleTree != null
                                ? treeTip
                                : layout.hideTree
                                    ? _t('显示样品树', 'Show sample tree')
                                    : _t('收起样品树', 'Hide sample tree'))),
                        PopupMenuItem(
                            value: 'info',
                            child: Text(toggleInspector != null
                                ? infoTip
                                : layout.hideInfo
                                    ? _t('显示属性', 'Show inspector')
                                    : _t('收起属性', 'Hide inspector'))),
                      ],
                      PopupMenuItem(value: 'swap', child: Text(move)),
                      PopupMenuItem(
                          value: 'reset',
                          child: Text(_t('恢复默认侧栏与分屏比例',
                              'Restore default sidebar and split ratio')))
                    ]),
            if (!small) ...[
              button(
                  _pinLabel,
                  layout.pinned == null
                      ? Icons.vertical_split
                      : Icons.close_fullscreen,
                  current == null ? null : () => _pin(current)),
              button(_restoreLabel, Icons.restore_page_outlined,
                  layout.closed.isEmpty ? null : _restore),
            ],
            if (layout.tabs.isNotEmpty || (small && layout.closed.isNotEmpty))
              allDocuments(tools: small, withClose: menuOnly),
            if (!menuOnly)
              Expanded(
                  child: LayoutBuilder(
                      builder: (_, box) =>
                          _TabStrip(bar: this, width: box.maxWidth))),
          ]));
    });
  }
}

class _TabStrip extends StatefulWidget {
  const _TabStrip({required this.bar, required this.width});
  final double width;
  final DocumentBar bar;
  @override
  State<_TabStrip> createState() => _TabStripState();
}

class _TabStripState extends State<_TabStrip> {
  final scroll = ScrollController();
  final guard = DragGuard();
  final focus = FocusNode();
  SliverReorderableListState? sliver;
  List<OpenDocument>? before;
  DocumentLayout? owner;
  bool cancelled = false;
  final undo = <List<OpenDocument>>[], redo = <List<OpenDocument>>[];

  KeyEventResult history(FocusNode node, KeyEvent event) {
    final keyboard = HardwareKeyboard.instance;
    if (!node.hasPrimaryFocus || event is! KeyDownEvent ||
        !keyboard.isControlPressed || keyboard.isAltPressed ||
        widget.bar.busy || guard.active) return KeyEventResult.ignored;
    final z = event.logicalKey == LogicalKeyboardKey.keyZ;
    if (!z && event.logicalKey != LogicalKeyboardKey.keyY) return KeyEventResult.ignored;
    final back = z && !keyboard.isShiftPressed;
    final src = back ? undo : redo, dst = back ? redo : undo;
    final tabs = widget.bar.layout.tabs;
    if (src.isEmpty || owner != widget.bar.layout ||
        tabs.length != src.last.length || !tabs.toSet().containsAll(src.last)) {
      return KeyEventResult.ignored;
    }
    dst.add([...tabs]);
    final order = src.removeLast();
    widget.bar.change(() => tabs.setAll(0, order));
    return KeyEventResult.handled;
  }
  (DocumentLayout, String?, int, int, double)? last;
  @override
  void dispose() {
    guard.end();
    focus.dispose();
    scroll.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final bar = widget.bar;
    final layout = bar.layout;
    final tabs = layout.tabs;
    final current = layout.find(layout.active);
    final index = current == null ? -1 : tabs.indexOf(current);
    // When only two documents are open, make room for both if their
    // labels remain readable. The viewport may change with the same tab
    // selected (DPI, pane resize or inspector docking).
    final width = widget.width;
    final extent = tabs.length == 2 && width >= 314
        ? (width / 2).clamp(157.0, 196.0).toDouble()
        : width.clamp(100.0, 196.0).toDouble();
    final identity = (layout, layout.active, index, tabs.length, width);
    if (last != identity && index >= 0) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (!mounted || !scroll.hasClients || last != identity) return;
        final p = scroll.position;
        if (!p.hasContentDimensions || !p.hasViewportDimension) return;
        final start = index * extent;
        final end = start + extent - p.viewportDimension;
        if (start < p.pixels || end > p.pixels) {
          scroll.jumpTo((start < p.pixels ? start : end)
              .clamp(0.0, p.maxScrollExtent)
              .toDouble());
        }
      });
    }
    last = identity;
    return Focus(focusNode: focus, onKeyEvent: history, child: ReorderableListView.builder(
        scrollController: scroll,
        scrollDirection: Axis.horizontal,
        itemExtent: extent,
        buildDefaultDragHandles: false,
        onReorderStart: (from) {
          if (owner != layout) {
            undo.clear();
            redo.clear();
          }
          owner = layout;
          before = [...tabs];
          cancelled = false;
          focus.requestFocus();
          guard.begin(context, () {
            cancelled = true;
            if (sliver?.mounted == true) sliver!.cancelReorder();
          });
        },
        onReorderEnd: (_) => guard.end(),
        onReorderItem: (from, to) {
          if (cancelled || widget.bar.busy || owner != widget.bar.layout ||
              !listEquals(before, tabs) ||
              from == to ||
              from >= tabs.length ||
              to >= tabs.length) return;
          undo.add([...tabs]);
          if (undo.length > 64) undo.removeAt(0);
          redo.clear();
          widget.bar.change(() => tabs.insert(to, tabs.removeAt(from)));
        },
        itemCount: tabs.length,
        itemBuilder: (ctx, i) {
          sliver = SliverReorderableList.maybeOf(ctx);
          final t = tabs[i];
          final selected = t == current;
          final colors = Theme.of(context).colorScheme;
          return Padding(
              key: ValueKey('document-${t.id}'),
              padding: const EdgeInsets.symmetric(horizontal: 2, vertical: 4),
              child: ReorderableDragStartListener(
                index: i,
                enabled: !bar.busy,
                child: Material(
                  color: selected
                      ? colors.secondaryContainer
                      : colors.surfaceContainerLow,
                  borderRadius: BorderRadius.circular(8),
                  child: Row(children: [
                    MouseRegion(
                            cursor: SystemMouseCursors.grab,
                            child: Tooltip(
                                message:
                                    bar._t('拖动排列标签', 'Drag to reorder tabs'),
                                child: const SizedBox(
                                    width: 24,
                                    height: 38,
                                    child: Icon(Icons.drag_indicator,
                                        size: 17)))),
                    if (t.id == layout.pinned)
                      const Icon(Icons.push_pin, size: 14),
                    Expanded(
                        child: Semantics(
                            selected: selected,
                            button: true,
                            child: Tooltip(
                                message: bar.label(t),
                                child: InkWell(
                                    onTap:
                                        bar.busy ? null : () => bar.select(t),
                                    child: Align(
                                        alignment: Alignment.centerLeft,
                                        child: Text(bar.label(t),
                                            maxLines: 1,
                                            overflow: TextOverflow.ellipsis,
                                            style: TextStyle(
                                                color: selected
                                                    ? colors
                                                        .onSecondaryContainer
                                                    : null,
                                                fontWeight: selected
                                                    ? FontWeight.bold
                                                    : null))))))),
                    IconButton(
                        icon: const Icon(Icons.close, size: 16),
                        constraints: const BoxConstraints.tightFor(
                            width: 32, height: 36),
                        padding: EdgeInsets.zero,
                        tooltip: selected
                            ? bar._closeLabel
                            : bar._t('关闭文档', 'Close document'),
                        onPressed: bar.busy ? null : () => bar.close(t)),
                  ]))));
        }));
  }
}

class ReferencePane extends StatefulWidget {
  const ReferencePane(
      {super.key,
      required this.api,
      required this.project,
      required this.doc,
      this.source,
      this.english = false,
      required this.title});
  final bool english;
  final Widget? source;
  final Api api;
  final String project, title;
  final OpenDocument doc;
  @override
  State<ReferencePane> createState() => _ReferencePaneState();
}

class _ReferencePaneState extends State<ReferencePane> {
  Future<dynamic>? _result;

  @override
  void didUpdateWidget(ReferencePane oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.api != widget.api ||
        oldWidget.project != widget.project ||
        oldWidget.doc.asset != widget.doc.asset ||
        oldWidget.doc.result != widget.doc.result) {
      _result = null;
    }
  }

  static const _figures = {
    'grid_plot', 'preprocessing', 'joint_fit', 'multiphase', 'gem_report',
    'colorimetry', 'absorption_bands', 'microscopy', 'gsas_profile',
    'line_width', 'cell_refinement', 'section', 'evidence', 'spectral_stats',
    'research', 'paper_table', 'projection', 'spectral_view',
    beamCorrectionOp, quantitationOp, plsOp, vendorComparisonOp,
  };

  Widget _saved(BuildContext context, Map record) {
    final doc = widget.doc;
    final data = record['data'] as Map<String, dynamic>;
    final operation = record['operation'];
    final plot = doc.view == 'plot';
    final trend = data[seriesTrendOp] is Map;
    final published = plot && (data['sheet_plot'] == true ||
        operation == 'extension' || _figures.any((field) => data[field] != null));
    final peaks = plot && !trend && !published &&
        (data['series'] as List? ?? const []).isNotEmpty;
    final english = widget.english;
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(data['summary'].toString()),
      // PeakReview and SeriesTrendView already show their own warnings.
      if (!peaks && !trend)
        for (final warning in data['warnings'] as List? ?? const [])
          Text('${english ? "Review" : "需复核"} · $warning',
              style: TextStyle(color: Theme.of(context).colorScheme.error)),
      if (published)
        ComparisonPreview(
            api: widget.api,
            project: widget.project,
            description: data['summary']?.toString(),
            spectra: data['spectral_view'] != null,
            result: doc.result!),
      if (data['site_differences'] case final List differences)
        SiteDifferences(rows: differences, english: english),
      if (trend)
        SeriesTrendView(data: data, english: english, tableOnly: !plot)
      else if (data[beamCorrectionOp] is Map)
        BeamSummary(data: data, english: english)
      else if (data[quantitationOp] is Map)
        QuantitationTable(data: data, english: english,
            unit: record['params']?['unit'] ?? data[quantitationOp]['unit'] ?? '')
      else if (data[plsOp] is Map && data['metrics'] is Map)
        PlsResults(data: data, english: english)
      else if (peaks)
        PeakReview(data: {
          ...data,
          if (data['rows']?.isNotEmpty == true &&
              !['x', 'center', 'pred', 'two_theta']
                  .any((k) => data['rows'][0][k] != null))
            'rows': []
        })
      else if (!published || data[vendorComparisonOp] != null)
        RecordTable(rows: data['rows'] ?? []),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final doc = widget.doc;
    return ListView(
      // Replace the scroll position, pending preview and per-frame selection
      // together when the pinned document changes, even without a parent key.
      key: ValueKey((widget.project, doc.asset, doc.result, doc.view)),
      children: [
        Text('${widget.english ? "Pinned reference" : "固定对照"} · ${widget.title}',
            style: Theme.of(context).textTheme.titleSmall),
        if (doc.view == 'source' || doc.result == null)
          widget.source ?? SourceView(api: widget.api, project: widget.project, asset: doc.asset)
        else
          FutureBuilder<dynamic>(
              future: _result ??= widget.api.getJson(Uri(
                  path: '/api/desktop/project/result',
                  queryParameters: {'id': widget.project, 'result': doc.result!}).toString()),
              builder: (context, s) {
                if (s.hasError) return Text(s.error.toString());
                if (!s.hasData) return const LinearProgressIndicator();
                final r = s.requireData;
                if (r['project'] != widget.project ||
                    r['id'] != doc.result ||
                    r['asset'] != doc.asset) {
                  return Text(widget.english ? 'Reference document mismatch' : '对照文档不匹配');
                }
                return _saved(context, r);
              })
      ],
    );
  }
}
