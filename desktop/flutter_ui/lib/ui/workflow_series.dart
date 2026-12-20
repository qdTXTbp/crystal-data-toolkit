import 'package:flutter/material.dart';

import 'series_trend.dart';

const workflowTrendTitle = '序列特征窗趋势';
const _axis = {
  'frame': '原始帧号', 'z': 'SPC 原生 Z 或 OPUS ERT',
  'srt': 'OPUS SRT', 'mid': 'OPUS 时间中点',
};
const _metric = {
  'height': '峰高', 'position': '峰位', 'width': '半高全宽',
  'area': '积分面积', 'height_ratio': '峰高比', 'area_ratio': '面积比',
};

bool trendTemplateReady(Map options) {
  bool bounds(Map m) {
    final lo = m['lo'], hi = m['hi'];
    return lo is num && lo.isFinite && hi is num && hi.isFinite && lo < hi;
  }
  final ref = options['reference'];
  return bounds(options) && _axis.containsKey(options['coordinate']) &&
      _metric.containsKey(options['metric']) &&
      const {'selected', 'all'}.contains(options['scope']) &&
      const {'linear', 'none'}.contains(options['baseline']) &&
      const {'positive', 'negative'}.contains(options['polarity']) &&
      (ref == null
          ? !options['metric'].toString().endsWith('_ratio')
          : ref is Map && bounds(ref) &&
              (ref['lo'] >= options['hi'] || ref['hi'] <= options['lo']));
}

String trendConditions(Map options) => [
  options['scope'] == 'selected' ? '仅已选帧' : '包括未选帧（OPUS 限本块）',
  _axis[options['coordinate']],
  _metric[options['metric']],
  '主窗 ${options["lo"]} – ${options["hi"]}',
  if (options['reference'] case final Map r) '参考窗 ${r["lo"]} – ${r["hi"]}',
  options['baseline'] == 'linear' ? '线性基线' : '不扣基线',
  options['polarity'] == 'positive' ? '正峰' : '负峰',
].join(' · ');

class PendingTrend extends StatelessWidget {
  const PendingTrend({super.key, required this.pending});
  final Map pending;

  @override
  Widget build(BuildContext context) {
    final warnings = pending['warnings'] as List? ?? const [];
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text('序列趋势待复核 · 有效 ${pending["valid"]} / ${pending["total"]} 帧',
          style: Theme.of(context).textTheme.titleSmall),
      Text(pending['summary'].toString()),
      for (final w in warnings.take(2)) Text('请复核 · $w'),
      if (warnings.length > 2) Text('另有 ${warnings.length - 2} 条提示，打开预览查看。'),
    ]);
  }
}

/// The preview and token belong only to this run revision. Never copy either
/// into the template, workflow history, or the confirmation for another item.
Future<String?> confirmWorkflowTrend(
    BuildContext context, Map pending, Map data, String sample) {
  final info = data[seriesTrendOp];
  final token = data['token'];
  if (info is! Map || info['options'] is! Map || !trendTemplateReady(info['options']) ||
      info['valid'] is! int || pending['valid'] != info['valid'] ||
      info['total'] is! int || pending['total'] != info['total'] ||
      data['rows'] is! List || data['rows'].length != info['total'] ||
      token is! String || token.isEmpty) {
    throw const FormatException('序列预览不完整或任务有变化，请重新打开任务后复核。');
  }
  final canSave = info['valid'] >= 2;
  bool checked = false;
  return showDialog<String>(
      context: context, barrierDismissible: false,
      builder: (ctx) => StatefulBuilder(builder: (ctx, update) {
        return Dialog(
            insetPadding: const EdgeInsets.all(16),
            child: SizedBox(width: 980, height: 840,
                child: Padding(padding: const EdgeInsets.all(16),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Text('复核序列趋势 · $sample', maxLines: 2, overflow: TextOverflow.ellipsis,
              style: Theme.of(ctx).textTheme.titleLarge),
          Expanded(child: SingleChildScrollView(
              child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Text('原谱横轴 · ${info["axis"] ?? "未声明"}　信号 · ${info["signal"] ?? "未声明"}'),
            Text(trendConditions(info['options'])),
            SeriesTrendView(data: data, english: false),
            if (canSave)
              CheckboxListTile(
                  value: checked,
                  contentPadding: EdgeInsets.zero,
                  controlAffinity: ListTileControlAffinity.leading,
                  onChanged: (v) => update(() => checked = v == true),
                  title: const Text('已核对本样品的原谱单位、窗口、帧范围、横轴含义与逐帧提示')),
          ]))),
          Wrap(alignment: WrapAlignment.end, spacing: 8, children: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('暂不确认')),
            FilledButton.icon(
                onPressed: canSave && checked ? () => Navigator.pop(ctx, token) : null,
                icon: const Icon(Icons.save_outlined),
                label: const Text('确认并保存本样品趋势')),
          ]),
        ])))));
      }));
}
