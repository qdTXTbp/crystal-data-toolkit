import 'package:flutter/material.dart';
import '../api.dart';
import 'spectral_options.dart';

class SpectralStatsDialog extends StatefulWidget {
  const SpectralStatsDialog(
      {super.key,
      required this.api,
      required this.items,
      required this.catalog,
      required this.kind,
      required this.group,
      this.previous});
  final Api api;
  final List items;
  final List<Map<String, dynamic>> catalog;
  final String kind, group;
  final Map? previous;
  @override
  State<SpectralStatsDialog> createState() => _SpectralStatsDialogState();
}

class _SpectralStatsDialogState extends State<SpectralStatsDialog> {
  late final Map old = widget.previous?['params'] ?? {};
  late final items = [
    for (final i in widget.items) Map<String, dynamic>.from(i)
  ];
  late final byId = {for (final s in widget.catalog) s['id']: s};
  late final config = <String, dynamic>{
    'mode': 'bands',
    'normalize': true,
    'metric': 'height',
    ...Map<String, dynamic>.from(old),
    if (old['secondary'] != null)
      'secondary': Map<String, dynamic>.from(old['secondary'])
  };
  late bool checkNoise = old['noise_window'] != null;
  late final noise = <String, dynamic>{
    'minimum': 5,
    if (old['noise_window'] != null)
      ...Map<String, dynamic>.from(old['noise_window'])
  };
  bool busy = false;
  String? error;
  bool get polar => config['mode'] == 'polar';
  bool get pca => config['mode'] == 'pca';
  String get unit => widget.kind == 'uvvis' ? 'nm' : 'cm⁻¹';
  Future<void> run() async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final payload = {
        'mode': config['mode'],
        'group': widget.group,
        ...bandPayload(config, optional: pca),
        if (pca) ...{
          'normalize': config['normalize'],
          if (filled(config['cut'])) 'cut': readNumber(config['cut'], '聚类截断距离')
        },
        if (polar) 'metric': config['metric'],
        if (checkNoise && !pca)
          'noise_window': {
            'lo': readNumber(noise['lo'], '无峰窗起点'),
            'hi': readNumber(noise['hi'], '无峰窗终点'),
            'minimum': readNumber(noise['minimum'], '最低信噪比')
          },
        'items': [
          for (final i in items)
            {
              for (final k in ['id', 'project', 'channel', 'exclude', 'result'])
                if (i[k] != null) k: i[k],
              if (polar && !filled(i['exclude']))
                'angle': readNumber(i['angle'], '偏振角')
            }
        ]
      };
      final saved = await widget.api.postJson('/api/desktop/project/analyze', {
        'operation': 'spectral_stats',
        'project': items.first['project'],
        'asset': items.first['id'],
        'options': payload,
        if (widget.previous != null) 'parent': widget.previous!['id']
      });
      if (mounted) Navigator.pop(context, saved);
    } catch (e) {
      if (mounted)
        setState(() {
          busy = false;
          error = e.toString();
        });
    }
  }

  Widget entry(int index) {
    final item = items[index];
    final meta = byId[item['id']];
    final versions = (meta?['prepared'] as List? ?? [])
        .where((p) => p['channel'] == item['channel'])
        .toList();
    final Map conditions = meta?['conditions'] ?? {};
    final labels = <String>[
      if (conditions['point'] != null) '测点 ${conditions["point"]}',
      if (conditions['temperature_c'] != null) '${conditions["temperature_c"]} °C',
      if (conditions['direction'] != null) '方向 ${conditions["direction"]}',
      if (widget.kind == 'raman') ...[
        '${conditions["laser_nm"] ?? "?"} nm',
        '${conditions["power_mw"] ?? "?"} mW',
        '${conditions["integration_s"] ?? "?"} s'
      ],
      if (widget.kind == 'uvvis') '光程 ${conditions["path_mm"] ?? "?"} mm',
      conditions['intensity_unit'] ?? '单位未记',
      conditions['instrument'] ?? '仪器未记'
    ];
    return ListTile(
        key: ValueKey('${item["id"]}:${item["channel"]}'),
        contentPadding: EdgeInsets.zero,
        title: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('${index + 1} · ${meta?["sample"]} · ${meta?["name"]} · 通道 ${item["channel"] + 1}'),
          if (!pca && !filled(item['exclude']))
            Text(labels.join(' · '), style: Theme.of(context).textTheme.bodySmall)
        ]),
        subtitle: filled(item['exclude'])
            ? Text('已排除 · ${item["exclude"]}')
            : Row(children: [
                Expanded(
                    child: DropdownButton<String>(
                        isExpanded: true,
                        value: versions.any((v) => v['id'] == item['result'])
                            ? item['result']
                            : '',
                        items: [
                          const DropdownMenuItem(value: '', child: Text('原谱')),
                          for (final v in versions)
                            DropdownMenuItem(
                                value: v['id'],
                                child: Text(
                                    '处理谱 v${v["version"]} · ${v["smooth"]} / ${v["baseline"]}',
                                    overflow: TextOverflow.ellipsis))
                        ],
                        onChanged: (v) => setState(
                            () => item['result'] = v == '' ? null : v))),
                if (polar)
                  SizedBox(
                      width: 132,
                      child: TextFormField(
                          initialValue: item['angle']?.toString(),
                          decoration:
                              const InputDecoration(labelText: '实测偏振角 °'),
                          onChanged: (v) => item['angle'] = v))
              ]));
  }

  @override
  Widget build(BuildContext context) => PopScope(
      canPop: !busy,
      child: AlertDialog(
          title: const Text('光谱统计 · 实验性'),
          content: SizedBox(
              width: 680,
              height: 610,
              child: AbsorbPointer(
                  absorbing: busy,
                  child: ListView(children: [
                    Wrap(spacing: 8, children: [
                      for (final e in const {
                        'bands': '峰参数与积分',
                        'polar': '偏振拉曼',
                        'pca': 'PCA 与聚类'
                      }.entries)
                        if (e.key != 'polar' || widget.kind == 'raman')
                          ChoiceChip(
                              label: Text(e.value),
                              selected: config['mode'] == e.key,
                              onSelected: (_) => setState(() {
                                    config['mode'] = e.key;
                                    error = null;
                                  }))
                    ]),
                    BandFields(
                        key: ValueKey(pca),
                        settings: config,
                        unit: unit,
                        changed: () => setState(() {}),
                        dual: !pca,
                        optional: pca),
                    if (pca) ...[
                      const Text('起止值均留空时使用所有计入光谱的共同范围。各实测坐标合并后线性插值，按列中心化。'),
                      CheckboxListTile(
                          contentPadding: EdgeInsets.zero,
                          value: config['normalize'],
                          title: const Text('各谱按共同区间最大绝对值归一化'),
                          onChanged: (v) =>
                              setState(() => config['normalize'] = v)),
                      TextFormField(
                          initialValue: config['cut']?.toString(),
                          decoration: const InputDecoration(
                              labelText: '聚类截断距离 · 1 − Pearson r（0–2，留空自动）'),
                          onChanged: (v) => config['cut'] = v),
                      const Text('聚类和相关性仅用于探索样品差异，不能据此判断产地、天然性或处理方式。')
                    ] else ...[
                      const Text(
                          '首条未排除记录为基准。峰位取窗口内最高测点，半高宽在相邻点间插值。面积按全窗积分，正负部分相抵。'),
                      CheckboxListTile(
                          contentPadding: EdgeInsets.zero,
                          title: const Text('用原谱信噪比筛查'),
                          value: checkNoise,
                          onChanged: (v) => setState(() => checkNoise = v!)),
                      if (checkNoise) ...[
                        const Text('选择与积分窗、对照窗分离的无峰区，至少 8 个实测点。'
                            'S/N 取原谱扣端点连线后的峰高除以无峰窗去线性趋势的残差标准差。'
                            '即使选用处理谱，筛查也使用原谱。任一窗口不达标或不可测时保留行和排除原因，不计入统计和极坐标图。'),
                        Wrap(spacing: 12, children: [
                          for (final field in {
                            'lo': '无峰窗起点 ($unit)',
                            'hi': '无峰窗终点 ($unit)',
                            'minimum': '最低 S/N'
                          }.entries)
                            SizedBox(
                                width: 174,
                                child: TextFormField(
                                  key: ValueKey('noise-${field.key}'),
                                  initialValue: noise[field.key]?.toString(),
                                  decoration: InputDecoration(labelText: field.value),
                                  onChanged: (v) => noise[field.key] = v.trim(),
                                ))
                        ])
                      ],
                      if (polar) ...[
                        DropdownButton<String>(
                            value: config['metric'],
                            isExpanded: true,
                            items: [
                              const DropdownMenuItem(
                                  value: 'height', child: Text('极径 · 峰高')),
                              const DropdownMenuItem(
                                  value: 'area', child: Text('极径 · 面积')),
                              if (config['secondary'] != null) ...[
                                const DropdownMenuItem(
                                    value: 'height_ratio',
                                    child: Text('极径 · 双窗峰高比')),
                                const DropdownMenuItem(
                                    value: 'area_ratio',
                                    child: Text('极径 · 双窗面积比'))
                              ]
                            ],
                            onChanged: (v) =>
                                setState(() => config['metric'] = v)),
                        const Text('至少 3 个不同角度。请确认激光功率、积分时间和光路条件一致。')
                      ]
                    ],
                    const Divider(),
                    for (int i = 0; i < items.length; i++) entry(i)
                  ]))),
          actions: [
            if (error != null)
              Text(error!,
                  style: TextStyle(color: Theme.of(context).colorScheme.error)),
            if (busy) const LinearProgressIndicator(),
            TextButton(
                onPressed: busy ? null : () => Navigator.pop(context),
                child: const Text('返回')),
            FilledButton(
                onPressed: busy ? null : run, child: const Text('计算并归档'))
          ]));
}

class MatrixView extends StatelessWidget {
  const MatrixView({super.key, required this.info});
  final Map info;
  @override
  Widget build(BuildContext context) {
    final ids = info['indices'] as List;
    return ExpansionTile(title: const Text('相关矩阵与相似度'), children: [
      Text(
          '编号对应记录号 · 平均连接 · 截断距离 ${(info["cut"] as num).toStringAsPrecision(5)}'),
      for (final e
          in const {'correlation': 'Pearson 相关系数', 'cosine': '余弦相似度'}.entries)
        ExpansionTile(title: Text(e.value), children: [
          SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Table(
                  defaultColumnWidth: const FixedColumnWidth(88),
                  children: [
                    TableRow(children: [
                      const Text('记录号'),
                      for (final id in ids) Text('$id')
                    ]),
                    for (int i = 0; i < ids.length; i++)
                      TableRow(children: [
                        Text('${ids[i]}'),
                        for (final n in info[e.key][i])
                          SelectableText((n as num).toStringAsFixed(5))
                      ])
                  ]))
        ])
    ]);
  }
}
