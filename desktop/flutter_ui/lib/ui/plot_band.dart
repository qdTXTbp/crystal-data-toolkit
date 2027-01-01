import 'dart:math' as math;
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'drag_guard.dart';

typedef PlotInterval = (double,double);

/// A transient band across all lanes of an existing plot. Only the parent
/// decides whether it is a viewport selection or a scientific exclusion.
class PlotBand extends StatefulWidget {
  const PlotBand({super.key,required this.bounds,required this.domain,
      required this.child,required this.onCommit,this.ranges=const [],
      this.onReset,this.identity});
  final Rect bounds;
  final PlotInterval domain;
  final Object? identity;
  final List<PlotInterval> ranges;
  final Widget child;
  final ValueChanged<PlotInterval> onCommit;
  final VoidCallback? onReset;

  @override
  State<PlotBand> createState()=>_PlotBandState();
}

class _PlotBandState extends State<PlotBand> {
  final guard=DragGuard();
  double? start, last;
  Offset? tap;
  Duration? tapAt;
  int? pointer;

  void _clear() {
    guard.end();
    start=last=null;
  }

  @override
  void didUpdateWidget(PlotBand oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.domain!=oldWidget.domain || widget.identity!=oldWidget.identity ||
        widget.bounds!=oldWidget.bounds) {
      _clear();
      pointer=null;
      tap=null;
    }
  }

  @override
  void dispose() {
    guard.end();
    super.dispose();
  }

  double angle(double x) => widget.domain.$1+(widget.domain.$2-widget.domain.$1)*
      ((x-widget.bounds.left)/widget.bounds.width).clamp(0.0,1.0);
  double pixel(double value) => widget.bounds.left+widget.bounds.width*
      ((value-widget.domain.$1)/(widget.domain.$2-widget.domain.$1)).clamp(0.0,1.0);

  Widget band(double a, double b, bool live) {
    final color=live ? Theme.of(context).colorScheme.primary : Theme.of(context).colorScheme.error;
    return Positioned(left:math.min(a,b),top:widget.bounds.top,
      width:math.max(1,(a-b).abs()),height:widget.bounds.height,
      child:IgnorePointer(child:DecoratedBox(decoration:BoxDecoration(
        color:color.withValues(alpha:.12),
        border:Border.symmetric(vertical:BorderSide(color:color.withValues(alpha:.72)))))));
  }

  @override
  Widget build(BuildContext context) => Listener(
    onPointerDown:(e){
      if (e.buttons!=kPrimaryButton || !widget.bounds.contains(e.localPosition)) {
        tap=null;
        return;
      }
      pointer=e.pointer;
    },
    onPointerCancel:(_){tap=null;pointer=null;guard.cancel();},
    onPointerUp:(e){
      if (e.pointer!=pointer || !widget.bounds.contains(e.localPosition)) return;
      pointer=null;
      if (guard.active) return;
      if (tap!=null && tapAt!=null && e.timeStamp-tapAt! < kDoubleTapTimeout &&
          (tap!-e.localPosition).distance<7) {
        tap=null;
        widget.onReset?.call();
      } else {
        tap=e.localPosition;
        tapAt=e.timeStamp;
      }
    },
    child:GestureDetector(
      behavior:HitTestBehavior.opaque,
      dragStartBehavior:DragStartBehavior.down,
      onHorizontalDragStart:(e){
        if(!widget.bounds.contains(e.localPosition))return;
        pointer=null;
        tap=null;
        guard.begin(context,(){if(mounted)setState(_clear);});
        setState(()=>start=last=e.localPosition.dx);
      },
      onHorizontalDragUpdate:(e){
        if (!guard.active) return;
        setState(()=>last=e.localPosition.dx.clamp(widget.bounds.left, widget.bounds.right));
      },
      onHorizontalDragCancel:guard.cancel,
      onHorizontalDragEnd:(_){
        if(!guard.active)return;
        final a=start!,b=last!;
        setState(_clear);
        if((a-b).abs()>=4)widget.onCommit((angle(math.min(a,b)),angle(math.max(a,b))));
      },
      child:Stack(children:[
        widget.child,
        for(final r in widget.ranges)
          if (r.$1<=widget.domain.$2 && r.$2>=widget.domain.$1)
            band(pixel(r.$1),pixel(r.$2),false),
        if(start!=null && last!=null) band(start!, last!, true),
      ]),
    ),
  );
}
