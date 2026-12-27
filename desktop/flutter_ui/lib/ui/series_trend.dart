import 'dart:math' as math;

import 'package:flutter/material.dart';
import '../theme.dart' show Dim;

import '../api.dart';

const seriesTrendPath = '/api/desktop/spectroscopy/trend';
const seriesTrendOp = 'series_trend';

bool hasSeriesTrend(Map? metadata) =>
    metadata?['opus']?['series'] is Map ||
    (metadata?['spc']?['count'] as int? ?? 0) > 1;

const _metrics = {
  'height': ('峰高', 'Height'),
  'position': ('峰位', 'Position'),
  'width': ('半高全宽', 'FWHM'),
  'area': ('积分面积', 'Area'),
  'height_ratio': ('峰高比', 'Height ratio'),
  'area_ratio': ('面积比', 'Area ratio'),
};

String _metric(String key, bool english) {
  final names = _metrics[key]!;
  return english ? names.$2 : names.$1;
}

class SeriesTrendDialog extends StatefulWidget {
  const SeriesTrendDialog({super.key, required this.api, required this.project,
      required this.asset, required this.english, this.parent, this.workflowOptions});
  final Api api;
  final String project;
  final Map asset;
  final bool english;
  final Map? parent;
  final Map? workflowOptions;

  @override
  State<SeriesTrendDialog> createState() => _SeriesTrendDialogState();
}

class _SeriesTrendDialogState extends State<SeriesTrendDialog> {
  bool get _template => widget.workflowOptions != null;
  Map get _meta => widget.asset['metadata'];
  bool get _opus => _meta['opus']?['series'] is Map;
  Map get _series => _opus ? _meta['opus']['series'] : _meta['spc'];
  int get _selected => (_series['selected'] as List? ?? const []).length;
  late String _metricKey, _coordinate, _scope, _baseline, _polarity;
  final _fields = <String, String>{};
  late bool _reference;
  bool get _ratio => _metricKey.endsWith('_ratio');
  bool _busy = false;
  String? _error;
  Map<String, dynamic>? _reviewed;
  Map? _preview;
  String tr(String zh, String en) => widget.english ? en : zh;

  @override
  void initState() {
    super.initState();
    final Map p = widget.workflowOptions ?? widget.parent?['data']?[seriesTrendOp]?['options'] ??
        widget.parent?['params'] ?? const {};
    _metricKey = p['metric'] ?? 'height';
    _coordinate = p['coordinate'] ?? (_template ? '' : 'frame');
    _scope = p['scope'] ?? (_template ? '' : 'selected');
    _baseline = p['baseline'] ?? 'linear';
    _polarity = p['polarity'] ?? 'positive';
    _reference = p['reference'] != null || _ratio;
    for (final key in ['lo', 'hi']) {
      _fields[key] = p[key]?.toString() ?? '';
      _fields['ref_$key'] = p['reference']?[key]?.toString() ?? '';
    }
  }

  Map<String, double> _bounds(String prefix) {
    final lo = double.tryParse(_fields['${prefix}lo']!);
    final hi = double.tryParse(_fields['${prefix}hi']!);
    if (lo == null || hi == null || !lo.isFinite || !hi.isFinite || lo >= hi) {
      throw FormatException(tr('请填入有效的区间，下限须小于上限。',
          'Enter finite bounds with the lower limit below the upper limit.'));
    }
    return {'lo': lo, 'hi': hi};
  }

  Map<String, dynamic> _options() {
    if (_scope.isEmpty || _coordinate.isEmpty) {
      throw FormatException(tr('请明确选择处理范围和趋势横轴。', 'Select a frame scope and trend axis.'));
    }
    if (!_template && (_scope == 'selected' ? _selected : _series['count'] as int) < 2) {
      throw FormatException(tr('至少需要两帧。可明确选择全部帧，或重新导入多个通道。',
          'At least two frames required. Select all frames or reimport more channels.'));
    }
    final main = _bounds('');
    final ref = _reference ? _bounds('ref_') : null;
    if (ref != null && main['lo']! < ref['hi']! && ref['lo']! < main['hi']!) {
      throw FormatException(tr('主窗与参考窗不能重叠，可共用一个端点。',
          'The windows may share an endpoint but cannot overlap.'));
    }
    return {
      ...main, 'baseline': _baseline, 'polarity': _polarity,
      if (ref != null) 'reference': ref,
      'scope': _scope, 'coordinate': _coordinate, 'metric': _metricKey,
    };
  }

  Future<void> _submit() async {
    if (_busy) return;
    if (_template) {
      try {
        Navigator.pop(context, _options());
      } on FormatException catch (e) {
        setState(() => _error = e.message);
      }
      return;
    }
    final save = _preview != null;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final options = _reviewed ?? _options();
      final reply = await widget.api.postJson(seriesTrendPath, {
        'project': widget.project, 'asset': widget.asset['id'], 'options': options,
        if (widget.parent != null) 'parent': widget.parent!['id'],
        'action': save ? 'save' : 'preview',
        if (save) 'review_sha256': _preview!['review_sha256'],
      }) as Map<String, dynamic>;
      if (!mounted) return;
      if (save) {
        Navigator.pop(context, reply);
      } else {
        final hash = reply['review_sha256'];
        if (hash is! String || hash.isEmpty || reply['rows'] is! List ||
            reply[seriesTrendOp]?['valid'] is! int) {
          throw FormatException(tr('预览不完整，请重新计算。', 'Incomplete preview. Please retry.'));
        }
        setState(() {
          _reviewed = options;
          _preview = reply;
        });
      }
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Widget _choice(String title, String value, Map<String, String> choices, ValueChanged<String> update) {
    return Padding(padding: const EdgeInsets.only(top: 12),
        child: InputDecorator(
            decoration: InputDecoration(labelText: title, isDense: true),
            child: DropdownButtonHideUnderline(child: DropdownButton<String>(
                isExpanded: true, isDense: true, value: choices.containsKey(value) ? value : null,
                hint: Text(tr('请选择', 'Select')),
                items: [
                  for (final entry in choices.entries)
                    DropdownMenuItem(value: entry.key, child: Text(entry.value, overflow: TextOverflow.ellipsis))
                ],
                onChanged: _busy ? null : (v) => setState(() {
                  _error = null;
                  update(v!);
                })))));
  }

  Widget _window(String title, String prefix) {
    return Padding(padding: const EdgeInsets.only(top: 14),
        child: Row(children: [
          for (final side in ['lo', 'hi']) ...[
            if (side == 'hi') const SizedBox(width: 12),
            Expanded(child: TextFormField(
                key: ValueKey('$prefix$side'), initialValue: _fields['$prefix$side'],
                enabled: !_busy,
                decoration: InputDecoration(labelText: '$title · ${side == "lo" ? tr("下限", "Lower") : tr("上限", "Upper")}'),
                onChanged: (v) => _fields['$prefix$side'] = v.trim())),
          ],
        ]));
  }

  Widget _settings() {
    final range = _template ? null : _meta['range'] as List?;
    final total = _template ? 0 : _series['count'] as int;
    final available = !_template && _scope == 'selected' ? _selected : total;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      if (_template)
        Text(tr('按每份原始光谱的横轴单位填写窗口。全局通道只用于质检与其他节点。序列按原始帧序处理，逐样品复核后保存。SRT 和时间中点仅适用于 OPUS。',
            'Use original axis units. The global channel applies only to quality checks and other nodes. Review each series in frame order. SRT and midpoint are OPUS only.'))
      else SelectableText([
        widget.asset['name'],
        if (_opus) 'OPUS · ${_meta["opus"]["id"]}' else 'SPC',
        if (range != null) range.join(' – '),
        _meta['axis'] ?? '', _opus ? _meta['opus']['unit'] : _series['signal'],
      ].join(' · ')),
      _choice(tr('处理范围', 'Frame scope'), _scope, {
        'selected': _template ? tr('仅归档时选中的帧', 'Only frames selected at import')
            : tr('已选通道 · $_selected 帧', 'Selected channels · $_selected frames'),
        'all': _template ? tr('原件全部帧（含未选帧，OPUS 限当前块）', 'All frames including unselected, OPUS within this block')
            : _opus ? tr('本 OPUS 块全部 $total 帧（含未选帧）', 'All $total frames in this block, including unselected')
            : tr('SPC 全部 $total 帧（含未选帧）', 'All $total SPC spectra, including unselected'),
      }, (v) => _scope = v),
      if (!_template) Text(available < 2
          ? tr('至少需要两帧。可明确选择全部帧或重新导入更多通道。', 'At least two frames required. Choose all or reimport more channels.')
          : tr('按原始帧序计算，帧号从 1 开始，与通道排序无关。', 'Original frame order from 1, independent of channel order.'),
          style: TextStyle(color: available < 2 ? Theme.of(context).colorScheme.error : null)),
      _choice(tr('趋势横轴', 'Trend axis'), _coordinate, {
        'frame': tr('原始帧号', 'Original frame number'),
        'z': _template ? tr('SPC 原生 Z 或 OPUS 结束时间 ERT (s)', 'SPC native Z or OPUS ERT (s)')
            : _opus ? tr('结束时间 ERT (s)', 'End time ERT (s)') : tr('SPC 原生 Z 坐标', 'Native SPC Z'),
        if (_template || _opus) ...{
          'srt': tr('开始时间 SRT (s)', 'Start time SRT (s)'),
          'mid': tr('时间中点 (SRT + ERT) / 2 (s)', 'Midpoint (SRT + ERT) / 2 (s)'),
        },
      }, (v) => _coordinate = v),
      _choice(tr('趋势指标', 'Trend metric'), _metricKey, {
        for (final key in _metrics.keys) key: _metric(key, widget.english)
      }, (v) {
        _metricKey = v;
        if (_ratio) _reference = true;
      }),
      _choice(tr('峰方向', 'Polarity'), _polarity, {
        'positive': tr('正峰', 'Positive peak'), 'negative': tr('负峰', 'Negative peak')
      }, (v) => _polarity = v),
      _choice(tr('基线', 'Baseline'), _baseline, {
        'linear': tr('线性基线', 'Linear'), 'none': tr('不扣基线', 'None')
      }, (v) => _baseline = v),
      _window(tr('主窗', 'Main window'), ''),
      CheckboxListTile(
          controlAffinity: ListTileControlAffinity.leading,
          contentPadding: EdgeInsets.zero, value: _reference,
          onChanged: _busy || _ratio ? null : (v) => setState(() => _reference = v == true),
          title: Text(_ratio ? tr('参考窗（比值必需）', 'Reference window required for ratios')
              : tr('同时计算参考窗', 'Include a reference window'))),
      if (_reference) ...[
        Text(tr('参考窗沿用主窗的峰方向与基线。比值 = 主窗 / 参考窗。',
            'Same polarity and baseline in both windows. Ratio = main / reference.')),
        _window(tr('参考窗', 'Reference'), 'ref_'),
      ],
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final preview = _preview;
    final allowed = preview == null || (preview[seriesTrendOp]['valid'] as int) >= 2;
    return PopScope(
        canPop: !_busy,
        child: Dialog(insetPadding: const EdgeInsets.all(18),
            child: SizedBox(width: preview == null ? 670 : 990, height: 810,
                child: Padding(padding: const EdgeInsets.all(18),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Text(_template ? tr('序列特征窗趋势 · 模板参数', 'Series window trends · Template')
              : tr('序列特征窗趋势', 'Series window trends'), style: Theme.of(context).textTheme.titleLarge),
          if (_busy) const LinearProgressIndicator(),
          Expanded(child: SingleChildScrollView(
              key: ValueKey(preview != null),
              padding: const EdgeInsets.symmetric(vertical: 12),
              child: preview == null ? _settings() : Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                    Text(preview['summary'].toString()),
                    SeriesTrendView(data: preview, english: widget.english),
                  ]))),
          if (_error != null) SelectableText(_error!, maxLines: 3,
              style: TextStyle(color: Theme.of(context).colorScheme.error)),
          Wrap(alignment: WrapAlignment.end, spacing: 8, children: [
            TextButton(onPressed: _busy ? null : () => Navigator.pop(context), child: Text(tr('取消', 'Cancel'))),
            if (preview != null)
              OutlinedButton(onPressed: _busy ? null : () => setState(() {
                _preview = null;
                _reviewed = null;
                _error = null;
              }), child: Text(tr('修改参数', 'Edit settings'))),
            FilledButton.icon(
                onPressed: _busy || !allowed ? null : _submit,
                icon: Icon(_template ? Icons.check : preview == null ? Icons.show_chart : Icons.save_outlined),
                label: Text(_template ? tr('应用参数', 'Apply settings')
                    : preview == null ? tr('预览趋势', 'Preview trend') : tr('确认保存', 'Confirm and save'))),
          ]),
        ])))));
  }
}

class SeriesTrendView extends StatefulWidget {
  const SeriesTrendView({super.key, required this.data, required this.english, this.tableOnly = false});
  final Map data;
  final bool english, tableOnly;

  @override
  State<SeriesTrendView> createState() => _SeriesTrendViewState();
}

class _SeriesTrendViewState extends State<SeriesTrendView> {
  final _vertical = ScrollController();
  final _horizontal = ScrollController();
  int? _picked;
  List get rows => widget.data['rows'];
  Map get info => widget.data[seriesTrendOp];
  String tr(String zh, String en) => widget.english ? en : zh;
  double _height = 38;

  @override
  void dispose() {
    _vertical.dispose();
    _horizontal.dispose();
    super.dispose();
  }

  void _pick(int i, {bool scroll = false}) {
    setState(() => _picked = i);
    if (scroll && _vertical.hasClients) {
      final pos = _vertical.position;
      final center = (i + .5) * _height - pos.viewportDimension / 2;
      _vertical.jumpTo(center.clamp(0.0, pos.maxScrollExtent).toDouble());
    }
  }

  Map<String, String> get _columns {
    final opus = info['format'] == 'OPUS';
    return {
      'frame': tr('帧号', 'Frame'), 'channel': tr('通道', 'Channel'),
      'coordinate': tr('横坐标', 'Coordinate'),
      info['metric'] as String: _metric(info['metric'], widget.english),
      'status': tr('状态', 'Status'), 'segment': tr('分段', 'Segment'),
      if (opus) ...{'run': 'RUN', 'srt': 'SRT (s)', 'ert': 'ERT (s)'}
      else ...{'z': 'Z', 'z_unit': tr('Z 单位', 'Z unit'), 'w': 'W',
        'w_unit': tr('W 单位', 'W unit'), 'plane': tr('切面', 'Plane')},
      'count': tr('主窗点数', 'Main points'),
      for (final key in ['position', 'height', 'width', 'area'])
        key: _metric(key, widget.english),
      if (info['options']?['reference'] != null) ...{
        'ref_count': tr('参考点数', 'Ref. points'),
        for (final key in ['position', 'height', 'width', 'area'])
          'ref_$key': '${tr("参考", "Ref. ")}${_metric(key, widget.english)}',
        for (final key in ['height_ratio', 'area_ratio'])
          key: _metric(key, widget.english),
      },
    };
  }

  Widget _table(Map<String, String> columns) {
    final colors = Theme.of(context).colorScheme;
    _height = math.max(38.0, MediaQuery.textScalerOf(context).scale(15) + 16);
    double width(String key) => key == 'status' ? 230 : 128;
    final total = columns.keys.fold<double>(0, (n, key) => n + width(key));
    Widget row(int i) {
      final header = i < 0;
      final values = header ? columns : rows[i] as Map;
      return Material(
          color: header ? colors.primaryContainer
              : _picked == i ? colors.secondaryContainer
              : i.isEven ? colors.surface : colors.surfaceContainerLow,
          child: InkWell(
              onTap: header ? null : () => _pick(i),
              child: Row(children: [
                for (final key in columns.keys)
                  SizedBox(width: width(key), height: _height,
                      child: Padding(padding: const EdgeInsets.symmetric(horizontal: 6),
                          child: Align(alignment: Alignment.centerLeft,
                              child: Tooltip(message: values[key]?.toString() ?? '—',
                                  child: Text(values[key]?.toString() ?? '—',
                                      maxLines: 1, overflow: TextOverflow.ellipsis,
                                      style: TextStyle(fontWeight: header ? FontWeight.w600 : null,
                                          color: !header && values['segment'] == null && key == 'status'
                                              ? colors.error : null))))))
              ])));
    }
    return SizedBox(height: _height + (widget.tableOnly ? 410 : 254),
        child: ScrollConfiguration(
            behavior: ScrollConfiguration.of(context).copyWith(scrollbars: false),
            child: Scrollbar(
                controller: _vertical, thumbVisibility: true,
                notificationPredicate: (n) => n.metrics.axis == Axis.vertical,
                child: Scrollbar(
                    controller: _horizontal, thumbVisibility: true,
                    notificationPredicate: (n) => n.metrics.axis == Axis.horizontal,
                    child: SingleChildScrollView(
                        controller: _horizontal, scrollDirection: Axis.horizontal,
                        child: SizedBox(width: total, child: Column(children: [
                          row(-1),
                          Expanded(child: ListView.builder(
                              controller: _vertical, itemExtent: _height, itemCount: rows.length,
                              itemBuilder: (_, i) => row(i))),
                          const SizedBox(height: 12),
                        ])))))));
  }

  @override
  Widget build(BuildContext context) {
    final columns = _columns;
    final options = info['options'] as Map;
    final picked = _picked;
    final ref = options['reference'];
    final theme = Theme.of(context);
    final valid = info['valid'] as int;
    final xLabel = !widget.english ? info['coordinate_label'] : switch (info['coordinate']) {
      'frame' => 'Original frame number',
      'srt' => 'Start time (s)',
      'mid' => 'Midpoint (s)',
      'z' when info['format'] == 'OPUS' => 'End time (s)',
      _ => info['coordinate_label'].toString().replaceAll('单位未声明', 'unit unspecified'),
    };
    final metricLabel = info['metric_label'].toString();
    final yLabel = widget.english
        ? _metric(info['metric'], true) + (metricLabel.contains(' (')
            ? metricLabel.substring(metricLabel.indexOf(' (')).replaceAll('信号单位未声明', 'signal unit unspecified') : '')
        : metricLabel;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      SelectableText([
        info['format'], if ((info['block'] ?? '') != '') info['block'],
        info['scope'] == 'all' ? tr('全部帧', 'All frames') : tr('已选帧', 'Selected frames'),
        tr('有效 $valid / ${info["total"]}', 'Valid $valid / ${info["total"]}'),
        '${options["lo"]} – ${options["hi"]} ${info["axis"]}',
        if (ref != null) '${tr("参考窗", "Reference")} ${ref["lo"]} – ${ref["hi"]}',
        options['polarity'] == 'negative' ? tr('负峰', 'Negative') : tr('正峰', 'Positive'),
        options['baseline'] == 'linear' ? tr('线性基线', 'Linear baseline') : tr('不扣基线', 'No baseline'),
        if ((info['signal'] ?? '') != '') info['signal'],
      ].join(' · ')),
      for (final w in widget.data['warnings'] as List? ?? const [])
        Text('$w', style: TextStyle(color: theme.colorScheme.error)),
      if (widget.tableOnly) Text('X · $xLabel   /   Y · $yLabel'),
      if (valid < 2)
        Text(tr('有效帧不足两帧，无法保存。请检查逐帧状态，调整窗口或横轴。',
            'At least two valid frames required. Review the table and adjust the windows or axis before saving.'),
            style: TextStyle(color: theme.colorScheme.error)),
      if (valid > 0 && !widget.tableOnly) ...[
        const SizedBox(height: 8),
        Text('Y · $yLabel', style: theme.textTheme.titleSmall),
        SizedBox(height: 228, child: LayoutBuilder(builder: (_, box) {
          final chart = _TrendPainter(rows, info['metric'], picked, theme.colorScheme);
          return GestureDetector(behavior: HitTestBehavior.opaque,
              onTapDown: (tap) {
                final hit = chart.nearest(tap.localPosition, box.biggest);
                if (hit != null) _pick(hit, scroll: true);
              },
              child: CustomPaint(painter: chart, size: box.biggest));
        })),
        Text('X · $xLabel', textAlign: TextAlign.center),
        Text(tr('按原帧序连线，缺值、分段或切面变化处断开。点选图中数据或表格行查看读数。',
            'Original frame order. Lines break at gaps, segment or plane changes. Pick a point or row for details.'),
            style: theme.textTheme.bodySmall),
      ],
      if (picked != null)
        SelectableText([
          for (final entry in columns.entries)
            if (rows[picked][entry.key] != null) '${entry.value} ${rows[picked][entry.key]}'
        ].join(' · ')),
      const SizedBox(height: 6),
      _table(columns),
    ]);
  }
}

class _TrendPainter extends CustomPainter {
  _TrendPainter(this.rows, this.metric, this.picked, this.colors) {
    for (final row in rows) {
      final x = row['coordinate'], y = row[metric];
      if (row['segment'] == null || x is! num || !x.isFinite || y is! num || !y.isFinite) {
        points.add(null);
        continue;
      }
      final p = Offset(x.toDouble(), y.toDouble());
      points.add(p);
      x0 = math.min(x0, p.dx);
      x1 = math.max(x1, p.dx);
      y0 = math.min(y0, p.dy);
      y1 = math.max(y1, p.dy);
    }
  }

  final List rows;
  final String metric;
  final int? picked;
  final ColorScheme colors;
  final points = <Offset?>[];
  double x0 = double.infinity, x1 = double.negativeInfinity;
  double y0 = double.infinity, y1 = double.negativeInfinity;

  Rect _area(Size s) => Rect.fromLTRB(84, 14, s.width - 35, s.height - 32);

  Offset _screen(Offset p, Rect rect) => Offset(
      x0 == x1 ? rect.center.dx : rect.left + (p.dx - x0) / (x1 - x0) * rect.width,
      y0 == y1 ? rect.center.dy : rect.bottom - (p.dy - y0) / (y1 - y0) * rect.height);

  int? nearest(Offset pos, Size size) {
    final rect = _area(size);
    int? hit;
    double radius = 20;
    for (final (i, p) in points.indexed) {
      if (p == null) continue;
      final distance = (_screen(p, rect) - pos).distance;
      if (distance < radius) {
        hit = i;
        radius = distance;
      }
    }
    return hit;
  }

  @override
  void paint(Canvas canvas, Size size) {
    final rect = _area(size);
    if (rect.width < 20 || !x0.isFinite) return;
    final grid = Paint()..color = colors.outlineVariant;
    final stroke = Paint()
      ..color = colors.primary
      ..strokeWidth = 1.5;
    void label(double value, Offset at, bool vertical) {
      final span = vertical ? (y1 - y0) : (x1 - x0);
      final digits = span.isFinite && span > 0 && value.isFinite && value != 0
          ? ((math.log(value.abs()) - math.log(span)) / math.ln10 + 3).ceil().clamp(5, 12).toInt() : 5;
      final text = TextPainter(
          text: TextSpan(text: value.toStringAsPrecision(digits),
              style: TextStyle(fontFamily: Dim.font, fontFamilyFallback: Dim.fallback, fontSize: 11, color: colors.onSurface)),
          textDirection: TextDirection.ltr)..layout();
      final left = vertical ? at.dx - text.width - 7 : at.dx - text.width / 2;
      text.paint(canvas, Offset(left.clamp(0.0, math.max(0.0, size.width - text.width)).toDouble(),
          vertical ? at.dy - text.height / 2 : at.dy + 7));
      text.dispose();
    }
    for (int j = 0; j <= 4; j++) {
      final y = rect.bottom - j / 4 * rect.height;
      if (y0 != y1 || j == 2) {
        canvas.drawLine(Offset(rect.left, y), Offset(rect.right, y), grid);
        label(y0 + j / 4 * (y1 - y0), Offset(rect.left, y), true);
      }
    }
    final ticks = (rect.width / 94).floor().clamp(1, 7).toInt();
    for (int j = 0; j <= ticks; j++) {
      if (x0 == x1 && j > 0) break;
      final x = x0 == x1 ? rect.center.dx : rect.left + j / ticks * rect.width;
      canvas.drawLine(Offset(x, rect.bottom), Offset(x, rect.top), grid);
      label(x0 + j / ticks * (x1 - x0), Offset(x, rect.bottom), false);
    }
    Offset? previous;
    for (final (i, p) in points.indexed) {
      if (p == null) {
        previous = null;
        continue;
      }
      final at = _screen(p, rect);
      if (previous != null && rows[i]['segment'] == rows[i-1]['segment'] &&
          rows[i]['plane'] == rows[i-1]['plane']) {
        canvas.drawLine(previous, at, stroke);
      }
      canvas.drawCircle(at, points.length > 150 ? 1.8 : 3.2, stroke);
      previous = at;
    }
    final i = picked;
    if (i != null && points[i] != null) {
      canvas.drawCircle(_screen(points[i]!, rect), 6, Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2
          ..color = colors.tertiary);
    }
  }

  @override
  bool shouldRepaint(_TrendPainter old) => old.rows != rows || old.metric != metric ||
      old.picked != picked || old.colors != colors;
}
