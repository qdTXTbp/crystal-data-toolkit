part of 'figure_panels.dart';

typedef _PlateState = ({String layout, int selected, Map ranges});
typedef _PlateMove = ({
  int index, Offset pointer, Rect box, double scale,
  bool left, bool right, bool top, bool bottom, bool corner,
});

extension _PanelMotion on _FigurePanelsState {
  _PlateState _capture() => (
    layout: jsonEncode(spec(includeIds: true)),
    selected: selected,
    ranges: {...ranges},
  );

  void _restore(_PlateState prior) {
    final value = jsonDecode(prior.layout) as Map;
    ids..clear()..addAll([for (final row in value['panels']) row['result'] as String]);
    boxes = [
      for (final row in value['panels'])
        Rect.fromLTWH(row['x'], row['y'], row['w'], row['h'])
    ];
    selected = prior.selected;
    width = value['width'];
    height = value['height'];
    dpi = value['dpi'];
    columns = value['columns'];
    font = value['font'];
    shared = value['shared'];
    mono = value['mono'];
    eps = value['eps'];
    tiff = value['tiff'];
    linked.clear();
    for (final e in (value['linked'] as Map).entries) {
      linked[e.key] = e.value == null ? null : List<double>.from(e.value);
    }
    ranges = {...prior.ranges};
  }

  void _saveDraft() {
    if (!workflow && !_initializing) {
      ToolDraftScope.read(context)?.onChanged(
        {'tool': 'panels', 'version': 1, 'layout': spec(includeIds: true)});
    }
  }

  void _commit(_PlateState prior) {
    if (prior.layout == jsonEncode(spec(includeIds:true))) return;
    _undo.add(prior);
    if (_undo.length > 60) _undo.removeAt(0);
    _redo.clear();
    proof = null;
    preview = null;
    _saveDraft();
  }

  void _rewind(bool back) {
    if (busy || _guard.active) return;
    final src = back ? _undo : _redo, dst = back ? _redo : _undo;
    if (src.isEmpty) return;
    dst.add(_capture());
    _paint(() {
      _restore(src.removeLast());
      preview = null;
      proof = null;
      message = '';
    });
    _saveDraft();
  }

  String? get _overlap {
    for (final (i, box) in boxes.indexed) {
      for (int j=0; j<i; j++) {
        final clash = box.intersect(boxes[j]);
        if (clash.width > 1e-7 && clash.height > 1e-7) {
          return tr('子图 ${letter(j)} 与 ${letter(i)} 重叠，请先调整位置。',
              'Panels ${letter(j)} and ${letter(i)} overlap. Move or resize them first.');
        }
      }
    }
    return null;
  }

  void _begin(VoidCallback onCancel) {
    _keyboard.requestFocus();
    final prior = _capture();
    _start = prior;
    _guard.begin(context, () => _paint(() {
      _restore(prior);
      _start = null;
      _move = null;
      onCancel();
    }));
  }

  void _startSlide() {
    if (busy || _guard.active) return;
    _sliderCancelled = false;
    _begin(() => _sliderCancelled = true);
  }

  void _slide(VoidCallback update) {
    if (busy || _sliderCancelled || _move != null) return;
    // A keyboard step can be delivered without onChangeStart.
    if (_start == null) {
      edit(update);
    } else {
      _paint(update);
    }
  }

  bool _finishSlide() {
    if (_sliderCancelled) {
      _sliderCancelled = false;
      return false;
    }
    if (_move != null || busy) return false;
    _finishMove();
    return true;
  }

  void _beginMove(int index, double scale, DragStartDetails d, {bool corner=false}) {
    if (busy || _guard.active || scale<=0) return;
    final r = boxes[index];
    final p = d.localPosition;
    final hit = math.min(6.0, r.shortestSide * scale / 4);
    _begin(() {});
    _move = (
      index:index, pointer:d.globalPosition, box:r, scale:scale,
      left:!corner && p.dx <= hit,
      right:corner || p.dx >= r.width * scale - hit,
      top:!corner && p.dy <= hit,
      bottom:corner || p.dy >= r.height * scale - hit,
      corner:corner,
    );
    _paint(() => selected = index);
  }

  void _cancelMove({bool corner=false}) {
    if (_move?.corner == corner) _guard.cancel();
  }

  void _finishMove() {
    final prior = _start;
    if (prior == null || !_guard.active) return;
    _guard.end();
    _start = null;
    _move = null;
    _paint(() {
      message = _overlap ?? '';
      _commit(prior);
    });
  }

  void _followMove(DragUpdateDetails d) {
    final m = _move;
    if (m == null || !_guard.active) return;
    final r = m.box, delta = (d.globalPosition - m.pointer) / m.scale;
    final others = [for (var i=0; i<boxes.length; i++) if(i!=m.index) boxes[i]];
    final xs = <double>[0, width, for (final v in others) ...[v.left,v.right]];
    final ys = <double>[0, bottom, for (final v in others) ...[v.top,v.bottom]];
    double snap(double x,List<double> guides,{double extent=0}) {
      if (HardwareKeyboard.instance.isAltPressed) return x;
      var best = 5 / m.scale, answer = x;
      for (final target in guides) {
        for (final value in [target, if (extent>0) target-extent]) {
          final gap = (value-x).abs();
          if (gap < best) {
            best = gap;
            answer = value;
          }
        }
      }
      return answer;
    }
    final Rect next;
    if (m.left || m.top || m.right || m.bottom) {
      next = Rect.fromLTRB(
        m.left ? snap(r.left+delta.dx,xs).clamp(0.0,math.max(0.0,r.right-60)) : r.left,
        m.top ? snap(r.top+delta.dy,ys).clamp(0.0,math.max(0.0,r.bottom-50)) : r.top,
        m.right ? snap(r.right+delta.dx,xs).clamp(math.min(width,r.left+60),width) : r.right,
        m.bottom ? snap(r.bottom+delta.dy,ys).clamp(math.min(bottom,r.top+50),bottom) : r.bottom,
      );
    } else {
      next = Rect.fromLTWH(
        snap(r.left+delta.dx,xs,extent:r.width).clamp(0.0,math.max(0.0,width-r.width)),
        snap(r.top+delta.dy,ys,extent:r.height).clamp(0.0,math.max(0.0,bottom-r.height)),
        r.width,r.height,
      );
    }
    if (next!=boxes[m.index]) _paint(() => boxes[m.index] = next);
  }

  Future<void> _precise(String name,double value,double min,double max,ValueChanged<double> applyValue) async {
    if (busy || _guard.active) return;
    final before = _capture();
    final form = GlobalKey<FormState>();
    var raw = value.toString();
    final point = name.contains('pt');
    final next = await showDialog<double>(
      context:context,
      builder:(ctx) {
        void accept() {
          if (form.currentState!.validate()) Navigator.pop(ctx,double.parse(raw));
        }
        return AlertDialog(
          title:Text('$name · ${point ? "pt" : "mm"}'),
          content: Form(key:form,child: TextFormField(
            key: const Key('panel-precise'),
            initialValue:raw, autofocus:true,
            keyboardType:const TextInputType.numberWithOptions(decimal:true),
            decoration:InputDecoration(helperText:'$min – $max'),
            onChanged:(v)=>raw=v.trim(),
            onFieldSubmitted:(_)=>accept(),
            validator:(v) {
              final n = double.tryParse(raw);
              if (n==null || !n.isFinite || n<min || n>max || (point && n!=n.round())) {
                return tr('请输入范围内的有效数值。','Enter a number in range.');
              }
              return null;
            },
          )),
          actions:[
            TextButton(onPressed:()=>Navigator.pop(ctx),child:Text(tr('取消','Cancel'))),
            FilledButton(onPressed:accept,child:Text(tr('确定','OK'))),
          ],
        );
      },
    );
    if (!mounted || next==null || selected!=before.selected || before.layout!=_capture().layout) return;
    edit(()=>applyValue(next));
  }
}
