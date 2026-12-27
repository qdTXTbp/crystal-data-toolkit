import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../api.dart';
import 'learning_experiments.dart';
import 'lesson_models.dart';

const learningPath = '/api/desktop/learning';

class LearningCenter extends StatefulWidget {
  const LearningCenter(
      {super.key,
      required this.api,
      required this.launch,
      required this.legacy,
      this.track,
      this.manual = false});
  final String? track;
  final Api api;
  final bool manual;
  final Future<void> Function(Map lab) launch;
  final Future<void> Function() legacy;
  @override
  State<LearningCenter> createState() => _LearningCenterState();
}

class _LearningCenterState extends State<LearningCenter> {
  late bool manual = widget.manual;
  final search = TextEditingController();
  final left = ScrollController(), right = ScrollController();
  final question = GlobalKey();
  List lessons = [], chapters = [];
  Map progress = {};
  int current = 0, article = 0;
  bool busy = false, showIndex = false;
  String? error;
  String term = '';
  int? picked;
  Map? feedback;
  int get finished => lessons.where((lab) => passed(lab)).length;
  bool passed(Map lab) => progress[lab['key']]?['passed'] == 1;
  bool practiced(Map lab) => progress[lab['key']]?['result'] != null;
  Future<dynamic> request(String action,
          [Map<String, dynamic> options = const {}]) =>
      widget.api.postJson(learningPath, {'action': action, ...options});
  @override
  void initState() {
    super.initState();
    work(() => reload(first: true));
  }

  @override
  void dispose() {
    search.dispose();
    left.dispose();
    right.dispose();
    super.dispose();
  }

  Future<void> work(Future<void> Function() run) async {
    if (busy) return;
    setState(() {
      busy = true;
      error = null;
    });
    try {
      await run();
    } catch (e) {
      error = e.toString();
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> reload({bool first = false}) async {
    final data = await request('catalog');
    if (!mounted) return;
    lessons = data['lessons'];
    chapters = data['chapters'];
    progress = data['progress'];
    if (first) {
      bool relevant(Map l) =>
          widget.track == null || l["track"] == widget.track;
      final started = lessons
          .where((l) => relevant(l) && !passed(l) && progress[l['key']] != null)
          .toList()
        ..sort((a, b) => progress[b['key']]['updated']
            .compareTo(progress[a['key']]['updated']));
      current = started.isNotEmpty
          ? lessons.indexOf(started.first)
          : lessons.indexWhere((l) => relevant(l) && !passed(l));
      if (current < 0) current = lessons.indexWhere((l) => relevant(l));
      if (current < 0) current = 0;
    }
  }

  void choose(int i, bool isManual, {bool clear = false}) {
    if (busy) return;
    setState(() {
      manual = isManual;
      if (manual) {
        article = i;
      } else {
        current = i;
      }
      showIndex = false;
      error = null;
      picked = null;
      feedback = null;
      if (clear) {
        term = '';
        search.clear();
      }
    });
    if (right.hasClients) right.jumpTo(0);
    if (clear && left.hasClients) left.jumpTo(0);
  }

  Future<void> launch(Map lab) async {
    final state = await request('start', {'lesson': lab['key']});
    if (!mounted) return;
    await widget.launch({...lab, 'state': state});
    if (!mounted) return;
    await reload();
    if (!mounted) return;
    picked = null;
    feedback = null;
    if (practiced(lab)) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && question.currentContext != null)
          Scrollable.ensureVisible(question.currentContext!,
              duration: const Duration(milliseconds: 280), alignment: .2);
      });
    }
  }

  Future<void> answer(Map lab, int index) async {
    final data =
        await request('answer', {'lesson': lab['key'], 'answer': index});
    if (!mounted) return;
    picked = index;
    feedback = data;
    if (data['passed'] == true) await reload();
  }

  Future<void> export() async {
    final output = await request('export');
    if (!mounted) return;
    await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
                title: const Text('已保存离线学习资料'),
                content: SelectableText(
                    '用浏览器打开可查阅、答题、打印或另存为 PDF。\n${output["path"]}'),
                actions: [
                  TextButton(
                      onPressed: () => Clipboard.setData(
                          ClipboardData(text: output['path'])),
                      child: const Text('复制路径')),
                  FilledButton(
                      onPressed: () => Navigator.pop(ctx),
                      child: const Text('完成'))
                ]));
  }

  Widget navigation() {
    final items = manual ? chapters : lessons;
    final matches = items
        .asMap()
        .entries
        .where((e) => e.value.values.join(' ').toLowerCase().contains(term))
        .toList();
    final colors = Theme.of(context).colorScheme;
    String? group;
    final tiles = <Widget>[];
    for (final e in matches) {
      final item = e.value as Map;
      if (!manual && group != item['track']) {
        group = item['track'];
        final all = lessons.where((v) => v['track'] == group);
        tiles.add(Padding(
            padding: const EdgeInsets.fromLTRB(12, 14, 12, 5),
            child: Text(
                '$group　${all.where((v) => passed(v)).length}/${all.length}',
                style: TextStyle(
                    fontWeight: FontWeight.bold, color: colors.primary))));
      }
      final chosen = e.key == (manual ? article : current);
      tiles.add(ListTile(
          dense: true,
          selected: chosen,
          selectedTileColor: colors.secondaryContainer,
          selectedColor: colors.onSecondaryContainer,
          shape:
              RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
          contentPadding: const EdgeInsets.symmetric(horizontal: 10),
          minLeadingWidth: 18,
          horizontalTitleGap: 8,
          leading: !manual && passed(item)
              ? Icon(Icons.check_circle, size: 20, color: colors.primary)
              : Text((e.key + 1).toString().padLeft(2, '0')),
          title: Text(item['title'],
              style: TextStyle(
                  fontWeight: chosen ? FontWeight.w700 : FontWeight.w500)),
          subtitle: manual
              ? null
              : Text(
                  '${item["minutes"]} 分钟 · ${passed(item) ? "已掌握" : practiced(item) ? "待答题" : progress[item["key"]] != null ? "继续实操" : "未开始"}'),
          onTap: busy ? null : () => choose(e.key, manual)));
    }
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      TextField(
          controller: search,
          enabled: !busy,
          decoration: InputDecoration(
              prefixIcon: const Icon(Icons.search),
              hintText: manual ? '搜索全文、参数或单位' : '搜索任务或知识点',
              suffixIcon: term.isEmpty
                  ? null
                  : IconButton(
                      icon: const Icon(Icons.clear),
                      onPressed: () {
                        search.clear();
                        setState(() => term = '');
                      })),
          onChanged: (v) => setState(() => term = v.trim().toLowerCase()),
          onSubmitted: (_) {
            if (matches.isNotEmpty) choose(matches.first.key, manual);
          }),
      const SizedBox(height: 8),
      if (matches.isEmpty)
        const Padding(
            padding: EdgeInsets.all(16),
            child: Text('没有找到匹配内容。试试“峰”“角度”或“导出”。')),
      Expanded(
          child: Scrollbar(
              controller: left,
              child: ListView(controller: left, children: tiles))),
      if (manual)
        TextButton.icon(
            onPressed: busy ? null : widget.legacy,
            icon: const Icon(Icons.library_books_outlined),
            label: const Text('经典工具完整说明书'))
    ]);
  }

  Widget chapter() {
    final c = chapters[article];
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text('使用说明书　/　${article + 1}  共 ${chapters.length} 章'),
      const SizedBox(height: 8),
      SelectableText(c['title'],
          style: Theme.of(context).textTheme.headlineSmall),
      const SizedBox(height: 10),
      Card.filled(
          child: Padding(
              padding: const EdgeInsets.all(16),
              child: SelectableText(c['entry']))),
      for (final part in c['topics']) ...[
        const SizedBox(height: 20),
        Text(part['title'],
            style: Theme.of(context)
                .textTheme
                .titleMedium
                ?.copyWith(fontWeight: FontWeight.bold)),
        const SizedBox(height: 6),
        SelectableText(part['text'],
            style: const TextStyle(height: 1.7, fontSize: 15))
      ],
      const SizedBox(height: 20),
      Wrap(spacing: 8, runSpacing: 8, children: [
        for (int i = 0; i < lessons.length; i++)
          if (lessons[i]['chapter'] == c['key'])
            ActionChip(
                avatar: const Icon(Icons.school_outlined),
                label: Text(lessons[i]['title']),
                onPressed: () => choose(i, false, clear: true))
      ]),
      const Divider(height: 32),
      Wrap(children: [
        if (article > 0)
          TextButton(
              onPressed: () => choose(article - 1, true),
              child: const Text('上一章')),
        if (article + 1 < chapters.length)
          TextButton(
              onPressed: () => choose(article + 1, true),
              child: Text('下一章 · ${chapters[article + 1]["title"]}'))
      ])
    ]);
  }

  Widget task() {
    final lab = lessons[current];
    final colors = Theme.of(context).colorScheme;
    final done = passed(lab), has = practiced(lab);
    final target = chapters.indexWhere((c) => c['key'] == lab['chapter']);
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Container(
          width: double.infinity,
          padding: const EdgeInsets.all(20),
          decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(16),
              gradient: LinearGradient(
                  colors: [colors.primary, colors.secondary])),
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(
                '第 ${current + 1} 课　/　${lab["track"]}　·　约 ${lab["minutes"]} 分钟',
                style: TextStyle(
                    color: colors.onPrimary, fontWeight: FontWeight.bold)),
            const SizedBox(height: 8),
            Text(lab['title'],
                style: TextStyle(
                    color: colors.onPrimary,
                    fontSize: 23,
                    fontWeight: FontWeight.w700)),
            const SizedBox(height: 8),
            Text(lab['mission'],
                style: TextStyle(color: colors.onPrimary, height: 1.5)),
          ])),
      if (done)
        ListTile(
            contentPadding: EdgeInsets.zero,
            leading: Icon(Icons.workspace_premium, color: colors.primary),
            title: Text(finished == lessons.length
                ? '已完成全部课程 · 可随时重练'
                : '本课已掌握 · 复习不会清除进度')),
      const SizedBox(height: 14),
      if (const {'twins', 'ticks', 'spread'}.contains(lab['key']))
        LearningExperiment(key: ValueKey(lab['key']), kind: lab['kind'])
      else
        LessonModel(key: ValueKey(lab['key']), lesson: lab['key']),
      const SizedBox(height: 14),
      Text('跟着做', style: Theme.of(context).textTheme.titleLarge),
      for (final e in (lab['steps'] as List).asMap().entries)
        Padding(
            padding: const EdgeInsets.only(top: 12),
            child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              CircleAvatar(
                  radius: 12,
                  backgroundColor: colors.secondaryContainer,
                  child: Text('${e.key + 1}',
                      style: TextStyle(
                          color: colors.onSecondaryContainer, fontSize: 13))),
              const SizedBox(width: 12),
              Expanded(
                  child: SelectableText(e.value,
                      style: const TextStyle(height: 1.55)))
            ])),
      const SizedBox(height: 14),
      Text('检查目标　${lab["goal"]}',
          style: TextStyle(color: colors.primary, fontWeight: FontWeight.w600)),
      const SizedBox(height: 8),
      Wrap(spacing: 8, runSpacing: 6, children: [
        FilledButton.icon(
            onPressed: busy ? null : () => work(() => launch(lab)),
            icon: const Icon(Icons.play_arrow),
            label: Text(has
                ? '回看结果与重练'
                : progress[lab['key']] != null
                    ? '继续实操'
                    : '进入实操')),
        OutlinedButton.icon(
            onPressed: busy ? null : () => choose(target, true, clear: true),
            icon: const Icon(Icons.menu_book),
            label: const Text('查阅本课手册'))
      ]),
      const SizedBox(height: 8),
      const Text('使用本机合成数据。首次进入会创建或复用教学样品，练习产生的版本会保留。',
          style: TextStyle(fontSize: 12)),
      const Divider(height: 30),
      Text('知识挑战',
          key: question, style: Theme.of(context).textTheme.titleLarge),
      const SizedBox(height: 8),
      Text(lab['question'],
          style: const TextStyle(fontWeight: FontWeight.bold)),
      if (!has) const Text('实操检查通过后即可答题。'),
      for (int i = 0; i < lab['answers'].length; i++)
        Card(
            clipBehavior: Clip.antiAlias,
            child: ListTile(
                enabled: has && !busy,
                onTap: has && !busy ? () => work(() => answer(lab, i)) : null,
                leading: Text('ABC'[i]),
                title: Text(lab['answers'][i]),
                trailing: picked == i
                    ? Icon(
                        feedback?['ok'] == true
                            ? Icons.check_circle
                            : Icons.refresh,
                        color: feedback?['ok'] == true
                            ? colors.primary
                            : colors.error)
                    : null)),
      if (feedback != null)
        Semantics(
            liveRegion: true,
            child: Card.filled(
                child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Text(
                        '${feedback!["ok"] ? "答对了" : "再试一次"}　${feedback!["feedback"]}',
                        style: const TextStyle(height: 1.55))))),
      const SizedBox(height: 10),
      if (current + 1 < lessons.length)
        Align(
            alignment: Alignment.centerRight,
            child: FilledButton.tonalIcon(
                onPressed:
                    busy ? null : () => choose(current + 1, false, clear: true),
                icon: const Icon(Icons.arrow_forward),
                label: Text('下一课 · ${lessons[current + 1]["title"]}')))
    ]);
  }

  @override
  Widget build(BuildContext context) => Dialog(
      insetPadding: const EdgeInsets.all(14),
      child: SizedBox(
          width: 1160,
          height: 830,
          child: Padding(
              padding: const EdgeInsets.all(16),
              child: LayoutBuilder(builder: (context, box) {
                final compact = box.maxWidth < 760;
                return Column(children: [
                  Row(children: [
                    if (compact)
                      IconButton(
                          onPressed: () =>
                              setState(() => showIndex = !showIndex),
                          tooltip: showIndex ? '返回正文' : '打开目录',
                          icon:
                              Icon(showIndex ? Icons.arrow_back : Icons.list)),
                    if (!compact) ...[
                      const Icon(Icons.school_outlined),
                      const SizedBox(width: 8),
                      Text('学习中心',
                          style: Theme.of(context).textTheme.titleLarge),
                      const SizedBox(width: 18)
                    ],
                    Expanded(
                        child: Wrap(spacing: 8, children: [
                      ChoiceChip(
                          label: const Text('实操课程'),
                          selected: !manual,
                          onSelected: busy
                              ? null
                              : (_) => choose(current, false, clear: true)),
                      ChoiceChip(
                          label: const Text('使用说明书'),
                          selected: manual,
                          onSelected: busy
                              ? null
                              : (_) => choose(article, true, clear: true))
                    ])),
                    IconButton(
                        tooltip: '保存离线手册与课程',
                        onPressed: busy ? null : () => work(export),
                        icon: const Icon(Icons.download_outlined)),
                    IconButton(
                        tooltip: '关闭学习中心',
                        onPressed: () => Navigator.pop(context),
                        icon: const Icon(Icons.close))
                  ]),
                  const SizedBox(height: 8),
                  Row(children: [
                    Text('已掌握 $finished / ${lessons.length}'),
                    const SizedBox(width: 14),
                    Expanded(
                        child: LinearProgressIndicator(
                            value: busy
                                ? null
                                : finished /
                                    (lessons.isEmpty ? 1 : lessons.length))),
                    if (!compact)
                      TextButton.icon(
                          onPressed: busy ? null : () => work(export),
                          icon: const Icon(Icons.offline_pin_outlined),
                          label: const Text('保存离线版'))
                  ]),
                  if (error != null)
                    Row(children: [
                      Expanded(
                          child: Text(error!,
                              maxLines: 3,
                              overflow: TextOverflow.ellipsis,
                              style: TextStyle(
                                  color: Theme.of(context).colorScheme.error))),
                      TextButton(
                          onPressed: () => work(() => reload(first: true)),
                          child: const Text('重试'))
                    ]),
                  const Divider(),
                  if (lessons.isNotEmpty)
                    Expanded(
                        child: Row(children: [
                      if (!compact || showIndex)
                        SizedBox(
                            width: compact ? box.maxWidth : 278,
                            child: navigation()),
                      if (!compact) const VerticalDivider(width: 30),
                      if (!compact || !showIndex)
                        Expanded(
                            child: Scrollbar(
                                controller: right,
                                child: SingleChildScrollView(
                                    controller: right,
                                    padding: const EdgeInsets.only(
                                        right: 14, bottom: 24),
                                    child: manual ? chapter() : task())))
                    ]))
                ]);
              }))));
}

class LearningWelcome extends StatelessWidget {
  const LearningWelcome({super.key, required this.open, required this.manual});
  final ValueChanged<String?> open;
  final VoidCallback manual;
  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 620),
        child: Card.outlined(
            margin: const EdgeInsets.symmetric(horizontal: 18),
            child: Padding(
                padding: const EdgeInsets.all(20),
                child: Column(children: [
                  Icon(Icons.school_outlined, size: 32, color: colors.primary),
                  const SizedBox(height: 8),
                  Text('新手引导 · 选一条学习路线',
                      textAlign: TextAlign.center,
                      style: Theme.of(context).textTheme.titleLarge),
                  const SizedBox(height: 8),
                  const Text('无需准备文件。先用合成数据试一试，再到工作台保存结果。',
                      textAlign: TextAlign.center),
                  const SizedBox(height: 14),
                  Wrap(
                      alignment: WrapAlignment.center,
                      spacing: 8,
                      runSpacing: 8,
                      children: [
                        for (final (track, icon, title) in const [
                          ('入门', Icons.flag_outlined, '入门 · 找到双峰'),
                          ('光谱', Icons.show_chart, '光谱 · 基线与拟合'),
                          ('晶体与衍射', Icons.view_in_ar_outlined, '晶体 · 读懂 CIF'),
                          ('宝石与报告', Icons.diamond_outlined, '宝石 · 记录与统计'),
                          ('工作流', Icons.account_tree_outlined, '工作流 · 连接基线校正与寻峰')
                        ])
                          OutlinedButton.icon(
                              onPressed: () => open(track),
                              icon: Icon(icon, size: 18),
                              label: Text(title))
                      ]),
                  const SizedBox(height: 14),
                  Wrap(
                      alignment: WrapAlignment.center,
                      spacing: 8,
                      runSpacing: 8,
                      children: [
                        FilledButton.icon(
                            onPressed: () => open(null),
                            icon: const Icon(Icons.school_outlined),
                            label: const Text('学习中心 · 互动课程')),
                        TextButton.icon(
                            onPressed: manual,
                            icon: const Icon(Icons.menu_book_outlined),
                            label: const Text('查阅说明书'))
                      ])
                ]))));
  }
}
