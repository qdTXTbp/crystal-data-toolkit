import 'dart:convert';
import 'mcp_link.dart' show McpLocalOnly;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../api.dart';

const _path = '/api/desktop/assistant';
const _examples = {
  'raman': '线性扣底，寻峰阈值 9%，峰距 12',
  'ir': '标记尖峰，SG 平滑窗口 7，寻峰阈值 7%',
  'uvvis': '移动平均窗口 5，寻峰，输出 PDF 实验报告',
  'xrd': '寻峰阈值 8%，峰距 0.15',
  'structure': '晶胞参数和模拟衍射，波长 1.5406 Å',
  'gem': '宝石观察，输出 Word 实验报告'
};
const _names = {
  'quality': '质量检查',
  'preprocess': '预处理',
  'peaks': '寻峰',
  'fit': '峰型拟合',
  'simulate': '模拟衍射',
  'cell': '晶胞参数',
  'sites': '分数坐标与占位率',
  'gem': '宝石观察',
  'report': '报告',
  'layout': '排版',
  'export': '导出'
};
const _intents = {
  'method': '实验方法',
  'caption': '图注',
  'report': '报告摘要',
  'risk': '复核清单'
};

class ResearchAssistant extends StatefulWidget {
  const ResearchAssistant(
      {super.key,
      required this.api,
      this.project,
      this.asset,
      this.result,
      this.practice = false});
  final Api api;
  final String? project, result;
  final Map? asset;
  final bool practice;
  @override
  State<ResearchAssistant> createState() => _AssistantState();
}

class _AssistantState extends State<ResearchAssistant> {
  late String mode = widget.practice
      ? 'draft'
      : widget.result != null
          ? 'note'
          : 'search';
  String intent = 'method', provider = 'offline';
  bool include = false, busy = false, confirming = false;
  String? error;
  Map? data;
  final question = TextEditingController();
  final model = TextEditingController();
  int? _channel;
  List get _channels =>
      widget.asset?['metadata']?['channels'] as List? ?? const [];
  late final String? example = _examples[widget.asset?['kind']];
  late final flow = TextEditingController(text: example);
  @override
  void dispose() {
    question.dispose();
    model.dispose();
    flow.dispose();
    super.dispose();
  }

  void reset() {
    include = false;
    data = null;
    error = null;
  }

  Future<void> run(Future<Map?> Function() task) async {
    if (busy) return;
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final v = await task();
      if (mounted && v != null) setState(() => data = v);
    } catch (e) {
      if (mounted) setState(() => error = e.toString());
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Map<String, dynamic> params(String action) => {
        'action': action,
        if (action == 'search')
          'query': question.text.trim()
        else ...{
          'project': widget.project,
          if (action == 'draft') ...{
            'asset': widget.asset!['id'],
            if (_channel != null) 'channel': _channel,
            'query': flow.text.trim()
          } else ...{
            'result': widget.result,
            'intent': intent
          }
        }
      };
  Future<void> local() => run(() async {
        reset();
        return await widget.api.postJson(_path, params(mode)) as Map;
      });
  Future<void> review() => run(() async {
        final req = {
          ...params('preview'),
          'provider': provider,
          'include_metrics': include,
          if (provider == 'ollama') 'model': model.text.trim()
        };
        setState(() => include = false);
        final p = await widget.api.postJson(_path, req) as Map;
        if (!mounted) return null;
        setState(() => confirming = true);
        final yes = await McpLocalOnly.push(
            Navigator.of(context, rootNavigator: true),
            DialogRoute<bool>(
                context: context,
                barrierDismissible: false,
                builder: (ctx) => AlertDialog(
                        title: const Text('确认本次发送范围'),
                        content: SizedBox(
                            width: 650,
                            child: SingleChildScrollView(
                                child: Column(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                  Text(provider == 'deepseek'
                                      ? '将联网发送到 DeepSeek。凭据通过认证头传递。'
                                      : '将发送到本机 Ollama。请确认所选模型已安装并关闭云端转发。'),
                                  const SizedBox(height: 10),
                                  SelectableText(p['endpoint']),
                                  Text('模型 · ${p['model']}'),
                                  const Divider(),
                                  Text(req['include_metrics'] == true
                                      ? '本次附加白名单参数和摘要指标。原始数据点、文件名、仪器名称和本地草稿不发送。'
                                      : '本次不附加参数和摘要指标。原始数据点、文件名、仪器名称和本地草稿不发送。'),
                                  const Text('完整请求正文（UTF-8）'),
                                  SelectableText(p['payload']),
                                  const Divider(),
                                  SelectableText('SHA-256 · ${p['digest']}'),
                                  const Text('仅限这一次，5 分钟有效。取消后不会发给模型。')
                                ]))),
                        actions: [
                          TextButton(
                              onPressed: () => Navigator.pop(ctx, false),
                              child: const Text('取消')),
                          FilledButton(
                              onPressed: () => Navigator.pop(ctx, true),
                              child: const Text('确认并发送一次'))
                        ])));
        if (!mounted) return null;
        setState(() => confirming = false);
        if (yes != true) {
          await widget.api
              .postJson(_path, {'action': 'discard', 'ticket': p['ticket']});
          return null;
        }
        return await widget.api.postJson(_path, {
          ...req,
          'action': 'send',
          'ticket': p['ticket'],
          'digest': p['digest'],
          'confirmed': true
        }) as Map;
      });
  Widget field(TextEditingController c, String label) => TextField(
      controller: c,
      enabled: !busy,
      maxLength: 300,
      decoration: InputDecoration(
          labelText: label,
          border: const OutlineInputBorder(),
          counterText: ''),
      onChanged: (_) => setState(reset),
      onSubmitted: (_) => local());
  Widget go(String label, IconData icon) => FilledButton.icon(
      onPressed: busy ? null : local, icon: Icon(icon), label: Text(label));
  Widget chip(String key, String label) => ChoiceChip(
      label: Text(label),
      selected: mode == key,
      onSelected: busy
          ? null
          : (_) => setState(() {
                mode = key;
                reset();
              }));
  List<Widget> search() => [
        field(question, '想做什么？也可以输入参数名称'),
        Wrap(spacing: 8, runSpacing: 6, children: [
          go('查手册', Icons.search),
          for (final q in ['共享峰宽怎么设置？', '如何建超胞？', 'RMSE 是什么？', '导出报告'])
            ActionChip(
                label: Text(q),
                onPressed: busy
                    ? null
                    : () {
                        question.text = q;
                        local();
                      })
        ]),
        if (data != null) ...[
          if (data!['terms'].isEmpty && data!['hits'].isEmpty)
            const Text('未找到相关章节。请试试方法或参数名称。'),
          for (final t in data!['terms'])
            ListTile(
                leading: const Icon(Icons.lightbulb_outline),
                title: Text(t['title']),
                subtitle: SelectableText(t['text'])),
          for (final h in data!['hits'])
            Card(
                child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(h['title'],
                              style: Theme.of(context).textTheme.titleMedium),
                          SelectableText(h['entry']),
                          const Divider(),
                          SelectableText(
                              "${h['topic']['title']} · ${h['topic']['text']}"),
                          if (h['lessons'].isNotEmpty)
                            Text("配套课程 · ${h['lessons'].join('、')}")
                        ]))),
        ],
        if (widget.project == null)
          const Text('要起草工作流或写图注，请在项目中选中原件或分析结果，再打开科研助手。')
      ];
  List<Widget> draft() => [
        if (_channels.isNotEmpty)
          DropdownButton<int>(
            key: const ValueKey('assistant-draft-channel'),
            isExpanded: true,
            value: _channel ?? -1,
            items: [
              const DropdownMenuItem(
                  value: -1, child: Text('按输入的通道编号，未指定时用第 1 通道')),
              for (final (i, label) in _channels.indexed)
                DropdownMenuItem(
                    value: i,
                    child: Text('第 ${i + 1} 通道 · $label',
                        overflow: TextOverflow.ellipsis)),
            ],
            onChanged: busy
                ? null
                : (value) => setState(() {
                      _channel = value == -1 ? null : value;
                      reset();
                    }),
          ),
        const Text('仅识别常用步骤和参数，请核对未识别的要求和默认值。'),
        field(flow, '按顺序输入处理步骤'),
        Wrap(spacing: 10, children: [
          go('生成流程草稿', Icons.account_tree_outlined),
          TextButton(
              onPressed: busy
                  ? null
                  : () => setState(() {
                        flow.text = example!;
                        _channel = null;
                        reset();
                      }),
              child: const Text('恢复示例'))
        ]),
        if (data != null) ...[
          if (data!['source'] case final Map source)
            SelectableText([
              if (source['channel'] is int)
                '第 ${source["channel"] + 1} 通道 · ${source["label"]}',
              '原件 SHA-256 · ${source["sha256"]}',
            ].join('\n')),
          if ((data!['spec']['nodes'] as List)
              .any((n) => n['op'] == 'fit' && n['from'] == 'peaks'))
            const Text('寻峰后将暂停，请从峰表复核并选择拟合初值。'),
          for (final n in [
            ...data!['spec']['nodes'],
            ...?data!['spec']['output']
          ])
            ListTile(
                leading: const Icon(Icons.arrow_downward),
                title: Text(_names[n['op']]!),
                subtitle: SelectableText(
                    '上游 · ${_names[n['from']] ?? '原件'}    ${n['options'].isEmpty ? '默认参数' : jsonEncode(n['options'])}')),
          const Text('只带入编辑器，保存和运行由你决定。'),
          Align(
              alignment: Alignment.centerLeft,
              child: FilledButton.tonalIcon(
                  onPressed:
                      busy ? null : () => Navigator.pop(context, data!['spec']),
                  icon: const Icon(Icons.edit_outlined),
                  label: const Text('在工作流中编辑')))
        ]
      ];
  Widget select(
          String value, Map<String, String> labels, ValueChanged<String> set) =>
      DropdownButton<String>(
          value: value,
          items: [
            for (final e in labels.entries)
              DropdownMenuItem(value: e.key, child: Text(e.value))
          ],
          onChanged: busy
              ? null
              : (v) {
                  if (v != null) setState(() => set(v));
                });
  List<Widget> note() => [
        Wrap(spacing: 16, runSpacing: 8, children: [
          select(intent, _intents, (v) {
            intent = v;
            reset();
          }),
          go('生成离线草稿', Icons.description_outlined)
        ]),
        if (data != null) ...[
          Text(data!['title'], style: Theme.of(context).textTheme.titleMedium),
          SelectableText(data!['text']),
          for (final w in data!['warnings']) Text('⚠  $w'),
          if (data!['checks'] != null) ...[
            Text("模型建议复核 · ${data!['review']['model']}"),
            for (final v in data!['checks']) Text('•  $v')
          ],
          Text(data!['notice']),
          ExpansionTile(
              title: Text("查看参数与来源 · v${data!['trace']['version']}"),
              children: [
                SelectableText(const JsonEncoder.withIndent('  ').convert({
                  'trace': data!['trace'],
                  'created': data!['created'],
                  if (data!['review'] != null) 'review': data!['review']
                }))
              ]),
          Align(
              alignment: Alignment.centerLeft,
              child: OutlinedButton.icon(
                  onPressed: busy
                      ? null
                      : () async {
                          final d = data!;
                          await Clipboard.setData(ClipboardData(
                              text: [
                            d['title'],
                            d['text'],
                            ...d['warnings'],
                            ...?d['checks'],
                            d['notice'],
                            d['created'],
                            jsonEncode(d['trace']),
                            if (d['review'] != null) jsonEncode(d['review'])
                          ].join('\n')));
                          if (mounted)
                            ScaffoldMessenger.of(context).showSnackBar(
                                const SnackBar(
                                    content: Text('已复制草稿、警告和本地来源记录')));
                        },
                  icon: const Icon(Icons.copy),
                  label: const Text('复制草稿与来源'))),
          const Divider(),
          const Text('可选模型只为复核清单排序。模型不能重算数据或执行工作流。'),
          Wrap(spacing: 12, runSpacing: 8, children: [
            select(provider, {
              'offline': '离线 · 关闭模型',
              'ollama': '本机 Ollama',
              'deepseek': 'DeepSeek Flash（联网）'
            }, (v) {
              provider = v;
              include = false;
            }),
            if (provider == 'ollama')
              SizedBox(
                  width: 220,
                  child: TextField(
                      enabled: !busy,
                      controller: model,
                      decoration: const InputDecoration(labelText: '本机模型名')))
          ]),
          if (provider != 'offline') ...[
            const Text('默认只提供任务、原件类型、分析方法、缺失条件名称和警告数量。'),
            CheckboxListTile(
                contentPadding: EdgeInsets.zero,
                value: include,
                onChanged: busy ? null : (v) => setState(() => include = v!),
                title: const Text('本次附加白名单参数和摘要指标')),
            Align(
                alignment: Alignment.centerLeft,
                child: OutlinedButton(
                    onPressed: busy ? null : review,
                    child: const Text('预览发送内容')))
          ]
        ]
      ];
  @override
  Widget build(BuildContext context) => AlertDialog(
          title: const Text('科研助手 · 实验性'),
          content: SizedBox(
              width: 760,
              height: 570,
              child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Wrap(spacing: 8, children: [
                      chip('search', '查功能与参数'),
                      if (example != null) chip('draft', '起草工作流'),
                      if (widget.result != null) chip('note', '结果与图注')
                    ]),
                    if (widget.asset != null)
                      Text("当前原件 · ${widget.asset!['name']}",
                          maxLines: 1, overflow: TextOverflow.ellipsis),
                    if (busy && !confirming) const LinearProgressIndicator(),
                    if (error != null)
                      Text(error!,
                          style: TextStyle(
                              color: Theme.of(context).colorScheme.error)),
                    Expanded(
                        child: SingleChildScrollView(
                            key: ValueKey(mode),
                            child: Column(
                                crossAxisAlignment: CrossAxisAlignment.stretch,
                                children: [
                                  for (final w in (mode == 'search'
                                      ? search()
                                      : mode == 'draft'
                                          ? draft()
                                          : note()))
                                    Padding(
                                        padding: const EdgeInsets.only(top: 12),
                                        child: w)
                                ])))
                  ])),
          actions: [
            TextButton(
                onPressed: () => Navigator.pop(context),
                child: const Text('关闭'))
          ]);
}
