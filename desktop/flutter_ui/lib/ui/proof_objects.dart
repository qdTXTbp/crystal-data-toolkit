import 'package:flutter/gestures.dart' show DragStartBehavior;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'drag_guard.dart';

typedef PlaceObject = void Function(String id, Offset? center);

/// The server measures text in the PNG renderer. All hit regions and edits use
/// fractions of the paper, and are transformed with the image when zoomed.
class ProofObjects extends StatefulWidget {
  const ProofObjects({super.key,required this.objects, required this.place,
    required this.english, required this.child});

  final Map objects;
  final PlaceObject place;
  final bool english;
  final Widget child;

  @override
  State<ProofObjects> createState() => _ProofObjectsState();
}

class _ProofObjectsState extends State<ProofObjects> {
  final _guard = DragGuard();
  String? _id;
  Offset? _proposal, _down;

  String tr(String zh,String en) => widget.english ? en : zh;

  @override
  void dispose() {
    _guard.end();
    super.dispose();
  }

  Rect? _box(Object? raw) {
    if (raw is! List || raw.length != 4 ||
        raw.any((v)=>v is! num || !v.isFinite || v < -.1 || v > 1.1)) return null;
    final p = raw.cast<num>().map((n)=>n.toDouble()).toList();
    final r = Rect.fromLTRB(p[0],p[1],p[2],p[3]);
    return r.isEmpty ? null : r;
  }

  String _title(String id, Map item) {
    if (id == 'legend') return tr('图例','Legend');
    final label = item['label'];
    return id.startsWith('peak:') ? tr('峰标注 $label','Peak label $label') : '$label';
  }

  Future<void> _precise(String id, String label,Rect r,Rect allowed) async {
    final form = GlobalKey<FormState>();
    final text = [r.center.dx,r.center.dy].map((x)=>(100*x).toStringAsFixed(5)).toList();
    final source = widget.objects;
    final result = await showDialog<(bool,Offset?)>(
      context:context,
      builder:(ctx) {
        void submit() {
          if (!form.currentState!.validate()) return;
          Navigator.pop(ctx,(false,Offset(double.parse(text[0])/100,double.parse(text[1])/100)));
        }
        return AlertDialog(
          title:Text(label),
          content:Form(key:form,child:Column(mainAxisSize:MainAxisSize.min,children:[
            Text(tr('对象中心距页面左上角的百分比','Center from top left of page, in percent')),
            for (final (i,a,b) in [(0,allowed.left,allowed.right),(1,allowed.top,allowed.bottom)])
              TextFormField(
                initialValue:text[i],
                key:ValueKey('proof-position-$i'),
                decoration:InputDecoration(
                  labelText: i==0 ? 'X (%)' : 'Y (%)',
                  helperText:'${(a*100).toStringAsFixed(3)} – ${(b*100).toStringAsFixed(3)}'),
                keyboardType:const TextInputType.numberWithOptions(decimal:true),
                onChanged:(v)=>text[i]=v.trim(),
                validator:(v) {
                  final x=double.tryParse(text[i]);
                  return x!=null && x.isFinite && x/100>=a-1e-7 && x/100<=b+1e-7
                    ? null : tr('请将整个标注置于可见范围。','Keep the entire label within bounds.');
                },
                onFieldSubmitted:(_)=>submit(),
              ),
          ])),
          actions:[
            TextButton(onPressed:()=>Navigator.pop(ctx,(true,null)),child:Text(tr('恢复自动','Automatic'))),
            TextButton(onPressed:()=>Navigator.pop(ctx),child:Text(tr('取消','Cancel'))),
            FilledButton(onPressed:submit,child:Text(tr('确定','OK'))),
          ],
        );
      },
    );
    if (!mounted || result==null || source!=widget.objects) return;
    widget.place(id,result.$2);
  }

  void _cancel() {
    _id = null;
    _proposal = _down = null;
  }

  Widget? _target(String id, Map item, Size s) {
    final r = _box(item['rect']), frame = _box(item['bounds']);
    if (r==null || frame==null) return null;
    final bounds = Rect.fromLTRB(
      frame.left + r.width/2 + .003, frame.top + r.height/2 + .003,
      frame.right - r.width/2 - .003, frame.bottom - r.height/2 - .003);
    if (bounds.isEmpty) return null;
    final label = _title(id,item);
    final pixels = Rect.fromLTRB(r.left*s.width,r.top*s.height,r.right*s.width,r.bottom*s.height);
    return Positioned.fromRect(
      key:ValueKey(('proof-object',id)),
      rect: pixels.inflate(2),
      child: Tooltip(
        message: '$label · ${tr("拖动调整位置，双击精确定位", "Drag to move, double-click for exact position")}',
        child: MouseRegion(
          cursor:SystemMouseCursors.move,
          child:GestureDetector(
            key:ValueKey('proof-move-$id'),
            behavior: HitTestBehavior.opaque,
            dragStartBehavior: DragStartBehavior.down,
            onDoubleTap:()=>_precise(id,label,r,bounds),
            onSecondaryTap:()=>_precise(id,label,r,bounds),
            onPanStart:(d) {
              _guard.begin(context,()=>setState(_cancel));
              _id=id;
              _down=d.localPosition;
            },
            onPanUpdate:(d) {
              if (_id!=id || !_guard.active) return;
              final delta=d.localPosition-_down!;
              double align(double p,double limit,double a,double b) {
                if (!HardwareKeyboard.instance.isAltPressed) {
                  for(final line in [a,b,.5]) {
                    if ((p-line).abs()*limit<4) return line.clamp(a,b);
                  }
                }
                return p.clamp(a,b);
              }
              setState(()=>_proposal=Offset(
                align(r.center.dx+delta.dx/s.width,s.width,bounds.left,bounds.right),
                align(r.center.dy+delta.dy/s.height,s.height,bounds.top,bounds.bottom),
              ));
            },
            onPanCancel: () { if (_id==id) _guard.cancel(); },
            onPanEnd: (_) {
              if (_id!=id || !_guard.active) return;
              final point=_proposal;
              _guard.end();
              setState(_cancel);
              if (point!=null && point!=r.center) widget.place(id,point);
            },
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) => LayoutBuilder(builder: (context, box) {
    final s=box.biggest;
    final target = _id==null ? null : _box(widget.objects[_id]?['rect']);
    final p = _proposal;
    return Stack(fit:StackFit.expand,children:[
      widget.child,
      for (final item in widget.objects.entries)
        if(item.key is String && item.value is Map)
          if(_target(item.key, item.value, s) case final w?) w,
      if (target!=null && p!=null)
        Positioned.fromRect(
          rect:Rect.fromCenter(center:Offset(p.dx*s.width,p.dy*s.height),
            width:target.width*s.width,height:target.height*s.height),
          child:IgnorePointer(child:DecoratedBox(
            decoration: BoxDecoration(
              color:Theme.of(context).colorScheme.primaryContainer.withValues(alpha:.9),
              border:Border.all(color:Theme.of(context).colorScheme.primary)),
            child:FittedBox(fit:BoxFit.scaleDown,child:Text(
              _id=='legend' ? tr('图例','Legend') : '${widget.objects[_id]['label']}')),
          )),
        ),
    ]);
  });
}
