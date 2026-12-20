import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../api.dart';
import 'report_dialog.dart';

const reportTemplatePath = '/api/desktop/workflows/report-template';
const _nodeNames = {
  ...reportOps,
  'statistics': '多样品统计',
  'layout': '排版',
  'report': '报告',
  'export': '导出',
};

class ReportExchangeDialog extends StatefulWidget {
  const ReportExchangeDialog({super.key, required this.api, required this.spec});

  final Api api;
  final Map spec;

  @override
  State<ReportExchangeDialog> createState() => _ReportExchangeState();
}

class _ReportExchangeState extends State<ReportExchangeDialog> {
  final _source = TextEditingController();
  bool _busy = false, _confirmed = false, _copied = false;
  bool get _hasOutput => (widget.spec['output'] as List?)?.isNotEmpty ?? false;
  late bool _importing = !_hasOutput;
  String? _error;
  Map? _preview;

  @override
  void dispose() {
    _source.dispose();
    super.dispose();
  }

  void _reset() {
    _preview = null;
    _confirmed = false;
    _copied = false;
    _error = null;
  }

  Future<void> _work(Future<void> Function() action, {bool reset = true}) async {
    if (_busy) return;
    setState(() {
      if (reset) _reset();
      _error = null;
      _copied = false;
      _busy = true;
    });
    try {
      await action();
    } catch (e) {
      if (mounted) setState(() => _error = e is FormatException ? e.message : e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _check(String input) {
    if (input.trim().isEmpty) throw const FormatException('请先粘贴报告模板。');
    if (utf8.encode(input).length > 65536) {
      throw const FormatException('报告模板不能超过 64 KiB（UTF-8）。');
    }
  }

  Future<void> _paste() async {
    final input = (await Clipboard.getData(Clipboard.kTextPlain))?.text ?? '';
    if (!mounted) return;
    _check(input);
    _source.text = input;
  }

  Future<void> _read() async {
    final input = _source.text;
    if (_importing) _check(input);
    final result = await widget.api.postJson(reportTemplatePath, {
      'action': _importing ? 'preview' : 'export',
      'spec': widget.spec,
      if (_importing) 'text': input,
    });
    if (!mounted || _importing && _source.text != input) return;
    if (result is! Map || result['kind'] != widget.spec['kind'] ||
        result['channel'] != widget.spec['channel'] || result['text'] is! String ||
        result['sha256'] is! String || result['output'] is! List ||
        !const {3, 4}.contains(result['output'].length)) {
      throw const FormatException('报告模板与当前工作流不匹配，请检查技术、通道和节点。');
    }
    setState(() => _preview = result);
  }

  Future<void> _copy() async {
    await Clipboard.setData(ClipboardData(text: _preview!['text']));
    if (mounted) setState(() => _copied = true);
  }

  String get _format {
    if (!_importing) return 'JSON';
    final text = _source.text.trimLeft();
    if (text.startsWith('{')) return 'JSON';
    if (text.startsWith('<')) return 'XML';
    return text.split('\n').first.contains('\t') ? 'TSV' : 'CSV';
  }

  Widget _review(Map result) {
    final List output = result['output'];
    final source = output.first['from'];
    final theme = Theme.of(context);
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      const Divider(height: 24),
      SelectableText(result['summary'], style: theme.textTheme.titleMedium),
      Text([_nodeNames[source], for (final node in output) _nodeNames[node['op']]].join(' → ')),
      Text('交换格式 · $_format → JSON · crystal.report/1'),
      if (output.first['op'] == 'statistics')
        Text('按${statisticsLabels[output.first["options"]["group_by"]]}分组，请从多样品工作流执行。'),
      if (result['removed_footnote'] == true)
        Text('已从交换副本中移除脚注，原模板未改动。', style: TextStyle(color: theme.colorScheme.primary)),
      SelectableText('SHA-256  ${result["sha256"]}', style: theme.textTheme.bodySmall),
      ExpansionTile(
        tilePadding: EdgeInsets.zero,
        title: const Text('查看全部公开字段 · JSON'),
        children: [Align(alignment: Alignment.centerLeft, child: SelectableText(result['text']))],
      ),
      if (_importing)
        CheckboxListTile(
            key: const ValueKey('report-template-confirm'),
            contentPadding: EdgeInsets.zero,
            controlAffinity: ListTileControlAffinity.leading,
            value: _confirmed,
            onChanged: _busy ? null : (v) => setState(() => _confirmed = v == true),
            title: Text(_hasOutput
                ? '已核对输出节点，同意替换当前输出设置及脚注。'
                : '已核对来源节点及输出设置，同意加入当前工作流。'),
            subtitle: const Text('只更新编辑中的输出分支。分析节点、参数和画布不变，不自动保存或执行。')),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final ready = _preview != null;
    return PopScope(
      canPop: !_busy,
      child: AlertDialog(
        title: const Text('交换报告模板'),
        content: SizedBox(
          width: 640,
          child: SingleChildScrollView(
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Wrap(spacing: 8, runSpacing: 4, crossAxisAlignment: WrapCrossAlignment.center, children: [
                for (final mode in [true, false])
                  ChoiceChip(
                      label: Text(mode ? '导入' : '导出'),
                      selected: mode == _importing,
                      onSelected: _busy || !mode && !_hasOutput ? null : (_) {
                        if (mode == _importing) return;
                        setState(() {
                          _importing = mode;
                          _reset();
                        });
                      }),
                Text('${widget.spec["kind"]} · 通道 ${widget.spec["channel"] + 1}'),
              ]),
              if (!_hasOutput) const Text('请先在工作流中连接排版与报告，再导出模板。'),
              const SizedBox(height: 8),
              const Text('crystal.report/1 仅交换报告输出设置，自动去除脚注。不含样品、结果、分析参数或厂商授权。'),
              if (_importing) ...[
                const ExpansionTile(
                    tilePadding: EdgeInsets.zero,
                    title: Text('公开参数表填写规则'),
                    children: [SelectableText(
                        '用 section、parameter、value 三列，每项一行，分区填 report。'
                        '必填 schema、technique、channel、operation、kind、formats、width、dpi、mono。'
                        '参数表通道从 1 开始，JSON 通道从 0 开始。formats 用 | 分隔，mono 填 true 或 false。'
                        '按需指定分组 group_by、宝石指标 field 或峰位窗口 lo 和 hi。')]),
                const SizedBox(height: 12),
                TextField(
                    key: const ValueKey('report-template-text'),
                    controller: _source,
                    readOnly: _busy,
                    minLines: 3,
                    maxLines: 6,
                    onChanged: (_) => setState(_reset),
                    decoration: const InputDecoration(
                        labelText: 'JSON 或公开参数表（CSV、TSV、XML）',
                        hintText: 'report 分区，字段为 section、parameter、value',
                        helperText: 'UTF-8 · 最大 64 KiB',
                        border: OutlineInputBorder())),
              ],
              Wrap(spacing: 8, runSpacing: 4, children: [
                if (_importing)
                  TextButton.icon(
                      onPressed: _busy ? null : () => _work(_paste),
                      icon: const Icon(Icons.content_paste_outlined),
                      label: const Text('粘贴剪贴板文本')),
                FilledButton.tonalIcon(
                    key: const ValueKey('report-template-preview'),
                    onPressed: _busy ? null : () => _work(_read),
                    icon: const Icon(Icons.preview_outlined),
                    label: Text(_importing ? '预览导入' : '生成交换副本')),
              ]),
              if (_busy) const LinearProgressIndicator(),
              if (_error != null)
                SelectableText(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
              if (ready) _review(_preview!),
            ]),
          ),
        ),
        actions: [
          TextButton(onPressed: _busy ? null : () => Navigator.pop(context), child: const Text('关闭')),
          if (ready)
            OutlinedButton.icon(
                onPressed: _busy ? null : () => _work(_copy, reset: false),
                icon: Icon(_copied ? Icons.check : Icons.copy),
                label: Text(_copied ? '已复制 JSON' : '复制模板 JSON')),
          if (_importing)
            FilledButton(
                key: const ValueKey('report-template-apply'),
                onPressed: !_busy && ready && _confirmed
                    ? () => Navigator.pop(context, _preview!['output'])
                    : null,
                child: const Text('应用预览')),
        ],
      ),
    );
  }
}
