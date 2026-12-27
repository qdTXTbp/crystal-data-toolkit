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
  int angleVersion = 0;
  int get included => items.where((item) => !filled(item['exclude'])).length;

  String name(int i) {
    final row = items[i], meta = byId[row['id']];
    return '${i + 1} · ${meta?["sample"]} · ${meta?["name"]} · 通道 ${row["channel"] + 1}';
  }

  Future<void> fillAngles() async {
    final skipped = {
      for (int i = 0; i < items.length; i++)
        if (filled(items[i]['exclude'])) i
    };
    final values = await showDialog<List<double>>(
        context: context,
        builder: (_) => _AngleSequenceDialog(List.generate(items.length, name),
            skipped, items.any((item) => filled(item['angle']))));
    if (!mounted || values == null) return;
    setState(() {
      for (int i = 0; i < items.length; i++) {
        if (!skipped.contains(i)) items[i]['angle'] = _angleText(values[i]);
      }
      angleVersion++;
      error = null;
    });
  }

  Future<void> run() async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final window = bandPayload(config, optional: pca);
      if (polar) {
        final angles = <double>{};
        for (final (i, item) in items.indexed) {
          if (filled(item['exclude'])) continue;
          final angle = readNumber(item['angle'], '第 ${i + 1} 条记录的偏振角');
          if (angle < 0 || angle > 360) {
            throw FormatException('第 ${i + 1} 条记录的偏振角须在 0–360° 之间。');
          }
          angles.add(angle % 360);
        }
        if (angles.length < 3) {
          throw const FormatException('至少需要 3 个不同方向，0° 与 360° 是同一方向。');
        }
      }
      final payload = {
        'mode': config['mode'],
        'group': widget.group,
        ...window,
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
          error = e is FormatException ? e.message : e.toString();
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
    final excluded = filled(item['exclude']);
    final labels = <String>[
      if (conditions['point'] != null) '测点 ${conditions["point"]}',
      if (conditions['temperature_c'] != null)
        '${conditions["temperature_c"]} °C',
      if (conditions['direction'] != null) '方向 ${conditions["direction"]}',
      if (widget.kind == 'raman') ...[
        if (conditions['laser_nm'] != null) '${conditions["laser_nm"]} nm',
        if (conditions['power_mw'] != null) '${conditions["power_mw"]} mW',
        if (conditions['integration_s'] != null)
          '${conditions["integration_s"]} s',
      ],
      if (widget.kind == 'uvvis' && conditions['path_mm'] != null)
        '光程 ${conditions["path_mm"]} mm',
      conditions['intensity_unit'] ?? '强度单位未记',
      if (conditions['instrument'] != null) conditions['instrument'],
    ];
    final details =
        Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(name(index)),
      if (excluded)
        Text('已排除 · ${item["exclude"]}')
      else ...[
        if (!pca || versions.isEmpty)
          Text([if (versions.isEmpty) '原谱', if (!pca) ...labels].join(' · '),
              style: Theme.of(context).textTheme.bodySmall),
        if (versions.isNotEmpty)
          DropdownButton<String>(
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
              onChanged: (v) =>
                  setState(() => item['result'] = v == '' ? null : v)),
      ]
    ]);
    return Padding(
      key: ValueKey('${item["id"]}:${item["channel"]}'),
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: !polar || excluded
          ? details
          : LayoutBuilder(builder: (_, box) {
              final angle = SizedBox(
                  width: 152,
                  child: TextFormField(
                      key: ValueKey((index, angleVersion)),
                      initialValue: item['angle']?.toString(),
                      decoration: const InputDecoration(labelText: '实测偏振角 °'),
                      onChanged: (v) => item['angle'] = v));
              return box.maxWidth < 380
                  ? Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [details, const SizedBox(height: 8), angle])
                  : Row(children: [
                      Expanded(child: details),
                      const SizedBox(width: 12),
                      angle
                    ]);
            }),
    );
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
                      const Text(
                          '起止值均留空时使用所有计入光谱的共同范围。每条谱在区间内至少需 3 个实测点。合并实测坐标，线性插值后按列中心化。'),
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
                      const Text(
                          '生成得分图、载荷图和 Pearson 相关矩阵。聚类和相关性仅用于探索差异，不能据此判断产地、天然性或处理方式。')
                    ] else ...[
                      const Text(
                          '以首条未排除的记录为基准。峰位取窗口内最高测点的横坐标，负峰先取反。半高全宽通过相邻点间插值确定，面积按全窗积分，正负部分相抵。'),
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
                                  decoration:
                                      InputDecoration(labelText: field.value),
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
                        Wrap(
                            spacing: 12,
                            crossAxisAlignment: WrapCrossAlignment.center,
                            children: [
                              if (included >= 3)
                                OutlinedButton.icon(
                                  icon: const Icon(Icons.format_list_numbered),
                                  label: const Text('等步长填角度'),
                                  onPressed: fillAngles,
                                ),
                              Text(
                                  '计入 $included 条 · 至少 3 个不同方向，0° 与 360° 是同一方向。'),
                            ]),
                        const Text(
                            '请核对仪器、激光波长、功率、积分时间和光路。峰高或面积须使用相同且已记录的强度单位。'),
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

String _angleText(double n) =>
    n == n.truncateToDouble() ? n.toStringAsFixed(0) : n.toString();

class _AngleSequenceDialog extends StatefulWidget {
  const _AngleSequenceDialog(this.labels, this.excluded, this.overwrite);
  final List<String> labels;
  final Set<int> excluded;
  final bool overwrite;

  @override
  State<_AngleSequenceDialog> createState() => _AngleSequenceDialogState();
}

class _AngleSequenceDialogState extends State<_AngleSequenceDialog> {
  String start = '', step = '';
  int? direction;
  bool confirmed = false;

  void edit(VoidCallback change) => setState(() {
        change();
        confirmed = false;
      });

  @override
  Widget build(BuildContext context) {
    final first = double.tryParse(start.trim());
    final delta = double.tryParse(step.trim());
    String? issue;
    final values = <double>[];
    if (start.isNotEmpty &&
        (first == null || !first.isFinite || first < 0 || first > 360)) {
      issue = '起始角须在 0–360° 之间。';
    } else if (step.isNotEmpty &&
        (delta == null || !delta.isFinite || delta <= 0 || delta > 360)) {
      issue = '步长须大于 0° 且不超过 360°。';
    } else if (first != null && delta != null && direction != null) {
      for (int i = 0; i < widget.labels.length; i++) {
        final angle = first + direction! * delta * i;
        if (angle < -1e-10 || angle > 360 + 1e-10) {
          issue = '第 ${i + 1} 条超出 0–360°，请检查起始角、步长和方向。';
          break;
        }
        values.add(double.parse(angle.clamp(0, 360).toStringAsPrecision(14)));
      }
      if (issue == null &&
          {
                for (int i = 0; i < values.length; i++)
                  if (!widget.excluded.contains(i)) values[i] % 360
              }.length <
              3) {
        issue = '至少需要 3 个不同方向，0° 与 360° 是同一方向。';
      }
    }
    final valid = issue == null && values.isNotEmpty;
    return AlertDialog(
      title: const Text('按等步长填写偏振角'),
      content: SizedBox(
        width: 580,
        child: SingleChildScrollView(
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            const Text('按下列文件顺序填写。请对照实验记录，顺序不符时返回逐条填写。'),
            if (widget.excluded.isNotEmpty) const Text('已排除的记录占一步，不写入角度。'),
            if (widget.overwrite) const Text('应用后将替换已填写的角度。'),
            const SizedBox(height: 12),
            Wrap(
                spacing: 10,
                runSpacing: 8,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  SizedBox(
                      width: 148,
                      child: TextField(
                        autofocus: true,
                        decoration: const InputDecoration(labelText: '起始角 (°)'),
                        onChanged: (v) => edit(() => start = v),
                      )),
                  SizedBox(
                      width: 148,
                      child: TextField(
                        decoration:
                            const InputDecoration(labelText: '角度步长 (°)'),
                        onChanged: (v) => edit(() => step = v),
                      )),
                  for (final d in const {1: '递增', -1: '递减'}.entries)
                    ChoiceChip(
                      label: Text(d.value),
                      selected: direction == d.key,
                      onSelected: (_) => edit(() => direction = d.key),
                    ),
                ]),
            if (issue != null)
              Semantics(
                  liveRegion: true,
                  child: Text(issue,
                      style: TextStyle(
                          color: Theme.of(context).colorScheme.error))),
            const Divider(),
            for (int i = 0; i < widget.labels.length; i++)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 3),
                child: Row(children: [
                  Expanded(child: Text(widget.labels[i])),
                  const SizedBox(width: 12),
                  Text(
                      widget.excluded.contains(i)
                          ? '已排除'
                          : valid
                              ? '${_angleText(values[i])}°'
                              : '—',
                      style: const TextStyle(fontWeight: FontWeight.bold)),
                ]),
              ),
            CheckboxListTile(
                value: confirmed,
                contentPadding: EdgeInsets.zero,
                controlAffinity: ListTileControlAffinity.leading,
                title: const Text('我已核对文件顺序和角度方向'),
                onChanged: !valid
                    ? null
                    : (v) => setState(() => confirmed = v == true)),
          ]),
        ),
      ),
      actions: [
        TextButton(
            onPressed: () => Navigator.pop(context), child: const Text('取消')),
        FilledButton(
            onPressed: valid && confirmed
                ? () => Navigator.pop(context, values)
                : null,
            child: const Text('应用角度')),
      ],
    );
  }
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
