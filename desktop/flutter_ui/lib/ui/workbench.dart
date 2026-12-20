import 'dart:typed_data';

import 'package:flutter/material.dart';
import '../api.dart' show exportFailure;

/// 绘图工作台：左边选图型，中间看预览，右边改标题，底部导出。
///
/// 复用的都是已有端点：预览走 /api/chart?fmt=png，导出走 /api/chart/export。
/// 预览图由外部注入 loader（便于测试时替换成假数据）。
class WorkbenchDialog extends StatefulWidget {
  const WorkbenchDialog({
    super.key,
    required this.loader,
    required this.onExport,
    this.types = const <String, String>{
      'line': '折线',
      'stem': '峰棒',
      'scatter': '散点',
      'bar': '峰强柱',
      'box': '分段箱线',
      'waterfall': '瀑布',
      'mirror': '镜像',
      'polar': '极坐标',
      'diffraction': '衍射图',
      'heatmap': '强度热图',
    },
    this.initialType = 'stem',
  });

  final Map<String, String> types;
  final String initialType;
  final Future<Uint8List> Function(String url) loader;
  final Future<void> Function(String type, String fmt, String title) onExport;

  @override
  State<WorkbenchDialog> createState() => _WorkbenchDialogState();
}

class _WorkbenchDialogState extends State<WorkbenchDialog> {
  late String type = widget.initialType;
  final _titleCtrl = TextEditingController();
  final _loCtrl = TextEditingController();
  final _hiCtrl = TextEditingController();
  Future<Uint8List>? _img;
  String _note = '';
  bool _exporting = false;

  Future<void> _export(String format) async {
    if (_exporting) return;
    setState(() {
      _exporting = true;
      _note = '';
    });
    String message;
    try {
      await widget.onExport(type, format, _rangeTitle());
      message = '已导出 ${format.toUpperCase()}';
    } catch (e) {
      message = exportFailure(e, '导出失败：');
    }
    if (mounted) {
      setState(() {
        _exporting = false;
        _note = message;
      });
    }
  }

  @override
  void initState() {
    super.initState();
    _reload();
  }

  @override
  void dispose() {
    _titleCtrl.dispose();
    super.dispose();
  }

  void _reload() {
    final title = _titleCtrl.text.trim();
    var url = '/api/chart?type=' + type + '&fmt=png&t=' +
        DateTime.now().millisecondsSinceEpoch.toString() +
        (title.isEmpty ? '' : '&title=' + Uri.encodeQueryComponent(title));
    final lo = double.tryParse(_loCtrl.text.trim());
    final hi = double.tryParse(_hiCtrl.text.trim());
    if (lo != null && hi != null && hi > lo) {
      url += '&xmin=' + lo.toString() + '&xmax=' + hi.toString();
    }
    setState(() {
      _img = widget.loader(url);
      _note = '图型：' + (widget.types[type] ?? type);
    });
  }

  /// 导出时把范围拼进标题，后端 export 只需一个 title 参数即可记录范围。
  String _rangeTitle() {
    final t = _titleCtrl.text.trim();
    final lo = _loCtrl.text.trim();
    final hi = _hiCtrl.text.trim();
    if (lo.isEmpty || hi.isEmpty) return t;
    return (t.isEmpty ? '图' : t) + ' (' + lo + '–' + hi + ')';
  }

  @override
  Widget build(BuildContext context) {
    return Dialog(
      insetPadding: const EdgeInsets.all(18),
      child: SizedBox(
        width: 980,
        height: 660,
        child: Column(
          children: [
            Container(
              height: 34,
              padding: const EdgeInsets.symmetric(horizontal: 10),
              alignment: Alignment.centerLeft,
              child: const Text('绘图工作台',
                  style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600)),
            ),
            const Divider(height: 1),
            Expanded(
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  // 左：对象（图型）
                  SizedBox(
                    width: 132,
                    child: ListView(
                      children: [
                        for (final e in widget.types.entries)
                          GestureDetector(
                            behavior: HitTestBehavior.opaque,
                            onTap: () {
                              setState(() => type = e.key);
                              _reload();
                            },
                            child: Container(
                              padding: const EdgeInsets.symmetric(
                                  horizontal: 10, vertical: 7),
                              color: type == e.key
                                  ? Theme.of(context).colorScheme.primaryContainer
                                  : Colors.transparent,
                              child: Text(e.value,
                                  style: TextStyle(
                                      fontSize: 11.5,
                                      fontWeight: type == e.key
                                          ? FontWeight.w600
                                          : FontWeight.normal)),
                            ),
                          ),
                      ],
                    ),
                  ),
                  const VerticalDivider(width: 1),
                  // 中：预览
                  Expanded(
                    child: Container(
                      color: Theme.of(context).colorScheme.surfaceContainer,
                      padding: const EdgeInsets.all(8),
                      child: FutureBuilder<Uint8List>(
                        future: _img,
                        builder: (c, snap) {
                          if (snap.hasError) {
                            return Center(
                                child: Text('预览失败：' + snap.error.toString(),
                                    style: const TextStyle(fontSize: 11)));
                          }
                          if (!snap.hasData) {
                            return const Center(
                                child: SizedBox(
                                    width: 18,
                                    height: 18,
                                    child: CircularProgressIndicator(
                                        strokeWidth: 2)));
                          }
                          return Image.memory(snap.data!,
                              gaplessPlayback: true, fit: BoxFit.contain);
                        },
                      ),
                    ),
                  ),
                  const VerticalDivider(width: 1),
                  // 右：属性
                  SizedBox(
                    width: 200,
                    child: Padding(
                      padding: const EdgeInsets.all(10),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          const Text('属性',
                              style: TextStyle(
                                  fontSize: 11.5, fontWeight: FontWeight.w600)),
                          const SizedBox(height: 8),
                          TextField(
                            controller: _titleCtrl,
                            style: const TextStyle(fontSize: 11.5),
                            decoration: const InputDecoration(
                                isDense: true,
                                border: OutlineInputBorder(),
                                labelText: '标题'),
                            onSubmitted: (_) => _reload(),
                          ),
                          const SizedBox(height: 8),
                          Row(children: [
                            Expanded(
                              child: TextField(
                                controller: _loCtrl,
                                style: const TextStyle(fontSize: 11.5),
                                decoration: const InputDecoration(
                                    isDense: true,
                                    border: OutlineInputBorder(),
                                    labelText: 'x 最小'),
                              ),
                            ),
                            const SizedBox(width: 4),
                            Expanded(
                              child: TextField(
                                controller: _hiCtrl,
                                style: const TextStyle(fontSize: 11.5),
                                decoration: const InputDecoration(
                                    isDense: true,
                                    border: OutlineInputBorder(),
                                    labelText: 'x 最大'),
                              ),
                            ),
                          ]),
                          const SizedBox(height: 6),
                          OutlinedButton(
                              onPressed: _reload, child: const Text('应用')),
                          const SizedBox(height: 6),
                          OutlinedButton(
                              onPressed: _exporting ? null : () => _export('png'),
                              child: const Text('导出 PNG')),
                          const SizedBox(height: 4),
                          OutlinedButton(
                              onPressed: _exporting ? null : () => _export('svg'),
                              child: const Text('导出 SVG')),
                          const Spacer(),
                          Text(_note,
                              style: TextStyle(
                                  fontSize: 10, color: Theme.of(context).colorScheme.onSurfaceVariant)),
                        ],
                      ),
                    ),
                  ),
                ],
              ),
            ),
            Align(
              alignment: Alignment.centerRight,
              child: Padding(
                padding: const EdgeInsets.all(8),
                child: TextButton(
                    onPressed: () => Navigator.pop(context),
                    child: const Text('关闭')),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
