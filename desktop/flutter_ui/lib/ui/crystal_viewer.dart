import 'package:flutter/foundation.dart' show listEquals;
import 'package:flutter/material.dart';
import '../theme.dart';
import '../api.dart';
import 'command_icons.dart';
import 'coordination_centre.dart';
import 'crystal_atom_table.dart';
import 'crystal_pair_preview.dart';
import 'crystal_snapshot.dart';
import 'crystal_measure.dart';
import 'crystalwalk_view.dart';
import 'drag_guard.dart' show EditHistoryKeys;
import 'mol3d.dart';
import 'tool_drafts.dart';

TextStyle _ink(Color color, {double size = 12, bool bold = false}) => TextStyle(
    color: color,
    fontSize: size,
    height: 1.4,
    fontWeight: bold ? FontWeight.w600 : FontWeight.w400);

String _fixed(Object? n, int decimals) =>
    n is num && n.isFinite ? n.toStringAsFixed(decimals) : '—';

String _element(StructGeometry model, int i) => model.pointLabel(i);

class CrystalParameters extends StatelessWidget {
  const CrystalParameters(
      {super.key,
      required this.model,
      required this.tok,
      this.english = false});
  final StructGeometry model;
  final Tok tok;
  final bool english;
  String tr(String zh, String en) => english ? en : zh;

  @override
  Widget build(BuildContext context) {
    final cell = model.cell;
    if (cell == null)
      return Text(tr('当前模型没有有效的晶胞参数。', 'No valid unit cell data.'),
          style: _ink(tok.dim));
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
          SizedBox(
              width: english ? 88 : 76, child: Text(key, style: _ink(tok.dim))),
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
      if (volume is num && volume > 0)
        line(tr('晶胞体积', 'Volume'), '${_fixed(volume, 3)} Å³'),
      if (repeats is List) line(tr('超胞倍率', 'Repeats'), repeats.join(' × ')),
      line(
          tr('源空间群', 'Space group'),
          [
            if (sg.isNotEmpty) sg,
            if (it != null && it != 0) 'No. $it',
            if (sg.isEmpty && (it == null || it == 0)) tr('未提供', 'Unknown')
          ].join('  ')),
      if (formula.isNotEmpty) line(tr('源化学式', 'Formula'), formula),
      line(
          tr('当前模型', 'Model'),
          tr('${model.atoms.length} 原子 · ${model.bonds.length} 条胞内键',
              '${model.atoms.length} atoms · ${model.bonds.length} in-cell bonds')),
      if ((data['mixed_count'] ?? 0) > 0)
        line(
            tr('混占位点', 'Mixed sites'),
            tr('${data["mixed_count"]} 个，显示代表原子',
                '${data["mixed_count"]} · Representative atoms shown')),
    ]);
  }
}

class _PickedSites extends StatelessWidget {
  const _PickedSites(
      this.tok, this.model, this.sites, this.measure, this.english);
  final bool english;
  String tr(String zh, String en) => english ? en : zh;
  final Tok tok;
  final StructGeometry model;
  final List<Map<String, dynamic>> sites;
  final CrystalMeasure measure;

  @override
  Widget build(BuildContext context) {
    final order = measure.order;
    final result = measure.result;
    final image = order.isNotEmpty && model.isImage(order.last)
        ? model.imageAt(order.last) : null;
    final index = image?.source ?? order.lastOrNull;
    final current = index == null || index >= sites.length ? null : sites[index];
    final frac = image?.fraction ?? current?['frac'];
    final alts = current?['alternatives'];
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Text(tr('点选测量', 'Measurements'),
          style: _ink(tok.text, bold: true, size: 14)),
      const SizedBox(height: 7),
      if (order.isEmpty)
        Text(
            tr('按顺序点选原子。夹角顶点为 2，有向二面角绕 2–3 轴。再点已选原子可移除。',
                'Click atoms in order. The angle is at 2 and the signed dihedral is about 2–3. Click a selected atom to remove it.'),
            style: _ink(tok.dim)),
      if (order.isNotEmpty)
        SelectableText(
            [
              for (int i = 0; i < order.length; i++)
                '${i + 1}  ${_element(model, order[i])}'
            ].join('   →   '),
            style: _ink(tok.accent, bold: true)),
      if (order.length == 1)
        Text(tr('选择终点 2 测距', 'Pick endpoint 2 for distance'),
            style: _ink(tok.dim)),
      if (order.length >= 2) ...[
        const SizedBox(height: 6),
        SelectableText(measure.describe(english).replaceAll('    ', '\n'),
            style: _ink(tok.text, bold: true, size: 13)),
        if (result != null)
          Text(
              switch (order.length) {
                2 => tr('选第 3 点，测量以 2 为顶点的夹角', 'Pick 3 for the angle at 2'),
                3 => tr('选第 4 点，测量绕 2–3 轴的有向二面角',
                    'Pick 4 for the signed dihedral about 2–3'),
                _ => tr('选新原子开始下一组，再点已选原子可移除。',
                    'Pick a new atom to restart or click a selected atom to remove it.'),
              },
              style: _ink(tok.dim)),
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
      Text(
          model.periodic.isNotEmpty
              ? tr('多面体中的白环为周期像，可直接测量。方括号内为相对原位点的晶胞平移量。',
                  'White rings mark measurable periodic images. Brackets give translations in unit cells.')
              : tr('按所选位点的三维坐标计算，跨边界测量请先扩胞。',
                  'Uses the selected 3D positions. Expand the cell to measure across boundaries.'),
          style: _ink(tok.dim2, size: 11)),
      if (current != null) ...[
        const SizedBox(height: 12),
        Text(
            '${tr("位点", "Site")} · ${_element(model, order.last)}   ${current["label"] ?? ""}',
            style: _ink(tok.text, bold: true)),
        if (frac is List)
          SelectableText(
              '${tr("分数坐标", "Fractional")}  ${frac.map((x) => _fixed(x, 5)).join("   ")}',
              style: _ink(tok.dim)),
        if (current['occupancy'] != null)
          SelectableText('${tr("占位率", "Occupancy")}  ${current["occupancy"]}',
              style: _ink(tok.dim)),
        if (current['symmetry_op'] != null)
          SelectableText(
              '${tr("源位点", "Source site")}  ${current["source_site"] ?? "—"}    ${tr("对称操作", "Symmetry")}  ${current["symmetry_op"]}',
              style: _ink(tok.dim)),
        if (alts is List && alts.isNotEmpty)
          SelectableText(
              '${tr("其他组分及占位率", "Other species and occupancies")}  ${alts.map((e) => e is List && e.length == 2 ? "${e[0]} ${e[1]}" : e).join(" · ")}',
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
      this.onReviewPanels,
      this.onDraftRestored,
      this.initialView,
      this.markImageExport = true,
      this.english = false,
      this.error});
  final bool english;
  final Tok tok;
  final String? name;
  final StructGeometry? model;
  final List<Map<String, dynamic>> sites;
  final CrystalMeasure measure;
  final ValueChanged<int> onPick;
  final VoidCallback onClear;
  final String exeDir;
  final CoordinationRequest? onReviewPanels;
  final ValueChanged<bool>? onDraftRestored;
  final Map<String, dynamic>? initialView;
  final bool markImageExport;
  final String? error;

  @override
  State<CrystalViewer> createState() => _CrystalViewerState();
}

class _CrystalViewerState extends State<CrystalViewer> {
  final camera = InteractiveCamera3();
  String tr(String zh, String en) => widget.english ? en : zh;
  StructStyle style = StructStyle.ballStick;
  StructureFocus? _focus;
  final _undone = <int>[];
  List<int> _openingOrder = const [];
  final _viewport = GlobalKey();
  bool _saving = false;
  Future<void> _saveView({bool panels = false}) async {
    if (_saving) return;
    setState(() => _saving = true);
    String message;
    try {
      final path = await ToolDraftScope.whileBusy<String?>(context, () async {
        final model = widget.model!;
        if (!panels) {
          return saveCrystalSnapshot(_viewport,
              scene: (model: model, camera: camera, style: style));
        }
        final target = await chooseCoordinationCentre(
            context, model, widget.sites, ruler.order, tr);
        if (!mounted || target == null) return null;
        if (!identical(widget.model, model)) {
          throw FormatException(tr('结构已更改，请重新选择配位中心。',
              'Structure changed. Choose a centre again.'));
        }
        return reviewCoordination(context, target, camera, widget.onReviewPanels!, tr,
            notPicked: ruler.order.isNotEmpty &&
                !model.polys.any((p) => ruler.order.contains(p.centre)));
      });
      if (path == null) return;
      final label = panels
          ? tr('配位对照图已保存', 'Coordination panels saved')
          : tr('当前视角已保存', 'View saved');
      message = '$label · $path';
    } on NoAtomsInView catch (e) {
      message = e.message(widget.english);
    } catch (e) {
      message = exportFailure(e, tr('导出失败 · ', 'Export failed · '));
    } finally {
      if (mounted) setState(() => _saving = false);
    }
    if (mounted)
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(message)));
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
    if (!identical(oldWidget.model, widget.model)) {
      _focus = null;
      _undone.clear();
      _openingOrder = ruler.order;
    }
    if (oldWidget.model == null && widget.model != null) _restore();
  }

  void _restore() {
    final draft = ToolDraftScope.restore(context, 'crystal');
    final source = draft ?? widget.initialView;
    final accepted = _restoreView(source);
    _openingOrder = accepted ? List<int>.from(source!['order']) : ruler.order;
    // A draft can exist on disk yet fail validation for this geometry. Opening
    // a valid camera from the parent is not evidence of draft recovery.
    final report = widget.onDraftRestored;
    final model = widget.model;
    if (report != null &&
        model != null &&
        ToolDraftScope.read(context)?.initial.isNotEmpty == true) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && identical(widget.model, model)) {
          report(draft != null && accepted);
        }
      });
    }
  }

  bool _restoreView(Map<String, dynamic>? data) {
    final model = widget.model;
    if (model == null ||
        data == null ||
        data['viewId'] != model.viewId ||
        data['atomCount'] != model.atoms.length) return false;
    final yaw = data['yaw'], pitch = data['pitch'], zoom = data['zoom'];
    // Older v1 drafts have no pan state. A malformed offset must not move
    // the model off-screen or turn into a non-finite coordinate.
    final roll = data.containsKey('roll') ? data['roll'] : 0;
    final panX = data.containsKey('panX') ? data['panX'] : 0;
    final panY = data.containsKey('panY') ? data['panY'] : 0;
    final order = data['order'];
    final mode = StructStyle.values.asNameMap()[data['style']];
    if (yaw is! num ||
        !yaw.isFinite ||
        pitch is! num ||
        !pitch.isFinite ||
        pitch.abs() > 1.570796327 ||
        roll is! num || !roll.isFinite || roll.abs() > 3.141592654 ||
        zoom is! num ||
        !zoom.isFinite ||
        zoom < .25 ||
        zoom > 6 ||
        panX is! num ||
        !panX.isFinite ||
        panX.abs() > 1 ||
        panY is! num ||
        !panY.isFinite ||
        panY.abs() > 1 ||
        (data.containsKey('panMode') && data['panMode'] is! bool) ||
        mode == null ||
        (mode == StructStyle.polyhedra && model.polys.isEmpty) ||
        data['cell'] is! bool ||
        data['axes'] is! bool ||
        data['compactDetails'] is! bool ||
        (data.containsKey('perspective') && data['perspective'] is! bool) ||
        order is! List ||
        order.length > 4 ||
        order.any((i) =>
            i is! int ||
            i < 0 ||
            i >= model.pointCount ||
            (model.isImage(i)
                ? model.imageAt(i).source >= widget.sites.length
                : i >= widget.sites.length)) ||
        order.toSet().length != order.length) return false;

    camera
      ..yaw = yaw.toDouble()
      ..pitch = pitch.toDouble()
      ..roll = roll.toDouble()
      ..zoom = zoom.toDouble()
      ..panX = panX.toDouble()
      ..panY = panY.toDouble()
      ..panMode = data['panMode'] == true
      ..perspective = data['perspective'] == true;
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
      // The in-window fallback shares the ruler. Replaying its picks would
      // first clear a valid result and issue unnecessary measurement calls.
      if (ruler.order.length == order.length &&
          order.asMap().entries.every((e) => e.value == ruler.order[e.key])) return;
      if (ruler.order.isNotEmpty) widget.onClear();
      for (final index in order) {
        widget.onPick(index);
      }
    });
    return true;
  }

  void _publish({bool viewOnly = false}) {
    final model = widget.model;
    if (model == null) return;
    final scope = ToolDraftScope.read(context);
    if (scope == null || (viewOnly && scope.onViewChanged == null)) return;
    final state = <String, dynamic>{
      'tool': 'crystal',
      'version': 1,
      'viewId': model.viewId,
      'atomCount': model.atoms.length,
      'yaw': camera.yaw,
      'pitch': camera.pitch,
      if (camera.roll != 0) 'roll': camera.roll,
      'zoom': camera.zoom,
      'panX': camera.panX,
      'panY': camera.panY,
      'panMode': camera.panMode,
      'perspective': camera.perspective,
      'style': style.name,
      'cell': cell,
      'axes': axes,
      'compactDetails': compactDetails,
      'order': ruler.order.toList(),
    };
    if (viewOnly) {
      scope.onViewChanged!(state);
    } else if (scope.initial.isEmpty && listEquals(_openingOrder, ruler.order)) {
      // A reversal to the parent's original picks cancels the new draft.
      // Never discard a pre-existing file merely for navigating its view.
      scope.onChanged(null);
    } else {
      scope.onChanged(state);
    }
  }

  void _edit(VoidCallback action, [StateSetter? redraw]) {
    (redraw ?? setState)(action);
    _publish(viewOnly: true);
  }

  void _pick(int index, {bool history = false}) {
    if (!history) _undone.clear();
    if (_focus != null) setState(() => _focus = null);
    widget.onPick(index);
    _publish();
  }

  void _history(bool undo) {
    if (undo ? ruler.order.isEmpty : _undone.isEmpty) return;
    if (undo) _undone.add(ruler.order.last);
    _pick(undo ? ruler.order.last : _undone.removeLast(), history: true);
  }

  void _inspect(StructureFocus object) => setState(() {
    _focus = _focus?.index == object.index && _focus?.poly == object.poly
        ? null : object;
  });

  void _showAtoms(StructGeometry model) {
    showCrystalAtomTable(context, model: model, sites: widget.sites,
        english: widget.english, images: style == StructStyle.polyhedra ||
            ruler.order.any(model.isImage),
        highlighted: _focus?.points ?? const {}, focusLabel: _focus?.caption,
        measure: ruler, onPick: (index) {
      if (mounted && identical(widget.model, model)) _pick(index);
    });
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
                            child: Text(
                                tr('CrystalWalk · 空白晶格设计（不载入当前 CIF）',
                                    'CrystalWalk · Blank lattice (current CIF excluded)'),
                                style: _ink(t.text, bold: true))),
                        IconButton(
                            onPressed: () => Navigator.pop(c),
                            tooltip: tr('关闭设计器', 'Close designer'),
                            icon: const Icon(Icons.close, size: 19)),
                      ])),
                  Expanded(child: CrystalWalkView(exeDir: widget.exeDir)),
                ]))));
  }

  Widget _panels(StructGeometry model, bool compact) {
    final centres = model.polys.any((p) => p.centre >= 0 &&
        p.centre < model.atoms.length && p.faces.isNotEmpty);
    final label = tr('配位对照 A/B', 'A/B panels');
    final mark = model.periodic.isEmpty ? '' : widget.markImageExport
        ? tr(' · 标示周期像', ' · Periodic images marked')
        : tr(' · 不标示周期像', ' · No periodic markers');
    final tip = !centres
        ? tr('没有配位多面体。请核对成键或另存当前视角。',
            'No polyhedra. Check bonds or save the current view.')
        : tr('正交出图 · A 局部配位 · B 整体结构$mark',
            'Orthographic output · A Local coordination · B Full structure$mark');
    final action = !centres || _saving ? null : () => _saveView(panels: true);
    final icon = commandIcon('quick.panels');
    const key = Key('viewer-coordination');
    return compact
        ? IconButton(key: key, onPressed: action, tooltip: '$label · $tip',
            icon: Icon(icon, size: 19))
        : _toggle(label, false, action, icon: icon, tip: tip, key: key);
  }

  Widget _toggle(String text, bool active, VoidCallback? action,
      {String? tip, IconData? icon, Key? key}) {
    final button = TextButton(
        key: key,
        style: TextButton.styleFrom(
            padding: const EdgeInsets.symmetric(horizontal: 7),
            minimumSize: const Size(32, 32),
            tapTargetSize: MaterialTapTargetSize.shrinkWrap,
            foregroundColor: active ? t.accent : t.dim,
            backgroundColor: active ? t.accentBg : null,
            shape:
                RoundedRectangleBorder(borderRadius: BorderRadius.circular(6))),
        onPressed: action,
        child: Row(mainAxisSize: MainAxisSize.min, children: [
          if (icon != null) ...[Icon(icon, size: 17), const SizedBox(width: 5)],
          Flexible(
              child: Text(text,
                  style: const TextStyle(
                      fontSize: 12, fontWeight: FontWeight.w600))),
        ]));
    return Semantics(
        selected: active,
        child: tip == null ? button : Tooltip(message: tip, child: button));
  }

  Widget _tools(StructGeometry model, bool compact) {
    final lattice = model.cell;
    final hasAxes = lattice != null && lattice.corners.isNotEmpty;
    final details = compact && compactDetails;
    return Container(
        alignment: details ? Alignment.centerRight : Alignment.centerLeft,
        padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 5),
        decoration: BoxDecoration(
            color: t.panel, border: Border(bottom: BorderSide(color: t.line))),
        child: Wrap(
            crossAxisAlignment: WrapCrossAlignment.center,
            spacing: 6,
            runSpacing: 3,
            children: [
              if (!details) ...[
                Wrap(spacing: 2, runSpacing: 3, children: [
                  for (final (s, icon, label) in [
                    (
                      StructStyle.ballStick,
                      scienceAtomicStyle,
                      tr('球棍', 'Ball and stick')
                    ),
                    (
                      StructStyle.spaceFill,
                      Icons.bubble_chart_outlined,
                      tr('空间填充', 'Space fill')
                    ),
                    (
                      StructStyle.wireframe,
                      Icons.polyline_outlined,
                      tr('线框', 'Wireframe')
                    ),
                    if (model.polys.isNotEmpty)
                      (
                        StructStyle.polyhedra,
                        Icons.change_history_outlined,
                        tr('多面体', 'Polyhedra')
                      ),
                  ])
                    _toggle(label, style == s, () {
                        _edit(() {
                          if (style != s) _focus = null;
                          style = s;
                        });
                      },
                        icon: icon),
                ]),
                if (hasAxes) ...[
                  Wrap(spacing: 2, children: [
                    _toggle(
                        tr('晶胞', 'Cell'), cell, () => _edit(() => cell = !cell),
                        tip: tr('显示或隐藏晶胞边框', 'Show or hide cell edges'),
                        icon: commandIcon('crystal_view')),
                    _toggle(
                        tr('晶轴', 'Axes'), axes, () => _edit(() => axes = !axes),
                        tip: tr('显示或隐藏 a、b、c 轴',
                            'Show or hide the a, b and c axes'),
                        icon: Icons.control_camera),
                  ]),
                  CrystalAxisControls(scope: 'viewer', english: widget.english,
                      onAlign: (i) => _edit(() => camera.alignAxis(lattice, i))),
                ],
                Wrap(spacing: 2, children: [
                  CameraPanButton(
                      key: const Key('viewer-pan'),
                      camera: camera,
                      tok: t,
                      english: widget.english,
                      toggle: () => _edit(camera.togglePan)),
                  PerspectiveButton(
                      key: const Key('viewer-perspective'),
                      active: camera.perspective,
                      tok: t,
                      english: widget.english,
                      toggle: () => _edit(
                          () => camera.perspective = !camera.perspective)),
                  _toggle(tr('复位', 'Reset'), false, () => _edit(camera.reset),
                      icon: Icons.center_focus_strong,
                      key: const Key('viewer-reset'),
                      tip: tr('居中并恢复默认透视及缩放，保留选点',
                          'Recenter in perspective view and keep picks')),
                ]),
              ],
              _toggle(tr('原子表', 'Atom table'), false, () => _showAtoms(model),
                  key: const Key('viewer-site-table'), icon: Icons.table_rows_outlined,
                  tip: tr('按标签或编号选择被遮挡的原子', 'Select obscured atoms by label or number')),
              if (compact)
                _toggle(
                    details ? tr('返回模型', 'Back to model') : tr('参数', 'Details'),
                    details,
                    () => _edit(() => compactDetails = !compactDetails),
                    icon: details ? Icons.arrow_back : Icons.info_outline),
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
    final picked = _PickedSites(t, model, widget.sites, ruler, widget.english);
    return Container(
        color: t.panel,
        child: SingleChildScrollView(
            primary: false,
            padding: const EdgeInsets.all(15),
            child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (_focus != null) ...[
                    Text(_focus!.caption, style: _ink(t.accent, bold: true)),
                    const SizedBox(height: 6),
                  ],
                  if (ruler.order.isNotEmpty) ...[
                    picked,
                    Divider(height: 22, color: t.line),
                  ],
                  Text(tr('晶胞参数', 'Unit cell'),
                      style: _ink(t.text, bold: true, size: 14)),
                  const SizedBox(height: 9),
                  CrystalParameters(
                      model: model, tok: t, english: widget.english),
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
                  if (ruler.order.isEmpty) ...[
                    Divider(height: 22, color: t.line),
                    picked,
                  ],
                  if (warnings is List && warnings.isNotEmpty) ...[
                    Divider(height: 24, color: t.line),
                    Text(tr('结构提示', 'Structure notes'),
                        style: _ink(t.text, bold: true)),
                    SelectableText(warnings.join('\n'), style: _ink(t.dim)),
                  ],
                ])));
  }

  Widget _canvas(StructGeometry model) => RepaintBoundary(
      key: _viewport,
      child: ColoredBox(
          color: t.canvas,
          child: MouseRegion(
              cursor:
                  camera.panMode ? SystemMouseCursors.move : MouseCursor.defer,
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
                        highlight: _focus?.points,
                        onPick: _pick,
                        onBond: (i) => _inspect(
                            StructureFocus.bond(model, i, widget.english)),
                        onPoly: (i) => _inspect(
                            StructureFocus.polyhedron(model, i, widget.english)),
                        onDrag: (dx, dy) => redraw(
                            () => camera.dragViewport(context.size, dx, dy)),
                        onPanEnd: () => _publish(viewOnly: true),
                        onWheel: (dy) => _edit(() => camera.wheel(dy), redraw),
                        onReset: () => _edit(camera.reset),
                      )))));

  Widget _empty() {
    final missing = widget.name == null;
    return Center(
        child: SingleChildScrollView(
            child: Padding(
                padding: const EdgeInsets.all(20),
                child: Column(mainAxisSize: MainAxisSize.min, children: [
                  Icon(commandIcon('crystal'), size: 42, color: t.accent),
                  const SizedBox(height: 14),
                  Text(
                      missing
                          ? tr('导入 CIF 后即可查看当前晶体',
                              'Import a CIF to view the structure')
                          : tr('当前晶体未能加载', 'Unable to load the structure'),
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
                      label: Text(missing
                          ? tr('导入 CIF…', 'Import CIF…')
                          : tr('重新载入结构', 'Reload structure'))),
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
        child: EditHistoryKeys(onHistory: _history, child: SizedBox(
            width: 1150,
            height: 780,
            child: LayoutBuilder(builder: (context, box) {
              final compact = box.maxWidth < 730;
              final showingModel =
                  model != null && (!compact || !compactDetails);
              final projection = camera.perspective
                  ? tr('透视投影', 'Perspective')
                  : tr('正交投影', 'Orthographic');
              return Column(children: [
                Container(
                    padding: const EdgeInsets.only(left: 14, right: 4),
                    decoration: BoxDecoration(
                        color: t.panel2,
                        border: Border(bottom: BorderSide(color: t.line))),
                    child: Row(children: [
                      Icon(commandIcon('crystal'), size: 20, color: t.accent),
                      const SizedBox(width: 9),
                      Expanded(
                          child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                            Text(
                                showingModel
                                    ? '${tr('当前晶体', 'Crystal')} · $projection'
                                    : tr('当前晶体', 'Crystal'),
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
                      if (box.maxWidth > 880 && showingModel)
                        Flexible(
                            flex: 2,
                            child: Text(
                                camera.panMode
                                    ? tr('拖动平移 · 滚轮缩放 · 双击空白处复位',
                                        'Drag to pan · Scroll to zoom · Double-click empty space to reset')
                                    : tr('拖动旋转 · Shift 拖动平移 · 滚轮缩放 · 双击空白处复位',
                                        'Drag to rotate · Shift-drag to pan · Scroll to zoom · Double-click empty space to reset'),
                                maxLines: 2,
                                overflow: TextOverflow.ellipsis,
                                style: _ink(t.dim2, size: 11))),
                      if (showingModel && widget.onReviewPanels != null)
                        _panels(model, box.maxWidth < 600),
                      if (showingModel)
                        IconButton(
                            tooltip: tr('另存当前视角 · PNG，长边 2400 px',
                                'Save current view · PNG, 2400 px on the long side'),
                            onPressed: _saving ? null : _saveView,
                            icon:
                                Icon(commandIcon('quick.snapshot'), size: 19)),
                      if (box.maxWidth < 475)
                        IconButton(
                            onPressed: _designer,
                            tooltip: tr('空白晶格设计（不载入当前 CIF）',
                                'Blank lattice (current CIF excluded)'),
                            icon: const Icon(Icons.draw_outlined, size: 19))
                      else
                        _toggle(tr('空白晶格设计', 'Blank lattice'), false, _designer,
                            icon: Icons.draw_outlined,
                            tip: tr('打开独立的 CrystalWalk 离线设计器，不载入 CIF',
                                'Open the offline CrystalWalk designer without the CIF')),
                      if (ToolDraftScope.read(context) == null)
                        IconButton(
                            tooltip: tr('关闭', 'Close'),
                            onPressed: () => Navigator.pop(context),
                            color: t.dim,
                            icon: const Icon(Icons.close, size: 19)),
                    ])),
                if (model == null)
                  Expanded(child: _empty())
                else ...[
                  ConstrainedBox(
                      constraints:
                          BoxConstraints(maxHeight: box.maxHeight * .38),
                      child: SingleChildScrollView(
                          primary: false, child: _tools(model, compact))),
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
                                    english: widget.english,
                                    onLocate: () => _showAtoms(model),
                                    focusLabel: _focus?.caption,
                                    onClear: () {
                                      _undone.clear();
                                      if (_focus != null) setState(() => _focus = null);
                                      widget.onClear();
                                      _publish();
                                    },
                                    onUndo: () => _history(true)),
                              ]))),
                ]
              ]);
            }))));
  }
}
