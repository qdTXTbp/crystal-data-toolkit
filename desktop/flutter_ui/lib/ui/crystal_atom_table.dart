import 'package:flutter/material.dart';
import 'crystal_measure.dart';
import 'mol3d.dart';

/// One virtualised list for studio sites, quick edits and the detached ruler.
/// Row identity always comes from the unfiltered, unprojected model. An image
/// has its own selection index but inherits the original site's chemistry.
class CrystalAtomTable extends StatefulWidget {
  const CrystalAtomTable({
    super.key,
    required this.model,
    required this.sites,
    required this.order,
    required this.onPick,
    required this.english,
    this.highlighted = const {},
    this.symmetry,
    this.images = false,
    this.molecule = false,
  });

  final StructGeometry model;
  final List sites;
  final List<int> order;
  final Set<int> highlighted;
  final ValueChanged<int>? onPick;
  final bool english, images, molecule;
  final String Function(int)? symmetry;

  @override
  State<CrystalAtomTable> createState() => _CrystalAtomTableState();
}

class _CrystalAtomTableState extends State<CrystalAtomTable> {
  final vertical = ScrollController(), horizontal = ScrollController();
  final search = TextEditingController();
  final shared = <int, List<int>>{}, mixed = <int>{};
  final connected = <int, List<int>>{};
  final translated = <int>{};
  List<int>? filtered;
  int group = 0;

  String t(String zh, String en) => widget.english ? en : zh;
  int get count =>
      widget.images ? widget.model.pointCount : widget.model.atoms.length;
  PeriodicSite? image(int i) =>
      widget.model.isImage(i) ? widget.model.imageAt(i) : null;
  Map site(int i) {
    final source = image(i)?.source ?? i;
    return source < widget.sites.length && widget.sites[source] is Map
        ? widget.sites[source] as Map
        : const {};
  }

  List? shift(int i, Map a) =>
      image(i)?.shift ?? (a['shift'] is List ? a['shift'] as List : null);
  String label(int i, Map a) => widget.molecule
      ? '${widget.model.pointAt(i).element}${i + 1}'
      : (a['label'] ?? widget.model.pointAt(i).element).toString();
  List alternatives(Map a) =>
      a['alternatives'] is List ? a['alternatives'] as List : const [];

  @override
  void initState() {
    super.initState();
    _index();
    _follow();
  }

  void _follow() {
    final index = widget.highlighted.firstOrNull ?? widget.order.lastOrNull;
    if (index == null) return;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted || !vertical.hasClients || index >= count ||
          index != (widget.highlighted.firstOrNull ?? widget.order.lastOrNull)) return;
      final row = filtered?.indexOf(index) ?? index;
      // Retain the user's explicit filter and never move the row being clicked.
      if (row < 0) return;
      final top = row * 35.0;
      final p = vertical.position;
      if (top >= p.pixels && top + 35 <= p.pixels + p.viewportDimension) return;
      vertical.jumpTo((top - 70).clamp(0.0, p.maxScrollExtent));
    });
  }

  @override
  void didUpdateWidget(CrystalAtomTable oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.model != oldWidget.model ||
        widget.images != oldWidget.images ||
        widget.molecule != oldWidget.molecule ||
        !identical(widget.sites, oldWidget.sites)) {
      _index();
      _filter();
      _follow();
    } else if (widget.order.lastOrNull != oldWidget.order.lastOrNull ||
        widget.highlighted.firstOrNull != oldWidget.highlighted.firstOrNull) {
      _follow();
    }
  }

  void _index() {
    // Match the six fractional decimal places in the CIF reader's shared-site
    // warning. Never merge rows on a screen-space collision.
    shared.clear();
    mixed.clear();
    translated.clear();
    connected.clear();
    if (widget.molecule) {
      for (final bond in widget.model.bonds) {
        (connected[bond.i] ??= []).add(bond.j);
        (connected[bond.j] ??= []).add(bond.i);
      }
      group = 0;
      return;
    }
    final positions = <(int, int, int), List<int>>{};
    for (var i = 0; i < count; i++) {
      final a = site(i);
      final frac = image(i)?.fraction ?? a['frac'];
      if (frac is List &&
          frac.length == 3 &&
          frac.every((x) => x is num && x.isFinite)) {
        int key(int k) => ((frac[k] as num) * 1e6).round();
        (positions[(key(0), key(1), key(2))] ??= []).add(i);
      }
      if (alternatives(a).isNotEmpty) mixed.add(i);
      if (shift(i, a)?.any((v) => v != 0) == true) translated.add(i);
    }
    for (final rows in positions.values.where((v) => v.length > 1)) {
      for (final i in rows) {
        shared[i] = rows;
        mixed.add(i);
      }
    }
    if ((group == 1 && translated.isEmpty) || (group == 2 && mixed.isEmpty))
      group = 0;
  }

  void _filter() {
    final q = search.text.trim().toLowerCase();
    final number = q.startsWith('#') ? int.tryParse(q.substring(1)) : null;
    final rows = group == 1
        ? translated
        : group == 2
            ? mixed
            : null;
    bool matches(int i) {
      if (rows != null && !rows.contains(i)) return false;
      if (q.isEmpty) return true;
      if (number != null) return i + 1 == number;
      final a = site(i);
      final delta =
          shift(i, a) ?? (translated.isEmpty ? null : const [0, 0, 0]);
      return label(i, a).toLowerCase().contains(q) ||
          widget.model.pointAt(i).element.toLowerCase().contains(q) ||
          (delta != null && '[${delta.join(' ')}]'.contains(q)) ||
          alternatives(a).any((v) =>
              v is List &&
              v.isNotEmpty &&
              v.first.toString().toLowerCase().contains(q));
    }

    filtered = rows == null && q.isEmpty
        ? null
        : [
            for (var i = 0; i < count; i++)
              if (matches(i)) i,
          ];
    if (vertical.hasClients && vertical.offset != 0) vertical.jumpTo(0);
  }

  @override
  void dispose() {
    search.dispose();
    vertical.dispose();
    horizontal.dispose();
    super.dispose();
  }

  String number(Object? value) => value is num
      ? value
          .toStringAsFixed(6)
          .replaceFirst(RegExp(r'\.?0+$'), '')
          .replaceFirst(RegExp(r'^-0$'), '0')
      : value?.toString() ?? '—';

  @override
  Widget build(BuildContext context) {
    final c = Theme.of(context).colorScheme;
    final studio = widget.symmetry != null;
    // Quick structures are centred on the atom centroid. Restore the cell
    // origin before displaying Cartesian coordinates. The studio already
    // supplies absolute positions and uses the same zero corner.
    final corners = widget.model.cell?.corners;
    final origin = widget.molecule
        ? const [0.0, 0.0, 0.0]
        : corners?.length == 8 ? corners!.first : null;
    final cols = [
      ('#', 91.0),
      (t('标签', 'Label'), 101.0),
      (t('元素', 'Element'), 70.0),
      if (translated.isNotEmpty) (t('平移', 'Shift'), 90.0),
      if (widget.images) (t('原位点 #', 'Source #'), 90.0),
      if (mixed.isNotEmpty) (t('重合 / 混占', 'Overlap / Mix'), 155.0),
      if (!widget.molecule) ...[
        (t('占位率', 'Occ.'), 87.0),
        (t('分数坐标', 'Fractional coordinates'), 250.0),
      ],
      ('X (Å)', 100.0),
      ('Y (Å)', 100.0),
      ('Z (Å)', 100.0),
      if (widget.molecule)
        (t('成键原子', 'Bonded atoms'), 204.0)
      else ...[
        (t('独立位点', 'CIF site'), 82.0),
        (t('对称操作', 'Symmetry operation'), 210.0),
      ],
      if (studio) (t('深度 (Å)', 'Depth (Å)'), 110.0),
    ];
    final width = cols.fold(0.0, (s, col) => s + col.$2);
    Widget cells(List<Object?> values) => Row(children: [
          for (final (j, v) in values.indexed)
            SizedBox(
                width: cols[j].$2,
                child: Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 6),
                    child: Tooltip(
                        message: '${v ?? '—'}',
                        child: Text('${v ?? '—'}',
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(fontSize: 13, fontFeatures: [
                              FontFeature.tabularFigures()
                            ]))))),
        ]);
    Widget row(BuildContext context, int offset) {
      final i = filtered?[offset] ?? offset;
      final a = site(i), marker = widget.model.pointAt(i);
      final order = widget.order.indexOf(i), replica = image(i);
      final frac = replica?.fraction ?? a['frac'];
      final raw = a['source_values'];
      final occ = raw is List && raw.length > 3 ? raw[3] : a['occupancy'];
      final coincident = shared[i];
      final overlap = [
        if (coincident != null)
          '${t('同位', 'Also')} ${coincident.where((v) => v != i).take(4).map((v) => '#${v + 1}').join(' ')}${coincident.length > 5 ? '…' : ''}',
        for (final alt in alternatives(a))
          '${t('混占', 'Mix')} ${alt is List ? alt.join(' ') : alt}',
      ];
      return Material(
          color: order >= 0
              ? c.primaryContainer
              : widget.highlighted.contains(i)
                  ? c.secondaryContainer
                  : (offset.isEven ? c.surface : c.surfaceContainerLowest),
          child: InkWell(
              onTap: widget.onPick == null ? null : () => widget.onPick!(i),
              key: ValueKey('crystal-row-$i'),
              child: cells([
                order < 0
                    ? i + 1
                    : '${i + 1}  ·  ${studio ? 'ABCD'[order] : order + 1}',
                label(i, a),
                marker.element,
                if (translated.isNotEmpty)
                  '[${shift(i, a)?.join(' ') ?? '0 0 0'}]',
                if (widget.images)
                  replica == null ? '—' : '#${replica.source + 1}',
                if (mixed.isNotEmpty) overlap.join(' · '),
                if (!widget.molecule) ...[
                  occ,
                  frac is List ? frac.map(number).join('   ') : '—',
                ],
                if (origin != null) ...[
                  number(marker.x - origin[0]),
                  number(marker.y - origin[1]),
                  number(marker.z - origin[2]),
                ] else ...[
                  '—',
                  '—',
                  '—'
                ],
                if (widget.molecule)
                  connected[i]?.map((n) => label(n, site(n))).join(' · ') ?? '—'
                else ...[
                  a['source_site'],
                  widget.symmetry?.call(i) ?? a['symmetry_op'],
                ],
                if (studio) number(a['depth']),
              ])));
    }

    final length = filtered?.length ?? count;
    final groups = {
      0: t('全部', 'All'),
      if (translated.isNotEmpty) 1: t('周期像', 'Images'),
      if (mixed.isNotEmpty) 2: t('重合 / 混占', 'Overlap / Mix'),
    };
    return Column(children: [
      Padding(
          padding: const EdgeInsets.all(5),
          child: Row(children: [
            Expanded(
                child: TextField(
                    key: const Key('crystal-row-filter'),
                    controller: search,
                    style: const TextStyle(fontSize: 13),
                    decoration: InputDecoration(
                        border: const OutlineInputBorder(),
                        isDense: true,
                        contentPadding: const EdgeInsets.symmetric(
                            vertical: 9, horizontal: 9),
                        hintText: translated.isEmpty
                            ? t('元素、标签或 #编号', 'Element, label or #number')
                            : t('元素、标签、#编号或 [1 0 0]',
                                'Element, label, #number or [1 0 0]'),
                        prefixIcon: const Icon(Icons.search, size: 17),
                        suffixIcon: search.text.isEmpty
                            ? null
                            : IconButton(
                                icon: const Icon(Icons.close, size: 16),
                                tooltip: t('清除搜索', 'Clear search'),
                                onPressed: () => setState(() {
                                      search.clear();
                                      _filter();
                                    }))),
                    onChanged: (_) => setState(_filter))),
            const SizedBox(width: 8),
            if (groups.length > 1)
              PopupMenuButton<int>(
                  key: const Key('crystal-row-group'),
                  initialValue: group,
                  tooltip: t('筛选位点', 'Filter sites'),
                  itemBuilder: (_) => [
                        for (final e in groups.entries)
                          PopupMenuItem(value: e.key, child: Text(e.value))
                      ],
                  onSelected: (v) => setState(() {
                        group = v;
                        _filter();
                      }),
                  child: Row(children: [
                    Text(groups[group]!, style: const TextStyle(fontSize: 12)),
                    const Icon(Icons.arrow_drop_down, size: 18)
                  ])),
            Text('$length / $count', style: const TextStyle(fontSize: 12)),
          ])),
      Expanded(
          child: length == 0
              ? Center(child: Text(t('没有匹配位点', 'No matching sites')))
              : Scrollbar(
                  controller: horizontal,
                  thumbVisibility: true,
                  notificationPredicate: (n) =>
                      n.metrics.axis == Axis.horizontal,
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
                                    child: cells(
                                        [for (final col in cols) col.$1]))),
                            Expanded(
                                child: ListView.builder(
                                    primary: false,
                                    controller: vertical,
                                    itemExtent: 35,
                                    itemCount: length,
                                    padding: const EdgeInsets.only(bottom: 15),
                                    itemBuilder: row)),
                          ]))))),
    ]);
  }
}

Future<void> showCrystalAtomTable(
  BuildContext context, {
  required StructGeometry model,
  required List sites,
  required bool english,
  required bool images,
  required CrystalMeasure measure,
  required ValueChanged<int> onPick,
  bool molecule = false,
  Set<int> highlighted = const {},
  String? focusLabel,
}) async {
  String t(String zh, String en) => english ? en : zh;
  final visibleImages = images && model.periodic.isNotEmpty;
  final openingOrder = measure.order;
  await showDialog<void>(
      context: context,
      builder: (ctx) => Dialog(
          insetPadding: const EdgeInsets.all(18),
          child: SizedBox(
              width: 1120,
              height: 610,
              child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: ListenableBuilder(
                      listenable: measure,
                      builder: (_, child) => Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              Row(children: [
                                const Icon(Icons.table_rows_outlined, size: 20),
                                const SizedBox(width: 8),
                                Expanded(
                                    child: Text(t('原子表', 'Atom table'),
                                        style: Theme.of(ctx)
                                            .textTheme
                                            .titleMedium)),
                                TextButton(
                                    key: const Key('crystal-row-close'),
                                    onPressed: () => Navigator.pop(ctx),
                                    child: Text(t('返回模型', 'Back to model'))),
                              ]),
                              Text(molecule
                                  ? t('按行选点，再点移除。坐标来自当前三维构象。',
                                      'Click rows to select or remove atoms. Coordinates use the current 3D conformer.')
                                  : t('按行选点，再点移除。重合位点可分别选择，混占组分共用坐标。',
                                      'Click a row to select or remove it. Overlapping sites are separate. Mixed species share one position.'),
                                  style: const TextStyle(fontSize: 12)),
                              if (focusLabel != null && identical(openingOrder, measure.order))
                                Text(focusLabel, style: const TextStyle(fontSize: 12)),
                              if (model.periodic.isNotEmpty)
                                Text(
                                    visibleImages
                                        ? t('周期像仅供测量。平移量按 a、b、c 轴顺序列出。',
                                            'Periodic images are measurement only. Shifts follow a, b, c.')
                                        : t('切换到多面体样式可选周期像。',
                                            'Switch to Polyhedra to pick periodic images.'),
                                    style: const TextStyle(fontSize: 12)),
                              Expanded(
                                  child: CrystalAtomTable(
                                      model: model,
                                      sites: sites,
                                      order: measure.order,
                                      molecule: molecule,
                                      highlighted: identical(openingOrder, measure.order)
                                          ? highlighted : const {},
                                      onPick: onPick,
                                      english: english,
                                      images: visibleImages)),
                              const Divider(),
                              if (measure.order.isNotEmpty)
                                Text(
                                    [
                                      for (final i in measure.order)
                                        '#${i + 1} ${model.pointAt(i).element}${model.isImage(i) ? ' [${model.imageAt(i).shift.join(' ')}]' : ''}'
                                    ].join('  →  '),
                                    style: const TextStyle(
                                        fontSize: 12,
                                        fontWeight: FontWeight.w600)),
                              SelectableText(measure.describe(english),
                                  style: const TextStyle(fontSize: 13)),
                            ],
                          ))))));
}
