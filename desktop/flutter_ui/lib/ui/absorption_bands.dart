import 'dart:convert';
import 'package:flutter/material.dart';
import '../api.dart';
import 'sample_browser.dart';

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
  late final Map previous = widget.workflowUnit == null ? widget.record['params'] : widget.record;
  late final String axis = input['axis'];
  late final String unit = widget.workflowUnit ?? (axis.contains('nm') ? 'nm' : 'cm⁻¹');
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
    try {
      final options = settings();
      if (options['threshold'] < 0 || options['threshold'] > 100 ||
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
    if (busy) return;
    setState(() {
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
      preview = response;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && key.currentContext != null)
          Scrollable.ensureVisible(key.currentContext!);
      });
    } catch (e) {
      error = e.toString();
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Widget field(String title, String value, ValueChanged<String> update,
          {double width = 166}) =>
      SizedBox(
          width: width,
          child: TextFormField(
              key: ValueKey(title),
              initialValue: value,
              decoration: InputDecoration(labelText: title),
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
                            Text('工作流 · 横轴 $unit · 每份原谱都须覆盖指定窗口。输入单位在「吸光度换算」节点设置。')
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
                                        (v) => pair.value[e.key] = v),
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
                            RecordTable(
                                key: ObjectKey(data), rows: data['rows'])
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
              onPressed:
                  busy || (!auto && windows.isEmpty) ? null : () => run(false),
              child: const Text('预览吸收带')),
          FilledButton(
              onPressed: busy || preview == null ? null : () => run(true),
              child: const Text('归档结果')),
          ]
        ]);
  }
}
