import 'dart:typed_data';

import 'package:flutter/material.dart';
import '../api.dart' show exportFailure;
import 'api_payloads.dart';
import 'command_icons.dart';

String chartMessage(String text) => text
    .replaceFirst(RegExp(r'^HTTP \d+:\s*'), '')
    .replaceFirst(RegExp(r'^(?:CurveError|ValueError|RuntimeError):\s*'), '')
    .replaceFirst(RegExp(r'^\[[a-z_]+\]\s*'), '');

class CurvePreviewProblem extends StatelessWidget {
  const CurvePreviewProblem({super.key, required this.message, required this.canPlot,
    required this.table, required this.ternary});
  final String message;
  final bool canPlot;
  final VoidCallback table, ternary;
  @override
  Widget build(BuildContext context) => SingleChildScrollView(
    padding: const EdgeInsets.all(18),
    child: Column(mainAxisSize: MainAxisSize.min, children: [
      Text('无法按光谱预览', style: Theme.of(context).textTheme.titleSmall),
      const SizedBox(height: 8),
      Text(chartMessage(message), textAlign: TextAlign.center),
      if (canPlot) ...[
        const SizedBox(height: 12),
        Wrap(spacing: 6, runSpacing: 6, children: [
          OutlinedButton.icon(onPressed: table, icon: Icon(commandIcon('quick.sheet')),
            label: const Text('打开工作表')),
          OutlinedButton.icon(onPressed: ternary, icon: Icon(commandIcon('quick.ternary')),
            label: const Text('三元成分图')),
        ]),
      ]
    ]),
  );
}

class CompositionInspector extends StatelessWidget {
  const CompositionInspector({super.key, required this.source, required this.english,
      this.asSpectrum, this.backToSample, required this.composition, required this.openAnother});
  final String source;
  final bool english;
  final Map? composition;
  final VoidCallback? asSpectrum, backToSample;
  final VoidCallback openAnother;
  void _details(BuildContext context) {
    final data = composition!;
    final labels = (data['labels'] as List).cast<String>();
    final rows = data['rows'] as List;
    final groups = data['groups'] as List?;
    String pct(num n) => n > 0 && n * 100 < .00005 ? '<0.0001%' : n < 1 && n * 100 > 99.99995 ? '>99.9999%' : '${(100 * n).toStringAsFixed(4)}%';
    showDialog<void>(context: context, builder: (c) => AlertDialog(
      title: Text(english ? 'Composition · ${rows.length} / ${data["count"]}' : '归一化组分 · 前 ${rows.length} / ${data["count"]} 行'),
      content: SingleChildScrollView(child: SingleChildScrollView(scrollDirection: Axis.horizontal,
        child: DataTable(columnSpacing: 22, columns: [
          const DataColumn(label: Text('#')),
          for (final label in labels) DataColumn(label: Text(label), numeric: true),
          if (groups != null) DataColumn(label: Text(english ? 'Group' : '分组')),
        ], rows: [
          for (var i = 0; i < rows.length; ++i)
            DataRow(cells: [
              DataCell(Text('${i+1}')),
              for (final value in rows[i] as List) DataCell(Text(pct(value))),
              if (groups != null) DataCell(Text(groups[i])),
            ])
        ]))),
      actions: [TextButton(onPressed: () => Navigator.pop(c), child: Text(english ? 'Back to plot' : '返回图表'))],
    ));
  }
  @override
  Widget build(BuildContext context) {
    String t(String zh, String en) => english ? en : zh;
    final theme = Theme.of(context);
    return Material(color: theme.colorScheme.surface,
      child: ListView(padding: const EdgeInsets.all(14), children: [
        Text(t('检查器 · 三元成分图','Inspector · Ternary'),style:theme.textTheme.titleSmall),
        const Divider(height: 24),
        Text(leafName(source), style: theme.textTheme.labelLarge),
        const SizedBox(height: 12),
        Text(t('第 1、2、3 列分别对应左下、右下和上顶点。','Columns 1–3 correspond to the lower left, lower right and top vertices.')),
        const SizedBox(height: 10),
        Text(t('每行归一化至 100%。请确保三列计量基准相同。','Each row is normalized to 100%. Use the same basis for all three columns.')),
        const SizedBox(height: 10),
        Text(t('可选第 4 列“分组”，最多 8 组。','Column 4 can be named Group, up to 8 groups.')),
        const SizedBox(height: 18),
        if (composition != null) ...[
          Text(t('${composition!["count"]} 个点', '${composition!["count"]} points') +
            (composition!['groups'] == null ? '' : t(' · ${composition!["group_count"]} 组',' · ${composition!["group_count"]} groups'))),
          const SizedBox(height: 8),
          OutlinedButton.icon(onPressed: () => _details(context), icon: Icon(commandIcon('quick.sheet')),
            label: Text(t('核对组分','Check composition'))),
          const SizedBox(height: 8),
        ],
        OutlinedButton.icon(onPressed: openAnother, icon: Icon(commandIcon('quick.add')),
          label: Text(t('另选成分表','Choose another table'))),
        const SizedBox(height: 8),
        if(backToSample != null)
          TextButton.icon(onPressed: backToSample, icon:const Icon(Icons.arrow_back),
            label:Text(t('返回样品表','Back to sample table')))
        else if(asSpectrum != null)
          TextButton.icon(onPressed: asSpectrum, icon:const Icon(Icons.arrow_back),
            label:Text(t('返回光谱','Back to spectrum'))),
      ]));
  }
}

/// 绘图工作台：左边选图型，中间看预览，右边改标题，底部导出。
///
/// 复用的都是已有端点：预览走 /api/chart?fmt=png，导出走 /api/chart/export。
/// 预览图由外部注入 loader（便于测试时替换成假数据）。
class WorkbenchDialog extends StatefulWidget {
  const WorkbenchDialog({
    super.key,
    required this.loader,
    this.onExport,
    this.onExportUrl,
    this.source = '',
    this.selected = const [],
    this.initialWindow,
    this.initialTitle = '',
    this.axisUnit = '',
    this.peaks = const PeakSettings(),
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
      'ternary': '三元图',
    },
    this.onlyComposition = false,
    this.initialType = 'stem',
  }) : assert(onExport != null || onExportUrl != null);

  final Map<String, String> types;
  final bool onlyComposition;
  final String initialType;
  final Future<Uint8List> Function(String url) loader;
  final String source, initialTitle, axisUnit;
  final List<String> selected;
  final List<double>? initialWindow;
  final PeakSettings peaks;
  final Future<void> Function(String type, String fmt, String title)? onExport;
  final Future<void> Function(String url)? onExportUrl;

  @override
  State<WorkbenchDialog> createState() => _WorkbenchDialogState();
}

class _WorkbenchDialogState extends State<WorkbenchDialog> {
  late String type = widget.initialType;
  final _titleCtrl = TextEditingController();
  final _loCtrl = TextEditingController();
  final _hiCtrl = TextEditingController();
  Map<String, String>? _applied;
  Uint8List? _image;
  String _note = '', _error = '';
  int _request = 0;
  bool _exporting = false, _dirty = false;
  bool _currentChannels = false;
  bool get _multispectrum => type == 'mirror' || type == 'waterfall';
  String get _requirements => switch (type) {
        'mirror' => '镜像图取两条同轴光谱，第一条在上，第二条在下。',
        'waterfall' => '瀑布图至少需要两条横轴和单位一致的光谱。',
        'ternary' => '前三列为非负组分，逐行之和须大于零。可选第四列“分组”。',
        'heatmap' => '将单条光谱分段折叠，至少需要 4 点。多测点空间分布请用分析页的二维成像热图。',
        'polar' => '按角度（°）和非负半径绘制，请核对横轴角度和强度。',
        'diffraction' => '显示实测衍射谱。请核对横轴 2θ（°）。',
        'stem' ||
        'bar' =>
          '使用当前找峰参数 · 峰阈值 ${widget.peaks.threshold}% · 最小间距 ${widget.peaks.distance} ${widget.axisUnit}',
        _ => '预览和导出使用同一组数据。清空横轴两端可恢复全谱。',
      };
  bool get _canExport => !_dirty && !_exporting && _applied != null;

  void _edited(String _) {
    if (_dirty) return;
    setState(() {
      _dirty = true;
      _note = '请先应用修改，再导出。';
    });
  }

  Future<void> _export(String format) async {
    final query = _applied;
    if (!_canExport || query == null) return;
    setState(() {
      _exporting = true;
      _note = '选择保存位置…';
    });
    String message;
    try {
      if (widget.onExportUrl != null) {
        final url =
            ToolCall('/api/chart/export', {...query, 'fmt': format}).url;
        await widget.onExportUrl!(url);
      } else {
        await widget.onExport!(query['type']!, format, query['title'] ?? '');
      }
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
    _titleCtrl.text = widget.initialTitle;
    _loCtrl.text = widget.initialWindow?.first.toString() ?? '';
    _hiCtrl.text = widget.initialWindow?.last.toString() ?? '';
    _reload();
  }

  @override
  void dispose() {
    _titleCtrl.dispose();
    _loCtrl.dispose();
    _hiCtrl.dispose();
    super.dispose();
  }

  Future<void> _reload() async {
    final request = ++_request;
    setState(() {
      _image = null;
      _applied = null;
      _dirty = false;
      _error = '';
      _note = '正在绘图…';
    });
    try {
      final query = chartParameters(
          type: type,
          source: widget.source,
          title: _titleCtrl.text,
          selected: widget.selected,
          currentChannels: _multispectrum && _currentChannels,
          peaks: widget.peaks,
          window: type == 'ternary'
              ? null
              : manualWindow(_loCtrl.text, _hiCtrl.text));
      final data = await widget
          .loader(ToolCall('/api/chart', {...query, 'fmt': 'png'}).url);
      if (!mounted || request != _request) return;
      setState(() {
        _image = data;
        _applied = query;
        if (!_dirty) _note = '预览与导出的图表类型、范围一致。';
      });
    } catch (e) {
      if (!mounted || request != _request) return;
      setState(() {
        _error = e is FormatException ? e.message : '预览失败 · ${chartMessage(e.toString())}';
        _note = '请调整设置后重新应用。';
      });
    }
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
              child: Text(widget.onlyComposition?'三元成分图 · 图题与导出':'绘图工作台',
                    style:
                      TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600)),
            ),
            const Divider(height: 1),
            Expanded(
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  // 左：对象（图型）
                    if (!widget.onlyComposition) ...[
                    SizedBox(
                    width: 132,
                    child: ListView(
                      children: [
                        for (final e in widget.types.entries)
                          GestureDetector(
                            behavior: HitTestBehavior.opaque,
                            onTap: _exporting
                                ? null
                                : () {
                                    setState(() => type = e.key);
                                    _reload();
                                  },
                            child: Container(
                              padding: const EdgeInsets.symmetric(
                                  horizontal: 10, vertical: 7),
                              color: type == e.key
                                  ? Theme.of(context)
                                      .colorScheme
                                      .primaryContainer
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
                    ],
                    // 中：预览
                  Expanded(
                    child: Container(
                      color: Theme.of(context).colorScheme.surfaceContainer,
                      padding: const EdgeInsets.all(8),
                      child: _error.isNotEmpty
                          ? Center(child: SelectableText(_error))
                          : _image == null
                              ? const Center(
                                  child:
                                      CircularProgressIndicator(strokeWidth: 2))
                              : InteractiveViewer(
                                  key: ValueKey(_request),
                                  maxScale: 8,
                                  child: Center(
                                      child: Image.memory(_image!,
                                          fit: BoxFit.contain)),
                                ),
                    ),
                  ),
                  const VerticalDivider(width: 1),
                  // 右：属性
                  SizedBox(
                    width: 200,
                    child: Padding(
                      padding: const EdgeInsets.all(10),
                      child: ListView(
                        children: [
                          if (_multispectrum && !_currentChannels)
                            Tooltip(
                                message: widget.selected.join('\n'),
                                child: Text(
                                    '勾选顺序 · ${widget.selected.length} 条光谱',
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis))
                          else if (widget.source.isNotEmpty)
                            Tooltip(
                                message: widget.source,
                                child: Text(leafName(widget.source),
                                    maxLines: 2,
                                    overflow: TextOverflow.ellipsis)),
                          if (type == 'ternary')
                            const Text('前三列分别对应左下、右下、上顶点。按行归一化至 100%。')
                          else if (widget.axisUnit.isNotEmpty &&
                              (!_multispectrum ||
                                  _currentChannels ||
                                  widget.selected.contains(widget.source)))
                            Text('横轴 · ${widget.axisUnit}'),
                          const SizedBox(height: 8),
                          TextField(
                            controller: _titleCtrl,
                            enabled: !_exporting,
                            onChanged: _edited,
                            style: const TextStyle(fontSize: 11.5),
                            decoration: const InputDecoration(
                                isDense: true,
                                border: OutlineInputBorder(),
                                labelText: '标题'),
                            onSubmitted: (_) => _reload(),
                          ),
                          const SizedBox(height: 8),
                          if (type != 'ternary') Row(children: [
                            Expanded(
                              child: TextField(
                                controller: _loCtrl,
                                onChanged: _edited,
                                enabled: !_exporting,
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
                                onChanged: _edited,
                                enabled: !_exporting,
                                style: const TextStyle(fontSize: 11.5),
                                decoration: const InputDecoration(
                                    isDense: true,
                                    border: OutlineInputBorder(),
                                    labelText: 'x 最大'),
                              ),
                            ),
                          ]),
                          const SizedBox(height: 6),
                          Wrap(spacing: 6, children: [
                            OutlinedButton(
                                onPressed: _exporting ? null : _reload,
                                child: const Text('应用')),
                            if (type != 'ternary')
                              TextButton(
                                  onPressed: _exporting
                                      ? null
                                      : () {
                                          _loCtrl.clear();
                                          _hiCtrl.clear();
                                          _reload();
                                        },
                                  child: const Text('全谱')),
                          ]),
                          for (final fmt in [
                            'png',
                            'svg',
                            if (widget.onExportUrl != null) 'pdf'
                          ])
                            OutlinedButton(
                                onPressed:
                                    _canExport ? () => _export(fmt) : null,
                                child: Text('导出 ${fmt.toUpperCase()}')),
                          const SizedBox(height: 6),
                          Text(_note,
                              style: TextStyle(
                                  fontSize: 10,
                                  color: Theme.of(context)
                                      .colorScheme
                                      .onSurfaceVariant)),
                        ],
                      ),
                    ),
                  ),
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.all(8),
              child: Row(children: [
                Expanded(
                    child: Text(_requirements,
                        style: Theme.of(context).textTheme.bodySmall)),
                if (_multispectrum && widget.source.isNotEmpty)
                  TextButton(
                      onPressed: _exporting
                          ? null
                          : () {
                              _currentChannels = !_currentChannels;
                              _reload();
                            },
                      child: Text(_currentChannels ? '改用勾选列表' : '改用当前文件多通道')),
                TextButton(
                    onPressed: () => Navigator.pop(context),
                    child: const Text('关闭')),
              ]),
            ),
          ],
        ),
      ),
    );
  }
}
