import 'package:flutter/material.dart';

import '../api.dart';

class ProcessingCompareDialog extends StatefulWidget {
  const ProcessingCompareDialog({
    super.key,
    required this.api,
    required this.project,
    required this.asset,
    required this.record,
    required this.history,
  });

  final Api api;
  final String project;
  final Map asset;
  final Map record;
  final List history;

  @override
  State<ProcessingCompareDialog> createState() => _ProcessingCompareState();
}

class _ProcessingCompareState extends State<ProcessingCompareDialog> {
  late final Map current = widget.record['params'];
  late final int channel = current['channel'];
  late final bool editing = widget.record['operation'] == 'spectral_stats';
  late final records = widget.history
      .whereType<Map>()
      .where((r) =>
          r['asset'] == widget.asset['id'] &&
          r['operation'] == 'preprocess' &&
          r['params']['channel'] == channel &&
          r['params']['provenance']?['version'] != null &&
          r['params']['provenance']?['output_sha256'] != null)
      .toList();
  late final Set<String> chosen = editing
      ? {for (final ref in current['versions']) ref['id'] as String}
      : {widget.record['id'] as String};
  late bool shape = current['display'] == 'shape';
  bool busy = false;
  String? error;

  List<Map> get selected =>
      [for (final id in chosen) ...records.where((r) => r['id'] == id)];

  String? get issue {
    if (records.length < 2) {
      return '当前通道只有一套方案。请先调整光谱预处理参数，另存一个版本后再来对照。';
    }
    final versions = selected;
    if (versions.length != chosen.length) return '部分版本已不可用，请关闭后刷新样品。';
    if (versions.length < 2) return '请至少选择两套处理方案。';
    if (versions.map((r) => r['params']['derivative']).toSet().length > 1) {
      return '导数阶数不同，请选择相同阶数的方案。';
    }
    if (!shape &&
        versions.map((r) => r['params']['normalize']).toSet().length > 1) {
      return '归一化方式不一致，勾选“仅比较形状”可分开缩放处理谱。';
    }
    return null;
  }

  Future<void> save() async {
    if (busy || issue != null) return;
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final result = await widget.api.postJson('/api/desktop/project/analyze', {
        'operation': 'spectral_stats',
        'project': widget.project,
        'asset': widget.asset['id'],
        if (editing) 'parent': widget.record['id'],
        'options': {
          'mode': 'methods',
          'channel': channel,
          'display': shape ? 'shape' : 'native',
          'versions': [
            for (final r in selected)
              {
                'id': r['id'],
                'version': r['params']['provenance']['version'],
                'output_sha256': r['params']['provenance']['output_sha256']
              }
          ]
        }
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

  Widget entry(Map row) {
    final p = row['params'];
    final trace = p['provenance'];
    final selected = chosen.contains(row['id']);
    const smooth = {
      'none': '不平滑',
      'sg': 'SG',
      'mean': '移动平均',
      'median': '中值',
      'haar': 'Haar'
    };
    const baseline = {
      'none': '不扣背景',
      'linear': '端点连线',
      'poly': '多项式',
      'adaptive': '自适应',
      'asls': 'AsLS',
      'snip': 'SNIP'
    };
    const norm = {
      'none': '不归一化',
      'max': '按最大绝对值归一化',
      'area': '按绝对强度梯形积分归一化',
      'l2': '按 L₂ 范数归一化'
    };
    const spike = {'none': '不查尖峰', 'mark': '仅标记尖峰', 'repair': '自动去尖峰'};
    return CheckboxListTile(
        key: ValueKey(row['id']),
        value: selected,
        title: Text(
            'v${trace['version']} · ${smooth[p["smooth"]]} · ${baseline[p["baseline"]]} · ${norm[p["normalize"]]}'),
        subtitle: Text([
          p['spike_review'] == null
              ? spike[p['spikes']]!
              : '人工修复 ${p["spike_review"]["repair"].length} 点',
          if (p['spikes'] != 'none') '${p["sigma"]} σ',
          if (['sg', 'mean', 'median'].contains(p['smooth']))
            '窗 ${p["window"]} 点',
          if (['poly', 'adaptive'].contains(p['baseline']))
            '${p["degree"]} 阶背景',
          p['step'] == 0 ? '原坐标' : '步长 ${p["step"]}',
          if (p['derivative'] != 0) '${p["derivative"]} 阶导数',
        ].join(' · ')),
        onChanged: busy || !selected && chosen.length >= 4
            ? null
            : (v) => setState(() {
                  error = null;
                  if (v == true) {
                    chosen.add(row['id']);
                  } else {
                    chosen.remove(row['id']);
                  }
                }));
  }

  @override
  Widget build(BuildContext context) {
    final problem = error ?? issue;
    return AlertDialog(
        title: Text('对照处理方案 · ${chosen.length} / 4'),
        content: SizedBox(
          width: 650,
          child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('${widget.asset["name"]} · 通道 ${channel + 1}'),
                const Text(
                    '各方案使用自己的网格。对照原谱、背景、处理差值和主处理谱。差值在归一化和求导前计算，只用于复核处理影响。'),
                const SizedBox(height: 8),
                Flexible(
                    child: ListView.builder(
                  shrinkWrap: true,
                  itemCount: records.length,
                  itemBuilder: (_, i) => entry(records[i]),
                )),
                CheckboxListTile(
                  value: shape,
                  title: const Text('仅比较形状'),
                  subtitle: const Text('显示时按每条处理谱的最大绝对值缩放，保留原始导出数值。'),
                  onChanged: busy
                      ? null
                      : (v) => setState(() {
                            shape = v == true;
                            error = null;
                          }),
                ),
                if (problem != null)
                  Text(problem,
                      style: TextStyle(
                          color: Theme.of(context).colorScheme.error)),
                if (busy) const LinearProgressIndicator()
              ]),
        ),
        actions: [
          TextButton(
              onPressed: busy ? null : () => Navigator.pop(context),
              child: const Text('取消')),
          FilledButton(
              onPressed: busy || issue != null ? null : save,
              child: const Text('保存对照图'))
        ]);
  }
}
