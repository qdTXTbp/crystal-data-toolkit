import 'dart:convert';
import 'research_labels.dart';
import 'package:flutter/material.dart';

String batchShort(Object? key) {
  final value = key?.toString() ?? '—';
  return value.length > 10 ? value.substring(0, 10) : value;
}

String batchBounds(dynamic value) =>
    value is List && value.length == 2 ? '${value[0]} – ${value[1]}' : '—';

String batchOperation(Object? name, bool en) {
  final method = (en ? researchLabelsEn : researchLabels)[name];
  if (method != null) return method;
  final labels = const {
    'peaks': ('找峰', 'Peaks'),
    'preprocess': ('预处理', 'Preprocessing'),
    'fit': ('拟合', 'Fit'),
    'absorption': ('吸光度', 'Absorbance'),
    'cell': ('晶胞', 'Cell'),
    'simulate': ('模拟衍射', 'Simulated XRD'),
    'sites': ('原子位点', 'Sites')
  }[name];
  return labels == null
      ? '$name'
      : en
          ? labels.$2
          : labels.$1;
}

String batchStatus(Object? key, bool en) {
  final states = const {
    'done': ('成功', 'Done'),
    'failed': ('失败', 'Failed'),
    'pending': ('待处理', 'Pending'),
    'cancelled': ('已取消', 'Cancelled'),
    'paused': ('已暂停', 'Paused')
  }[key];
  return states == null
      ? '$key'
      : en
          ? states.$2
          : states.$1;
}

String _amount(Object? bytes) {
  if (bytes is! num || bytes < 0) return '—';
  if (bytes < 1024) return '$bytes B';
  final units = bytes >= 1073741824
      ? (1073741824, 'GiB')
      : bytes >= 1048576
          ? (1048576, 'MiB')
          : (1024, 'KiB');
  return '${(bytes / units.$1).toStringAsFixed(2)} ${units.$2}';
}

class BatchReview extends StatefulWidget {
  const BatchReview({super.key, required this.plan, required this.english});
  final Map plan;
  final bool english;
  @override
  State<BatchReview> createState() => _BatchReviewState();
}

class _BatchReviewState extends State<BatchReview> {
  Map get plan => widget.plan;
  bool get english => widget.english;
  final _checked = <String>{};
  String t(String zh, String en) => english ? en : zh;

  Widget _summary(BuildContext context) {
    final total = plan['expected_records'];
    final inputs = _amount(plan['source_bytes']),
        free = _amount(plan['free_bytes']);
    final style = plan['publication'] as Map?;
    final previous = plan['from_job'];
    final intent = switch (plan['intent']) {
      'resume' => t('继续未完成项', 'Resume pending items'),
      'retry' => t('新批次重试', 'Retry in a new batch'),
      'copy' => t('复制到新批次', 'Copy into a new batch'),
      _ => t('新建批次', 'New batch'),
    };
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(
          '${plan['sample']}  ›  ${plan['title']} v${plan['version']}  ›  ${batchOperation(plan['operation'], english)}',
          style: Theme.of(context).textTheme.titleMedium),
      Text([
        intent,
        if (previous != null) batchShort(previous),
        t('全部成功时生成 $total 条归档记录', 'Up to $total archived results')
      ].join(' · ')),
      if (style != null)
        Text(
            '${style['width']} mm · ${style['dpi']} dpi · ${style['font']} pt · ${style['mono'] == true ? t('黑白', 'Mono') : t('彩色', 'Color')}'),
      Text(t('原件 $inputs · 样品库所在磁盘可用 $free',
          'Inputs $inputs · Free on library volume $free')),
      Text(t('结果大小取决于数据与方法。导出另选目录，请核对空间。',
          'Result size depends on the data and method. Check free space again when exporting.')),
      ExpansionTile(
          tilePadding: EdgeInsets.zero,
          title:
              Text(t('参数、来源与输出设置', 'Parameters, source and output settings')),
          expandedCrossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SelectableText(
                const JsonEncoder.withIndent('  ').convert({
                  for (final k in [
                    'project',
                    'template',
                    'origin',
                    'method_sha256',
                    'options',
                    'publication',
                    'review_sha256'
                  ])
                    if (plan[k] != null) k: plan[k],
                }),
                style: const TextStyle(fontSize: 12)),
          ]),
    ]);
  }

  Widget _file(BuildContext context, Map file, int index) {
    final previous = file['previous'] as Map?;
    final channel = file['channel'];
    final notes = (file['warnings'] as List? ?? const []);
    final unit = file['x_unit'] ?? '—';
    final text = [
      '${batchShort(file['id'])} · ${file['kind']} · ${_amount(file['bytes'])}',
      if (channel != null)
        t('通道 ${channel + 1} · ${file['channel_name']} · 信号 ${file['y_unit'] ?? '—'}',
            'Channel ${channel + 1} · ${file['channel_name']} · Signal ${file['y_unit'] ?? '—'}'),
      if (file['source_range'] != null)
        '${t('原件', 'Source')}  ${batchBounds(file['source_range'])} $unit',
      if (file['preparation_range'] != null)
        '${t('预处理', 'Preparation')}  ${batchBounds(file['preparation_range'])} $unit',
      if (file['range'] != null)
        '${t('本次范围', 'Analysis')}  ${batchBounds(file['range'])} $unit',
      if (previous != null)
        [
          t('上次', 'Previous'),
          batchStatus(previous['status'], english),
          if (previous['result'] != null) batchShort(previous['result']),
          if (previous['error'] != null) previous['error']
        ].join(' · '),
    ];
    return ExpansionTile(
      tilePadding: EdgeInsets.zero,
      title: Text('$index  ${file['name']}'),
      subtitle: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(text.join('\n')),
        if (file['condition_review'] case final Map review)
          CheckboxListTile(
              key: ValueKey('batch-condition-${file['id']}'),
              contentPadding: EdgeInsets.zero,
              controlAffinity: ListTileControlAffinity.leading,
              title: Text(t('已核对本件实验条件', 'Checked for this input')),
              subtitle: Text((review['terms'] as List).join('\n')),
              value: _checked.contains(review['sha256']),
              onChanged: (v) => setState(() {
                    if (v == true) {
                      _checked.add(review['sha256']);
                    } else {
                      _checked.remove(review['sha256']);
                    }
                  })),
        if (notes.isNotEmpty)
          Text(notes.join('\n'),
              style: TextStyle(color: Theme.of(context).colorScheme.error)),
      ]),
      expandedCrossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SelectableText(
            const JsonEncoder.withIndent('  ').convert({
              for (final k in ['id', 'sha256', 'conditions', 'previous'])
                if (file[k] != null) k: file[k],
            }),
            style: const TextStyle(fontSize: 12))
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    final rows = plan['items'] as List;
    final pending = rows
        .where((r) =>
            r['condition_review'] != null &&
            !_checked.contains(r['condition_review']['sha256']))
        .length;
    return AlertDialog(
        insetPadding: const EdgeInsets.symmetric(vertical: 18, horizontal: 14),
        title: Text(t('确认批量分析 · ${rows.length} 份',
            'Review batch · ${rows.length} files')),
        content: SizedBox(
            width: 635,
            height: 500,
            child: ListView.builder(
                itemCount: rows.length + 1,
                itemBuilder: (ctx, i) => i == 0
                    ? _summary(ctx)
                    : _file(ctx, rows[i - 1] as Map, i))),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: Text(t('返回核对', 'Go back'))),
          FilledButton(
              onPressed:
                  pending == 0 ? () => Navigator.pop(context, true) : null,
              child: Text(pending == 0
                  ? t('确认运行', 'Confirm and run')
                  : t('待核对 $pending 份', '$pending to review'))),
        ]);
  }
}
