import 'dart:typed_data';
import 'package:flutter/material.dart';
import '../api.dart';

class PublicationDialog extends StatefulWidget {
  const PublicationDialog(
      {super.key,
      required this.api,
      required this.project,
      required this.record});
  final Api api;
  final String project;
  final Map<String, dynamic> record;
  @override
  State<PublicationDialog> createState() => _PublicationDialogState();
}

class _PublicationDialogState extends State<PublicationDialog> {
  int width = 85, dpi = 300, digits = 4, font = 8;
  double line = 1;
  bool mono = false, reverse = false, legend = true, busy = false;
  String? error;
  late Future<Uint8List> image;
  String get url =>
      Uri(path: '/api/desktop/project/publication', queryParameters: {
        'id': widget.project,
        'result': widget.record['id'].toString(),
        'width': '$width',
        'dpi': '$dpi',
        'decimals': '$digits',
        'font': '$font',
        'line': '$line',
        'legend': legend ? '1' : '0',
        'mono': mono ? '1' : '0',
        'reverse': reverse ? '1' : '0',
      }).toString();

  @override
  void initState() {
    super.initState();
    image = widget.api.getBytes('$url&preview=1');
  }

  void change(VoidCallback update) {
    setState(() {
      update();
      error = null;
      image = widget.api.getBytes('$url&preview=1');
    });
  }

  Future<void> save() async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final response = await widget.api.getJson(url);
      if (mounted) Navigator.pop(context, response['path']);
    } catch (e) {
      if (mounted)
        setState(() {
          error = e.toString();
          busy = false;
        });
    }
  }

  Widget choice<T>(
          String label, T value, List<T> values, ValueChanged<T> apply) =>
      SizedBox(
          width: 124,
          child: DropdownButtonFormField<T>(
              initialValue: value,
              decoration: InputDecoration(labelText: label, isDense: true),
              items: [
                for (final v in values)
                  DropdownMenuItem(value: v, child: Text('$v'))
              ],
              onChanged: busy
                  ? null
                  : (v) {
                      if (v != null) change(() => apply(v));
                    }));

  @override
  Widget build(BuildContext context) {
    final graph = widget.record['data']['series'] != null;
    return AlertDialog(
        title: const Text('出版图表 · 版式预览'),
        content: SizedBox(
            width: 740,
            child: SingleChildScrollView(
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                  Text(widget.record['data']['summary'].toString()),
                  const SizedBox(height: 14),
                  Wrap(spacing: 16, runSpacing: 14, children: [
                    choice('版宽 (mm)', width, [85, 120, 180], (v) => width = v),
                    choice('PNG (dpi)', dpi, [300, 600], (v) => dpi = v),
                    choice('字号 (pt)', font, [7, 8, 9, 10], (v) => font = v),
                    choice('表格小数位', digits, [2, 3, 4, 5, 6], (v) => digits = v),
                    if (graph)
                      choice<double>(
                          '线宽 (pt)', line, [0.6, 1, 1.5, 2], (v) => line = v),
                  ]),
                  if (graph)
                    Wrap(spacing: 8, children: [
                      FilterChip(
                          label: const Text('黑白线型'),
                          selected: mono,
                          onSelected:
                              busy ? null : (v) => change(() => mono = v)),
                      FilterChip(
                          label: const Text('横轴反向'),
                          selected: reverse,
                          onSelected:
                              busy ? null : (v) => change(() => reverse = v)),
                      FilterChip(
                          label: const Text('图例'),
                          selected: legend,
                          onSelected:
                              busy ? null : (v) => change(() => legend = v)),
                    ]),
                  const SizedBox(height: 12),
                  SizedBox(
                      height: 330,
                      child: Center(
                          child: FutureBuilder<Uint8List>(
                              future: image,
                              builder: (context, snapshot) {
                                if (snapshot.connectionState !=
                                    ConnectionState.done)
                                  return const CircularProgressIndicator();
                                if (snapshot.hasError)
                                  return SelectableText(
                                      snapshot.error.toString());
                                return Image.memory(snapshot.requireData,
                                    fit: BoxFit.contain);
                              }))),
                  const SizedBox(height: 8),
                  const Text(
                      '图件 PNG / SVG / PDF · 数据 XLSX / CSV / LaTeX · 图注、参数及校验清单'),
                  if (error != null)
                    SelectableText(error!,
                        style: TextStyle(
                            color: Theme.of(context).colorScheme.error)),
                ]))),
        actions: [
          TextButton(
              onPressed: busy ? null : () => Navigator.pop(context),
              child: const Text('取消')),
          FilledButton.icon(
              onPressed: busy ? null : save,
              icon: const Icon(Icons.archive_outlined),
              label: Text(busy ? '正在生成…' : '导出图表包')),
        ]);
  }
}
