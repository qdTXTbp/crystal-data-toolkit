import 'dart:convert';
import 'package:flutter/material.dart';
import '../api.dart';
import 'sample_browser.dart';
import 'scientific_labels.dart';
import 'peak_review.dart' show FitSourcePlot;

const bandPath = '/api/desktop/gemology/bands';
const bandOp = 'absorption_bands';

class AbsorptionBandDialog extends StatefulWidget {
  const AbsorptionBandDialog(
      {super.key,
      required this.api,
      required this.project,
      required this.record,
      this.workflowUnit});
  final String? workflowUnit;
  final Api api;
  final String project;
  final Map record;
  @override
  State<AbsorptionBandDialog> createState() => _BandState();
}

class _BandState extends State<AbsorptionBandDialog> {
  late final Map input = widget.record['data'];
  late final Map previous =
      widget.workflowUnit == null ? widget.record['params'] : widget.record;
  late final String axis = input['axis'];
  late final String unit =
      widget.workflowUnit ?? (axis.contains('nm') ? 'nm' : 'cm⁻¹');
  late final num minimum =
      input['absorption_bands']?['x']?.first ?? input['rows'].first['x'];
  late final num maximum =
      input['absorption_bands']?['x']?.last ?? input['rows'].last['x'];
  late bool auto = previous['auto'] ?? true,
      linear = previous['baseline'] != 'none';
  late String threshold = (previous['threshold'] ?? 5).toString(),
      distance = (previous['distance'] ?? 0).toString();
  late final List<Map<String, String>> windows = [
    for (final b in previous['windows'] ?? []) window(b)
  ];
  bool busy = false;
  String? error;
  Map? preview;
  final key = GlobalKey();
  final scroll = ScrollController();
  final highlightKey = GlobalKey();
  late final Map? curve = _displayCurve();
  int selected = 0, revision = 0;
  bool stale = false;

  // The original absorbance record and a re-opened band calculation store
  // their curves differently. Preserve extrema for display; the area always
  // comes from the server's full-resolution, baseline-corrected integration.
  Map? _displayCurve() {
    final series = input['absorption_bands'];
    final rows = input['rows'] as List;
    final count = series == null ? rows.length : (series['x'] as List).length;
    if (count < 2) return null;
    final x = <num>[], y = <num>[];
    final step = (count / 1200).ceil();
    for (int start = 0; start < count; start += step) {
      int low = start, high = start;
      num? bottom, top;
      final end = (start + step).clamp(0, count);
      for (int i = start; i < end; i++) {
        final v = series == null ? rows[i]['absorbance'] : series['y'][i];
        if (v is! num || !v.isFinite) return null;
        if (bottom == null || v < bottom) {
          low = i;
          bottom = v;
        }
        if (top == null || v > top) {
          high = i;
          top = v;
        }
      }
      for (final i in ({start, low, high, end - 1}.toList()..sort())) {
        final value = series == null ? rows[i]['x'] : series['x'][i];
        if (value is! num ||
            !value.isFinite ||
            (x.isNotEmpty && value <= x.last)) return null;
        x.add(value);
        y.add(series == null ? rows[i]['absorbance'] : series['y'][i]);
      }
    }
    return {
      'axis': axis,
      'series': [
        {'x': x, 'y': y}
      ]
    };
  }

  void _selectRow(int index) {
    setState(() => selected = index);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted && highlightKey.currentContext != null) {
        Scrollable.ensureVisible(highlightKey.currentContext!, alignment: .1);
      }
    });
  }

  Widget _highlight(Map data) {
    final item = data['windows'][selected];
    final lo = item['lo'] as num, hi = item['hi'] as num;
    final area = data['rows'][selected]['积分面积 (A · $unit)'];
    return Container(
      key: highlightKey,
      width: double.infinity,
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: Theme.of(context).colorScheme.surfaceContainerLow,
        borderRadius: BorderRadius.circular(8),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text('点击下表任一行，查看对应的积分区间。',
            style: Theme.of(context).textTheme.labelMedium),
        SelectableText('第 ${selected + 1} 行 · 下限 $lo $unit　上限 $hi $unit'
            '${area == null ? "" : "　积分面积 $area A · $unit"}'),
        if (curve != null) ...[
          Text('原始吸光度 A · 高亮区间 · ${linear ? "端点连线扣底" : "以零为基线"}'),
          IgnorePointer(
              child: FitSourcePlot(
            source: curve!,
            window: (lo.toDouble(), hi.toDouble()),
            select: (_, __) {},
          )),
        ],
      ]),
    );
  }

  String? _windowIssue(Map<String, String> entry) {
    final lo = double.tryParse(entry['lo']!.trim().replaceAll('−', '-'));
    final hi = double.tryParse(entry['hi']!.trim().replaceAll('−', '-'));
    if (lo == null || hi == null || !lo.isFinite || !hi.isFinite) {
      return '请填写上下限，单位 $unit。';
    }
    if (hi <= lo) return '上限须大于下限。';
    if (unit == 'nm' && lo <= 0) return '波长须为正。';
    if (widget.workflowUnit == null && (lo < minimum || hi > maximum)) {
      return '超出原谱 $minimum–$maximum $unit。';
    }
    return null;
  }

  @override
  void dispose() {
    scroll.dispose();
    super.dispose();
  }

  Map<String, String> window(Map b) => {
        'label': b['label'] ?? '',
        'lo': b['lo']?.toString() ?? '',
        'hi': b['hi']?.toString() ?? ''
      };
  void edit(VoidCallback fn) => setState(() {
        fn();
        revision++;
        stale = stale || preview != null || busy;
        preview = null;
        error = null;
      });
  double number(String s) {
    final v = double.tryParse(s.trim().replaceAll('−', '-'));
    if (v == null || !v.isFinite)
      throw const FormatException('请完整填写数值，包括窗口的起点和终点。');
    return v;
  }

  Map settings() => {
        'auto': auto,
        'baseline': linear ? 'linear' : 'none',
        'threshold': auto ? number(threshold) : 5,
        'distance': auto ? number(distance) : 0,
        'windows': [
          for (final item in windows)
            {
              'label': item['label']!.trim(),
              'lo': number(item['lo']!),
              'hi': number(item['hi']!)
            }
        ]
      };
  void applyTemplate() {
    if (windows.any((w) => _windowIssue(w) != null)) return;
    try {
      final options = settings();
      if (options['threshold'] < 0 ||
          options['threshold'] > 100 ||
          options['distance'] < 0) {
        throw const FormatException('突出度须在 0–100%，间距不得为负。');
      }
      for (final w in options['windows']) {
        if (w['lo'] >= w['hi'] || (unit == 'nm' && w['lo'] <= 0)) {
          throw const FormatException('请检查窗口顺序和波长。');
        }
      }
      Navigator.pop(context, options);
    } on FormatException catch (e) {
      setState(() => error = e.message);
    }
  }

  Future<void> run(bool save) async {
    if (busy || (save && preview == null)) return;
    FocusScope.of(context).unfocus();
    final requested = revision;
    setState(() {
      if (!save) preview = null;
      busy = true;
      error = null;
    });
    try {
      final response = await widget.api
          .postJson(save ? '/api/desktop/project/analyze' : bandPath, {
        'project': widget.project,
        'asset': widget.record['asset'],
        'parent': widget.record['id'],
        if (save) 'operation': bandOp,
        'options': save ? preview!['params'] : settings()
      });
      if (!mounted) return;
      if (save) {
        Navigator.pop(context, response);
        return;
      }
      if (revision != requested) return;
      selected = 0;
      stale = false;
      preview = response;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && key.currentContext != null)
          Scrollable.ensureVisible(key.currentContext!);
      });
    } catch (e) {
      if (revision == requested) error = e.toString();
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Widget field(String title, String value, ValueChanged<String> update,
          {double width = 166, String? issue}) =>
      SizedBox(
          width: width,
          child: TextFormField(
              key: ValueKey(title),
              initialValue: value,
              readOnly: busy,
              decoration: InputDecoration(
                  labelText: title, errorText: issue, errorMaxLines: 3),
              onChanged: (v) => edit(() => update(v))));
  @override
  Widget build(BuildContext context) {
    final Map? data = preview?['data'];
    final List candidates = data == null
        ? []
        : (data['windows'] as List)
            .where((e) => e['prominence'] != null)
            .toList();
    final colors = Theme.of(context).colorScheme;
    final invalid = (!auto && windows.isEmpty) ||
        windows.any((w) => _windowIssue(w) != null);
    final linked = data != null &&
        (data['windows'] as List).isNotEmpty &&
        data['windows'].length == data['rows'].length;
    return AlertDialog(
        title: const Text('吸收带与特征窗口 · 实验性'),
        content: SizedBox(
            width: 850,
            child: SingleChildScrollView(
                controller: scroll,
                child: AbsorbPointer(
                    absorbing: busy,
                    child: Column(
                        mainAxisSize: MainAxisSize.min,
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          if (widget.workflowUnit != null)
                            Text(
                                '工作流 · 横轴 $unit · 每份原谱都须覆盖指定窗口。输入单位在「吸光度换算」节点设置。')
                          else
                            Text('$axis　$minimum – $maximum　·　原始单位 ${const {
                              'absorbance': '吸光度 A',
                              'fraction': 'T (0–1)',
                              'percent': '%T'
                            }[previous['unit']]}'),
                          const Text('使用当前版本的全部吸光度点。面积按实测间隔积分，跨采样点的端点作线性插值。'),
                          CheckboxListTile(
                              contentPadding: EdgeInsets.zero,
                              title: const Text('自动识别吸收带'),
                              value: auto,
                              onChanged: (v) => edit(() => auto = v!)),
                          if (auto) ...[
                            Wrap(spacing: 12, runSpacing: 10, children: [
                              field(
                                  '最低突出度 (%)', threshold, (v) => threshold = v),
                              field('最小间距 ($unit)', distance,
                                  (v) => distance = v),
                            ]),
                            const Text('突出度以全谱吸光度极差为基准。峰间以谷底分隔，至多保留 40 个候选。')
                          ],
                          CheckboxListTile(
                              contentPadding: EdgeInsets.zero,
                              title: const Text('按每个窗口的端点连线扣底'),
                              subtitle: const Text('关闭时以零为基线。积分保留负贡献。'),
                              value: linear,
                              onChanged: (v) => edit(() => linear = v!)),
                          for (final pair in windows.asMap().entries)
                            Padding(
                                key: ObjectKey(pair.value),
                                padding: const EdgeInsets.only(bottom: 10),
                                child:
                                    Wrap(spacing: 8, runSpacing: 8, children: [
                                  for (final e in {
                                    'label': '名称',
                                    'lo': '起点 ($unit)',
                                    'hi': '终点 ($unit)'
                                  }.entries)
                                    field(e.value, pair.value[e.key]!,
                                        (v) => pair.value[e.key] = v,
                                        issue: e.key == 'hi'
                                            ? _windowIssue(pair.value)
                                            : null),
                                  IconButton(
                                      tooltip: '删除窗口',
                                      onPressed: () => edit(
                                          () => windows.removeAt(pair.key)),
                                      icon: const Icon(
                                          Icons.remove_circle_outline)),
                                ])),
                          TextButton.icon(
                              onPressed: windows.length >= 24
                                  ? null
                                  : () => edit(() => windows.add(window({}))),
                              icon: const Icon(Icons.add),
                              label: const Text('添加指定窗口')),
                          if (stale && !busy) const Text('参数已变更，请重新预览积分面积后归档。'),
                          if (data != null) ...[
                            const Divider(),
                            Text(data['summary'],
                                key: key,
                                style: Theme.of(context).textTheme.titleMedium),
                            for (final w in data['warnings'])
                              Text(w,
                                  style: TextStyle(
                                      color: colors.onSurfaceVariant)),
                            if (preview!['plot'] != null)
                              Center(
                                  child: Image.memory(
                                      base64Decode(preview!['plot']),
                                      height: 360)),
                            if (candidates.isNotEmpty) ...[
                              const Text('点击候选区间，将其复制到指定窗口并关闭自动识别，再调整边界。'),
                              Wrap(spacing: 8, children: [
                                for (final item in candidates)
                                  ActionChip(
                                      label: Text(
                                          '${item["label"]} · ${item["lo"]}–${item["hi"]} $unit'),
                                      onPressed: windows.length == 24
                                          ? null
                                          : () => edit(() {
                                                auto = false;
                                                windows.add(window(item));
                                              }))
                              ])
                            ],
                            if (linked) _highlight(data),
                            RecordTable(
                                key: ObjectKey(data),
                                columnLabel: peakWidthLabel,
                                rows: data['rows'],
                                selectedIndex: linked ? selected : null,
                                onSelectRow: linked ? _selectRow : null)
                          ]
                        ])))),
        actions: [
          if (error != null)
            Text(error!, style: TextStyle(color: colors.error)),
          if (busy) const LinearProgressIndicator(),
          TextButton(
              onPressed: busy ? null : () => Navigator.pop(context),
              child: const Text('取消')),
          if (widget.workflowUnit != null)
            FilledButton(
                onPressed: !auto && windows.isEmpty ? null : applyTemplate,
                child: const Text('应用参数'))
          else ...[
            OutlinedButton(
                onPressed: busy || invalid ? null : () => run(false),
                child: const Text('预览吸收带')),
            FilledButton(
                onPressed:
                    busy || invalid || preview == null ? null : () => run(true),
                child: const Text('归档结果')),
          ]
        ]);
  }
}
