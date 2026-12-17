import 'package:flutter/material.dart';

class BandFields extends StatelessWidget {
  const BandFields(
      {super.key,
      required this.settings,
      required this.unit,
      required this.changed,
      this.dual = false,
      this.optional = false});
  final Map<String, dynamic> settings;
  final String unit;
  final VoidCallback changed;
  final bool dual, optional;

  @override
  Widget build(BuildContext context) {
    Widget range(Map target, String label) => Wrap(spacing: 12, children: [
          for (final k in ['lo', 'hi'])
            SizedBox(
                width: 184,
                child: TextFormField(
                    key: ValueKey('$label-$k'),
                    initialValue: target[k]?.toString(),
                    decoration: InputDecoration(
                        labelText: '$label${k == "lo" ? "起点" : "终点"} ($unit)'),
                    onChanged: (v) => target[k] = v.trim()))
        ]);
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      range(settings, optional ? '共同区间' : '积分窗'),
      if (!optional) ...[
        Wrap(
            spacing: 12,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              DropdownButton<String>(
                  value: settings['baseline'] ?? 'linear',
                  items: const [
                    DropdownMenuItem(value: 'linear', child: Text('扣除端点连线')),
                    DropdownMenuItem(value: 'none', child: Text('不另扣背景'))
                  ],
                  onChanged: (v) {
                    settings['baseline'] = v;
                    changed();
                  }),
              DropdownButton<String>(
                  value: settings['polarity'] ?? 'positive',
                  items: const [
                    DropdownMenuItem(value: 'positive', child: Text('正峰')),
                    DropdownMenuItem(value: 'negative', child: Text('负峰（取反）'))
                  ],
                  onChanged: (v) {
                    settings['polarity'] = v;
                    changed();
                  }),
              if (dual)
                FilterChip(
                    label: const Text('双窗比值'),
                    selected: settings['secondary'] != null,
                    onSelected: (v) {
                      settings['secondary'] = v ? <String, dynamic>{} : null;
                      if (!v) settings['metric'] = 'height';
                      changed();
                    }),
            ]),
        if (dual && settings['secondary'] != null)
          range(settings['secondary'], '对照窗')
      ]
    ]);
  }
}

double readNumber(dynamic value, String name) {
  final parsed = double.tryParse(value.toString().trim());
  if (parsed == null || !parsed.isFinite) throw FormatException('请填写有效的$name。');
  return parsed;
}

bool filled(dynamic v) => v != null && v.toString().trim().isNotEmpty;
Map<String, dynamic> bandPayload(Map s, {bool optional = false}) {
  if (optional && !filled(s['lo']) && !filled(s['hi'])) return {};
  return {
    'lo': readNumber(s['lo'], '起点'),
    'hi': readNumber(s['hi'], '终点'),
    if (!optional) ...{
      'baseline': s['baseline'] ?? 'linear',
      'polarity': s['polarity'] ?? 'positive',
      if (s['secondary'] case final Map b)
        'secondary': {
          'lo': readNumber(b['lo'], '对照窗起点'),
          'hi': readNumber(b['hi'], '对照窗终点')
        }
    }
  };
}

class ScanDialog extends StatefulWidget {
  const ScanDialog({super.key, this.previous, required this.asset});
  final Map? previous;
  final Map asset;
  @override
  State<ScanDialog> createState() => _ScanDialogState();
}

class _ScanDialogState extends State<ScanDialog> {
  late final s = <String, dynamic>{
    'technique': 'raman',
    'layout': 'long',
    'space': 'μm',
    'metric': 'position',
    'header': true,
    'palette': 'viridis',
    'mode': 'heatmap',
    ...?widget.previous
  };
  late final List cols = widget.previous?['layout'] != 'wide'
      ? List<dynamic>.from(s['columns'] ?? [1, 2, 3, 4])
      : <dynamic>[1, 2, 3, 4];
  String? error;
  void save() {
    try {
      if (!filled(s['unit'])) throw const FormatException('请声明强度单位。');
      final fields = <String, dynamic>{
        ...bandPayload(s),
        for (final k in [
          'technique',
          'space',
          'metric',
          'palette',
          'mode',
          'unit',
          'layout',
          'header'
        ])
          k: s[k],
        if (s['layout'] == 'long')
          'columns': [for (final c in cols) int.parse(c.toString())]
      };
      Navigator.pop(context, fields);
    } catch (e) {
      setState(() => error = e.toString());
    }
  }

  Widget menu(String key, Map<String, String> items) => DropdownButton<String>(
      key: ValueKey(key),
      value: s[key],
      items: [
        for (final e in items.entries)
          DropdownMenuItem(value: e.key, child: Text(e.value))
      ],
      onChanged: (v) => setState(() {
            s[key] = v;
            if (s['layout'] == 'wide') s['header'] = true;
          }));
  @override
  Widget build(BuildContext context) {
    final wide = s['layout'] == 'wide';
    final preview = widget.asset['metadata']?['rows'] as List? ?? [];
    return AlertDialog(
        title: const Text('光谱面扫描 · 实验性'),
        content: SizedBox(
            width: 600,
            child: SingleChildScrollView(
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                  Wrap(spacing: 16, children: [
                    menu('layout',
                        const {'long': '长表 · 每行一个读数', 'wide': '宽表 · 每行一条谱'}),
                    menu('technique', const {
                      'raman': '拉曼',
                      'ir': '红外',
                      'uvvis': 'UV–Vis–NIR'
                    }),
                    menu('space', const {
                      'μm': '测点 μm',
                      'mm': '测点 mm',
                      'nm': '测点 nm',
                      'px': '像素 px'
                    }),
                  ]),
                  if (preview.isNotEmpty)
                    Text(
                        '首行 · ${(preview.first as List).take(8).join("  |  ")}',
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis),
                  if (wide)
                    const Text('前两列为 X、Y。第 3 列起用数值表头指定光谱横坐标，单元格为强度。')
                  else ...[
                    CheckboxListTile(
                        value: s['header'],
                        title: const Text('首行为表头 · 列号从 1 开始'),
                        onChanged: (v) => setState(() => s['header'] = v)),
                    Wrap(spacing: 10, children: [
                      for (int i = 0; i < 4; i++)
                        SizedBox(
                            width: 118,
                            child: TextFormField(
                                initialValue: cols[i].toString(),
                                onChanged: (v) => cols[i] = v,
                                decoration: InputDecoration(
                                    labelText: const [
                                  '测点 X 列',
                                  '测点 Y 列',
                                  '光谱横坐标列',
                                  '强度列'
                                ][i])))
                    ])
                  ],
                  TextFormField(
                      initialValue: s['unit'],
                      decoration: const InputDecoration(
                          labelText: '强度单位（如 counts、a.u.、%T）'),
                      onChanged: (v) => s['unit'] = v.trim()),
                  BandFields(
                      settings: s,
                      unit: s['technique'] == 'uvvis' ? 'nm' : 'cm⁻¹',
                      changed: () => setState(() {})),
                  Wrap(spacing: 16, children: [
                    menu('metric', const {
                      'position': '峰位分布',
                      'height': '峰强分布',
                      'area': '积分面积分布',
                      'width': '半高宽分布'
                    }),
                    menu('mode', const {
                      'heatmap': '热力图',
                      'contour': '等高线图',
                      'surface': '三维曲面'
                    }),
                    menu('palette', const {
                      'viridis': '蓝绿黄',
                      'cividis': '色觉友好',
                      'magma': '紫橙色',
                      'gray': '灰度'
                    })
                  ]),
                  const Text('仅测量窗口内的最高峰。面积为全窗有符号梯形积分，未采样位置保持空白。'),
                  if (error != null)
                    Text(error!,
                        style: TextStyle(
                            color: Theme.of(context).colorScheme.error))
                ]))),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context), child: const Text('取消')),
          FilledButton(onPressed: save, child: const Text('生成面扫描图'))
        ]);
  }
}
