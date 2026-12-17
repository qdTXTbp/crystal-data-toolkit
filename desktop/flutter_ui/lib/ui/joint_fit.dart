import 'package:flutter/material.dart';
import '../api.dart';

class JointFitDialog extends StatefulWidget {
  const JointFitDialog(
      {super.key,
      required this.api,
      required this.record,
      required this.catalog});
  final Api api;
  final Map record;
  final List<Map<String, dynamic>> catalog;
  @override
  State<JointFitDialog> createState() => _JointFitDialogState();
}

class _JointFitDialogState extends State<JointFitDialog> {
  late final Map old = widget.record['params'];
  late final List<String> selected = widget.record['operation'] == 'joint_fit'
      ? [for (final s in old['sources']) s['id'] as String]
      : [widget.record['id']];
  late bool center = old['link_center'] ?? false,
      width = old['link_width'] ?? false;
  bool busy = false;
  String? error;
  String search = '';
  Future<void> save() async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final result = await widget.api.postJson('/api/desktop/project/analyze', {
        'project': widget.record['project'],
        'asset': widget.record['asset'],
        'parent': widget.record['id'],
        'operation': 'joint_fit',
        'options': {
          'link_center': center,
          'link_width': width,
          'sources': [
            for (final id in selected)
              {
                'project':
                    widget.catalog.firstWhere((s) => s['id'] == id)['project'],
                'id': id
              }
          ]
        }
      });
      if (mounted) Navigator.pop(context, result);
    } catch (e) {
      if (mounted)
        setState(() {
          busy = false;
          error = e.toString();
        });
    }
  }

  @override
  Widget build(BuildContext context) {
    final items = widget.catalog
        .where((s) =>
            selected.contains(s['id']) ||
            '${s["sample"]} ${s["name"]}'.toLowerCase().contains(search))
        .toList();
    return PopScope(
        canPop: !busy,
        child: AlertDialog(
            title: Text('分区与跨样品联合拟合 · ${selected.length} / 6'),
            content: SizedBox(
                width: 720,
                height: 570,
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text(
                          '实验性 · 每个测点等权。请核对强度单位、测量条件和对应峰，避免把不同物理峰设为共享参数。'),
                      const Text('同一原件、同一通道的区段不能重叠。跨样品按各区段初始峰位从小到大一一对应。'),
                      Wrap(
                          crossAxisAlignment: WrapCrossAlignment.center,
                          children: [
                            Checkbox(
                                value: center,
                                onChanged: busy
                                    ? null
                                    : (v) => setState(() => center = v!)),
                            const Text('共享对应峰位'),
                            Checkbox(
                                value: width,
                                onChanged: busy
                                    ? null
                                    : (v) => setState(() => width = v!)),
                            const Text('共享对应半高宽')
                          ]),
                      TextField(
                          enabled: !busy,
                          decoration: const InputDecoration(
                              prefixIcon: Icon(Icons.search),
                              labelText: '搜索样品或文件名'),
                          onChanged: (v) =>
                              setState(() => search = v.trim().toLowerCase())),
                      Expanded(
                          child: ListView.builder(
                              itemCount: items.length,
                              itemBuilder: (_, i) {
                                final s = items[i];
                                final id = s['id'] as String;
                                final index = selected.indexOf(id);
                                return CheckboxListTile(
                                    key: ValueKey(id),
                                    value: index >= 0,
                                    onChanged: busy ||
                                            index == 0 ||
                                            (selected.length >= 6 && index < 0)
                                        ? null
                                        : (v) => setState(() {
                                              error = null;
                                              if (v == true) {
                                                selected.add(id);
                                              } else {
                                                selected.remove(id);
                                              }
                                            }),
                                    title: Text(
                                        '${index < 0 ? "" : "区段 ${index + 1} · "}${s["sample"]} · ${s["name"]}'),
                                    subtitle: Text(
                                        'v${s["version"]} · 通道 ${s["channel"] + 1} · ${s["lo"]}–${s["hi"]} · ${s["shape"]}'));
                              })),
                      if (widget.catalog.length < 2)
                        const Text('请先对另一段区间或另一份同类样品完成分峰拟合。'),
                      if (error != null)
                        Text(error!,
                            style: TextStyle(
                                color: Theme.of(context).colorScheme.error)),
                      if (busy) const LinearProgressIndicator(),
                    ])),
            actions: [
              TextButton(
                  onPressed: busy ? null : () => Navigator.pop(context),
                  child: const Text('取消')),
              FilledButton(
                  onPressed: busy || selected.length < 2 ? null : save,
                  child: const Text('联合拟合并保存'))
            ]));
  }
}
