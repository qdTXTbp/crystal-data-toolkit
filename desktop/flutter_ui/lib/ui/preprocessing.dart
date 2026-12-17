import 'dart:convert';
import 'dart:typed_data';
import 'package:flutter/material.dart';
import '../api.dart';

class PreprocessDialog extends StatefulWidget {
  const PreprocessDialog(
      {super.key,
      required this.api,
      required this.project,
      required this.asset,
      this.previous});
  final Api api;
  final String project;
  final Map asset;
  final Map? previous;
  @override
  State<PreprocessDialog> createState() => _PreprocessDialogState();
}

class _PreprocessDialogState extends State<PreprocessDialog> {
  static const smooth = {
    'none': '不平滑',
    'sg': 'Savitzky–Golay（二次）',
    'mean': '移动平均',
    'median': '中值',
    'haar': 'Haar 小波（三级）'
  };
  final values = <String, dynamic>{
    'channel': 0,
    'spikes': 'mark',
    'smooth': 'none',
    'compare': 'off',
    'baseline': 'none',
    'normalize': 'none',
    'derivative': 0,
  };
  final fields = <String, TextEditingController>{};
  Map? preview;
  Uint8List? image;
  bool busy = false;
  bool changedSelection = false;
  final selected = <num, num>{};
  bool get manual => values['spikes'] == 'manual';
  String? error;

  @override
  void initState() {
    super.initState();
    for (final key in values.keys) {
      values[key] = widget.previous?[key] ?? values[key];
    }
    if (widget.previous?['spike_review'] case final Map review) {
      values['spikes'] = 'manual';
      for (final point in review['repair']) {
        selected[point['x']] = point['before'];
      }
    }
    for (final e
        in const {'sigma': 8, 'step': 0, 'window': 7, 'degree': 2}.entries) {
      fields[e.key] = TextEditingController(
          text: (widget.previous?[e.key] ?? e.value).toString());
    }
  }

  @override
  void dispose() {
    for (final c in fields.values) {
      c.dispose();
    }
    super.dispose();
  }

  void change(String key, dynamic v) => setState(() {
        if (const {'channel', 'sigma', 'spikes'}.contains(key)) {
          selected.clear();
        }
        if (values.containsKey(key)) values[key] = v;
        changedSelection = false;
        preview = null;
        image = null;
        error = null;
      });
  void choosePoint(Map candidate, bool repair) => setState(() {
        if (repair) {
          selected[candidate['x']] = candidate['before'];
        } else {
          selected.remove(candidate['x']);
        }
        changedSelection = true;
        image = null;
      });

  Future<void> run() async {
    setState(() {
      busy = true;
      preview = null;
      image = null;
      error = null;
    });
    try {
      final opts = Map<String, dynamic>.of(values);
      for (final e in fields.entries) {
        if ((e.key == 'sigma' && values['spikes'] == 'none') ||
            (e.key == 'degree' &&
                !['poly', 'adaptive'].contains(values['baseline'])) ||
            (e.key == 'window' &&
                ![
                  values['smooth'],
                  values['compare']
                ].any((m) => ['sg', 'median', 'mean'].contains(m)))) continue;
        final val = num.tryParse(e.value.text.trim());
        if (val == null || !val.isFinite)
          throw const FormatException('数值参数需填写有限数。');
        opts[e.key] = val;
      }
      if (manual) {
        opts['spikes'] = 'repair';
        opts['spike_review'] = {
          'sha256': widget.asset['sha256'],
          'channel': opts['channel'],
          'sigma': opts['sigma'],
          'repair': [
            for (final e in selected.entries) {'x': e.key, 'before': e.value}
          ]
        };
      } else if (widget.previous?['spike_review'] != null) {
        opts['spike_review'] = null;
      }
      final result = await widget.api.postJson(
          '/api/desktop/spectroscopy/preview', {
        'project': widget.project,
        'asset': widget.asset['id'],
        'options': opts
      }) as Map;
      final bytes = base64Decode(result['image']);
      if (mounted)
        setState(() {
          changedSelection = false;
          preview = result;
          image = bytes;
        });
    } catch (e) {
      if (mounted) setState(() => error = e.toString());
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Widget choice(String key, String title, Map<dynamic, String> items) =>
      Padding(
          padding: const EdgeInsets.only(bottom: 14),
          child: DropdownButtonFormField<dynamic>(
              key: ValueKey(key),
              initialValue: values[key],
              isExpanded: true,
              decoration: InputDecoration(labelText: title),
              items: [
                for (final e in items.entries)
                  DropdownMenuItem(
                      value: e.key,
                      child: Text(e.value, overflow: TextOverflow.ellipsis))
              ],
              onChanged: busy ? null : (v) => change(key, v)));
  Widget number(String key, String title) => Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: TextField(
          key: ValueKey(key),
          enabled: !busy,
          controller: fields[key],
          decoration: InputDecoration(labelText: title),
          onChanged: (v) => change(key, v)));
  @override
  Widget build(BuildContext context) {
    final names = widget.asset['metadata']['channels'] as List;
    final controls = Column(children: [
      choice('channel', '信号通道',
          {for (int i = 0; i < names.length; i++) i: '${i + 1} · ${names[i]}'}),
      choice('spikes', '① 尖峰候选（最多 2 点）', const {
        'none': '关闭检测',
        'mark': '仅标记',
        'repair': '标记并插值修复',
        'manual': '仅插值修复勾选点'
      }),
      if (manual) ...[
        Text(
            '已勾选 ${selected.length} 个候选。先预览，再勾选，未勾选的点在尖峰修复步骤保留原值。更改通道或阈值会清空选择。'),
        if (selected.isNotEmpty)
          TextButton(
              onPressed: busy
                  ? null
                  : () => setState(() {
                        selected.clear();
                        changedSelection = true;
                        image = null;
                      }),
              child: const Text('撤销全部勾选')),
      ],
      if (values['spikes'] != 'none') number('sigma', '检测阈值（噪声倍数）'),
      number('step',
          '② 线性重采样步长（${widget.asset["kind"] == "uvvis" ? "nm" : "cm⁻¹"}，0 保留原坐标）'),
      choice('smooth', '③ 平滑或降噪', smooth),
      choice('compare', '同条件对照', const {'off': '关闭对照', ...smooth}),
      if ([values['smooth'], values['compare']]
          .any((e) => ['sg', 'mean', 'median'].contains(e)))
        number('window', '窗口点数（奇数）'),
      choice('baseline', '④ 背景扣除', const {
        'none': '不扣背景',
        'linear': '端点连线',
        'asls': 'AsLS',
        'snip': 'SNIP',
        'poly': '全谱多项式',
        'adaptive': '迭代削峰多项式'
      }),
      if (['poly', 'adaptive'].contains(values['baseline']))
        number('degree', '多项式阶数（1–6）'),
      choice('normalize', '⑤ 归一化', const {
        'none': '保持强度',
        'max': '最大绝对值',
        'area': '绝对强度梯形积分',
        'l2': 'L2 范数'
      }),
      choice('derivative', '⑥ 数值求导', const {0: '不求导', 1: '一阶导数', 2: '二阶导数'}),
    ]);
    final detail =
        Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      const Text('实验性 · 尖峰候选可能是真实窄峰。选择“仅标记”可撤销修复，所有版本均从原谱计算。'),
      const SizedBox(height: 8),
      if (busy) const LinearProgressIndicator(),
      if (error != null)
        SelectableText(error!,
            style: TextStyle(color: Theme.of(context).colorScheme.error)),
      if (preview != null) ...[
        if (changedSelection)
          const Text('勾选已变化，请重新预览后保存。')
        else ...[
          Text(preview!['summary'],
              style: Theme.of(context).textTheme.titleSmall),
          for (final warning in preview!['warnings'])
            Text('需复核 · $warning',
                style: TextStyle(color: Theme.of(context).colorScheme.error)),
        ],
        if (image != null)
          InteractiveViewer(
              maxScale: 6,
              child:
                  Image.memory(image!, semanticLabel: '同一横坐标下的原谱与背景、差值和处理谱')),
        if (preview!['count'] > 0)
          ExpansionTile(
              initiallyExpanded: manual,
              title: Text('尖峰候选 · ${preview!["count"]} 处（前 100 处）'),
              children: [
                for (final p in preview!['candidates'])
                  if (manual)
                    CheckboxListTile(
                        title: Text('X = ${p["x"]}'),
                        value: selected.containsKey(p['x']),
                        subtitle: Text(changedSelection
                            ? '原始强度 ${p["before"]}'
                            : '${p["before"]} → ${p["after"]} · ${p["repaired"] == true ? "已插值" : "保留原值"}'),
                        onChanged: p['selectable'] != true
                            ? null
                            : (v) => choosePoint(p, v == true))
                  else
                    ListTile(
                        title: Text('X = ${p["x"]}'),
                        subtitle: Text('${p["before"]} → ${p["after"]}'))
              ])
      ] else if (!busy)
        const Text('预览后可查看各步骤曲线、候选位置和处理前后强度。'),
    ]);
    return AlertDialog(
        title: const Text('光谱预处理'),
        content: SizedBox(
            width: 1060,
            height: 680,
            child: LayoutBuilder(
                builder: (_, box) => box.maxWidth < 720
                    ? ListView(children: [controls, detail])
                    : Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                            SizedBox(
                                width: 310,
                                child: SingleChildScrollView(
                                    primary: false, child: controls)),
                            const VerticalDivider(width: 32),
                            Expanded(
                                child: SingleChildScrollView(
                                    primary: false, child: detail))
                          ]))),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context), child: const Text('取消')),
          OutlinedButton(
              onPressed: busy ? null : run, child: const Text('预览处理')),
          FilledButton(
              onPressed: preview == null || busy || changedSelection
                  ? null
                  : () => Navigator.pop(
                      context, Map<String, dynamic>.from(preview!['options'])),
              child: const Text('保存为新结果'))
        ]);
  }
}
