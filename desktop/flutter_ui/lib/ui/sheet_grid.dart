import 'dart:async';
import 'dart:math' as math;
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'sheet_range.dart';
import 'drag_guard.dart';

/// A single horizontal scroll position for the header and virtual rows.
/// Only build the cells in the visible columns, plus a small scrolling margin.
class SheetGrid extends StatefulWidget {
  const SheetGrid(
      {super.key,
      required this.rows,
      required this.columns,
      required this.shown,
      required this.selection,
      this.sourceIndex,
      this.widths=const {},
      this.pinned=0,
      this.freezeFirst=false,
      this.headerMenu,
      this.resize,
      this.highlightedRows=const {},
      required this.select,
      required this.edit,
      required this.vertical,
      required this.horizontal,
      required this.focus});
  final int rows;
  final List<Map<String, dynamic>> columns;
  final String Function(int, int) shown;
  final SheetRange selection;
  final int Function(int)? sourceIndex;
  final Map<int,double> widths;
  final int pinned;
  final bool freezeFirst;
  final void Function(int, Offset)? headerMenu;
  final void Function(int,double)? resize;
  final Set<int> highlightedRows;
  final ValueChanged<SheetRange> select;
  final void Function(int, int) edit;
  final ScrollController vertical, horizontal;
  final FocusNode focus;

  static const double cellWidth = 130,
      rowHeight = 32,
      gutter = 70,
      heading = 36,
      bar = 14;
  @override
  State<SheetGrid> createState() => _SheetGridState();
}

class _SheetGridState extends State<SheetGrid> {
  int? pointer;
  Offset? down;
  Offset? latest;
  (int, int)? start;
  Timer? timer;
  Timer? _tapWindow;
  (int, int)? _lastCell;
  Offset? _lastPoint;
  final guard=DragGuard();
  SheetRange? _before;
  int? resizing;
  double? preview;
  double _origin=0;
  int _frozen=0;
  late List<double> _left;
  double _width(int j)=>j==resizing && preview!=null ? preview! :
      widget.widths[j]??SheetGrid.cellWidth;
  int _column(double p) {
    int low=0, high=widget.columns.length-1;
    while(low<high) {
      final mid=(low+high)~/2;
      if(_left[mid+1]<=p) {
        low=mid+1;
      } else {
        high=mid;
      }
    }
    return low;
  }
  bool get _freezeRow=>widget.freezeFirst && widget.rows>1 && size.height>=head+2*h+SheetGrid.bar;

  // A double-tap recognizer holds back the first tap. Selecting a column
  // must complete before a subsequent toolbar click (including Check).
  void _select(int i, int j) {
    widget.focus.requestFocus();
    final (a, b, _, _) = widget.selection;
    widget.select(HardwareKeyboard.instance.isShiftPressed
        ? (a, b, i, j)
        : (i, j, i, j));
  }

  void _tap(int i, int j, TapUpDetails tap) {
    final point = tap.globalPosition;
    final edit = _tapWindow?.isActive == true &&
        _lastCell == (i, j) &&
        !HardwareKeyboard.instance.isShiftPressed &&
        (_lastPoint! - point).distance <= kTouchSlop;
    _tapWindow?.cancel();
    _select(i, j);
    if (edit) {
      widget.edit(i, j);
    } else if (!HardwareKeyboard.instance.isShiftPressed) {
      _lastCell = (i, j);
      _lastPoint = point;
      _tapWindow = Timer(kDoubleTapTimeout, () => _lastCell = null);
    }
  }

  Size size = Size.zero;
  static const w = SheetGrid.cellWidth,
      h = SheetGrid.rowHeight,
      g = SheetGrid.gutter,
      head = SheetGrid.heading;
  double get x => widget.horizontal.hasClients ? widget.horizontal.offset : 0;
  double get y => widget.vertical.hasClients ? widget.vertical.offset : 0;

  (int, int) hit(Offset p) {
    final dx = p.dx.clamp(g, math.max(g, size.width - 1));
    final dy =
        p.dy.clamp(head, math.max(head, size.height - SheetGrid.bar - 1));
    return (
      _freezeRow && dy<head+h ? 0 : ((y + dy - head) / h).floor().clamp(0, widget.rows - 1),
      _column(dx-g<_left[_frozen] ? dx-g : x+dx-g)
    );
  }

  void begin(PointerDownEvent e) {
    widget.focus.requestFocus();
    final p = e.localPosition;
    if (e.kind != PointerDeviceKind.mouse ||
        e.buttons != kPrimaryMouseButton ||
        p.dx < g ||
        p.dx >= size.width - 12 ||
        p.dy < head ||
        p.dy >= size.height - SheetGrid.bar ||
        x + p.dx - g >= _left.last ||
        y + p.dy - head >= h * widget.rows) return;
    pointer = e.pointer;
    down = p;
    _before=widget.selection;
    start = HardwareKeyboard.instance.isShiftPressed
        ? (widget.selection.$1, widget.selection.$2)
        : hit(p);
  }

  void extend() {
    if (latest == null || start == null) return;
    final end = hit(latest!);
    final next = (start!.$1, start!.$2, end.$1, end.$2);
    if (next != widget.selection) widget.select(next);
  }

  void move(PointerMoveEvent e) {
    if (pointer != e.pointer || down == null) return;
    if (latest == null && (e.localPosition - down!).distance < kTouchSlop)
      return;
    if(!guard.active){
      guard.begin(context,(){
        final previous=_before;
        finish();
        if(mounted && previous!=null)widget.select(previous);
      });
    }
    _tapWindow?.cancel();
    latest = e.localPosition;
    extend();
    timer ??= Timer.periodic(const Duration(milliseconds: 60), (_) {
      if (!mounted || latest == null) return;
      final p = latest!;
      void step(ScrollController controller, double delta) {
        if (delta == 0 || !controller.hasClients) return;
        final pos = controller.position;
        final next = (pos.pixels + delta).clamp(0.0, pos.maxScrollExtent);
        if (next != pos.pixels) controller.jumpTo(next);
      }

      step(
          widget.vertical,
          p.dy < head
              ? -h
              : p.dy >= size.height - SheetGrid.bar
                  ? h
                  : 0);
      step(
          widget.horizontal,
          p.dx < g
              ? -w / 3
              : p.dx >= size.width
                  ? w / 3
                  : 0);
      extend();
    });
  }

  void finish([PointerEvent? event]) {
    if (event != null && event.pointer != pointer) return;
    guard.end();
    _before=null;
    timer?.cancel();
    timer = null;
    pointer = null;
    latest = down = null;
    start = null;
  }

  @override
  void dispose() {
    finish();
    _tapWindow?.cancel();
    super.dispose();
  }

  void _endWidth({bool save=false}) {
    guard.end();
    if(!mounted || resizing==null)return;
    final column=resizing!, width=preview;
    setState((){
      resizing=null;
      preview=null;
    });
    if(save && width!=null)widget.resize?.call(column,width);
  }

  Widget heading(int j) {
    final name='C${j+1} · ${widget.columns[j]["role"]}${widget.columns[j]["uncertainty"]==null?"":" ±"} ${widget.columns[j]["unit"]??""}';
    return SizedBox(width:_width(j),child:Stack(fit:StackFit.expand,children:[
      GestureDetector(
        onSecondaryTapUp:(tap)=>widget.headerMenu?.call(j,tap.globalPosition),
        onLongPressStart:(tap)=>widget.headerMenu?.call(j,tap.globalPosition),
        child:TextButton(key:ValueKey('sheet-heading-$j'),
          onPressed:()=>widget.select((0,j,widget.rows-1,j)),
          child:Text(name,maxLines:1,overflow:TextOverflow.ellipsis))),
      if(widget.resize!=null)Positioned(right:0,width:8,top:0,bottom:0,
        child:MouseRegion(cursor:SystemMouseCursors.resizeColumn,
          child:GestureDetector(key:ValueKey('sheet-width-$j'),
            behavior:HitTestBehavior.opaque,
            dragStartBehavior:DragStartBehavior.down,
            onDoubleTap:()=>widget.resize?.call(j,SheetGrid.cellWidth),
            onHorizontalDragStart:(e){
              guard.begin(context,_endWidth);
              _origin=e.globalPosition.dx-_width(j);
              resizing=j;
            },
            onHorizontalDragUpdate:(e){
              if(guard.active && resizing==j) {
                setState(()=>preview=(e.globalPosition.dx-_origin).clamp(60.0,640.0));
              }
            },
            onHorizontalDragCancel:guard.cancel,
            onHorizontalDragEnd:(_)=>_endWidth(save:true)))),
    ]));
  }

  Widget cell(int i, int j, ColorScheme colors) {
    final (a, b, c, d) = widget.selection;
    final selected = widget.highlightedRows.isNotEmpty ? widget.highlightedRows.contains(i) : i >= math.min(a, c) &&
        i <= math.max(a, c) &&
        j >= math.min(b, d) &&
        j <= math.max(b, d);
    final active = i == c && j == d;
    final value = widget.shown(i, j);
    final label = Text(value, maxLines: 1, overflow: TextOverflow.ellipsis);
    return Semantics(
      onTap: () => _select(i, j),
      onLongPress: () => widget.edit(i, j),
      child: GestureDetector(
        key: ValueKey('cell-$i-$j'),
        excludeFromSemantics: true,
        onTapUp: (tap) => _tap(i, j, tap),
        child: Container(
            width: _width(j),
            alignment: double.tryParse(value)?.isFinite==true ? Alignment.centerRight:Alignment.centerLeft,
            padding: const EdgeInsets.symmetric(horizontal: 6),
            decoration: BoxDecoration(
                color: selected ? colors.primaryContainer : null,
                border: Border.all(
                    color: active ? colors.primary : colors.outlineVariant,
                    width: active ? 1.6 : .5)),
            child: widget.columns[j]['uncertainty'] != null
                ? Tooltip(message: value, child: label)
                : label)));
  }

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    final n = widget.columns.length;
    return LayoutBuilder(builder: (context, box) {
      size = box.biggest;
      _left=[0.0];
      for(int i=0;i<n;i++)_left.add(_left.last+_width(i));
      _frozen=widget.pinned.clamp(0,n);
      if(_left[_frozen]>size.width-g-65)_frozen=0;
      if (size.width <= g || size.height <= head + SheetGrid.bar)
        return const SizedBox.shrink();
      return Listener(
          onPointerDown: begin,
          onPointerMove: move,
          onPointerUp: (e){if(e.pointer==pointer)finish(e);},
          onPointerCancel: (e){if(e.pointer==pointer){guard.cancel();finish(e);}},
          child: ScrollConfiguration(
              behavior:
                  ScrollConfiguration.of(context).copyWith(scrollbars: false),
              child: Scrollbar(
                  controller: widget.vertical,
                  notificationPredicate: (n) => n.metrics.axis == Axis.vertical,
                  child: Scrollbar(
                      controller: widget.horizontal,
                      thumbVisibility: true,
                      notificationPredicate: (n) =>
                          n.metrics.axis == Axis.horizontal,
                      child: SingleChildScrollView(
                          scrollDirection: Axis.horizontal,
                          controller: widget.horizontal,
                          child: SizedBox(
                              width: math.max(box.maxWidth, g + _left.last),
                              height: box.maxHeight,
                              child: ListenableBuilder(
                                  listenable: widget.horizontal,
                                  builder: (context, _) {
                                    final offset=x.clamp(0.0,math.max(0.0,g+_left.last-box.maxWidth)).toDouble();
                                    final first=math.max(_frozen,_column(offset)-1);
                                    final last=math.min(n,_column(offset+box.maxWidth-g)+2);
                                    Widget strip(int i) => Stack(children: [
                                          for(int j=first;j<last;j++)
                                            Positioned(left:g+_left[j],top:0,bottom:0,width:_width(j),
                                              child:i<0?heading(j):cell(i,j,colors)),
                                          for(int j=0;j<_frozen;j++)
                                            Positioned(left:offset+g+_left[j],top:0,bottom:0,width:_width(j),
                                              child:ColoredBox(color:colors.surface,child:i<0?heading(j):cell(i,j,colors))),
                                          Positioned(
                                              left: offset,
                                              top: 0,
                                              bottom: 0,
                                              width: g,
                                              child: ColoredBox(
                                                  color: colors.surface,
                                                  child: i < 0
                                                      ? IconButton(
                                                          tooltip: '全选',
                                                          onPressed: () =>
                                                              widget.select((
                                                                0,
                                                                0,
                                                                widget.rows - 1,
                                                                n - 1
                                                              )),
                                                          icon: const Icon(
                                                              Icons.select_all))
                                                      : TextButton(
                                                          style: TextButton.styleFrom(
                                                              padding: EdgeInsets
                                                                  .zero),
                                                          onPressed: () =>
                                                              widget.select(
                                                                  (i, 0, i, n - 1)),
                                                          child:
                                                              Text('${(widget.sourceIndex?.call(i)??i)+1}', maxLines: 1))))
                                        ]);
                                    return Column(children: [
                                      SizedBox(
                                          height: head,
                                          width: double.infinity,
                                          child: strip(-1)),
                                      if(_freezeRow)
                                        SizedBox(height:h,width:double.infinity,child:strip(0)),
                                      Expanded(
                                          child: ListView.builder(
                                              controller: widget.vertical,
                                              itemExtent: h,
                                              itemCount: widget.rows-(_freezeRow?1:0),
                                              itemBuilder: (_, i) => strip(i+(_freezeRow?1:0)))),
                                      const SizedBox(height: SheetGrid.bar),
                                    ]);
                                  })))))));
    });
  }
}
