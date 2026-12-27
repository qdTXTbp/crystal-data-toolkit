import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../api.dart';
import 'scientific_labels.dart';

const _route = '/api/desktop/spectroscopy/library';
const _techniques = {
  'raman': '拉曼 · cm⁻¹',
  'ir': '红外 · cm⁻¹',
  'uvvis': 'UV–Vis–NIR · nm'
};

class PeakLibrary extends StatefulWidget {
  const PeakLibrary({super.key, required this.api, this.record, this.kind});
  final Api api;
  final Map? record;
  final String? kind;
  @override
  State<PeakLibrary> createState() => _PeakLibraryState();
}

class _PeakLibraryState extends State<PeakLibrary> {
  bool busy = false, retired = false;
  String query = '', tolerance = '3';
  late String? kind = widget.kind;
  String? error;
  List entries = [];
  int total = 0, offset = 0;
  bool get comparing => widget.record != null;

  @override
  void initState() {
    super.initState();
    load();
  }

  Future<Map> post(Map<String, dynamic> args) async =>
      await widget.api.postJson(_route, args);
  Future<void> load({Map<String, dynamic>? update, int start = 0}) async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      if (update != null) await post(update);
      final data = await post({
        'action': 'list',
        'kind': kind,
        'query': query,
        'include_retired': retired,
        'offset': start
      });
      if (!mounted) return;
      setState(() {
        entries = data['items'];
        total = data['total'];
        offset = start;
      });
    } catch (e) {
      if (mounted)
        setState(() {
          entries = [];
          total = 0;
          error = e.toString();
        });
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Map<String, dynamic> ref(Map item) =>
      {'id': item['id'], 'version': item['version']};

  Future<void> edit({Map? item, Map? seed}) async {
    final entry = await showDialog<Map>(
        context: context,
        barrierDismissible: false,
        builder: (_) => _EntryEditor(
            initial: item?['entry'] ?? seed ?? {},
            kind: item?['entry']['kind'] ?? widget.kind,
            defaultKind: kind ?? 'raman'));
    if (!mounted || entry == null) return;
    if (!comparing) kind = entry['kind'];
    query = '';
    search.clear();
    await load(update: {
      'action': 'save',
      if (item != null) ...ref(item),
      'entry': entry
    });
  }

  void fromResult() {
    final r = widget.record!;
    final trace = r['params']['provenance'];
    final input = trace['inputs'][0];
    final field = r['operation'] == 'fit' ? 'center' : 'x';
    final cond = (input['conditions'] as Map? ?? {})
        .entries
        .where((e) => e.value != null)
        .map((e) => '${conditionNames[e.key]??e.key}=${e.key=='intensity_unit'?signalUnitLabel(e.value.toString(),false):e.value}')
        .join('，');
    edit(seed: {
      'title': input['name'],
      'citation': '内部结果 ${r["id"]} · 原件 SHA-256 ${input["sha256"]}',
      'conditions': cond,
      'positions': [for (final row in r['data']['rows']) row[field]]
    });
  }

  Future<void> history(Map item) async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final response = await post({'action': 'history', 'id': item['id']});
      if (!mounted) return;
      await showDialog<void>(
          context: context,
          builder: (ctx) => AlertDialog(
                  title: const Text('特征峰版本记录'),
                  content: SizedBox(
                      width: 570,
                      height: 380,
                      child: ListView(children: [
                        for (final v in response['items'])
                          ListTile(
                              title: Text(
                                  'v${v["version"]} · ${v["created"]} · ${v["retired"] == 1 ? "停用" : "启用"}'),
                              subtitle: SelectableText(
                                  const JsonEncoder.withIndent('  ')
                                      .convert(v['entry'])))
                      ])),
                  actions: [
                    TextButton(
                        onPressed: () => Navigator.pop(ctx),
                        child: const Text('关闭'))
                  ]));
    } catch (e) {
      if (mounted) setState(() => error = e.toString());
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> compare(Map item) async {
    final r = widget.record!;
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final width = double.tryParse(tolerance);
      if (width == null || !width.isFinite || width <= 0 || width > 50)
        throw const FormatException('容差须大于 0 且不超过 50。');
      final saved = await widget.api.postJson('/api/desktop/project/analyze', {
        'project': r['project'],
        'asset': r['asset'],
        'operation': 'peak_match',
        'parent': r['id'],
        'options': {
          'library_id': item['id'],
          'library_version': item['version'],
          'tolerance': width
        }
      });
      if (mounted) Navigator.pop(context, saved);
    } catch (e) {
      if (mounted)
        setState(() {
          error = e.toString();
          busy = false;
        });
    }
  }

  Widget tile(Map item) {
    final e = item['entry'];
    final off = item['retired'] == 1;
    return ExpansionTile(
        key: ValueKey((item['id'], item['version'])),
        title:
            Text('${e["title"]} · v${item["version"]}${off ? " · 已停用" : ""}'),
        subtitle: Text(
            '${_techniques[e["kind"]]} · ${e["positions"].length} 峰 · ${e["citation"]}',
            maxLines: 2,
            overflow: TextOverflow.ellipsis),
        expandedCrossAxisAlignment: CrossAxisAlignment.start,
        childrenPadding: const EdgeInsets.symmetric(horizontal: 16),
        children: [
          SelectableText(
              '来源  ${e["citation"]}\n实验条件  ${e["conditions"]}\n峰位  ${e["positions"].join("，")}'),
          Wrap(children: [
            if (comparing && !off)
              FilledButton(
                  onPressed: () => compare(item), child: const Text('对照并归档')),
            if (!off)
              TextButton(
                  onPressed: () => edit(item: item), child: const Text('修订')),
            TextButton(
                onPressed: () => history(item), child: const Text('版本记录')),
            TextButton(
                onPressed: () =>
                    Clipboard.setData(ClipboardData(text: jsonEncode(e))),
                child: const Text('复制条目 JSON')),
            TextButton(
                onPressed: () => load(update: {
                      ...ref(item),
                      'action': off ? 'restore' : 'retire'
                    }),
                child: Text(off ? '重新启用' : '停用'))
          ])
        ]);
  }

  final search = TextEditingController();
  @override
  void dispose() {
    search.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => PopScope(
      canPop: !busy,
      child: AlertDialog(
          title: const Text('自建特征峰库 · 实验性'),
          content: SizedBox(
              width: 680,
              height: 510,
              child: AbsorbPointer(
                  absorbing: busy,
                  child: Column(children: [
                    Row(children: [
                      Expanded(
                          child: TextField(
                              controller: search,
                              onChanged: (v) => query = v,
                              onSubmitted: (_) => load(),
                              decoration: const InputDecoration(
                                  labelText: '条目名、来源或条件'))),
                      IconButton(
                          onPressed: () => load(),
                          tooltip: '检索',
                          icon: const Icon(Icons.search)),
                      if (comparing)
                        SizedBox(
                            width: 125,
                            child: TextFormField(
                                initialValue: tolerance,
                                onChanged: (v) => tolerance = v,
                                decoration: InputDecoration(
                                    labelText: kind == 'uvvis'
                                        ? '容差 ± nm'
                                        : '容差 ± cm⁻¹')))
                    ]),
                    Wrap(
                        spacing: 10,
                        crossAxisAlignment: WrapCrossAlignment.center,
                        children: [
                          if (!comparing)
                            DropdownButton<String>(
                                value: kind ?? '',
                                items: [
                                  const DropdownMenuItem(
                                      value: '', child: Text('全部技术')),
                                  for (final entry in _techniques.entries)
                                    DropdownMenuItem(
                                        value: entry.key,
                                        child: Text(entry.value))
                                ],
                                onChanged: (v) {
                                  kind = v == '' ? null : v;
                                  load();
                                })
                          else
                            Text(_techniques[kind]!),
                          FilterChip(
                              label: const Text('含停用'),
                              selected: retired,
                              onSelected: (v) {
                                retired = v;
                                load();
                              }),
                          Text('共 $total 条'),
                          if (offset > 0)
                            TextButton(
                                onPressed: () => load(start: offset - 50),
                                child: const Text('上一页')),
                          if (offset + entries.length < total)
                            TextButton(
                                onPressed: () => load(start: offset + 50),
                                child: const Text('下一页'))
                        ]),
                    if (busy) const LinearProgressIndicator(),
                    if (error != null)
                      Text(error!,
                          style: TextStyle(
                              color: Theme.of(context).colorScheme.error)),
                    Expanded(
                        child: entries.isEmpty
                            ? const Center(child: Text('暂无符合条件的条目'))
                            : ListView(children: [
                                for (final item in entries) tile(item)
                              ])),
                    if (comparing)
                      const Text('仅匹配当前分析范围内的峰位。请核实参考条件与容差，匹配结果不能替代鉴定。')
                  ]))),
          actions: [
            if (comparing)
              TextButton(
                  onPressed: busy ? null : fromResult,
                  child: const Text('从当前峰表建条目')),
            TextButton(
                onPressed: busy ? null : () => edit(),
                child: const Text('新建条目')),
            TextButton(
                onPressed: busy ? null : () => Navigator.pop(context),
                child: const Text('关闭'))
          ]));
}

class _EntryEditor extends StatefulWidget {
  const _EntryEditor(
      {required this.initial, required this.kind, required this.defaultKind});
  final Map initial;
  final String? kind;
  final String defaultKind;
  @override
  State<_EntryEditor> createState() => _EntryEditorState();
}

class _EntryEditorState extends State<_EntryEditor> {
  late String kind = widget.kind ?? widget.defaultKind;
  final fields = <String, TextEditingController>{};
  String? error;
  @override
  void initState() {
    super.initState();
    final data = widget.initial;
    for (final k in ['title', 'citation', 'conditions', 'positions']) {
      fields[k] = TextEditingController(
          text: k == 'positions' ? data[k]?.join(' ') : data[k]);
    }
  }

  @override
  void dispose() {
    for (final c in fields.values) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> paste() async {
    try {
      final raw = await Clipboard.getData(Clipboard.kTextPlain);
      if (!mounted) return;
      final data = jsonDecode(raw?.text ?? '');
      if (data is! Map ||
          !_techniques.containsKey(data['kind']) ||
          (widget.kind != null && data['kind'] != widget.kind) ||
          data['positions'] is! List ||
          !(data['positions'] as List).every((v) => v is num) ||
          ['title', 'citation', 'conditions'].any((k) => data[k] is! String))
        throw const FormatException();
      setState(() {
        kind = data['kind'];
        error = null;
        for (final k in fields.keys) {
          fields[k]!.text = k == 'positions' ? data[k].join(' ') : data[k];
        }
      });
    } catch (_) {
      if (mounted) setState(() => error = '请复制格式正确且技术一致的条目 JSON。');
    }
  }

  void save() {
    try {
      final positions = fields['positions']!
          .text
          .trim()
          .split(RegExp(r'[，,;；\s]+'))
          .map(double.parse)
          .toList();
      if (positions.isEmpty ||
          positions.length > 100 ||
          positions.toSet().length != positions.length ||
          positions.any(
              (v) => !v.isFinite || v.abs() > 1e7 || kind != 'raman' && v <= 0))
        throw const FormatException();
      final entry = <String, dynamic>{'kind': kind, 'positions': positions};
      for (final key in ['title', 'citation', 'conditions']) {
        final val = fields[key]!.text.trim();
        if (val.isEmpty || val.length > (key == 'title' ? 120 : 500)) {
          setState(() => error = '请填写条目名（最多 120 字）、来源与条件（各最多 500 字）。');
          return;
        }
        entry[key] = val;
      }
      Navigator.pop(context, entry);
    } catch (_) {
      setState(() => error = '请填写 1–100 个不重复的有效峰位。');
    }
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
          title: const Text('特征峰条目'),
          content: SizedBox(
              width: 550,
              child: SingleChildScrollView(
                  child: Column(children: [
                DropdownButton<String>(
                    value: kind,
                    items: [
                      for (final e in _techniques.entries)
                        DropdownMenuItem(value: e.key, child: Text(e.value))
                    ],
                    onChanged: widget.kind == null
                        ? (v) => setState(() => kind = v!)
                        : null),
                for (final e in const {
                  'title': '条目名',
                  'citation': '文献、DOI 或内部来源',
                  'conditions': '实验条件（如激光、偏振、温度或光程）',
                  'positions': '峰位 · 用空格或逗号分隔'
                }.entries)
                  TextField(
                      controller: fields[e.key],
                      maxLines: e.key == 'positions' ? 4 : 1,
                      decoration: InputDecoration(labelText: e.value)),
                if (error != null)
                  Text(error!,
                      style:
                          TextStyle(color: Theme.of(context).colorScheme.error))
              ]))),
          actions: [
            TextButton(onPressed: paste, child: const Text('粘贴条目 JSON')),
            TextButton(
                onPressed: () => Navigator.pop(context),
                child: const Text('取消')),
            FilledButton(onPressed: save, child: const Text('保存条目'))
          ]);
}
