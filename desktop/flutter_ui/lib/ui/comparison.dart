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
  bool compareSites = false;
  double? stackStep;
  List<String> stackOrder = const [];

  // Publish keeps the primary specimen first for provenance. Drawing order is
  // independent, so selecting a specimen from another project first is safe.
  List<String> get orderedIds => [
        for (final id in stackOrder)
          if (selected.containsKey(id)) id,
        for (final id in selected.keys)
          if (!stackOrder.contains(id)) id,
      ];

  Future<void> configureStack() async {
    final catalog = {for (final item in widget.items) item['id'] as String: item};
    final ids = orderedIds.where((id) => (selected[id]?['exclude'] ?? '') == '').toList();
    if (ids.length < 2) {
      setState(() => error = '请先勾选至少两条未排除的曲线。');
      return;
    }
    final units = {
      for (final id in ids)
        (catalog[id]!['conditions']?['intensity_unit'] as String? ?? '').trim()
    };
    if (!normalize && (units.length != 1 || const {
      '', '未知', '未注明', '未记录', 'unknown', 'n/a', 'na', '?', '-', '—'
    }.contains(units.first.toLowerCase()))) {
      setState(() => error = '原始强度堆叠须明确同一单位。可先启用独立归一化。');
      return;
    }
    final unit = normalize ? '无量纲' : units.first;
    var input = stackStep?.toString() ?? (normalize ? '1.2' : '');
    String? issue;
    final step = await showDialog<double>(
        context: context,
        builder: (context) => StatefulBuilder(
            builder: (context, update) {
              void move(int from, int to) =>
                  update(() => ids.insert(to, ids.removeAt(from)));
              return AlertDialog(
                title: const Text('等距堆叠与纵向偏移'),
                content: SizedBox(
                    width: 510,
                    height: 420,
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text(normalize
                          ? '各谱先除以自身最大绝对强度，再按下列顺序平移。'
                          : '请确认原始强度单位、测量设置与响应可比。'),
                      Text(facets
                          ? '每个分面单独从零开始。至少一组需有两条曲线。'
                          : '首条不平移，后续逐条累加步长。正值向上，负值向下。'),
                      const SizedBox(height: 10),
                      TextFormField(
                        key: const ValueKey('contrast-stack-step'),
                        initialValue: input,
                        autofocus: true,
                        decoration: InputDecoration(
                            labelText: '纵向步长 ΔY ($unit)', errorText: issue),
                        onChanged: (value) {
                          input = value;
                          if (issue != null) update(() => issue = null);
                        },
                      ),
                      const SizedBox(height: 8),
                      Expanded(child: ListView.builder(
                          itemCount: ids.length,
                          itemBuilder: (_, i) {
                            final item = catalog[ids[i]]!;
                            return ListTile(
                              key: ValueKey(ids[i]),
                              contentPadding: EdgeInsets.zero,
                              leading: Text('${i + 1}'),
                              title: Text('${item["sample"]} · ${item["name"]}',
                                  maxLines: 2, overflow: TextOverflow.ellipsis),
                              trailing: Row(mainAxisSize: MainAxisSize.min, children: [
                                IconButton(tooltip: '上移曲线', icon: const Icon(Icons.arrow_upward),
                                    onPressed: i == 0 ? null : () => move(i, i - 1)),
                                IconButton(tooltip: '下移曲线', icon: const Icon(Icons.arrow_downward),
                                    onPressed: i == ids.length - 1 ? null : () => move(i, i + 1)),
                              ]),
                            );
                          })),
                      const Text('已排除的谱不占位置。偏移只用于绘图，不改变峰顶强度或分组统计。'),
                    ])),
                actions: [
                  TextButton(onPressed: () => Navigator.pop(context), child: const Text('取消')),
                  FilledButton(
                      onPressed: () {
                        final v = double.tryParse(input.trim());
                        if (v == null || !v.isFinite || v == 0 || v.abs() >= 1e100) {
                          update(() => issue = '请输入非零、有限且绝对值小于 10¹⁰⁰ 的数值。');
                          return;
                        }
                        Navigator.pop(context, v);
                      },
                      child: const Text('应用堆叠'))
                ],
              );
            }));
    if (!mounted || step == null) return;
    setState(() {
      stackStep = step;
      stackOrder = ids;
      error = null;
    });
  }
  bool get structure => kind == 'structure';
  int get limit => structure ? 6 : 32;
  bool get gem => kind == 'gem';

  String? get siteBasis {
    if (!structure || selected.length < 2 || selected.length > limit) return null;
    // submit() moves the first checked item in the current project to index 0.
    final key = selected.values.where((v) => v['project'] == widget.project).firstOrNull?['id'];
    if (key == null) return null;
    final item = widget.items.where((v) => v['id'] == key && v['kind'] == 'structure').firstOrNull;
    return item == null ? null : '${item["sample"]} · ${item["name"]}';
  }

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
                if (compareSites && siteBasis != null) 'compare_sites': true,
              }
            : {
                'items': items,
                'group': group,
                'field': field,
                'normalize': !gem && normalize,
                if (!gem) 'palette': grayscale ? 'mono' : 'accessible',
                if (!gem && stackStep != null)
                  'stack': {
                    'step': stackStep,
                    'order': [
                      for (final id in orderedIds)
                        items.indexWhere((v) => v['id'] == id) + 1
                    ]
                  },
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
                      stackOrder = stackOrder.where((key) => key != id).toList();
                    }
                    compareSites = false;
                    if (selected.length < 2) stackStep = null;
                    error = null;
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
                              compareSites = false;
                              stackStep = null;
                              stackOrder = const [];
                              error = null;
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
                      onSelected: busy ? null : (v) => setState(() {
                        normalize = v;
                        stackStep = null;
                        error = null;
                      })),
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
              if (!gem && !structure)
                Wrap(spacing: 8, crossAxisAlignment: WrapCrossAlignment.center, children: [
                  OutlinedButton.icon(
                      key: const ValueKey('contrast-stack'),
                      icon: const Icon(Icons.stacked_line_chart),
                      label: const Text('堆叠与偏移'),
                      onPressed: busy || selected.length < 2 ? null : configureStack),
                  if (stackStep != null)
                    InputChip(
                        label: Text('ΔY 步长 $stackStep · ${normalize ? "无量纲" : "原始单位"}'),
                        deleteButtonTooltipMessage: '取消堆叠，恢复叠加显示',
                        onDeleted: busy ? null : () => setState(() {
                          stackStep = null;
                          stackOrder = const [];
                          error = null;
                        })),
                ]),
              Text(structure
                  ? '选择 2–6 个 CIF。当前样品排在首位，其余按勾选顺序排列。锁定晶向、比例尺和元素图例。'
                  : gem
                      ? '空读数自动记入排除清单。'
                      : '默认色觉友好配色，最多 8 个分面。归一化仅用于绘图，原始单位未知或不一致时不汇总峰顶强度。'),
              if (siteBasis case final String basis)
                CheckboxListTile(
                    key: const ValueKey('contrast-compare-sites'),
                    dense: true,
                    contentPadding: EdgeInsets.zero,
                    controlAffinity: ListTileControlAffinity.leading,
                    title: Tooltip(
                        message: basis,
                        child: Text('比较独立位点 · 基准 $basis',
                            maxLines: 1, overflow: TextOverflow.ellipsis)),
                    subtitle: const Text('我已核对晶轴、原点与晶体学设置一致，同一标签指同一位点。'),
                    value: compareSites,
                    onChanged: busy ? null : (value) => setState(() {
                      compareSites = value == true;
                      error = null;
                    })),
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
