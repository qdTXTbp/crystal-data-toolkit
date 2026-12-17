part of 'sheet_plot.dart';

// Require an explicit X quantity. Equal units alone do not make a Raman
// shift and an infrared wavenumber interchangeable. Preserve SI letter case.
String sheetAxisUnit(String raw) => RegExp(r'[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]', unicode: true).hasMatch(raw)
    ? ''
    : raw.trim().replaceAll('µ', 'μ').replaceAll('⁻¹', '-1').replaceAll('−', '-');

const quantityRoles = {'X', 'Y', '右Y'};

String? sheetQuantityIssue(String raw) {
  if (RegExp(r'[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]', unicode: true).hasMatch(raw)) {
    return '物理量不能含换行、制表符或其他控制字符。';
  }
  if (raw.trim().runes.length > 48) return '物理量最多 48 个字符。';
  return null;
}

/// Explicit metadata has priority. An ambiguous explicit label must not
/// silently fall through to a coincidentally matching source header.
String sheetQuantity(Map column, String? heading) {
  if (!quantityRoles.contains(column['role'])) return '';
  final explicit = column['quantity'] ?? '';
  if (explicit is! String || sheetQuantityIssue(explicit) != null) return '';
  final unit = sheetAxisUnit(column['unit'] ?? '');
  var title = sheetAxisUnit(explicit.trim().isEmpty ? heading ?? '' : explicit);
  final suffix = RegExp(r'(?:\(([^()]*)\)|（([^（）]*)）|\[([^\[\]]*)\])$')
      .firstMatch(title);
  if (suffix != null) {
    final label = (suffix[1] ?? suffix[2] ?? suffix[3]!).trim();
    if (label.isEmpty || label != unit) return '';
    title = title.substring(0, suffix.start).trim();
  }
  if (title.isEmpty ||
      title == unit ||
      RegExp(r'^(?:[xy]轴?|axis|col(?:umn)?\s*\d+|c\d+|[横纵]坐标|数据|数值|列\d+)$',
              caseSensitive: false)
          .hasMatch(title) ||
      RegExp(r'^[+-]?(?:inf(?:inity)?|nan)$', caseSensitive: false).hasMatch(title) ||
      double.tryParse(title.replaceAll(RegExp(r'(?<=\d)_(?=\d)'), '')) != null) {
    return '';
  }
  return switch (title.toLowerCase()) {
    'raman shift' || '拉曼位移' => '拉曼位移',
    'wavenumber' || 'ir wavenumber' || '红外波数' || '波数' => '波数',
    'wavelength' || '波长' => '波长',
    '2theta' || '2θ' => '2θ',
    'temperature' || '温度' => '温度',
    'intensity' || '强度' => '强度',
    'absorbance' || '吸光度' => '吸光度',
    'transmittance' || '透过率' => '透过率',
    'reflectance' || '反射率' => '反射率',
    _ => title
  };
}

class _ComparisonSheet {
  _ComparisonSheet(this.rows, this.columns, this.header, this.draft, this.cell);
  final List<List<String>> rows;
  final List<Map<String, dynamic>> columns;
  final bool header, draft;
  (int, int) cell;
  final key = GlobalKey<_SheetPlotState>();
  _SheetPlotState? get plot => key.currentState;
  int get x => columns.indexWhere((c) => c['role'] == 'X');
  String get unit => sheetAxisUnit(columns[x]['unit'] ?? '');
  String get quantity => sheetQuantity(columns[x], header ? rows.first[x] : null);
  Rect? previous;
  // Intersect the visible domain with actual data, even for a manually
  // enlarged publication frame. No synthetic endpoints or resampling.
  (double, double) extent() {
    final p = plot!;
    double lo = double.infinity, hi = -lo;
    for (final trace in p.traces) {
      for (final v in trace.points.values) {
        if (!p.includes(p.full!, v)) continue;
        lo = math.min(lo, v.dx);
        hi = math.max(hi, v.dx);
      }
    }
    return (lo, hi);
  }

  void display(Rect frame) {
    final p = plot!;
    p.setComparedFrame(frame);
  }

  int closest(_Trace trace, double target) {
    final p = plot!;
    int nearest = -1;
    final index = x;
    double distance = double.infinity,
        start = double.infinity,
        end = double.negativeInfinity;
    for (final entry in trace.points.entries) {
      final point = entry.value;
      if (!p.includes(p.full!, point)) continue;
      start = math.min(start, point.dx);
      end = math.max(end, point.dx);
      if (point.dx < p.view!.left || point.dx > p.view!.right) continue;
      final d = (double.parse(rows[entry.key][index]) - target).abs();
      if (d < distance) {
        distance = d;
        nearest = entry.key;
      }
    }
    // A different curve on this same sheet may have a wider range. Never
    // infer coverage from that curve or substitute the closest endpoint.
    final position = p.xAxis.position(target);
    return position < start || position > end ? -1 : nearest;
  }
}

class SheetCompareDialog extends StatefulWidget {
  const SheetCompareDialog(
      {super.key,
      required this.api,
      required this.project,
      required this.source,
      required this.tables,
      this.pinned,
      required this.rows,
      required this.columns,
      required this.header,
      required this.draft,
      required this.initialCell});
  final Api api;
  final String project;
  final Map source;
  final List<Map> tables;
  final String? pinned;
  final List<List<String>> rows;
  final List<Map<String, dynamic>> columns;
  final bool header, draft;
  final (int, int) initialCell;
  @override
  State<SheetCompareDialog> createState() => _SheetCompareState();
}

class _SheetCompareState extends State<SheetCompareDialog> {
  late final main = _ComparisonSheet(widget.rows, widget.columns, widget.header,
      widget.draft, widget.initialCell);
  late Map asset;
  _ComparisonSheet? other;
  int generation = 0;
  bool linked = false;
  String error = '', issue = '', match = '';
  double lo = 0, hi = 0;

  @override
  void initState() {
    super.initState();
    load(widget.tables.where((e) => e['id'] == widget.pinned).firstOrNull ??
        widget.tables.first);
  }

  Future<void> load(Map table) async {
    final token = ++generation;
    if (linked) toggle(false);
    setState(() {
      asset = table;
      other = null;
      error = issue = match = '';
    });
    try {
      if (table['id'] == widget.source['id'] || table['kind'] != 'table') {
        throw const FormatException('请选择独立数据表。');
      }
      final transfer = SheetTransfer((action, extra) async {
        if (!mounted || token != generation)
          throw const FormatException('已切换参考表。');
        return widget.api.postJson('/api/desktop/tables', {
          'project': widget.project,
          'asset': table['id'],
          'action': action,
          ...extra
        });
      }, (_) {});
      final reply = await transfer.open();
      if (!mounted || token != generation) return;
      if (reply['sha256'] != table['sha256'] || table['sha256'] == null)
        throw const FormatException('参考表原件校验不一致。');
      final draft = reply['draft'] as Map?;
      final metadata = draft ?? reply['sheet'];
      if (metadata == null)
        throw const FormatException('请先在参考表设置 X 和 Y 列并保存或暂存。');
      final rows = (draft ?? reply)['rows'] as List<List<String>>;
      final cols = [
        for (final c in metadata['columns']) Map<String, dynamic>.from(c)
      ];
      if (rows.isEmpty || rows.any((row) => row.length != cols.length))
        throw const FormatException('参考表列数不一致。');
      if (cols.indexed.any((e) =>
          metadata['issues']?['${e.$1}'] != null &&
          const {'X', 'Y', '右Y', '误差'}.contains(e.$2['role']))) {
        throw const FormatException('参考表坐标或误差待重算。');
      }
      final header = metadata['header'] == true;
      final ref = _ComparisonSheet(rows, cols, header, draft != null,
          (header ? 1 : 0, cols.indexWhere((c) => c['role'] == 'Y')));
      setState(() {
        other = ref;
        issue = '正在核对坐标…';
      });
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (!mounted || generation != token) return;
        setState(() => issue = validateAxes(ref));
      });
    } catch (e) {
      if (mounted && token == generation) setState(() => error = e.toString());
    }
  }

  String validateAxes(_ComparisonSheet ref) {
    final a = main.plot, b = ref.plot;
    if (a?.full == null || b?.full == null) return '请先按图内提示修正数据表。';
    if (a!.marks.gap != null || b!.marks.gap != null) return 'X 断轴不参与同步。';
    if (main.unit.isEmpty || ref.unit.isEmpty || main.unit != ref.unit)
      return 'X 单位缺失或不一致，未换算单位。';
    if (main.quantity.isEmpty ||
        ref.quantity.isEmpty ||
        main.quantity != ref.quantity) return 'X 物理量缺失或不一致，请在两表的「列物理量」中明确填写并核对表头单位。';
    if (a.xAxis.log != b.xAxis.log || a.xAxis.reverse != b.xAxis.reverse)
      return 'X 对数刻度或方向不同。';
    final first = main.extent(), second = ref.extent();
    lo = math.max(first.$1, second.$1);
    hi = math.min(first.$2, second.$2);
    if (hi <= lo || hi - lo < math.max(a.full!.width, b.full!.width) * 1e-8)
      return '两表没有足够的 X 重叠范围。';
    return '';
  }

  Rect align(Rect base, double left, double right) =>
      Rect.fromLTRB(left, base.top, right, base.bottom);
  void toggle(bool enable) {
    final ref = other!;
    setState(() {
      linked = enable;
      match = '';
      for (final side in [main, ref]) {
        final current = side.plot!.view!;
        if (linked) {
          side.previous = current;
          side.display(align(current, lo, hi));
        } else {
          final old = side.previous!;
          side.display(align(current, old.left, old.right));
        }
      }
    });
  }

  void frame(_ComparisonSheet source, Rect next, bool reset) {
    if (!linked) {
      source.display(next);
      return;
    }
    final peer = source == main ? other! : main;
    final width = reset ? hi - lo : math.min(hi - lo, next.width);
    if (width <
        math.max(main.plot!.full!.width, other!.plot!.full!.width) * 1e-8)
      return;
    final left = next.left.clamp(lo, math.max(lo, hi - width)).toDouble();
    final right = width == hi - lo ? hi : math.min(hi, left + width);
    if (right <= left) return;
    if (match.isNotEmpty) setState(() => match = '');
    source.display(align(next, left, right));
    peer.display(align(peer.plot!.view!, left, right));
  }

  void pick(_ComparisonSheet source, int i, int j) {
    setState(() {
      source.cell = (i, j);
      if (!linked) return;
      final peer = source == main ? other! : main;
      final target = peer.plot!.selectedTrace ?? peer.plot!.traces.first;
      final value = i < 0 || i >= source.rows.length || source.header && i == 0
          ? null
          : double.tryParse(source.rows[i][source.x]);
      final point = source.plot!.traces
          .where((t) => t.column == j)
          .firstOrNull
          ?.points[i];
      final row = point == null ||
              value == null ||
              point.dx < source.plot!.view!.left ||
              point.dx > source.plot!.view!.right
          ? -1
          : peer.closest(target, value);
      peer.cell = (row, target.column);
      if (row < 0) {
        match = '当前曲线在视野内没有可匹配的实测点。';
        return;
      }
      final diff = double.parse(peer.rows[row][peer.x]) - value!;
      match =
          '最近实测点 · ${peer == main ? "主表" : "参考表"} − 点选表 ΔX ${diff.toStringAsPrecision(6)} ${peer.unit}';
    });
  }

  Widget panel(_ComparisonSheet side, String label) {
    int column = side.cell.$2;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Text(
          '${side.x < 0 ? "" : "${side.quantity.isEmpty ? "X 未标注" : side.quantity} (${side.unit}) · "}${side.draft ? "草稿快照" : "原件"} · $label',
          style: Theme.of(context).textTheme.titleSmall,
          maxLines: 1,
          overflow: TextOverflow.ellipsis),
      Expanded(
          child: SheetPlot(
              key: side.key,
              rows: side.rows,
              columns: side.columns,
              header: side.header,
              selected: side.cell.$1,
              selectedColumn: side.cell.$2,
              pickColumn: (j) => column = j,
              pick: (i) => pick(side, i, column),
              onFrame: (rect, reset) => frame(side, rect, reset)))
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final ref = other;
    String title(Map a) => '${a["name"]} · ${a["id"]}';
    String status = issue.isNotEmpty
        ? issue
        : ref == null
            ? '仅读取快照'
            : linked
                ? '${main.quantity} (${main.unit}) · 仅同步重叠区间，Y 独立。$match'
                : '独立视野 · 同步前请确认两表 X 物理量及实验条件可比。';
    return Dialog(
        insetPadding: const EdgeInsets.all(16),
        child: Padding(
            padding: const EdgeInsets.all(16),
            child: LayoutBuilder(builder: (ctx, box) {
              final stacked = box.maxWidth < 760;
              return SingleChildScrollView(
                  child: SizedBox(
                      height: math.max(box.maxHeight, stacked ? 610 : 400),
                      child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            Row(children: [
                              const Text('跨表对照  '),
                              Expanded(
                                  child: DropdownButton<String>(
                                      isExpanded: true,
                                      value: asset['id'],
                                      items: [
                                        for (final a in widget.tables)
                                          DropdownMenuItem<String>(
                                              value: a['id'],
                                              child: Text(
                                                  '${a["id"] == widget.pinned ? "固定 · " : ""}${title(a)}',
                                                  overflow:
                                                      TextOverflow.ellipsis))
                                      ],
                                      onChanged: (id) {
                                        if (id != null && id != asset['id'])
                                          load(widget.tables.firstWhere(
                                              (a) => a['id'] == id));
                                      })),
                              IconButton(
                                  tooltip: '关闭对照',
                                  onPressed: () => Navigator.pop(context),
                                  icon: const Icon(Icons.close))
                            ]),
                            Wrap(
                                crossAxisAlignment: WrapCrossAlignment.center,
                                children: [
                                  FilterChip(
                                      label: const Text('同步 X'),
                                      selected: linked,
                                      onSelected:
                                          ref == null || issue.isNotEmpty
                                              ? null
                                              : toggle),
                                  TextButton(
                                      onPressed: ref == null ||
                                              main.plot?.full == null ||
                                              ref.plot?.full == null
                                          ? null
                                          : () {
                                              for (final side in [main, ref])
                                                frame(side, side.plot!.full!,
                                                    true);
                                            },
                                      child: const Text('复位双图')),
                                  TextButton(
                                      onPressed: main.cell.$1 < 0 ||
                                              main.cell.$1 >= main.rows.length
                                          ? null
                                          : () =>
                                              Navigator.pop(context, main.cell),
                                      child: const Text('定位到主表'))
                                ]),
                            Tooltip(
                                message: status,
                                child: Text(status,
                                    key: const Key('sheet-sync-status'),
                                    maxLines: 2,
                                    overflow: TextOverflow.ellipsis)),
                            Expanded(
                                child: Flex(
                                    direction: stacked
                                        ? Axis.vertical
                                        : Axis.horizontal,
                                    children: [
                                  Expanded(
                                      child: panel(main,
                                          '主表 · ${title(widget.source)}')),
                                  if (stacked)
                                    const Divider()
                                  else
                                    const VerticalDivider(),
                                  Expanded(
                                      child: ref == null
                                          ? Center(
                                              child: error.isEmpty
                                                  ? const LinearProgressIndicator()
                                                  : Text(error))
                                          : panel(ref, '参考表 · ${title(asset)}'))
                                ]))
                          ])));
            })));
  }
}
