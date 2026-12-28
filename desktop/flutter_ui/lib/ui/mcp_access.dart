import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'mcp_link.dart';

String mcpConfig(String program, {required bool readonly}) =>
    const JsonEncoder.withIndent('  ').convert({
      'mcpServers': {
        'crystal': {
          'command': program,
          'args': [readonly ? '--mcp-readonly' : '--mcp']
        }
      }
    });

Future<void> showMcpAccess(BuildContext context, McpLink link,
    {required bool english}) async {
  final server = File(
      '${File(Platform.resolvedExecutable).parent.path}/CrystalServer/CrystalServer.exe');
  await McpLocalOnly.push(
      Navigator.of(context, rootNavigator: true),
      DialogRoute<void>(
          context: context,
          builder: (_) => McpAccess(
              link: link,
              server: server.absolute.path,
              available: server.existsSync(),
              english: english)));
}

class McpAccess extends StatefulWidget {
  const McpAccess(
      {super.key,
      required this.link,
      required this.server,
      required this.available,
      required this.english});
  final McpLink link;
  final String server;
  final bool available, english;
  @override
  State<McpAccess> createState() => _McpAccessState();
}

class _McpAccessState extends State<McpAccess> {
  bool readonly = false;
  String? notice;
  String t(String zh, String en) => widget.english ? en : zh;

  Future<void> copyConfig() async {
    try {
      await Clipboard.setData(
          ClipboardData(text: mcpConfig(widget.server, readonly: readonly)));
      if (mounted)
        setState(() => notice = t('已复制配置，在 AI 客户端的 MCP 设置中粘贴。',
            'Configuration copied. Paste it into your MCP client.'));
    } catch (_) {
      if (mounted)
        setState(() => notice = t('无法访问剪贴板，可展开配置手动复制。',
            'Expand the configuration to copy it manually.'));
    }
  }

  @override
  Widget build(BuildContext context) {
    final link = widget.link;
    final theme = Theme.of(context), colors = theme.colorScheme;
    return ListenableBuilder(
        listenable: link,
        builder: (context, _) {
          final code = link.pairingCode;
          final generation = link.generation;
          final state = link.connected
              ? t('已授权操作', 'Connected')
              : link.waiting
                  ? t('等待授权', 'Approval needed')
                  : link.enabled
                      ? t('等待客户端', 'Waiting for client')
                      : t('未连接', 'Off');
          return AlertDialog(
            insetPadding: const EdgeInsets.all(12),
            title: Row(children: [
              Icon(Icons.cable_outlined, color: colors.primary),
              const SizedBox(width: 10),
              Expanded(child: Text(t('AI 接入 · MCP', 'AI access · MCP'))),
              IconButton(
                  tooltip: t('关闭', 'Close'),
                  icon: const Icon(Icons.close),
                  onPressed: () => Navigator.of(context).pop())
            ]),
            scrollable: true,
            content: SizedBox(
                width: 610,
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Card(
                          color: link.connected
                              ? colors.secondaryContainer
                              : colors.primaryContainer,
                          child: Padding(
                              padding: const EdgeInsets.all(14),
                              child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Row(children: [
                                      Icon(link.connected
                                          ? Icons.link
                                          : Icons.link_off),
                                      const SizedBox(width: 8),
                                      Expanded(
                                          child: Text(state,
                                              style:
                                                  theme.textTheme.titleMedium)),
                                      if (link.enabled)
                                        Text(t('工作台 $pid', 'Instance $pid')),
                                    ]),
                                    const SizedBox(height: 8),
                                    if (link.connected) ...[
                                      Text(t(
                                          '客户端进程 ${link.clientPid} 可操作当前工作台及专业窗口。关闭此面板后继续，退出工具即断开。',
                                          'Process ${link.clientPid} can operate this workspace and its tool windows. Close this panel to resume. Access ends on exit.')),
                                    ] else if (code != null) ...[
                                      Text(t(
                                          '请与客户端核对配对码和进程，只授权你刚刚发起的连接。两分钟内有效。',
                                          'Verify this code and process in your client. Approve only a request you initiated. Expires in 2 minutes.')),
                                      SelectableText(
                                          '$code   ·   PID ${link.clientPid}',
                                          style: theme.textTheme.headlineSmall),
                                      Text(t(
                                          '本次授权涵盖研究数据、计算、界面、设置与导出。AI 有能力修改项目。向客户端返回科研内容前会再次询问。',
                                          'Full access includes research data, computation, UI, settings and exports. AI can modify projects. You review data before it is returned.')),
                                      const SizedBox(height: 8),
                                      // Drop any pointer-down gesture that started on
                                      // an earlier pairing, even if both codes match.
                                      Wrap(
                                          key: ValueKey<int>(generation),
                                          spacing: 10,
                                          runSpacing: 6,
                                          children: [
                                            FilledButton.icon(
                                                key: const Key('mcp-approve'),
                                                icon: const Icon(Icons
                                                    .verified_user_outlined),
                                                label: Text(t('授权本次完整操作',
                                                    'Allow full access for this session')),
                                                onPressed: () {
                                                  link.approve(code,
                                                      generation: generation);
                                                  if (link.connected)
                                                    Navigator.pop(context);
                                                }),
                                            OutlinedButton(
                                                onPressed: link.revoke,
                                                child: Text(t('拒绝', 'Reject'))),
                                          ])
                                    ] else
                                      Text(link.enabled
                                          ? t('请在 AI 客户端调用 crystal_connect，再在这里核对配对码。',
                                              'Call crystal_connect in the client. Verify the code here.')
                                          : t('默认关闭。可仅查询内置资料，也可授权 AI 操作本机工具。',
                                              'Off by default. Use the public catalog or pair your AI with the desktop.')),
                                    if (link.enabled) ...[
                                      const SizedBox(height: 8),
                                      OutlinedButton.icon(
                                          key: const Key('mcp-disable'),
                                          onPressed: link.disable,
                                          icon: const Icon(
                                              Icons.stop_circle_outlined),
                                          label: Text(t('断开并关闭接入',
                                              'Disconnect and turn off'))),
                                    ],
                                  ]))),
                      const SizedBox(height: 12),
                      Text(t('1  选择接入范围', '1  Choose access'),
                          style: theme.textTheme.titleSmall),
                      Wrap(spacing: 8, children: [
                        ChoiceChip(
                            label: Text(t('完整操作', 'Full access')),
                            selected: !readonly,
                            onSelected: link.enabled
                                ? null
                                : (_) => setState(() {
                                      readonly = false;
                                      notice = null;
                                    })),
                        ChoiceChip(
                            label: Text(t('仅查公开资料', 'Public catalog only')),
                            selected: readonly,
                            onSelected: link.enabled
                                ? null
                                : (_) => setState(() {
                                      readonly = true;
                                      notice = null;
                                    })),
                      ]),
                      Text(readonly
                          ? t('只查工具、参数和列名建议，不连接样品库。',
                              'Only tools, fields and header guidance. No connection to sample data.')
                          : t('可执行工作台命令、点击控件、填写参数和调用科研接口。请使用可信客户端。',
                              'Invoke commands, interact with controls, edit fields and run scientific operations. Pair only trusted clients.')),
                      const SizedBox(height: 12),
                      Text(
                          t('2  在 AI 客户端添加配置',
                              '2  Add the client configuration'),
                          style: theme.textTheme.titleSmall),
                      if (!widget.available)
                        Text(t('当前目录未找到配套服务。请从完整安装版或绿色版打开。',
                            'Server missing. Open the installed or portable package.')),
                      Wrap(children: [
                        TextButton.icon(
                            key: const Key('mcp-copy'),
                            onPressed: widget.available ? copyConfig : null,
                            icon: const Icon(Icons.copy_outlined),
                            label:
                                Text(t('复制 MCP 配置', 'Copy MCP configuration'))),
                      ]),
                      if (notice != null)
                        Text(notice!, style: TextStyle(color: colors.primary)),
                      ExpansionTile(
                          tilePadding: EdgeInsets.zero,
                          title: Text(t('查看配置', 'Show configuration')),
                          children: [
                            SelectableText(
                                mcpConfig(widget.server, readonly: readonly))
                          ]),
                      if (!readonly && !link.enabled) ...[
                        const SizedBox(height: 10),
                        Text(t('3  在本机配对', '3  Pair locally'),
                            style: theme.textTheme.titleSmall),
                        const SizedBox(height: 6),
                        Align(
                            alignment: Alignment.centerLeft,
                            child: FilledButton.icon(
                                key: const Key('mcp-enable'),
                                icon: const Icon(Icons.power_settings_new),
                                label:
                                    Text(t('允许本次连接', 'Enable for this launch')),
                                onPressed: !widget.available || link.opening
                                    ? null
                                    : () async {
                                        try {
                                          await link.enable();
                                        } catch (_) {
                                          if (mounted)
                                            setState(() => notice = t(
                                                '无法打开本机连接，请检查用户设置目录和本机网络。',
                                                'Cannot start the local connection. Check settings storage and loopback access.'));
                                        }
                                      })),
                      ],
                      if (link.history.isNotEmpty)
                        ExpansionTile(
                            tilePadding: EdgeInsets.zero,
                            title: Text(t('本次操作记录', 'Session activity')),
                            children: [
                              Align(
                                  alignment: Alignment.centerLeft,
                                  child:
                                      SelectableText(link.history.join('\n')))
                            ]),
                    ])),
          );
        });
  }
}

Future<bool> reviewMcpData(BuildContext context, McpLink link, String title,
    Object? payload, bool english,
    {required bool outgoing}) async {
  final text = const JsonEncoder.withIndent('  ').convert(payload);
  String t(String zh, String en) => english ? en : zh;
  if (utf8.encode(text).length > 800000) {
    throw const McpIssue('内容过大，请在工作台查看或缩小输出范围。');
  }
  if (!context.mounted || !link.connected) return false;
  final generation = link.generation;
  bool authorized() => link.connected && link.generation == generation;
  final parts = <String>[];
  for (var i = 0; i < text.length;) {
    var end = (i + 4800).clamp(0, text.length);
    if (end < text.length &&
        text.codeUnitAt(end - 1) >= 0xd800 &&
        text.codeUnitAt(end - 1) <= 0xdbff) end--;
    parts.add(text.substring(i, end));
    i = end;
  }
  int page = 0;
  final scroll = ScrollController(keepScrollOffset: false);

  // On a high-DPI display the explanation can occupy the entire preview
  // height. Keep it scrollable with the data and leave the decisions in view.
  Widget reviewPage(BuildContext ctx) {
    final view = SingleChildScrollView(
      key: ValueKey(page),
      controller: scroll,
      padding: const EdgeInsetsDirectional.only(end: 12),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Text('MCP · PID ${link.clientPid} · $title',
            style: Theme.of(ctx).textTheme.titleSmall),
        Text(outgoing
            ? t('以下内容将交给所连接的 AI 客户端，它可能使用外部模型。',
                'Your AI client may use an external model. Review exactly what will be shared.')
            : t('请核对目标、参数和保存范围。已完成的操作不会因断开连接而撤销。',
                'Check the target and parameters. Disconnecting does not undo completed operations.')),
        const Divider(),
        SelectableText(parts[page]),
      ]),
    );
    return Scrollbar(
        controller: scroll,
        thumbVisibility: true,
        child: ScrollConfiguration(
            behavior: ScrollConfiguration.of(ctx).copyWith(scrollbars: false),
            child: view));
  }

  final navigator = Navigator.of(context, rootNavigator: true);
  final route = DialogRoute<bool>(
      context: context,
      barrierDismissible: false,
      builder: (dialog) => StatefulBuilder(
          builder: (ctx, refresh) => AlertDialog(
                insetPadding: const EdgeInsets.all(14),
                title: Text(outgoing
                    ? t('核对返回给 AI 的内容', 'Review data for the AI client')
                    : t('核对 AI 操作', 'Review AI operation')),
                content: SizedBox(
                    width: 680,
                    height: (MediaQuery.sizeOf(ctx).height * .47)
                        .clamp(320.0, 720.0)
                        .toDouble(),
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          Expanded(child: reviewPage(ctx)),
                          if (parts.length > 1)
                            Row(
                                mainAxisAlignment: MainAxisAlignment.center,
                                children: [
                                  IconButton(
                                      tooltip: t('上一页', 'Previous page'),
                                      icon: const Icon(Icons.chevron_left),
                                      onPressed: page == 0
                                          ? null
                                          : () => refresh(() => page--)),
                                  Text('${page + 1} / ${parts.length}'),
                                  IconButton(
                                      tooltip: t('下一页', 'Next page'),
                                      icon: const Icon(Icons.chevron_right),
                                      onPressed: page == parts.length - 1
                                          ? null
                                          : () => refresh(() => page++)),
                                ]),
                        ])),
                actions: [
                  TextButton(
                      onPressed: () {
                        Navigator.pop(dialog, false);
                        link.disable();
                      },
                      child: Text(t('断开', 'Disconnect'))),
                  OutlinedButton(
                      onPressed: () => Navigator.pop(dialog, false),
                      child: Text(t('拒绝', 'Decline'))),
                  FilledButton(
                      onPressed: () => Navigator.pop(dialog, true),
                      child: Text(outgoing
                          ? t('仅发送这次', 'Share once')
                          : t('执行一次', 'Run once'))),
                ],
              )));
  void dismissIfExpired() {
    if (!authorized() && route.isActive && navigator.mounted) {
      navigator.removeRoute(route);
    }
  }

  link.addListener(dismissIfExpired);
  try {
    final accepted = await McpLocalOnly.push(navigator, route);
    return accepted == true && context.mounted && authorized();
  } finally {
    link.removeListener(dismissIfExpired);
    scroll.dispose();
  }
}
