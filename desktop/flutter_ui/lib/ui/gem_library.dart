import 'package:flutter/material.dart';
import '../api.dart';

const gemRefsPath = '/api/desktop/gemology/references';
const _ranges = {'ri': '折射率', 'biref': '双折射率实测值', 'density': '相对密度'};
const _details = ['多色性', '长波荧光', '短波荧光', '包裹体类别', '备注'];

String referenceText(Map item) {
  final e = item['entry'];
  return [
    '${e['title']} · v${item['version']}',
    '来源　${e['citation']}',
    '条件　${e['conditions']}',
    for (final r in _ranges.entries)
      if (e['ranges'][r.key] != null)
        '${r.value}　${e['ranges'][r.key].join(' – ')}',
    for (final k in _details)
      if (e[k] != null) '$k　${e[k]}'
  ].join('\n');
}

class GemLibraryDialog extends StatefulWidget {
  const GemLibraryDialog({super.key, required this.api, this.select = false});
  final Api api;
  final bool select;
  @override
  State<GemLibraryDialog> createState() => _LibraryState();
}

class _LibraryState extends State<GemLibraryDialog> {
  List rows = [];
  int offset = 0, total = 0;
  bool busy = false, retired = false;
  String query = '', filter = '';
  String? error;
  @override
  void initState() {
    super.initState();
    load();
  }

  Future<void> load({int start = 0, Map<String, dynamic>? action}) async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      if (action != null) await widget.api.postJson(gemRefsPath, action);
      final result = await widget.api.postJson(gemRefsPath, {
        'action': 'list',
        'query': filter,
        'include_retired': retired,
        'offset': start
      });
      if (!mounted) return;
      rows = result['items'];
      total = result['total'];
      offset = start;
    } catch (e) {
      error = e.toString();
      rows = [];
      total = 0;
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> history(Map item) async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final result = await widget.api
          .postJson(gemRefsPath, {'action': 'history', 'id': item['id']});
      if (!mounted) return;
      await showDialog<void>(
          context: context,
          builder: (ctx) => AlertDialog(
                  title: const Text('条目版本'),
                  content: SizedBox(
                      width: 540,
                      child: ListView(shrinkWrap: true, children: [
                        for (final row in result['items'])
                          ListTile(
                              title: Text(
                                  '${row['created']} · ${row['retired'] == 1 ? '已停用' : '启用'}'),
                              subtitle: SelectableText(referenceText(row)))
                      ])),
                  actions: [
                    TextButton(
                        onPressed: () => Navigator.pop(ctx),
                        child: const Text('关闭'))
                  ]));
    } catch (e) {
      error = e.toString();
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> edit([Map? row]) async {
    final saved = await showDialog<bool>(
        context: context,
        barrierDismissible: false,
        builder: (_) => _Editor(widget.api, row));
    if (mounted && saved == true) await load(start: row == null ? 0 : offset);
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
          title: const Text('宝石参考库'),
          content: SizedBox(
              width: 760,
              height: 530,
              child: Column(children: [
                Row(children: [
                  Expanded(
                      child: TextField(
                          enabled: !busy,
                          onChanged: (s) => query = s,
                          onSubmitted: (_) {
                            filter = query;
                            load();
                          },
                          decoration: const InputDecoration(
                              labelText: '搜索名称、来源、条件或观察'))),
                  TextButton(
                      onPressed: busy
                          ? null
                          : () {
                              filter = query;
                              load();
                            },
                      child: const Text('查询'))
                ]),
                Wrap(crossAxisAlignment: WrapCrossAlignment.center, children: [
                  FilterChip(
                      label: const Text('含停用条目'),
                      selected: retired,
                      onSelected: busy
                          ? null
                          : (v) {
                              retired = v;
                              load();
                            }),
                  TextButton.icon(
                      onPressed: busy ? null : () => edit(),
                      icon: const Icon(Icons.add),
                      label: const Text('新建条目')),
                  IconButton(
                      tooltip: '上一页',
                      onPressed: busy || offset == 0
                          ? null
                          : () => load(start: offset - 50),
                      icon: const Icon(Icons.chevron_left)),
                  Text('共 $total 条'),
                  IconButton(
                      tooltip: '下一页',
                      onPressed: busy || offset + 50 >= total
                          ? null
                          : () => load(start: offset + 50),
                      icon: const Icon(Icons.chevron_right))
                ]),
                if (error != null)
                  Text(error!,
                      style: TextStyle(
                          color: Theme.of(context).colorScheme.error)),
                if (busy) const LinearProgressIndicator(),
                if (!busy && rows.isEmpty)
                  const Text('暂无条目。可按文献或内部实验记录建立本机参考库。'),
                Expanded(
                    child: ListView.builder(
                        itemCount: rows.length,
                        itemBuilder: (_, i) {
                          final item = rows[i], inactive = item['retired'] == 1;
                          return Card(
                              child: Padding(
                                  padding: const EdgeInsets.all(12),
                                  child: Column(
                                      crossAxisAlignment:
                                          CrossAxisAlignment.start,
                                      children: [
                                        SelectableText(referenceText(item)),
                                        Wrap(children: [
                                          if (!inactive && widget.select)
                                            FilledButton(
                                                onPressed: busy
                                                    ? null
                                                    : () => Navigator.pop(
                                                        context, item),
                                                child: const Text('引用此版本')),
                                          if (!inactive)
                                            TextButton(
                                                onPressed: busy
                                                    ? null
                                                    : () => edit(item),
                                                child: const Text('编辑')),
                                          TextButton(
                                              onPressed: busy
                                                  ? null
                                                  : () => history(item),
                                              child: const Text('版本记录')),
                                          TextButton(
                                              onPressed: busy
                                                  ? null
                                                  : () => load(action: {
                                                        'action': inactive
                                                            ? 'restore'
                                                            : 'retire',
                                                        'id': item['id'],
                                                        'version':
                                                            item['version']
                                                      }),
                                              child: Text(
                                                  inactive ? '恢复启用' : '停用'))
                                        ])
                                      ])));
                        }))
              ])),
          actions: [
            TextButton(
                onPressed: busy ? null : () => Navigator.pop(context),
                child: const Text('关闭'))
          ]);
}

class _Editor extends StatefulWidget {
  const _Editor(this.api, this.row);
  final Api api;
  final Map? row;
  @override
  State<_Editor> createState() => _EditorState();
}

class _EditorState extends State<_Editor> {
  late final Map old = widget.row?['entry'] ?? {};
  final fields = <String, String>{};
  bool busy = false;
  String? error;
  @override
  void initState() {
    super.initState();
    for (final k in ['title', 'citation', 'conditions', ..._details])
      fields[k] = old[k] ?? '';
    for (final k in _ranges.keys)
      for (int i = 0; i < 2; i++)
        fields['$k$i'] = old['ranges']?[k]?[i]?.toString() ?? '';
  }

  final anchors = <String, GlobalKey>{};
  final issues = <String, String>{};

  void checkRange(String key) {
    final lower = '${key}0', upper = '${key}1';
    issues.remove(lower);
    issues.remove(upper);
    if (fields[lower]!.isEmpty && fields[upper]!.isEmpty) return;
    for (final field in [lower, upper]) {
      final value = double.tryParse(fields[field]!);
      if (value == null || !value.isFinite) {
        issues[field] = '请填写两个有限端点，或将两端同时留空。';
      } else if (value < 0 || (key != 'biref' && value == 0)) {
        issues[field] = key == 'biref' ? '双折射率不能为负。' : '${_ranges[key]}须大于零。';
      }
    }
    if (!issues.containsKey(lower) && !issues.containsKey(upper) &&
        double.parse(fields[lower]!) > double.parse(fields[upper]!)) {
      issues[upper] = '${_ranges[key]}下限不能高于上限。';
    }
  }

  Widget field(String k, String label, [String? range]) => TextFormField(
      key: anchors.putIfAbsent(k, () => GlobalKey()),
      initialValue: fields[k],
      enabled: !busy,
      decoration: InputDecoration(labelText: label, errorText: issues[k], errorMaxLines: 3),
      onChanged: (s) => setState(() {
        fields[k] = s.trim();
        error = null;
        if (range != null) checkRange(range);
      }));
  Future<void> save() async {
    if (busy) return;
    issues.clear();
    for (final key in _ranges.keys) {
      checkRange(key);
    }
    if (issues.isNotEmpty) {
      final anchor = anchors[issues.keys.first];
      setState(() => error = null);
      WidgetsBinding.instance.addPostFrameCallback((_) {
        final target = anchor?.currentContext;
        if (mounted && target != null) {
          Scrollable.ensureVisible(target, alignment: .45,
              duration: const Duration(milliseconds: 160));
        }
      });
      return;
    }
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final intervals = <String, List<double>>{};
      for (final k in _ranges.keys) {
        final pair = [fields['${k}0']!, fields['${k}1']!];
        if (pair.every((v) => v.isEmpty)) continue;
        intervals[k] = pair.map(double.parse).toList();
      }
      await widget.api.postJson(gemRefsPath, {
        'action': 'save',
        if (widget.row != null) ...{
          'id': widget.row!['id'],
          'version': widget.row!['version']
        },
        'entry': {
          for (final k in ['title', 'citation', 'conditions', ..._details])
            k: fields[k],
          'ranges': intervals
        }
      });
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      if (mounted)
        setState(() {
          error = e.toString();
          busy = false;
        });
    }
  }

  @override
  Widget build(BuildContext context) => PopScope(
      canPop: !busy,
      child: AlertDialog(
          title: Text(widget.row == null ? '新建宝石参考' : '保存新版本'),
          content: SizedBox(
              width: 560,
              child: SingleChildScrollView(
                  child: Column(children: [
                field('title', '条目名 *'),
                field('citation', '文献或内部来源 *'),
                field('conditions', '适用条件 *'),
                const SizedBox(height: 14),
                const Text('填写闭区间或定性观察，未知留空。单值的两个端点相同。'),
                for (final k in _ranges.keys)
                  Row(children: [
                    Expanded(child: field('${k}0', '${_ranges[k]}下限', k)),
                    const SizedBox(width: 12),
                    Expanded(child: field('${k}1', '${_ranges[k]}上限', k))
                  ]),
                for (final k in _details) field(k, k),
              ]))),
          actions: [
            if (error != null)
              Text(error!,
                  style: TextStyle(color: Theme.of(context).colorScheme.error)),
            TextButton(
                onPressed: busy ? null : () => Navigator.pop(context),
                child: const Text('取消')),
            FilledButton(
                onPressed: busy ? null : save, child: const Text('保存条目'))
          ]));
}
