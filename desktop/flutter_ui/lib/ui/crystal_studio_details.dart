part of 'crystal_studio_view.dart';

class CrystalStudioInspector extends StatelessWidget {
  const CrystalStudioInspector(this.p, this.info, {super.key});
  final CrystalPanel p;
  final Widget info;
  @override
  Widget build(BuildContext context) => ListenableBuilder(
      listenable: p.d,
      builder: (context, _) => Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [if (p.d.ready) _InspectorBody(p), const Divider(), info]));
}

class _InspectorBody extends StatelessWidget {
  const _InspectorBody(this.p);
  final CrystalPanel p;

  @override
  Widget build(BuildContext context) {
    final d = p.d, t = p.t, s = d.summary;
    final cell = d.geometry!.cell!.parameters;
    final cellRaw = s['cell_raw'];
    final op = d.operation;
    final styles = {
      StructStyle.ballStick: t('球棍', 'Ball and stick'),
      StructStyle.spaceFill: t('空间填充', 'Space filling'),
      StructStyle.wireframe: t('线框', 'Wireframe'),
      if (d.geometry!.polys.isNotEmpty)
        StructStyle.polyhedra: t('配位多面体', 'Polyhedra'),
    };
    final source = d.owner['result'];
    final showHistory = d.historical != null;
    Widget toggle(String name, String caption, bool value,
            {bool enabled = true}) =>
        FilterChip(
            label: Text(caption),
            selected: value,
            visualDensity: VisualDensity.compact,
            onSelected: !enabled || !p.enabled ? null : (_) => d.toggle(name));
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      StudioHeading(t('晶体结构', 'Structure'),
          icon: Icons.view_in_ar, action: Text(p.status, style: _mono)),
      StudioValue(t('空间群', 'Space group'), p.group, copy: true),
      StudioValue('a b c (Å)', _coords(cell.take(3)), copy: true),
      StudioValue('α β γ (°)', _coords(cell.skip(3)), copy: true),
      StudioValue(t('晶胞体积', 'Volume'), '${_num(s['cell_volume'], 4)} Å³',
          copy: true),
      StudioValue(
          t('晶面间距', 'Spacing'), 'd ${d.plane}  ${_num(s['d_spacing'])} Å',
          copy: true),
      StudioValue(t('超胞', 'Supercell'), d.replicas),
      if (d.sliced)
        StudioValue(t('偏移 · 厚度', 'Offset · thickness'),
            '${_num(d.options['offset'])} · ${_num(d.options['thickness'])} Å'),
      if (d.issues.isNotEmpty)
        StudioNotice(p.warning(d.issues.first),
            warning: true,
            action: StudioAction(t('全部提示', 'All notes'), Icons.more_horiz,
                () => p.warnings(context),
                iconOnly: true)),
      if (source != null) ...[
        StudioValue(t('源版本', 'Source version'), source, copy: true),
        if (op == 'crystal_view' || op == 'cell' || op == 'sites')
          StudioNotice(t('三维模型来自此版本绑定的 CIF。原结果的图表可在版本详情中核对。',
              'The model uses the CIF linked to this record. Open archive details for the stored chart or table.')),
        if (p.details != null)
          StudioAction(t('版本详情', 'Archive details'), Icons.description_outlined,
              p.details),
      ],
      if (d.objectKind != null) _ObjectDetails(p),
      if (d.hasMarks || d.guided) ...[
        StudioHeading(t('三维测量', '3D measurements'),
            icon: Icons.straighten,
            action: StudioAction(t('清除当前选点', 'Clear current picks'),
                Icons.clear, d.picks.isEmpty ? null : p.edit(d.clearPicks),
                iconOnly: true)),
        Text(p.guide, style: _mono),
        if (d.measureError != null) StudioNotice(d.measureError!, error: true),
        for (final item in d.metrics.entries)
          StudioValue(item.key, _num(item.value, 6), copy: true),
        for (final (j, i) in d.picks.indexed) _AtomDetails(p, i, j),
        if (d.picks.isNotEmpty)
          Wrap(children: [
            StudioAction(
                t('撤销一步', 'Undo pick'), Icons.undo, p.edit(d.undoPick)),
            StudioAction(t('保留测量', 'Pin path'), Icons.push_pin_outlined,
                d.canPin ? p.edit(d.pin) : null),
          ]),
        if (d.paths.length >= 256)
          StudioNotice(
              t('已保留 256 条测量，请先归档。',
                  '256 paths retained. Archive before adding more.'),
              warning: true),
        if (d.paths.isNotEmpty) ...[
          StudioHeading('${t('保留测量', 'Pinned paths')} · ${d.paths.length}',
              icon: Icons.bookmarks_outlined),
          for (final (index, path) in d.paths.indexed)
            Row(children: [
              Expanded(
                  child: TextButton(
                      onPressed:
                          !d.calculating ? p.edit(() => d.recall(index)) : null,
                      key: ValueKey('crystal-recall-$index'),
                      style:
                          TextButton.styleFrom(alignment: Alignment.centerLeft),
                      child: Text(
                          '${path.map(d.label).join(' → ')}\n${_mainMetric(d.savedMetrics[index])}',
                          style: _mono))),
              StudioAction(t('移除此测量', 'Remove path'),
                  Icons.remove_circle_outline, p.edit(() => d.remove(index)),
                  iconOnly: true),
            ]),
        ],
      ],
      Text(
          t('长度按显示的周期像计算。跨边界测量请先扩胞，再选择相邻像。角顶点为 B，二面角绕 B–C，有向角沿用三维测量窗口。',
              'Lengths use the displayed images. Expand the cell to choose a neighbour across a boundary. The angle is at B. Signed torsion about B–C follows the 3D viewer.'),
          style: _mono),
      if (showHistory) ...[
        StudioHeading(t('原切片测量', 'Original section values'),
            icon: Icons.history),
        if (d.historical!.keys.any((k) => k.contains('A–B–C–D')))
          StudioNotice(
              t('旧切片的二面角与三维窗口采用相反符号。以下保留原记录。',
                  'The legacy section used the opposite torsion sign to the 3D viewer. Original values follow.'),
              warning: true),
        for (final e in d.historical!.entries)
          StudioValue(e.key, _num(e.value, 6), copy: true),
      ],
      StudioHeading(t('显示与视角', 'Display & camera'),
          icon: Icons.visibility_outlined),
      StudioChoice<StructStyle>(
          t('显示样式', 'Style'), d.style, styles, d.chooseStyle,
          enabled: p.enabled),
      Wrap(spacing: 4, children: [
        toggle('cell', t('晶胞', 'Cell'), d.cell),
        toggle('axes', t('晶轴', 'Axes'), d.axes),
        toggle('bonds', t('键', 'Bonds'), d.bonds && d.style.drawBonds,
            enabled: d.style.drawBonds),
      ]),
      ListenableBuilder(
          listenable: d.motion,
          builder: (_, __) => RepaintBoundary(
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                    StudioValue(t('缩放', 'Zoom'), '${_num(d.camera.zoom, 2)} ×'),
                    StudioValue(
                        t('方向', 'Direction'),
                        d.planar
                            ? d.plane
                            : '${_num(d.camera.yaw * 180 / math.pi, 1)}° / ${_num(d.camera.pitch * 180 / math.pi, 1)}°'),
                  ]))),
      Wrap(spacing: 3, runSpacing: 3, children: [
        StudioAction(t('晶面与扩胞', 'Plane & cell'), Icons.grid_view,
            p.edit(() => p.setup(context, d.mode))),
        StudioAction(t('切片', 'Slice'), Icons.layers_outlined,
            p.edit(() => p.setup(context, 'slice'))),
        StudioAction(
            t('结构检查', 'Checks'), Icons.rule, () => p.warnings(context)),
      ]),
      StudioHeading(t('位点与来源', 'Sites & source'), icon: Icons.hub_outlined),
      StudioValue(t('独立位点', 'Source sites'), s['independent']),
      StudioValue(
          t('对称操作', 'Symmetry operations'), (s['operations'] as List).length),
      StudioValue(t('位置 · 位点', 'Positions · sites'),
          '${s['positions']} · ${d.atoms.length}'),
      StudioValue(t('共占位置', 'Shared positions'), s['mixed']),
      StudioValue(t('可见键 · 多面体', 'Bonds · polyhedra'),
          '${d.geometry!.bonds.length} · ${d.geometry!.polys.length}'),
      Text(
          t('按可见原子、阴离子和半径估算连接。边界与切片以外的近邻未计入，多面体和配位数仅供检查。',
              'Visible bonds use anion and radius rules. Boundary or slab neighbours may be missing. Verify polyhedra and coordination independently.'),
          style: _mono),
      if (cellRaw is List)
        StudioValue(t('原始晶胞参数', 'Cell as supplied'), cellRaw.join('  '),
            copy: true),
      StudioValue('CIF · SHA-256', d.digest, copy: true),
      StudioHeading(t('文档', 'Document'), icon: Icons.save_outlined),
      if (d.draftError != null) StudioNotice(d.draftError!, warning: true),
      if (!d.canPersist)
        Text(
            t('当前仅保留内存草稿，请归档后再关闭。',
                'Draft is held in memory. Archive before closing.'),
            style: _mono),
      Wrap(spacing: 4, runSpacing: 4, children: [
        StudioAction(
            t('保存草稿', 'Save draft'),
            Icons.save_outlined,
            d.dirty && d.canPersist && !d.running && d.measureError == null
                ? p.edit(d.saveDraft)
                : null),
        StudioAction(t('另存结果', 'Archive copy'), Icons.inventory_2_outlined,
            d.canArchive && !p.busy ? p.archive : null,
            primary: true),
      ]),
      StudioHeading(t('专业工具', 'More tools'), icon: Icons.science_outlined),
      Wrap(spacing: 3, runSpacing: 4, children: [
        for (final (key, icon, title) in [
          ('crystal', Icons.open_in_new, t('独立三维窗口', '3D window')),
          ('cell', Icons.view_in_ar, t('晶胞数据', 'Cell data')),
          ('sites', Icons.table_chart_outlined, t('独立位点表', 'Source sites')),
          ('lattice', Icons.grid_4x4, t('晶面与晶向', 'Planes & directions')),
          (
            'section',
            Icons.layers_outlined,
            t('切片与配位', 'Section & coordination')
          ),
          (
            'crystal_view',
            Icons.view_comfy_alt_outlined,
            t('晶胞图', 'Cell plot')
          ),
          ('simulate', Icons.graphic_eq, t('模拟衍射', 'Simulate XRD')),
          ('publication', Icons.print_outlined, t('出版排版', 'Publication')),
        ])
          StudioAction(title, icon, p.busy ? null : () => p.command(key)),
      ]),
    ]);
  }
}

class _ObjectDetails extends StatelessWidget {
  const _ObjectDetails(this.p);
  final CrystalPanel p;
  @override
  Widget build(BuildContext context) {
    final d = p.d, t = p.t, kind = d.objectKind, i = d.objectIndex;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      StudioHeading(t('对象属性', 'Object'),
          icon: Icons.account_tree_outlined,
          action: StudioAction(t('取消高亮', 'Clear highlight'), Icons.close,
              p.edit(() => d.focus(null)),
              iconOnly: true)),
      if (kind == 'element') ...[
        StudioValue(t('元素', 'Element'), d.element),
        StudioValue(t('可见位点', 'Visible sites'), d.highlighted.length),
        StudioValue(t('占位之和', 'Occupancy total'),
            _num(d.summary['chemistry'][d.element])),
      ],
      if (kind == 'cell') ...[
        StudioValue(t('基矢长度', 'Cell lengths'),
            '${_coords(d.geometry!.cell!.parameters.take(3))} Å'),
        StudioValue(t('扩胞', 'Supercell'), d.replicas),
      ],
      if (kind == 'bond' && i != null) ...[
        StudioValue(t('端点', 'Ends'), d.highlighted.map(d.label).join(' → ')),
        StudioValue(t('距离', 'Length'), '${_num(d.raw['bonds'][i]['d'], 6)} Å',
            copy: true),
      ],
      if (kind == 'poly' && i != null) ...[
        StudioValue(t('中心', 'Centre'), d.label(d.raw['polys'][i]['centre'])),
        StudioValue(t('可见配位数', 'Visible CN'), d.raw['polys'][i]['cn']),
        StudioValue(
            t('近邻', 'Neighbours'),
            (d.raw['polys'][i]['neighbours'] as List)
                .cast<int>()
                .map(d.label)
                .join(' · '),
            copy: true),
      ],
    ]);
  }
}

class _AtomDetails extends StatelessWidget {
  const _AtomDetails(this.p, this.i, this.order);
  final CrystalPanel p;
  final int i, order;
  @override
  Widget build(BuildContext context) {
    final t = p.t, d = p.d, a = d.atom(i);
    final raw = a['source_values'] as List;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      StudioHeading(
          '${order + 1} ${'ABCD'[order]} · ${d.label(i)}${order == 1 && d.picks.length >= 3 ? t(' · 顶点', ' · vertex') : ''}'),
      StudioValue(t('元素 · 独立位点', 'Element · site'),
          '${a['element']} · #${a['source_site']}'),
      StudioValue(t('原分数坐标', 'Source fraction'), raw.take(3).join('   '),
          copy: true),
      StudioValue(t('占位原值', 'Occupancy'), raw[3] ?? t('未标注', 'Unknown'),
          copy: true),
      StudioValue(
          t('对称操作', 'Symmetry'), '#${a['symmetry_op']}   ${d.symmetry(i)}',
          copy: true),
      StudioValue(t('晶胞偏移', 'Image shift'), '[${d.shift(i)}]', copy: true),
      StudioValue(t('当前分数坐标', 'Image fraction'), _coords(a['frac'], 6),
          copy: true),
      StudioValue('XYZ (Å)', _coords([a['x'], a['y'], a['z']], 6), copy: true),
      StudioValue(t('法向深度', 'Depth'), '${_num(a['depth'], 6)} Å', copy: true),
    ]);
  }
}

class _Warnings extends StatelessWidget {
  const _Warnings(this.p);
  final CrystalPanel p;
  @override
  Widget build(BuildContext context) {
    final d = p.d, t = p.t, s = d.summary;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      for (final key in d.issues)
        Padding(
            padding: const EdgeInsets.only(bottom: 5),
            child: StudioNotice(p.warning(key), warning: true)),
      StudioValue(t('空间群', 'Space group'), p.group),
      StudioValue(t('可见位置', 'Visible positions'), s['positions']),
      StudioValue(t('共占', 'Shared'), s['mixed']),
      StudioValue(
          t('最大占位和', 'Max. occupancy sum'), _num(s['max_occupancy'], 7)),
      StudioValue(t('部分占位', 'Partial'), s['partial']),
      StudioValue(t('越界占位', 'Out of range'), s['invalid']),
      StudioValue(t('占位未知', 'Unknown occupancy'), s['missing']),
      StudioHeading(t('当前范围的位点数与占位和', 'Visible sites and occupancy totals')),
      for (final e in (s['counts'] as Map).entries)
        StudioValue(e.key, '${e.value}  ·  ${_num(s['chemistry'][e.key], 7)}',
            copy: true),
      Text(t('共占按显示晶胞分数坐标保留 6 位小数分组。仅累加有效且已知的占位。扩胞边界和切片外的邻位不会自动连键。',
          'Shared sites are grouped by image fractions rounded to six decimals. Only known valid occupancies are summed. Connections exclude neighbours outside the displayed volume.')),
      if ((s['warnings'] as List).isNotEmpty) ...[
        StudioHeading(t('CIF 读取提示', 'CIF reader notes')),
        SelectableText((s['warnings'] as List).join('\n'), style: _mono),
      ],
      StudioHeading(t('使用的对称操作', 'Symmetry operations used')),
      for (final (i, op) in (s['operations'] as List).indexed)
        StudioValue('#${i + 1}', op, copy: true),
    ]);
  }
}

class _ObjectTree extends StatefulWidget {
  const _ObjectTree(this.p);
  final CrystalPanel p;
  @override
  State<_ObjectTree> createState() => _ObjectTreeState();
}

class _ObjectTreeState extends State<_ObjectTree> {
  String? expanded = 'element';
  final controller = ScrollController();
  @override
  void dispose() {
    controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final p = widget.p, t = p.t, d = p.d;
    final c = Theme.of(context).colorScheme;
    final symbols = (d.summary['counts'] as Map).keys.cast<String>().toList()
      ..sort();
    final items = [
      (
        'element',
        Icons.scatter_plot_outlined,
        t('元素', 'Elements'),
        symbols.length
      ),
      ('site', Icons.adjust, t('位点', 'Sites'), d.atoms.length),
      (
        'bond',
        Icons.linear_scale,
        t('键', 'Bonds'),
        (d.raw['bonds'] as List).length
      ),
      (
        'poly',
        Icons.change_history,
        t('多面体', 'Polyhedra'),
        (d.raw['polys'] as List).length
      ),
    ];
    final selected = items.where((e) => e.$1 == expanded).firstOrNull;
    Widget row(Widget icon, String title, bool active, VoidCallback? hit,
            {Key? key}) =>
        Material(
            color: active ? c.primaryContainer : Colors.transparent,
            child: InkWell(
                key: key,
                onTap: hit,
                child: Padding(
                    padding: const EdgeInsets.fromLTRB(8, 5, 5, 5),
                    child: Row(children: [
                      SizedBox(width: 20, child: icon),
                      const SizedBox(width: 6),
                      Expanded(
                          child: Tooltip(
                              message: title,
                              child: Text(title,
                                  style: _mono.copyWith(
                                      color: active
                                          ? c.onPrimaryContainer
                                          : hit == null
                                              ? c.onSurfaceVariant
                                              : c.onSurface),
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis))),
                    ]))));
    Widget line(int i) {
      final selected = d.objectKind == expanded && d.objectIndex == i;
      switch (expanded) {
        case 'site':
          final mark = d.picks.indexOf(i);
          return row(
              mark >= 0
                  ? Text('ABCD'[mark])
                  : Icon(Icons.circle,
                      size: 12, color: Color(d.geometry!.atoms[i].color)),
              d.label(i),
              mark >= 0 || d.highlighted.contains(i),
              p.edit(() => d.pick(i)),
              key: ValueKey('crystal-site-$i'));
        case 'bond':
          final b = d.raw['bonds'][i];
          return row(
              const Icon(Icons.horizontal_rule, size: 15),
              '${d.label(b['i'])} – ${d.label(b['j'])}',
              selected,
              p.edit(() => d.focus('bond', index: i)),
              key: ValueKey('crystal-bond-$i'));
        case 'poly':
          final poly = d.raw['polys'][i];
          return row(
              const Icon(Icons.change_history, size: 15),
              '${d.label(poly['centre'])}  CN ${poly['cn']}',
              selected, p.edit(() {
            d.chooseStyle(StructStyle.polyhedra);
            d.focus('poly', index: i);
          }), key: ValueKey('crystal-poly-$i'));
        default:
          final el = symbols[i],
              a = d.geometry!.atoms.firstWhere((a) => a.element == el);
          return row(
              Icon(Icons.circle, size: 15, color: Color(a.color)),
              '$el   ${d.summary['counts'][el]}',
              el == d.element,
              p.edit(() => d.focus(el == d.element ? null : 'element',
                  symbol: el == d.element ? null : el)),
              key: ValueKey('crystal-element-$el'));
      }
    }

    final headers = [
      row(
          const Icon(Icons.view_in_ar_outlined, size: 17),
          '${t('晶胞', 'Cell')}  ${d.replicas}',
          d.objectKind == 'cell',
          p.edit(() => d.focus('cell'))),
      for (final (key, icon, label, n) in items)
        row(
            Icon(icon, size: 16),
            '$label  $n',
            key == expanded,
            n == 0
                ? null
                : () {
                    setState(() => expanded = key);
                    if (controller.hasClients) controller.jumpTo(0);
                  },
            key: ValueKey('crystal-category-$key')),
    ];
    return LayoutBuilder(builder: (context, b) {
      // Avoid eagerly building a large supercell. Keep the category chooser
      // accessible even in a short split view.
      if (b.maxHeight < 255) {
        return ListView.builder(
            primary: false,
            controller: controller,
            itemCount: headers.length + (selected?.$4 ?? 0),
            itemBuilder: (ctx, i) =>
                i < headers.length ? headers[i] : line(i - headers.length));
      }
      return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        ConstrainedBox(
            constraints: BoxConstraints(maxHeight: b.maxHeight * .62),
            child: SingleChildScrollView(
                primary: false, child: Column(children: headers))),
        const Divider(height: 1),
        Expanded(
            child: ListView.builder(
                primary: false,
                controller: controller,
                itemCount: selected?.$4 ?? 0,
                itemBuilder: (ctx, i) => line(i))),
      ]);
    });
  }
}

class _AtomTable extends StatefulWidget {
  const _AtomTable(this.p);
  final CrystalPanel p;
  @override
  State<_AtomTable> createState() => _AtomTableState();
}

class _AtomTableState extends State<_AtomTable> {
  final vertical = ScrollController(), horizontal = ScrollController();
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted || !vertical.hasClients) return;
      final d = widget.p.d;
      if (d.picks.isNotEmpty)
        vertical.jumpTo(((d.picks.last - 2) * 35.0)
            .clamp(0.0, vertical.position.maxScrollExtent));
    });
  }

  @override
  void dispose() {
    vertical.dispose();
    horizontal.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final p = widget.p, t = p.t, d = p.d;
    final c = Theme.of(context).colorScheme;
    final columns = [
      ('#', 85.0),
      (t('标签', 'Label'), 110.0),
      (t('元素', 'Element'), 65.0),
      (t('占位', 'Occ.'), 85.0),
      (t('平移', 'Image'), 80.0),
      ('X (Å)', 100.0),
      ('Y (Å)', 100.0),
      ('Z (Å)', 100.0),
      (t('分数坐标', 'Fractional coordinates'), 230.0),
      (t('位点', 'Site'), 64.0),
      (t('对称操作', 'Symmetry operation'), 210.0),
      (t('深度 (Å)', 'Depth (Å)'), 110.0),
    ];
    final width = columns.fold(0.0, (s, col) => s + col.$2);
    Widget cells(List<Object?> values) => Row(children: [
          for (final (j, v) in values.indexed)
            SizedBox(
                width: columns[j].$2,
                child: Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 6),
                    child: Tooltip(
                        message: '$v',
                        child: Text('$v',
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: _mono)))),
        ]);
    return Scrollbar(
        controller: horizontal,
        thumbVisibility: true,
        notificationPredicate: (n) => n.metrics.axis == Axis.horizontal,
        child: SingleChildScrollView(
            controller: horizontal,
            scrollDirection: Axis.horizontal,
            child: SizedBox(
                width: width,
                child: Column(children: [
                  ColoredBox(
                      color: c.surfaceContainerHigh,
                      child: SizedBox(
                          height: 35,
                          child: cells([for (final col in columns) col.$1]))),
                  Expanded(
                      child: ListView.builder(
                          primary: false,
                          controller: vertical,
                          itemExtent: 35,
                          itemCount: d.atoms.length,
                          padding: const EdgeInsets.only(bottom: 15),
                          itemBuilder: (ctx, i) {
                            final a = d.atom(i);
                            final index = d.picks.indexOf(i);
                            return Material(
                                color: index >= 0
                                    ? c.primaryContainer
                                    : d.highlighted.contains(i)
                                        ? c.secondaryContainer
                                        : (i.isEven
                                            ? c.surface
                                            : c.surfaceContainerLowest),
                                child: InkWell(
                                    onTap: p.edit(() => d.pick(i)),
                                    key: ValueKey('crystal-row-$i'),
                                    child: cells([
                                      if (index < 0)
                                        i + 1
                                      else
                                        '${i + 1}  ·  ${'ABCD'[index]}',
                                      a['label'],
                                      a['element'],
                                      a['source_values'][3] ?? '—',
                                      d.shift(i),
                                      for (final axis in ['x', 'y', 'z'])
                                        _num(a[axis], 6),
                                      _coords(a['frac'], 6),
                                      a['source_site'],
                                      d.symmetry(i),
                                      _num(a['depth'], 6),
                                    ])));
                          })),
                ]))));
  }
}
