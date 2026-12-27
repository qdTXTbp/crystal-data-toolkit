import 'dart:convert';
import 'package:flutter/material.dart';
import '../api.dart';
import 'gem_library.dart';
import 'sample_browser.dart';
import 'scientific_labels.dart';

const gemReportOp = 'gem_report';
const gemReportPath = '/api/desktop/gemology/report';
const _labels = {
  'gem': '宝石观察',
  'raman': '拉曼',
  'ir': '红外',
  'uvvis': 'UV–Vis–NIR'
};
const _axes = {'point': '测点', 'direction': '测量方向', 'treatment': '处理状态'};
const _sections = {
  'rows': '原件与分组',
  'observations': '宝石学观察',
  'conditions': '实验条件',
  'deltas': '配对差值',
  'bands': '特征窗口读数',
  'band_shifts': '同技术配对位移',
  'checks': '参考区间核对',
  'reference_notes': '参考来源与描述'
};

class GemReportDialog extends StatefulWidget {
  const GemReportDialog(
      {super.key,
      required this.api,
      required this.project,
      required this.assets,
      this.previous});
  final Api api;
  final String project;
  final List assets;
  final Map? previous;
  @override
  State<GemReportDialog> createState() => _ReportState();
}

class _ReportState extends State<GemReportDialog> {
  late final Map old = widget.previous?['params'] ?? {};
  late final List assets =
      widget.assets.where((v) => _labels.containsKey(v['kind'])).toList();
  late final Map<String, int> chosen = {
    for (final i in old['items'] ?? []) i['id']: i['channel'] ?? 0
  };
  late String mode = old['mode'] ?? 'overview';
  late Map? ref = old['reference'];
  bool busy = false, confirmed = false;
  String? error;
  Map? preview;
  final resultKey = GlobalKey();
  String filter = '';
  String description(Map a) {
    final meta = a['metadata'];
    final info = a['kind'] == 'gem' ? meta['observation'] : meta['conditions'];
    return _axes.entries
        .map((k) =>
            '${k.value} ${info?[a['kind'] == 'gem' ? k.value : k.key] ?? '未记'}')
        .join(' · ');
  }

  late final List<Map> windows = [
    for (final window in old['windows'] ?? []) Map.of(window)
  ];
  bool bandsConfirmed = false;

  List<String> get techniques => {
        for (final asset in assets)
          if (chosen.containsKey(asset['id']) && asset['kind'] != 'gem')
            asset['kind'] as String,
      }.toList();

  String axis(String kind) => kind == 'uvvis' ? 'nm' : 'cm⁻¹';

  Future<void> editWindow([int? index]) async {
    final choices = techniques;
    if (choices.isEmpty) return;
    final initial = index == null ? null : windows[index];
    var kind = choices.contains(initial?['kind'])
        ? initial!['kind'] as String
        : choices.first;
    var label = initial?['name']?.toString() ?? '';
    var start = initial?['lo']?.toString() ?? '';
    var end = initial?['hi']?.toString() ?? '';
    var negative = initial?['polarity'] == 'negative';
    String? warning;
    final result = await showDialog<Map>(
        context: context,
        builder: (ctx) => StatefulBuilder(builder: (ctx, refresh) {
              final ranges = [
                for (final a in assets)
                  if (chosen.containsKey(a['id']) &&
                      a['kind'] == kind &&
                      a['metadata']['range'] is List &&
                      a['metadata']['range'].length == 2)
                    a['metadata']['range'] as List
              ];
              final low = ranges.isEmpty
                  ? null
                  : ranges
                      .map((r) => r[0] as num)
                      .reduce((a, b) => a > b ? a : b);
              final high = ranges.isEmpty
                  ? null
                  : ranges
                      .map((r) => r[1] as num)
                      .reduce((a, b) => a < b ? a : b);
              void apply() {
                final lo = double.tryParse(start);
                final hi = double.tryParse(end);
                if (label.trim().isEmpty ||
                    windows.indexed.any((e) =>
                        e.$1 != index &&
                        e.$2['kind'] == kind &&
                        e.$2['name'].toString().toLowerCase() ==
                            label.trim().toLowerCase())) {
                  refresh(() => warning = '请输入窗口名称。同一测量技术下的窗口名称不能重复。');
                } else if (lo == null ||
                    hi == null ||
                    !lo.isFinite ||
                    !hi.isFinite ||
                    lo >= hi ||
                    (low != null && lo < low) ||
                    (high != null && hi > high) ||
                    (kind == 'uvvis' && lo <= 0)) {
                  refresh(() => warning = '请输入共同范围内从小到大的两个坐标。');
                } else {
                  Navigator.pop(ctx, {
                    'name': label.trim(),
                    'kind': kind,
                    'lo': lo,
                    'hi': hi,
                    'polarity': negative ? 'negative' : 'positive'
                  });
                }
              }

              return AlertDialog(
                  title: Text(index == null ? '添加特征窗口' : '编辑特征窗口'),
                  content: SizedBox(
                      width: 430,
                      child: SingleChildScrollView(
                          child: Column(
                              mainAxisSize: MainAxisSize.min,
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                            Wrap(spacing: 8, children: [
                              for (final key in choices)
                                ChoiceChip(
                                    label: Text(_labels[key]!),
                                    selected: kind == key,
                                    onSelected: (_) {
                                      if (key != kind)
                                        refresh(() {
                                          kind = key;
                                          start = end = '';
                                          warning = null;
                                        });
                                    })
                            ]),
                            TextFormField(
                                initialValue: label,
                                maxLength: 48,
                                decoration:
                                    const InputDecoration(labelText: '窗口名称'),
                                onChanged: (v) => label = v),
                            if (low != null && high != null)
                              Text(low < high
                                  ? '所选光谱共同范围  $low – $high ${axis(kind)}'
                                  : '所选光谱没有共同区间。'),
                            Row(key: ValueKey(kind), children: [
                              Expanded(
                                  child: TextFormField(
                                      initialValue: start,
                                      decoration: InputDecoration(
                                          labelText: '起点 (${axis(kind)})'),
                                      onChanged: (v) => start = v)),
                              const SizedBox(width: 12),
                              Expanded(
                                  child: TextFormField(
                                      initialValue: end,
                                      decoration: InputDecoration(
                                          labelText: '终点 (${axis(kind)})'),
                                      onChanged: (v) => end = v)),
                            ]),
                            const SizedBox(height: 10),
                            Wrap(spacing: 8, children: [
                              ChoiceChip(
                                  label: const Text('正峰'),
                                  selected: !negative,
                                  onSelected: (_) =>
                                      refresh(() => negative = false)),
                              ChoiceChip(
                                  label: const Text('负谷'),
                                  selected: negative,
                                  onSelected: (_) =>
                                      refresh(() => negative = true)),
                            ]),
                            const Text('窗口内至少需要 3 个实测点。以窗口两端的连线为基线进行校正。透过率谱中向下的吸收带请选择「负谷」。'),
                            if (warning != null)
                              Text(warning!,
                                  style: TextStyle(
                                      color: Theme.of(ctx).colorScheme.error))
                          ]))),
                  actions: [
                    TextButton(
                        onPressed: () => Navigator.pop(ctx),
                        child: const Text('取消')),
                    FilledButton(onPressed: apply, child: const Text('应用窗口'))
                  ]);
            }));
    if (mounted && result != null) {
      change(() {
        if (index == null) {
          windows.add(result);
        } else {
          windows[index] = result;
        }
      });
    }
  }

  Widget bandOptions() =>
      Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        OutlinedButton.icon(
            onPressed: windows.length >= 9 || techniques.isEmpty
                ? null
                : () => editWindow(),
            icon: const Icon(Icons.add_chart_outlined),
            label: const Text('添加特征窗口')),
        for (final (i, w) in windows.indexed)
          ListTile(
              contentPadding: EdgeInsets.zero,
              title: Text(
                  '${w["name"]} · ${_labels[w["kind"]]} · ${w["polarity"] == "negative" ? "负谷" : "正峰"}'),
              subtitle: Text(techniques.contains(w["kind"])
                  ? '${w["lo"]} – ${w["hi"]} ${axis(w["kind"])}'
                  : '缺少对应技术的原件，请补选或移除此窗。'),
              onTap: techniques.isEmpty ? null : () => editWindow(i),
              trailing: IconButton(
                  tooltip: '移除特征窗口',
                  icon: const Icon(Icons.close),
                  onPressed: () => change(() => windows.removeAt(i)))),
        if (windows.isNotEmpty && mode != 'overview')
          CheckboxListTile(
              value: bandsConfirmed,
              contentPadding: EdgeInsets.zero,
              title: const Text('已核对同技术的峰归属、通道和实验条件'),
              subtitle:
                  const Text('每种测量技术在 A、B 两组中各选一份光谱。两组记录的仪器、纵轴单位及拉曼激光波长或透射光程须一致。条件不符时差值留空。'),
              onChanged: (v) =>
                  change(() => bandsConfirmed = v!, reset: false)),
      ]);

  void change(VoidCallback fn, {bool reset = true}) => setState(() {
        fn();
        preview = null;
        error = null;
        if (reset) {
          confirmed = false;
          bandsConfirmed = false;
        }
      });
  Future<void> reference() async {
    final row = await showDialog<Map>(
        context: context,
        builder: (_) => GemLibraryDialog(api: widget.api, select: true));
    if (mounted && row != null) change(() => ref = row);
  }

  Future<void> run(bool save) async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final result = await widget.api
          .postJson(save ? '/api/desktop/project/analyze' : gemReportPath, {
        'project': widget.project,
        'asset': chosen.keys.first,
        if (widget.previous != null) 'parent': widget.previous!['id'],
        if (save) 'operation': gemReportOp,
        'options': save
            ? preview!['params']
            : {
                'mode': mode,
                'confirmed': confirmed,
                if (windows.isNotEmpty) 'windows': List.of(windows),
                if (windows.isNotEmpty && mode != 'overview')
                  'bands_confirmed': bandsConfirmed,
                'items': [
                  for (final i in chosen.entries)
                    {'id': i.key, 'channel': i.value}
                ],
                if (ref != null)
                  'reference': {
                    for (final k in ['id', 'version', 'digest']) k: ref![k]
                  }
              }
      });
      if (!mounted) return;
      if (save) {
        Navigator.pop(context, result);
        return;
      }
      preview = result;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && resultKey.currentContext != null)
          Scrollable.ensureVisible(resultKey.currentContext!);
      });
    } catch (e) {
      error = e.toString();
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Widget option(Map asset) {
    final id = asset['id'], channels = asset['metadata']['channels'] ?? [];
    final selected = chosen.containsKey(id);
    final fixed = widget.previous?['asset'] == id;
    return Row(children: [
      Expanded(
          child: CheckboxListTile(
              value: selected,
              title: Text(
                  '${selected ? '#${chosen.keys.toList().indexOf(id) + 1}  ' : ''}${asset['name']} · ${_labels[asset['kind']]}'),
              subtitle: Text(description(asset)),
              controlAffinity: ListTileControlAffinity.leading,
              onChanged: fixed || (!selected && chosen.length >= 12)
                  ? null
                  : (v) => change(() {
                        if (v == true) {
                          chosen[id] = 0;
                        } else {
                          chosen.remove(id);
                        }
                      }))),
      if (selected && channels.length > 1)
        SizedBox(
            width: 150,
            child: DropdownButton<int>(
                isExpanded: true,
                value: chosen[id],
                items: [
                  for (int i = 0; i < channels.length; i++)
                    DropdownMenuItem(
                        value: i,
                        child:
                            Text(channels[i], overflow: TextOverflow.ellipsis))
                ],
                onChanged: (v) => change(() => chosen[id] = v!)))
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final data = preview?['data'];
    final color = Theme.of(context).colorScheme;
    final visible = assets
        .where((a) =>
            chosen.containsKey(a['id']) ||
            '${a['name']} ${description(a)} ${_labels[a['kind']]}'
                .toLowerCase()
                .contains(filter))
        .toList();
    return PopScope(
        canPop: !busy,
        child: AlertDialog(
            title: const Text('宝石联合对照'),
            content: SizedBox(
                width: 860,
                child: SingleChildScrollView(
                    child: AbsorbPointer(
                        absorbing: busy,
                        child: Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              Wrap(spacing: 8, children: [
                                for (final e
                                    in {'overview': '综合浏览', ..._axes}.entries)
                                  ChoiceChip(
                                      label: Text(e.value),
                                      selected: mode == e.key,
                                      onSelected: (_) =>
                                          change(() => mode = e.key))
                              ]),
                              const Text('实验性功能。仅供对照，请结合实验记录复核。'),
                              Text(mode == 'overview'
                                  ? '同一样品可跨技术并列浏览。各谱独立归一化，不比较绝对强度。'
                                  : '按 A、B 顺序勾选两组。两组间仅${_axes[mode]}可不同，其他两项须齐全且相同。差值为 B − A。'),
                              TextField(
                                  decoration: InputDecoration(
                                      labelText:
                                          '查找原件、技术、测点、方向或状态　已选 ${chosen.length}/12',
                                      prefixIcon: const Icon(Icons.search)),
                                  onChanged: (v) => setState(
                                      () => filter = v.trim().toLowerCase())),
                              if (assets.length < 2)
                                const Text('请先在同一样品下添加至少两份观察或光谱。'),
                              SizedBox(
                                  height: 216,
                                  child: ListView.builder(
                                      itemCount: visible.length,
                                      itemBuilder: (_, i) =>
                                          option(visible[i]))),
                              if (techniques.isNotEmpty || windows.isNotEmpty)
                                bandOptions(),
                              Wrap(children: [
                                OutlinedButton.icon(
                                    onPressed: reference,
                                    icon: const Icon(
                                        Icons.library_books_outlined),
                                    label: const Text('选择宝石参考')),
                                if (ref != null)
                                  TextButton(
                                      onPressed: () => change(() => ref = null),
                                      child: const Text('移除引用'))
                              ]),
                              if (ref != null) ...[
                                ColoredBox(
                                    color: color.primaryContainer,
                                    child: Padding(
                                        padding: const EdgeInsets.all(12),
                                        child: Text(referenceText(ref!),
                                            style: TextStyle(
                                                color: color
                                                    .onPrimaryContainer)))),
                                CheckboxListTile(
                                    value: confirmed,
                                    title: const Text('已逐项核对所选记录与参考条目的适用条件'),
                                    onChanged: (v) => change(
                                        () => confirmed = v!,
                                        reset: false))
                              ],
                              if (data != null) ...[
                                Text(data['summary'],
                                    key: resultKey,
                                    style: Theme.of(context)
                                        .textTheme
                                        .titleMedium),
                                for (final w in data['warnings']) Text(w),
                                if (preview!['plot'] != null)
                                  Image.memory(base64Decode(preview!['plot']),
                                      fit: BoxFit.contain),
                                for (final e in _sections.entries)
                                  if ((data[e.key] as List?)?.isNotEmpty ==
                                      true) ...[
                                    Text(e.value,
                                        style: Theme.of(context)
                                            .textTheme
                                            .titleSmall),
                                    RecordTable(
                                        key: ObjectKey(data[e.key]),
                                        columnLabel: e.key == 'bands' || e.key == 'band_shifts'
                                            ? peakWidthLabel
                                            : null,
                                        rows: data[e.key])
                                  ]
                              ]
                            ])))),
            actions: [
              if (error != null)
                Text(error!, style: TextStyle(color: color.error)),
              TextButton(
                  onPressed: busy ? null : () => Navigator.pop(context),
                  child: const Text('关闭')),
              OutlinedButton(
                  onPressed:
                      busy || chosen.length < 2 ? null : () => run(false),
                  child: const Text('预览对照')),
              FilledButton(
                  onPressed: busy || preview == null ? null : () => run(true),
                  child: const Text('保存联合报告'))
            ]));
  }
}
