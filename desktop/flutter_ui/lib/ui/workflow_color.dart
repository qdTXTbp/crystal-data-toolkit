import 'package:flutter/material.dart';

const workflowColorOp = 'colorimetry';
const workflowColorTitle = 'CIE 透射色度';
const _labels = {
  'illuminant': '标准光源',
  'observer': '标准观察者',
  'unit': '透过率单位',
  'range': '积分波段',
};
const _choices = {
  'illuminant': {'A': 'A', 'D50': 'D50', 'D65': 'D65'},
  'observer': {'2': 'CIE 1931 · 2°', '10': 'CIE 1964 · 10°'},
  'unit': {'percent': '透过率 %T（0–100）', 'fraction': '透过率 T（0–1）'},
  'range': {'full': '360–830 nm · 全波段', 'visible': '380–780 nm · 截断估算'},
};

// Only these choices travel with a template. The path length and consent
// belong to a specific revision of a single sample.
Map<String, String> colorTemplateFields(Map data) => {
      for (final entry in _choices.entries)
        if (entry.value.containsKey(data[entry.key]))
          entry.key: data[entry.key] as String,
    };

bool colorTemplateReady(Map options) =>
    options.length == _choices.length &&
    colorTemplateFields(options).length == _choices.length;

String colorConditions(Map data) => [
      for (final k in _choices.keys) _choices[k]![data[k]] ?? '未选${_labels[k]}'
    ].join(' · ');

class WorkflowColorOptions extends StatefulWidget {
  const WorkflowColorOptions({super.key, required this.previous});
  final Map previous;

  @override
  State<WorkflowColorOptions> createState() => _ColorOptionsState();
}

class _ColorOptionsState extends State<WorkflowColorOptions> {
  late final values = colorTemplateFields(widget.previous);

  @override
  Widget build(BuildContext context) => AlertDialog(
          scrollable: true,
          title: const Text('CIE 透射色度 · 模板参数'),
          content: SizedBox(
              width: 460,
              child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('直接读取质检后的原始透射谱。请按实际测量条件选择四项参数。光程和确认按样品单独复核。'),
                    for (final entry in _choices.entries) ...[
                      const SizedBox(height: 12),
                      Text(_labels[entry.key]!),
                      DropdownButton<String>(
                          key: ValueKey('color-option-${entry.key}'),
                          value: values[entry.key],
                          hint: const Text('请选择'),
                          isExpanded: true,
                          items: [
                            for (final choice in entry.value.entries)
                              DropdownMenuItem(
                                  value: choice.key, child: Text(choice.value))
                          ],
                          onChanged: (v) {
                            if (v != null)
                              setState(() => values[entry.key] = v);
                          })
                    ],
                    if (values['range'] == 'visible')
                      const Text('截断估算的白点也使用 380–780 nm，请与全波段结果分开比较。'),
                    const Text('原谱应覆盖所选波段，采样间距不超过 5 nm。')
                  ])),
          actions: [
            TextButton(
                onPressed: () => Navigator.pop(context),
                child: const Text('取消')),
            FilledButton(
                onPressed: colorTemplateReady(values)
                    ? () => Navigator.pop(context, values)
                    : null,
                child: const Text('应用参数'))
          ]);
}

Future<Map<String, dynamic>?> confirmWorkflowColor(
    BuildContext context, Map pending, String sample) {
  final token = pending['token'];
  final channel = pending['channel'];
  final source = pending['source_sha256'];
  if (token is! String ||
      token.isEmpty ||
      channel is! int ||
      channel < 0 ||
      source is! String ||
      source.isEmpty ||
      !colorTemplateReady(colorTemplateFields(pending))) {
    throw const FormatException('色度复核信息不完整，请重新加载任务。');
  }
  final recorded = pending['path_mm'];
  final checks = {
    'nm': '已核对横轴为波长，单位 nm',
    'reference': '已核对本次测量的参比条件',
    'emission': '已排除样品发光对透射光的贡献',
    'unit': '已确认原始纵轴为${_choices["unit"]![pending["unit"]]}',
  };
  final checked = <String>{};
  var input = '';
  return showDialog<Map<String, dynamic>>(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => StatefulBuilder(builder: (ctx, update) {
            final complete = checked.length == checks.length;
            final path = recorded == null
                ? double.tryParse(input.trim())
                : recorded is num
                    ? recorded.toDouble()
                    : null;
            final valid =
                path != null && path.isFinite && path >= 1e-6 && path <= 1e5;
            return AlertDialog(
                scrollable: true,
                title: const Text('复核本次透射色度测量'),
                content: SizedBox(
                    width: 510,
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(sample,
                              style: Theme.of(ctx).textTheme.titleMedium),
                          Text(
                              '通道 ${channel + 1} · ${pending["channel_label"] ?? ""}'),
                          SelectableText('原件 SHA-256 · $source'),
                          const Divider(),
                          Text(colorConditions(pending)),
                          if (pending['range'] == 'visible')
                            const Text('白点与色度均为截断估算，不能与全波段结果直接比较。'),
                          for (final entry in checks.entries)
                            CheckboxListTile(
                                key: ValueKey('color-check-${entry.key}'),
                                contentPadding: EdgeInsets.zero,
                                value: checked.contains(entry.key),
                                title: Text(entry.value),
                                onChanged: (v) => update(() {
                                      if (v == true) {
                                        checked.add(entry.key);
                                      } else {
                                        checked.remove(entry.key);
                                      }
                                    })),
                          if (recorded != null)
                            Text(valid
                                ? '原件记录光程 · $recorded mm（只读）'
                                : '原件记录光程无效，请核对原件后重新建立任务。')
                          else
                            TextField(
                                key: const Key('color-path-mm'),
                                enabled: complete,
                                onChanged: (v) => update(() => input = v),
                                decoration: InputDecoration(
                                    labelText: '本样品光程 (mm)',
                                    helperText: '请先完成四项复核，再填写本样品实测光程。',
                                    errorText: input.trim().isNotEmpty && !valid
                                        ? '光程须为 0.000001–100000 mm 的有限正数。'
                                        : null))
                        ])),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(ctx),
                      child: const Text('稍后复核')),
                  FilledButton(
                      key: const Key('color-confirm'),
                      onPressed: complete && valid
                          ? () => Navigator.pop(ctx, <String, dynamic>{
                                'token': token,
                                'confirmed': true,
                                'path_mm': path,
                              })
                          : null,
                      child: const Text('确认并计算色度'))
                ]);
          }));
}
