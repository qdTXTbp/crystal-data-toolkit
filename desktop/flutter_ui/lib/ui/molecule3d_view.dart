import 'package:flutter/material.dart';

import '../theme.dart';
import 'command_icons.dart';
import 'crystal_atom_table.dart';
import 'crystal_measure.dart'
    show
        CameraPanButton,
        CrystalMeasure,
        InteractiveCamera3,
        PerspectiveButton,
        StructureFocus,
        measurementIcon;
import 'drag_guard.dart' show EditHistoryKeys;
import 'mol3d.dart';
import 'tool_session.dart' show measureSnapshot;

/// 可交互的分子三维视图：拖拽旋转或平移 / 滚轮缩放 / 点原子测量。
///
/// 对照 chemistry.ink/mol：那边用 WebGL，这里用本地渲染层，
/// 坐标来自 /api/molecule/geometry（RDKit ETKDG 三维构象）。
class Molecule3dDialog extends StatefulWidget {
  const Molecule3dDialog({
    super.key,
    required this.geometry,
    required this.title,
    required this.tok,
    this.english = false,
  });

  final StructGeometry geometry;
  final String title;
  final Tok tok;
  final bool english;

  @override
  State<Molecule3dDialog> createState() => _Molecule3dDialogState();
}

class _Molecule3dDialogState extends State<Molecule3dDialog> {
  final _cam = InteractiveCamera3();
  late final _ruler = CrystalMeasure(
      (query) async => measureSnapshot(widget.geometry, query))
    ..addListener(_changed);
  List<int> get _picked => _ruler.order;
  final _undone = <int>[];
  StructureFocus? _focus;
  String t(String zh, String en) => widget.english ? en : zh;

  @override
  void didUpdateWidget(Molecule3dDialog oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!identical(oldWidget.geometry, widget.geometry)) {
      _focus = null;
      _undone.clear();
      _ruler.reset(notify: false);
      _cam.reset();
    }
  }

  @override
  void dispose() {
    _ruler.dispose();
    super.dispose();
  }

  void _changed() => setState(() {});

  void _pick(int i) {
    _focus = null;
    _undone.clear();
    _ruler.pick(i, widget.geometry);
  }

  void _history(bool undo) {
    if (undo ? _picked.isEmpty : _undone.isEmpty) return;
    _focus = null;
    if (undo) _undone.add(_picked.last);
    _ruler.pick(undo ? _picked.last : _undone.removeLast(), widget.geometry);
  }

  void _clear() {
    _focus = null;
    _undone.clear();
    _ruler.reset();
  }

  void _showAtoms() {
    final model = widget.geometry;
    showCrystalAtomTable(context, model: model, sites: const [],
        english: widget.english, images: false, molecule: true,
        measure: _ruler, highlighted: _focus?.points ?? const {},
        focusLabel: _focus?.caption, onPick: (index) {
      if (mounted && identical(widget.geometry, model)) _pick(index);
    });
  }

  String _measurement() {
    if (_picked.isEmpty) {
      if (_focus != null) return _focus!.caption;
      return t('依次点选原子 · 两点测距，三点测夹角，四点测有向二面角',
          'Pick atoms in order · 2 for distance, 3 for angle, 4 for signed dihedral');
    }
    if (_picked.length == 1) {
      final i = _picked.first;
      final from = '${widget.geometry.atoms[i].element}${i + 1}';
      return t('已选 $from · 选另一原子测距（Å）',
          '$from selected · Pick another atom for distance (Å)');
    }
    final values = _ruler.result;
    if (values == null) return _ruler.describe(widget.english);
    final names = _picked
        .map((i) => widget.geometry.atoms[i].element + (i + 1).toString())
        .join(' – ');
    String value(String key, int digits, String unit) {
      final v = values[key];
      return v is num && v.isFinite
          ? '${v.toStringAsFixed(digits)}$unit'
          : t('未定义', 'Undefined');
    }

    return [
      if (_picked.length == 2)
        '${t("距离", "Distance")} ${value("d12", 3, " Å")}',
      if (_picked.length == 3)
        '${t("三点夹角", "3-point angle")} ${value("angle", 2, "°")}',
      if (_picked.length == 4)
        '${t("有向二面角", "Signed dihedral")} ${value("torsion", 2, "°")}',
      names,
    ].join('  ·  ');
  }

  @override
  Widget build(BuildContext context) {
    final tok = widget.tok;
    final result = _measurement();
    final dragHint = _cam.panMode
        ? t('拖动平移 · 滚轮缩放', 'Drag to pan · Scroll to zoom')
        : t('拖动旋转 · Shift 拖动平移 · 滚轮缩放',
            'Drag to rotate · Shift-drag to pan · Scroll to zoom');
    final help = t('夹角顶点为 2，有向二面角绕 2–3 轴。再点已选原子可移除。点击测量图标打开原子表。',
        'Angle at 2, signed dihedral about 2–3. Click a selected atom to remove it. Click the measurement icon for the atom table.');
    Widget tableLink(String key, Icon icon) => Tooltip(
        message: t('原子表', 'Atom table'),
        child: InkWell(key: Key(key), onTap: _showAtoms, child: icon));
    return Dialog(
      backgroundColor: tok.panel,
      insetPadding: const EdgeInsets.all(16),
      child: EditHistoryKeys(onHistory: _history, child: SizedBox(
        width: 720,
        height: 560,
        child: LayoutBuilder(
            builder: (context, box) => Column(
                  children: [
                    Padding(
                      padding: const EdgeInsets.symmetric(
                          horizontal: 10, vertical: 4),
                      child: Row(children: [
                        tableLink('molecule-site-table',
                            Icon(commandIcon('quick.molecule'),
                                size: 19, color: tok.accent)),
                        const SizedBox(width: 7),
                        Expanded(
                          child: Tooltip(
                              message: widget.title,
                              child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(t('三维分子', '3D molecule'),
                                        maxLines: 1,
                                        overflow: TextOverflow.ellipsis,
                                        style: TextStyle(
                                            fontSize: 13,
                                            fontWeight: FontWeight.w600,
                                            color: tok.text)),
                                    Text(widget.title,
                                        maxLines: 1,
                                        overflow: TextOverflow.ellipsis,
                                        style: TextStyle(
                                            fontSize: 11, color: tok.dim2)),
                                  ])),
                        ),
                        if (box.maxWidth > 630)
                          Flexible(
                              child: Text(dragHint,
                                  maxLines: 2,
                                  overflow: TextOverflow.ellipsis,
                                  style: TextStyle(
                                      fontSize: 12, color: tok.dim2))),
                        CameraPanButton(
                            key: const Key('molecule-pan'),
                            camera: _cam,
                            tok: tok,
                            english: widget.english,
                            iconOnly: box.maxWidth < 460,
                            toggle: () => setState(_cam.togglePan)),
                        PerspectiveButton(
                            key: const Key('molecule-perspective'),
                            active: _cam.perspective,
                            tok: tok,
                            english: widget.english,
                            iconOnly: box.maxWidth < 460,
                            toggle: () => setState(
                                () => _cam.perspective = !_cam.perspective)),
                        IconButton(
                            key: const Key('molecule-reset'),
                            tooltip: t('复位视角', 'Reset view'),
                            onPressed: () => setState(_cam.reset),
                            icon: const Icon(Icons.center_focus_strong,
                                size: 19)),
                        IconButton(
                            tooltip: t('关闭', 'Close'),
                            onPressed: () => Navigator.pop(context),
                            icon: const Icon(Icons.close, size: 19)),
                      ]),
                    ),
                    Divider(height: 1, color: tok.line),
                    Expanded(
                      child: Padding(
                        padding: const EdgeInsets.all(6),
                        child: MouseRegion(
                            cursor: _cam.panMode
                                ? SystemMouseCursors.move
                                : MouseCursor.defer,
                            child: StatefulBuilder(
                                builder: (context, redraw) => Struct3View(
                                      key: const Key('molecule-canvas'),
                                      geometry: widget.geometry,
                                      camera: _cam,
                                      selected: _picked.toSet(),
                                      highlight: _focus?.points,
                                      order: List.unmodifiable(_picked),
                                      style: StructStyle.ballStick,
                                      onPick: _pick,
                                      onBond: (i) => setState(() {
                                        _focus = _focus?.index == i ? null :
                                            StructureFocus.bond(widget.geometry,
                                                i, widget.english);
                                      }),
                                      onDrag: (dx, dy) => redraw(() => _cam
                                          .dragViewport(context.size, dx, dy)),
                                      onWheel: (dy) =>
                                          redraw(() => _cam.wheel(dy)),
                                      onReset: () => setState(_cam.reset),
                                    ))),
                      ),
                    ),
                    Container(
                      // Reserve the undo/clear controls before the first pick.
                      // Otherwise the model moves under a rapid second click.
                      constraints: const BoxConstraints(
                          minHeight: kMinInteractiveDimension + 9),
                      padding: const EdgeInsets.symmetric(
                          horizontal: 10, vertical: 4),
                      decoration: BoxDecoration(
                        color: _picked.isEmpty ? tok.panel2 : tok.accentBg,
                        border: Border(top: BorderSide(color: tok.line)),
                      ),
                      child: Row(children: [
                        tableLink('molecule-measurement-table',
                            Icon(measurementIcon(_picked.length),
                                size: 18, color: tok.accent)),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Tooltip(
                              message:
                                  [if (_focus != null) _focus!.caption,
                                   if (_picked.isNotEmpty) result, help].join('\n'),
                              child: SelectableText(result,
                                  maxLines: 3,
                                  style: TextStyle(
                                      fontSize: 13, color: tok.text))),
                        ),
                        if (_picked.isNotEmpty) ...[
                          IconButton(
                              tooltip: t('撤销最后一点', 'Undo last pick'),
                              onPressed: () => _history(true),
                              icon: const Icon(Icons.backspace_outlined,
                                  size: 18)),
                          IconButton(
                              tooltip: t('清空选择', 'Clear picks'),
                              onPressed: _clear,
                              icon: const Icon(Icons.deselect, size: 18)),
                        ],
                      ]),
                    ),
                  ],
                )),
      )),
    );
  }
}
