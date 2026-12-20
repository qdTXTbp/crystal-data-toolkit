import 'package:flutter/material.dart';
import '../api.dart';

class CifIndex extends StatefulWidget {
  const CifIndex({super.key, required this.api});
  final Api api;
  @override
  State<CifIndex> createState() => _CifIndexState();
}

class _CifIndexState extends State<CifIndex> {
  final text = <String, String>{};
  static const keys = {
    'a': 'a Å',
    'b': 'b Å',
    'c': 'c Å',
    'alpha': 'α °',
    'beta': 'β °',
    'gamma': 'γ °',
    'volume': 'V Å³'
  };
  List items = [], errors = [];
  int offset = 0, total = 0, failed = 0;
  bool busy = false;
  String? error;
  String progress = '';
  @override
  void initState() {
    super.initState();
    load(index: true);
  }

  String? get rangeIssue {
    for (final entry in keys.entries) {
      final lower = text['${entry.key}-min']?.trim() ?? '';
      final upper = text['${entry.key}-max']?.trim() ?? '';
      final lo = double.tryParse(lower), hi = double.tryParse(upper);
      if ((lower.isNotEmpty && (lo == null || !lo.isFinite)) ||
          (upper.isNotEmpty && (hi == null || !hi.isFinite))) {
        return '${entry.value} 请输入有限数值，或留空表示不限。';
      }
      if (lo != null && hi != null && lo > hi) {
        return '${entry.value} 下限不能高于上限。';
      }
    }
    return null;
  }

  Future<Map> post(Map<String, dynamic> args) async =>
      await widget.api.postJson('/api/desktop/crystallography/index', args);
  Future<void> load(
      {bool index = false, bool rebuild = false, int start = 0}) async {
    if (busy || rangeIssue != null) return;
    setState(() {
      busy = true;
      error = null;
      items = [];
      errors = [];
      offset = 0;
      total = failed = 0;
    });
    try {
      while (index && mounted) {
        final r = await post({'action': 'index', 'rebuild': rebuild});
        if (!mounted) return;
        rebuild = false;
        setState(() =>
            progress = '已索引 ${r["total"] - r["remaining"]} / ${r["total"]}');
        index = r['remaining'] > 0;
      }
      if (!mounted) return;
      double? bound(String k) => double.tryParse(text[k]?.trim() ?? '');

      final r = await post({
        'action': 'search',
        'offset': start,
        for (final k in ['query', 'formula', 'elements', 'group'])
          k: text[k] ?? '',
        'ranges': {
          for (final k in keys.keys) k: [bound('$k-min'), bound('$k-max')]
        }
      });
      if (!mounted) return;
      setState(() {
        items = r['items'];
        total = r['total'];
        offset = start;
        errors = r['errors'];
        failed = r['failed'];
      });
    } catch (e) {
      error = e.toString();
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Widget input(String k, String label, [double width = 164]) => SizedBox(
      width: width,
      child: TextFormField(
          key: ValueKey(k),
          enabled: !busy,
          initialValue: text[k],
          decoration: InputDecoration(labelText: label),
          onChanged: (v) => setState(() {
                text[k] = v;
                error = null;
              }),
          onFieldSubmitted: (_) => load()));
  @override
  Widget build(BuildContext context) => AlertDialog(
          title: const Text('CIF 索引 · 全部样品'),
          content: SizedBox(
              width: 760,
              height: 630,
              child: ListView(children: [
                Wrap(spacing: 12, children: [
                  input('query', '样品或文件名'),
                  input('formula', '化学式 · 忽略空格'),
                  input('elements', '含元素 · 如 Si O'),
                  input('group', '空间群符号或编号')
                ]),
                ExpansionTile(title: const Text('晶胞参数范围 · 包含端点'), children: [
                  Wrap(spacing: 16, children: [
                    for (final e in keys.entries)
                      Row(mainAxisSize: MainAxisSize.min, children: [
                        input('${e.key}-min', '${e.value} 下限', 95),
                        const Text(' – '),
                        input('${e.key}-max', '${e.value} 上限', 95)
                      ])
                  ])
                ]),
                if (rangeIssue case final String issue)
                  Text(issue, style: TextStyle(color: Theme.of(context).colorScheme.error)),
                Wrap(
                    spacing: 10,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      FilledButton(
                          onPressed: busy || rangeIssue != null ? null : () => load(),
                          child: const Text('检索')),
                      TextButton(
                          onPressed: busy || rangeIssue != null
                              ? null
                              : () => load(index: true, rebuild: true),
                          child: const Text('重建索引')),
                      Text('$progress · 命中 $total'),
                      if (offset > 0)
                        TextButton(
                            onPressed:
                                busy || rangeIssue != null ? null : () => load(start: offset - 50),
                            child: const Text('上一页')),
                      if (offset + items.length < total)
                        TextButton(
                            onPressed:
                                busy || rangeIssue != null ? null : () => load(start: offset + 50),
                            child: const Text('下一页'))
                    ]),
                if (busy) const LinearProgressIndicator(),
                if (error != null)
                  SelectableText(error!,
                      style: TextStyle(
                          color: Theme.of(context).colorScheme.error)),
                if (failed > 0)
                  ExpansionTile(
                      title: Text('未索引 $failed 份 · 仅列前 30 份'),
                      children: [
                        for (final msg in errors) SelectableText(msg)
                      ]),
                const Text('化学式区分大小写及元素顺序。缺失时仅对无警告的全占位模型显示展开计数约简式。选择条目定位原件。'),
                for (final r in items)
                  ListTile(
                      title: Text(
                          '${r["sample"]} · ${r["name"]} · ${r["formula"] == "" ? "化学式未记录" : r["formula"]} ${r["origin"]}'),
                      subtitle: Text([
                        '${r["group"]} ${r["number"] ?? ""} · ${r["elements"].join(" ")}',
                        'a b c (Å) ${r["cell"].take(3).join(" / ")} · α β γ (°) ${r["cell"].skip(3).join(" / ")} · V ${r["volume"].toStringAsFixed(4)} Å³',
                        if (r["warnings"].isNotEmpty) r["warnings"].join(' · ')
                      ].join('\n')),
                      onTap: () => Navigator.pop(context, r))
              ])),
          actions: [
            TextButton(
                onPressed: () => Navigator.pop(context),
                child: Text(busy ? '停止并关闭' : '关闭'))
          ]);
}
