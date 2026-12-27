import 'dart:io';
import 'package:flutter/material.dart';
import '../api.dart';
import 'scientific_labels.dart';

Future<List<String>> batchPaths(String folder, List extensions) async {
  final paths = <String>[];
  await for (final file in Directory(folder).list(followLinks: false)) {
    if (file is! File ||
        !extensions.cast<String>().any(file.path.toLowerCase().endsWith))
      continue;
    paths.add(file.path);
    if (paths.length > 500)
      throw const FormatException('目录内有超过 500 个候选文件，请拆分目录后导入。');
  }
  if (paths.isEmpty)
    throw FormatException('此目录没有适合模板的文件（${extensions.join("、")}）。');
  return paths..sort();
}

class BatchFolder extends StatefulWidget {
  const BatchFolder(
      {super.key,
      required this.api,
      required this.paths,
      required this.project,
      required this.spec});
  final Api api;
  final List<String> paths;
  final String project;
  final Map spec;
  @override
  State<BatchFolder> createState() => _BatchFolderState();
}

class _BatchFolderState extends State<BatchFolder> {
  late final chosen = widget.paths.toSet();
  bool busy = false, stop = false, confirmed = false, finished = false;
  final ids = <String>{};
  final errors = <String>[];
  int handled = 0;
  Future<void> run() async {
    setState(() => busy = true);
    final paths = chosen.toList();
    final s = widget.spec;
    for (int i = 0; i < paths.length && !stop && mounted; i += 10) {
      final chunk = paths.skip(i).take(10).toList();
      try {
        final res = await widget.api.postJson('/api/desktop/project/import', {
          'project': widget.project,
          'kind': s['kind'],
          'paths': chunk,
          if (s['mapping'] != null) 'mapping': s['mapping'],
          if (s['unit'] != null) 'conditions': {'intensity_unit': s['unit']}
        });
        for (final item in res['added']) {
          ids.add(item['id']);
        }
        errors.addAll((res['errors'] as List).cast<String>());
      } catch (e) {
        errors.add('第 ${i + 1}–${i + chunk.length} 项状态待核对 · $e');
        stop = true;
      }
      if (mounted) setState(() => handled += chunk.length);
    }
    if (mounted)
      setState(() {
        busy = false;
        finished = true;
      });
  }

  @override
  Widget build(BuildContext context) {
    final s = widget.spec, unit = s['unit'];
    final needsCheck = unit != null || s['mapping'] != null;
    final policy = s['mapping']?['missing_policy'] ?? 'reject';
    const missingLabels = {
      'reject': '阻止导入',
      'mask': '任一所选通道缺值时跳过整行',
      'interpolate': '按横坐标线性插值，不外推'
    };
    return PopScope(
        canPop: !busy && !finished,
        child: AlertDialog(
            title: const Text('从目录导入 · 当前样品'),
            content: SizedBox(
                width: 610,
                height: 440,
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('${s["axis"] ?? s["kind"]} · 只读取当前目录，不进入子目录'),
                      if (busy || finished) ...[
                        LinearProgressIndicator(value: handled / chosen.length),
                        Text(
                            '已处理 $handled / ${chosen.length} · 接收 ${ids.length} · 问题 ${errors.length}'),
                        if (stop) const Text('已停止继续导入，已接收文件保留。'),
                        Expanded(
                            child: ListView(children: [
                          for (final msg in errors) SelectableText(msg)
                        ]))
                      ] else ...[
                        if (needsCheck)
                          CheckboxListTile(
                              title: const Text('确认所选文件均适用以下模板条件'),
                              subtitle: Text(
                                  '强度单位 ${unit ?? "未记录"} · 横轴列 ${s["mapping"]?["x_column"] ?? "自动"} · 强度列 ${s["mapping"]?["y_columns"] ?? "自动"} · 空值处理 ${missingLabels[policy] ?? policy}'),
                              value: confirmed,
                              onChanged: (v) => setState(() => confirmed = v!)),
                        CheckboxListTile(
                            title: Text(
                                '全选 · ${chosen.length} / ${widget.paths.length}'),
                            value: chosen.length == widget.paths.length,
                            onChanged: (v) => setState(() {
                                  if (v == true) {
                                    chosen.addAll(widget.paths);
                                  } else {
                                    chosen.clear();
                                  }
                                  confirmed = false;
                                })),
                        Expanded(
                            child: ListView.builder(
                                itemCount: widget.paths.length,
                                itemBuilder: (_, i) {
                                  final path = widget.paths[i];
                                  return CheckboxListTile(
                                      title: Text(
                                          File(path).uri.pathSegments.last),
                                      value: chosen.contains(path),
                                      onChanged: (v) => setState(() {
                                            if (v == true) {
                                              chosen.add(path);
                                            } else {
                                              chosen.remove(path);
                                            }
                                            confirmed = false;
                                          }));
                                }))
                      ]
                    ])),
            actions: [
              if (busy)
                TextButton(
                    onPressed: stop ? null : () => setState(() => stop = true),
                    child: const Text('当前组完成后停止'))
              else if (finished)
                FilledButton(
                    onPressed: () => Navigator.pop(context, ids),
                    child: const Text('核对批次文件'))
              else ...[
                TextButton(
                    onPressed: () => Navigator.pop(context),
                    child: const Text('取消')),
                FilledButton(
                    onPressed: chosen.isEmpty || (needsCheck && !confirmed)
                        ? null
                        : run,
                    child: const Text('导入所选文件'))
              ]
            ]));
  }
}

class BatchSummary extends StatefulWidget {
  const BatchSummary({super.key, required this.initial, required this.read});
  final Map initial;
  final Future<Map> Function(List<double>? window) read;
  @override
  State<BatchSummary> createState() => _BatchSummaryState();
}

class _BatchSummaryState extends State<BatchSummary> {
  late Map data = widget.initial;
  late String lo = data['window']?[0]?.toString() ?? '',
      hi = data['window']?[1]?.toString() ?? '';
  String? error;
  bool busy = false, dirty = false;
  Future<void> refresh() async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final window = lo.trim().isEmpty && hi.trim().isEmpty
          ? null
          : [double.parse(lo), double.parse(hi)];
      if (window != null &&
          (!window.every((v) => v.isFinite) || window[0] >= window[1]))
        throw const FormatException();
      data = await widget.read(window);
      dirty = false;
    } on FormatException {
      error = '请填写递增的起止值，或同时清空。';
    } catch (e) {
      error = e.toString();
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final rows = data['rows'] as List;
    final peak = const {'fit', 'peaks'}.contains(data['operation']);
    return AlertDialog(
        title: const Text('批次汇总'),
        content: SizedBox(
            width: 650,
            height: 490,
            child:
                Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              if (peak) ...[
                Text('峰位窗口 · ${data["axis"]} · 只统计覆盖全窗且无复核提示的单峰记录。起点和终点均留空后点击「更新统计」可取消统计。'),
                Row(children: [
                  for (final first in [true, false])
                    Expanded(
                        child: TextFormField(
                            enabled: !busy,
                            initialValue: first ? lo : hi,
                            decoration: InputDecoration(
                                labelText: first ? '统计起点' : '统计终点'),
                            onChanged: (v) => setState(() {
                                  if (first) {
                                    lo = v;
                                  } else {
                                    hi = v;
                                  }
                                  dirty = true;
                                }))),
                  TextButton(
                      onPressed: busy ? null : refresh,
                      child: const Text('更新统计'))
                ]),
                if (!dirty && data['window'] != null)
                  SelectableText(
                      '有效 n = ${data["n"]} · 峰位均值 ${data["mean"] ?? "—"} · 样本标准差 ${data["sd"] ?? "—"}')
              ],
              if (error != null)
                Text(error!,
                    style:
                        TextStyle(color: Theme.of(context).colorScheme.error)),
              if (busy) const LinearProgressIndicator(),
              if (dirty)
                const Text('窗口已更改，请更新统计。')
              else
                Expanded(
                    child: ListView.builder(
                        itemCount: rows.length,
                        itemBuilder: (_, i) {
                          final r = rows[i];
                          return ListTile(
                              title: Text('${i + 1} · ${r["文件"]} · ${r["状态"]}'),
                              subtitle: SelectableText([
                                for (final k in [
                                  '统计',
                                  '峰位',
                                  '半高宽',
                                  '拟合峰面积',
                                  '突出度',
                                  'RMSE',
                                  '摘要',
                                  '复核提示',
                                  '错误'
                                ])
                                  if (r[k] != null && r[k] != '')
                                    '${peakWidthLabel(k)} ${r[k]}'
                              ].join(' · ')));
                        }))
            ])),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context), child: const Text('关闭')),
          if (peak)
            FilledButton(
                onPressed:
                    busy || dirty ? null : () => Navigator.pop(context, data),
                child: const Text('用于本次导出'))
        ]);
  }
}
