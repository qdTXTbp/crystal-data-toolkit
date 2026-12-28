import 'dart:async';

import 'package:flutter/material.dart';

import '../api.dart';
import 'command_icons.dart';

const componentRoute = '/api/desktop/components';

Future<void> showProfessionalComponents(BuildContext context, Api api,
    {bool english = false}) async {
  await showDialog<void>(
      context: context,
      barrierDismissible: false,
      builder: (_) => ProfessionalComponents(api: api, english: english));
}

class ProfessionalComponents extends StatefulWidget {
  const ProfessionalComponents(
      {super.key, required this.api, required this.english});
  final Api api;
  final bool english;
  @override
  State<ProfessionalComponents> createState() => _ProfessionalComponentsState();
}

class _ProfessionalComponentsState extends State<ProfessionalComponents> {
  Map? status, job;
  bool busy = false;
  String? error;
  Timer? timer;
  int generation = 0;
  String t(String cn, String en) => widget.english ? en : cn;
  bool get active =>
      const {'running', 'queued', 'cancelling'}.contains(job?['status']);
  Future<Map> request(String action,
          [Map<String, dynamic> options = const {}]) async =>
      await widget.api.postJson(componentRoute, {'action': action, ...options})
          as Map;

  @override
  void initState() {
    super.initState();
    _refresh();
  }

  @override
  void dispose() {
    timer?.cancel();
    super.dispose();
  }

  Future<void> _refresh({bool keep = false}) async {
    timer?.cancel();
    final run = ++generation;
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final r = await request('status');
      if (!mounted || run != generation) return;
      setState(() {
        status = r;
        job = r['job'] ?? (keep ? job : null);
        busy = false;
      });
      if (active) _poll();
    } catch (e) {
      if (mounted && run == generation)
        setState(() {
          error = e.toString();
          busy = false;
        });
    }
  }

  void _poll() {
    timer?.cancel();
    final run = generation;
    timer = Timer(const Duration(milliseconds: 650), () async {
      if (!mounted || run != generation || !active) return;
      final key = job?['id'];
      try {
        final r = await request('progress', {'job': key});
        if (!mounted || run != generation || key != job?['id']) return;
        if (r['id'] != key) {
          throw FormatException(
              t('任务已变化，请重新检测。', 'Task changed. Detect again.'));
        }
        setState(() {
          job = r;
          error = null;
        });
        if (active) {
          _poll();
        } else {
          await _refresh(keep: true);
        }
      } catch (e) {
        if (mounted && run == generation) {
          setState(() => error = e.toString());
        }
      }
    });
  }

  Future<void> _run(String action, {Map? selected}) async {
    if (busy || active && action != 'cancel') return;
    final s = status!;
    if (!const {'check', 'cancel'}.contains(action)) {
      final title = switch (action) {
        'link' => t('关联并检查本机组件', 'Link and test local component'),
        'rollback' => t('切换至上一版本', 'Switch to previous version'),
        'unlink' => t('解除关联', 'Unlink component'),
        'remove' => t('卸载已停用的工作台副本', 'Remove inactive managed copy'),
        _ => t('一键安装并配置', 'Install and configure'),
      };
      final Map? target = selected ??
          switch (action) {
            'rollback' => s['previous'] as Map?,
            'unlink' => s['active'] as Map?,
            _ => null,
          };
      final confirm = await showDialog<bool>(
          context: context,
          builder: (ctx) => AlertDialog(
                  scrollable: true,
                  insetPadding:
                      const EdgeInsets.symmetric(horizontal: 18, vertical: 14),
                  title: Text(title),
                  content: SizedBox(
                      width: 530,
                      child: Column(
                          mainAxisSize: MainAxisSize.min,
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                                'GSAS-II · ${target?['version'] ?? s['version']}',
                                style: Theme.of(ctx).textTheme.titleMedium),
                            if (target != null) Text(_origin(target)),
                            const SizedBox(height: 12),
                            if (action == 'install') ...[
                              Text(t(
                                  '下载量不超过 ${_size(s)}。核对来源后安装到本机独立目录并自检，不上传样品。',
                                  'Download up to ${_size(s)}, verify, configure and test locally. Samples stay on this computer.')),
                              const SizedBox(height: 8),
                              if (s['install_root'] case final String root)
                                SelectableText(root),
                              if (s['required_bytes'] case final num n)
                                Text(t('预留空间 ${(n / 1048576).ceil()} MiB',
                                    'Space required ${(n / 1048576).ceil()} MiB')),
                              SelectableText(s['notice'] ?? ''),
                              _licenses(s),
                            ] else if (action == 'remove') ...[
                              Text(t('卸载此副本会移除其计算程序，无法直接回退到该副本。样品库和历史结果保留。',
                                  'This removes the managed runtime. Sample files and archived results are retained.')),
                              SelectableText(selected!['path']),
                            ] else if (action == 'unlink')
                              Text(t('仅移除工作台关联。已安装的文件及归档结果会保留。',
                                  'Disconnect the runtime. Installed files and archived results are retained.'))
                            else ...[
                              Text(t('请确认此本机程序来自可信来源。通过自检后才能计算。',
                                  'Confirm that the local program is trusted. A self-test is required.')),
                              SelectableText(
                                  (selected ?? s['previous'])?['path'] ?? ''),
                            ]
                          ])),
                  actions: [
                    TextButton(
                        onPressed: () => Navigator.pop(ctx, false),
                        child: Text(t('取消', 'Cancel'))),
                    FilledButton(
                        onPressed: () => Navigator.pop(ctx, true),
                        child: Text(switch (action) {
                          'install' => t('同意许可并安装', 'Accept and install'),
                          'link' => t('关联并自检', 'Link and test'),
                          'remove' => t('卸载', 'Remove'),
                          'rollback' => t('切换', 'Switch'),
                          _ => t('解除关联', 'Unlink'),
                        })),
                  ]));
      if (!mounted || confirm != true) return;
    }
    timer?.cancel();
    final run = ++generation;
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final r = await request(action, {
        if (selected != null) 'candidate': selected['id'],
        if (action == 'cancel') 'job': job!['id'],
        if (!const {'check', 'cancel'}.contains(action)) 'confirmed': true,
      });
      if (!mounted || run != generation) return;
      setState(() {
        job = r;
        busy = false;
      });
      if (active) {
        _poll();
      } else {
        await _refresh(keep: true);
      }
    } catch (e) {
      if (mounted && run == generation) {
        setState(() {
          busy = false;
          error = e.toString();
        });
        if (active) _poll();
      }
    }
  }

  String _origin(Map candidate) => candidate['managed'] == true
      ? t('工作台托管副本', 'Managed copy')
      : t('外部安装 · 仅关联', 'External installation · link only');

  String _size(Map s) =>
      '${((s['download_bytes'] as num) / 1048576).ceil()} MiB';
  Widget _licenses(Map s) => ExpansionTile(
        title: Text(t('来源与许可', 'Sources and licenses')),
        tilePadding: EdgeInsets.zero,
        children: [
          for (final item in (s['sources'] as List? ?? const []))
            ListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                title: Text(item['name']),
                subtitle: SelectableText({
                  item['license_name'],
                  item['url'],
                  item['license_url'] ?? item['license'],
                }.whereType<String>().join('\n'))),
        ],
      );

  @override
  Widget build(BuildContext context) {
    final s = status;
    final ready = s?['ready'] == true;
    final locked = active || busy;
    final scheme = Theme.of(context).colorScheme;
    return Dialog(
        insetPadding: const EdgeInsets.symmetric(horizontal: 20, vertical: 18),
        child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 700, maxHeight: 705),
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              ListTile(
                  leading:
                      Icon(commandIcon('components'), color: scheme.primary),
                  title: Text(t('专业组件', 'Research components')),
                  trailing: Wrap(children: [
                    IconButton(
                        onPressed: busy ? null : () => _refresh(),
                        tooltip: t('重新检测', 'Detect again'),
                        icon: const Icon(Icons.refresh)),
                    IconButton(
                        onPressed: () => Navigator.pop(context),
                        tooltip: MaterialLocalizations.of(context)
                            .closeButtonTooltip,
                        icon: const Icon(Icons.close))
                  ])),
              if (busy)
                const LinearProgressIndicator()
              else
                const Divider(height: 1),
              Flexible(
                  child: ListView(
                      shrinkWrap: true,
                      padding: const EdgeInsets.all(18),
                      children: [
                    if (error != null)
                      SelectableText(error!,
                          style: TextStyle(color: scheme.error)),
                    if (s != null) ...[
                      ListTile(
                        contentPadding: EdgeInsets.zero,
                        leading: Icon(
                            ready
                                ? Icons.verified_outlined
                                : Icons.extension_outlined,
                            color: scheme.primary,
                            size: 34),
                        title: Text(
                            'GSAS-II · ${s['active']?['version'] ?? s['version']}'),
                        subtitle: Text(t('粉末 XRD 多相精修 · ${s['publisher']}',
                            'Powder XRD refinement · ${s['publisher']}')),
                      ),
                      Text(ready
                          ? t('已就绪 · 计算在本机完成', 'Ready · local processing')
                          : s['linked'] == true
                              ? t('自检未通过，请检查或切换版本。',
                                  'Self-test failed. Check or switch runtime.')
                              : t('可选组件。已有结果仍可查看。',
                                  'Optional. Archived results remain available.')),
                      if (s['active'] != null) ...[
                        Text(_origin(s['active'])),
                        SelectableText(s['active']['path'],
                            style: Theme.of(context).textTheme.bodySmall),
                      ],
                      const SizedBox(height: 12),
                      if (job != null) ...[
                        if (active)
                          LinearProgressIndicator(
                              value: ((job!['percent'] as num) / 100)
                                  .clamp(0.0, 1.0)),
                        const SizedBox(height: 6),
                        SelectableText(job!['message'] ?? '',
                            style: TextStyle(
                                color: job!['status'] == 'failed'
                                    ? scheme.error
                                    : scheme.primary)),
                        if (active)
                          Text(t('可关闭此窗口，任务在后台继续。',
                              'You can close this window and return later.')),
                      ],
                      Wrap(spacing: 8, runSpacing: 8, children: [
                        if (active)
                          OutlinedButton.icon(
                              onPressed: busy || job!['status'] == 'cancelling'
                                  ? null
                                  : () => _run('cancel'),
                              icon: const Icon(Icons.stop_circle_outlined),
                              label: Text(t('取消任务', 'Cancel task')))
                        else ...[
                          if (!ready)
                            FilledButton.icon(
                                onPressed: locked || s['available'] != true
                                    ? null
                                    : () => _run('install'),
                                icon: const Icon(Icons.download_outlined),
                                label: Text(
                                    t('一键安装并配置', 'Install and configure'))),
                          if (s['linked'] == true) ...[
                            OutlinedButton.icon(
                                onPressed: locked ? null : () => _run('check'),
                                icon: const Icon(Icons.fact_check_outlined),
                                label: Text(t('自检', 'Self-test'))),
                            if (s['can_rollback'] == true)
                              OutlinedButton(
                                  onPressed:
                                      locked ? null : () => _run('rollback'),
                                  child: Text(t('回退', 'Roll back'))),
                            TextButton(
                                onPressed: locked ? null : () => _run('unlink'),
                                child: Text(t('解除关联', 'Unlink'))),
                          ],
                        ]
                      ]),
                      if (!ready)
                        Text(s['available'] == true
                            ? t('下载上限 ${_size(s)} · 不修改系统 Python',
                                'Up to ${_size(s)} · isolated Python')
                            : t('当前仅支持 Windows x64。', 'Requires Windows x64.')),
                      const Divider(height: 24),
                      for (final c in s['candidates'] as List)
                        if (c['id'] != s['active']?['id'])
                          Padding(
                              padding: const EdgeInsets.symmetric(vertical: 6),
                              child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                        'GSAS-II · ${c['version']} · ${_origin(c)}',
                                        style: Theme.of(context)
                                            .textTheme
                                            .titleSmall),
                                    SelectableText(c['path'],
                                        style: Theme.of(context)
                                            .textTheme
                                            .bodySmall),
                                    Wrap(
                                        spacing: 4,
                                        crossAxisAlignment:
                                            WrapCrossAlignment.center,
                                        children: [
                                          OutlinedButton(
                                              onPressed: locked
                                                  ? null
                                                  : () =>
                                                      _run('link', selected: c),
                                              child: Text(t('关联', 'Link'))),
                                          if (c['managed'] == true &&
                                              c['removable'] == true)
                                            IconButton(
                                                tooltip: t('卸载停用副本',
                                                    'Remove inactive copy'),
                                                icon: const Icon(
                                                    Icons.delete_outline),
                                                onPressed: locked
                                                    ? null
                                                    : () => _run('remove',
                                                        selected: c))
                                        ]),
                                  ])),
                      _licenses(s),
                    ],
                  ]))
            ])));
  }
}
