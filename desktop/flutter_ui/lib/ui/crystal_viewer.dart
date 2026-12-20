import 'package:flutter/material.dart';
import '../theme.dart';
import '../api.dart';
import 'crystal_snapshot.dart';
import 'crystal_measure.dart';
import 'crystalwalk_view.dart';
import 'mol3d.dart';
import 'tool_drafts.dart';

TextStyle _ink(Color color, {double size = 12, bool bold = false}) => TextStyle(
    color: color,
    fontSize: size,
    height: 1.4,
    fontWeight: bold ? FontWeight.w600 : FontWeight.w400);

String _fixed(Object? n, int decimals) =>
    n is num && n.isFinite ? n.toStringAsFixed(decimals) : '—';

String _element(StructGeometry model, int i) =>
    '${model.atoms[i].element} #${i + 1}';

class CrystalParameters extends StatelessWidget {
  const CrystalParameters({super.key, required this.model, required this.tok});
  final StructGeometry model;
  final Tok tok;

  @override
  Widget build(BuildContext context) {
    final cell = model.cell;
    if (cell == null) return Text('当前模型没有有效的晶胞参数。', style: _ink(tok.dim));
    final data = cell.summary;
    final parameters = cell.parameters;
    final sg = data['symmetry']?['sg']?.toString().trim() ?? '';
    final it = data['symmetry']?['it'];
    final volume = data['cell']?['volume'];
    final formula = data['source_formula']?.toString().trim() ?? '';
    final repeats = data['repeats'];
    Widget line(String key, String value) => Padding(
        padding: const EdgeInsets.only(top: 5),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          SizedBox(width: 80, child: Text(key, style: _ink(tok.dim))),
          Expanded(
              child: SelectableText(value, style: _ink(tok.text, bold: true))),
        ]));
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Container(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
          decoration: BoxDecoration(
              border: Border.all(color: tok.line),
              color: tok.panel2,
              borderRadius: BorderRadius.circular(8)),
          child: Table(columnWidths: const {
            0: FlexColumnWidth(1.18),
            1: FlexColumnWidth(1)
          }, children: [
            for (var i = 0; i < 3; i++)
              TableRow(children: [
                for (final j in [i, i + 3])
                  Padding(
                      padding: const EdgeInsets.symmetric(vertical: 3),
                      child: Row(children: [
                        SizedBox(
                            width: 18,
                            child: Text('abcαβγ'[j],
                                style: _ink(
                                    j < 3 && tok != Tok.dark
                                        ? CrystalCell.colors[i]
                                        : tok.text,
                                    bold: true,
                                    size: 14))),
                        Expanded(
                            child: SelectableText(
                                j < 3
                                    ? '${_fixed(parameters[j], 4)} Å'
                                    : '${_fixed(parameters[j], 3)}°',
                                style: _ink(tok.text))),
                      ])),
              ])
          ])),
      if (volume is num && volume > 0) line('晶胞体积', '${_fixed(volume, 3)} Å³'),
      if (repeats is List) line('超胞倍率', repeats.join(' × ')),
      line(
          '源空间群',
          [
            if (sg.isNotEmpty) sg,
            if (it != null && it != 0) 'No. $it',
            if (sg.isEmpty && (it == null || it == 0)) '未提供'
          ].join('  ')),
      if (formula.isNotEmpty) line('源化学式', formula),
      line('当前模型', '${model.atoms.length} 原子 · ${model.bonds.length} 条胞内键'),
      if ((data['mixed_count'] ?? 0) > 0)
        line('混占位点', '${data["mixed_count"]} 个，显示代表原子'),
    ]);
  }
}

class _PickedSites extends StatelessWidget {
  const _PickedSites(this.tok, this.model, this.sites, this.measure);
  final Tok tok;
  final StructGeometry model;
  final List<Map<String, dynamic>> sites;
  final CrystalMeasure measure;

  @override
  Widget build(BuildContext context) {
    final order = measure.order;
    final result = measure.result;
    final current = order.isEmpty ? null : sites[order.last];
    final frac = current?['frac'];
    final alts = current?['alternatives'];
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Text('点选测量', style: _ink(tok.text, bold: true, size: 14)),
      const SizedBox(height: 7),
      if (order.isEmpty)
        Text('在图上依次点击原子。第二点是夹角的顶点，再次点击已选原子可移除。', style: _ink(tok.dim)),
      if (order.isNotEmpty)
        SelectableText(
            [
              for (int i = 0; i < order.length; i++)
                '${i + 1}  ${_element(model, order[i])}'
            ].join('   →   '),
            style: _ink(tok.accent, bold: true)),
      if (order.length == 1) Text('再选一个原子测距', style: _ink(tok.dim)),
      if (order.length >= 2) ...[
        const SizedBox(height: 6),
        SelectableText(measure.message.replaceAll('    ', '\n'),
            style: _ink(tok.text, bold: true, size: 13)),
        if (order.length == 2)
          Text('点第三个原子，测量以 2 为顶点的夹角', style: _ink(tok.dim)),
        if (order.length >= 3 && result != null)
          SelectableText(
              [
                for (final pair in ['23', '13', if (order.length == 4) '34'])
                  if (result['d$pair'] != null)
                    '${pair[0]}–${pair[1]}  ${_fixed(result["d$pair"], 3)} Å'
              ].join('    '),
              style: _ink(tok.dim)),
      ],
      const SizedBox(height: 6),
      Text('测量当前显示的位点，不自动换成相邻晶胞的最近原子。', style: _ink(tok.dim2, size: 11)),
      if (current != null) ...[
        const SizedBox(height: 12),
        Text('位点 · ${_element(model, order.last)}   ${current["label"] ?? ""}',
            style: _ink(tok.text, bold: true)),
        if (frac is List)
          SelectableText('分数坐标  ${frac.map((x) => _fixed(x, 5)).join("   ")}',
              style: _ink(tok.dim)),
        if (current['occupancy'] != null)
          SelectableText('占位度  ${current["occupancy"]}', style: _ink(tok.dim)),
        if (current['symmetry_op'] != null)
          SelectableText(
              '源位点  ${current["source_site"] ?? "—"}    对称操作  ${current["symmetry_op"]}',
              style: _ink(tok.dim)),
        if (alts is List && alts.isNotEmpty)
          SelectableText(
              '其他组分及占位度  ${alts.map((e) => e is List && e.length == 2 ? "${e[0]} ${e[1]}" : e).join(" · ")}',
              style: _ink(tok.dim)),
      ],
    ]);
  }
}

/// Opens the current edited structure without sending an input path or
/// model to a browser. CrystalWalk remains available for blank lattice design.
class CrystalViewer extends StatefulWidget {
  const CrystalViewer(
      {super.key,
      required this.tok,
      required this.name,
      required this.model,
      required this.sites,
      required this.measure,
      required this.onPick,
      required this.onClear,
      required this.exeDir,
      this.error});
  final Tok tok;
  final String? name;
  final StructGeometry? model;
  final List<Map<String, dynamic>> sites;
  final CrystalMeasure measure;
  final ValueChanged<int> onPick;
  final VoidCallback onClear;
  final String exeDir;
  final String? error;

  @override
  State<CrystalViewer> createState() => _CrystalViewerState();
}

class _CrystalViewerState extends State<CrystalViewer> {
  final Camera3 camera = Camera3();
  StructStyle style = StructStyle.ballStick;
  final _viewport=GlobalKey();
  bool _saving=false;
  Future<void> _saveView()async{
    if(_saving)return;
    _saving=true;
    String message;
    try{
      final path=await ToolDraftScope.whileBusy(context,()=>saveCrystalSnapshot(_viewport));
      message='当前视角已保存 · $path';
    }catch(e){
      message=exportFailure(e,'导出失败，请重新选位置 · ');
    }finally{_saving=false;}
    if(mounted)ScaffoldMessenger.of(context)..hideCurrentSnackBar()..showSnackBar(SnackBar(content:Text(message)));
  }
  bool cell = true, axes = true, compactDetails = false;
  Tok get t => widget.tok;
  CrystalMeasure get ruler => widget.measure;

  @override
  void initState() {
    super.initState();
    _restore();
  }

  @override
  void didUpdateWidget(CrystalViewer oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.model == null && widget.model != null) _restore();
  }

  void _restore() {
    final data = ToolDraftScope.restore(context, 'crystal');
    final model = widget.model;
    if (model == null ||
        data == null ||
        data['viewId'] != model.viewId ||
        data['atomCount'] != model.atoms.length) return;
    final yaw = data['yaw'], pitch = data['pitch'], zoom = data['zoom'];
    final order = data['order'];
    final mode = StructStyle.values.asNameMap()[data['style']];
    if (yaw is! num ||
        !yaw.isFinite ||
        pitch is! num ||
        !pitch.isFinite ||
        pitch.abs() > 1.570796327 ||
        zoom is! num ||
        !zoom.isFinite ||
        zoom < .25 ||
        zoom > 6 ||
        mode == null ||
        (mode == StructStyle.polyhedra && model.polys.isEmpty) ||
        data['cell'] is! bool ||
        data['axes'] is! bool ||
        data['compactDetails'] is! bool ||
        order is! List ||
        order.length > 4 ||
        order.any((i) =>
            i is! int ||
            i < 0 ||
            i >= model.atoms.length ||
            i >= widget.sites.length) ||
        order.toSet().length != order.length) return;

    camera
      ..yaw = yaw.toDouble()
      ..pitch = pitch.toDouble()
      ..zoom = zoom.toDouble();
    style = mode;
    cell = data['cell'];
    axes = data['axes'];
    compactDetails = data['compactDetails'];
    // Restore the original pick order, but recompute distances against the
    // current geometry. Never trust a previously reported numerical result.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted ||
          widget.model?.viewId != model.viewId ||
          widget.model?.atoms.length != model.atoms.length) return;
      if (ruler.order.isNotEmpty) widget.onClear();
      for (final index in order) {
        widget.onPick(index);
      }
    });
  }

  void _publish() {
    final model = widget.model;
    if (model == null) return;
    ToolDraftScope.read(context)?.onChanged({
      'tool': 'crystal',
      'version': 1,
      'viewId': model.viewId,
      'atomCount': model.atoms.length,
      'yaw': camera.yaw,
      'pitch': camera.pitch,
      'zoom': camera.zoom,
      'style': style.name,
      'cell': cell,
      'axes': axes,
      'compactDetails': compactDetails,
      'order': ruler.order.toList(),
    });
  }

  void _edit(VoidCallback action, [StateSetter? redraw]) {
    (redraw ?? setState)(action);
    _publish();
  }

  void _pick(int index) {
    widget.onPick(index);
    _publish();
  }

  void _designer() {
    showDialog<void>(
        context: context,
        builder: (c) => Dialog(
            insetPadding: const EdgeInsets.all(16),
            clipBehavior: Clip.antiAlias,
            child: SizedBox(
                width: 1020,
                height: 740,
                child: Column(children: [
                  Container(
                      color: t.panel2,
                      padding: const EdgeInsets.only(left: 14),
                      child: Row(children: [
                        Expanded(
                            child: Text('CrystalWalk · 空白晶格设计（不载入当前 CIF）',
                                style: _ink(t.text, bold: true))),
                        IconButton(
                            onPressed: () => Navigator.pop(c),
                            tooltip: '关闭设计器',
                            icon: const Icon(Icons.close, size: 19)),
                      ])),
                  Expanded(child: CrystalWalkView(exeDir: widget.exeDir)),
                ]))));
  }

  Widget _toggle(String text, bool active, VoidCallback action, {String? tip}) {
    final button = TextButton(
        style: TextButton.styleFrom(
            padding: const EdgeInsets.symmetric(horizontal: 10),
            minimumSize: const Size(32, 31),
            tapTargetSize: MaterialTapTargetSize.shrinkWrap,
            foregroundColor: active ? t.accent : t.dim,
            backgroundColor: active ? t.accentBg : null,
            shape:
                RoundedRectangleBorder(borderRadius: BorderRadius.circular(6))),
        onPressed: action,
        child: Text(text,
            style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)));
    return tip == null ? button : Tooltip(message: tip, child: button);
  }

  Widget _tools(StructGeometry model, bool compact) {
    final lattice = model.cell;
    final hasAxes = lattice != null && lattice.corners.isNotEmpty;
    return Container(
        padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 7),
        decoration: BoxDecoration(
            color: t.panel, border: Border(bottom: BorderSide(color: t.line))),
        child: Row(children: [
          Expanded(
              child: SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: Row(children: [
                    for (final s in StructStyle.values)
                      if (s != StructStyle.polyhedra || model.polys.isNotEmpty)
                        _toggle(
                            s.label, style == s, () => _edit(() => style = s)),
                    if (hasAxes) ...[
                      const SizedBox(width: 10),
                      _toggle('晶胞', cell, () => _edit(() => cell = !cell),
                          tip: '显示或隐藏晶胞边框'),
                      const SizedBox(width: 3),
                      _toggle('晶轴', axes, () => _edit(() => axes = !axes),
                          tip: '显示或隐藏 a、b、c 轴'),
                      const SizedBox(width: 12),
                      Text('沿轴看', style: _ink(t.dim2, size: 11)),
                      for (int i = 0; i < 3; i++)
                        _toggle(CrystalCell.labels[i], false,
                            () => _edit(() => camera.along(lattice.vector(i))),
                            tip: '沿 ${CrystalCell.labels[i]} 轴观察'),
                    ],
                  ]))),
          _toggle('复位', false, () => _edit(camera.reset), tip: '恢复视角及缩放'),
          if (compact)
            _toggle(compactDetails ? '返回模型' : '参数', compactDetails,
                () => _edit(() => compactDetails = !compactDetails)),
        ]));
  }

  Widget _details(StructGeometry model) {
    final counts = <String, int>{};
    final colors = <String, int>{};
    for (final atom in model.atoms) {
      counts[atom.element] = (counts[atom.element] ?? 0) + 1;
      colors[atom.element] = atom.color;
    }
    final warnings = model.cell?.summary['warnings'];
    return Container(
        color: t.panel,
        child: SingleChildScrollView(
            primary: false,
            padding: const EdgeInsets.all(15),
            child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text('晶胞参数', style: _ink(t.text, bold: true, size: 14)),
                  const SizedBox(height: 9),
                  CrystalParameters(model: model, tok: t),
                  const SizedBox(height: 10),
                  Wrap(spacing: 12, runSpacing: 5, children: [
                    for (final s in counts.keys)
                      Row(mainAxisSize: MainAxisSize.min, children: [
                        Container(
                            width: 11,
                            height: 11,
                            decoration: BoxDecoration(
                                shape: BoxShape.circle,
                                border:
                                    Border.all(color: const Color(0x33334B76)),
                                color: Color(colors[s]!))),
                        const SizedBox(width: 4),
                        Text('$s  ${counts[s]}', style: _ink(t.dim)),
                      ])
                  ]),
                  Divider(height: 28, color: t.line),
                  _PickedSites(t, model, widget.sites, ruler),
                  if (warnings is List && warnings.isNotEmpty) ...[
                    Divider(height: 24, color: t.line),
                    Text('结构提示', style: _ink(t.text, bold: true)),
                    SelectableText(warnings.join('\n'), style: _ink(t.dim)),
                  ],
                ])));
  }

  Widget _canvas(StructGeometry model) => RepaintBoundary(key:_viewport,
      child: ColoredBox(
          color: t.canvas,
          child: StatefulBuilder(
              builder: (context, redraw) => Struct3View(
                    key: const Key('current-crystal-canvas'),
                    geometry: model,
                    camera: camera,
                    style: style,
                    showCell: cell,
                    showAxes: axes,
                    order: ruler.order,
                    selected: ruler.order.toSet(),
                    onPick: _pick,
                    onDrag: (dx, dy) =>
                        _edit(() => camera.drag(dx, dy), redraw),
                    onWheel: (dy) => _edit(() => camera.wheel(dy), redraw),
                    onReset: () => _edit(camera.reset, redraw),
                  ))));

  Widget _empty() {
    final missing = widget.name == null;
    return Center(
        child: SingleChildScrollView(
            child: Padding(
                padding: const EdgeInsets.all(20),
                child: Column(mainAxisSize: MainAxisSize.min, children: [
                  Icon(Icons.view_in_ar_outlined, size: 42, color: t.accent),
                  const SizedBox(height: 14),
                  Text(missing ? '导入 CIF 后即可查看当前晶体' : '当前晶体未能加载',
                      style: _ink(t.text, bold: true, size: 16)),
                  if (widget.error != null)
                    SelectableText(widget.error!, style: _ink(t.dim)),
                  const SizedBox(height: 14),
                  FilledButton.icon(
                      icon: Icon(
                          missing ? Icons.file_open_outlined : Icons.refresh),
                      onPressed: () {
                        if (!ToolDraftScope.requestClose(context)) {
                          Navigator.pop(context, true);
                        }
                      },
                      label: Text(missing ? '导入 CIF…' : '重新载入结构')),
                ]))));
  }

  @override
  Widget build(BuildContext context) {
    final model = widget.model;
    return Dialog(
        insetPadding: const EdgeInsets.all(16),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
        clipBehavior: Clip.antiAlias,
        backgroundColor: t.panel,
        child: SizedBox(
            width: 1150,
            height: 780,
            child: LayoutBuilder(builder: (context, box) {
              final compact = box.maxWidth < 730;
              return Column(children: [
                Container(
                    padding: const EdgeInsets.only(left: 14, right: 4),
                    decoration: BoxDecoration(
                        color: t.panel2,
                        border: Border(bottom: BorderSide(color: t.line))),
                    child: Row(children: [
                      Icon(Icons.view_in_ar_outlined,
                          size: 20, color: t.accent),
                      const SizedBox(width: 9),
                      Expanded(
                          child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                            Text('CrystalWalk · 当前晶体',
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: _ink(t.text, bold: true, size: 14)),
                            if (widget.name != null)
                              Tooltip(
                                  message: widget.name!,
                                  child: Text(widget.name!,
                                      maxLines: 1,
                                      overflow: TextOverflow.ellipsis,
                                      style: _ink(t.dim2, size: 11))),
                          ])),
                      if (box.maxWidth > 880)
                        Text('拖动旋转 · 滚轮缩放 · 双击空白处复位    ',
                            style: _ink(t.dim2, size: 11)),
                      if(widget.model!=null)IconButton(tooltip:'另存当前视角 · PNG，长边 2400 px',
                        onPressed:_saveView,icon:const Icon(Icons.add_photo_alternate_outlined)),
                      _toggle('空白晶格设计', false, _designer,
                          tip: '打开独立的 CrystalWalk 离线设计器，不载入 CIF'),
                      IconButton(
                          tooltip: '关闭',
                          onPressed: () {
                            if (!ToolDraftScope.requestClose(context)) {
                              Navigator.pop(context);
                            }
                          },
                          color: t.dim,
                          icon: const Icon(Icons.close, size: 19)),
                    ])),
                if (model == null)
                  Expanded(child: _empty())
                else ...[
                  _tools(model, compact),
                  Expanded(
                      child: ListenableBuilder(
                          listenable: ruler,
                          builder: (context, _) => Column(children: [
                                Expanded(
                                    child: Row(
                                        crossAxisAlignment:
                                            CrossAxisAlignment.stretch,
                                        children: [
                                      if (!compact || !compactDetails)
                                        Expanded(child: _canvas(model)),
                                      if (!compact)
                                        VerticalDivider(
                                            width: 1,
                                            thickness: 1,
                                            color: t.line),
                                      if (!compact)
                                        SizedBox(
                                            width: 286, child: _details(model))
                                      else if (compactDetails)
                                        Expanded(child: _details(model))
                                    ])),
                                CrystalMeasureBar(
                                    measure: ruler,
                                    tok: t,
                                    onClear: () {
                                      widget.onClear();
                                      _publish();
                                    },
                                    onUndo: () {
                                      if (ruler.order.isNotEmpty)
                                        _pick(ruler.order.last);
                                    }),
                              ]))),
                ]
              ]);
            })));
  }
}
