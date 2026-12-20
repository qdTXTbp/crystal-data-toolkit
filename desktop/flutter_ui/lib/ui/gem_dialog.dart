import 'dart:io';
import 'package:flutter/material.dart';
import '../api.dart';

class GemDialog extends StatefulWidget {
  const GemDialog(
      {super.key,
      required this.api,
      required this.project,
      required this.name});
  final Api api;
  final String project, name;
  @override
  State<GemDialog> createState() => _GemDialogState();
}

class _GemDialogState extends State<GemDialog> {
  final fields = <String, String>{};
  String? photo, error;
  bool busy = false;

  Future<void> run(Future<void> Function() action) async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      await action();
    } catch (e) {
      if (mounted) setState(() => error = e.toString());
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> pick() async {
    final reply = await widget.api.getJson('/api/pick?kind=photo');
    final paths = reply['paths'] as List;
    if (mounted && paths.isNotEmpty)
      setState(() => photo = paths.first as String);
  }

  String? get measurementIssue {
    for (final key in ['折射率下限', '折射率上限', '双折射实测值', '相对密度']) {
      final raw = fields[key] ?? '';
      if (raw.isEmpty) continue;
      final value = double.tryParse(raw);
      final zeroAllowed = key == '双折射实测值';
      if (value == null || !value.isFinite || value < 0 || !zeroAllowed && value == 0) {
        return '$key 请输入${zeroAllowed ? "非负数" : "正数"}，未知时留空。';
      }
    }
    final lo = double.tryParse(fields['折射率下限'] ?? '');
    final hi = double.tryParse(fields['折射率上限'] ?? '');
    if (lo != null && hi != null && lo > hi) return '折射率下限不能高于上限。';
    return null;
  }

  Future<void> save() async {
    if (measurementIssue != null) return;
    final result = await widget.api.postJson('/api/desktop/project/observe', {
      'project': widget.project,
      'fields': fields,
      'photo': photo,
    });
    if (mounted) Navigator.pop(context, result);
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
          title: Text('宝石观察 · ${widget.name}'),
          content: SizedBox(
              width: 680,
              child: SingleChildScrollView(
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                    const Text('未知项留空。双折射仅记录实测值，折射率上下限不会自动相减。'),
                    for (final group in const {
                      '测量信息': ['观察者', '测点', '测次', '测量方向', '处理状态'],
                      '折射率与密度': [
                        '折射率下限',
                        '折射率上限',
                        '折射率测量条件',
                        '双折射实测值',
                        '相对密度',
                        '密度测法'
                      ],
                      '肉眼与显微观察': ['多色性', '长波荧光', '短波荧光', '荧光条件', '显微条件', '包裹体类别', '包裹体描述', '备注'],
                    }.entries) ...[
                      Padding(
                          padding: const EdgeInsets.symmetric(vertical: 12),
                          child: Text(group.key,
                              style: Theme.of(context).textTheme.titleSmall)),
                      Wrap(spacing: 10, runSpacing: 10, children: [
                        for (final label in group.value)
                          SizedBox(
                              width: 208,
                              child: TextFormField(
                                enabled: !busy,
                                decoration: InputDecoration(
                                    labelText: label,
                                    border: const OutlineInputBorder(),
                                    isDense: true),
                                onChanged: (v) => setState(() {
                                  fields[label] = v.trim();
                                  error = null;
                                }),
                              )),
                      ]),
                    ],
                    const SizedBox(height: 12),
                    OutlinedButton.icon(
                        onPressed: busy ? null : () => run(pick),
                        icon: const Icon(Icons.add_photo_alternate_outlined),
                        label: Text(photo == null ? '添加包裹体照片' : '更换照片')),
                    if (photo != null)
                      Row(children: [
                        Expanded(
                            child: Image.file(File(photo!),
                                height: 125,
                                cacheWidth: 400,
                                fit: BoxFit.contain,
                                errorBuilder: (_, __, ___) =>
                                    const Text('无法预览照片'))),
                        IconButton(
                            onPressed: busy
                                ? null
                                : () => setState(() => photo = null),
                            icon: const Icon(Icons.close)),
                      ]),
                  ]))),
          actions: [
            if ((measurementIssue ?? error) case final String issue)
              Text(issue, style: TextStyle(color: Theme.of(context).colorScheme.error)),
            TextButton(
                onPressed: busy ? null : () => Navigator.pop(context),
                child: const Text('取消')),
            FilledButton(
                onPressed: busy || measurementIssue != null ? null : () => run(save),
                child: Text(busy ? '正在保存…' : '保存观察表')),
          ]);
}
