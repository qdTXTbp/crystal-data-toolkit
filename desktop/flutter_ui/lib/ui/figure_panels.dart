import 'dart:convert';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter/gestures.dart' show DragStartBehavior;
import 'drag_guard.dart';
import '../api.dart';
import 'preset_buttons.dart';
import 'tool_drafts.dart';
import 'publication_rules.dart';
import 'print_proof.dart';
import 'studio_controls.dart';

part 'panel_motion.dart';

class FigurePanels extends StatefulWidget {
  const FigurePanels(
      {super.key,
      required this.api,
      required this.project,
      required this.initial,
      required this.records,
      required this.assets,
      required this.methods,
      this.studio=false,this.english=false,this.workflowLayout});
  final bool studio,english;
  final Api api;
  final String project, initial;
  final List records, assets;
  final Map<String, String> methods;
  // Workflow sources are template-relative item numbers and analysis nodes.
  // No result identifier should ever enter a reusable template.
  final Map? workflowLayout;

  @override
  State<FigurePanels> createState() => _FigurePanelsState();
}

class _FigurePanelsState extends State<FigurePanels> {
  final _guard = DragGuard();
  final _undo = <_PlateState>[], _redo = <_PlateState>[];
  final _keyboard = FocusNode();
  _PlateState? _start;
  _PlateMove? _move;
  bool _sliderCancelled = false;

  @override
  void dispose() {
    _guard.end();
    _keyboard.dispose();
    super.dispose();
  }

  void _paint(VoidCallback change) => setState(change);
  bool _initializing = true;
  bool get workflow => widget.workflowLayout != null;
  late final ids = <String>[widget.initial];
  late final records = publicationRecords(widget.records, panels: true);
  late final independentIds = <String>{
    for (final r in records)
      if (independentPlots.contains(r['operation'])) r['id'] as String,
  };
  bool get independent => ids.any(independentIds.contains);
  late final labels = <String, String>{
    for (final r in records) r['id']: describe(r),
  };
  List<Rect> boxes = [];
  int selected = 0, columns = 2, dpi = 300, font = 8;
  double width = 180, height = 150;
  bool shared = false, mono = false, tiff = false, eps = false, busy = false;
  String message = '';
  Uint8List? preview;
  PrintProof? proof;
  final page=GlobalKey<ProofFrameState>();
  Map<String,dynamic> get proofSpec=>{'kind':'panels','project':widget.project,'options':spec(includeIds:true)};
  final linked = <String, List<double>?>{};
  Map ranges = {};

  String _axisTitle(String name) => name == 'x' ? 'X' : '左 Y';

  Future<void> _typeLimits(String name) async {
    final info = ranges[name];
    final full = info?['full'] as List?;
    final view = linked[name] ?? full;
    var start = view?.first.toString() ?? '';
    var end = view?.last.toString() ?? '';
    String? issue;
    final result = await showDialog<List<double>>(
      context: context,
      builder: (ctx) => StatefulBuilder(builder: (ctx, refresh) {
        void confirm() {
          double? read(String c) =>
              double.tryParse(c.trim().replaceAll('−', '-'));
          final a = read(start), b = read(end);
          if (a == null ||
              b == null ||
              !a.isFinite ||
              !b.isFinite ||
              a < -1e300 ||
              b > 1e300 ||
              a >= b) {
            refresh(() => issue = '请输入两个从小到大的有限数值。');
          } else if (info?['log'] == true && a <= 0) {
            refresh(() => issue = '对数轴的下限必须大于零。');
          } else if (full != null && (a < full.first || b > full.last)) {
            refresh(() => issue = '范围超出全部子图的总范围。');
          } else {
            Navigator.pop(ctx, [a, b]);
          }
        }

        return AlertDialog(
          title: Text('共享 ${_axisTitle(name)} 轴范围'),
          content: SizedBox(
              width: 360,
              child: SingleChildScrollView(
                child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(full == null
                          ? '按原始单位填写，在预览汇总时检查范围。'
                          : '总范围 ${full.first} 至 ${full.last} ${info['unit'] ?? ''}'),
                      const SizedBox(height: 12),
                      for (final pair in [(start, '下限'), (end, '上限')])
                        Padding(
                            padding: const EdgeInsets.only(bottom: 8),
                            child: TextFormField(
                              key: ValueKey('limit-${pair.$2}'),
                              initialValue: pair.$1,
                              onChanged: (v) {
                                if (pair.$2 == '下限') {
                                  start = v;
                                } else {
                                  end = v;
                                }
                              },
                              autofocus: pair.$2 == '下限',
                              decoration: InputDecoration(labelText: pair.$2),
                              keyboardType:
                                  const TextInputType.numberWithOptions(
                                      signed: true, decimal: true),
                              onFieldSubmitted:
                                  pair.$2 == '上限' ? (_) => confirm() : null,
                            )),
                      if (issue != null)
                        Text(issue!,
                            style: TextStyle(
                                color: Theme.of(ctx).colorScheme.error)),
                    ]),
              )),
          actions: [
            TextButton(
                onPressed: () => Navigator.pop(ctx), child: const Text('取消')),
            FilledButton(
                onPressed: confirm, child: Text(workflow ? '应用范围' : '更新预览')),
          ],
        );
      }),
    );
    if (!mounted || result == null || busy) return;
    edit(() => linked[name] = result);
    if (!workflow) await submit(false);
  }

  Widget rangeControl(String name) {
    final spec = ranges[name];
    if (spec == null) {
      return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        TextButton(
            key: ValueKey('type-$name'),
            onPressed: () => _typeLimits(name),
            child: Text('设置共享 ${_axisTitle(name)} 范围')),
        if (linked[name] case final List<double> view)
          TextButton(
              onPressed: () => edit(() => linked[name] = null),
              child: Text('${view.first} 至 ${view.last} · 恢复总范围')),
      ]);
    }
    final full = spec['full'] as List;
    final values = linked[name] ?? full;
    final source = switch (spec['basis']) {
      'explicit' => '列物理量',
      'header' => '取自表头',
      'mixed' => '列物理量与表头',
      'same_columns' => '仅限同一来源的相同列',
      _ => null,
    };
    double position(num v) => spec['log'] == true ? math.log(v) : v.toDouble();
    double original(double v) => spec['log'] == true ? math.exp(v) : v;
    final lo = position(full.first), hi = position(full.last);
    double clip(num v) => position(v).clamp(lo, hi).toDouble();
    String label(num v) => v.toString();
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      if (source != null) ...[
        Text(
            '${spec['basis'] == 'same_columns' ? '物理量未注明' : spec['quantity']} · ${spec['unit']}',
            key: ValueKey('linked-quantity-$name'),
            style: Theme.of(context).textTheme.titleSmall),
        Text(source),
      ],
      Text(
          '${name.toUpperCase()} 轴  ${label(values.first)} – ${label(values.last)}'),
      RangeSlider(
          min: lo,
          max: hi,
          values: RangeValues(clip(values.first), clip(values.last)),
          onChangeStart: (_) => _startSlide(),
          onChanged: (next) => _slide(() {
                final a = next.start == lo
                    ? (full.first as num).toDouble()
                    : original(next.start);
                final b = next.end == hi
                    ? (full.last as num).toDouble()
                    : original(next.end);
                if (b > a) linked[name] = [a, b];
              }),
          onChangeEnd: (_) {
            if (_finishSlide()) submit(false);
          }),
      TextButton(
          key: ValueKey('type-$name'),
          onPressed: () => _typeLimits(name),
          child: Text('精确设置 ${_axisTitle(name)} 范围')),
      TextButton(
          onPressed: () {
            edit(() => linked[name] = null);
            submit(false);
          },
          child: const Text('恢复总范围'))
    ]);
  }

  void resetRanges() {
    ranges = {};
    linked.updateAll((_, v) => null);
  }

  double get bottom => height - (shared ? 14 : 0);
  String letter(int i) => String.fromCharCode(65 + i);

  String describe(Map r) {
    if (workflow) return r['label'];
    final source =
        widget.assets.where((a) => a['id'] == r['asset']).firstOrNull;
    final method = widget.methods[r['operation']] ?? r['operation'];
    final v = r['params']?['provenance']?['version'] ?? '?';
    return '${source?['name'] ?? '项目'} · $method v$v';
  }

  @override
  void initState() {
    super.initState();
    final draft = ToolDraftScope.restore(context, 'panels');
    final Map? layout = widget.workflowLayout ?? draft?['layout'];
    if (draft != null) {
      final saved = [
        for (final entry in layout!['panels']) entry['result'] as String
      ];
      if (saved.isEmpty ||
          saved.length > 8 ||
          saved.any((key) => !labels.containsKey(key))) {
        grid();
        message = '草稿所引用的结果版本不全，请核对后重新添加。';
        _initializing = false;
        return;
      }
    }
    if (layout != null && layout.isNotEmpty) {
      ids.clear();
      for (final p in layout['panels']) {
        if (!workflow) {
          ids.add(p['result']);
          continue;
        }
        ids.add('${p['item']}:${p['op']}');
      }
      apply(layout);
      for (final key in linked.keys) {
        final pair = layout['linked']?[key];
        if (pair != null) {
          linked[key] = [for (final v in pair) (v as num).toDouble()];
        }
      }
    } else {
      grid();
    }
    _initializing = false;
  }

  void edit(VoidCallback f) {
    if (busy || _guard.active) return;
    final prior = _initializing ? null : _capture();
    setState(() {
      preview = null;
      proof=null;
      message = '';
      f();
    });
    if (prior != null) _commit(prior);
  }

  void grid() {
    final n = math.min(ids.length, math.min(columns, (width / 60).floor()));
    final rows = (ids.length / n).ceil();
    final needed = rows * 50 + (shared ? 14 : 0);
    if (height < needed) {
      height = needed.toDouble();
      message = '已增加画布高度，保证每张子图至少高 50 mm。';
    }
    final w = width / n, h = bottom / rows;
    boxes = List.generate(
        ids.length, (i) => Rect.fromLTWH(i % n * w, i ~/ n * h, w, h));
  }

  void arrange(bool horizontal, bool align) {
    final order = List.generate(ids.length, (i) => i);
    double start(Rect r) => horizontal ? r.left : r.top;
    double size(Rect r) => horizontal ? r.width : r.height;
    order.sort((a, b) => start(boxes[a]).compareTo(start(boxes[b])));
    final space = (horizontal ? width : bottom) -
        boxes.fold<double>(0, (s, r) => s + size(r));
    if (!align && space < -1e-7) {
      message = '当前方向空间不足，请先缩小子图。';
      return;
    }
    double pos = align ? start(boxes[order.first]) : 0;
    for (final i in order) {
      final r = boxes[i], delta = pos - start(r);
      boxes[i] = r.translate(horizontal ? delta : 0, horizontal ? 0 : delta);
      if (!align) pos += size(r) + space / (ids.length - 1);
    }
  }

  Map<String, dynamic> spec({bool includeIds = false}) => {
        'width': width,
        'height': height,
        'font': font,
        'dpi': dpi,
        'shared': shared,
        'linked': {
          for (final k in linked.keys) k: includeIds ? linked[k] : null
        },
        'mono': mono,
        'eps': eps,
        'tiff': tiff,
        'columns': columns,
        'panels': [
          for (final (i, r) in boxes.indexed)
            {
              if (includeIds) 'result': ids[i],
              'x': r.left,
              'y': r.top,
              'w': r.width,
              'h': r.height,
            }
        ]
      };

  void apply(Map value) {
    if (busy) return;
    final panels = value['panels'] as List;
    if (panels.length != ids.length)
      throw const FormatException('请先选择与版式相同数量的结果。');
    double mm(Map p, String key, double min, double max) {
      final v = (p[key] as num).toDouble();
      if (!(v >= min && v <= max)) throw const FormatException('版式尺寸无效');
      return v;
    }

    final w = mm(value, 'width', 70, 220), h = mm(value, 'height', 70, 420);
    final share = value['shared'] as bool;
    final next = <Rect>[
      for (final p in panels)
        Rect.fromLTWH(mm(p, 'x', 0, w), mm(p, 'y', 0, h), mm(p, 'w', 60, w),
            mm(p, 'h', 50, h))
    ];
    if (next.any((r) =>
            r.right > w + 1e-7 || r.bottom > h - (share ? 14 : 0) + 1e-7) ||
        ![300, 600].contains(value['dpi']) ||
        ![1, 2, 3].contains(value['columns']) ||
        value['font'] is! int ||
        value['font'] < 6 ||
        value['font'] > 12) {
      throw const FormatException('版式参数无效');
    }
    edit(() {
      width = w;
      height = h;
      shared = share && !independent;
      linked.clear();
      if (!independent && value['linked'] is Map) {
        for (final k in ['x', 'y']) {
          if ((value['linked'] as Map).containsKey(k)) linked[k] = null;
        }
      }
      resetRanges();
      boxes = next;
      dpi = value['dpi'];
      font = value['font'];
      columns = value['columns'];
      mono = value['mono'] == true;
      eps = value['eps'] == true;
      tiff = value['tiff'] == true;
    });
  }

  void acceptWorkflow() {
    for (final (i, box) in boxes.indexed) {
      if (boxes.take(i).any((other) =>
          box.intersect(other).width > 1e-7 &&
          box.intersect(other).height > 1e-7)) {
        setState(() => message = '子图 ${letter(i)} 与之前的子图重叠，请调整位置。');
        return;
      }
    }
    final layout = spec(includeIds: true);
    for (final panel in layout['panels']) {
      final source = (panel.remove('result') as String).split(':');
      panel['item'] = int.parse(source.first);
      panel['op'] = source.last;
    }
    Navigator.pop(context, layout);
  }

  Future<void> submit(bool export) async {
    if (busy || _guard.active) return;
    if (_overlap != null) {
      setState(() => message = _overlap!);
      return;
    }
    setState(() {
      busy = true;
      message = '';
    });
    try {
      if(widget.studio&&!workflow){
        if(export){
          if(proof?.matches(proofSpec)!=true)throw const FormatException('版面已变化，请重新预览。');
          final path=await proof!.save(context,widget.api,widget.english);
          if(mounted&&path!=null)Navigator.pop(context,path);
        }else{
          final current=await PrintProof.preview(widget.api,proofSpec);
          if(mounted){
            setState((){
              proof=current;preview=current.image;ranges=current.description['ranges']??{};
            });
            page.currentState?.showPage();
          }
        }
        return;
      }
      final response = await widget.api.postJson('/api/desktop/figures', {
        'project': widget.project,
        'action': export ? 'export' : 'preview',
        ...spec(includeIds: true)
      });
      if (!mounted) return;
      if (export) {
        Navigator.pop(context, response['path']);
      } else {
        setState(() {
          preview = base64Decode(response['image']);
          ranges = response['ranges'] ?? {};
        });
      }
    } catch (e) {
      if (mounted) setState(() => message = e.toString());
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Widget tile(int i, double scale) {
    final r = boxes[i];
    final active = i == selected;
    final clash = boxes.indexed.any((e) =>
        e.$1 != i &&
        r.intersect(e.$2).width > 1e-7 &&
        r.intersect(e.$2).height > 1e-7);
    final color = clash
        ? Colors.red.shade800
        : active
            ? Theme.of(context).colorScheme.primary
            : Colors.blueGrey;
    return Positioned.fromRect(
        key: ValueKey(('position',ids[i])),
        rect: Rect.fromLTWH(
            r.left * scale, r.top * scale, r.width * scale, r.height * scale),
        child: GestureDetector(
            key: ValueKey('panel-$i'),
            onTap: () => setState(() => selected = i),
            dragStartBehavior: DragStartBehavior.down,
            onPanStart: (d) => _beginMove(i,scale,d),
            onPanUpdate: _followMove,
            onPanEnd: (_) => _finishMove(),
            onPanCancel: _cancelMove,
            child: Container(
                margin: const EdgeInsets.all(1),
                decoration: BoxDecoration(
                    color: Color.alphaBlend(
                        color.withAlpha(active ? 32 : 12), Colors.white),
                    border: Border.all(color: color, width: active ? 2 : 1)),
                child: Stack(children: [
                  Positioned.fill(
                      child: Center(
                          child: Padding(
                              padding: const EdgeInsets.all(5),
                              child: Text('${letter(i)}\n${labels[ids[i]]}',
                                  textAlign: TextAlign.center,
                                  maxLines: 3,
                                  overflow: TextOverflow.ellipsis,
                                  style:
                                      TextStyle(color: color, fontSize: 12))))),
                  Align(
                      alignment: Alignment.bottomRight,
                      child: GestureDetector(
                          dragStartBehavior: DragStartBehavior.down,
                          onPanStart: (d) => _beginMove(i,scale,d,corner:true),
                          onPanUpdate: _followMove,
                          onPanEnd: (_) => _finishMove(),
                          onPanCancel: () => _cancelMove(corner:true),
                          child:
                              Icon(Icons.open_in_full, size: 21, color: color)))
                ]))));
  }

  Widget canvas() => LayoutBuilder(builder: (context, c) {
        final s = math.min(c.maxWidth / width, c.maxHeight / height);
        return Center(
            child: SizedBox(
                width: width * s,
                height: height * s,
                child: ColoredBox(
                    color: Colors.white,
                    child: Stack(children: [
                      if (shared)
                        Positioned(
                            left: 0,
                            right: 0,
                            bottom: 0,
                            height: 14 * s,
                            child: const FittedBox(
                                fit: BoxFit.scaleDown,
                                child: Text('共享图例',
                                    style: TextStyle(color: Colors.black54)))),
                      for (int i = 0; i < boxes.length; i++)
                        if (i != selected) tile(i, s),
                      tile(selected, s)
                    ]))));
      });

  Widget toggle(String text, bool value, ValueChanged<bool> setter) =>
      FilterChip(
          label: Text(text),
          selected: value,
          onSelected: (v) => edit(() => setter(v)));

  Widget measure(String title, double value, double min, double max,
          ValueChanged<double> change) =>
      Row(children: [
        Tooltip(
          message: tr('双击输入精确值', 'Double-click for exact value'),
          child: GestureDetector(
            onDoubleTap: () => _precise(title,value,min,max,change),
            child: SizedBox(width: 90, child: Text('$title ${value.toStringAsFixed(1)}')),
          ),
        ),
        Expanded(
            child: Slider(
                value: value.clamp(min, max).toDouble(),
                min: min,
                max: max,
                onChangeStart: (_) => _startSlide(),
                onChangeEnd: (_) => _finishSlide(),
                onChanged: (v) => _slide(() => change(
                    ((v * 10).round() / 10).clamp(min, max).toDouble()))))
      ]);

  Widget settings() {
    final r = boxes[selected];
    return ListView(children: [
      Text('版面 · mm', style: Theme.of(context).textTheme.titleMedium),
      Wrap(spacing: 6, children: [
        for (final p in [
          ('单栏', 85.0, 160.0),
          ('双栏', 180.0, 150.0),
          ('A4', 210.0, 297.0)
        ])
          ActionChip(
              label: Text(p.$1),
              onPressed: () => edit(() {
                    width = p.$2;
                    height = p.$3;
                    columns = width < 120 ? 1 : 2;
                    grid();
                  })),
      ]),
      measure('宽', width, 70, 220, (v) {
        width = v;
        grid();
      }),
      measure('高', height, 70, 420, (v) {
        height = v;
        grid();
      }),
      Wrap(spacing: 6, children: [
        for (int i = 1; i <= 3; i++)
          if (width >= 60 * i)
            ActionChip(
                label: Text('$i 列网格'),
                onPressed: () => edit(() {
                      columns = i;
                      grid();
                    })),
        if (independent)
          const Text('定量、PLS1 和序列趋势按各自的坐标和图例绘制。已关闭共享坐标和图例。')
        else ...[
          for (final k in ['x', 'y'])
            toggle(k == 'x' ? '共享 X' : '共享左 Y', linked.containsKey(k), (v) {
              if (v) {
                linked[k] = null;
              } else {
                linked.remove(k);
                ranges.remove(k);
              }
            }),
          toggle('共享图例', shared, (v) {
            shared = v;
            grid();
          }),
        ],
      ]),
      const Divider(),
      if (linked.isNotEmpty)
        Text(workflow
            ? '预览汇总时校验共享坐标。请确认物理量和实验条件可比较。'
            : '普通表按列物理量或表头核对单位与物理量。预览后可拖动范围同步缩放。'),
      for (final k in linked.keys)
        if (workflow || ranges[k] != null) rangeControl(k),
      Text('子图 ${letter(selected)} · mm',
          style: Theme.of(context).textTheme.titleMedium),
      measure('左', r.left, 0, math.max(0.0, width - r.width),
          (v) => boxes[selected] = r.translate(v - r.left, 0)),
      measure('上', r.top, 0, math.max(0.0, bottom - r.height),
          (v) => boxes[selected] = r.translate(0, v - r.top)),
      measure('宽', r.width, 60, math.max(60.0, width - r.left),
          (v) => boxes[selected] = Rect.fromLTWH(r.left, r.top, v, r.height)),
      measure('高', r.height, 50, math.max(50.0, bottom - r.top),
          (v) => boxes[selected] = Rect.fromLTWH(r.left, r.top, r.width, v)),
      if (ids.length > 1)
        Wrap(children: [
          for (final op in [
            ('左对齐', true, true),
            ('顶对齐', false, true),
            ('水平等距', true, false),
            ('垂直等距', false, false)
          ])
            TextButton(
                onPressed: () => edit(() => arrange(op.$2, op.$3)),
                child: Text(op.$1))
        ]),
      const Divider(),
      measure('字号 pt', font.toDouble(), 6, 12, (v) => font = v.round()),
      Wrap(spacing: 6, children: [
        toggle('黑白', mono, (v) => mono = v),
        toggle('600 dpi', dpi == 600, (v) => dpi = v ? 600 : 300),
        toggle('TIFF', tiff, (v) => tiff = v),
        toggle('EPS', eps, (v) => eps = v),
      ]),
      const Text('含 PNG、SVG、PDF、图注及分图数据。个人版式仅保存布局和样式。'),
      PresetButtons(
          api: widget.api,
          domain: 'panels',
          value: ids.length > 1 ? spec() : null,
          apply: apply)
    ]);
  }

  String tr(String zh, String en) => widget.english ? en : zh;

  String _moveHint(int delta) {
    if (delta < 0) {
      return selected == 0
          ? tr('前移 · 此子图已在首位。', 'Move earlier · Already first.')
          : tr('前移', 'Move earlier');
    }
    return selected == ids.length - 1
        ? tr('后移 · 此子图已在末位。', 'Move later · Already last.')
        : tr('后移', 'Move later');
  }

  Widget results() =>
      Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        if (workflow) const Text('按任务顺序选择原件与分析步骤。单份报告仅可选第 1 项。'),
        Text(tr('已选 ${ids.length} / 8', 'Selected ${ids.length} / 8'),
            style: Theme.of(context).textTheme.titleMedium),
        Wrap(children: [
          for (final (i, id) in ids.indexed)
            Tooltip(
                message: labels[id] ?? id,
                child: ChoiceChip(
                    label: Text(letter(i)),
                    selected: i == selected,
                    onSelected: (_) => setState(() => selected = i))),
          for (final delta in [-1, 1])
            IconButton(
                tooltip: _moveHint(delta),
                onPressed:
                    selected + delta < 0 || selected + delta >= ids.length
                        ? null
                        : () => edit(() {
                              final id = ids.removeAt(selected);
                              selected += delta;
                              ids.insert(selected, id);
                            }),
                icon: Icon(delta < 0 ? Icons.arrow_back : Icons.arrow_forward)),
        ]),
        const Divider(),
        Expanded(
            child: ListView.builder(
                itemCount: records.length,
                itemBuilder: (_, i) {
                  final id = records[i]['id'] as String;
                  final checked = ids.contains(id);
                  return CheckboxListTile(
                      key: ValueKey('result-$id'),
                      value: checked,
                      dense: true,
                      contentPadding: EdgeInsets.zero,
                      title: Text(labels[id]!),
                      onChanged: (checked ? ids.length == 1 : ids.length == 8)
                          ? null
                          : (v) => edit(() {
                                if (checked) {
                                  ids.remove(id);
                                } else {
                                  ids.add(id);
                                }
                                selected = ids.length - 1;
                                if (independent) {
                                  linked.clear();
                                  shared = false;
                                }
                                resetRanges();
                                grid();
                              }));
                }))
      ]);

  Widget proofPage() {
    final selectHint = records.length < 2
        ? tr('预览需要至少 2 项归档结果。请先归档另一项可排版的结果。',
            'Preview requires at least 2 results. Archive another compatible result first.')
        : tr('至少选择 2 项归档结果才能预览。',
            'Select at least 2 archived results to preview.');
    final guidance = ids.length < 2
        ? selectHint
        : preview == null
            ? tr('拖动子图编辑版面，计算范围不变。导出前请先预览。',
                'Drag panels to arrange the layout. Calculation ranges stay unchanged. Preview before exporting.')
            : tr('已预览。修改版式后请重新预览。',
                'Preview ready. Preview again after changing the layout.');
    final blocked = busy
        ? tr('正在处理版面，请稍候。', 'Processing the layout. Please wait.')
        : ids.length < 2
            ? selectHint
            : null;
    return ProofFrame(
        key: page,
        english: widget.english,
        title: tr('多子图排版', 'Multi-panel layout'),
        summary:
            '$guidance   ·   ${width.toStringAsFixed(1)} × ${height.toStringAsFixed(1)} mm   ·   $dpi dpi',
        busy: busy,
        error: message.isEmpty ? null : message,
        leftName: tr('子图', 'Panels'),
        rightName: tr('版面', 'Layout'),
        left: Padding(padding: const EdgeInsets.all(8), child: results()),
        right: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 9),
            child: settings()),
        page: preview == null
            ? canvas()
            : ProofImage(
                bytes: preview!, width: width, english: widget.english),
        actions: [
          StudioAction(
              preview == null ? tr('预览排版', 'Preview') : tr('返回布局', 'Layout'),
              Icons.grid_view_outlined,
              ids.length < 2 || busy
                  ? null
                  : () {
                      if (preview == null) {
                        submit(false);
                      } else {
                        edit(() {});
                        page.currentState?.showPage();
                      }
                    },
              tip: blocked,
              key: const Key('plate-preview')),
          const SizedBox(width: 7),
          StudioAction(tr('导出多子图', 'Export'), Icons.save_alt_outlined,
              busy || preview == null ? null : () => submit(true),
              tip: blocked ??
                  (preview == null
                      ? tr('请先点击“预览排版”，核对所有子图。',
                          'Select Preview and check the panels before exporting.')
                      : null),
              primary: preview != null,
              key: const Key('plate-export'))
        ]);
  }

  @override
  Widget build(BuildContext context) => EditHistoryKeys(
    focusNode: _keyboard, onHistory: _rewind,
    child: widget.studio&&!workflow?proofPage():PopScope(
      canPop: !busy,
      child: Dialog(
          insetPadding: const EdgeInsets.all(12),
          child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(children: [
                Row(children: [
                  Expanded(
                      child: Text(
                          '多子图排版  ·  ${width.toStringAsFixed(1)} × ${height.toStringAsFixed(1)} mm',
                          style: Theme.of(context).textTheme.titleLarge)),
                  IconButton(
                      onPressed: busy ? null : () => Navigator.pop(context),
                      icon: const Icon(Icons.close))
                ]),
                if (busy) const LinearProgressIndicator(),
                Expanded(
                    child: AbsorbPointer(
                        absorbing: busy,
                        child: LayoutBuilder(builder: (context, c) {
                          final side = math.min(270.0, c.maxWidth * .28);
                          return Row(children: [
                            SizedBox(width: side, child: results()),
                            const VerticalDivider(),
                            Expanded(
                                child: preview == null
                                    ? canvas()
                                    : InteractiveViewer(
                                        maxScale: 8,
                                        child: Image.memory(preview!,
                                            fit: BoxFit.contain))),
                            const VerticalDivider(),
                            SizedBox(width: side, child: settings()),
                          ]);
                        }))),
                const Divider(),
                Row(children: [
                  Expanded(
                      child: Text(
                          message.isNotEmpty
                              ? message
                              : preview != null
                                  ? '滚轮放大检查细节。修改版式后请重新预览。'
                                  : '选择 2–8 个结果。拖动子图或右下角调整尺寸。增删结果、调整画布及切换共享图例会重新排列。',
                          style: message.isEmpty
                              ? null
                              : TextStyle(
                                  color: Theme.of(context).colorScheme.error))),
                  if (workflow)
                    FilledButton(
                        onPressed: ids.length < 2 ? null : acceptWorkflow,
                        child: const Text('应用到报告'))
                  else ...[
                    TextButton(
                        onPressed: busy || ids.length < 2
                            ? null
                            : () =>
                                preview == null ? submit(false) : edit(() {}),
                        child: Text(preview == null ? '预览排版' : '返回布局')),
                    FilledButton(
                        onPressed:
                            busy || preview == null ? null : () => submit(true),
                        child: const Text('导出多子图'))
                  ]
                ])
              ])))));
}
