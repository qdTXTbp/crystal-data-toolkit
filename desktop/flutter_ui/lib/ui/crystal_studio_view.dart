import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart' show HardwareKeyboard;

import 'command_icons.dart';
import 'crystal_atom_table.dart';
import 'crystal_studio_session.dart';
import 'mol3d.dart';
import 'studio_controls.dart';

part 'crystal_studio_details.dart';
part 'crystal_studio_geometry.dart';

String _num(Object? n, [int digits = 5]) => n is num
    ? n
        .toStringAsFixed(digits)
        .replaceFirst(RegExp(r'\.?0+$'), '')
        .replaceFirst(RegExp(r'^-0$'), '0')
    : n?.toString() ?? '—';
String _coords(Iterable values, [int digits = 5]) =>
    values.map((v) => _num(v, digits)).join('   ');
// Intermediate lengths and angles can arrive in any JSON order.
String? _metricKey(Map m) => const ['A–B–C–D (°)', 'A–B–C (°)', 'A–B (Å)']
    .where(m.containsKey)
    .firstOrNull;
String _mainMetric(Map m) {
  final key = _metricKey(m);
  return key == null ? '—' : '$key   ${_num(m[key], 6)}';
}

const _mono =
    TextStyle(fontSize: 13, fontFeatures: [FontFeature.tabularFigures()]);

/// Main canvas and context inspector share exactly one document and callbacks.
class CrystalPanel {
  const CrystalPanel(this.d,
      {required this.english,
      required this.busy,
      required this.command,
      required this.archive,
      this.details});
  final CrystalDocument d;
  final bool english, busy;
  final ValueChanged<String> command;
  final VoidCallback archive;
  final VoidCallback? details;
  String t(String zh, String en) => english ? en : zh;
  bool get enabled => !busy && d.canEdit;
  VoidCallback? edit(VoidCallback f) => enabled ? f : null;
  String get group =>
      '${d.summary['space_group'] ?? '—'}${d.summary['it_number'] == null ? '' : '  #${d.summary['it_number']}'}';
  String get status => d.hasDraft
      ? t('待恢复', 'Recover draft')
      : d.saving
          ? t('归档中', 'Archiving')
          : d.persisted
              ? t('草稿已保存', 'Draft saved')
              : d.dirty
                  ? t('草稿', 'Draft')
                  : d.operation == null
                      ? t('原件', 'Original')
                      : t('已归档', 'Archived');

  void sheet(
      BuildContext context, String title, Widget Function(BuildContext) body,
      {bool scroll = true}) {
    showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
                insetPadding: const EdgeInsets.all(14),
                title: Text(title),
                content: SizedBox(
                    width: 470,
                    height: math.min(610, MediaQuery.sizeOf(ctx).height * .68),
                    child: ListenableBuilder(
                        listenable: d,
                        builder: (context, _) => scroll
                            ? SingleChildScrollView(child: body(context))
                            : body(context))),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(ctx),
                      child: Text(t('关闭', 'Close')))
                ]));
  }

  void review(BuildContext context) => sheet(
      context,
      t('测量与结构', 'Measurements & structure'),
      (context) => _InspectorBody(this, dialog: true));
  void pinned(BuildContext context) => sheet(context,
      t('已保留的测量', 'Pinned paths'), (context) => _PinnedPaths(this));
  void objects(BuildContext context) =>
      sheet(context, t('结构对象', 'Objects'), (context) => _ObjectTree(this),
          scroll: false);
  void warnings(BuildContext context) => sheet(
      context, t('结构提示', 'Structure notes'), (context) => _Warnings(this));
  Future<void> setup(BuildContext context, String target) async {
    if (!enabled) return;
    final result = await showDialog<Map<String, dynamic>>(
        context: context, builder: (ctx) => _GeometryDialog(this, target));
    if (result == null || !context.mounted || !enabled) return;
    final next = result.remove('mode') as String;
    await d.apply(result, nextMode: next);
  }

  String warning(String key) => switch (key) {
        'group_unknown' => t('没有可确认的空间群。请核对 CIF 和对称操作。',
            'Space group unknown. Check the CIF and symmetry operations.'),
        'group_conflict' => t('空间群编号超出范围或与符号不符，请核对 CIF。',
            'Check the space-group name and number for a conflict.'),
        'identity_only' => t('无法确认完整对称操作，仅以恒等操作显示。',
            'Symmetry could not be expanded. Identity operation only.'),
        'alt_setting' => t('非常规轴设置，需核对原点和轴序。',
            'Verify the origin and axes in this alternate setting.'),
        'bad_symop' => t('存在无法解析的对称操作，结构可能不完整。',
            'Some symmetry operations failed to parse. Check completeness.'),
        'reader' => t('CIF 存在未解析的位点或无序信息，请查看完整读取提示。',
            'Check the CIF reader notes for unresolved site or disorder data.'),
        'op_count' => t('文件中的对称操作数与空间群常规设置不同，请复核。',
            'Operation count differs from the conventional setting. Verify the space group.'),
        'group_unverified' => t('未提供空间群编号，请核对名称和对称操作。',
            'No IT number. Verify the space-group name and symmetry operations.'),
        'label' => t('存在自动生成的标签或元素待确认的位点。',
            'Check generated labels and uncertain element assignments.'),
        'occupancy_invalid' => t('占位不在 0–1 内，或重合位置占位和大于 1。请核对原值。',
            'An occupancy is outside 0–1 or a shared position totals above 1. Verify the source values.'),
        'occupancy_missing' => t('未给出或无效的占位不计入加权统计。坐标表中“1 (默认)”表示原件未列占位率。',
            'Missing or invalid occupancies are excluded from weighted counts. A default of 1 in the coordinates table means the source omits occupancy.'),
        'partial' =>
          t('含部分占位，球体仅表示位点。', 'Partial occupancies. Spheres denote sites.'),
        'shared' => t('多个位点的坐标重合，可在原子表中逐行选择。',
            'Overlapping sites. Use the atom table to select individual rows.'),
        'dense' => t('模型过密，已省略推测键和多面体。',
            'Dense model. Inferred bonds and polyhedra omitted.'),
        _ => key,
      };
  String measurementName(String tool) => switch (tool) {
        'distance' => t('距离', 'Distance'),
        'angle' => t('三点夹角', '3-point angle'),
        'dihedral' => t('有向二面角', 'Signed dihedral'),
        _ => t('三维测量', '3D measurements'),
      };

  String get projection => d.mode == 'atoms'
      ? t('原子表', 'Atoms')
      : d.perspective
          ? t('透视投影', 'Perspective')
          : t('正交投影', 'Orthographic');

  String get resetTip => d.planar
      ? t('居中并恢复晶面投影的缩放，保留选点', 'Recenter the plane and reset zoom. Picks stay in place.')
      : t('恢复默认透视 · 也可双击画布空白处，选点和测量保持不变',
          'Reset to perspective · Double-click empty space. Picks and measurements stay in place.');

  List<Widget> pickActions(
          {bool toolbar = false, bool compact = false, bool wide = false}) =>
      [
        StudioAction(t('撤销最后一点', 'Undo last pick'), Icons.backspace_outlined,
            d.picks.isEmpty ? null : edit(d.undoPick),
            iconOnly: true, key: toolbar ? const Key('crystal-undo') : null),
        StudioAction(t('清除选点', 'Clear picks'), Icons.deselect,
            d.picks.isEmpty ? null : edit(d.clearPicks),
            tip: t('清除当前选点，已保留的测量不受影响',
                'Clear the current picks. Pinned measurements stay in place.'),
            iconOnly: toolbar && !wide,
            key: toolbar ? const Key('crystal-clear') : null),
        StudioAction(t('保留测量', 'Pin result'), Icons.push_pin_outlined,
            d.canPin ? edit(d.pin) : null,
            tip: t('保留当前测量并重新选点 · 归档可保存全部测量',
                'Pin the current result and start again. Archive to save all results.'),
            iconOnly: compact,
            key: toolbar ? const Key('crystal-pin') : null),
      ];

  String get guide {
    final count = d.picks.length;
    if (d.measureError != null) {
      return t('测量无效，请撤销最后一点或清除当前选点',
          'Invalid measurement. Undo the last pick or clear the current picks.');
    }
    if (d.calculating) return t('正在核对坐标…', 'Checking coordinates…');
    if (!d.canReplacePicks && d.paths.length >= 256) {
      return t('已保留 256 条测量，请先移除一条或清除当前选点',
          '256 pinned paths. Remove one or clear the current picks.');
    }
    if (d.guided) {
      if (count >= d.maxPicks) {
        return t('测量完成 · 再选一点会保留本次结果并开始下一条',
            'Complete · Pick again to pin this result and start another.');
      }
      final step = switch (count) {
        0 => switch (d.tool) {
            'distance' => t('选起点 A，测量 A–B 距离', 'Pick A for the A–B distance'),
            'angle' =>
              t('依次选 A、B、C，以 B 为顶点', 'Pick A, then vertex B and endpoint C'),
            _ => t('选 A，再依次选 B、C、D，转轴为 B–C',
                'Pick A, then B, C and D about the B–C axis'),
          },
        1 => switch (d.tool) {
            'distance' => t('选终点 B', 'Pick endpoint B'),
            'angle' => t('选顶点 B', 'Pick vertex B'),
            _ => t('选转轴起点 B', 'Pick B at the start of the axis'),
          },
        2 => d.tool == 'angle'
            ? t('选 C，测量以 B 为顶点的 ∠ABC', 'Pick C for ∠ABC with vertex B')
            : t('选 C，确定转轴 B–C', 'Pick C to define the B–C axis'),
        _ =>
          t('选 D，测量绕 B–C 的有向二面角', 'Pick D for the signed dihedral about B–C'),
      };
      final repeat = d.repeatedPoint;
      final prefix = repeat == null
          ? ''
          : t('${'ABCD'[repeat]} 已选，请换一个位点 · ',
              '${'ABCD'[repeat]} is already selected. Pick a different site · ');
      return '$prefix${count + 1}/${d.maxPicks} · $step';
    }
    final paused = d.pausedTool;
    if (paused != null) {
      final label = measurementName(paused);
      return t('已保留选点 · 点“$label”回到本次测量',
          'Picks unchanged · Choose $label to resume.');
    }
    if (d.mode == 'atoms') {
      return t('单击一行查看位点 · 测量时先选工具，再依次点选各行',
          'Click a row to inspect a site. To measure, choose a tool and click rows in order.');
    }
    final drag = d.tool == 'pan' || d.planar
        ? t('拖动平移', 'Drag to pan')
        : t('拖动旋转', 'Drag to rotate');
    return t('单击查看位点，测量先选工具 · $drag · 滚轮缩放 · 双击空白复位',
        'Choose a measurement, then click atoms · $drag · Scroll to zoom · Double-click empty space to reset');
  }
}

class CrystalStudioView extends StatelessWidget {
  const CrystalStudioView(this.p, {super.key});
  final CrystalPanel p;

  @override
  Widget build(BuildContext context) {
    final d = p.d, t = p.t;
    return Material(
        child: ListenableBuilder(
            listenable: d,
            builder: (context, _) {
              if (!d.ready)
                return d.loading
                    ? const Center(child: CircularProgressIndicator())
                    : ListView(padding: const EdgeInsets.all(14), children: [
                        StudioHeading(t('请核对晶体文件', 'Check the structure'),
                            icon: Icons.warning_amber_outlined),
                        StudioNotice(d.error ?? '—', error: true),
                        Wrap(children: [
                          StudioAction(
                              t('重试', 'Retry'), Icons.refresh, d.retry),
                          if (p.details != null)
                            StudioAction(t('查看已归档数据', 'View archive'),
                                Icons.description_outlined, p.details)
                        ]),
                      ]);
              return LayoutBuilder(builder: (context, b) {
                final wide = b.maxWidth >= 980, compact = b.maxWidth < 625;
                final c = Theme.of(context).colorScheme;
                final tree = b.maxWidth >= 735 && d.mode != 'atoms';
                // Reserve the pick and readout rows before the first click.
                // Changing the canvas size also changes projection and hit tests.
                final showWarning = d.issues.isNotEmpty &&
                    StudioDock.of(context)?.inspectorVisible != true;
                final line = MediaQuery.textScalerOf(context).scale(13) * 1.6;
                final footer = 12 + line * (showWarning ? 4 : 3);
                return Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      ConstrainedBox(
                          constraints:
                              BoxConstraints(maxHeight: b.maxHeight * .44),
                          child: SingleChildScrollView(
                              primary: false,
                              child: Padding(
                                  padding:
                                      const EdgeInsets.fromLTRB(6, 5, 6, 4),
                                  child: Column(
                                      crossAxisAlignment:
                                          CrossAxisAlignment.stretch,
                                      children: [
                                        if (d.hasDraft) _Recovery(p),
                                        if (d.error != null)
                                          StudioNotice(d.error!, error: true),
                                        if (d.draftError != null)
                                          StudioNotice(d.draftError!,
                                              warning: true),
                                        _Toolbar(p,
                                            wide: wide,
                                            compact: compact,
                                            tree: tree),
                                      ])))),
                      const Divider(height: 1),
                      Expanded(
                          child: Row(
                              crossAxisAlignment: CrossAxisAlignment.stretch,
                              children: [
                            if (tree && d.showTree) ...[
                              SizedBox(width: 178, child: _ObjectTree(p)),
                              const VerticalDivider(width: 1)
                            ],
                            Expanded(
                                child: ColoredBox(
                                    color: c.surfaceContainerLowest,
                                    child: d.mode == 'atoms'
                                        ? _AtomTable(p)
                                        : _Canvas(p))),
                          ])),
                      SizedBox(
                          height: 2,
                          child: d.loading || d.saving
                              ? const LinearProgressIndicator(minHeight: 2)
                              : null),
                      const Divider(height: 1),
                      SizedBox(
                          height: math.min(footer, b.maxHeight * .3),
                          child: SingleChildScrollView(
                              primary: false, child: _Footer(p))),
                    ]);
              });
            }));
  }
}

class _Recovery extends StatelessWidget {
  const _Recovery(this.p);
  final CrystalPanel p;
  @override
  Widget build(BuildContext context) {
    final d = p.d, t = p.t;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      StudioNotice(t('此版本有未归档草稿。恢复会校验晶体版本和选点顺序。',
          'Unarchived draft found. Recovery checks the structure version and pick order.')),
      Wrap(children: [
        StudioAction(t('恢复草稿', 'Recover draft'), Icons.restore,
            d.running ? null : d.recover,
            primary: true),
        StudioAction(
            t('放弃草稿', 'Discard draft'),
            Icons.delete_outline,
            d.running
                ? null
                : () async {
                    if (await studioConfirm(context,
                        title: t('放弃此草稿？', 'Discard this draft?'),
                        body: Text(t('仅移除此版本的本地草稿。',
                            'Only the local draft for this version will be removed.')),
                        accept: t('放弃', 'Discard'),
                        cancel: t('取消', 'Cancel'))) d.discardRecovery();
                  })
      ])
    ]);
  }
}

class _Toolbar extends StatelessWidget {
  const _Toolbar(this.p,
      {required this.wide, required this.compact, required this.tree});
  final CrystalPanel p;
  final bool wide, compact, tree;

  @override
  Widget build(BuildContext context) {
    final d = p.d, t = p.t;
    Widget tool(String key, IconData icon, String caption,
        {bool label = false, String? tip}) {
      if (d.startsNewPath(key)) {
        final change = !d.canReplacePicks
            ? p.guide
            : d.canPin
                ? t('切换时保留当前结果，重新选择 A。',
                    'Switching pins the current result and starts again at A.')
                : t('切换后重新选择 A。', 'Switching starts again at A.');
        tip = '${tip ?? caption}\n$change';
      }
      return StudioAction(caption, icon,
          d.canChooseTool(key) ? p.edit(() => d.chooseTool(key)) : null,
          tip: tip,
          selected: d.tool == key,
          iconOnly: !label,
          key: ValueKey('crystal-tool-$key'));
    }

    Widget view(
            String key, IconData icon, String caption, VoidCallback callback) =>
        StudioAction(caption, icon, p.edit(callback),
            selected: d.mode == key,
            iconOnly: compact,
            key: ValueKey('crystal-mode-$key'));
    // Wrap whole groups first. Keep each camera triplet on the same line.
    Widget group(List<Widget> items) => Wrap(
        crossAxisAlignment: WrapCrossAlignment.center,
        spacing: 1,
        runSpacing: 2,
        children: items);
    return Wrap(
        crossAxisAlignment: WrapCrossAlignment.center,
        spacing: 8,
        runSpacing: 2,
        children: [
          group([
            StudioAction(t('结构对象', 'Objects'), scienceObjectTree,
                tree ? d.toggleTree : () => p.objects(context),
                selected: tree && d.showTree,
                iconOnly: true,
                key: const Key('crystal-objects')),
            view('space', Icons.view_in_ar_outlined, t('三维', '3D'), () {
              if (d.sliced) {
                p.setup(context, 'full');
              } else {
                d.changeMode('space');
              }
            }),
            view('slice', scienceSectionPlane, t('切片', 'Slice'),
                () => p.setup(context, 'slice')),
            view('projection', scienceProjection, t('投影', 'Projection'),
                () => d.changeMode('projection')),
            view('atoms', Icons.table_rows_outlined, t('原子表', 'Atoms'),
                () => d.changeMode('atoms')),
            StudioAction(
                t('透视', 'Perspective'),
                sciencePerspective,
                d.planar || d.mode == 'atoms'
                    ? null
                    : p.edit(() => d.setPerspective(!d.camera.perspective)),
                selected: d.perspective,
                iconOnly: compact,
                key: const Key('crystal-perspective'),
                tip: d.planar || d.mode == 'atoms'
                    ? t('请在三维或切片视图切换透视',
                        'Perspective is available in the 3D and slice views.')
                    : d.perspective
                        ? t('切回正交投影 · 沿晶轴观察时也会恢复正交投影',
                            'Switch to orthographic projection. Axis views are also orthographic.')
                        : t('开启透视，近大远小 · 测量仍使用三维坐标',
                            'Enable perspective. Measurements still use 3D coordinates.')),
            StudioAction(t('扩胞与晶面', 'Cell & plane'), scienceSupercell,
                p.edit(() => p.setup(context, d.mode)),
                iconOnly: compact, key: const Key('crystal-geometry')),
            if (StudioDock.of(context) == null) StudioAction(t('测量与属性', 'Inspect'), Icons.fact_check_outlined,
                () => p.review(context),
                iconOnly: true, key: const Key('crystal-inspect')),
            if (d.issues.isNotEmpty)
              StudioAction('${d.issues.length} ${t('项提示', 'notes')}',
                  Icons.warning_amber_rounded, () => p.warnings(context),
                  selected: true,
                  iconOnly: compact,
                  tip: p.warning(d.issues.first),
                  key: const Key('crystal-notes')),
            if (d.mode == 'atoms' && d.operation != 'sites')
              StudioAction(t('生成位点表', 'Site table'), commandIcon('sites'),
                p.busy ? null : () => p.command('sites'),
                tip: t('按原始 CIF 的独立位点生成分数坐标与占位率表，不计扩胞副本',
                  'Tabulate fractional coordinates and occupancies from CIF sites, excluding replicas.'),
                key: const Key('crystal-create-sites')),
            if (d.owner['result'] != null && d.operation != null)
              StudioAction(t('出版排版', 'Publish'), commandIcon('publication'),
                p.busy ? null : () => p.command('publication'),
                tip: t('排版当前归档版本，未保存的视角和测量不会带入',
                  'Publish the selected archive, excluding unsaved edits.'),
                key: const Key('crystal-publish')),
            StudioAction(t('归档', 'Archive'), Icons.inventory_2_outlined,
                d.canArchive && !p.busy ? p.archive : null,
                primary: true, key: const Key('crystal-archive')),
          ]),
          if (d.mode != 'atoms')
            group([
              tool('rotate', Icons.threesixty, t('旋转', 'Rotate'), label: wide),
              tool('pan', Icons.pan_tool_outlined, t('平移', 'Pan'), label: wide),
              Row(mainAxisSize: MainAxisSize.min, children: [
                StudioAction(
                    t('放大', 'Zoom in'), Icons.zoom_in, p.edit(() => d.zoom(-1)),
                    iconOnly: true),
                StudioAction(t('缩小', 'Zoom out'), Icons.zoom_out,
                    p.edit(() => d.zoom(1)),
                    iconOnly: true),
                StudioAction(t('复位', 'Reset'), Icons.center_focus_strong,
                    p.edit(d.reset),
                    tip: p.resetTip,
                    iconOnly: compact,
                    key: const Key('crystal-reset')),
              ]),
              Row(mainAxisSize: MainAxisSize.min, children: [
                for (var i = 0; i < 3; i++)
                  Tooltip(
                      message: t('从 +${'abc'[i]} 轴看向晶胞中心', 'View from +${'abc'[i]} toward the cell centre'),
                      child: TextButton(
                          key: ValueKey('crystal-axis-$i'),
                          onPressed: p.edit(() => d.along(i)),
                          style: TextButton.styleFrom(
                              minimumSize: const Size(30, 32),
                              padding: EdgeInsets.zero,
                              tapTargetSize: MaterialTapTargetSize.shrinkWrap),
                          child: Text('abc'[i],
                              style: const TextStyle(
                                  fontStyle: FontStyle.italic,
                                  fontSize: 16,
                                  fontWeight: FontWeight.w700)))),
              ]),
            ]),
          group([
            tool('select', sciencePickAtom, t('选择', 'Select'),
                label: wide,
                tip: t('单击一个原子查看位点属性', 'Click an atom to inspect its site')),
            tool('distance', scienceDistance, p.measurementName('distance'),
                label: true,
                tip: t('距离 · 依次选择 A、B，测量两点间的直线距离（Å）',
                    'Distance · Pick A and B (Å)')),
            tool('angle', scienceAngle, p.measurementName('angle'),
                label: true,
                tip: t('三点夹角 · 依次选择 A、B、C，以 B 为顶点（°）',
                    '3-point angle · Pick A, B, C with B as the vertex (°)')),
            tool('dihedral', scienceTorsion, p.measurementName('dihedral'),
                label: true,
                tip: t('有向二面角 · 依次选择 A、B、C、D，绕 B–C 轴测量（°）',
                    'Signed dihedral · Pick A, B, C, D about B–C (°)')),
          ]),
          group(p.pickActions(toolbar: true, compact: compact, wide: wide)),
        ]);
  }
}

class _Canvas extends StatelessWidget {
  const _Canvas(this.p);
  final CrystalPanel p;
  @override
  Widget build(BuildContext context) {
    final d = p.d;
    return ListenableBuilder(
        listenable: d.motion,
        builder: (_, __) => LayoutBuilder(
            builder: (context, b) {
              if (b.biggest.isFinite && !b.biggest.isEmpty) {
                d.viewport = [b.maxWidth, b.maxHeight];
              }
              return MouseRegion(
                cursor: d.tool == 'pan'
                    ? SystemMouseCursors.move
                    : d.guided
                        ? SystemMouseCursors.precise
                        : SystemMouseCursors.basic,
                child: Semantics(
                    label: p.t('晶体模型，可在原子表逐行选择',
                        'Structure. Use the atom table for individual site selection.'),
                    child: RepaintBoundary(
                        child: Struct3View(
                            key: ValueKey(d.viewId),
                            geometry: d.visible,
                            camera: d.displayCamera,
                            style: d.style,
                            selected: d.picks.toSet(),
                            highlight: d.highlighted,
                            order: d.picks,
                            letteredPicks: true,
                            showCell: d.cell,
                            showAxes: d.axes,
                            onPick: p.enabled ? d.pick : null,
                            onDrag: p.enabled
                                ? (x, y) =>
                                    d.drag(x, y, b.maxWidth, b.maxHeight,
                                        pan: HardwareKeyboard.instance.isShiftPressed)
                                : null,
                            onWheel: p.enabled ? d.zoom : null,
                            onReset: p.edit(d.reset)))));
            }));
  }
}

class _Footer extends StatelessWidget {
  const _Footer(this.p);
  final CrystalPanel p;
  @override
  Widget build(BuildContext context) {
    final d = p.d, t = p.t;
    final c = Theme.of(context).colorScheme;
    final state = [
      p.group,
      d.replicas,
      d.plane,
      p.projection,
      if (d.sliced) '${t('切片', 'Slice')} ${_num(d.options['thickness'])} Å',
      '${d.atoms.length} ${t('位点', 'sites')}',
      p.status
    ].join('  ·  ');
    final picks = [
      for (final (j, i) in d.picks.indexed)
        '${j + 1} ${'ABCD'[j]}  ${d.label(i)} [${d.shift(i)}]'
    ].join('  →  ');
    return Padding(
        padding: const EdgeInsets.symmetric(vertical: 5, horizontal: 9),
        child:
            Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          if (d.measureError != null)
            StudioNotice(d.measureError!, error: true),
          Row(children: [
            Expanded(
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                  Tooltip(
                      message: state,
                      child: Text(state,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: _mono.copyWith(color: c.onSurfaceVariant))),
                  if (picks.isNotEmpty)
                    Tooltip(
                        message: picks,
                        child: Text(picks,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: _mono)),
                  Row(children: [
                    if (d.metrics.isNotEmpty)
                      Flexible(
                          fit: FlexFit.loose,
                          child: Padding(
                              padding: const EdgeInsets.only(right: 12),
                              child: SelectableText(_mainMetric(d.metrics),
                                  maxLines: 1,
                                  style: _mono.copyWith(
                                      color: c.primary,
                                      fontWeight: FontWeight.w700)))),
                    Expanded(
                        child: Semantics(
                            liveRegion: true,
                            child: Tooltip(
                                message: p.guide,
                                child: Text(p.guide,
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: _mono.copyWith(
                                        color: d.repeatedPoint != null
                                            ? c.error
                                            : d.guided
                                                ? c.primary
                                                : null))))),
                  ]),
                ])),
            if (d.paths.isNotEmpty) StudioAction('${t('已保留', 'Pinned')} ${d.paths.length}',
                Icons.bookmarks_outlined, () => p.pinned(context),
                tip: t('查看已保留的测量', 'Review pinned measurements')),
          ]),
          if (d.issues.isNotEmpty && StudioDock.of(context)?.inspectorVisible != true)
            Tooltip(message: p.warning(d.issues.first),
                child: Row(children: [
                  Icon(Icons.warning_amber_rounded, size: 16, color: c.error),
                  const SizedBox(width: 6),
                  Expanded(
                      child: Text(p.warning(d.issues.first),
                          style: _mono.copyWith(color: c.error),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis)),
                ])),
        ]));
  }
}
