import 'package:flutter/material.dart';
import '../api.dart';

class PresetButtons extends StatelessWidget {
  const PresetButtons(
      {super.key,
      required this.domain,
      required this.api,
      required this.value,
      required this.apply});
  final String domain;
  final Api api;
  final Map? value;
  final ValueChanged<Map> apply;

  Future<void> use(BuildContext context, bool save) async {
    const endpoint = '/api/desktop/project/presets';
    try {
      if (save) {
        String title = '';
        final chosen = await showDialog<String>(
            context: context,
            builder: (ctx) => AlertDialog(
                    title: const Text('保存个人预设'),
                    content: TextField(
                        maxLength: 80,
                        decoration: const InputDecoration(labelText: '预设名称'),
                        onChanged: (v) => title = v.trim()),
                    actions: [
                      TextButton(
                          onPressed: () => Navigator.pop(ctx),
                          child: const Text('取消')),
                      FilledButton(
                          onPressed: () => Navigator.pop(ctx, title),
                          child: const Text('保存'))
                    ]));
        if (chosen == null || chosen.isEmpty) return;
        await api.postJson(
            endpoint, {'domain': domain, 'title': chosen, 'value': value});
        if (context.mounted)
          ScaffoldMessenger.of(context)
              .showSnackBar(SnackBar(content: Text('预设已保存 · $chosen')));
      } else {
        final response = await api.postJson(endpoint, {'domain': domain});
        if (!context.mounted) return;
        final rows = response['items'] as List;
        final item = await showDialog<Map>(
            context: context,
            builder: (ctx) => SimpleDialog(
                    title: Text(rows.isEmpty ? '暂无个人预设' : '选择个人预设'),
                    children: [
                      for (final row in rows)
                        SimpleDialogOption(
                            onPressed: () => Navigator.pop(ctx, row['value']),
                            child: Text(row['title'])),
                      SimpleDialogOption(
                          onPressed: () => Navigator.pop(ctx),
                          child: const Text('关闭')),
                    ]));
        if (item != null && context.mounted) apply(item);
      }
    } catch (e) {
      if (context.mounted)
        await showDialog<void>(
            context: context,
            builder: (ctx) => AlertDialog(
                    title: Text(save ? '预设保存失败' : '预设未应用'),
                    content: Text(e.toString()),
                    actions: [
                      TextButton(
                          onPressed: () => Navigator.pop(ctx),
                          child: const Text('关闭'))
                    ]));
    }
  }

  @override
  Widget build(BuildContext context) => Wrap(children: [
        TextButton.icon(
            onPressed: () => use(context, false),
            icon: const Icon(Icons.folder_open_outlined),
            label: Text(domain=='xrd'?'加载仪器方案':domain != 'instrument' ? '加载版式' : '加载仪器映射')),
        TextButton.icon(
            onPressed: value == null ? null : () => use(context, true),
            icon: const Icon(Icons.bookmark_add_outlined),
            label: const Text('保存预设')),
      ]);
}
