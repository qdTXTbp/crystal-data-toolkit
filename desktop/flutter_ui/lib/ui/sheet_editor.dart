import 'dart:async';
import 'dart:convert' show jsonEncode;
import 'dart:math' as math;
import 'sheet_grid.dart';
import 'research_picker.dart';
import 'sheet_clipboard.dart';
import 'sheet_conversion.dart';
import 'sheet_conversion_dialog.dart';
import 'sheet_issues.dart';
import 'sheet_range.dart';
import 'sheet_uncertainty.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../api.dart';
import 'sheet_plot.dart';
import 'sheet_frame.dart';
import 'sheet_offset.dart';
import 'sheet_transfer.dart';
import 'studio_controls.dart';
import 'command_icons.dart' show commandIcon;
import 'studio_intake.dart'
    show canAssignThreeColumns, inputSuffix, layoutCaption, tableRoles, threeColumnLayouts;
import 'package:flutter/foundation.dart' show compute;

part 'studio_sheet.dart';
part 'sheet_order.dart';

typedef SheetRows = List<List<String>>;
typedef Columns = List<Map<String, dynamic>>;
typedef Snapshot = (SheetRows, Columns, bool);

class SheetEditor extends StatefulWidget {
  const SheetEditor(
      {super.key,
      required this.api,
      required this.project,
      this.onViewport,
      this.initialView,
      this.references = const [],
      this.pinnedSource,
      this.dock,
      this.english=false,
      this.onDerived,
      this.inspect,
      this.onCommand,
      required this.asset});
  final Map? initialView;
  final List<Map> references;
  final String? pinnedSource;
  final SheetDock? dock;
  final bool english;
  final Future<void> Function(String asset)? onDerived;
  final VoidCallback? inspect;
  final Future<void> Function(String id)? onCommand;
  final ValueChanged<Map<String, dynamic>?>? onViewport;
  final Api api;
  final String project;
  final Map asset;
  @override
  State<SheetEditor> createState() => _SheetEditorState();
}

class _SheetEditorState extends State<SheetEditor> {
  final undo = <Snapshot>[], redo = <Snapshot>[];
  final vertical = ScrollController(), horizontal = ScrollController();
  SheetRows rows = [];
  // The editor, formulas, transfers and provenance use canonical row indices.
  // Only the grid, keyboard traversal and clipboard expose this view order.
  List<int>? _order, _positions;
  int? _sortBy;
  final _filters = <int,String>{};
  int _pinned=0, _viewRevision=0;
  bool _descending=false, _freezeFirst=false;
  Map<int,double> _widths={};
  Columns columns = [];
  int r = 0, c = 0, endR = 0, endC = 0;
  int get top => math.min(r, endR);
  int get bottom => math.max(r, endR);
  int get left => math.min(c, endC);
  int get right => math.max(c, endC);
  bool header = false, busy = true;
  String status = '', hash = '';
  void _sheetChange(VoidCallback update){if(mounted)setState(update);}
  bool chart = false;
  bool brush=false;
  Set<int> marked=const {};
  SheetAudit? audit;
  bool readingAudit=false;
  bool get unsafe => dirty && !draftSaved && !finished;
  void _dropReview(){audit=null;marked=const {};}
  Map issues = {};
  SheetIssue? _entryIssue;

  SheetIssue? get _firstIssue => _entryIssue ??
      formulaIssue(issues, rows.length, columns.length);

  void _locateIssue(SheetIssue issue) {
    final row = issue.row ?? (header && rows.length > 1 ? 1 : 0);
    _expose(row);
    selection = (row, issue.column, row, issue.column);
    revealAfterLayout(row, issue.column);
    queueView();
  }

  Future<void> _inspectInputs() async {
    final scan = await firstNumericIssue(rows, columns, header,
        cancelled: () => !mounted);
    if (!mounted) return;
    _entryIssue = scan;
    final issue = _firstIssue;
    if (issue != null) {
      _locateIssue(issue);
      return;
    }
    status = columns.any((c) => const {'X','Y','右Y','Z','误差'}.contains(c['role']))
        ? '数值与误差列检查通过，已跳过空白和表头。'
        : '请先指定 X、Y、右Y、Z 或误差列，再检查数值。';
  }

  Future<void> _correctFirst() async {
    final target = _firstIssue;
    if (target == null || busy) return;
    setState(() => _locateIssue(target));
    final before = snapshot;
    await run(live(target.column) ? '修改公式' : '编辑 / 填充');
    if (!mounted || finished || before == snapshot || status.isNotEmpty || issues.isNotEmpty) return;
    await run('检查输入');
  }
  bool live(int j) => columns[j]['live'] == true;
  bool get plotPending => columns.indexed.any((entry) =>
      issues.containsKey('${entry.$1}') &&
      const {'X', 'Y', '右Y', '误差'}.contains(entry.$2['role']));
  String shown(int i, int j) {
    final raw = rows[i][j];
    if (header && i == 0) return live(j) ? columns[j]['formula'] : raw;
    if (issues.containsKey('$j')) return '待重算';
    if (columns[j]['uncertainty'] case final Map rule) {
      if (!canPair(columns, j)) return '请检查误差列';
      if (issues.containsKey('${j + 1}')) return '待重算';
      return sheetMeasurement(
          raw, rows[i][j + 1], rule['digits'], rule['mode']);
    }
    if (raw.trim().isEmpty) return '—';
    final digits = columns[j]['digits'];
    final n = double.tryParse(raw);
    return digits != null && n != null && n.isFinite
        ? n.toStringAsPrecision(digits)
        : raw;
  }

  Columns remap(int at, int removed, int added) {
    for (final boundary in {at, at + removed}) {
      if (boundary > 0 && columns[boundary - 1]['uncertainty'] != null) {
        throw FormatException('操作会拆开 C$boundary 和 C${boundary + 1}，请先恢复分列。');
      }
    }
    final defs = <Map<String, dynamic>>[];
    for (int j = 0; j < columns.length; j++) {
      if (j >= at && j < at + removed) continue;
      final col = columns[j];
      if (!live(j)) {
        defs.add(col);
        continue;
      }
      final expr = (col['formula'] as String)
          .replaceAllMapped(RegExp(r'\bC([1-9][0-9]*)\b'), (m) {
        final ref = int.parse(m[1]!) - 1;
        if (ref >= at && ref < at + removed)
          throw FormatException('C${j + 1} 依赖 C${ref + 1}，请先修改公式或固定为数值。');
        return ref < at ? m[0]! : 'C${ref + 1 + added - removed}';
      });
      defs.add({...col, 'formula': expr});
    }
    if (added > 0) defs.insert(at, {'role': '普通', 'unit': ''});
    return defs;
  }

  double? progress;
  late final transfer = SheetTransfer(call, (fraction) {
    if (mounted && busy) setState(() => progress = fraction);
  });

  Future<void> syncSheet() async {
    draftSaved = false;
    issues = {};
    if (!dirty) {
      await transfer.discard(original!.$1);
      return;
    }
    final targets = [
      for (int i = 0; i < columns.length; i++)
        if (live(i)) i
    ];
    if (targets.isNotEmpty) {
      rows = [for (final row in rows) List<String>.of(row)];
      for (final j in targets) {
        issues['$j'] = '尚未完成重算';
        for (int i = 0; i < rows.length; i++) {
          rows[i][j] = header && i == 0 ? columns[j]['formula'] : '';
        }
      }
    }
    final reply = await transfer.write('draft', rows, columns, header);
    for (final j in targets) {
      final values = reply['updates']['$j'] as List;
      final start = header ? 1 : 0;
      if (values.length != rows.length - start)
        throw const FormatException('公式返回行数不符。');
      for (int i = start; i < rows.length; i++) {
        rows[i][j] = values[i - start];
      }
    }
    transfer.base = rows;
    issues = reply['issues'] ?? {};
    draftSaved = true;
  }

  Snapshot? original;
  bool get dirty => original != null && snapshot != original;
  bool draftSaved = false;
  bool get isDerived => widget.asset['metadata']?['sheet'] is Map;

  // The first version can use the reviewed import definitions unchanged.
  // Subsequent versions still need a staged, validated edit.
  bool get canSaveVersion =>
      original != null && rows.isNotEmpty && issues.isEmpty &&
      (dirty ? draftSaved : widget.dock != null && widget.onDerived != null && !isDerived);
  static const roles = ['普通', 'X', 'Y', '右Y', 'Z', '误差', '标签', '分组', '备注'];
  static const path = '/api/desktop/tables';
  Snapshot get snapshot => (rows, columns, header);

  Future<dynamic> call(String action,
          [Map<String, dynamic> extra = const {}]) =>
      widget.api.postJson(path, {
        'action': action,
        'project': widget.project,
        'asset': widget.asset['id'],
        ...extra
      });
  @override
  void initState() {
    super.initState();
    widget.dock?._attach(this);
    horizontal.addListener(queueView);
    vertical.addListener(queueView);
    load();
  }

  @override
  void dispose() {
    if (!busy) remember();
    widget.dock?._detach(this);
    debounce?.cancel();
    gridFocus.dispose();
    vertical.dispose();
    horizontal.dispose();
    super.dispose();
  }

  Future<void> load() async {
    try {
      final reply = await transfer.open();
      if (!mounted) return;
      hash = reply['sha256'];
      if (hash != widget.asset['sha256'])
        throw const FormatException('原件校验不一致');
      rows = reply['rows'];
      header = reply['sheet']?['header'] ?? false;
      columns = [
        for (var j = 0; j < rows.first.length; j++)
          Map<String, dynamic>.from(
              reply['sheet']?['columns']?[j] ?? {'role': '普通', 'unit': ''})
      ];
      original = snapshot;
      if (reply['draft'] case final Map saved) {
        replace(
            saved['rows'],
            [
              for (final col in saved['columns']) Map<String, dynamic>.from(col)
            ],
            first: saved['header']);
        issues = saved['issues'] ?? {};
        status = '已恢复本机草稿，撤销可返回原件。';
        draftSaved = true;
      }
      transfer.base = rows;
      await restoreView();
    } catch (e) {
      status = e.toString();
    }
    if (mounted) setState(() => busy = false);
  }

  void restore(Snapshot state) {
    _dropReview();
    _entryIssue = null;
    if (rows.length!=state.$1.length || columns.length!=state.$2.length ||
        state.$3!=header) {
      _originalOrder();
      if(columns.length!=state.$2.length){
        _widths={};
        _pinned=0;
      }
    }
    rows = state.$1;
    columns = state.$2;
    header = state.$3;
    r = math.min(r, rows.length - 1);
    endR = math.min(endR, rows.length - 1);
    c = math.min(c, columns.length - 1);
    endC = math.min(endC, columns.length - 1);
    status = '';
  }

  void replace(SheetRows data, Columns defs, {bool? first}) {
    if (data.isEmpty ||
        defs.isEmpty ||
        defs.length > 128 ||
        data.length > 150001 ||
        data.length * defs.length > 3000000) {
      throw const FormatException('请保留至少一行一列，最多 128 列、150001 行、300 万格。');
    }
    if (!identical(defs, columns)) {
      for (int j = 0; j < defs.length; j++) {
        if (defs[j]['uncertainty'] != null && !canPair(defs, j)) {
          throw FormatException('请先将 C${j + 1} 的不确定度显示恢复分列，再调整角色或单位。');
        }
      }
    }
    undo.add(snapshot);
    while (undo.length > 20 ||
        undo.length > 1 &&
            undo.fold<int>(0, (n, s) => n + s.$1.length * s.$2.length) >
                6000000) {
      undo.removeAt(0);
    }
    redo.clear();
    restore((data, defs, first ?? header));
  }

  Future<String?> input(String label, {String value = '', String? hint,
      ValueChanged<int>? tab}) async {
    var text = value;
    return showDialog<String>(
        context: context,
        builder: (ctx) => AlertDialog(
                title: Text(label),
                content: SizedBox(
                    width: 460,
                    child: Focus(
                      onKeyEvent: (node,event) {
                        if (event.logicalKey!=LogicalKeyboardKey.tab || tab==null ||
                            event is! KeyDownEvent) return KeyEventResult.ignored;
                        final editable=FocusManager.instance.primaryFocus?.context
                            ?.findAncestorStateOfType<EditableTextState>();
                        final composing=editable?.widget.controller.value.composing;
                        if(composing!=null && composing.isValid && !composing.isCollapsed) {
                          return KeyEventResult.ignored;
                        }
                        tab(HardwareKeyboard.instance.isShiftPressed ? -1 : 1);
                        Navigator.pop(ctx,text);
                        return KeyEventResult.handled;
                      },
                      child:TextFormField(
                        initialValue: value,
                        autofocus: true,
                        decoration: InputDecoration(
                            helperText: hint, helperMaxLines: 5),
                        onChanged: (v) => text = v,
                        onFieldSubmitted: (v) => Navigator.pop(ctx, v)))),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(ctx),
                      child: const Text('取消')),
                  FilledButton(
                      onPressed: () => Navigator.pop(ctx, text),
                      child: const Text('确定'))
                ]));
  }

  void updateCells(String Function(int, int) value, int lastCol, {List<int>? target}) {
    if (lastCol >= columns.length)
      throw const FormatException('超出表格范围，请先插入足够的行列。');
    for (int j = left; j <= lastCol; j++) {
      if (live(j)) throw FormatException('C${j + 1} 是公式列，请先修改公式或固定为数值。');
    }
    final data = List<List<String>>.of(rows);
    for (final i in target ?? _chosenIds) {
      data[i] = List.of(rows[i]);
      for (int j = left; j <= lastCol; j++) {
        data[i][j] = value(i, j);
      }
    }
    replace(data, columns);
  }

  String get _quantitySource {
    final explicit = columns[c]['quantity']?.toString().trim() ?? '';
    if (explicit.isNotEmpty) return explicit;
    final inferred = sheetQuantity(columns[c], header ? rows.first[c] : null);
    return inferred.isEmpty ? '未标注' : '$inferred（表头）';
  }

  Future<void> editQuantity() async {
    final col = columns[c];
    if (!quantityRoles.contains(col['role'])) {
      throw const FormatException('请先将列角色设为 X、Y 或右Y，再设置物理量。');
    }
    final field = GlobalKey<FormFieldState<String>>();
    final fallback = sheetQuantity({...col}..remove('quantity'),
        header ? rows.first[c] : null);
    final unit = col['unit']?.toString().trim() ?? '';
    final initial = col['quantity']?.toString() ?? '';
    final quantity = await showDialog<String>(
        context: context,
        builder: (ctx) {
          void submit() {
            final current = field.currentState!;
            if (current.validate()) Navigator.pop(ctx, current.value!.trim());
          }

          return AlertDialog(
              scrollable: true,
              title: Text('C${c + 1} · ${col["role"]} 列物理量'),
              content: SizedBox(
                  width: 450,
                  child: Column(
                      mainAxisSize: MainAxisSize.min,
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('单位 · ${unit.isEmpty ? "未设置" : unit}（可在「列单位」中修改）'),
                        const SizedBox(height: 12),
                        TextFormField(
                            key: field,
                            initialValue: initial,
                            autofocus: true,
                            minLines: 1,
                            maxLines: 2,
                            textInputAction: TextInputAction.done,
                            onFieldSubmitted: (_) => submit(),
                            validator: (s) => sheetQuantityIssue(s ?? ''),
                            decoration: const InputDecoration(
                                labelText: '物理量名称',
                                hintText: '例如拉曼位移、波数、温度',
                                errorMaxLines: 3,
                                helperText: '最多 48 个字符，不含单位。不会改动原表头和数值。')),
                        const SizedBox(height: 8),
                        Text(fallback.isEmpty
                            ? '留空后没有可识别的表头物理量。'
                            : '留空将采用表头物理量「$fallback」。'),
                        if (col['role'] == 'X')
                          const Text('跨表同步需要两表的 X 物理量和单位都一致。'),
                      ])),
              actions: [
                TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('取消')),
                FilledButton(onPressed: submit, child: const Text('确定')),
              ]);
        });
    if (!mounted || quantity == null || quantity == initial) return;
    final next = {...col}..remove('quantity');
    if (quantity.isNotEmpty) next['quantity'] = quantity;
    replace(rows, [...columns]..[c] = next);
  }

  Future<void> editSeries(int index) async {
    final col = columns[index];
    int color = col['color'] ??
        (columns
                .take(index)
                .where((v) => const ['Y', '右Y'].contains(v['role']))
                .length %
            traceColors.length);
    double line = (col['line'] ?? 1.35).toDouble();
    bool markers = col['markers'] ?? false;
    String marker = col['marker'] ?? 'circle', dash = col['dash'] ?? 'solid';
    double opacity = (col['opacity'] ?? 1).toDouble();
    final unit = (col['unit'] ?? '').toString().trim();
    var input = col['yOffset']?.toString() ?? '';
    var legendName = col['legendName']?.toString() ?? '';
    String? legendIssue;
    String? checkLegend() {
      final name = legendName.trim();
      if (name.runes.length > 16) return '图例显示名最多 16 个字符。';
      if (name.startsWith('_')) return '不能以下划线开头，出版时此类标签会被隐藏。';
      if (RegExp(r'[\p{C}\p{Zl}\p{Zp}]', unicode: true).hasMatch(name)) {
        return '请使用单行可见文字。';
      }
      return null;
    }
    double offset = 0;
    String? issue;
    String? checkOffset() {
      final text = input.trim();
      final value = text.isEmpty ? 0.0 : double.tryParse(text);
      if (value == null || !value.isFinite) return '请输入有限数，或留空取消偏移。';
      if (value == 0 && text.split(RegExp('[Ee]')).first.contains(RegExp('[1-9]'))) {
        return '数值太小，无法表示。';
      }
      offset = value;
      final x = columns.indexWhere((e) => e['role'] == 'X');
      final log = x >= 0 &&
          columns[x]['axes']?[col['role'] == '右Y' ? 'y2Log' : 'yLog'] == true;
      final errors = index + 1 < columns.length && columns[index + 1]['role'] == '误差';
      for (int i = header ? 1 : 0; i < rows.length; i++) {
        final raw = double.tryParse(rows[i][index]);
        if (raw == null || !raw.isFinite) continue;
        final error = errors ? double.tryParse(rows[i][index + 1]) ?? 0.0 : 0.0;
        final problem = shiftedPointIssue(raw + value, error, log);
        if (problem != null) return '第 ${i + 1} 行 $problem';
      }
      return null;
    }
    final ok = await showDialog<bool>(
        context: context,
        builder: (ctx) => StatefulBuilder(
            builder: (ctx, refresh) => AlertDialog(
                    scrollable: true,
                    title: Text('C${index + 1} 曲线属性'),
                    content: Column(mainAxisSize: MainAxisSize.min, children: [
                      TextFormField(
                          key: const Key('series-legend-name'),
                          initialValue: legendName,
                          onChanged: (value) => legendName = value,
                          decoration: InputDecoration(
                            labelText: '图例显示名',
                            helperText: '最多 16 个字符，仅用于图例。留空恢复默认，原表头和单位保持不变。',
                            helperMaxLines: 2,
                            errorMaxLines: 2,
                            errorText: legendIssue,
                          )),
                      Wrap(children: [
                        for (int i = 0; i < traceColors.length; i++)
                          IconButton(
                              icon: Icon(
                                  i == color
                                      ? Icons.check_circle
                                      : Icons.circle,
                                  color: traceColors[i]),
                              onPressed: () => refresh(() => color = i))
                      ]),
                      DropdownButton<String>(
                          value: dash,
                          isExpanded: true,
                          items: [
                            for (final e in const {
                              'solid': '实线',
                              'dash': '虚线',
                              'dot': '点线',
                              'dashdot': '点划线'
                            }.entries)
                              DropdownMenuItem(
                                  value: e.key, child: Text(e.value))
                          ],
                          onChanged: (v) => refresh(() => dash = v!)),
                      TextFormField(
                          key: const Key('series-y-offset'),
                          initialValue: input,
                          onChanged: (v) => input = v,
                          decoration: InputDecoration(
                            labelText: '纵向偏移 ΔY',
                            suffixText: unit,
                            helperText: '显示值 = 原值 + ΔY。原表和统计不变，留空或 0 取消。',
                            helperMaxLines: 2,
                            errorMaxLines: 3,
                            errorText: issue,
                          )),
                      Text('不透明度 ${(opacity * 100).round()}%'),
                      Slider(
                          min: .1,
                          max: 1,
                          value: opacity,
                          divisions: 18,
                          onChanged: (v) => refresh(() => opacity = v)),
                      Text('线宽 ${line.toStringAsFixed(2)}'),
                      Slider(
                          min: .5,
                          max: 4,
                          value: line,
                          onChanged: (v) => refresh(() => line = v)),
                      SwitchListTile(
                          title: const Text('标记采样点'),
                          value: markers,
                          onChanged: (v) => refresh(() => markers = v)),
                      if (markers)
                        DropdownButton<String>(
                            value: marker,
                            isExpanded: true,
                            items: [
                              for (final e in const {
                                'circle': '圆形',
                                'square': '正方形',
                                'triangle': '三角形',
                                'diamond': '菱形',
                                'cross': '交叉'
                              }.entries)
                                DropdownMenuItem(
                                    value: e.key, child: Text(e.value))
                            ],
                            onChanged: (v) => refresh(() => marker = v!))
                    ]),
                    actions: [
                      TextButton(
                          onPressed: () => Navigator.pop(ctx),
                          child: const Text('取消')),
                      FilledButton(
                          onPressed: () {
                            legendIssue = checkLegend();
                            issue = checkOffset();
                            if (issue != null || legendIssue != null) {
                              refresh(() {});
                            } else {
                              Navigator.pop(ctx, true);
                            }
                          },
                          child: const Text('应用'))
                    ])));
    if (ok == true)
      replace(
          rows,
          [...columns]..[index] = {
              ...({...col}..remove('yOffset')..remove('legendName')),
              if (legendName.trim().isNotEmpty) 'legendName': legendName.trim(),
              if (offset != 0) 'yOffset': offset,
              'line': line,
              'markers': markers,
              'dash': dash,
              'marker': marker,
              'opacity': opacity,
              'color': color
            });
  }

  Future<void> run(String action,
      {int? editing,
      List? movedMarks,
      Map<String, String>? markDefaults,
      Map<String, List<double>>? capture,
      String? Function(Map)? validateText}) async {
    if (busy || finished) return;
    if(marked.isNotEmpty && !const {'定位','复制','撤销','重做','保存派生版本','重算'}.contains(action)){
      setState(()=>status=widget.english?'Noncontiguous highlights are read-only. Select a cell or a consecutive range to edit.':'不连续高亮只供核对。请点选单元格或连续区域后编辑。');
      return;
    }
    setState(() {
      busy = true;
      status = '';
    });
    try {
      final before = snapshot;
      switch (action) {
        case '检查输入':
          await _inspectInputs();
        case '定位':
          final address =
              await input('定位单元格或区域', hint: '例如 B12、R100000C2、A2:C20。表头也占一行。');
          if (address == null || !mounted) return;
          final range = parseSheetRange(address, rows.length, columns.length);
          if (range == null)
            throw const FormatException('地址无效或超出表格范围。请使用 B12 或 R12C2 等格式。');
          _dropReview();
          _expose(range.$1);
          _expose(range.$3);
          selection = range;
          revealAfterLayout(r, c);
          queueView();
        case '撤销':
          redo.add(snapshot);
          restore(undo.removeLast());
        case '重做':
          undo.add(snapshot);
          restore(redo.removeLast());
        case '首行为表头':
          replace(rows, columns, first: !header);
        case '设为 X、Y、Z':
        case '设为 X、Y、误差':
          if (!canAssignThreeColumns(columns)) return;
          final roles = threeColumnLayouts[action]!;
          replace(rows, [
            for (final (i, col) in columns.indexed) {...col, 'role': roles[i]}
          ]);
        case '复制':
          final ids = marked.isEmpty ? _chosenIds :
              ([for(final i in marked) if (_position(i)>=0) i]..sort((a,b)=>_position(a).compareTo(_position(b))));
          if(ids.isEmpty)return;
          final block=encodeSheetTsv([for(final i in ids)rows[i]],0,
              marked.isEmpty?left:0,ids.length-1,marked.isEmpty?right:columns.length-1);
          await Clipboard.setData(ClipboardData(text: block));
        case '粘贴':
          final text = (await Clipboard.getData('text/plain'))?.text;
          if (text == null || !mounted || finished) return;
          final block = decodeSheetTsv(text,
              maxRows: _count - _firstVisible, maxColumns: columns.length - left);
          final offset=_firstVisible;
          updateCells((i, j) => block[_position(i) - offset][j - left],
              left + block.first.length - 1,
              target:[for(int k=0;k<block.length;k++)_sourceRow(offset+k)]);
        case '编辑 / 填充':
          int advance=0;
          final v = await input('编辑 / 填充选区', value: rows[_sourceRow(_firstVisible)][left],
              tab:(delta)=>advance=delta);
          if (v != null && mounted) {
            if (top!=bottom || left!=right || v!=rows[r][c]) updateCells((i, j) => v, right);
            if(advance!=0) {
              final next=(_position(endR)*columns.length+endC+advance).clamp(0,_count*columns.length-1);
              final row=_sourceRow(next~/columns.length),col=next%columns.length;
              selection=(row,col,row,col);
              revealAfterLayout(row,col);
              queueView();
            }
          }
        case '查找替换':
          final find = await input('在选区中查找');
          if (find == null || find.isEmpty || !mounted) return;
          final value = await input('替换为');
          if (value != null)
            updateCells(
                (i, j) => rows[i][j].replaceAll(find, value), right);
        case '类型转换':
          SheetIssue? first;
          final plan = await showDialog<SheetConversionPlan>(
              context: context,
              barrierDismissible: false,
              builder: (_) => SheetConversionDialog(
                  rows: _gridRows,
                  columns: columns,
                  selection: _displaySelection,
                  onInspect: (issue) => first = issue,
                  header: header));
          if (plan != null && mounted) {
            final canonical=List<List<String>>.of(rows);
            for(int i=0;i<plan.rows.length;i++)canonical[_sourceRow(i)]=plan.rows[i];
            replace(canonical, columns);
          } else if (mounted && first != null) {
            final issue = first!;
            _entryIssue = issue.row == null ? issue
                : SheetIssue(_sourceRow(issue.row!), issue.column, issue.reason);
            _locateIssue(_entryIssue!);
          }
        case '插入行':
          replace(
              [...rows]..insert(_sourceRow(_lastVisible) + 1, List.filled(columns.length, '')),
              columns);
        case '删除行':
          final removing=_chosenIds.toSet();
          replace([for(final (i,row) in rows.indexed) if(!removing.contains(i)) row], columns,
              first: header && !removing.contains(0));
        case '插入列':
          replace([
            for (final row in rows) [...row]..insert(right + 1, '')
          ], remap(right + 1, 0, 1));
        case '删除列':
          replace([
            for (final row in rows) [...row]..removeRange(left, right + 1)
          ], remap(left, right - left + 1, 0));
        case '筛选保留':
          final keyword = await input('筛选显示 · C${c+1}', value:_filters[c]??'',
              hint:'仅显示含关键字的行，留空清除此列筛选。原始行号不变。');
          if (keyword==null || !mounted)return;
          final active=Map.of(_filters);
          if(keyword.isEmpty) {
            active.remove(c);
          } else {
            active[c]=keyword;
          }
          if(active.isEmpty && _sortBy==null){
            _originalOrder();
            revealAfterLayout(r,c);
            queueView();
          } else {
            await _arrange(sort:_sortBy,descending:_descending,filters:active);
          }
        case '升序':
        case '降序':
          await _arrange(sort:c,descending:action=='降序',filters:Map.of(_filters));
        case '还原行序':
          _originalOrder();
          _dropReview();
          revealAfterLayout(r,c);
          queueView();
        case '视图子表':
          if(_order==null) return;
          final visible=_gridRows;
          final selected=_displaySelection;
          _originalOrder();
          replace(visible,columns);
          selection=selected;
        case '列宽':
          final value=await input('C${c+1} 列宽',value:(_widths[c]??SheetGrid.cellWidth).round().toString(),hint:'60 – 640 px');
          if(value==null||!mounted)return;
          final width=double.tryParse(value);
          if(width==null || !width.isFinite || width<60 || width>640) {
            throw const FormatException('列宽须为 60 – 640 px。');
          }
          _widths={..._widths,c:width.roundToDouble()};
          _viewRevision++;
          queueView();
        case '列物理量':
          await editQuantity();
        case '列单位':
          final unit = await input('C${c + 1} 单位', value: columns[c]['unit']);
          if (unit != null)
            replace(rows, [...columns]..[c] = {...columns[c], 'unit': unit});
        case '移动标注':
          final x = columns.indexWhere((c) => c['role'] == 'X');
          if (x < 0 || movedMarks == null) return;
          replace(
              rows, [...columns]..[x] = {...columns[x], 'marks': movedMarks});
        case '标注与局部放大':
          final x = columns.indexWhere((e) => e['role'] == 'X');
          if (x < 0 || columns.where((e) => e['role'] == 'X').length != 1)
            throw const FormatException('请先指定一列 X。');
          final y = columns[c]['role'] == 'Y'
              ? c
              : columns.indexWhere((e) => e['role'] == 'Y');
          final defaults = <String, String>{};
          void range(int column, String a, String b) {
            if (column < 0) return;
            final offset = seriesOffset(columns[column]);
            double? low, high;
            for (final i in _chosenIds) {
              if(header && i==0)continue;
              final raw = double.tryParse(rows[i][column]);
              if (raw == null || !raw.isFinite) continue;
              final value = raw + offset;
              if (!value.isFinite) throw const FormatException('标注坐标超出有限范围。');
              low = math.min(low ?? value, value);
              high = math.max(high ?? value, value);
            }
            if (low != null) defaults[a] = low.toString();
            if (high != null && high != low) defaults[b] = high.toString();
          }
          if (markDefaults == null) {
            range(x, 'x', 'end');
            range(y, 'y', 'top');
            if (columns[c]['role'] == '右Y' && defaults.containsKey('y')) {
              range(c, 'rightY', 'rightTop');
            }
          }
          final marks = await showDialog<List>(
              context: context,
              builder: (_) => PlotMarksDialog(
                  initial: columns[x]['marks'] ?? [],
                  defaults: markDefaults ?? defaults,
                  editing: editing,
                  validateText: validateText,
                  hasRight: columns.any((e) => e['role'] == '右Y')));
          if (marks != null)
            replace(rows, [...columns]..[x] = {...columns[x], 'marks': marks});
        case '出图范围':
          final x = columns.indexWhere((col) => col['role'] == 'X');
          if (x < 0 || columns.where((col) => col['role'] == 'X').length != 1)
            throw const FormatException('请指定一列 X。');
          final next = await editSheetFrame(context, columns[x],
              columns.any((col) => col['role'] == '右Y'), capture);
          if (next == null) return;
          final updated = {...columns[x]}..remove('limits');
          if (next.isNotEmpty) updated['limits'] = next;
          replace(rows, [...columns]..[x] = updated);
        case '坐标轴':
          final x = columns.indexWhere((e) => e['role'] == 'X');
          if (x < 0 || columns.where((e) => e['role'] == 'X').length != 1)
            throw const FormatException('请指定一列 X。');
          final axes = Map<String, dynamic>.from(columns[x]['axes'] ?? {});
          final raw = <String, String>{
            for (final name in ['x', 'y', 'y2'])
              name: (columns[x]['ticks']?[name] as List?)?.join(', ') ?? ''
          };
          final ticks = <String, List<double>>{};
          String error = '';
          void apply(BuildContext ctx, StateSetter refresh) {
            ticks.clear();
            for (final e in raw.entries) {
              if (e.value.trim().isEmpty) continue;
              final nums = e.value
                  .trim()
                  .split(RegExp(r'[,，\s]+'))
                  .map(double.tryParse)
                  .toList();
              if (nums.length > 24 ||
                  nums.any(
                      (n) => n == null || !n.isFinite || n.abs() > 1e300) ||
                  nums.indexed
                      .any((p) => p.$1 > 0 && p.$2! <= nums[p.$1 - 1]!) ||
                  (axes['${e.key}Log'] == true && nums.first! <= 0)) {
                refresh(() => error =
                    '${e.key.toUpperCase()} 刻度需要 1–24 个递增数值，对数轴只能输入正数。');
                return;
              }
              ticks[e.key] = nums.cast<double>();
            }
            final issue = frameIssue(
                columns[x]['limits'] ?? {},
                axes,
                columns[x]['marks'] ?? [],
                ticks,
                columns.any((col) => col['role'] == '右Y'));
            if (issue != null) {
              refresh(() => error = issue);
              return;
            }
            Navigator.pop(ctx, true);
          }
          final ok = await showDialog<bool>(
              context: context,
              builder: (ctx) => StatefulBuilder(
                  builder: (ctx, refresh) => AlertDialog(
                          scrollable: true,
                          title: const Text('坐标轴'),
                          content:
                              Column(mainAxisSize: MainAxisSize.min, children: [
                            for (final item in const {
                              'xLog': 'X 轴对数刻度',
                              'yLog': 'Y 轴对数刻度',
                              'xReverse': 'X 轴反向',
                              'yReverse': 'Y 轴反向',
                              'y2Log': '右 Y 轴对数刻度',
                              'y2Reverse': '右 Y 轴反向'
                            }.entries)
                              SwitchListTile(
                                  title: Text(item.value),
                                  value: axes[item.key] == true,
                                  onChanged: (v) =>
                                      refresh(() => axes[item.key] = v)),
                            const Text('右轴列角色为右Y。自定义刻度按原始数值递增填写，逗号分隔，留空自动。'),
                            for (final k in raw.keys)
                              TextFormField(
                                  initialValue: raw[k],
                                  decoration: InputDecoration(
                                      labelText:
                                          '${k == "y2" ? "右 Y" : k.toUpperCase()} 刻度'),
                                  onChanged: (s) => raw[k] = s),
                            if (error.isNotEmpty)
                              Text(error,
                                  style: TextStyle(
                                      color:
                                          Theme.of(context).colorScheme.error))
                          ]),
                          actions: [
                            TextButton(
                                onPressed: () => Navigator.pop(ctx),
                                child: const Text('取消')),
                            FilledButton(
                                onPressed: () => apply(ctx, refresh),
                                child: const Text('应用'))
                          ])));
          if (ok == true)
            replace(
                rows,
                [...columns]
                  ..[x] = {...columns[x], 'axes': axes, 'ticks': ticks});
        case '曲线属性':
          if (!const ['Y', '右Y'].contains(columns[c]['role']))
            throw const FormatException('请先选中 Y 或右Y 列。');
          await editSeries(c);
        case '不确定度显示':
          final j = columns[c]['role'] == '误差' ? c - 1 : c;
          if (!canPair(columns, j)) {
            throw const FormatException('请选择 Y、右Y 或 Z 列，右邻须为误差列，单位一致或误差单位留空。');
          }
          final i = header && r == 0 ? 1 : r;
          final rule = await chooseUncertainty(
              context,
              j,
              columns[j]['uncertainty'],
              i < rows.length ? rows[i][j] : '',
              i < rows.length ? rows[i][j + 1] : '');
          if (rule == null) return;
          final updated = {...columns[j]}..remove('uncertainty');
          if (rule.isNotEmpty) updated['uncertainty'] = rule;
          replace(rows, [...columns]..[j] = updated);
        case '有效数字':
          final digits = await input('C${c + 1} 有效数字',
              value: columns[c]['digits']?.toString() ?? '',
              hint: '1–15 位，留空恢复原始显示。复制和导出保留原值。');
          if (digits == null) return;
          final n = int.tryParse(digits);
          if (digits.isNotEmpty && (n == null || n < 1 || n > 15))
            throw const FormatException('有效数字应为 1–15 位。');
          replace(rows, [...columns]..[c] = {...columns[c], 'digits': n});
        case '固定为数值':
          if (!live(c) || issues.containsKey('$c'))
            throw const FormatException('请选择计算成功的公式列。');
          replace(rows, [...columns]..[c] = {...columns[c], 'live': false});
        case '重算':
          await syncSheet();
        case '修改公式':
        case '公式列':
          final edit = action == '修改公式';
          if (edit && (columns[c]['formula'] ?? '') == '')
            throw const FormatException('请先选择有公式记录的列。');
          final expr = await input(edit ? '修改 C${c + 1} 公式' : '追加计算列',
              value: edit ? columns[c]['formula'] : '',
              hint:
                  '例如 (C2-mean(C2))/sd(C2) 或 sqrt(C1**2+C2**2)。修改数据后自动重算。若有标题请先勾选首行为表头。');
          if (expr == null) return;
          if (expr.trim().isEmpty || expr.length > 256)
            throw const FormatException('请输入 1–256 个字符的公式。');
          if (edit) {
            replace(
                rows,
                [
                  ...columns
                ]..[c] = {...columns[c], 'formula': expr.trim(), 'live': true});
          } else {
            replace([
              for (final row in rows) [...row, '']
            ], [
              ...columns,
              {'role': '普通', 'unit': '', 'formula': expr.trim(), 'live': true}
            ]);
          }
        case '保存派生版本':
          if (!canSaveVersion) {
            throw const FormatException('请完成草稿暂存并修正公式后再保存。');
          }
          final result = await transfer.write('save', rows, columns, header);
          if (mounted) {
            forget();
            if(widget.dock!=null){
              final saved=result['id'];
              if(saved is! String || saved.isEmpty || saved==widget.asset['id'])throw const FormatException('未收到新的派生版本。');
              await widget.onDerived!(saved);
              if(mounted){
                finished=false;
                undo.clear();redo.clear();original=null;
                await load();
              }
              return;
            }
            Navigator.pop(context, result['id']);
          }
        case '保留草稿关闭':
          if (!draftSaved) {
            await transfer.write('draft', rows, columns, header);
            draftSaved = true;
          }
          if (mounted) {
            remember();
            finished = true;
            Navigator.pop(context);
          }
        case '关闭':
          if (!dirty ||
              await showDialog<bool>(
                      context: context,
                      builder: (ctx) =>
                          AlertDialog(title: const Text('放弃未保存的编辑？'), actions: [
                            TextButton(
                                onPressed: () => Navigator.pop(ctx, false),
                                child: const Text('返回')),
                            TextButton(
                                onPressed: () => Navigator.pop(ctx, true),
                                child: const Text('放弃'))
                          ])) ==
                  true) {
            if (dirty) await transfer.discard(original!.$1, closing: true);
            if (mounted) {
              if (dirty)
                forget();
              else
                remember();
              finished = true;
              Navigator.pop(context);
            }
          }
        default:
          if (roles.contains(action)) {
            final next = {...columns[c], 'role': action};
            if (!const {'Y', '右Y'}.contains(action)) {
              next.remove('yOffset');
              next.remove('legendName');
            }
            replace(rows, [...columns]..[c] = next);
          }
      }
      if (snapshot != before && action != '重算') await syncSheet();
      if (mounted && (snapshot != before || action == '重算') && issues.isNotEmpty) {
        final target = formulaIssue(issues, rows.length, columns.length);
        if (target != null) _locateIssue(target);
      }
      if (mounted && !finished && (snapshot != before || action == '重算'))
        remember();
    } catch (e) {
      final target = sheetDiagnostic(e.toString(), rows.length, columns.length);
      if (target != null && mounted) {
        _entryIssue = target;
        _locateIssue(target);
      } else {
        status = e.toString();
      }
    } finally {
      if (mounted) {
        setState(() => busy = false);
        if (!finished && rows.isNotEmpty) gridFocus.requestFocus();
      }
    }
  }

  final gridFocus = FocusNode(debugLabel: 'sheet-grid');
  Timer? debounce;
  bool finished = false;
  SheetRange get selection => (r, c, endR, endC);
  set selection(SheetRange value) {
    r = value.$1;
    c = value.$2;
    endR = value.$3;
    endC = value.$4;
  }

  Map<String, dynamic>? lastView;

  void queueView() {
    if (finished || widget.onViewport == null || original == null) return;
    debounce?.cancel();
    debounce = Timer(const Duration(milliseconds: 400), remember);
  }

  void remember() {
    debounce?.cancel();
    if (finished ||
        widget.onViewport == null ||
        original == null ||
        (dirty && !draftSaved)) return;
    int first(ScrollController sc, double step, int limit, String key) {
      if (!sc.hasClients)
        return (lastView?[key] as int? ?? 0).clamp(0, limit - 1);
      return (sc.offset / step).ceil().clamp(0, limit - 1);
    }

    final state = SheetLocation(
            selection,
            _sourceRow(first(vertical, SheetGrid.rowHeight, _count, 'firstRow')),
            horizontal.hasClients ? _columnAt(horizontal.offset) :
                first(horizontal, SheetGrid.cellWidth, columns.length, 'firstCol'),
            chart)
        .encode(hash, transfer.revision ?? '', rows.length, columns.length);
    final prefs=_preferences;
    if(prefs.isNotEmpty)state['display']=prefs;
    if (lastView != null && jsonEncode(state)==jsonEncode(lastView))
      return;
    lastView = state;
    widget.onViewport!(state);
  }

  void forget() {
    finished = true;
    debounce?.cancel();
    widget.onViewport?.call(null);
  }

  void jump(ScrollController sc, double pixels) {
    if (!sc.hasClients) return;
    sc.jumpTo(pixels.clamp(0.0, sc.position.maxScrollExtent).toDouble());
  }

  Size? windowSize;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final size = MediaQuery.sizeOf(context);
    if (windowSize != null && size != windowSize && rows.isNotEmpty) {
      revealAfterLayout(endR, endC);
    }
    windowSize = size;
  }

  Future<void> restoreView() async {
    final state = SheetLocation.read(widget.initialView, hash,
        transfer.revision ?? '', rows.length, columns.length);
    if (state == null) return;
    selection = state.selection;
    chart = state.chart;
    final prefs=widget.initialView?['display'];
    if(prefs is Map){
      final frozen=prefs['pinned'];
      if(frozen is int && frozen>=0 && frozen<=columns.length)_pinned=frozen;
      _freezeFirst=prefs['first']==true;
      if(prefs['widths'] case final Map widths){
        for(final entry in widths.entries){
          final index=int.tryParse(entry.key.toString()),value=entry.value;
          if(index!=null && index>=0 && index<columns.length && value is num &&
              value>=60 && value<=640)_widths[index]=value.toDouble();
        }
      }
      final order=prefs['order'];
      if(order is List && order.length==2 && order[0] is int &&
          order[0]>=0 && order[0]<columns.length && order[1] is bool) {
        await _arrange(sort:order[0],descending:order[1],reveal:false);
        if(!mounted)return;
      }
    }
    lastView = state.encode(
        hash, transfer.revision ?? '', rows.length, columns.length);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted || finished) return;
      jump(vertical, _position(state.firstRow) * SheetGrid.rowHeight);
      jump(horizontal, _columnStart(state.firstCol));
    });
  }

  Future<void> compareSheets() async {
    final cell = await showDialog<(int, int)>(
        context: context,
        builder: (_) => SheetCompareDialog(
            api: widget.api,
            project: widget.project,
            source: widget.asset,
            tables: widget.references,
            pinned: widget.pinnedSource,
            rows: rows,
            columns: columns,
            header: header,
            draft: dirty,
            initialCell: (endR, endC)));
    if (!mounted || cell == null) return;
    selectRange((cell.$1, cell.$2, cell.$1, cell.$2), reveal: true);
  }

  void selectRange(SheetRange next, {bool reveal = false}) {
    if (busy || finished) return;
    _expose(next.$1);
    _expose(next.$3);
    setState(() {
      _dropReview();
      selection = next;
    });
    gridFocus.requestFocus();
    if (reveal) revealAfterLayout(endR, endC);
    queueView();
  }

  // The range text can wrap and the plot can change height on selection.
  // Wait for the new viewport before measuring the last visible row.
  void revealAfterLayout(int i, int j) {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted || finished || i >= rows.length || j >= columns.length)
        return;
      showCell(i, j);
    });
  }

  void showCell(int i, int j) {
    void ensure(ScrollController sc, int index, double size,
        [double gutter = 0]) {
      if (!sc.hasClients) return;
      final extent = sc.position.viewportDimension - gutter;
      final first = index * size;
      if (first < sc.offset)
        jump(sc, first);
      else if (first + size > sc.offset + extent)
        jump(sc, first + size - extent);
    }

    final row=_position(i);
    if(row>0 || !_freezeFirst)ensure(vertical,_freezeFirst?row-1:row,SheetGrid.rowHeight);
    if(horizontal.hasClients){
      final extent=horizontal.position.viewportDimension-SheetGrid.gutter;
      final freeze=_columnStart(_pinned);
      final sticky=freeze<extent-65 ? freeze : 0.0;
      final left=_columnStart(j),right=_columnStart(j+1);
      if (left>=sticky) {
        if(left<horizontal.offset+sticky) {
          jump(horizontal,left-sticky);
        } else if(right>horizontal.offset+extent) {
          jump(horizontal,right-extent);
        }
      }
    }
  }

  KeyEventResult gridKey(FocusNode node, KeyEvent e) {
    if (e is KeyUpEvent || busy || rows.isEmpty || finished)
      return KeyEventResult.ignored;
    final keyboard = HardwareKeyboard.instance;
    final ctrl = keyboard.isControlPressed, shift = keyboard.isShiftPressed;
    final key = e.logicalKey;
    if (keyboard.isAltPressed || keyboard.isMetaPressed)
      return KeyEventResult.ignored;
    final action = ctrl
        ? {
            LogicalKeyboardKey.keyA: '全选',
            LogicalKeyboardKey.keyC: '复制',
            LogicalKeyboardKey.keyV: '粘贴',
            LogicalKeyboardKey.keyZ: shift ? '重做' : '撤销',
            LogicalKeyboardKey.keyY: '重做',
            LogicalKeyboardKey.keyG: '定位',
            LogicalKeyboardKey.keyS: '保存派生版本'
          }[key]
        : {
            LogicalKeyboardKey.f2: '编辑 / 填充',
            LogicalKeyboardKey.f5: '定位',
            LogicalKeyboardKey.enter: '编辑 / 填充',
            LogicalKeyboardKey.numpadEnter: '编辑 / 填充',
          }[key];
    if (action != null) {
      if (e is KeyRepeatEvent) return KeyEventResult.handled;
      if (action == '全选') {
        _selectVisible((0, 0, _count - 1, columns.length - 1));
      } else if (!(action == '撤销' && undo.isEmpty ||
          action == '重做' && redo.isEmpty ||
          action == '保存派生版本' && !canSaveVersion)) {
        run(action);
      }
      return KeyEventResult.handled;
    }
    final nr = _count - 1, nc = columns.length - 1;
    int i = _position(endR), j = endC;
    final page = vertical.hasClients
        ? math.max(1,
            (vertical.position.viewportDimension / SheetGrid.rowHeight).floor())
        : 1;
    switch (key) {
      case LogicalKeyboardKey.tab:
        if(ctrl)return KeyEventResult.ignored;
        final cell=(i*columns.length+j+(shift?-1:1)).clamp(0,_count*columns.length-1);
        i=cell~/columns.length;
        j=cell%columns.length;
      case LogicalKeyboardKey.contextMenu:
      case LogicalKeyboardKey.f10 when shift:
        final grid=gridFocus.context?.findRenderObject();
        if(grid is RenderBox)unawaited(_columnMenu(c,grid.localToGlobal(const Offset(75,35))));
        return KeyEventResult.handled;
      case LogicalKeyboardKey.arrowDown:
        i = ctrl ? nr : i + 1;
      case LogicalKeyboardKey.arrowUp:
        i = ctrl ? 0 : i - 1;
      case LogicalKeyboardKey.arrowRight:
        j = ctrl ? nc : j + 1;
      case LogicalKeyboardKey.arrowLeft:
        j = ctrl ? 0 : j - 1;
      case LogicalKeyboardKey.home:
        j = 0;
        if (ctrl) i = 0;
      case LogicalKeyboardKey.end:
        j = nc;
        if (ctrl) i = nr;
      case LogicalKeyboardKey.pageUp:
        i -= page;
      case LogicalKeyboardKey.pageDown:
        i += page;
      default:
        return KeyEventResult.ignored;
    }
    i = i.clamp(0, nr);
    j = j.clamp(0, nc);
    _selectVisible(shift && key!=LogicalKeyboardKey.tab ? (_position(r), c, i, j) : (i, j, i, j), reveal: true);
    return KeyEventResult.handled;
  }

  Widget grid() => Focus(
      focusNode: gridFocus,
      autofocus: true,
      onKeyEvent: gridKey,
      child: SheetGrid(
          rows: _count,
          columns: columns,
          shown: (i,j)=>shown(_sourceRow(i),j),
          sourceIndex:_sourceRow,
          widths:_widths,
          pinned:_pinned,
          freezeFirst:_freezeFirst,
          headerMenu:_columnMenu,
          resize:_changeWidth,
          selection:_displaySelection,
          highlightedRows: {for(final i in marked) if(_position(i)>=0) _position(i)},
          select:_selectVisible,
          focus: gridFocus,
          vertical: vertical,
          horizontal: horizontal,
          edit: (i, j) {
            _selectVisible((i, j, i, j));
            run('编辑 / 填充');
          }));
  @override
  Widget build(BuildContext context) {
    if(widget.dock!=null){
      widget.dock!._schedule(this);
      return _studioSheet();
    }
    final size = windowSize!;
    final compact = size.height < 600;
    final compactButton = compact
        ? TextButton.styleFrom(
            padding: const EdgeInsets.symmetric(horizontal: 5),
            minimumSize: const Size(40, 34),
            tapTargetSize: MaterialTapTargetSize.shrinkWrap)
        : null;
    final sideBySide = size.height < 700 && size.width >= 620;
    final name = '数据表 · ${widget.asset["name"]}';
    final title = Tooltip(
        message: name,
        child: Text(name,
            maxLines: compact ? 1 : 2,
            overflow: TextOverflow.ellipsis,
            style: compact ? Theme.of(context).textTheme.titleMedium : null));
    final range = 'R${top + 1}C${left + 1} – R${bottom + 1}C${right + 1}';
    return PopScope(
        canPop: !busy && !dirty,
        child: AlertDialog(
            insetPadding: compact ? const EdgeInsets.all(8) : null,
            titlePadding:
                compact ? const EdgeInsets.fromLTRB(16, 8, 16, 0) : null,
            contentPadding:
                compact ? const EdgeInsets.fromLTRB(12, 4, 12, 0) : null,
            actionsPadding:
                compact ? const EdgeInsets.fromLTRB(12, 0, 12, 4) : null,
            title: !compact || rows.isEmpty
                ? title
                : Row(children: [
                    Expanded(child: title),
                    if (quantityRoles.contains(columns[c]['role']))
                      Tooltip(
                          message: '列物理量 · $_quantitySource',
                          child: TextButton.icon(
                              key: const Key('edit-sheet-quantity'),
                              style: compactButton,
                              onPressed: busy ? null : () => run('列物理量'),
                              icon: const Icon(Icons.edit_outlined, size: 16),
                              label: Text('C${c + 1} · 物理量'))),
                    const SizedBox(width: 8),
                    Tooltip(
                        message:
                            '${rows.length} 行 × ${columns.length} 列 · Ctrl+G 定位 · F2 编辑',
                        child: Text(range,
                            style: Theme.of(context).textTheme.bodySmall)),
                  ]),
            content: SizedBox(
                width: 1200,
                height: 680,
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      if (busy && ModalRoute.isCurrentOf(context)!=false) LinearProgressIndicator(value: progress),
                      if (rows.isNotEmpty) ...[
                        Wrap(
                            crossAxisAlignment: WrapCrossAlignment.center,
                            children: [
                              for (final a in compact
                                  ? ['定位', '编辑 / 填充']
                                  : [
                                      '撤销',
                                      '重做',
                                      '定位',
                                      '复制',
                                      '粘贴',
                                      '编辑 / 填充',
                                      '公式列'
                                    ])
                                TextButton(
                                    style: compactButton,
                                    onPressed: busy ||
                                            a == '撤销' && undo.isEmpty ||
                                            a == '重做' && redo.isEmpty
                                        ? null
                                        : () => run(a),
                                    child: Text(a)),
                              for (final menu in {
                                '行列操作': [
                                  '检查输入',
                                  '插入行',
                                  '删除行',
                                  '插入列',
                                  '删除列',
                                  '升序',
                                  '降序',
                                  '筛选保留',
                                  '查找替换',
                                  '类型转换',
                                  '列单位',
                                  '列物理量',
                                  '坐标轴',
                                  '出图范围',
                                  '标注与局部放大',
                                  '曲线属性',
                                  '不确定度显示',
                                  '有效数字',
                                  '修改公式',
                                  '固定为数值',
                                  '重算'
                                ],
                                '列角色': roles,
                                if (compact)
                                  '更多': ['撤销', '重做', '复制', '粘贴', '公式列', '首行为表头']
                              }.entries)
                                PopupMenuButton<String>(
                                    enabled: !busy,
                                    onSelected: run,
                                    itemBuilder: (_) => [
                                          for (final a in menu.value)
                                            if (a == '首行为表头')
                                              CheckedPopupMenuItem(
                                                  value: a,
                                                  checked: header,
                                                  child: Text(a))
                                            else
                                              PopupMenuItem(
                                                  enabled: !(a == '撤销' &&
                                                          undo.isEmpty ||
                                                      a == '重做' &&
                                                          redo.isEmpty),
                                                  value: a,
                                                  child: Text(a))
                                        ],
                                    child: Padding(
                                        padding: const EdgeInsets.all(8),
                                        child: Text('${menu.key} ▾'))),
                              FilterChip(
                                  label: const Text('联动图'),
                                  selected: chart,
                                  showCheckmark: !compact,
                                  onSelected: busy
                                      ? null
                                      : (v) {
                                          setState(() => chart = v);
                                          revealAfterLayout(endR, endC);
                                          queueView();
                                          gridFocus.requestFocus();
                                        }),
                              if (widget.references.isNotEmpty)
                                TextButton.icon(
                                    style: compactButton,
                                    onPressed: busy || plotPending
                                        ? null
                                        : compareSheets,
                                    icon: const Icon(Icons.compare_arrows),
                                    label: const Text('跨表对照')),
                              if (!compact)
                                FilterChip(
                                    selected: header,
                                    label: const Text('首行为表头'),
                                    onSelected:
                                        busy ? null : (_) => run('首行为表头')),
                            ]),
                        if (!compact)
                          Row(children: [
                            if (quantityRoles.contains(columns[c]['role']))
                              Flexible(
                                  child: TextButton.icon(
                                      key: const Key('edit-sheet-quantity'),
                                      onPressed:
                                          busy ? null : () => run('列物理量'),
                                      icon: const Icon(Icons.edit_outlined,
                                          size: 16),
                                      label: Text(
                                          'C${c + 1} ${columns[c]["role"]} · 物理量 · $_quantitySource',
                                          maxLines: 1,
                                          overflow: TextOverflow.ellipsis))),
                            Expanded(
                                flex: 2,
                                child: Text(
                                  '${rows.length} 行 × ${columns.length} 列 · $range · 拖选或 Shift 点选 · Ctrl+G 定位 · F2 编辑',
                                  maxLines: 2,
                                  overflow: TextOverflow.ellipsis,
                                )),
                          ]),
                        if (_firstIssue case final SheetIssue issue)
                          Row(children: [
                            Expanded(child: Tooltip(message: issue.reason,
                              child: Text('${_entryIssue == null ? '待重算' : '请核对'} · ${issue.address} · ${issue.reason}',
                                  maxLines: 2, overflow: TextOverflow.ellipsis,
                                  style: TextStyle(color: Theme.of(context).colorScheme.error)))),
                            TextButton(onPressed: busy ? null : () => setState(() => _locateIssue(issue)),
                                child: const Text('定位首错')),
                            TextButton(onPressed: busy ? null : _correctFirst,
                                child: Text(live(issue.column) ? '更正公式' : '更正此格')),
                          ])
                        else if (issues.isNotEmpty)
                          Text('待重算 · ${issues.values.first}', style: TextStyle(
                              color: Theme.of(context).colorScheme.error)),
                        if ((columns[c]['formula'] ?? '') != '')
                          Text(
                              '${live(c) ? "联动公式" : "历史公式快照"} · ${columns[c]["formula"]}',
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis),
                        if (chart && plotPending)
                          const Text('坐标或误差列待重算，联动图暂不可用。'),
                        // On short desktop windows, share width instead of starving
                        // both the plot canvas and the virtual grid of height.
                        Expanded(
                            key: const ValueKey('sheet-layout'),
                            child: Flex(
                                direction: sideBySide
                                    ? Axis.horizontal
                                    : Axis.vertical,
                                crossAxisAlignment: CrossAxisAlignment.stretch,
                                children: [
                              if (chart && !plotPending)
                                Expanded(
                                    child: AbsorbPointer(
                                        absorbing: busy,
                                        child: SheetPlot(
                                            rows: rows,
                                            columns: columns,
                                            header: header,
                                            selected: endR,
                                            selectedColumn: endC,
                                            editAxes: () => run('坐标轴'),
                                            capture: (frame) =>
                                                run('出图范围', capture: frame),
                                            moveMarks: (marks) =>
                                                run('移动标注', movedMarks: marks),
                                            editMark: (i, defaults, validate) =>
                                                run('标注与局部放大',
                                                    editing: i,
                                                    markDefaults: defaults,
                                                    validateText: validate),
                                            edit: (j) {
                                              selectRange((endR, j, endR, j),
                                                  reveal: true);
                                              run('曲线属性');
                                            },
                                            pickColumn: (j) => c = endC = j,
                                            pick: (i) => selectRange(
                                                (i, c, i, c),
                                                reveal: true)))),
                              if (chart && !plotPending && sideBySide)
                                const VerticalDivider(width: 12),
                              Expanded(
                                  key: const ValueKey('sheet-viewport'),
                                  child: AbsorbPointer(
                                      absorbing: busy, child: grid())),
                            ])),
                      ],
                      if (status.isNotEmpty)
                        Tooltip(message: status, child: Text(status,
                            maxLines: 2, overflow: TextOverflow.ellipsis,
                            style: TextStyle(color: status.startsWith('数值与误差列检查通过')
                              ? Theme.of(context).colorScheme.primary
                              : Theme.of(context).colorScheme.error))),
                    ])),
            actions: [
              if (dirty)
                TextButton(
                    onPressed: busy ? null : () => run('保留草稿关闭'),
                    child: Text(draftSaved ? '已暂存 · 保留草稿关闭' : '保留草稿关闭')),
              TextButton(
                  onPressed: busy ? null : () => run('关闭'),
                  child: const Text('关闭')),
              FilledButton(
                  onPressed: busy || !dirty || issues.isNotEmpty
                      ? null
                      : () => run('保存派生版本'),
                  child: const Text('保存派生版本'))
            ]));
  }
}
