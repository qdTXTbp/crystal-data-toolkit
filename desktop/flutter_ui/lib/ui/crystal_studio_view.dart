import 'dart:math' as math;

import 'package:flutter/material.dart';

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
String _mainMetric(Map m) {
  if (m.isEmpty) return '—';
  final pair = m.entries.last;
  return '${pair.key}   ${_num(pair.value, 5)}';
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
      (context) => _InspectorBody(this));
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
        'group_conflict' => t('空间群符号或编号不一致，请复核。',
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
        'occupancy_missing' => t('部分占位未给出或无法读取，未纳入加权统计。',
            'Unknown occupancies are excluded from weighted counts.'),
        'partial' =>
          t('含部分占位，球体仅表示位点。', 'Partial occupancies. Spheres denote sites.'),
        'shared' => t('多个位点共用坐标。可在原子表逐行选择。',
            'Overlapping sites. Use the atom table to select individual rows.'),
        'dense' => t('模型过密，已省略推测键和多面体。',
            'Dense model. Inferred bonds and polyhedra omitted.'),
        _ => key,
      };
  String get guide {
    final count = d.picks.length;
    if (d.measureError != null)
      return t('测量无效，请撤销最后一点', 'Invalid measurement. Undo the last pick.');
    if (d.calculating) return t('正在核对坐标…', 'Checking coordinates…');
    if (d.guided) {
      if (count >= d.maxPicks)
        return t(
            '可保留测量，再选将开始下一条', 'Pin this path or pick again to start another.');
      return switch (count) {
        0 => t('1 · 选择起点 A', '1 · Pick A'),
        1 => d.tool == 'distance'
            ? t('2 · 选择终点 B', '2 · Pick B')
            : t('2 · 选择角顶点 B', '2 · Pick vertex B'),
        2 => d.tool == 'angle'
            ? t('3 · 选择 C，角顶点为 B', '3 · Pick C. Vertex at B')
            : t('3 · 选择 C，B–C 为转轴', '3 · Pick C. B–C is the axis'),
        _ => t('4 · 选择 D，测量有向二面角', '4 · Pick D for the signed dihedral'),
      };
    }
    if (d.tool == 'pan' || d.planar)
      return t('拖动平移 · 滚轮缩放', 'Drag to pan · Wheel to zoom');
    return t(
        '单击选点 · 拖动旋转 · 滚轮缩放', 'Click a site · Drag to rotate · Wheel to zoom');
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
                final wide = b.maxWidth >= 835, compact = b.maxWidth < 625;
                final c = Theme.of(context).colorScheme;
                final tree = b.maxWidth >= 735 && d.mode != 'atoms';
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
                      if (d.loading || d.saving)
                        const LinearProgressIndicator(minHeight: 2),
                      const Divider(height: 1),
                      ConstrainedBox(
                          constraints:
                              BoxConstraints(maxHeight: b.maxHeight * .3),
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
            {bool label = false}) =>
        StudioAction(caption, icon, p.edit(() => d.chooseTool(key)),
            selected: d.tool == key,
            iconOnly: !label || compact,
            key: ValueKey('crystal-tool-$key'));
    Widget view(
            String key, IconData icon, String caption, VoidCallback callback) =>
        StudioAction(caption, icon, p.edit(callback),
            selected: d.mode == key,
            iconOnly: compact,
            key: ValueKey('crystal-mode-$key'));
    return Wrap(
        crossAxisAlignment: WrapCrossAlignment.center,
        spacing: 1,
        runSpacing: 2,
        children: [
          StudioAction(t('结构对象', 'Objects'), Icons.account_tree_outlined,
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
          view('slice', Icons.layers_outlined, t('切片', 'Slice'),
              () => p.setup(context, 'slice')),
          view('projection', Icons.crop_free, t('投影', '2D'),
              () => d.changeMode('projection')),
          view('atoms', Icons.table_rows_outlined, t('原子表', 'Atoms'),
              () => d.changeMode('atoms')),
          StudioAction(t('扩胞与晶面', 'Cell & plane'), Icons.grid_view,
              p.edit(() => p.setup(context, d.mode)),
              iconOnly: compact, key: const Key('crystal-geometry')),
          StudioAction(
              t('测量与属性', 'Inspect'), Icons.tune, () => p.review(context),
              iconOnly: true, key: const Key('crystal-inspect')),
          if (d.issues.isNotEmpty)
            StudioAction('${d.issues.length} ${t('项提示', 'notes')}',
                Icons.warning_amber_rounded, () => p.warnings(context),
                selected: true,
                iconOnly: compact,
                tip: p.warning(d.issues.first),
                key: const Key('crystal-notes')),
          StudioAction(t('归档', 'Archive'), Icons.inventory_2_outlined,
              d.canArchive && !p.busy ? p.archive : null,
              primary: true, key: const Key('crystal-archive')),
          if (d.mode != 'atoms') ...[
            const SizedBox(width: 4),
            tool('rotate', Icons.threesixty, t('旋转', 'Rotate'), label: wide),
            tool('pan', Icons.pan_tool_outlined, t('平移', 'Pan'), label: wide),
            StudioAction(
                t('放大', 'Zoom in'), Icons.add, p.edit(() => d.zoom(-1)),
                iconOnly: true),
            StudioAction(
                t('缩小', 'Zoom out'), Icons.remove, p.edit(() => d.zoom(1)),
                iconOnly: true),
            StudioAction(t('复位', 'Reset camera'), Icons.center_focus_strong,
                p.edit(d.reset),
                iconOnly: true),
            for (var i = 0; i < 3; i++)
              Tooltip(
                  message: t('沿 ${'abc'[i]} 轴', 'Along ${'abc'[i]}'),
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
          ],
          const SizedBox(width: 4),
          tool('select', Icons.ads_click, t('选择', 'Select'), label: wide),
          tool('distance', Icons.straighten, t('距离', 'Distance'), label: true),
          tool('angle', Icons.architecture, t('角度', 'Angle'), label: true),
          tool('dihedral', Icons.unfold_less, t('二面角', 'Torsion'), label: true),
          StudioAction(t('撤销最后一点', 'Undo last pick'), Icons.undo,
              d.picks.isEmpty ? null : p.edit(d.undoPick),
              iconOnly: true, key: const Key('crystal-undo')),
          StudioAction(t('保留测量', 'Pin path'), Icons.push_pin_outlined,
              d.canPin ? p.edit(d.pin) : null,
              iconOnly: !wide, key: const Key('crystal-pin')),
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
            builder: (context, b) => MouseRegion(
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
                            showCell: d.cell,
                            showAxes: d.axes,
                            onPick: p.enabled ? d.pick : null,
                            onDrag: p.enabled
                                ? (x, y) =>
                                    d.drag(x, y, b.maxWidth, b.maxHeight)
                                : null,
                            onWheel: p.enabled ? d.zoom : null,
                            onReset: p.edit(d.reset)))))));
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
                  Wrap(spacing: 12, children: [
                    if (d.metrics.isNotEmpty)
                      SelectableText(_mainMetric(d.metrics),
                          style: _mono.copyWith(
                              color: c.primary, fontWeight: FontWeight.w700)),
                    Text(p.guide, style: _mono),
                  ]),
                ])),
            StudioAction('${d.paths.length}', Icons.bookmarks_outlined,
                () => p.review(context),
                tip: t('保留的测量与对象属性', 'Saved paths & object properties')),
          ]),
          if (d.issues.isNotEmpty)
            InkWell(
                onTap: () => p.warnings(context),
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
