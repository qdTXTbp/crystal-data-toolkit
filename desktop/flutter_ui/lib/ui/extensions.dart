import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../api.dart';

const extensionPath = '/api/desktop/extensions';
const _axes = {
  'raman': '拉曼',
  'ir': '红外',
  'uvvis': 'UV–Vis–NIR',
  'xrd': '粉末 XRD',
  'table': '数据表'
};
const _icons = {
  'algorithm': Icons.functions,
  'parser': Icons.table_view_outlined,
  'chart': Icons.stacked_line_chart,
  'reference': Icons.menu_book_outlined,
  'export': Icons.file_download_outlined
};

class ExtensionsDialog extends StatefulWidget {
  const ExtensionsDialog(
      {super.key,
      required this.api,
      required this.project,
      required this.assets,
      this.active});
  final Api api;
  final String project;
  final List assets;
  final String? active;
  @override
  State<ExtensionsDialog> createState() => _ExtensionsState();
}

class _ExtensionsState extends State<ExtensionsDialog> {
  late final choices = widget.assets
      .where((a) => _axes.containsKey(a['kind']))
      .cast<Map>()
      .toList();
  late Map? asset = choices.where((a) => a['id'] == widget.active).firstOrNull;
  int channel = 0;
  bool busy = false, confirming = false;
  String? error, notice;
  List installed = [], examples = [], native = [];
  @override
  void initState() {
    super.initState();
    work(refresh);
  }

  Future<Map> call(String action,
          [Map<String, dynamic> args = const {}]) async =>
      await widget.api.postJson(extensionPath, {'action': action, ...args})
          as Map;
  Future<void> refresh() async {
    final res = await call('catalog');
    installed = res['installed'];
    examples = res['examples'];
    native = res['native'];
  }

  Future<void> work(Future<void> Function() fn) async {
    if (busy) return;
    setState(() {
      busy = true;
      notice = null;
      error = null;
    });
    try {
      await fn();
    } catch (e) {
      if (mounted) setState(() => error = e.toString());
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  String permission(Map item) =>
      item['kind'] == 'parser' ? '读取所选仪器表的完整文本' : '读取所选通道的全部横轴和强度值';
  String? reason(Map item) {
    final a = asset;
    if (a == null) return '请先选择原件';
    if (item['kind'] == 'parser')
      return a['kind'] == 'table' ? null : '需要先以数据表导入仪器文本';
    if (a['kind'] == 'table') return '需要曲线原件';
    final axis = item['config']['axis'];
    return axis == null || a['kind'] == axis ? null : '需要 ${_axes[axis]} 原件';
  }

  Widget details(Map v) => SelectableText(
      "${v['id']} · v${v['version']} · ${v['title']}\n${permission(v)}\n${const JsonEncoder.withIndent('  ').convert(v['config'])}\nSHA-256 · ${v['digest']}");
  Future<bool> confirm(Map item, String title, String ok,
      {String? info, String? source}) async {
    if (!mounted) return false;
    setState(() => confirming = true);
    final accepted = await showDialog<bool>(
            context: context,
            builder: (ctx) => AlertDialog(
                    title: Text(title),
                    content: SizedBox(
                        width: 540,
                        child: SingleChildScrollView(
                            child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                              Text(item['name'],
                                  style:
                                      Theme.of(context).textTheme.titleMedium),
                              const SizedBox(height: 8),
                              details(item),
                              const Divider(),
                              if (info != null) Text(info),
                              if (source != null)
                                ExpansionTile(
                                    title: const Text('查看完整清单'),
                                    children: [SelectableText(source)]),
                              const Text(
                                  '请核对来源与版本。摘要只能检测变更，无法证明作者身份。扩展不能直接改写原件或安装其他组件。')
                            ]))),
                    actions: [
                      TextButton(
                          onPressed: () => Navigator.pop(ctx, false),
                          child: const Text('取消')),
                      FilledButton(
                          onPressed: () => Navigator.pop(ctx, true),
                          child: Text(ok))
                    ])) ??
        false;
    if (!mounted) return false;
    setState(() => confirming = false);
    return accepted;
  }

  Future<void> install(String source) async {
    final item = await call('inspect', {'source': source});
    final previous = installed.where((e) => e['id'] == item['id']).firstOrNull;
    if (!await confirm(item, '核对扩展清单', '安装并保持关闭',
        source: source,
        info: previous == null
            ? '安装后需单独启用。'
            : '将替换 v${previous['version']}，旧版结果可继续查看。复算旧结果需匹配原清单。')) return;
    await call('install', {
      'source': source,
      'digest': item['digest'],
      if (previous != null) 'previous': previous['digest']
    });
    await refresh();
    notice = '已安装 · 扩展处于关闭状态';
  }

  Future<void> pick() async {
    final files = await widget.api.getJson('/api/pick?kind=extension');
    final paths = files['paths'] as List;
    if (paths.isEmpty || !mounted) return;
    if (paths.length != 1) throw const FormatException('请选择一份 JSON 清单。');
    final file = File(paths.single);
    final bytes = await file
        .openRead(0, 262145)
        .fold<List<int>>([], (all, part) => all..addAll(part));
    if (bytes.length > 262144) throw const FormatException('清单不能超过 256 KiB。');
    await install(utf8.decode(bytes));
  }

  Map<String, dynamic> identify(Map v) =>
      {'id': v['id'], 'digest': v['digest']};
  Future<void> toggle(Map item, bool active) async {
    if (active && !await confirm(item, '确认读取权限', '确认启用')) return;
    await call('set',
        {...identify(item), 'enabled': active, if (active) 'confirmed': true});
    await refresh();
    notice = active ? '已启用，运行前请核对原件和通道。' : '已停用，历史结果仍保留。';
  }

  Future<void> run(Map item) async {
    final a = asset!;
    final result = await call('run', {
      ...identify(item),
      'project': widget.project,
      'asset': a['id'],
      'channel': channel
    });
    if (mounted) Navigator.pop(context, result['result'] as String);
  }

  Widget item(Map v) {
    final active = v['enabled'] == true;
    final why = reason(v);
    return Card(
        child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
          ExpansionTile(
              leading: Icon(_icons[v['kind']],
                  color: Theme.of(context).colorScheme.primary),
              title: Text(v['name']),
              subtitle: Text(
                  "${v['title']} · v${v['version']} · ${active ? '已启用' : '已关闭'}"),
              trailing: Switch(value: active, onChanged: busy ? null : (value) => work(() => toggle(v, value))),
              children: [
                Padding(padding: const EdgeInsets.all(14), child: details(v))
              ]),
          if (active)
            Padding(
                padding: const EdgeInsets.fromLTRB(16, 0, 16, 10),
                child: Wrap(
                    spacing: 12,
                    runSpacing: 6,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      Text(why ?? permission(v)),
                      FilledButton.tonalIcon(
                          onPressed: busy || why != null
                              ? null
                              : () => work(() => run(v)),
                          icon: const Icon(Icons.play_arrow),
                          label: const Text('运行并归档'))
                    ]))
        ]));
  }

  @override
  Widget build(BuildContext context) {
    final channels = (asset?['metadata']?['channels'] as List?) ?? [];
    return AlertDialog(
        title: const Text('扩展管理 · 实验性'),
        content: SizedBox(
            width: 780,
            height: 590,
            child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Wrap(spacing: 8, children: [
                    FilledButton.icon(
                        icon: const Icon(Icons.add),
                        label: const Text('导入扩展清单'),
                        onPressed: busy ? null : () => work(pick)),
                    OutlinedButton.icon(
                        icon: const Icon(Icons.refresh),
                        label: const Text('刷新'),
                        onPressed: busy ? null : () => work(refresh))
                  ]),
                  if (busy && !confirming) const LinearProgressIndicator(),
                  if (error != null)
                    Text(error!,
                        style: TextStyle(
                            color: Theme.of(context).colorScheme.error)),
                  if (notice != null) Text(notice!),
                  Expanded(
                      child: SingleChildScrollView(
                          child: Column(
                              crossAxisAlignment: CrossAxisAlignment.stretch,
                              children: [
                        const SizedBox(height: 12),
                        const Text('选择本次输入。第三方扩展默认关闭，运行在独立进程中。'),
                        if (choices.isEmpty)
                          const Text('请先导入曲线或仪器表，仍可在下方管理扩展。')
                        else
                          DropdownButton<Map>(
                              isExpanded: true,
                              hint: const Text('请选择原件'),
                              value: asset,
                              items: [
                                for (final a in choices)
                                  DropdownMenuItem(
                                      value: a,
                                      child: Text(
                                          "${_axes[a['kind']]} · ${a['name']}",
                                          overflow: TextOverflow.ellipsis))
                              ],
                              onChanged: busy
                                  ? null
                                  : (v) => setState(() {
                                        asset = v;
                                        channel = 0;
                                      })),
                        if (channels.isNotEmpty)
                          DropdownButton<int>(
                              isExpanded: true,
                              value: channel,
                              items: [
                                for (int i = 0; i < channels.length; i++)
                                  DropdownMenuItem(
                                      value: i,
                                      child: Text(
                                          '通道 ${i + 1} · ${channels[i]}',
                                          overflow: TextOverflow.ellipsis))
                              ],
                              onChanged: busy
                                  ? null
                                  : (v) => setState(() => channel = v!)),
                        const Divider(),
                        Text('本机扩展 · ${installed.length}',
                            style: Theme.of(context).textTheme.titleMedium),
                        if (installed.isEmpty && !busy)
                          const Text('可从下方教学示例开始。先安装，再打开右侧开关。'),
                        for (final v in installed) item(v),
                        ExpansionTile(
                            initiallyExpanded: installed.isEmpty,
                            title: const Text('教学示例与开发模板'),
                            children: [
                              for (final v in examples)
                                ListTile(
                                    leading: Icon(_icons[v['kind']]),
                                    title: Text(v['name']),
                                    subtitle: Text(v['title']),
                                    trailing: Row(
                                        mainAxisSize: MainAxisSize.min,
                                        children: [
                                          IconButton(
                                              tooltip: '复制 JSON 清单',
                                              onPressed: busy
                                                  ? null
                                                  : () async {
                                                      await Clipboard.setData(
                                                          ClipboardData(
                                                              text:
                                                                  v['source']));
                                                      if (mounted)
                                                        setState(() => notice =
                                                            '已复制清单，可修改 ID 和规则后另存为 UTF-8 JSON。');
                                                    },
                                              icon: const Icon(Icons.copy)),
                                          TextButton(
                                              onPressed: busy ||
                                                      installed.any((e) =>
                                                          e['id'] == v['id'])
                                                  ? null
                                                  : () => work(() =>
                                                      install(v['source'])),
                                              child: const Text('安装'))
                                        ]))
                            ]),
                        ExpansionTile(title: const Text('内置曲线解析器'), children: [
                          for (final v in native)
                            ListTile(
                                title: Text(v['title']),
                                subtitle: Text(v['formats'].join(' · ')))
                        ]),
                      ])))
                ])),
        actions: [
          TextButton(
              onPressed: busy ? null : () => Navigator.pop(context),
              child: const Text('关闭'))
        ]);
  }
}
