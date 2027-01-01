import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart' show HardwareKeyboard;
import '../theme.dart';
import 'command_icons.dart';
import 'mol3d.dart';

/// Inspecting an object highlights its sites without replacing an in-progress
/// measurement. This transient state is independent of the ruler and drafts.
class StructureFocus {
  const StructureFocus._(this.points, this.caption, this.index, this.poly);
  final Set<int> points;
  final String caption;
  final int index;
  final bool poly;

  factory StructureFocus.bond(StructGeometry model, int index, bool english) {
    final edge = model.bonds[index];
    final a = model.pointAt(edge.i), b = model.pointAt(edge.j);
    final dx = a.x - b.x, dy = a.y - b.y, dz = a.z - b.z;
    final d = math.sqrt(dx * dx + dy * dy + dz * dz).toStringAsFixed(3);
    final ends = '${model.pointLabel(edge.i)} – ${model.pointLabel(edge.j)}';
    return StructureFocus._({edge.i, edge.j},
        '${english ? 'Bond' : '键'} · $ends · $d Å', index, false);
  }

  factory StructureFocus.polyhedron(StructGeometry model, int index, bool english) {
    final ids = model.polySites(index);
    final centre = model.polys[index].centre;
    final name = centre >= 0 && centre < model.atoms.length
        ? model.pointLabel(centre) : '—';
    return StructureFocus._(ids, '${english ? 'Polyhedron centre' : '多面体中心'} · $name',
        index, true);
  }
}

/// The preview and its enlarged viewer share a selection. The validated
/// server routine measures Cartesian coordinates, never projected pixels.
class CrystalMeasure extends ChangeNotifier {
  CrystalMeasure(this.read);
  final Future<dynamic> Function(String) read;
  int _revision = 0;
  List<int> order = const [];
  Map<String, dynamic>? result;
  String? problem;
  bool get pending => order.length > 1 && result == null && problem == null;

  void reset({bool notify = true}) {
    _revision++;
    order = const [];
    result = null;
    problem = null;
    if (notify) notifyListeners();
  }

  @override
  void dispose() {
    _revision++;
    super.dispose();
  }

  Future<void> pick(int index, StructGeometry? model) async {
    if (index < 0 || (model != null && index >= model.pointCount)) return;
    final next = order.toList();
    if (!next.remove(index)) {
      if (next.length == 4) next.clear();
      next.add(index);
    }
    final request = ++_revision;
    order = List.unmodifiable(next);
    result = null;
    problem = null;
    notifyListeners();
    if (next.length < 2) return;
    const keys = ['i', 'j', 'k', 'l'];
    final q = [for (var i = 0; i < next.length; i++) '${keys[i]}=${next[i]}']
        .join('&');
    try {
      final images = model != null && next.any(model.isImage) ? '&images=1' : '';
      final response = await read('/api/structure/measure?$q${model?.viewQuery ?? ""}$images');
      if (request != _revision) return;
      final values = (response as Map).cast<String, dynamic>();
      if (values['d12'] is! num ||
          !(values['d12'] as num).isFinite ||
          (values['d12'] as num) < 0) {
        throw const FormatException('测量数据无效');
      }
      result = values;
    } catch (e) {
      if (request != _revision) return;
      problem = '测量失败，清空后重选或重新载入结构。$e';
    }
    notifyListeners();
  }

  String get message => describe(false);
  String describe(bool english) {
    String t(String zh, String en) => english ? en : zh;
    if (problem != null)
      return t(problem!,
          'Measurement failed. Clear the picks and try again or reload the structure.');
    if (order.isEmpty)
      return t('依次点选原子 · 两点测距，三点测夹角，四点测有向二面角',
          'Click atoms in order · 2 for distance, 3 for angle, 4 for signed dihedral');
    if (order.length == 1)
      return t('已选起点 1 · 选另一原子测距（Å）',
          'Point 1 selected · Pick another atom for distance (Å)');
    if (pending) return t('正在计算…', 'Calculating…');
    String value(String key, int digits, String unit) {
      final v = result?[key];
      return v is num && v.isFinite
          ? '${v.toStringAsFixed(digits)}$unit'
          : t('未定义', 'Undefined');
    }

    return [
      '${t("距离", "Distance")} 1–2  ${value("d12", 3, " Å")}',
      if (order.length >= 3)
        '${t("三点夹角", "3-point angle")} 1–2–3  ${value("angle", 2, "°")}',
      if (order.length == 4)
        '${t("有向二面角", "Signed dihedral")} 1–2–3–4  ${value("torsion", 2, "°")}',
    ].join('    ');
  }
}

IconData measurementIcon(int points) => switch (points) {
      3 => scienceAngle,
      4 => scienceTorsion,
      _ => scienceDistance,
    };

/// Non-studio viewers use the same screen-space pan as the crystal studio.
/// Shift only affects the current drag and never changes the toolbar selection.
class InteractiveCamera3 extends Camera3 {
  InteractiveCamera3() : super.interactive();

  bool panMode = false;

  void togglePan() => panMode = !panMode;

  String panTip(bool english) => panMode
      ? (english ? 'Pan is on. Click to rotate by dragging.' : '正在平移，点击切回拖动旋转')
      : (english
          ? 'Pan by dragging, or hold Shift and drag.'
          : '切换到拖动平移，或按住 Shift 拖动');

  void dragViewport(Size? viewport, double dx, double dy) {
    if (!dx.isFinite || !dy.isFinite) return;
    if (!panMode && !HardwareKeyboard.instance.isShiftPressed) {
      drag(dx, dy);
      return;
    }
    if (viewport == null || !viewport.isFinite || viewport.isEmpty) return;
    panX = (panX + dx / viewport.width).clamp(-1.0, 1.0);
    panY = (panY + dy / viewport.height).clamp(-1.0, 1.0);
  }

  @override
  void reset() {
    super.reset();
    panMode = false;
  }

  @override
  void along(List<double> vector) {
    super.along(vector);
    panMode = false;
  }
}

class CrystalAxisControls extends StatelessWidget {
  const CrystalAxisControls({super.key, required this.scope, required this.english, required this.onAlign});
  final String scope;
  final bool english;
  final ValueChanged<int> onAlign;

  @override
  Widget build(BuildContext context) => Row(mainAxisSize: MainAxisSize.min, children: [
    Text(english ? 'Axis' : '沿轴看', style: const TextStyle(fontSize: 12)),
    for (final (i, label) in CrystalCell.labels.indexed)
      Tooltip(
        message: english ? 'Orthographic view from +$label toward the cell centre'
            : '从 +$label 轴正交观察晶胞中心',
        child: TextButton(
          key: ValueKey('$scope-axis-$i'),
          style: TextButton.styleFrom(
            minimumSize: const Size(32, 32), padding: const EdgeInsets.symmetric(horizontal: 7),
            tapTargetSize: MaterialTapTargetSize.shrinkWrap,
            foregroundColor: Theme.of(context).brightness == Brightness.dark
                ? Color.lerp(CrystalCell.colors[i], Colors.white, .38) : CrystalCell.colors[i]),
          onPressed: () => onAlign(i),
          child: Text(label, style: const TextStyle(fontSize: 16,
              fontStyle: FontStyle.italic, fontWeight: FontWeight.w700)))),
  ]);
}

class CameraPanButton extends StatelessWidget {
  const CameraPanButton({
    super.key,
    required this.camera,
    required this.toggle,
    required this.tok,
    this.english = false,
    this.iconOnly = false,
  });

  final InteractiveCamera3 camera;
  final bool english, iconOnly;
  final VoidCallback toggle;
  final Tok tok;

  @override
  Widget build(BuildContext context) => _cameraToggle(
      tok: tok,
      active: camera.panMode,
      toggle: toggle,
      icon: Icons.pan_tool_outlined,
      label: iconOnly ? null : (english ? 'Pan' : '平移'),
      tip: camera.panTip(english));
}

/// Shared by the crystal and molecule viewers. Switching the camera never
/// changes the Cartesian coordinates used by either measurement routine.
class PerspectiveButton extends StatelessWidget {
  const PerspectiveButton(
      {super.key,
      required this.active,
      required this.toggle,
      required this.tok,
      this.english = false,
      this.iconOnly = false});
  final bool active, english, iconOnly;
  final VoidCallback toggle;
  final Tok tok;

  @override
  Widget build(BuildContext context) {
    String t(String zh, String en) => english ? en : zh;
    return _cameraToggle(
        tok: tok,
        active: active,
        toggle: toggle,
        icon: sciencePerspective,
        label: iconOnly ? null : t('透视', 'Perspective'),
        tip: active
            ? t('切回正交投影，保留测量',
                'Return to orthographic view and keep measurements')
            : t('开启透视，测量仍使用三维坐标',
                'Enable perspective. Measurements use 3D coordinates.'));
  }
}

Widget _cameraToggle({
  required Tok tok,
  required bool active,
  required VoidCallback toggle,
  required IconData icon,
  required String? label,
  required String tip,
}) =>
    Semantics(
        toggled: active,
        child: Tooltip(
          message: tip,
          child: TextButton(
              style: TextButton.styleFrom(
                  minimumSize: const Size(32, 32),
                  tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                  padding: const EdgeInsets.symmetric(horizontal: 7),
                  foregroundColor: active ? tok.accent : tok.dim,
                  backgroundColor: active ? tok.accentBg : null,
                  shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(6))),
              onPressed: toggle,
              child: Row(mainAxisSize: MainAxisSize.min, children: [
                Icon(icon, size: 17),
                if (label != null) ...[
                  const SizedBox(width: 5),
                  Flexible(
                      child: Text(label,
                          style: const TextStyle(
                              fontSize: 12, fontWeight: FontWeight.w600))),
                ],
              ])),
        ));

class CrystalMeasureBar extends StatelessWidget {
  const CrystalMeasureBar(
      {super.key,
      required this.measure,
      required this.tok,
      this.english = false,
      this.onLocate,
      this.focusLabel,
      required this.onClear,
      required this.onUndo});
  final CrystalMeasure measure;
  final bool english;
  final Tok tok;
  final VoidCallback onClear, onUndo;
  final VoidCallback? onLocate;
  final String? focusLabel;

  @override
  Widget build(BuildContext context) {
    final active = measure.order.isNotEmpty;
    String t(String zh, String en) => english ? en : zh;
    final result = !active && focusLabel != null ? focusLabel! : measure.describe(english);
    final icon = Icon(measurementIcon(measure.order.length),
        size: 18, color: tok.accent);
    final locate = t('在原子表中定位', 'Locate in atom table');
    return Container(
        constraints: onLocate == null ? null : const BoxConstraints(
            minHeight: kMinInteractiveDimension + 9),
        padding: EdgeInsets.fromLTRB(onLocate == null ? 10 : 2, 4, 10, 4),
        decoration: BoxDecoration(
            color: active ? tok.accentBg : tok.panel2,
            border: Border(top: BorderSide(color: tok.line))),
        child: Row(children: [
          if (onLocate == null) ...[
            icon,
            const SizedBox(width: 8),
          ] else
            // The tooltip alone has no accessible button name on Windows.
            // Use the existing gutters without shifting the icon or readout.
            Semantics(
                container: true,
                button: true,
                label: locate,
                child: Tooltip(
                    excludeFromSemantics: true,
                    message: locate,
                    child: InkWell(
                        key: const Key('viewer-measurement-table'),
                        onTap: onLocate,
                        child: SizedBox(width: 34, height: kMinInteractiveDimension,
                            child: Center(child: icon))))),
          Expanded(
              child: Tooltip(
                  excludeFromSemantics: measure.problem != null || measure.order.length >= 2,
                  message: measure.problem != null || measure.order.length >= 2
                      ? result.replaceAll('    ', '\n')
                      : t('按三维坐标测量，三点夹角以 2 为顶点，有向二面角绕 2–3 轴。再次点击已选原子可取消。',
                          '3D coordinates · Angle at 2, signed dihedral about 2–3. Click a selected atom to remove it.'),
                  child: Text(result,
                      maxLines: 3,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                          fontSize: 12.5,
                          height: 1.4,
                          fontWeight:
                              active ? FontWeight.w600 : FontWeight.w400,
                          color: measure.problem != null
                              ? Theme.of(context).colorScheme.error
                              : active
                                  ? tok.text
                                  : tok.dim)))),
          if (active) ...[
            IconButton(
                onPressed: onUndo,
                tooltip: t('撤回最后一个测量点', 'Undo last pick'),
                icon: const Icon(Icons.backspace_outlined, size: 17),
                color: tok.accent,
                constraints:
                    const BoxConstraints.tightFor(width: 32, height: 32),
                padding: EdgeInsets.zero),
            TextButton.icon(
                icon: const Icon(Icons.deselect, size: 17),
                onPressed: onClear,
                style: TextButton.styleFrom(
                    minimumSize: const Size(40, 32),
                    padding: const EdgeInsets.symmetric(horizontal: 5)),
                label: Text(t('清空', 'Clear'),
                    style: const TextStyle(fontSize: 12))),
          ],
        ]));
  }
}
