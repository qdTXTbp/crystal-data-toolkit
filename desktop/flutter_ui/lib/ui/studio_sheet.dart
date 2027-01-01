part of 'sheet_editor.dart';

/// Bridge the mounted grid to the workspace inspector. All mutations still
/// go through the same versioned transfer and undo stack as the dialog.
class SheetDock extends ChangeNotifier {
  _SheetEditorState? _editor;
  bool _closed = false, _waiting = false;
  Object? _stamp;
  _SheetEditorState? get _current {
    final s = _editor;
    return s != null && s.mounted && !s.finished ? s : null;
  }

  bool get working => _current != null && (_current!.busy || _current!.unsafe);
  bool get dirty => _current?.dirty == true;
  bool get canUndo =>
      _current?.undo.isNotEmpty == true && _current?.busy == false;
  bool get canRedo =>
      _current?.redo.isNotEmpty == true && _current?.busy == false;
  String? get asset => _current?.widget.asset['id'];
  String? get selectionId {
    final s = _current;
    return s == null ? null :
        '${s.hash}:${s.r},${s.c}:${s.endR},${s.endC}:${s.undo.length}:${s.redo.length}:${s._viewRevision}:${s.transfer.revision}';
  }
  void history(bool forward) {
    if (forward ? canRedo : canUndo) _current?.run(forward ? '重做' : '撤销');
  }

  void focus() => _current?.gridFocus.requestFocus();
  void flush() => _current?.remember();
  void _attach(_SheetEditorState editor) {
    _editor = editor;
    _stamp = null;
  }

  void _detach(_SheetEditorState editor) {
    if (_editor != editor) return;
    _editor = null;
    _stamp = null;
    _notify();
  }

  void _schedule(_SheetEditorState s) {
    if (_closed || _editor != s) return;
    final stamp = (
      s.widget.asset['id'],
      s.snapshot,
      s.selection,
      s.chart,
      s.status,
      s.finished,
      s.busy,
      s.brush,
      s.marked,
      s.draftSaved,
      s.audit,
      s.readingAudit,
      s.undo.length,
      s.redo.length
    );
    if (stamp == _stamp) return;
    _stamp = stamp;
    _notify();
  }

  void _notify() {
    if (_waiting || _closed) return;
    _waiting = true;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _waiting = false;
      if (!_closed) notifyListeners();
    });
  }

  Widget inspector(String key, Widget info) => ListenableBuilder(
      listenable: this,
      builder: (_, unused) {
        final e = _current;
        if (e == null || asset != key || e.rows.isEmpty) return info;
        return e._inspector(info);
      });
  @override
  void dispose() {
    _closed = true;
    _editor = null;
    super.dispose();
  }
}

class SheetAudit {
  const SheetAudit(
      this.column,
      this.total,
      this.count,
      this.minimum,
      this.maximum,
      this.mean,
      this.stddev,
      this.duplicates,
      this.missing,
      this.text);
  final int column, total, count;
  final double? minimum, maximum, mean, stddev;
  final List<int> duplicates, missing, text;
}

/// Exact string duplicates exclude empty fields. The numeric summary accepts
/// only finite values; uncertainty strings and symbols are left untouched.
SheetAudit auditSheetColumn(
    ({List<String> values, List<int> indices, int column}) request) {
  final seen = <String, int>{};
  final duplicates = <int>{}, missing = <int>[], text = <int>[];
  double mean = 0, m2 = 0, lo = double.infinity, hi = double.negativeInfinity;
  int n = 0;
  for (final (i, s) in request.values.indexed) {
    final row = request.indices[i];
    if (s.trim().isEmpty) {
      missing.add(row);
      continue;
    }
    final other = seen.putIfAbsent(s, () => row);
    if (other != row) duplicates.addAll([other, row]);
    final x = double.tryParse(s);
    if (x == null || !x.isFinite) {
      text.add(row);
      continue;
    }
    n++;
    final delta = x - mean;
    mean += delta / n;
    m2 += delta * (x - mean);
    lo = math.min(lo, x);
    hi = math.max(hi, x);
  }
  final sd = n > 1 && m2.isFinite && m2 >= 0 ? math.sqrt(m2 / (n - 1)) : null;
  return SheetAudit(
      request.column,
      request.values.length,
      n,
      n == 0 ? null : lo,
      n == 0 ? null : hi,
      n == 0 || !mean.isFinite ? null : mean,
      sd,
      duplicates.toList()..sort(),
      missing,
      text);
}

const _sheetActions = {
  '定位': 'Go to',
  '编辑 / 填充': 'Edit / fill',
  '公式列': 'Add formula',
  '重算': 'Recalculate',
  '撤销': 'Undo',
  '重做': 'Redo',
  '首行为表头': 'First row is header',
  '检查输入': 'Check inputs',
  '复制': 'Copy',
  '粘贴': 'Paste',
  '查找替换': 'Find and replace',
  '类型转换': 'Convert type',
  '列角色': 'Column role',
  '列单位': 'Set unit',
  '列物理量': 'Quantity',
  '有效数字': 'Significant figures',
  '不确定度显示': 'Uncertainty format',
  '标注与局部放大': 'Notes and inset',
  '坐标轴': 'Axes',
  '出图范围': 'Publication range',
  '曲线属性': 'Series style',
  '修改公式': 'Edit formula',
  '固定为数值': 'Freeze values',
  '升序': 'Sort ascending',
  '降序': 'Sort descending',
  '筛选保留': 'Filter rows',
  '插入行': 'Insert row',
  '删除行': 'Delete rows',
  '插入列': 'Insert column',
  '删除列': 'Delete columns',
  '保存派生版本': 'Save new version',
  '列统计与质检': 'Column statistics',
  '仅保留高亮行': 'Keep highlighted rows',
  '跨表对照': 'Compare worksheets',
  '清除高亮': 'Clear highlights',
  '联动图': 'Plot',
  '统计与质检': 'Statistics and checks',
  '列定义': 'Column details',
  '数据与编辑': 'Data and edits',
  '曲线与计算': 'Curves and formulas',
  '制图与制表': 'Plots and tables',
  '科研图表': 'Research figures',
  '网格制图': 'Grid plot',
  '三元图': 'Ternary plot',
  '光谱面扫描': 'Spectral map',
  '派生三线表': 'Derived sheet table',
  '行列操作': 'Rows and columns',
};

extension StudioSheetEditor on _SheetEditorState {
  String _t(String cn, String en) => widget.english ? en : cn;
  String _label(String key) => threeColumnLayouts.containsKey(key)
      ? layoutCaption(key, widget.english)
      : widget.english ? (_sheetActions[key] ?? tableRoles[key] ?? key) : key;

  static const _figures = {
    '科研图表': 'research-picker',
    '网格制图': 'sheet_grid',
    '三元图': 'quick.ternary',
    '光谱面扫描': 'spectral_map',
    '派生三线表': 'sheet_table',
  };

  bool get _xyz => ['X', 'Y', 'Z'].every(
      (role) => columns.where((col) => col['role'] == role).length == 1);

  String get _saveHint {
    if (issues.isNotEmpty) {
      return _t('请先修正公式并重算。', 'Repair and recalculate formulas first.');
    }
    if (dirty) {
      return draftSaved
          ? _t('保存草稿为派生版本，原件不变。', 'Save the draft as a new version.')
          : _t('请先完成草稿暂存。', 'Wait for the draft to be stored.');
    }
    return isDerived
        ? _t('当前已是派生版本，修改后可另存。', 'This version is saved. Edit to save a new one.')
        : _t('按当前列定义另存派生表，原件不变。', 'Save a derived table with these column roles. The source is unchanged.');
  }

  String _figureHint(String item) {
    if (dirty) {
      return _t('请先保存派生版本。', 'Save the draft as a new version first.');
    }
    if (item == '科研图表') return _t('按表头推荐，查找光谱、宝石、晶体和地学方法。','Browse methods suggested by column titles and field.');
    if (item == '光谱面扫描') {
      return _t('指定测点 X、Y 和光谱列，绘制峰强、峰位或面积分布。',
          'Map peak heights, positions or areas from X, Y and spectra.');
    }
    if (item == '三元图') {
      return _t('前三列为非负组分，第四列可分组。', 'Three nonnegative components and an optional group column.');
    }
    if (item == '网格制图' && !_xyz) {
      return _t('各设一列 X、Y、Z，再保存派生版本。', 'Assign one X, Y and Z column and save a new version.');
    }
    if (!isDerived) {
      return _t('先点右下角「保存派生版本」。', 'Choose Save new version at bottom right.');
    }
    return item == '网格制图'
        ? _t('热力图、等高线图、三维曲面和瀑布图', 'Heatmaps, contours, surfaces and waterfalls')
        : _t('归档后点「论文三线表」设置不确定度。', 'Choose Publication table on the result to format uncertainties.');
  }
  String get _location {
    if (_order != null && r != endR) {
      final count = _lastVisible - _firstVisible + 1;
      return 'R${r+1}C${c+1} → R${endR+1}C${endC+1} · '
          '$count ${_t("行", "rows")}';
    }
    return 'R${top + 1}C${left + 1} – R${bottom + 1}C${right + 1}';
  }
  bool _enabled(String item) =>
      !busy &&
      !finished &&
      switch (item) {
        '撤销' => undo.isNotEmpty,
        '重做' => redo.isNotEmpty,
        '保存派生版本' => canSaveVersion,
        '网格制图' => !dirty && isDerived && _xyz,
        '派生三线表' => !dirty && isDerived,
        '科研图表' || '三元图' || '光谱面扫描' => !dirty,
        '设为 X、Y、Z' || '设为 X、Y、误差' =>
          marked.isEmpty && canAssignThreeColumns(columns),
        '跨表对照' => widget.references.isNotEmpty && !plotPending,
        '列统计与质检' => !readingAudit,
        _ => true
      };
  Future<void> _action(String item) async {
    if (!_enabled(item)) return;
    final command = _figures[item];
    if (command == 'research-picker') {
      final chosen=await showDialog<String>(context:context,builder:(_)=>ResearchPicker(
          headers:(!isDerived||header)&&rows.isNotEmpty?rows.first:const [],english:widget.english));
      if (mounted && chosen!=null && _enabled(item)) await widget.onCommand?.call(chosen);
      return;
    }
    if (command != null) {
      await widget.onCommand?.call(command);
      return;
    }
    switch (item) {
      case '列统计与质检':
        return _checkColumn();
      case '跨表对照':
        return compareSheets();
      case '联动图':
        _sheetChange(() {
          chart = !chart;
          brush = false;
        });
        queueView();
        gridFocus.requestFocus();
        return;
      case '清除高亮':
        _sheetChange(() {
          marked = const {};
        });
        return;
    }
    await run(item);
  }

  void _markRows(Set<int> indices, {bool preserve = false}) {
    if (busy || finished) return;
    // The chart uses original row IDs even after sorting and filtering.
    // A rectangular selection is valid only in the current display order.
    final visible = <int>{};
    int low = _count, high = -1;
    for (final id in indices) {
      if (id < 0 || id >= rows.length) continue;
      final at = _position(id);
      if (at < 0) continue;
      visible.add(id);
      low = math.min(low, at);
      high = math.max(high, at);
    }
    if (visible.isEmpty) {
      _sheetChange(
          () => status = _t('框选范围内没有可用数据。', 'No rows in this interval.'));
      return;
    }
    final first = _sourceRow(low), last = _sourceRow(high);
    final consecutive = high - low + 1 == visible.length;
    _sheetChange(() {
      marked = consecutive ? const {} : visible;
      final col = preserve && audit != null ? audit!.column : c;
      selection =
          consecutive ? (first, col, last, col) : (first, col, first, col);
      if (!preserve) audit = null;
      status = '';
    });
    revealAfterLayout(first, c);
    gridFocus.requestFocus();
    queueView();
  }

  Future<void> _checkColumn() async {
    if (busy || readingAudit || rows.isEmpty) return;
    final data = snapshot;
    final range = selection;
    final keys = marked;
    final revision = _viewRevision;
    final index = c;
    final offset = header ? 1 : 0;
    final indices = marked.isNotEmpty
        ? [for (int i = offset; i < _count; i++)
            if (marked.contains(_sourceRow(i))) _sourceRow(i)]
        : [
            for (int i = top == bottom ? offset : _firstVisible;
                i <= (top == bottom ? _count - 1 : _lastVisible); i++)
              if (_sourceRow(i)>=offset) _sourceRow(i)
          ];
    final request = (
      values: [for (final i in indices) rows[i][index]],
      indices: indices,
      column: index
    );
    _sheetChange(() => readingAudit = true);
    try {
      final check = indices.length > 10000
          ? await compute(auditSheetColumn, request)
          : auditSheetColumn(request);
      if (mounted &&
          !finished &&
          data == snapshot &&
          revision == _viewRevision &&
          range == selection &&
          keys == marked) {
        _sheetChange(() => audit = check);
        widget.inspect?.call();
      }
    } catch (e) {
      if (mounted) _sheetChange(() => status = '$e');
    } finally {
      if (mounted) _sheetChange(() => readingAudit = false);
    }
  }

  Widget _inspector(Widget info) {
    final i = c, col = columns[i];
    final current = audit;
    String? val(double? v) =>
        v == null ? null : double.parse(v.toStringAsPrecision(10)).toString();
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      StudioHeading('C${i + 1}  ${_label('列定义')}', operation: true,
          icon: Icons.view_column_outlined),
      if (header)
        SelectableText(rows.first[i],
            style: const TextStyle(fontWeight: FontWeight.w600)),
      StudioChoice<String>(
          _label('列角色'),
          col['role'] ?? '普通',
          {for (final role in _SheetEditorState.roles) role: _label(role)},
          (v) => run(v),
          enabled: !busy && marked.isEmpty,
          key: ValueKey((i, col['role']))),
      StudioValue(_t('单位', 'Unit'), col['unit']),
      if (col['formula'] != null)
        StudioValue(_t('公式', 'Formula'), col['formula'], copy: true),
      Wrap(spacing: 4, children: [
        for (final key in ['列单位', '列物理量', '有效数字', '不确定度显示'])
          StudioAction(
              _label(key), Icons.tune, busy ? null : () => _action(key))
      ]),
      CheckboxListTile(
          value: header,
          contentPadding: EdgeInsets.zero,
          dense: true,
          title: Text(_label('首行为表头')),
          onChanged: busy ? null : (_) => run('首行为表头')),
      const Divider(),
      StudioHeading(_label('统计与质检'), icon: Icons.fact_check_outlined),
      Text(marked.isNotEmpty
          ? _t('按高亮行检查', 'Highlighted rows')
          : top == bottom
              ? _t('检查整列，不含声明的表头。',
                  'Check the full column, excluding its header.')
              : _t('只检查选区行，不含声明的表头。', 'Selected rows, excluding the header.')),
      StudioAction(_t('统计 C${i + 1}', 'Analyze C${i + 1}'), Icons.analytics_outlined,
          busy || readingAudit ? null : _checkColumn,
          key: const Key('sheet-audit')),
      if (readingAudit) const LinearProgressIndicator(),
      if (current != null) ...[
        StudioValue('C${current.column + 1}  ${_t('数值 / 总数', 'Numeric / all')}',
            '${current.count} / ${current.total}'),
        StudioValue(_t('最小值', 'Minimum'), val(current.minimum)),
        StudioValue(_t('最大值', 'Maximum'), val(current.maximum)),
        StudioValue(_t('均值', 'Mean'), val(current.mean)),
        StudioValue(_t('样本标准差', 'Sample SD'), val(current.stddev)),
        for (final (id, label, ids) in [
          ('duplicates', _t('重复文本所在行', 'Repeated values'), current.duplicates),
          ('missing', _t('空单元格', 'Empty cells'), current.missing),
          ('text', _t('非数值或非有限', 'Text or non-finite'), current.text)
        ])
          StudioAction(
              '$label  ${ids.length}',
              Icons.location_searching,
              busy || ids.isEmpty
                  ? null
                  : () => _markRows(ids.toSet(), preserve: true),
              key: ValueKey('audit-$id')),
        Text(
            _t('按原文本匹配重复值，包含首次出现的行。空白、非数值和非有限值不参与数值统计。点击只定位，不删除。',
                'Exact text matches include their first occurrence. Blanks, text and non-finite values are omitted from statistics. Selecting highlights rows only.'),
            style: Theme.of(context).textTheme.bodySmall)
      ],
      const Divider(),
      ExpansionTile(
          title: Text(_t('来源和相关结果', 'Source and results')),
          tilePadding: EdgeInsets.zero,
          children: [info])
    ]);
  }

  Widget _menu(String name, List<String> keys, {bool compact = false}) {
    return PopupMenuButton<String>(
        tooltip: _label(name),
        enabled: !busy,
        key: ValueKey('sheet-menu-$name'),
        onSelected: _action,
        itemBuilder: (context) => [
              for (final key in keys)
                PopupMenuItem(
                    value: key,
                    enabled: _enabled(key),
                    child: _figures.containsKey(key)
                        ? SizedBox(
                            width: 252,
                            child: Row(children: [
                              Icon(key=='科研图表'?Icons.science_outlined:commandIcon(_figures[key]!), size: 18),
                              const SizedBox(width: 10),
                              Expanded(
                                  child: Column(
                                      mainAxisSize: MainAxisSize.min,
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: [
                                    Text(_label(key)),
                                    Text(_figureHint(key),
                                        style: TextStyle(
                                            fontSize: 12,
                                            color: Theme.of(context)
                                                .colorScheme.onSurfaceVariant))
                                  ]))
                            ]))
                        : Text(_label(key)))
            ],
        child: Padding(
            padding: const EdgeInsets.fromLTRB(6, 8, 3, 8),
            child: Row(mainAxisSize: MainAxisSize.min, children: [
              if (!compact)
                Text(_label(name),
                    style: const TextStyle(
                        fontSize: 13, fontWeight: FontWeight.w600))
              else
                Icon(switch (name) {
                  '行列操作' => Icons.grid_on_outlined,
                  '制图与制表' => Icons.insert_chart_outlined,
                  _ => Icons.functions
                }, size: 18),
              const Icon(Icons.expand_more, size: 15)
            ])));
  }

  Widget _plot() => SheetPlot(
      key: const Key('studio-table-plot'),
      rows: rows,
      columns: columns,
      header: header,
      selected: endR,
      selectedColumn: endC,
      highlight: marked.isNotEmpty ? marked : null,
      rowPositions: _positions,
      rowBounds: marked.isEmpty && top != bottom ? (_firstVisible, _lastVisible) : null,
      selectRows: brush ? _markRows : null,
      editAxes: () => run('坐标轴'),
      capture: (frame) => run('出图范围', capture: frame),
      moveMarks: (marks) => run('移动标注', movedMarks: marks),
      editMark: (i, defaults, validate) => run('标注与局部放大',
          editing: i, markDefaults: defaults, validateText: validate),
      edit: (j) {
        selectRange((endR, j, endR, j), reveal: true);
        run('曲线属性');
      },
      pickColumn: (j) => c = endC = j,
      pick: (i) => selectRange((i, c, i, c), reveal: true));
  Widget _studioSheet() {
    final colors = Theme.of(context).colorScheme;
    if (rows.isEmpty)
      return Center(
          child: SingleChildScrollView(
              child: Column(mainAxisSize: MainAxisSize.min, children: [
        if (busy)
          const CircularProgressIndicator()
        else ...[
          StudioNotice(status, error: true),
          StudioAction(_t('重试', 'Try again'), Icons.refresh, () {
            _sheetChange(() => busy = true);
            load();
          })
        ]
      ])));
    final note = marked.isEmpty
        ? _location
        : _t('仅核对 ${marked.length} 行 · 非连续',
            '${marked.length} nonconsecutive rows · review only');
    return Material(child: LayoutBuilder(builder: (ctx, b) {
      final tight = b.maxWidth < (widget.english ? 760 : 610),
          tiny = b.maxWidth < 440;
      final short = b.maxHeight < 290;
      Widget action(String key, IconData icon,
              {bool? iconOnly, bool primary = false, bool selected = false}) =>
          StudioAction(
              _label(key), icon, _enabled(key) ? () => _action(key) : null,
              key: ValueKey('sheet-action-$key'),
              tip: key == '保存派生版本' ? _saveHint : null,
              iconOnly: iconOnly ?? tight,
              primary: primary,
              selected: selected);
      final showPlot = chart && !plotPending;
      return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        if (b.maxHeight >= 146)
          Wrap(
              spacing: 2,
              runSpacing: 2,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                action('编辑 / 填充', Icons.edit_outlined, iconOnly: tiny),
                action('公式列', Icons.functions, iconOnly: tiny),
                action('联动图', Icons.show_chart,
                    selected: chart, iconOnly: tiny),
                if (widget.onCommand != null)
                  _menu('制图与制表', [
                    if (canAssignThreeColumns(columns)) ...threeColumnLayouts.keys,
                    '网格制图',
                    '光谱面扫描',
                    '科研图表',
                    if (const {'.csv', '.txt', '.tsv', '.dat'}.contains(
                        inputSuffix(widget.asset['name'] ?? ''))) '三元图',
                    '派生三线表'
                  ], compact: tiny || tight && short),
                _menu(
                    '行列操作',
                    [
                      '定位',
                      '检查输入',
                      '首行为表头',
                      '复制',
                      '粘贴',
                      '查找替换',
                      '类型转换',
                      '列统计与质检',
                      '升序',
                      '降序',
                      '筛选保留',
                      '插入行',
                      '插入列',
                      '删除行',
                      '删除列'
                    ],
                    compact: tiny || tight && short),
                _menu(
                    '曲线与计算',
                    [
                      '列单位',
                      '列物理量',
                      '有效数字',
                      '不确定度显示',
                      '修改公式',
                      '固定为数值',
                      '重算',
                      '坐标轴',
                      '出图范围',
                      '标注与局部放大',
                      '曲线属性',
                      '跨表对照',
                    ],
                    compact: tiny || tight && short),
              ]),
        const Divider(height: 1),
        if (busy && ModalRoute.isCurrentOf(context) != false)
          LinearProgressIndicator(minHeight: 2, value: progress),
        if (chart && plotPending)
          Text(_t('请重算或修复公式，再核对联动图。',
              'Repair and recalculate formulas to update the plot.')),
        if (status.isNotEmpty || unsafe)
          ConstrainedBox(
              constraints: BoxConstraints(maxHeight: b.maxHeight * .21),
              child: SingleChildScrollView(
                  child: Column(children: [
                if (status.isNotEmpty)
                  StudioNotice(status,
                      error: unsafe || _firstIssue != null,
                      onClose: unsafe
                          ? null
                          : () => _sheetChange(() => status = '')),
                if (unsafe && !busy)
                  Wrap(children: [
                    Text(_t('草稿未暂存，切换前请修复或撤销。',
                        'Unsaved changes. Fix or undo before switching.')),
                    StudioAction(_label('撤销'), Icons.undo,
                        undo.isEmpty ? null : () => run('撤销'),
                        key: const Key('undo-unsaved-sheet')),
                    StudioAction(_t('重试暂存', 'Retry draft'), Icons.refresh,
                        () async {
                      _sheetChange(() => busy = true);
                      try {
                        await syncSheet();
                        if (mounted) _sheetChange(() => status = '');
                      } catch (e) {
                        if (mounted) _sheetChange(() => status = '$e');
                      } finally {
                        if (mounted) _sheetChange(() => busy = false);
                      }
                    })
                  ])
              ]))),
        Expanded(
            child: AbsorbPointer(
                absorbing: busy,
                child: LayoutBuilder(builder: (_, box) {
                  final side = box.maxWidth >= 730 && box.maxHeight < 505;
                  final both = showPlot &&
                      (side && box.maxHeight >= 160 || box.maxHeight >= 332);
                  return Flex(
                      direction: side ? Axis.horizontal : Axis.vertical,
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        if (showPlot && box.maxHeight >= 140)
                          Expanded(
                              key: const ValueKey('sheet-plot'),
                              flex: 6,
                              child: _plot()),
                        if (!showPlot || both || box.maxHeight < 140)
                          Expanded(
                              key: const ValueKey('sheet-viewport'),
                              flex: 5,
                              child: grid())
                      ]);
                }))),
        const Divider(height: 1),
        Padding(
            padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 3),
            child: Row(children: [
              action('撤销', Icons.undo, iconOnly: true),
              action('重做', Icons.redo, iconOnly: true),
              if (showPlot)
                StudioAction(_t('框选行', 'Brush rows'), Icons.highlight_alt,
                    busy ? null : () => _sheetChange(() => brush = !brush),
                    iconOnly: tight,
                    selected: brush,
                    key: const Key('sheet-brush')),
              if (marked.isNotEmpty)
                action('清除高亮', Icons.deselect, iconOnly: true),
              Expanded(
                  child: Tooltip(
                      message: '${rows.length} × ${columns.length}  ·  $note',
                      child: Text(note,
                          textAlign: TextAlign.center,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(
                              color: colors.onSurfaceVariant,
                              fontSize: 12.5,
                              fontFeatures: const [
                                FontFeature.tabularFigures()
                              ])))),
              if (issues.isNotEmpty)
                StudioAction(_t('检查公式', 'Check formula'), Icons.error_outline,
                    busy ? null : _correctFirst,
                    iconOnly: true),
              StudioAction(
                  _t('打开列设置', 'Column settings'), Icons.view_column_outlined, widget.inspect,
                  iconOnly: true, key: const Key('sheet-inspect')),
              action('保存派生版本', Icons.save_outlined,
                  iconOnly: tiny, primary: canSaveVersion),
            ]))
      ]);
    }));
  }
}
