import 'dart:async';
import 'package:flutter/material.dart';
import '../api.dart';
import '../theme.dart' show DesktopLocale;
import 'updates.dart';
import 'professional_components.dart';
import 'command_icons.dart';
import 'mcp_link.dart' show McpLocalOnly;
import 'rruff_progress.dart';

const setupPath = rruffSetupPath;

Future<Map?> openSetup(BuildContext context, Api api,
    {required bool startup, required ValueChanged<bool> applyEnglish}) async {
  final state = await api.postJson(setupPath, {'action': 'preferences'});
  if (!context.mounted) return null;
  final first = state['completed'] != true;
  applyEnglish(state['language'] == 'en');
  if (startup && !first) return null;
  final result = await showDialog<Map>(
      context: context,
      barrierDismissible: false,
      builder: (_) =>
          FirstRunDialog(api: api, language: state['language'], first: first));
  if (context.mounted && result != null)
    applyEnglish(result['language'] == 'en');
  return result;
}

class FirstRunDialog extends StatefulWidget {
  const FirstRunDialog(
      {super.key,
      required this.api,
      required this.language,
      required this.first});
  final Api api;
  final bool first;
  final String language;
  @override
  State<FirstRunDialog> createState() => _FirstRunDialogState();
}

class _FirstRunDialogState extends State<FirstRunDialog> {
  // Keep the scrolling choices together before the fixed footer. A forward
  // Tab can wrap from the bottom to an item above the visible area (and
  // Shift+Tab can do the reverse), so reveal whichever edge is clipped.
  final _tabOrder = WidgetOrderTraversalPolicy(
      requestFocusCallback: (node, {alignment, alignmentPolicy, curve, duration}) {
    node.requestFocus();
    final context = node.context!;
    final viewport = Scrollable.maybeOf(context, axis: Axis.vertical)
        ?.context.findRenderObject();
    if (viewport is! RenderBox) return;
    final frame = viewport.localToGlobal(Offset.zero) & viewport.size;
    final item = node.rect;
    if (item.top < frame.top || item.bottom > frame.bottom) {
      Scrollable.ensureVisible(context, alignment: item.top < frame.top ? 0 : 1);
    }
  });

  late bool en = widget.language == 'en';
  int page = 0;
  String track = '';
  bool loading = true, busy = false, auto = false, initialAuto = false;
  String? error;
  Map info = {}, task = {};
  final selected = <String>{};
  final local = <String, String>{};
  Timer? timer;
  bool get running => task['state'] == 'running';
  bool get blocked => busy || running;
  bool get repairing => task['action'] == 'repair_index';
  bool canRepair(Map p) => p['network'] == true &&
      p['state'] == 'partial' && p['repairable'] == true;
  List get items => info['items'] ?? [];
  String tr(String zh, String english) => en ? english : zh;
  String title(Map p) => p[en ? 'en' : 'label'];
  bool online(Map p) => p['network'] == true && !local.containsKey(p['key']);
  List get chosen => items.where((p) =>
      p['state'] == 'missing' && selected.contains(p['key'])).toList();
  Future<Map> request(String action,
          [Map<String, dynamic> extra = const {}]) async =>
      await widget.api.postJson(setupPath, {'action': action, ...extra}) as Map;

  @override
  void initState() {
    super.initState();
    load();
  }

  // Only the web-download confirmation page is local-only. Keep the guard
  // until the page has actually disappeared, even after a failed request.
  Completer<void>? _webReview;

  void _enterReview() {
    if (page != 2 || !chosen.any((p) => online(p))) return;
    final guard = _webReview = Completer<void>();
    unawaited(McpLocalOnly.during(() => guard.future));
  }

  void _leaveReview() {
    final guard = _webReview;
    _webReview = null;
    if (guard != null) {
      WidgetsBinding.instance.addPostFrameCallback((_) => guard.complete());
    }
  }

  @override
  void dispose() {
    _webReview?.complete();
    timer?.cancel();
    super.dispose();
  }

  Future<void> load() async {
    try {
      final catalog = await request('catalog');
      final settings = await updateRequest(widget.api, 'status');
      if (!mounted) return;
      info = catalog;
      initialAuto = auto = settings['auto'] == true;
      if (info['task']?['state'] == 'running') {
        task = info['task'];
        page = 4;
        poll();
      }
      error = null;
    } catch (e) {
      error = e.toString();
    } finally {
      if (mounted) setState(() => loading = false);
    }
  }

  void poll() {
    timer?.cancel();
    timer = Timer(const Duration(milliseconds: 450), () async {
      if (!mounted) return;
      try {
        final status = await readRruffTask(widget.api);
        if (!mounted) return;
        if (status == null) {
          poll();
          return;
        }
        setState(() {
          task = status;
          error = null;
        });
        if (running) {
          poll();
        } else {
          final catalog = await request('catalog');
          if (mounted) setState(() => info = catalog);
        }
      } catch (e) {
        if (!mounted) return;
        setState(() {
          error = running
              ? tr('暂时无法获取进度。请重新连接以查看最新状态。',
                  'Progress unavailable. Reconnect to check the current status.')
              : e.toString();
        });
      }
    });
  }

  Future<void> action(Future<void> Function() fn) async {
    if (busy) return;
    setState(() {
      busy = true;
      error = null;
    });
    try {
      await fn();
    } catch (e) {
      error = e.toString();
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> finish({bool skip = false}) => action(() async {
        if (!skip && auto != initialAuto) {
          await updateRequest(widget.api, 'configure', {'auto': auto});
          initialAuto = auto;
        }
        final saved = await request('save', {'language': en ? 'en' : 'zh'});
        if (mounted)
          Navigator.pop(context, {...saved, 'track': skip ? '' : track});
      });
  Future<void> install() => action(() async {
        final available = chosen.map((p) => p['key']).toSet();
        final keys = selected.where(available.contains).toList();
        if (keys.isEmpty) return;
        final next = await request('install', {
          'keys': keys,
          'confirm': true,
          'online': chosen.any((p) => online(p)),
          'local': {
            for (final k in keys)
              if (local.containsKey(k)) k: local[k]
          }
        });
        if (!mounted) return;
        task = next;
        _leaveReview();
        page = 4;
        poll();
      });
  Future<void> repairIndex(Map p) => action(() async {
        if (running || !canRepair(p)) return;
        final confirmed = await showDialog<bool>(
            context: context,
            builder: (ctx) => AlertDialog(
                scrollable: true,
                title: Text(tr('补建 RRUFF 索引', 'Build missing RRUFF index')),
                content: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text(title(p), style: Theme.of(ctx).textTheme.titleSmall),
                      SelectableText(info['path'] ?? ''),
                      const SizedBox(height: 10),
                      Text(tr('只校验本机已有 ZIP 并创建缺失索引。不联网，不覆盖已有文件，也不安装其他勾选项。',
                          'Verify the existing ZIP and create its missing index locally. No downloads, file replacements or other installations.')),
                    ]),
                actions: [
                  TextButton(onPressed: () => Navigator.pop(ctx, false),
                      child: Text(tr('取消', 'Cancel'))),
                  FilledButton(onPressed: () => Navigator.pop(ctx, true),
                      child: Text(tr('确认补建', 'Build index'))),
                ]));
        if (!mounted || confirmed != true) return;
        final next = await request('repair_index', {'key': p['key'], 'confirm': true});
        if (!mounted) return;
        task = next;
        page = 4;
        poll();
      });

  Future<void> pick(Map p) => action(() async {
        final result = await widget.api.getJson('/api/pick?kind=rruff');
        final paths = result['paths'] as List;
        if (!mounted || paths.isEmpty) return;
        if (paths.length != 1 ||
            paths.first.toString().split(RegExp(r'[/\\]')).last.toLowerCase() !=
                p['filename'].toString().toLowerCase()) {
          throw FormatException(
              tr('请选择单个文件', 'Select one file') + ' · ' + p['filename']);
        }
        final String key = p['key'];
        local[key] = paths.first;
        selected.add(key);
      });

  Widget choice(String key, IconData icon, String label, String hint) =>
      Card.outlined(
          child: ListTile(
              selected: track == key,
              leading: Icon(icon),
              title: Text(label),
              subtitle: Text(hint),
              trailing: Icon(track == key
                  ? Icons.radio_button_checked
                  : Icons.radio_button_off),
              onTap: () => setState(() => track = key)));

  Widget language() =>
      Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(tr('欢迎使用晶体数据处理工具', 'Welcome to Crystal Data Toolkit'),
            style: Theme.of(context).textTheme.headlineSmall),
        const SizedBox(height: 8),
        Text(tr('先选择语言。你可以随时从右上角「工具与设置」重新打开向导。',
            'Choose a language. Reopen this wizard from Tools and settings at any time.')),
        const SizedBox(height: 18),
        for (final english in [false, true])
          Card.outlined(
              child: ListTile(
                  selected: en == english,
                  title: Text(english ? 'English' : '简体中文'),
                  subtitle: Text(english
                      ? 'Setup, navigation and classic tools. Some scientific dialogs and courses remain in Chinese.'
                      : '完整中文工作台、分析工具和实操课程'),
                  trailing: Icon(en == english
                      ? Icons.radio_button_checked
                      : Icons.radio_button_off),
                  onTap: () => setState(() => en = english))),
        const SizedBox(height: 10),
        Text(tr('无需账户。跳过向导将保存当前语言，直接进入离线工作台。',
            'No account required. Skip to save this language and open the offline workspace.'))
      ]);

  String name(String key) => switch (key) {
        '入门' => tr('入门 · 在谱线上找到两个峰', 'Start with two Raman peaks'),
        '光谱' => tr('光谱 · 基线与拟合', 'Spectroscopy and fitting'),
        '晶体与衍射' => tr('晶体 · 从 CIF 读出晶胞', 'Crystal structure and XRD'),
        '宝石与报告' => tr('宝石 · 写第一条观察记录', 'Gem observations'),
        '工作流' => tr('工作流 · 连接基线校正与寻峰', 'Workflow · Baseline and peak finding'),
        _ => tr('直接进入工作台', 'Open the workspace')
      };
  Widget training() =>
      Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(tr('想从哪一步开始？', 'Where would you like to start?'),
            style: Theme.of(context).textTheme.titleLarge),
        Text(tr('完成设置后打开所选课程。进入实操时才创建合成教学样品，不会改动科研文件。',
            'Courses open after setup. Practice uses local synthetic samples. Course content is in Chinese.')),
        choice('', Icons.space_dashboard_outlined, name(''),
            tr('左侧切换栏目，Ctrl+K 搜索全部工具和课程', 'Use the sidebar. Ctrl+K searches all tools and courses.')),
        for (final e in {
          '入门': Icons.flag_outlined,
          '光谱': Icons.show_chart,
          '晶体与衍射': Icons.view_in_ar,
          '宝石与报告': Icons.diamond_outlined,
          '工作流': Icons.account_tree_outlined
        }.entries)
          choice(
              e.key,
              e.value,
              name(e.key),
              e.key == '入门'
                  ? tr('推荐新用户 · 首课约 5 分钟', 'Recommended · about 5 min')
                  : tr('从这一方向的未完成课程继续', 'Resume the first unfinished lesson'))
      ]);

  bool get canOpenStudy =>
      info['study_path'] is String &&
      (info['study_path'] as String).isNotEmpty &&
      items.any((p) => p['network'] != true && p['state'] == 'ready');

  Widget studyFolder() => OutlinedButton.icon(
      key: const Key('setup-open-study'),
      icon: const Icon(Icons.folder_open_outlined),
      label: Text(tr('打开学习资料目录', 'Open learning materials folder')),
      onPressed: blocked
          ? null
          : () => action(() async {
                await request('open_study');
              }));

  String offlineNotice(Map p) => p['upgrade'] == true && p['state'] == 'missing'
      ? tr('可离线安装新版副本，旧版和已有文件将保留。',
          'Install an updated copy offline. Your previous version and files will be kept.')
      : tr('随程序提供，离线生成', 'Included · works offline');

  String packageNote(Map p) {
    final String k = p['key'];
    final status = switch (p['state']) {
      'missing' => local[k] ??
          (online(p) ? 'RRUFF · ${p["filename"]}' : offlineNotice(p)),
      'ready' => tr('已存在，保留原文件', 'Present · kept as is'),
      'partial' when canRepair(p) => tr('已有 ZIP，缺少索引，可离线补建。',
          'ZIP available. Build the missing index offline.'),
      _ => tr('文件不全。请先备份已有文件，再核对数据目录，避免覆盖原件。',
          'Incomplete. Back up existing files before checking the data folder. Keep the originals.'),
    };
    final count = p['examples_count'];
    return [
      '${p["size"]}　$status',
      if (k == 'samples' && count is int && count > 0)
        tr('附带 $count 份文件，可练习科研制图、XLSX、GSAS-II 和仪器光谱。',
            '$count files for XLSX, GSAS-II, spectra and research figures.'),
    ].join('\n');
  }

  Widget package(Map p) {
    final String k = p['key'];
    final missing = p['state'] == 'missing';
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      CheckboxListTile(
          title: Text(title(p)),
          value: p['state'] == 'ready' || (missing && selected.contains(k)),
          subtitle: Text(packageNote(p)),
          onChanged: !missing
              ? null
              : (v) => setState(() {
                    if (v!) {
                      selected.add(k);
                    } else {
                      selected.remove(k);
                    }
                  })),
      if (canRepair(p))
        OutlinedButton.icon(
            key: ValueKey('setup-repair-$k'),
            icon: const Icon(Icons.playlist_add_check_outlined, size: 18),
            label: Text(tr('离线补建索引', 'Build index offline')),
            onPressed: blocked ? null : () => repairIndex(p)),
      if (missing && p['network'] == true)
        Wrap(children: [
          TextButton.icon(
              icon: const Icon(Icons.open_in_browser, size: 17),
              label: Text(tr('浏览器获取', 'Get via browser')),
              onPressed: () => action(() async {
                    await request('website', {'key': k});
                  })),
          TextButton.icon(
              icon: const Icon(Icons.folder_open, size: 17),
              label: Text(tr('选择本机 ZIP', 'Select local ZIP')),
              onPressed: () => pick(p)),
          if (local.containsKey(k))
            TextButton(
                onPressed: () => setState(() {
                      local.remove(k);
                      selected.remove(k);
                    }),
                child: Text(tr('移除选择', 'Clear selection')))
        ])
    ]);
  }

  Widget options() =>
      Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(tr('可选组件', 'Optional components'),
            style: Theme.of(context).textTheme.titleLarge),
        Text(tr('不选也能使用核心功能。安装时将保留已有文件。',
            'Core features work without extras. Existing files are kept.')),
        if (info['study_path'] is String)
          Text(tr('离线学习资料', 'Offline learning materials'),
              style: Theme.of(context).textTheme.titleSmall),
        SelectableText(info['study_path'] ?? info['path'] ?? ''),
        if (canOpenStudy) studyFolder(),
        for (final p in items)
          if (p['network'] != true) package(p),
        ListTile(
            leading: Icon(commandIcon('components')),
            title: Text(tr('专业组件 · GSAS-II', 'Research components · GSAS-II')),
            subtitle: Text(tr('多相精修按需启用，可在设置中稍后安装。', 'Optional multiphase refinement. Also available in Settings.')),
            trailing: const Icon(Icons.chevron_right),
            onTap: blocked ? null : () => showProfessionalComponents(context,widget.api,english:en)),
        ExpansionTile(
            title: Text(tr('RRUFF 矿物参考库', 'RRUFF reference data')),
            subtitle: Text(items.any((p) => canRepair(p))
                ? tr('本机有待补建索引的 ZIP，可展开后离线处理。',
                    'Expand to build missing indexes for local ZIP files offline.')
                : tr('按需联网或导入 ZIP，大小为估计值',
                    'Optional downloads or local ZIP files · estimated sizes')),
            children: [
              Text(tr('仅连接 RRUFF 获取所选数据，不上传样品。需要网页验证时可点「浏览器获取」，下载原名 ZIP 再导入。',
                  'Only selected packages are requested. No samples are sent. If challenged, download in a browser and select the ZIP with its original filename.')),
              for (final p in items)
                if (p['network'] == true) package(p)
            ]),
        SwitchListTile(
            title: Text(tr('自动检查新版本', 'Check for updates automatically')),
            subtitle: Text(tr('启动时至多每天访问一次 GitHub，不自动安装。',
                'Contact GitHub at startup at most once a day. No automatic installation.')),
            value: auto,
            onChanged: (v) => setState(() => auto = v))
      ]);

  Widget confirm() {
    final components = chosen;
    final theme = Theme.of(context);
    Widget detail(IconData icon, String label) => Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 18, color: theme.colorScheme.onSurfaceVariant),
          const SizedBox(width: 6),
          Flexible(child: Text(label, style: theme.textTheme.bodyMedium))
        ]);

    // Keep the installation decision above the fold on short desktops.
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(tr('确认设置', 'Review setup'), style: theme.textTheme.titleLarge),
      if (components.isEmpty) Text(tr('不安装额外组件。', 'No optional components.')),
      if (components.any((p) => online(p)))
        Text(tr('确认后将联网下载勾选的 RRUFF 数据包并建立本机索引。',
            'Confirm to download the selected RRUFF archives and index them locally.')),
      for (final p in components)
        ListTile(
            title: Text(title(p)),
            leading: Icon(online(p)
                ? Icons.cloud_download_outlined
                : Icons.folder_outlined),
            subtitle: Text(local[p['key']] ??
                (online(p) ? 'www.rruff.net · ${p["size"]}' : offlineNotice(p)))),
      if (components.isNotEmpty)
        SelectableText(components.every((p) => p['network'] != true)
            ? info['study_path'] ?? info['path'] ?? ''
            : info['path'] ?? ''),
      const Divider(height: 16),
      Wrap(spacing: 18, runSpacing: 8, children: [
        detail(Icons.language, en ? 'English' : '简体中文'),
        detail(Icons.school_outlined, name(track)),
        detail(Icons.update, auto
            ? tr('已开启自动检查', 'Automatic checks on')
            : tr('仅手动检查更新', 'Manual update checks'))
      ])
    ]);
  }

  Widget progress() {
    Map component(String k) => items.firstWhere((p) => p['key'] == k,
        orElse: () => {'label': k, 'en': k});
    String label(String k) => title(component(k));
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(
          running
              ? (repairing ? tr('正在离线补建索引', 'Building the index offline') : tr('正在安装', 'Installing'))
              : task['state'] == 'cancelled'
                  ? (repairing ? tr('已取消补建', 'Indexing cancelled') : tr('已停止安装', 'Installation stopped'))
                  : (repairing ? tr('索引补建结果', 'Index results') : tr('安装结果', 'Installation results')),
          style: Theme.of(context).textTheme.titleLarge),
      if (running) ...[
        if (task['key'] != null) Text(label(task['key'])),
        if (error == null) RruffProgress(task: task, english: en),
      ],
      for (final k in task['done'] ?? const [])
        ListTile(
            leading: const Icon(Icons.check_circle_outline),
            title: Text(label(k)),
            subtitle: repairing
                ? Text(tr('本机 ZIP 已校验，索引已补建。', 'Local ZIP verified and index created.'))
                : component(k)['path'] is String
                    ? SelectableText(component(k)['path'])
                    : null),
      for (final f in task['failed'] ?? const [])
        ListTile(
            leading: const Icon(Icons.warning_amber),
            title: Text(label(f['key'])),
            subtitle: Text(repairing
                ? tr('补建失败，已保留原文件。请检查本机 ZIP 和可用空间，返回组件页手动重试。不会自动联网。',
                    'Indexing failed. Original files were kept. Check the ZIP and free space, then retry manually. No automatic downloads.')
                : f['stage'] == 'browser' || f['stage'] == 'download'
                ? tr('下载未完成。返回组件页重试，或在浏览器下载后选择本机 ZIP。',
                    'Download failed. Retry or download in a browser and select a local ZIP.')
                : tr('安装失败。请检查存储空间、已有文件或 ZIP 内容。',
                        'Check free space, existing files or ZIP contents.') +
                    ' (${f["stage"]})')),
      if (!running && task['remaining'].isNotEmpty)
        Text((repairing ? tr('未补建', 'Not indexed') : tr('未安装', 'Not installed')) +
            ' · ' +
            (task['remaining'] as List).map((k) => label(k)).join('、')),
      if (!repairing && !running && canOpenStudy) ...[
        studyFolder(),
        SelectableText(info['study_path']),
      ] else
        SelectableText(info['path'] ?? '')
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final title = [
      tr('语言 / Language', 'Language / 语言'),
      tr('新手引导', 'Quick start'),
      tr('组件与更新', 'Components and updates'),
      tr('确认', 'Review'),
      repairing ? tr('本地索引', 'Local index') : tr('安装', 'Install')
    ][page];
    final colors = Theme.of(context).colorScheme;
    final stepIcon = [
      Icons.translate,
      Icons.school_outlined,
      Icons.extension_outlined,
      Icons.fact_check_outlined,
      repairing ? Icons.playlist_add_check_outlined : Icons.download_outlined
    ][page];
    final dialog = AlertDialog(
            title:
                Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(children: [
                if (page == 0)
                  Image.asset('assets/logo.png', key: const Key('setup-logo'),
                    width: 44, height: 44, semanticLabel: 'Crystal Data Toolkit')
                else DecoratedBox(
                    decoration: BoxDecoration(
                        color: colors.primary,
                        borderRadius: BorderRadius.circular(10)),
                    child: Padding(
                        padding: const EdgeInsets.all(9),
                        child:
                            Icon(stepIcon, color: colors.onPrimary, size: 22))),
                const SizedBox(width: 12),
                Expanded(
                    child: Text('${page < 4 ? "${page + 1} / 4　" : ""}$title',
                        style: Theme.of(context).textTheme.titleLarge?.copyWith(
                            color: colors.onPrimaryContainer,
                            fontWeight: FontWeight.w600))),
              ]),
              const SizedBox(height: 16),
              if (loading)
                const LinearProgressIndicator()
              else
                Row(children: [
                  for (int i = 0; i < 4; i++) ...[
                    if (i > 0) const SizedBox(width: 6),
                    Expanded(
                        child: AnimatedContainer(
                            duration: const Duration(milliseconds: 160),
                            height: 4,
                            decoration: BoxDecoration(
                                borderRadius: BorderRadius.circular(2),
                                color: i <= page
                                    ? colors.primary
                                    : colors.primaryContainer)))
                  ]
                ])
            ]),
            content: SizedBox(
                width: 630,
                child: SingleChildScrollView(
                    key: ValueKey(page),
                    child: AbsorbPointer(
                        absorbing: busy,
                        child: Column(
                            mainAxisSize: MainAxisSize.min,
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              if (!loading)
                                [
                                  language,
                                  training,
                                  options,
                                  confirm,
                                  progress
                                ][page](),
                              if (error != null)
                                Text(error!,
                                    style: TextStyle(
                                        color: Theme.of(context)
                                            .colorScheme
                                            .error))
                            ])))),
            actions: [
              if (running) ...[
                if (error != null)
                  TextButton(
                      onPressed: poll, child: Text(tr('重新连接', 'Reconnect'))),
                TextButton(
                    onPressed: busy
                        ? null
                        : () => action(() async {
                              await request('cancel');
                              poll();
                            }),
                    child: Text(repairing ? tr('取消补建', 'Cancel indexing') : tr('取消安装', 'Cancel installation')))
              ] else ...[
                if (page == 0) ...[
                  TextButton(
                      onPressed: busy ? null : () => Navigator.pop(context),
                      child: Text(widget.first
                          ? tr('下次提醒', 'Remind me later')
                          : tr('取消', 'Cancel'))),
                  if (widget.first)
                    TextButton(
                        onPressed: busy ? null : () => finish(skip: true),
                        child: Text(tr('跳过向导', 'Skip setup'))),
                  if (info.isEmpty && !loading)
                    TextButton(
                        onPressed: () => action(load),
                        child: Text(tr('重试', 'Retry')))
                ],
                if (page > 0 && page < 4)
                  TextButton(
                      onPressed: busy
                          ? null
                          : () => setState(() {
                                _leaveReview();
                                page--;
                                error = null;
                              }),
                      child: Text(tr('上一步', 'Back'))),
                if (page < 3)
                  FilledButton(
                      onPressed: busy || loading || info.isEmpty
                          ? null
                          : () => setState(() {
                                _enterReview();
                                page++;
                                error = null;
                              }),
                      child: Text(tr('下一步', 'Next'))),
                if (page == 3 && chosen.isNotEmpty)
                  FilledButton(
                      onPressed: busy ? null : install,
                      child: Text(chosen.any((p) => online(p))
                          ? tr('确认联网并安装', 'Download and install')
                          : tr('确认离线安装', 'Install offline'))),
                if (page == 4)
                  TextButton(
                      onPressed: busy
                          ? null
                          : () => action(() async {
                                final catalog = await request('catalog');
                                if (!mounted) return;
                                info = catalog;
                                selected.removeWhere((k) => !items.any((p) =>
                                    p['key'] == k && p['state'] == 'missing'));
                                task = {};
                                page = 2;
                              }),
                      child: Text(tr('返回组件页', 'Review components'))),
                if ((page == 4 && !repairing) || (page == 3 && chosen.isEmpty))
                  FilledButton(
                      onPressed: busy ? null : () => finish(),
                      child: Text(track.isEmpty
                          ? tr('完成设置', 'Finish setup')
                          : tr('完成并开始学习', 'Finish and start learning')))
              ]
            ]);
    return Localizations.override(
        context: context,
        locale: DesktopLocale.resolve(en),
        delegates: DesktopLocale.delegates,
        child: PopScope(
            canPop: !blocked,
            child: FocusTraversalGroup(policy: _tabOrder, child: dialog)));
  }
}
