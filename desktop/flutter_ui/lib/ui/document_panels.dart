import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'documents.dart';

/// The panel keys follow their contents, keeping the active tab, scroll
/// controllers and text input alive while the two sidebars trade places.
class DocumentPanels extends StatefulWidget {
  const DocumentPanels(
      {super.key,
      required this.layout,
      required this.editor,
      this.tree,
      this.info,
      required this.busy,
      required this.change,
      required this.save});
  final DocumentLayout layout;
  final Widget editor;
  final Widget? tree, info;
  final bool busy;
  final ValueChanged<VoidCallback> change;
  final VoidCallback save;
  @override
  State<DocumentPanels> createState() => _DocumentPanelsState();
}

class _DocumentPanelsState extends State<DocumentPanels> {
  bool? source;
  bool canDrop = false;
  DocumentLayout get layout => widget.layout;

  @override
  void didUpdateWidget(DocumentPanels old) {
    super.didUpdateWidget(old);
    if (old.layout != widget.layout ||
        widget.busy ||
        source == true && widget.tree == null ||
        source == false && widget.info == null) {
      source = null;
      canDrop = false;
    }
  }

  bool right(bool tree) => tree == layout.treeRight;

  void hover(bool tree, Offset position) {
    if (widget.busy) return;
    final box = context.findRenderObject() as RenderBox;
    final p = box.globalToLocal(position);
    final valid = (Offset.zero & box.size).contains(p) &&
        (right(tree) ? p.dx < box.size.width * .4 : p.dx > box.size.width * .6);
    if (source != tree || canDrop != valid) {
      setState(() {
        source = tree;
        canDrop = valid;
      });
    }
  }

  void finish({bool cancel = false}) {
    final accepted = !cancel && !widget.busy && source != null && canDrop;
    if (source != null) {
      setState(() {
        source = null;
        canDrop = false;
      });
    }
    if (accepted) widget.change(layout.swapPanels);
  }

  Widget panel(bool tree) {
    final color = Theme.of(context).colorScheme;
    final name = tree ? '样品树' : '属性';
    final slug = tree ? 'tree' : 'info';
    final onRight = right(tree);
    Widget title = Material(
        color:
            source == tree ? color.primaryContainer : color.surfaceContainerLow,
        borderRadius: BorderRadius.circular(8),
        child: Row(children: [
          Expanded(
              child: Tooltip(
                  message: '拖动标题到另一侧换位',
                  child: MouseRegion(
                      cursor: widget.busy
                          ? SystemMouseCursors.basic
                          : SystemMouseCursors.grab,
                      child: Listener(
                          onPointerCancel: (_) => finish(cancel: true),
                          child: GestureDetector(
                              key: ValueKey('panel-handle-$slug'),
                              behavior: HitTestBehavior.opaque,
                              dragStartBehavior: DragStartBehavior.down,
                              onHorizontalDragUpdate: widget.busy
                                  ? null
                                  : (d) => hover(tree, d.globalPosition),
                              onHorizontalDragEnd:
                                  widget.busy ? null : (_) => finish(),
                              onHorizontalDragCancel: () =>
                                  finish(cancel: true),
                              child: SizedBox(
                                  height: 38,
                                  child: Row(children: [
                                    const SizedBox(width: 6),
                                    Icon(Icons.drag_indicator,
                                        size: 18, color: color.primary),
                                    const SizedBox(width: 6),
                                    Expanded(
                                        child: Text(name,
                                            style: Theme.of(context)
                                                .textTheme
                                                .titleSmall,
                                            overflow: TextOverflow.ellipsis))
                                  ]))))))),
          IconButton(
              key: ValueKey('panel-swap-$slug'),
              tooltip: '${name}移至${onRight ? "左" : "右"}侧',
              icon: Icon(
                  onRight
                      ? Icons.keyboard_double_arrow_left
                      : Icons.keyboard_double_arrow_right,
                  size: 18),
              onPressed:
                  widget.busy ? null : () => widget.change(layout.swapPanels))
        ]));
    return SizedBox(
        key: ValueKey('panel-$slug'),
        width: tree ? layout.left : layout.right,
        child:
            Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          title,
          Expanded(
              child: SingleChildScrollView(
                  primary: false, child: tree ? widget.tree : widget.info))
        ]));
  }

  Widget grip(bool tree) => PanelGrip(
      key: ValueKey(tree ? 'panel-width-tree' : 'panel-width-info'),
      move: (dx) {
        if (widget.busy) return;
        final delta = right(tree) ? -dx : dx;
        setState(() {
          if (tree) {
            layout.left = (layout.left + delta).clamp(210, 380).toDouble();
          } else {
            layout.right = (layout.right + delta).clamp(180, 360).toDouble();
          }
        });
      },
      save: () {
        if (!widget.busy) widget.save();
      });

  @override
  Widget build(BuildContext context) {
    final left = layout.treeRight ? widget.info : widget.tree;
    final right = layout.treeRight ? widget.tree : widget.info;
    final colors = Theme.of(context).colorScheme;
    final from = source;
    return Stack(fit: StackFit.expand, children: [
      Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        if (left != null) ...[
          panel(!layout.treeRight),
          grip(!layout.treeRight)
        ],
        Expanded(key: const ValueKey('document-editor'), child: widget.editor),
        if (right != null) ...[grip(layout.treeRight), panel(layout.treeRight)]
      ]),
      if (from != null)
        IgnorePointer(
            child: Align(
                alignment: this.right(from)
                    ? Alignment.centerLeft
                    : Alignment.centerRight,
                child: FractionallySizedBox(
                    widthFactor: .4,
                    heightFactor: 1,
                    child: DecoratedBox(
                        key: const Key('panel-drop-zone'),
                        decoration: BoxDecoration(
                            borderRadius: BorderRadius.circular(10),
                            border: Border.all(
                                color: colors.primary, width: canDrop ? 3 : 1),
                            color: colors.primary.withAlpha(canDrop ? 48 : 22)),
                        child: Center(
                            child: Material(
                                color: colors.primaryContainer,
                                borderRadius: BorderRadius.circular(8),
                                child: Padding(
                                    padding: const EdgeInsets.all(12),
                                    child: Text(canDrop ? '松开换位' : '拖到此侧',
                                        style: TextStyle(
                                            color: colors
                                                .onPrimaryContainer)))))))))
    ]);
  }
}
