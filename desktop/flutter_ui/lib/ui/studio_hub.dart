import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter/rendering.dart' show RenderSliverList;
import 'command_registry.dart';
import 'command_icons.dart';
import 'studio_controls.dart';
import 'tool_windows.dart';

const areaIcons = <String, IconData>{
  'home': Icons.space_dashboard_outlined,
  'data': Icons.folder_open_rounded,
  'tools': Icons.science_outlined,
  'workflow': Icons.lan_outlined,
  'report': Icons.auto_graph_rounded,
  'references': Icons.local_library_outlined,
  'settings': Icons.settings_outlined,
  'help': Icons.help_outline,
};
const groupIcons = <String, IconData>{
  'workspace': Icons.view_compact_outlined,
  'samples': Icons.perm_media_outlined,
  'plot': Icons.gesture,
  'libraries': Icons.bookmarks_outlined,
  'preferences': Icons.settings_applications_outlined,
  'spectra': Icons.multiline_chart,
  'crystal': Icons.polymer,
  'xrd': Icons.stacked_line_chart,
  'gem': Icons.biotech_outlined,
  'chemometrics': Icons.scatter_plot_outlined,
  'geoscience': Icons.public_outlined,
  'history': Icons.history_edu,
  'guidance': Icons.auto_stories_outlined,
  'protection': Icons.security,
  'documents': Icons.tab_outlined,
  'instruments': Icons.settings_input_antenna_outlined,
  'files': Icons.folder_copy_rounded,
  'examples': Icons.model_training,
  'exports': Icons.file_download_outlined,
  'publication': Icons.photo_library_outlined,
  'automation': Icons.schema_outlined
};

class StudioHub extends ChangeNotifier {
  StudioHub(
      {required this.execute,
      required this.current,
      required this.report,
      required this.isEnglish,
      required this.context,
      this.root,
      this.windows}) {
    _restore();
  }
  final Directory? root;
  final ToolWindows? windows;
  final Future<void> Function(String id) execute;
  final ValueChanged<String> report;
  final CommandContext Function() current;
  final bool Function() isEnglish;
  final BuildContext Function() context;

  final recent = <String>[];
  final pinned = <String>{}, favorites = <String>{}, stars = <String>{};
  final groupOrder = <String>[];
  final pinnedGroups = <String>{};
  String mode = 'normal';
  bool guide = false;
  bool automatic = true;
  bool expertBeforeFlow = false;
  double tableHeight = 190;
  bool get expert => mode != 'normal';
  bool get recipe => mode == 'workflow';
  bool get en => isEnglish();
  String tr(String zh, String english) => en ? english : zh;
  String areaLabel(String id) =>
      en ? commandAreas[id]!.$2 : commandAreas[id]!.$1;
  File? get file => root == null
      ? null
      : File.fromUri(root!.uri.resolve('workspace-v52.json'));
  String? warning;
  bool _canWrite = true;
  void _restore() {
    final f = file;
    if (f == null) return;
    try {
      if (!f.existsSync()) {
        final old = File.fromUri(root!.uri.resolve('navigation.json'));
        if (old.existsSync()) {
          final legacy = jsonDecode(old.readAsStringSync());
          automatic = legacy['auto'] != false;
          const groups = [
            ['crystal', 'xrd'],
            ['spectra'],
            ['gem']
          ];
          Iterable<String> extract(String k) sync* {
            for (final index in (legacy[k] as List? ?? []).whereType<int>()) {
              if (index >= 0 && index < groups.length) yield* groups[index];
            }
          }

          groupOrder.addAll(extract('order'));
          pinnedGroups.addAll(extract('pinned'));
        }
        return;
      }
      final data = jsonDecode(f.readAsStringSync());
      if (data is! Map || data['version'] != 1)
        throw const FormatException('Unknown layout');
      Iterable<String> entries(String k) => (data[k] as List? ?? const [])
          .whereType<String>()
          .where((s) => s.length <= 256)
          .take(2048);
      pinned.addAll(migrateCommandIds(entries('pinned')));
      favorites.addAll(migrateCommandIds(entries('favorites')));
      stars.addAll(entries('stars'));
      recent.addAll(migrateCommandIds(entries('recent')).take(16));
      groupOrder.addAll(entries('order'));
      pinnedGroups.addAll(entries('groups'));
      automatic = data['automatic'] != false;
      guide = data['guide'] == true;
      mode = const {'normal', 'expert', 'workflow'}.contains(data['mode'])
          ? data['mode']
          : 'normal';
      tableHeight = (data['height'] as num? ?? 190).clamp(112, 680).toDouble();
    } catch (e) {
      warning = '工作台偏好读取失败，原设置已保留。$e';
      _canWrite = false;
    }
  }

  void change(VoidCallback edit) {
    edit();
    final f = file;
    if (f != null && _canWrite) {
      try {
        f.parent.createSync(recursive: true);
        final tmp = File('${f.path}.$pid.tmp');
        tmp.writeAsStringSync(
            jsonEncode({
              'version': 1,
              'mode': mode,
              'guide': guide,
              'height': tableHeight,
              'pinned': pinned.toList(),
              'favorites': favorites.toList(),
              'recent': recent,
              'stars': stars.toList(),
              'groups': pinnedGroups.toList(),
              'automatic': automatic,
              'order': groupOrder
            }),
            flush: true);
        tmp.renameSync(f.path);
        warning = null;
      } catch (e) {
        warning = '仅本次会话生效 · $e';
      }
    }
    notifyListeners();
  }

  void toggle(Set<String> values, String id) => change(() {
        if (!values.remove(id)) values.add(id);
      });
  String? preferredGroup(Map? asset) => switch (asset?['kind']) {
        'structure' => 'crystal',
        'raman' || 'ir' || 'uvvis' => 'spectra',
        'xrd' || 'gsas_cif' => 'xrd',
        'gem' => 'gem',
        _ => null
      };
  Future<void> run(String id) async {
    final cmd = commandById(id);
    final reason = cmd.disabled(current(), english: en);
    if (reason != null) {
      report(reason);
      return;
    }
    if (cmd.id == 'command.search') {
      await directory();
      return;
    }
    change(() {
      recent.remove(cmd.id);
      recent.insert(0, cmd.id);
      if (recent.length > 16) recent.removeLast();
    });
    try {
      await execute(cmd.id);
    } catch (e) {
      if (context().mounted) report('$e');
    }
  }

  Future<void> directory(
      {String? area, String? group, String query = ''}) async {
    final ctx = context();
    final input = current();
    final result = await showDialog<String>(
        context: ctx,
        routeSettings: RouteSettings(
            name: area == null ? '/commands' : '/workspace/$area'),
        builder: (_) => CommandDirectory(
            key: ValueKey('directory-${area ?? "all"}'),
            hub: this,
            initial: area,
            group: group,
            query: query,
            source: input));
    if (!ctx.mounted || result == null) return;
    final updated = current();
    if (input.asset?['id'] != updated.asset?['id'] ||
        input.asset?['sha256'] != updated.asset?['sha256'] ||
        input.result?['id'] != updated.result?['id'] ||
        input.quick != updated.quick) {
      report(tr(
          '当前来源已改变，请重新选择命令。', 'The source changed. Choose the command again.'));
      return;
    }
    await run(result);
  }
}

class CommandDirectory extends StatefulWidget {
  const CommandDirectory(
      {super.key,
      required this.hub,
      this.initial,
      this.group,
      required this.query,
      required this.source});
  final String? initial, group;
  final String query;
  final StudioHub hub;
  final CommandContext source;
  @override
  State<CommandDirectory> createState() => _DirectoryState();
}

class _DirectoryState extends State<CommandDirectory> {
  StudioHub get h => widget.hub;
  String t(String zh, String en) => h.tr(zh, en);
  late final text = TextEditingController(text: widget.query);
  final focus = FocusNode();
  final scroll = ScrollController();
  late String? area = widget.initial;
  // Opening a navigation item is scoped. Only an explicit switch can
  // turn that page into the global command palette.
  late bool scoped = commandAreas.containsKey(widget.initial);
  late String? group = widget.group ??
      (area == 'tools' && h.automatic
          ? h.preferredGroup(widget.source.asset)
          : null);
  final _rows = GlobalKey();
  final _movement = ValueNotifier<int>(0);
  late final _rowSignals = Listenable.merge([focus, _movement]);
  String? _selected;
  int _pointer = 0;
  bool _queued = false;

  @override
  void initState() {
    super.initState();
    focus.addListener(_focusChanged);
  }

  void _focusChanged() {
    if (focus.hasFocus) _scheduleReveal();
  }

  @override
  void dispose() {
    text.dispose();
    focus.removeListener(_focusChanged);
    focus.dispose();
    _movement.dispose();
    scroll.dispose();
    super.dispose();
  }

  void _reset({bool clear = false}) {
    setState(() {
      _selected = null;
      if (clear) text.clear();
    });
    if (scroll.hasClients) scroll.jumpTo(0);
    if (clear) focus.requestFocus();
  }

  void toggleScope() {
    scoped = !scoped;
    area = scoped ? widget.initial : null;
    group = null;
    _reset();
    focus.requestFocus();
  }

  void choose(String? a, String? g) {
    area = a;
    group = g;
    _reset(clear: true);
  }

  // The directory has one sliver. Walk only laid-out rows, including the
  // cache on either side. Disabled explanations and text scale change heights.
  // Return true only when the selected row was already in view.
  bool _reveal() {
    if (!scroll.hasClients || !scroll.position.hasContentDimensions)
      return false;
    final list = _rows.currentContext?.findRenderObject();
    if (list is! RenderSliverList || !list.attached) return false;
    final first = list.firstChild, last = list.lastChild;
    if (first == null || last == null) return false;
    final position = scroll.position;
    final viewport = position.viewportDimension;
    final index = _pointer;
    final start = list.indexOf(first), end = list.indexOf(last);
    double offset;
    if (index < start || index > end) {
      // A mouse scroll, sort or several key repeats can move the target past
      // the cache. Approach it using this frame's measured span, then check
      // the actual target before accepting Enter.
      final top = list.childScrollOffset(first)!;
      final bottom = list.childScrollOffset(last)! + last.size.height;
      final average = (bottom - top) / (end - start + 1);
      offset = index == 0 ? 0 : top + (index - start) * average;
    } else {
      var row = first;
      for (var i = start; i < index; i++) {
        row = list.childAfter(row)!;
      }
      final top = list.childScrollOffset(row)!;
      final bottom = top + row.size.height;
      if (row.size.height >= viewport || top < position.pixels) {
        offset = top;
      } else if (bottom > position.pixels + viewport) {
        offset = bottom - viewport;
      } else {
        return true;
      }
    }
    if ((offset - position.pixels).abs() <= .5)
      return index >= start && index <= end;
    final target = offset
        .clamp(position.minScrollExtent, position.maxScrollExtent)
        .toDouble();
    if ((target - position.pixels).abs() > .5) position.jumpTo(target);
    return false;
  }

  void _scheduleReveal([int remaining = 6]) {
    if (_queued || _selected == null) return;
    _queued = true;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _queued = false;
      if (!mounted || !focus.hasFocus || _selected == null) return;
      if (!_reveal() && remaining > 0) _scheduleReveal(remaining - 1);
    });
    WidgetsBinding.instance.ensureVisualUpdate();
  }

  List<ResearchCommand> _filter() {
    final q = text.text.trim();
    final exact = resolveCommandId(q);
    final visible = commandRegistry
        .where((cmd) =>
            cmd.id != 'command.search' &&
            (!scoped || cmd.area == widget.initial) &&
            (q.isNotEmpty
                ? cmd.matches(q) || exact == cmd.id
                : switch (area) {
                    'recent' => h.recent.contains(cmd.id),
                    'pins' => h.pinned.contains(cmd.id),
                    'favorites' => h.favorites.contains(cmd.id),
                    null => true,
                    _ =>
                      cmd.area == area && (group == null || cmd.group == group)
                  }))
        .toList();
    int score(ResearchCommand item) {
      if (q.isNotEmpty && exact == item.id) return -500;
      if (q.isEmpty && area == 'recent') return h.recent.indexOf(item.id);
      // Keep settings in a predictable order, even after use or pinning.
      if (scoped && q.isEmpty && area == 'settings') {
        return item.group == 'preferences' ? 0 : 1;
      }
      final disabled = item.disabled(widget.source, english: h.en) != null;
      // Title relevance must outweigh both availability and personalization.
      return (q.isNotEmpty && item.titleMatches(q) ? -200 : 0) +
          (disabled ? 100 : 0) +
          (h.pinned.contains(item.id) ? -20 : 0) +
          (h.favorites.contains(item.id) ? -10 : 0) +
          (h.pinnedGroups.contains(item.group) ? -5 : 0) +
          (h.recent.contains(item.id) ? -1 : 0);
    }

    final scores = {for (final item in visible) item.id: score(item)};
    final order = {for (final (index, c) in visible.indexed) c.id: index};
    visible.sort((a, b) {
      final cmp = scores[a.id]!.compareTo(scores[b.id]!);
      return cmp == 0 ? order[a.id]!.compareTo(order[b.id]!) : cmp;
    });
    return visible;
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
      listenable: h,
      builder: (context, _) {
        final c = Theme.of(context).colorScheme;
        final compact = MediaQuery.sizeOf(context).width < 790;
        final query = text.text;
        final items = _filter();
        final active = items.indexWhere((item) => item.id == _selected);
        _pointer = active < 0 ? 0 : active;
        _selected = items.isEmpty ? null : items[_pointer].id;
        if (focus.hasFocus) _scheduleReveal();
        final groups = {
          for (final cmd in commandRegistry.where((item) => item.area == area))
            cmd.group: cmd.groupLabel(h.en)
        };
        final groupKeys = {
          if (area == 'settings') 'preferences',
          ...h.groupOrder.where(groups.containsKey),
          ...groups.keys
        };
        final narrow = MediaQuery.textScalerOf(context).scale(14) > 21 ||
            MediaQuery.sizeOf(context).width < 560;
        void next(int direction) {
          if (items.isEmpty || text.text != query) return;
          _pointer = (_pointer + direction).clamp(0, items.length - 1);
          _selected = items[_pointer].id;
          _movement.value++;
          _scheduleReveal();
        }

        void open(ResearchCommand command) {
          if (!mounted || ModalRoute.of(context)?.isCurrent != true) return;
          if (command.disabled(widget.source, english: h.en) == null)
            Navigator.pop(context, command.id);
          else
            _details(command);
        }

        void submit(String submitted) {
          if (items.isEmpty ||
              submitted != query ||
              text.text != query ||
              !text.value.composing.isCollapsed) return;
          if (!_reveal()) {
            _scheduleReveal();
            return;
          }
          open(items[_pointer]);
        }

        KeyEventResult navigate(FocusNode _, KeyEvent event) {
          final keys = HardwareKeyboard.instance;
          if (event is KeyUpEvent ||
              keys.isAltPressed ||
              keys.isMetaPressed ||
              keys.isControlPressed ||
              keys.isShiftPressed ||
              !text.value.composing.isCollapsed) return KeyEventResult.ignored;
          switch (event.logicalKey) {
            case LogicalKeyboardKey.arrowDown:
              next(1);
            case LogicalKeyboardKey.arrowUp:
              next(-1);
            case LogicalKeyboardKey.enter:
            case LogicalKeyboardKey.numpadEnter:
              if (event is KeyDownEvent) submit(text.text);
            default:
              return KeyEventResult.ignored;
          }
          return KeyEventResult.handled;
        }

        final areas = <String, String>{
          'all': t('全部命令', 'All commands'),
          'pins': t('固定', 'Pinned'),
          'favorites': t('收藏', 'Favorites'),
          'recent': t('最近使用', 'Recent'),
          for (final key in commandAreas.keys) key: h.areaLabel(key)
        };
        final extras = {
          'pins': Icons.push_pin_outlined,
          'favorites': Icons.star_outline,
          'recent': Icons.history
        };
        Widget groupList() => Wrap(spacing: 4, runSpacing: 4, children: [
              if (groups.length > 1) ...[
                StudioAction(t('全部', 'All'), Icons.apps_outlined,
                    () => choose(area, null),
                    selected: group == null),
                for (final k in groupKeys)
                  StudioAction(
                      groups[k]!, groupIcons[k]!, () => choose(area, k),
                      selected: k == group),
              ]
            ]);
        return Dialog(
            insetPadding: const EdgeInsets.all(12),
            clipBehavior: Clip.antiAlias,
            child: ConstrainedBox(
                constraints: BoxConstraints(
                    maxWidth: scoped ? 790 : 990, maxHeight: 745),
                child: Column(children: [
                  if (commandAreas.containsKey(widget.initial))
                    Container(
                        key: ValueKey(
                            'scope-${scoped ? widget.initial : "all"}'),
                        padding: const EdgeInsets.fromLTRB(17, 9, 8, 9),
                        color: c.primaryContainer,
                        child: Row(children: [
                          Icon(
                              scoped ? areaIcons[widget.initial] : Icons.search,
                              color: c.primary,
                              size: 23),
                          const SizedBox(width: 10),
                          Expanded(
                              child: Semantics(
                                  header: true,
                                  child: Text(
                                      scoped
                                          ? h.areaLabel(widget.initial!)
                                          : t('全局搜索', 'All commands'),
                                      maxLines: 2,
                                      overflow: TextOverflow.ellipsis,
                                      style: TextStyle(
                                          color: c.onPrimaryContainer,
                                          fontSize: 17,
                                          fontWeight: FontWeight.w700)))),
                          StudioAction(
                              scoped
                                  ? t('全局搜索', 'Search all')
                                  : h.areaLabel(widget.initial!),
                              scoped ? Icons.search : Icons.arrow_back,
                              toggleScope,
                              key: const Key('directory-toggle-scope'),
                              iconOnly: narrow),
                          CloseButton(onPressed: () => Navigator.pop(context)),
                        ])),
                  Padding(
                      padding: const EdgeInsets.fromLTRB(15, 13, 8, 9),
                      child: Row(children: [
                        Expanded(
                            child: Focus(
                                canRequestFocus: false,
                                onKeyEvent: navigate,
                                child: TextField(
                                    key: const Key('directory-search'),
                                    controller: text,
                                    focusNode: focus,
                                    autofocus: widget.initial == null,
                                    decoration: InputDecoration(
                                        prefixIcon: const Icon(Icons.search),
                                        isDense: true,
                                        hintText: scoped
                                            ? t('在「${h.areaLabel(widget.initial!)}」中搜索',
                                                'Search in ${h.areaLabel(widget.initial!)}')
                                            : t('搜索所有工具、旧名称、快捷键或英文',
                                                'Search tools, old names or shortcuts'),
                                        suffixIcon: text.text.isEmpty
                                            ? null
                                            : IconButton(
                                                tooltip: t('清空搜索', 'Clear search'),
                                                onPressed: () =>
                                                    _reset(clear: true),
                                                icon: const Icon(Icons.clear))),
                                    onChanged: (_) => _reset(),
                                    onEditingComplete: () {},
                                    onSubmitted: submit))),
                        if (!commandAreas.containsKey(widget.initial)) ...[
                          const SizedBox(width: 7),
                          CloseButton(onPressed: () => Navigator.pop(context))
                        ]
                      ])),
                  const Divider(height: 1),
                  Expanded(
                      child: Row(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                        if (!scoped && !compact)
                          Container(
                              width: 213,
                              padding: const EdgeInsets.all(9),
                              child: Material(
                                  color: c.surfaceContainer,
                                  child: ListView(children: [
                                    for (final entry in areas.entries)
                                      Padding(
                                          padding: const EdgeInsets.symmetric(
                                              vertical: 2),
                                          child: ListTile(
                                              dense: true,
                                              contentPadding:
                                                  const EdgeInsets.symmetric(
                                                      horizontal: 10),
                                              horizontalTitleGap: 9,
                                              leading: Icon(
                                                  areaIcons[entry.key] ??
                                                      extras[entry.key] ??
                                                      Icons.apps,
                                                  size: 19),
                                              selected:
                                                  entry.key == (area ?? 'all') &&
                                                      text.text.isEmpty,
                                              title: Text(entry.value,
                                                  style: const TextStyle(
                                                      fontSize: 13,
                                                      fontWeight:
                                                          FontWeight.w600)),
                                              onTap: () => choose(entry.key == 'all' ? null : entry.key, null)))
                                  ]))),
                        Expanded(
                            child: Padding(
                                padding:
                                    const EdgeInsets.symmetric(horizontal: 12),
                                child: Column(children: [
                                  if (!scoped && compact)
                                    StudioChoice<String>(
                                        t('筛选分类', 'Category'),
                                        area ?? 'all',
                                        areas,
                                        (v) => choose(
                                            v == 'all' ? null : v, null)),
                                  if (text.text.isEmpty && groups.length > 1)
                                    ConstrainedBox(
                                        constraints: BoxConstraints(
                                            maxHeight:
                                                MediaQuery.sizeOf(context)
                                                            .height <
                                                        550
                                                    ? 70
                                                    : 115),
                                        child: SingleChildScrollView(
                                            child: groupList())),
                                  Row(children: [
                                    Expanded(
                                        child: Text(
                                            '${scoped ? (text.text.isNotEmpty ? t('本栏目匹配', 'Matches') : groups[group] ?? t('全部功能', 'All actions')) : text.text.isNotEmpty ? t('全局搜索', 'All matches') : areas[area ?? 'all']} · ${items.length}',
                                            style: TextStyle(
                                                color: c.onSurfaceVariant,
                                                fontSize: 13))),
                                    if (area == 'tools' &&
                                        group != null &&
                                        text.text.isEmpty)
                                      StudioAction(
                                          t('固定分类', 'Pin group'),
                                          Icons.push_pin_outlined,
                                          () =>
                                              h.toggle(h.pinnedGroups, group!),
                                          selected:
                                              h.pinnedGroups.contains(group),
                                          iconOnly: narrow),
                                    if (area == 'tools' && text.text.isEmpty)
                                      StudioAction(
                                          t('跟随样品', 'Follow sample'),
                                          Icons.auto_mode,
                                          () => h.change(
                                              () => h.automatic = !h.automatic),
                                          selected: h.automatic,
                                          iconOnly: narrow),
                                  ]),
                                  const Divider(height: 1),
                                  Expanded(
                                      child: items.isEmpty
                                          ? Center(
                                              child: SingleChildScrollView(
                                                  child: Padding(
                                                      padding:
                                                          const EdgeInsets.all(
                                                              12),
                                                      child: Column(
                                                          mainAxisSize:
                                                              MainAxisSize.min,
                                                          children: [
                                                            Text(scoped
                                                                ? t('本栏目没有匹配的命令。',
                                                                    'No matches in this section.')
                                                                : t('没有匹配的命令。试试英文、旧名或其他分类。',
                                                                    'No matches. Try another word or category.')),
                                                            if (scoped)
                                                              TextButton.icon(
                                                                  key: const Key(
                                                                      'directory-expand-search'),
                                                                  onPressed:
                                                                      toggleScope,
                                                                  icon: const Icon(
                                                                      Icons
                                                                          .search),
                                                                  label: Text(t(
                                                                      '在全软件中查找',
                                                                      'Search everywhere'))),
                                                          ]))))
                                          : CustomScrollView(
                                              controller: scroll,
                                              slivers: [
                                                  SliverList.builder(
                                                      key: _rows,
                                                      itemCount: items.length,
                                                      itemBuilder: (_, i) {
                                                        final cmd = items[i];
                                                        final why =
                                                            cmd.disabled(
                                                                widget.source,
                                                                english: h.en);
                                                        final pinned = h.pinned
                                                            .contains(cmd.id);
                                                        final fav = h.favorites
                                                            .contains(cmd.id);
                                                        return Column(
                                                            mainAxisSize:
                                                                MainAxisSize
                                                                    .min,
                                                            children: [
                                                              ListenableBuilder(
                                                                  listenable:
                                                                      _rowSignals,
                                                                  builder: (_,
                                                                      child) {
                                                                    final selected =
                                                                        _selected ==
                                                                                cmd.id &&
                                                                            focus.hasFocus;
                                                                    return Semantics(
                                                                        selected:
                                                                            selected,
                                                                        child: Material(
                                                                            key: ValueKey(
                                                                                'cmd-${cmd.id}'),
                                                                            color: selected
                                                                                ? c.primaryContainer
                                                                                : c.surface,
                                                                            child: child));
                                                                  },
                                                                  child: InkWell(
                                                                      onTap: () => open(cmd),
                                                                      child: Padding(
                                                                          padding: const EdgeInsets.symmetric(vertical: 10, horizontal: 5),
                                                                          child: Row(children: [
                                                                            Icon(commandIcon(cmd.id),
                                                                                size: 21,
                                                                                color: why == null ? c.primary : c.onSurfaceVariant),
                                                                            SizedBox(width: narrow ? 7 : 12),
                                                                            Expanded(
                                                                                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                                                                              Text(cmd.label(h.en), style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: why == null ? c.onSurface : c.onSurfaceVariant)),
                                                                              if (!scoped || cmd.shortcut.isNotEmpty)
                                                                                Text(
                                                                                    [
                                                                                      if (!scoped) cmd.areaLabel(h.en),
                                                                                      if (!scoped) cmd.groupLabel(h.en),
                                                                                      if (cmd.shortcut != '') cmd.shortcut
                                                                                    ].toSet().join('  /  '),
                                                                                    style: TextStyle(color: c.primary, fontSize: 12)),
                                                                              Text(why == null ? cmd.helpText(h.en) : '${t('需要', 'Requires')} · $why', style: TextStyle(color: c.onSurfaceVariant, fontSize: 12.5), maxLines: why == null ? 2 : 4, overflow: TextOverflow.ellipsis)
                                                                            ])),
                                                                            if (!narrow) ...[
                                                                              StudioAction(t('固定命令', 'Pin command'), pinned ? Icons.push_pin : Icons.push_pin_outlined, () => h.toggle(h.pinned, cmd.id), selected: pinned, iconOnly: true),
                                                                              StudioAction(t('收藏命令', 'Favorite'), fav ? Icons.star : Icons.star_outline, () => h.toggle(h.favorites, cmd.id), selected: fav, iconOnly: true),
                                                                            ],
                                                                            StudioAction(
                                                                                t('说明与快捷键', 'Details'),
                                                                                Icons.help_outline,
                                                                                () => _details(cmd),
                                                                                iconOnly: true)
                                                                          ])))),
                                                              if (i + 1 <
                                                                  items.length)
                                                                const Divider(
                                                                    height: 1),
                                                            ]);
                                                      })
                                                ]))
                                ])))
                      ]))
                ])));
      });

  Future<void> _details(ResearchCommand cmd) async {
    final issue = cmd.disabled(widget.source, english: h.en);
    final result = await showDialog<bool>(
        context: context,
        builder: (ctx) => ListenableBuilder(
            listenable: h,
            builder: (_, __) => AlertDialog(
                    scrollable: true,
                    title: Row(children: [
                      Icon(commandIcon(cmd.id),
                          color: Theme.of(context).colorScheme.primary),
                      const SizedBox(width: 10),
                      Expanded(child: Text(cmd.label(h.en)))
                    ]),
                    content: SizedBox(
                        width: 485,
                        child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text([
                                cmd.areaLabel(h.en),
                                cmd.groupLabel(h.en),
                                cmd.id
                              ].join('  /  ')),
                              const SizedBox(height: 10),
                              Text(cmd.helpText(h.en)),
                              StudioValue(t('适用对象', 'Target'),
                                  h.en ? cmd.targetEn : cmd.target),
                              if (cmd.shortcut.isNotEmpty)
                                StudioValue(t('快捷键', 'Shortcut'), cmd.shortcut),
                              if (cmd.aliases.isNotEmpty)
                                StudioValue(t('旧称', 'Aliases'),
                                    cmd.aliases.join(' / ')),
                              if (issue != null)
                                StudioNotice(issue, warning: true),
                              for (final (index, sub) in cmd.steps.indexed)
                                Padding(
                                    padding: const EdgeInsets.only(top: 10),
                                    child: Column(
                                        crossAxisAlignment:
                                            CrossAxisAlignment.start,
                                        children: [
                                          Text(
                                              '${index + 1}. ${h.en ? sub.en : sub.zh}',
                                              style: const TextStyle(
                                                  fontWeight: FontWeight.w600)),
                                          Text([sub.hint, sub.shortcut]
                                              .where((s) => s.isNotEmpty)
                                              .join(' · ')),
                                        ])),
                              Wrap(children: [
                                StudioAction(
                                    t('固定', 'Pin'),
                                    Icons.push_pin_outlined,
                                    () => h.toggle(h.pinned, cmd.id),
                                    selected: h.pinned.contains(cmd.id)),
                                StudioAction(
                                    t('收藏', 'Favorite'),
                                    Icons.star_outline,
                                    () => h.toggle(h.favorites, cmd.id),
                                    selected: h.favorites.contains(cmd.id)),
                              ])
                            ])),
                    actions: [
                      TextButton(
                          onPressed: () => Navigator.pop(ctx),
                          child: Text(t('返回', 'Back'))),
                      FilledButton(
                          onPressed: issue != null
                              ? null
                              : () => Navigator.pop(ctx, true),
                          child: Text(t('打开', 'Open')))
                    ])));
    if (mounted && result == true) Navigator.pop(context, cmd.id);
  }
}
