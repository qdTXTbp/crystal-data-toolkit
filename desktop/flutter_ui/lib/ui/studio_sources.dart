import 'package:flutter/material.dart';
import 'batch_review.dart' show batchOperation;
import 'command_registry.dart';
import 'studio_controls.dart';
import 'studio_hub.dart';
import 'sample_browser.dart' show pointOf, runOf;

class StudioSources extends StatefulWidget {
  const StudioSources(
      {super.key,
      required this.hub,
      required this.samples,
      required this.selected,
      required this.active,
      required this.record,
      required this.assets,
      required this.records,
      required this.checked,
      required this.busy,
      required this.operationNames,
      required this.pickProject,
      required this.pickSource,
      required this.pickResult,
      required this.check,
      required this.pinned,
      required this.popMenu,
      required this.reviewChecks});
  final StudioHub hub;
  final List samples, records;
  final List<Map<String, dynamic>> assets;
  final Set<String> checked;
  final String? selected, active, record, pinned;
  final Map<String, String> operationNames;
  final bool busy;
  final ValueChanged<String> pickProject, pickSource, pickResult, check;
  final void Function(Map asset, Offset global) popMenu;
  final VoidCallback reviewChecks;
  @override
  State<StudioSources> createState() => _SourcesState();
}

IconData sourceIcon(String? kind) => switch (kind) {
      'xrd' => Icons.stacked_line_chart,
      'structure' || 'gsas_cif' => Icons.view_in_ar_outlined,
      'table' => Icons.grid_on_outlined,
      'gem' => Icons.photo_outlined,
      _ => Icons.show_chart_rounded
    };
String shortId(Object? value) {
  final s = value?.toString() ?? '';
  return s.length > 8 ? s.substring(0, 8) : s;
}

// A stored operation is not always the ID of the command that created it.
// In particular, 'compare' is XRD here and gem comparison in the command menu.
final _resultLabels = {
  for (final command in commandRegistry) command.id: command.en,
  'compare': 'XRD comparison',
  'difference': 'XRD difference',
  'multiphase': 'Multiphase XRD',
  'spectrum_window': 'Spectrum interval statistics',
  'extension': 'Extension analysis',
  'peak_match': 'Peak matching',
  'contrast': 'Sample comparison and statistics',
  'gem': 'Gem observation',
  'gem_report': 'Gem comparison',
  'colorimetry': 'Colorimetry',
  'microscopy': 'Microscopy',
  'quantitation': 'Quantitation',
  'vendor_comparison': 'Vendor result comparison',
  'spectral_stats': 'Spectral statistics',
};

String resultOperationLabel(Object? op, Map<String, String> names, bool en) {
  if (!en) return names[op] ?? batchOperation(op, false);
  final label = batchOperation(op, true);
  return label == op ? _resultLabels[op] ?? label : label;
}

String resultSearchTerms(Map row, Map<String, String> names) {
  final op = row['operation'];
  final version = row['params']?['provenance']?['version'];
  return [
    row['id'],
    for (final name in {
      op,
      resultOperationLabel(op, names, false),
      resultOperationLabel(op, names, true),
      if (_resultLabels.containsKey(op)) _resultLabels[op]
    })
      version == null ? name : '${name} v$version',
  ].join(' ');
}

class _SourcesState extends State<StudioSources> {
  final search = TextEditingController();
  String query = '';
  bool favorites = false;
  bool allSamples = false;
  final closed = <String>{};
  final openedFiles = <String>{};
  StudioHub get h => widget.hub;
  String t(String zh, String en) => h.tr(zh, en);
  @override
  void dispose() {
    search.dispose();
    super.dispose();
  }

  @override
  void didUpdateWidget(StudioSources old) {
    super.didUpdateWidget(old);
    if (old.selected != widget.selected) {
      closed.clear();
      openedFiles.clear();
      allSamples = false;
      query = '';
      search.clear();
      favorites = false;
    }
    if (widget.active != old.active || widget.record != old.record)
      closed.remove('file:${widget.active}');
  }

  bool match(Object? item) =>
      query.isEmpty || item.toString().toLowerCase().contains(query);
  Widget entry(
      {required String title,
      required IconData icon,
      required String token,
      required VoidCallback pick,
      bool active = false,
      String? line,
      Widget? before,
      Widget? trailing,
      int depth = 0,
      void Function(TapUpDetails)? menu}) {
    final colors = Theme.of(context).colorScheme;
    return Padding(
        padding: EdgeInsets.only(left: depth * 9.0, bottom: 2),
        child: Material(
            color: active ? colors.primaryContainer : colors.surface,
            borderRadius: BorderRadius.circular(6),
            child: InkWell(
                onTap: widget.busy ? null : pick,
                key: ValueKey('sample-$token'),
                onSecondaryTapUp: widget.busy ? null : menu,
                borderRadius: BorderRadius.circular(6),
                child: Semantics(
                    selected: active,
                    child: Padding(
                        padding: const EdgeInsets.fromLTRB(4, 5, 2, 5),
                        child: Row(children: [
                          if (before != null) before,
                          Icon(icon,
                              color: active
                                  ? colors.primary
                                  : colors.onSurfaceVariant,
                              size: 17),
                          const SizedBox(width: 6),
                          Expanded(
                              child: Tooltip(
                                  message: [title, if (line != null) line]
                                      .join('\n'),
                                  child: Column(
                                      crossAxisAlignment:
                                          CrossAxisAlignment.start,
                                      children: [
                                        Text(title,
                                            style: TextStyle(
                                                fontSize: 13,
                                                fontWeight: active
                                                    ? FontWeight.w700
                                                    : FontWeight.w500,
                                                color: active
                                                    ? colors.onPrimaryContainer
                                                    : colors.onSurface),
                                            maxLines: 1,
                                            overflow: TextOverflow.ellipsis),
                                        if (line != null)
                                          Text(line,
                                              style: TextStyle(
                                                  fontSize: 12,
                                                  color:
                                                      colors.onSurfaceVariant),
                                              maxLines: 1,
                                              overflow: TextOverflow.ellipsis)
                                      ]))),
                          if (trailing != null) trailing,
                        ]))))));
  }

  Widget tiny(String label, IconData icon, VoidCallback press) => IconButton(
      tooltip: label,
      icon: Icon(icon, size: 16),
      onPressed: press,
      padding: EdgeInsets.zero,
      constraints: const BoxConstraints(minWidth: 26, minHeight: 27),
      visualDensity: VisualDensity.compact,
      style: IconButton.styleFrom(
          tapTargetSize: MaterialTapTargetSize.shrinkWrap));
  Widget star(String key) => tiny(
      t('标星', 'Star'),
      h.stars.contains(key) ? Icons.star : Icons.star_outline,
      () => h.toggle(h.stars, key));
  Widget fold(String token) => tiny(
      closed.contains(token) ? t('展开', 'Expand') : t('折叠', 'Collapse'),
      closed.contains(token) ? Icons.chevron_right : Icons.expand_more,
      () => setState(() {
            if (!closed.remove(token)) closed.add(token);
          }));
  bool _showsResults(String key) =>
      !closed.contains('file:$key') &&
      (key == widget.active || openedFiles.contains(key) || query.isNotEmpty);
  Widget _fileFold(String key) {
    final expanded = _showsResults(key);
    return tiny(
        expanded
            ? t('折叠版本', 'Collapse versions')
            : t('展开版本', 'Expand versions'),
        expanded ? Icons.expand_more : Icons.chevron_right,
        () => setState(() {
              if (expanded) {
                closed.add('file:$key');
                openedFiles.remove(key);
              } else {
                closed.remove('file:$key');
                openedFiles.add(key);
              }
            }));
  }

  @override
  Widget build(BuildContext context) {
    final list = widget.samples.whereType<Map>().toList();
    final files = widget.assets;
    final items = <Widget>[];
    final byFile = <String, List<Map>>{};
    for (final it in widget.records.whereType<Map>()) {
      (byFile[it['asset']] ??= []).add(it);
    }
    final current = widget.selected;
    final samples = [
      ...list.where((p) => p['id'] == current),
      ...list.where((p) => p['id'] != current && h.stars.contains(p['id'])),
      ...list.where((p) => p['id'] != current && !h.stars.contains(p['id']))
    ];
    final total = samples.length;
    if (total > 1) {
      items.add(Row(children: [
        Expanded(
            child: StudioAction(
                t('切换样品', 'Switch sample') + ' · $total',
                Icons.unfold_more,
                () => setState(() => allSamples = !allSamples),
                selected: allSamples)),
        tiny(
            t('仅看标星', 'Starred only'),
            favorites ? Icons.star : Icons.star_border,
            () => setState(() => favorites = !favorites))
      ]));
    }
    for (final sample in samples) {
      final project = sample['id'] as String;
      final chosen = project == current;
      if (!chosen &&
          (!allSamples && query.isEmpty && !favorites ||
              !match(sample['name']) && !match(project) ||
              favorites && !h.stars.contains(project))) continue;
      items.add(entry(
          title: sample['name'] ?? project,
          icon: Icons.science_outlined,
          active: chosen,
          line: chosen
              ? '${files.length} ${t('份原件', 'files')} · ${widget.records.length} ${t('项结果', 'results')}'
              : shortId(project),
          token: 'project-$project',
          pick: () => chosen
              ? setState(() {
                  if (!closed.remove(project)) closed.add(project);
                })
              : widget.pickProject(project),
          trailing: star(project),
          before: chosen ? fold(project) : null));
      if (!chosen || closed.contains(project) || (allSamples && query.isEmpty))
        continue;
      for (final asset in files) {
        final key = asset['id'] as String;
        final mark = '$project/$key';
        final active = widget.active == key;
        if (favorites && !h.stars.contains(mark) && !h.stars.contains(project))
          continue;
        final rows = byFile[key] ?? [];
        String markLabel(String text) =>
            text == '未标注' ? t('未标注', 'Unspecified') : text;
        final info =
            '${markLabel(pointOf(asset))} / ${markLabel(runOf(asset))} · ${shortId(key)}';
        final fileMatch = match(asset['name']) ||
            match(key) ||
            match(info) ||
            match(asset['kind']) ||
            match(sample['name']);
        final found = rows
            .where((r) =>
                fileMatch || match(resultSearchTerms(r, widget.operationNames)))
            .toList();
        if (!fileMatch && found.isEmpty) continue;
        final checked = widget.checked.contains(key);
        items.add(entry(
            token: 'source-$key',
            title: asset['name'] ?? key,
            line: widget.pinned == key ? '${t('固定', 'Pinned')} · $info' : info,
            before: tiny(t('加入或移出批量集合', 'Toggle batch membership'),
                checked ? Icons.check_box : Icons.check_box_outline_blank, () {
              if (!widget.busy) widget.check(key);
            }),
            trailing: Row(
                mainAxisSize: MainAxisSize.min,
                children: [star(mark), if (found.isNotEmpty) _fileFold(key)]),
            icon: sourceIcon(asset['kind']),
            active: active && widget.record == null,
            depth: 1,
            pick: () => widget.pickSource(key),
            menu: (e) => widget.popMenu(asset, e.globalPosition)));
        if (!_showsResults(key)) continue;
        for (final row in found) {
          final version = row['params']?['provenance']?['version'];
          final label = resultOperationLabel(
              row['operation'], widget.operationNames, h.en);
          items.add(entry(
              token: 'result-${row['id']}',
              icon: widget.pinned == row['id']
                  ? Icons.push_pin_outlined
                  : Icons.task_alt,
              active: widget.record == row['id'],
              depth: 3,
              title: '$label  v${version ?? "?"}',
              line: shortId(row['id']),
              pick: () => widget.pickResult(row['id'])));
        }
      }
    }
    return Column(children: [
      Row(children: [
        Expanded(
            child: TextField(
                controller: search,
                onChanged: (v) => setState(() {
                      query = v.toLowerCase().trim();
                      if (query.isNotEmpty) closed.clear();
                    }),
                style: const TextStyle(fontSize: 13),
                decoration: InputDecoration(
                    hintText: t('样品、文件、结果', 'Samples, files, results'),
                    prefixIcon: const Icon(Icons.search, size: 17),
                    isDense: true,
                    prefixIconConstraints:
                        const BoxConstraints(minWidth: 30, minHeight: 32),
                    suffixIcon: query.isEmpty
                        ? null
                        : tiny(t('清除', 'Clear'), Icons.close, () {
                            search.clear();
                            setState(() => query = '');
                          }),
                    contentPadding: const EdgeInsets.symmetric(
                        vertical: 7, horizontal: 6)))),
        tiny(t('新建样品', 'New sample'), Icons.add_box_outlined,
            () => h.run('sample.new')),
      ]),
      if (widget.checked.isNotEmpty)
        StudioAction(
            t('核对批量集合', 'Review batch') + ' · ${widget.checked.length}',
            Icons.checklist,
            widget.reviewChecks,
            selected: true),
      Expanded(
          child: items.isEmpty
              ? Center(
                  child: Padding(
                      padding: const EdgeInsets.all(12),
                      child: Text(
                          query.isEmpty && !favorites
                              ? t('暂无样品。打开数据或拖入文件开始。',
                                  'No samples yet. Open or drop a data file to begin.')
                              : t('没有匹配项', 'No matches'),
                          textAlign: TextAlign.center,
                          style: TextStyle(
                              color: Theme.of(context)
                                  .colorScheme
                                  .onSurfaceVariant))))
              : ListView.builder(
                  padding: const EdgeInsets.only(top: 5),
                  itemCount: items.length,
                  itemBuilder: (_, i) => items[i])),
    ]);
  }
}

class StudioWelcome extends StatelessWidget {
  const StudioWelcome(
      {super.key,
      required this.hub,
      required this.hasSample,
      required this.resume});
  final StudioHub hub;
  final bool hasSample;
  final VoidCallback resume;
  @override
  Widget build(BuildContext context) {
    final h = hub;
    final c = Theme.of(context).colorScheme;
    String t(String zh, String en) => h.tr(zh, en);
    return Material(
        color: c.surface,
        child: Center(
            child: SingleChildScrollView(
                padding: const EdgeInsets.all(18),
                child: ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: 720),
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(children: [
                            Container(
                                width: 50,
                                height: 50,
                                padding: const EdgeInsets.all(3),
                                decoration: BoxDecoration(
                                    color: Colors.white,
                                    borderRadius: BorderRadius.circular(12)),
                                child: Image.asset('assets/logo.png',
                                    key: const Key('workspace-logo'))),
                            const SizedBox(width: 14),
                            Expanded(
                                child: Column(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                  Text(
                                      hasSample
                                          ? t('打开样品数据', 'Open sample data')
                                          : t('开始研究', 'Start a study'),
                                      style: const TextStyle(
                                          fontSize: 21,
                                          fontWeight: FontWeight.w700)),
                                  Text(
                                      t('原件只读。预览后应用到草稿，归档时保存新版本。',
                                          'Sources stay read-only. Preview, apply to a draft, then archive a new version.'),
                                      style: TextStyle(
                                          fontSize: 13,
                                          color: c.onSurfaceVariant)),
                                ]))
                          ]),
                          const SizedBox(height: 19),
                          LayoutBuilder(builder: (context, box) {
                            final w = box.maxWidth > 550
                                ? (box.maxWidth - 12) / 2
                                : box.maxWidth;
                            return Wrap(spacing: 12, runSpacing: 12, children: [
                              for (final (key, icon, title, hint, action) in [
                                (
                                  'open',
                                  Icons.note_add_outlined,
                                  hasSample
                                      ? t('导入本样品', 'Import to sample')
                                      : t('打开数据', 'Open data'),
                                  t('光谱、表格、CIF 或衍射数据',
                                      'Spectra, sheets, CIF or diffraction'),
                                  () =>
                                      h.run(hasSample ? 'import' : 'quick.add')
                                ),
                                (
                                  'create',
                                  Icons.create_new_folder_outlined,
                                  t('新建或打开样品', 'New or open sample'),
                                  t('关联不同测点、实验和分析结果',
                                      'Connect points, experiments and results'),
                                  () => h.run(hasSample
                                      ? 'sample.resume'
                                      : 'sample.new')
                                ),
                                (
                                  'demo',
                                  Icons.multiline_chart,
                                  t('打开拉曼示例', 'Open Raman example'),
                                  t('30 秒看图 · 5 分钟完成峰表',
                                      '30 s to view · 5 min to a peak table'),
                                  () => h.run('example.raman')
                                ),
                                (
                                  'resume',
                                  Icons.restore,
                                  t('恢复上次工作', 'Resume your work'),
                                  t('文档、草稿和独立备份',
                                      'Documents, drafts and backups'),
                                  resume
                                ),
                              ])
                                SizedBox(
                                    width: w,
                                    child: Material(
                                        color: key == 'open'
                                            ? c.primaryContainer
                                            : c.surfaceContainer,
                                        shape: RoundedRectangleBorder(
                                            borderRadius:
                                                BorderRadius.circular(12),
                                            side: BorderSide(
                                                color: c.outlineVariant)),
                                        child: InkWell(
                                            key: ValueKey('start-$key'),
                                            borderRadius:
                                                BorderRadius.circular(12),
                                            onTap: action,
                                            child: Padding(
                                                padding:
                                                    const EdgeInsets.all(16),
                                                child: Row(children: [
                                                  Icon(icon,
                                                      color: c.primary,
                                                      size: 25),
                                                  const SizedBox(width: 12),
                                                  Expanded(
                                                      child: Column(
                                                          crossAxisAlignment:
                                                              CrossAxisAlignment
                                                                  .start,
                                                          children: [
                                                        Text(title,
                                                            style: const TextStyle(
                                                                fontSize: 15,
                                                                fontWeight:
                                                                    FontWeight
                                                                        .w700)),
                                                        const SizedBox(
                                                            height: 4),
                                                        Text(hint,
                                                            style: TextStyle(
                                                                color: c
                                                                    .onSurfaceVariant,
                                                                fontSize: 13))
                                                      ])),
                                                  Icon(Icons.arrow_forward_ios,
                                                      color: c.primary,
                                                      size: 14)
                                                ])))))
                            ]);
                          }),
                          const SizedBox(height: 14),
                          Wrap(spacing: 8, children: [
                            for (final (key, icon) in [
                              ('example.xrd', Icons.view_in_ar_outlined),
                              ('example.gem', Icons.diamond_outlined),
                              ('learn', Icons.school_outlined)
                            ])
                              StudioAction(commandById(key).label(h.en), icon,
                                  () => h.run(key))
                          ])
                        ])))));
  }
}
