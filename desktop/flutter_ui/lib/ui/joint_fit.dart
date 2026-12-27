import 'package:flutter/material.dart';
import '../api.dart';
import 'fit_dialog.dart';

class JointFitDialog extends StatefulWidget {
  const JointFitDialog(
      {super.key,
      required this.api,
      required this.record,
      required this.catalog,
      this.asset,
      this.openFit});
  final Map<String, dynamic>? asset;
  final Future<void> Function()? openFit;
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
  late List<Map<String, dynamic>> catalog = widget.catalog;
  String? notice;
  final searchField = TextEditingController();

  @override
  void dispose() {
    searchField.dispose();
    super.dispose();
  }

  bool get _missing => selected.any((id) => !catalog.any((s) => s['id'] == id));
  bool get _canAdd =>
      widget.record['operation'] == 'fit' &&
      (widget.openFit != null || widget.asset != null);

  // A shared endpoint counts as an overlap. The service additionally checks
  // source hashes across samples, intensity units and preprocessing history.
  bool _overlap(Map segment) =>
      segment['asset'] != null &&
      catalog.any((other) =>
          selected.contains(other['id']) &&
          other['id'] != segment['id'] &&
          other['project'] == segment['project'] &&
          other['asset'] == segment['asset'] &&
          other['channel'] == segment['channel'] &&
          other['lo'] <= segment['hi'] &&
          segment['lo'] <= other['hi']);

  Future<void> _refresh({String? added}) async {
    if (busy) return;
    setState(() {
      busy = true;
      error = notice = null;
    });
    try {
      final data = await widget.api.postJson('/api/desktop/spectroscopy/fits', {
        'project': widget.record['project'],
        'asset': widget.record['asset']
      });
      if (!mounted) return;
      catalog = (data['items'] as List).cast<Map<String, dynamic>>();
      if (_missing) {
        error = '已选区段已变化。请关闭后从最新的单次拟合结果重新进入。';
        return;
      }
      final item = catalog.where((s) => s['id'] == added).firstOrNull;
      if (item != null &&
          !selected.contains(added) &&
          selected.length < 6 &&
          !_overlap(item)) {
        selected.add(added!);
        notice = '已保留首段并选中新区段。请核对通道、区间与初始峰顺序。';
      } else {
        notice = item != null && _overlap(item)
            ? '新区段与已选区段重叠，请调整区间后重新拟合。'
            : '已刷新可选区段，请勾选需要联合拟合的结果。';
      }
      searchField.clear();
      search = '';
    } catch (e) {
      error = '刷新区段失败，原选择已保留。$e';
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> _addSegment() async {
    if (busy || !_canAdd) return;
    try {
      if (widget.openFit != null) {
        await widget.openFit!();
        if (mounted)
          setState(() {
            error = null;
            notice = '在分峰拟合窗口选取不同区间并保存，再回到此处刷新并勾选新区段。';
          });
        return;
      }
      final added = await showDialog<Map<String, dynamic>>(
          context: context,
          barrierDismissible: false,
          builder: (_) => FitDialog(
              api: widget.api,
              project: widget.record['project'],
              asset: widget.asset!,
              parent: Map<String, dynamic>.from(widget.record)));
      if (mounted && added != null) await _refresh(added: added['id']);
    } catch (e) {
      if (mounted) setState(() => error = '无法打开分峰拟合，已保留当前选择。$e');
    }
  }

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
                'project': catalog.firstWhere((s) => s['id'] == id)['project'],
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
    final items = [
      for (final id in selected) ...catalog.where((s) => s['id'] == id),
      for (final s in catalog)
        if (!selected.contains(s['id']) &&
            '${s["sample"]} ${s["name"]}'.toLowerCase().contains(search))
          s,
    ];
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
                            const Text('对应峰共享半高全宽')
                          ]),
                      if (selected.length < 2)
                        const Text(
                            '还需至少一个区段。首段已保留。可在同一原件的其他区间分峰拟合，或勾选同类样品中已保存的拟合结果。'),
                      Wrap(spacing: 8, children: [
                        if (_canAdd)
                          OutlinedButton.icon(
                              onPressed: busy || selected.length >= 6
                                  ? null
                                  : _addSegment,
                              icon: const Icon(Icons.add_chart_outlined),
                              label: const Text('补做下一段分峰拟合')),
                        TextButton.icon(
                            onPressed: busy ? null : () => _refresh(),
                            icon: const Icon(Icons.refresh),
                            label: const Text('刷新可选区段')),
                      ]),
                      if (notice != null) Text(notice!),
                      TextField(
                          controller: searchField,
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
                                final overlap = index < 0 && _overlap(s);
                                return CheckboxListTile(
                                    key: ValueKey(id),
                                    value: index >= 0,
                                    onChanged: busy ||
                                            index == 0 ||
                                            overlap ||
                                            (selected.length >= 6 && index < 0)
                                        ? null
                                        : (v) => setState(() {
                                              notice = error = null;
                                              if (v == true) {
                                                selected.add(id);
                                              } else {
                                                selected.remove(id);
                                              }
                                            }),
                                    title: Text(
                                        '${index < 0 ? "" : "区段 ${index + 1} · "}${s["sample"]} · ${s["name"]}'),
                                    subtitle: Text(
                                        'v${s["version"]} · 通道 ${s["channel"] + 1} · ${s["lo"]}–${s["hi"]} · ${s["shape"]}'
                                        '${overlap ? " · 与已选区间重叠" : ""}'));
                              })),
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
                  onPressed:
                      busy || selected.length < 2 || _missing ? null : save,
                  child: const Text('联合拟合并保存'))
            ]));
  }
}
