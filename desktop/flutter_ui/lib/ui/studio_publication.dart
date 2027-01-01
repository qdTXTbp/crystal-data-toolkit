part of 'publication.dart';

/// A plate editor for frozen results. Only the appearance is editable here.
/// Calculation ranges and units are never inferred from a zoomed page.
extension _StudioPublication on _PublicationDialogState {
  String _tr(String zh, String en) => widget.english ? en : zh;
  Map<String, dynamic> get _paper => {
        'width': width,
        'font': font,
        'dpi': dpi,
        'line': line,
        'decimals': digits,
        'mono': mono,
        'reverse': reverse,
        'legend': legend,
        'family': serif ? 'serif' : 'sans',
        'footnote': footnote,
        for (final key in _PublicationDialogState.extras.keys)
          key: selectedExtras.contains(key),
        if (_appearance.isNotEmpty) 'appearance': _appearance,
      };
  Map<String, dynamic> get _spec => {
        'project': widget.project,
        'kind': 'publication',
        'results': [record['id']],
        'options': _paper
      };
  void _applyPaper(Map props) {
    width = props['width'];
    dpi = props['dpi'];
    font = props['font'];
    digits = props['decimals'] ?? props['digits'];
    line = (props['line'] as num).toDouble();
    mono = props['mono'];
    legend = props['legend'];
    reverse = props['reverse'];
    serif = props['family'] == 'serif';
    footnote = props['footnote'] ?? '';
    _appearance = jsonDecode(jsonEncode(props['appearance'] ?? {}));
    restoreExtras(props);
    _invalidWidth = false;
    _fieldSeq++;
  }

  VolumeRun? _volumeTask(String intent) {
    if (!VolumeRun.supports(record['operation'])) return null;
    return VolumeRun(widget.api, {
      'project': widget.project,
      'asset': record['asset'],
      'operation': record['operation'],
    }, intent, result: record['id']);
  }

  void _refreshStyle(VoidCallback update, {bool history = false}) {
    if (busy) return;
    unawaited(_volume?.cancel());
    final oldId = record['id'];
    final old = jsonEncode(_paper);
    _paint(() {
      update();
      if (record['id'] != oldId) {
        _undoStyle.clear();
        _redoStyle.clear();
      } else if (!history && old != jsonEncode(_paper)) {
        _undoStyle.add(jsonDecode(old));
        if (_undoStyle.length > 60) _undoStyle.removeAt(0);
        _redoStyle.clear();
      }
      error = null;
      _revision++;
      _queued = true;
    });
    _schedule?.cancel();
    _schedule =
        Timer(const Duration(milliseconds: 220), () => _render(_revision));
    if (oldId == record['id'] && old != jsonEncode(_paper)) {
      ToolDraftScope.read(context)
          ?.onChanged({'tool': 'publication', 'version': 1, ..._paper});
    }
  }

  void _history(bool redo) {
    final from = redo ? _redoStyle : _undoStyle;
    final to = redo ? _undoStyle : _redoStyle;
    if (from.isEmpty || busy || switching) return;
    to.add(jsonDecode(jsonEncode(_paper)));
    _refreshStyle(() => _applyPaper(from.removeLast()), history: true);
  }

  Future<void> _render(int rev) async {
    if (!mounted || rev != _revision || _rendering) return;
    _paint(() {
      _rendering = true;
      _queued = false;
      _volume = _volumeTask('proof');
    });
    final expected = record['params']?['provenance']?['output_sha256'];
    try {
      final proof = await PrintProof.preview(widget.api, _spec, volume: _volume);
      if (!mounted || _revision != rev) return;
      if (proof.rows.single['asset'] != record['asset'] ||
          (expected != null && proof.rows.single['sha256'] != expected)) {
        throw FormatException(_tr('归档的来源或输出已改变，请重新打开。',
            'The archived source or output changed. Reopen the result.'));
      }
      _paint(() {
        _proof = proof;
        _layers = proof.layers;
        error = null;
      });
    } catch (e) {
      if (mounted && rev == _revision)
        _paint(() {
          error = e is VolumeStopped ? _tr('预览已取消。', 'Preview cancelled.') : '$e';
          // Only keep the last valid preview of this result. It stays dimmed
          // and cannot authorize export following an error.
          _failedProofRevision = rev;
          if (e is FormatException || _proof?.rows.single['id'] != record['id']) {
            _proof = null;
          }
        });
    } finally {
      if (mounted) {
        _paint(() { _rendering = false; _volume = null; });
        if (_queued && _schedule?.isActive != true) _render(_revision);
      }
    }
  }

  bool get _ready =>
      _failedProofRevision != _revision &&
      !busy &&
      !switching &&
      !_rendering &&
      !_queued &&
      !_invalidWidth &&
      (_proof?.matches(_spec) ?? false);
  Future<void> _saveProof() async {
    if (!_ready) return;
    _paint(() {
      busy = true;
      error = null;
    });
    try {
      _volume = _volumeTask('export');
      final path = await _proof!.save(context, widget.api, widget.english,
          volume: _volume, onStart: () => _paint(() {}));
      if (mounted && path != null) Navigator.pop(context, path);
    } on VolumeStopped {
      _paint(() => error = _tr('已取消导出。', 'Export cancelled.'));
    } on ExportCancelled {
      // The checked proof can still be exported somewhere else.
    } catch (e) {
      if (mounted) _paint(() => error = '$e');
    } finally {
      if (mounted) _paint(() { busy = false; _volume = null; });
    }
  }

  void _pickSection(String id) {
    _paint(() => _section = id);
    if (_panelScroll.hasClients) _panelScroll.jumpTo(0);
    _page.currentState?.showProperties();
  }

  void _updateView(String key, dynamic value) => change(() {
        final copy = {..._appearance};
        if (key == 'legend' && copy['placements'] is Map) {
          final positions = Map.of(copy['placements'] as Map)..remove('legend');
          if (positions.isEmpty) {
            copy.remove('placements');
          } else {
            copy['placements'] = positions;
          }
        }
        if (value == null || value == '') {
          copy.remove(key);
        } else {
          copy[key] = value;
        }
        _appearance = copy;
      });
  void _place(PrintProof proof, String id, Offset? center) {
    if (!_ready || proof != _proof || proof.description['objects']?[id] == null) return;
    final next = Map<String,dynamic>.from(_appearance['placements'] ?? {});
    if (center == null) {
      if (next.remove(id) == null) return;
    } else {
      next[id] = [center.dx, center.dy];
    }
    _proofFocus.requestFocus();
    _updateView('placements', next.isEmpty ? null : next);
  }
  void _editLayer(String key, String field, dynamic value) {
    final edits = Map<String, dynamic>.from(_appearance['series'] ?? {});
    final layer = Map<String, dynamic>.from(edits[key] ?? {});
    if (value == null) {
      layer.remove(field);
    } else {
      layer[field] = value;
    }
    if (layer.isEmpty) {
      edits.remove(key);
    } else {
      edits[key] = layer;
    }
    _updateView('series', edits.isEmpty ? null : edits);
  }

  Widget _sourceList() {
    final english = widget.english;
    final c = Theme.of(context).colorScheme;
    Widget item(String key, IconData icon, String title, {String? sub}) {
      final selected = key == _section;
      return ListTile(
          key: ValueKey('print-object-$key'),
          dense: true,
          selected: selected,
          selectedTileColor: c.primaryContainer,
          selectedColor: c.onPrimaryContainer,
          contentPadding: const EdgeInsets.symmetric(horizontal: 9),
          minLeadingWidth: 22,
          horizontalTitleGap: 5,
          title: Text(title,
              style:
                  const TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
          leading: Icon(icon, size: 18),
          subtitle: sub == null
              ? null
              : Text(sub, style: const TextStyle(fontSize: 12)),
          onTap: busy || switching ? null : () => _pickSection(key));
    }

    return ListView(
        key: const PageStorageKey('publication-tree'),
        padding: const EdgeInsets.all(8),
        children: [
          StudioHeading(_tr('图层与对象', 'Layers & objects'),
              icon: Icons.layers_outlined),
          item('paper', Icons.description_outlined,
              _tr('版面与图注', 'Page & caption'),
              sub: '$width mm  ·  $dpi dpi'),
          if (plot != null)
            item('axes', Icons.grid_4x4, _tr('坐标轴与图例', 'Axes & legend')),
          for (final (i, s) in _layers.indexed)
            item('curve-${s["key"]}', Icons.show_chart,
                '${i + 1}  ${s["label"]}',
                sub:
                    '${s["points"]} ${_tr("点", "points")}${s["errors"] == true ? _tr(" · 含误差棒", " · errors") : ""}'),
          item('files', Icons.inventory_2_outlined,
              _tr('输出与保真度', 'Files & fidelity')),
          item('source', Icons.account_tree_outlined,
              _tr('来源与方法', 'Source & method')),
          if (records.length > 1) ...[
            const Divider(),
            StudioHeading(_tr('切换归档版本', 'Other archives')),
            for (final r in records)
              ListTile(
                  dense: true,
                  selected: r['id'] == record['id'],
                  key: ValueKey('print-record-${r["id"]}'),
                  contentPadding: const EdgeInsets.symmetric(horizontal: 8),
                  title: Text(proofTitle({
                    ...r,
                    'version': r['params']?['provenance']?['version'],
                    'method': r['operation'],
                    'name': widget.methods[r['operation']] ?? r['operation']
                  }, english)),
                  subtitle: Text(
                      '${(r["params"]?["provenance"]?["inputs"] as List?)?.firstOrNull?["name"] ?? r["asset"]}',
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis),
                  onTap: busy || switching || _invalidWidth
                      ? null
                      : () async {
                          await selectResult(r['id']);
                          if (mounted) _page.currentState?.showPage();
                        })
          ]
        ]);
  }

  Widget _check(
      String id, String caption, bool value, ValueChanged<bool> toggle) {
    return CheckboxListTile(
        key: ValueKey('print-check-$id'),
        title: Text(caption, style: const TextStyle(fontSize: 13)),
        dense: true,
        contentPadding: EdgeInsets.zero,
        controlAffinity: ListTileControlAffinity.leading,
        value: value,
        onChanged: busy ? null : (v) => change(() => toggle(v!)));
  }

  Widget _text(
      String name, String initial, String label, ValueChanged<String> update,
      {int length = 42}) {
    return Padding(
        padding: const EdgeInsets.symmetric(vertical: 6),
        child: TextFormField(
            key: ValueKey('print-$_fieldSeq-$name'),
            initialValue: initial,
            maxLength: length,
            decoration: InputDecoration(labelText: label, isDense: true),
            onChanged: update));
  }

  List<Widget> _pageControls() {
    final tr = _tr;
    final fitted = _proof?.description['table_layout']?['font'];
    return [
      StudioHeading(tr('版面与图注', 'Page & caption'),
          icon: Icons.description_outlined),
      Wrap(spacing: 5, runSpacing: 5, children: [
        for (final (label, w, f, l) in [
          (tr('单栏', 'Single'), 85, 8, 1.0),
          (tr('双栏', 'Double'), 180, 9, 1.0),
          ('A4', 170, 10, 1.5)
        ])
          ActionChip(
              key: ValueKey('print-preset-$w'),
              label: Text('$label $w'),
              onPressed: () => change(() {
                    width = w;
                    font = f;
                    line = l;
                    _invalidWidth = false;
                    _fieldSeq++;
                  }))
      ]),
      const SizedBox(height: 5),
      StudioNumber(
          tr('版宽', 'Width'), width, (v) => change(() => width = v.toInt()),
          key: ValueKey('print-width-$_fieldSeq'),
          units: 'mm',
          integer: true,
          min: 70,
          max: 220,
          invalid: (value) => _paint(() => _invalidWidth = value)),
      StudioChoice(tr('位图分辨率', 'Raster resolution'), dpi,
          {300: '300 dpi', 600: '600 dpi'}, (v) => change(() => dpi = v)),
      StudioChoice(
          tr('字体', 'Typeface'),
          serif,
          {false: tr('无衬线', 'Sans serif'), true: tr('衬线', 'Serif')},
          (v) => change(() => serif = v)),
      StudioChoice(
          tr('字号', 'Font size'),
          font,
          {
            for (final n in [7, 8, 9, 10]) n: '$n pt'
          },
          (v) => change(() => font = v)),
      if (fitted is num && fitted < font && _proof?.matches(_spec) == true)
        StudioNotice(tr('为保留表格内容，实际字号为 ${fitted.toStringAsFixed(1)} pt。加宽版面或减少小数位可放大字号。',
          'Table set at ${fitted.toStringAsFixed(1)} pt to fit. Increase the width or use fewer decimals.')),
      if (plot?.line == true)
        StudioChoice(
            tr('默认线宽', 'Default stroke'),
            line,
            {
              for (final n in [.6, 1.0, 1.5, 2.0]) n: '$n pt'
            },
            (v) => change(() => line = v)),
      StudioChoice(
          tr('表格小数位', 'Decimal places'),
          digits,
          {for (int n = 2; n <= 6; n++) n: '$n'},
          (v) => change(() => digits = v)),
      _text('footnote', footnote, tr('图注补充 / 表注', 'Caption note'),
          (v) => change(() => footnote = v),
          length: 160),
      _check('mono', tr('黑白打印', 'Monochrome'), mono, (v) => mono = v),
      if (_layers.isNotEmpty)
        _check('palette', tr('色觉友好色板', 'Color-vision friendly palette'),
            _appearance['palette'] == 'accessible', (v) {
          if (v) {
            mono = false;
            _appearance['palette'] = 'accessible';
          } else {
            _appearance.remove('palette');
          }
        }),
      const Divider(),
      PresetButtons(
          api: widget.api,
          domain: 'publication',
          value: _invalidWidth
              ? null
              : {
                  'width': width,
                  'font': font,
                  'line': line,
                  'dpi': dpi,
                  'mono': mono,
                  'legend': legend,
                  'reverse': reverse,
                  'digits': digits,
                  if (serif) 'family': 'serif',
                  if (footnote.trim().isNotEmpty) 'footnote': footnote,
                  for (final key in selectedExtras) key: true,
                },
          apply: (value) =>
              change(() => _applyPaper({...value, 'appearance': _appearance}))),
      Text(
          tr('预设只保存通用版式。单条曲线的设置仅用于当前版本。',
              'Presets retain page settings only. Series styling is attached to this version.'),
          style: Theme.of(context).textTheme.bodySmall),
    ];
  }

  List<Widget> _axisControls() {
    final data = record['data'];
    final tr = _tr;
    final prep = data['preprocessing'] != null;
    return [
      StudioHeading(tr('坐标轴与图例', 'Axes & legend'), icon: Icons.grid_4x4),
      if (_proof != null)
        StudioNotice(proofScope(_proof!.rows.single, widget.english)),
      Text(tr('标题前缀只用于标识。坐标范围、物理单位及误差值来自冻结结果，需要变更时请从源数据重算。',
          'Axis prefixes are display labels. To change the range, units or errors, return to the source and recalculate.')),
      if (_layers.isNotEmpty) ...[
        _text('x', _appearance['x'] ?? '', tr('X 标题前缀', 'X label prefix'),
            (v) => _updateView('x', v)),
        if (!prep)
          _text('y', _appearance['y'] ?? '', tr('Y 标题前缀', 'Y label prefix'),
              (v) => _updateView('y', v))
      ],
      if (_layers.isNotEmpty && data['rows'] is List && (data['rows'] as List).isNotEmpty &&
          data['rows'][0] is Map && (data['rows'][0] as Map).containsKey('peak_id') &&
          data['baseline_counts'] == null)
        StudioChoice<String>(
          tr('峰标注', 'Peak labels'), _appearance['peakLabels'] ?? 'number',
          {'number': tr('峰号', 'Peak ID'), 'position': tr('峰位', 'Position'),
            'none': tr('不标注', 'Off')},
          (v) => _updateView('peakLabels', v == 'number' ? null : v)),
      if (plot?.reverse == true)
        _check('reverse', tr('反向显示 X 轴', 'Reverse X axis'), reverse,
            (v) => reverse = v),
      if (plot?.legend == true) ...[
        _check('legend', tr('显示图例', 'Show legend'), legend, (v) => legend = v),
        if (legend && _layers.isNotEmpty && !prep)
          StudioChoice<String>(
              tr('图例位置', 'Legend location'),
              _appearance['placements']?['legend'] != null ? 'manual' : _appearance['legend'] ?? 'above',
              {
                if (_appearance['placements']?['legend'] != null)
                  'manual': tr('手动定位', 'Manual position'),
                'above': tr('图框上方', 'Above'),
                'left': tr('图内左上', 'Inside, left'),
                'right': tr('图内右上', 'Inside, right')
              },
              (v) { if (v != 'manual') _updateView('legend', v); })
      ],
      if (_layers.isEmpty)
        Text(tr('该专业图件使用独立绘制规则，图层由分析结果确定。',
            'The source analysis controls this specialist plot.'))
    ];
  }

  List<Widget> _curveControls(Map item) {
    final key = item['key'] as String;
    final layer = (_appearance['series']?[key] as Map?) ?? {};
    final tr = _tr;
    return [
      StudioHeading('${item["label"]}', icon: Icons.show_chart),
      StudioValue(tr('数据点', 'Points'), item['points']),
      StudioValue(
          tr('坐标组', 'Axes'),
          item['side'] == 'right'
              ? tr('右 Y 轴', 'Right Y')
              : '${item["panel"] + 1}'),
      if (mono)
        StudioNotice(tr('已启用黑白打印。颜色只在彩色模式下生效。',
            'Colors are ignored while printing in monochrome.')),
      const Divider(),
      StudioHeading(tr('曲线颜色', 'Stroke color')),
      Wrap(spacing: 6, runSpacing: 6, children: [
        for (final color in [
          '#1758D1',
          '#0072B2',
          '#008466',
          '#D55E00',
          '#AC4774',
          '#6E55A0',
          '#626B78',
          '#222222'
        ])
          Semantics(
              label: color,
              button: true,
              selected: layer['color'] == color,
              child: Tooltip(
                  message: color,
                  child: InkWell(
                      key: ValueKey('print-ink-$color'),
                      onTap: () => _editLayer(key, 'color', color),
                      borderRadius: BorderRadius.circular(6),
                      child: Container(
                          height: 31,
                          width: 31,
                          decoration: BoxDecoration(
                              color: Color(
                                  int.parse(color.substring(1), radix: 16) +
                                      0xff000000),
                              borderRadius: BorderRadius.circular(6)),
                          child: layer['color'] == color
                              ? const Icon(Icons.check,
                                  color: Colors.white, size: 19)
                              : null))))
      ]),
      const SizedBox(height: 8),
      StudioChoice<String>(
          tr('线型', 'Pattern'),
          layer['dash'] ?? '',
          {
            '': tr('自动', 'Automatic'),
            'solid': tr('实线', 'Solid'),
            'dash': tr('虚线', 'Dashed'),
            'dot': tr('点线', 'Dotted'),
            'dashdot': tr('点划线', 'Dash-dot')
          },
          (v) => _editLayer(key, 'dash', v == '' ? null : v)),
      StudioChoice<double>(
          tr('线宽', 'Stroke'),
          (layer['width'] as num?)?.toDouble() ?? 0,
          {
            0: tr('沿用版式', 'Page default'),
            for (final n in [.4, .6, 1.0, 1.5, 2.0, 3.0]) n: '$n pt'
          },
          (v) => _editLayer(key, 'width', v == 0 ? null : v)),
      if (item['errors'] == true) ...[
        StudioChoice<int>(
            tr('误差棒端帽', 'Error bar cap'),
            (layer['cap'] as num?)?.toInt() ?? 2,
            {for (int n = 1; n <= 6; n++) n: '$n pt'},
            (v) => _editLayer(key, 'cap', v)),
        Text(tr('仅改变端帽的印刷宽度，误差值沿用原表。',
            'Cap width does not change the measurement error.'))
      ],
      StudioAction(
          tr('恢复图层默认样式', 'Reset layer style'),
          Icons.restart_alt,
          layer.isEmpty
              ? null
              : () {
                  final source =
                      Map<String, dynamic>.from(_appearance['series'])
                        ..remove(key);
                  _updateView('series', source.isEmpty ? null : source);
                })
    ];
  }

  List<Widget> _files() {
    final tr = _tr;
    return [
      StudioHeading(tr('输出与保真度', 'Files & fidelity'),
          icon: Icons.inventory_2_outlined),
      Text(
          'PNG · SVG · PDF\nCSV · XLSX · LaTeX · HTML\n${tr("图注、原始参数与校验清单", "Caption, parameters & manifest")}'),
      for (final e in _PublicationDialogState.extras.entries)
        _check(
            e.key,
            widget.english
                ? ({
                      'transparent': 'Transparent (except EPS)',
                      'docx': 'Word table'
                    }[e.key] ??
                    e.value)
                : e.value,
            selectedExtras.contains(e.key), (v) {
          if (v) {
            selectedExtras.add(e.key);
          } else {
            selectedExtras.remove(e.key);
          }
        }),
      StudioValue(
          tr('预览', 'Preview'), '150 dpi  ·  ${tr("白纸", "white paper")}'),
      StudioValue(
          tr('位图宽', 'Raster width'), '≈ ${(width * dpi / 25.4).round()} px'),
      StudioValue(tr('色彩', 'Color'), tr('RGB · 无 ICC', 'RGB · no ICC')),
      const Divider(),
      Text(tr(
          'SVG 字形转路径。PDF 使用嵌入字体。照片、部分网格和色度背景会嵌入位图。实际矢量与位图组成、字体嵌入状态及尺寸见包内 manifest.json。',
          'SVG text is outlined. PDF uses embedded fonts. Photos and certain grids and backgrounds are raster. See manifest.json for the actual composition, fonts and pixel dimensions.')),
      if (selectedExtras.contains('eps'))
        StudioNotice(
            tr('EPS 不保留半透明效果，请核对叠加线条。',
                'EPS cannot retain partial transparency. Check overlaps.'),
            warning: true)
    ];
  }

  List<Widget> _origin() {
    final data = record['data'];
    final trace = record['params']?['provenance'];
    final tr = _tr;
    return [
      StudioHeading(tr('来源与方法', 'Source & method'),
          icon: Icons.account_tree_outlined),
      Text('${data["summary"]}'),
      StudioValue(tr('结果 ID', 'Result ID'), record['id'], copy: true),
      StudioValue(tr('上游版本', 'Parent result'), trace?['parent'], copy: true),
      if (_proof != null)
        StudioValue(tr('分析范围', 'Scope'),
            proofScope(_proof!.rows.single, widget.english)),
      StudioValue('SHA-256', trace?['output_sha256'], copy: true),
      for (final item in (trace?['inputs'] as List?) ?? []) ...[
        const Divider(),
        SelectableText('${item["name"]}'),
        StudioValue('SHA-256', item['sha256'], copy: true)
      ],
      for (final warning in data['warnings'] ?? [])
        StudioNotice('$warning', warning: true),
      StudioHeading(tr('计算参数', 'Parameters')),
      SelectableText(
          const JsonEncoder.withIndent('  ')
              .convert({...record['params'] as Map}..remove('provenance')),
          style: const TextStyle(fontSize: 12.5))
    ];
  }

  Widget _controller() {
    final frame = _page.currentState;
    final compact = frame?.compact == true;
    final item =
        _layers.where((s) => _section == 'curve-${s["key"]}').firstOrNull;
    final controls = switch (_section) {
      'source' => _origin(),
      'axes' => _axisControls(),
      'files' => _files(),
      _ => item == null ? _pageControls() : _curveControls(item)
    };
    return ListView(
        controller: _panelScroll,
        padding: const EdgeInsets.fromLTRB(14, 6, 14, 20),
        children: [
          if (compact || frame?.medium == true)
            Wrap(spacing: 4, children: [
              for (final (key, name) in [
                ('paper', _tr('版面', 'Page')),
                if (plot != null) ('axes', _tr('轴与图例', 'Axes')),
                ('files', _tr('格式', 'Files'))
              ])
                TextButton(
                    onPressed: () => _pickSection(key), child: Text(name))
            ]),
          ...controls,
          if (compact) ...[
            const SizedBox(height: 7),
            StudioAction(_tr('查看画布', 'View page'), Icons.preview_outlined,
                () => _page.currentState?.showPage())
          ]
        ]);
  }

  Widget _studioPublication() {
    final tr = _tr;
    final en = widget.english;
    final proof = _proof;
    final trace = record['params']?['provenance'];
    final source = proof?.rows.single['file'] ??
        (trace?['inputs'] as List?)?.firstOrNull?['name'] ??
        record['asset'];
    final heading = proofTitle({
      ...record,
      'name': widget.methods[record['operation']] ?? record['operation'],
      'method': record['operation'],
      'version': trace?['version']
    }, en);
    final short = MediaQuery.sizeOf(context).width < 540;
    final blocked = switching
        ? tr('正在切换归档版本，请稍候。', 'Switching versions. Please wait.')
        : busy
            ? tr('正在导出，请稍候。', 'Exporting. Please wait.')
            : null;
    final widthHint = tr('请在版面中输入 70–220 mm 的整数版宽。',
        'Enter an integer width between 70 and 220 mm.');
    final ready = _ready;
    String? saveHint() {
      if (ready) return null;
      if (blocked != null) return blocked;
      if (_invalidWidth) return widthHint;
      if (_rendering || _queued) {
        return tr('正在更新预览，请稍候。', 'Updating the preview. Please wait.');
      }
      return tr('请先重试预览，确认版式后再导出。',
          'Retry the preview and check the layout before exporting.');
    }

    return ProofFrame(
        key: _page,
        english: en,
        title: '${tr("出版图表", "Publication")} · $source  /  $heading',
        summary:
            '$width mm  ·  $dpi dpi${proof == null ? "" : "  ·  ${proofScope(proof.rows.single, en)}"}',
        busy: busy || switching,
        working: _queued || _rendering,
        error: _invalidWidth ? widthHint : error,
        onRetry: _invalidWidth
            ? () => _pickSection('paper')
            : busy || switching
                ? null
                : () => change(() {}),
        leftName: tr('图层', 'Layers'),
        rightName: tr('属性', 'Properties'),
        left: _sourceList(),
        // Use ProofFrame's actual pane mode, including the dialog insets.
        right: LayoutBuilder(builder: (context, box) => _controller()),
        page: Stack(fit: StackFit.expand, children: [
          if (proof?.image != null)
            Opacity(
                opacity: ready || busy ? 1 : .4,
                child: ProofImage(
                    bytes: proof!.image!,
                    objects: proof.description['objects'] ?? const {},
                    place: ready ? (id,center) => _place(proof,id,center) : null,
                    width: proof.description['options']['width'],
                    english: en,
                    transparent: selectedExtras.contains('transparent')))
          else if (error == null)
            const Center(child: CircularProgressIndicator())
          else
            const Center(child: Icon(Icons.broken_image_outlined, size: 42)),
          if (_rendering || _queued || _invalidWidth || switching)
            Center(
                child: Material(
                    color: Theme.of(context).colorScheme.surface,
                    elevation: 2,
                    borderRadius: BorderRadius.circular(8),
                    child: Padding(
                        padding: const EdgeInsets.symmetric(
                            horizontal: 14, vertical: 9),
                        child: Text(_invalidWidth
                            ? tr('版宽无效', 'Invalid width')
                            : tr('正在更新预览…', 'Updating proof…')))))
        ]),
        actions: [
          if (_volume?.started == true && !_queued)
            StudioAction(
                _volume!.stopping ? tr('正在停止…', 'Stopping…') : tr('取消任务', 'Cancel task'),
                Icons.stop_circle_outlined,
                _volume!.stopping ? null : () {
                  unawaited(_volume?.cancel());
                  _paint(() {});
                },
                key: const Key('volume-stop')),
          StudioAction(
              tr('撤销版式', 'Undo style'),
              Icons.undo,
              (_undoStyle.isEmpty || busy || switching)
                  ? null
                  : () => _history(false),
              tip: blocked ??
                  (_undoStyle.isEmpty
                      ? tr('没有可撤销的版式修改。', 'No layout changes to undo.')
                      : null),
              iconOnly: true,
              key: const Key('print-undo')),
          StudioAction(
              tr('重做版式', 'Redo style'),
              Icons.redo,
              (_redoStyle.isEmpty || busy || switching)
                  ? null
                  : () => _history(true),
              tip: blocked ??
                  (_redoStyle.isEmpty
                      ? tr('没有可重做的版式修改。', 'No layout changes to redo.')
                      : null),
              iconOnly: true,
              key: const Key('print-redo')),
          const SizedBox(width: 7),
          StudioAction(
              short ? tr('保存', 'Save') : tr('选择位置并导出', 'Choose destination'),
              Icons.save_alt_outlined,
              ready ? _saveProof : null,
              tip: saveHint(),
              primary: ready,
              key: const Key('print-save'))
        ]);
  }
}
