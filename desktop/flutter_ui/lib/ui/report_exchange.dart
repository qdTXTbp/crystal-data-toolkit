import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../api.dart';
import 'report_dialog.dart';
import 'report_frame.dart';

const reportTemplatePath = '/api/desktop/workflows/report-template';
const _nodeNames = {
  ...reportOps,
  'statistics': '多样品统计',
  'layout': '排版',
  'report': '报告',
  'export': '导出',
};

class ReportExchangeDialog extends StatefulWidget {
  const ReportExchangeDialog(
      {super.key, required this.api, required this.spec, this.english = false});
  final bool english;

  final Api api;
  final Map spec;

  @override
  State<ReportExchangeDialog> createState() => _ReportExchangeState();
}

class _ReportExchangeState extends State<ReportExchangeDialog> {
  bool get en => widget.english;
  String t(String cn, String english) => en ? english : cn;
  String node(String op) {
    if (!en) return _nodeNames[op] ?? reportOperation(op, false);
    return const {
          'statistics': 'Multi-sample statistics',
          'layout': 'Layout',
          'report': 'Report',
          'export': 'Export'
        }[op] ??
        reportOperation(op, true);
  }

  final _response = GlobalKey();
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

  Future<void> _work(Future<void> Function() action,
      {bool reset = true}) async {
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
      if (mounted)
        setState(
            () => _error = e is FormatException ? e.message : e.toString());
    } finally {
      if (mounted) {
        setState(() => _busy = false);
        if (_error != null || (reset && _preview != null)) {
          WidgetsBinding.instance.addPostFrameCallback((_) {
            final target = _response.currentContext;
            if (mounted && target != null)
              Scrollable.ensureVisible(target, alignment: .05);
          });
        }
      }
    }
  }

  void _check(String input) {
    if (input.trim().isEmpty)
      throw FormatException(t('请先粘贴报告模板。', 'Paste a report template first.'));
    if (utf8.encode(input).length > 65536) {
      throw FormatException(t('报告模板不能超过 64 KiB（UTF-8）。',
          'Report templates must fit within 64 KiB in UTF-8.'));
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
    FocusScope.of(context).unfocus();
    if (_importing) _check(input);
    final result = await widget.api.postJson(reportTemplatePath, {
      'action': _importing ? 'preview' : 'export',
      'spec': widget.spec,
      if (_importing) 'text': input,
    });
    if (!mounted || _importing && _source.text != input) return;
    if (result is! Map ||
        result['kind'] != widget.spec['kind'] ||
        result['channel'] != widget.spec['channel'] ||
        result['text'] is! String ||
        result['sha256'] is! String ||
        result['output'] is! List ||
        !const {3, 4}.contains(result['output'].length)) {
      throw FormatException(t('报告模板与当前工作流不匹配，请检查技术、通道和节点。',
          'Check the technique, channel and nodes. The report template does not match this workflow.'));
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
      Text([node(source), for (final item in output) node(item['op'])]
          .join(' → ')),
      Text(t('交换格式 · $_format → JSON · crystal.report/1',
          'Format · $_format → JSON · crystal.report/1')),
      if (output.first['op'] == 'statistics')
        Text(t(
            '按${statisticsLabels[output.first["options"]["group_by"]]}分组，请从多样品工作流执行。',
            'Group by ${reportGroup(output.first["options"]["group_by"], en)}. Run in multi-sample mode.')),
      if (result['removed_footnote'] == true)
        Text(
            t('已从交换副本中移除脚注，原模板未改动。',
                'The exchange copy omits the footnote. The original template is unchanged.'),
            style: TextStyle(color: theme.colorScheme.primary)),
      SelectableText('SHA-256  ${result["sha256"]}',
          style: theme.textTheme.bodySmall),
      ExpansionTile(
        tilePadding: EdgeInsets.zero,
        title: Text(t('查看全部公开字段 · JSON', 'View all public fields · JSON')),
        children: [
          Align(
              alignment: Alignment.centerLeft,
              child: SelectableText(result['text']))
        ],
      ),
      if (_importing)
        CheckboxListTile(
            key: const ValueKey('report-template-confirm'),
            contentPadding: EdgeInsets.zero,
            controlAffinity: ListTileControlAffinity.leading,
            value: _confirmed,
            onChanged:
                _busy ? null : (v) => setState(() => _confirmed = v == true),
            title: Text(_hasOutput
                ? t('已核对输出节点，同意替换当前输出设置及脚注。',
                    'I reviewed the output nodes. Replace the output settings and footnote.')
                : t('已核对来源节点及输出设置，同意加入当前工作流。',
                    'I reviewed the source and settings. Add these output nodes to the workflow.')),
            subtitle: Text(t('只更新编辑中的输出分支。分析节点、参数和画布不变，不自动保存或执行。',
                'Only the draft output branch changes. Analysis nodes, parameters and layout stay intact. Save and run separately.'))),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final ready = _preview != null;
    return WorkflowReportFrame(
      title: t('交换报告模板', 'Exchange report template'),
      english: en,
      busy: _busy,
      maxWidth: 720,
      progress: _busy ? const LinearProgressIndicator() : null,
      body: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Wrap(
            spacing: 8,
            runSpacing: 4,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              for (final mode in [true, false])
                ChoiceChip(
                    label: Text(mode ? t('导入', 'Import') : t('导出', 'Export')),
                    selected: mode == _importing,
                    onSelected: _busy || !mode && !_hasOutput
                        ? null
                        : (_) {
                            if (mode == _importing) return;
                            setState(() {
                              _importing = mode;
                              _reset();
                            });
                          }),
              Text(t(
                  '${widget.spec["kind"]} · 通道 ${widget.spec["channel"] + 1}',
                  '${widget.spec["kind"]} · Channel ${widget.spec["channel"] + 1}')),
            ]),
        if (!_hasOutput)
          Text(t('请先在工作流中连接排版与报告，再导出模板。',
              'Connect layout and report nodes before exporting a template.')),
        const SizedBox(height: 8),
        Text(t('crystal.report/1 仅交换报告输出设置，自动去除脚注。不含样品、结果、分析参数或厂商授权。',
            'crystal.report/1 exchanges output settings only. It omits footnotes, samples, results, analysis parameters and vendor licenses.')),
        if (_importing) ...[
          ExpansionTile(
              tilePadding: EdgeInsets.zero,
              title: Text(t('公开参数表填写规则', 'Parameter table guidelines')),
              children: [
                SelectableText(t(
                    '用 section、parameter、value 三列，每项一行，分区填 report。'
                        '必填 schema、technique、channel、operation、kind、formats、width、dpi、mono。'
                        '参数表通道从 1 开始，JSON 通道从 0 开始。formats 用 | 分隔，mono 填 true 或 false。'
                        '按需指定分组 group_by、宝石指标 field 或峰位窗口 lo 和 hi。',
                    'Use a row per setting with columns section, parameter and value. Set section to report. Required fields are schema, technique, channel, operation, kind, formats, width, dpi and mono. Channels start at 1 in tables and 0 in JSON. Separate formats with | and set mono to true or false. Optional fields are group_by, gem field and window limits lo and hi.'))
              ]),
          const SizedBox(height: 12),
          TextField(
              key: const ValueKey('report-template-text'),
              controller: _source,
              readOnly: _busy,
              minLines: 3,
              maxLines: 6,
              onChanged: (_) => setState(_reset),
              decoration: InputDecoration(
                  labelText: t('JSON 或公开参数表（CSV、TSV、XML）',
                      'JSON or table (CSV, TSV, XML)'),
                  hintText: t('report 分区，字段为 section、parameter、value',
                      'Use section, parameter and value columns'),
                  helperText: t('UTF-8 · 最大 64 KiB', 'UTF-8 · 64 KiB maximum'),
                  border: const OutlineInputBorder())),
        ],
        Wrap(spacing: 8, runSpacing: 4, children: [
          if (_importing)
            TextButton.icon(
                onPressed: _busy ? null : () => _work(_paste),
                icon: const Icon(Icons.content_paste_outlined),
                label: Text(t('粘贴剪贴板文本', 'Paste from clipboard'))),
          FilledButton.tonalIcon(
              key: const ValueKey('report-template-preview'),
              onPressed: _busy ? null : () => _work(_read),
              icon: const Icon(Icons.preview_outlined),
              label: Text(_importing
                  ? t('预览导入', 'Preview import')
                  : t('生成交换副本', 'Create exchange copy'))),
        ]),
        SizedBox(key: _response),
        if (_error != null)
          SelectableText(_error!,
              style: TextStyle(color: Theme.of(context).colorScheme.error)),
        if (ready) _review(_preview!),
      ]),
      actions: [
        if (ready)
          OutlinedButton.icon(
              onPressed: _busy ? null : () => _work(_copy, reset: false),
              icon: Icon(_copied ? Icons.check : Icons.copy),
              label: Text(_copied
                  ? t('已复制 JSON', 'JSON copied')
                  : t('复制模板 JSON', 'Copy template JSON'))),
        if (_importing)
          FilledButton(
              key: const ValueKey('report-template-apply'),
              onPressed: !_busy && ready && _confirmed
                  ? () => Navigator.pop(context, _preview!['output'])
                  : null,
              child: Text(t('应用预览', 'Apply preview'))),
      ],
    );
  }
}
