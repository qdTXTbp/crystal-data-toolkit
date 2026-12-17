import 'package:flutter/material.dart';
import '../api.dart';
import 'spectral_stats.dart';

class ComparisonDialog extends StatefulWidget {
  const ComparisonDialog(
      {super.key,
      required this.api,
      required this.project,
      required this.items});
  final Api api;
  final String project;
  final List<Map<String, dynamic>> items;
  @override
  State<ComparisonDialog> createState() => _ComparisonDialogState();
}

class _ComparisonDialogState extends State<ComparisonDialog> {
  static const types = {
    'raman': '拉曼',
    'ir': '红外',
    'xrd': '粉末 XRD',
    'uvvis': 'UV–Vis–NIR',
    'gem': '宝石观察',
    'structure': '晶体结构 · CIF'
  };
  static const groups = {
    'project': '样品',
    'point': '测点',
    'temperature_c':'温度',
    'direction': '方向',
    'polarization': '偏振',
    'treatment': '处理状态',
    'all': '全部合并'
  };
  final selected = <String, Map<String, dynamic>>{};
  late String kind;
  String group = 'project', field = '相对密度', filter = '';
  bool normalize = true, facets = false, busy = false;
  String? error;
  String direction = '001', palette = 'accessible';
  bool grayscale = false;
  bool get structure => kind == 'structure';
  int get limit => structure ? 6 : 32;
  bool get gem => kind == 'gem';
  Iterable<String> get kinds => widget.items
      .where((v) => v['project'] == widget.project)
      .map((e) => e['kind'] as String)
      .toSet();
  @override
  void initState() {
    super.initState();
    kind = kinds.first;
  }

  Future<void> statistics() async {
    final items=selected.values.toList();
    final base=items.indexWhere((i)=>i['project']==widget.project);
    if(base<0){
      setState(()=>error='请至少选择一条当前样品的记录。');
      return;
    }
    items.insert(0,items.removeAt(base));
    final result=await showDialog<Map<String,dynamic>>(context:context,barrierDismissible:false,
      builder:(_)=>SpectralStatsDialog(api:widget.api,items:items,catalog:widget.items,kind:kind,group:group));
    if(mounted&&result!=null)Navigator.pop(context,result);
  }

  Future<void> submit() async {
    final items = selected.values.toList();
    final base = items.indexWhere((v) => v['project'] == widget.project);
    if (base < 0) {
      setState(() => error = '请至少选择一条当前样品的记录。');
      return;
    }
    items.insert(0, items.removeAt(base));
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final result = await widget.api.postJson('/api/desktop/project/analyze', {
        'project': widget.project,
        'asset': items.first['id'],
        'operation': 'contrast',
        'options': structure
            ? {
                'items': items,
                'direction': direction,
                'palette': palette,
              }
            : {
                'items': items,
                'group': group,
                'field': field,
                'normalize': !gem && normalize,
                if (!gem) 'palette': grayscale ? 'mono' : 'accessible',
                'facets': !gem && facets
              },
      });
      if (mounted) Navigator.pop(context, result);
    } catch (e) {
      if (mounted)
        setState(() {
          error = e.toString();
          busy = false;
        });
    }
  }

  Widget entry(Map item) {
    final id = item['id'] as String;
    final channels = item['channels'] as List;
    final cond = item['conditions'] as Map;
    final obs = item['observation'] as Map;
    final info = [
      cond['point'] ?? obs['测点'],
      cond['run'] ?? obs['测次'],
      cond['direction'],
      if (cond['temperature_c']!=null)'${cond["temperature_c"]} °C',
      cond['polarization'],
      cond['treatment'] ?? obs['处理状态'],
      cond['intensity_unit'],
      if (gem) '$field ${obs[field] ?? "未知"}'
    ].whereType<String>().join(' · ');
    final current = selected[id];
    return Column(key: ValueKey(id), children: [
      CheckboxListTile(
          dense: true,
          contentPadding: EdgeInsets.zero,
          title: Text('${item["sample"]} · ${item["name"]}'),
          subtitle: info.isEmpty ? null : Text(info),
          value: current != null,
          onChanged: busy
              ? null
              : (v) => setState(() {
                    if (v == true) {
                      selected[id] = {
                        'project': item['project'],
                        'id': id,
                        'channel': 0
                      };
                    } else {
                      selected.remove(id);
                    }
                  })),
      if (current != null && !structure)
        Row(children: [
          if (channels.length > 1)
            Expanded(
                child: DropdownButton<int>(
                    value: current['channel'],
                    isExpanded: true,
                    items: [
                      for (int i = 0; i < channels.length; i++)
                        DropdownMenuItem(value: i, child: Text(channels[i]))
                    ],
                    onChanged: busy
                        ? null
                        : (v) => setState(() => current['channel'] = v))),
          Expanded(
              child: TextFormField(
                  enabled: !busy,
                  initialValue: current['exclude'],
                  maxLength: 200,
                  decoration: const InputDecoration(
                      isDense: true, labelText: '排除原因（留空则计入）', counterText: ''),
                  onChanged: (v) => current['exclude'] = v.trim())),
        ]),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final entries = widget.items
        .where((v) =>
            v['kind'] == kind &&
            ('${v["sample"]} ${v["name"]}').toLowerCase().contains(filter))
        .toList();
    return AlertDialog(
        title: const Text('样品对照与统计'),
        content: SizedBox(
            width: 700,
            height: 520,
            child:
                Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Wrap(spacing: 14, children: [
                DropdownButton<String>(
                    value: kind,
                    items: [
                      for (final k in kinds)
                        DropdownMenuItem(value: k, child: Text(types[k]!))
                    ],
                    onChanged: busy
                        ? null
                        : (v) => setState(() {
                              kind = v!;
                              selected.clear();
                              group = 'project';
                            })),
                if (structure) ...[
                  DropdownButton<String>(
                      value: direction,
                      items: [
                        for (final d in ['001', '100', '010', '110', '111'])
                          DropdownMenuItem(value: d, child: Text('晶向 [$d]')),
                      ],
                      onChanged:
                          busy ? null : (v) => setState(() => direction = v!)),
                  DropdownButton<String>(
                      value: palette,
                      items: const [
                        DropdownMenuItem(
                            value: 'accessible', child: Text('色觉友好')),
                        DropdownMenuItem(value: 'element', child: Text('元素配色')),
                        DropdownMenuItem(value: 'mono', child: Text('黑白标记')),
                      ],
                      onChanged:
                          busy ? null : (v) => setState(() => palette = v!)),
                ] else
                  DropdownButton<String>(
                      value: group,
                      items: [
                        for (final e in groups.entries)
                          if (!gem ||
                              !['direction', 'polarization','temperature_c'].contains(e.key))
                            DropdownMenuItem(
                                value: e.key, child: Text('按${e.value}'))
                      ],
                      onChanged:
                          busy ? null : (v) => setState(() => group = v!)),
                if (gem)
                  DropdownButton<String>(
                      value: field,
                      items: [
                        for (final f in ['相对密度', '折射率下限', '折射率上限', '双折射实测值'])
                          DropdownMenuItem(value: f, child: Text(f))
                      ],
                      onChanged:
                          busy ? null : (v) => setState(() => field = v!)),
                if (!gem && !structure)
                  FilterChip(
                      label: const Text('独立归一化'),
                      selected: normalize,
                      onSelected:
                          busy ? null : (v) => setState(() => normalize = v)),
                if (!gem && !structure)
                  FilterChip(
                      label: const Text('按组分面'),
                      selected: facets,
                      onSelected:
                          busy ? null : (v) => setState(() => facets = v)),
                if (!gem && !structure)
                  FilterChip(
                      label: const Text('黑白线型'),
                      selected: grayscale,
                      onSelected:
                          busy ? null : (v) => setState(() => grayscale = v)),
              ]),
              Text(structure
                  ? '选择 2–6 个 CIF。当前样品排在首位，其余按勾选顺序排列。锁定晶向、比例尺和元素图例。'
                  : gem
                      ? '空读数自动记入排除清单。'
                      : '默认色觉友好配色，最多 8 个分面。归一化仅用于绘图，原始单位未知或不一致时不汇总峰顶强度。'),
              TextField(
                  decoration: const InputDecoration(
                      prefixIcon: Icon(Icons.search), hintText: '筛选样品或文件名'),
                  onChanged: (v) => setState(() => filter = v.toLowerCase())),
              Expanded(
                  child: ListView.builder(
                      itemCount: entries.length,
                      itemBuilder: (_, i) => entry(entries[i]))),
              if (error != null)
                Text(error!,
                    style:
                        TextStyle(color: Theme.of(context).colorScheme.error)),
            ])),
        actions: [
          TextButton(
              onPressed: busy ? null : () => Navigator.pop(context),
              child: const Text('取消')),
          if(const {'ir','raman','uvvis'}.contains(kind))
            OutlinedButton.icon(icon:const Icon(Icons.analytics_outlined),
              onPressed:busy||selected.length<2||selected.length>limit?null:statistics,
              label:const Text('光谱统计')),
          FilledButton(
              onPressed: busy || selected.length < 2 || selected.length > limit
                  ? null
                  : submit,
              child: Text('保存对照 · ${selected.length} / $limit')),
        ]);
  }
}

class StatisticsView extends StatelessWidget {
  const StatisticsView({super.key, required this.rows});
  final List rows;
  @override
  Widget build(BuildContext context) {
    final keys = (rows.first as Map).keys;
    return SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        child: DataTable(columnSpacing: 18, columns: [
          for (final k in keys) DataColumn(label: Text(k))
        ], rows: [
          for (final row in rows)
            DataRow(cells: [
              for (final k in keys)
                DataCell(SelectableText(row[k] is double
                    ? (row[k] as double).toStringAsPrecision(6)
                    : row[k]?.toString() ?? '—'))
            ])
        ]));
  }
}

class ComparisonPreview extends StatefulWidget {
  const ComparisonPreview(
      {super.key,
      required this.api,
      required this.project,
      required this.result,
      this.description,
      this.spectra = false});
  final String? description;
  final bool spectra;
  final Api api;
  final String project, result;
  @override
  State<ComparisonPreview> createState() => _ComparisonPreviewState();
}

class _ComparisonPreviewState extends State<ComparisonPreview> {
  late final image = widget.api.getBytes(Uri(
      path: '/api/desktop/project/publication',
      queryParameters: {
        'id': widget.project,
        'result': widget.result,
        'width': '180',
        'preview': '1'
      }).toString());

  @override
  Widget build(BuildContext context) => FutureBuilder(
      future: image,
      builder: (context, snapshot) {
        if (snapshot.hasError)
          return SelectableText('对照预览失败 · ${snapshot.error}');
        if (!snapshot.hasData) return const LinearProgressIndicator();
        return SizedBox(
            height: 400,
            child: InteractiveViewer(
                maxScale: 6,
                child: Image.memory(snapshot.requireData,
                    fit: BoxFit.contain,
                    semanticLabel: widget.description ??
                        (widget.spectra ? '光谱对照，曲线号对应下表' : '同尺度晶胞投影，图号对应下表'))));
      });
}
