import 'dart:async';
import 'dart:io';

import 'package:flutter/material.dart';

import '../api.dart';
import 'print_proof.dart';
import 'studio_controls.dart';
import 'tool_session.dart';

/// A draft is a list of frozen result identities, not a "latest result"
/// query. New measurements never enter an existing report automatically.
class StudioReport extends StatefulWidget {
  const StudioReport(
      {super.key,
      required this.api,
      required this.sample,
      required this.english,
      required this.methods,
      this.active,
      this.directory});
  final Api api;
  final Map sample;
  final bool english;
  final String? active;
  final Directory? directory;
  final Map<String, String> methods;
  @override
  State<StudioReport> createState() => _ReportEditor();
}

class _ReportEditor extends State<StudioReport> {
  final page = GlobalKey<ProofFrameState>();
  final title = TextEditingController(), note = TextEditingController();
  late final String project = widget.sample['id'];
  late final List<Map> records = (widget.sample['results'] as List).cast<Map>();
  late final files = {
    for (final a in widget.sample['assets']) a['id']: a['name']
  };
  late final choices = {for (final r in records) r['id'] as String: r};
  late final selected = choices.keys.toSet();
  ToolDraftFile? local;
  Timer? _timer;
  bool figures = true, busy = false, dirty = false;
  String template = 'lab', query = '';
  String? error, draftMessage;
  PrintProof? proof;
  String tr(String zh, String en) => widget.english ? en : zh;
  String identity(Map r) => [
        r['asset'],
        r['operation'],
        r['created'],
        r['params']?['provenance']?['output_sha256'],
        r['params']?['provenance']?['version']
      ].join('/');
  Map<String, dynamic> get spec => {
        'kind': 'report',
        'project': project,
        'results': selected.toList(),
        'options': {
          'template': template,
          'figures': figures,
          'title': title.text.trim(),
          'note': note.text.trim()
        }
      };

  @override
  void initState() {
    super.initState();
    if (widget.directory == null) return;
    final file = ToolDraftFile(
        widget.directory!, ToolWindowKey('report', project, 'sample', 'v1'));
    try {
      final saved = file.open();
      if (saved.isNotEmpty) {
        final savedSpec = saved['spec'];
        final ids = (savedSpec['results'] as List).cast<String>();
        final cfg = savedSpec['options'];
        if (savedSpec['project'] != project ||
            savedSpec['kind'] != 'report' ||
            ids.length != ids.toSet().length ||
            !const {'lab', 'comparison', 'appendix'}
                .contains(cfg['template']) ||
            cfg['figures'] is! bool ||
            cfg['title'] is! String ||
            cfg['note'] is! String ||
            ids.any((id) =>
                choices[id] == null ||
                identity(choices[id]!) != saved['sources'][id])) {
          throw FormatException(tr('草稿的归档版本已改变。保留了旧草稿，本次不会覆盖它。',
              'The stored versions changed. The original draft will not be overwritten.'));
        }
        selected
          ..clear()
          ..addAll(ids);
        figures = cfg['figures'];
        template = cfg['template'];
        title.text = cfg['title'];
        note.text = cfg['note'];
        draftMessage = tr('已恢复上次选择。新增结果需单独勾选。',
            'Draft restored. New results must be selected explicitly.');
      }
      local = file;
    } catch (e) {
      draftMessage = '$e';
    }
  }

  void flush() {
    _timer?.cancel();
    if (!dirty || local == null) return;
    try {
      local!.update({
        'spec': spec,
        'sources': {for (final id in selected) id: identity(choices[id]!)}
      });
      dirty = false;
      draftMessage = tr('本机草稿已暂存', 'Local draft saved');
    } catch (e) {
      draftMessage = tr('草稿未保存，尚未关闭。$e', 'Draft not saved. $e');
    }
  }

  void edit(VoidCallback change) {
    if (busy) return;
    setState(() {
      change();
      proof = null;
      error = null;
      dirty = true;
      if (local != null) draftMessage = tr('正在暂存…', 'Saving draft…');
    });
    _timer?.cancel();
    _timer = Timer(const Duration(milliseconds: 350), () {
      if (mounted) setState(flush);
    });
  }

  @override
  void dispose() {
    flush();
    _timer?.cancel();
    title.dispose();
    note.dispose();
    super.dispose();
  }

  Future<void> close([String? record]) async {
    if (busy) return;
    setState(flush);
    if (dirty) {
      final confirm = await showDialog<bool>(
          context: context,
          builder: (ctx) => AlertDialog(
                  title: Text(tr('报告草稿尚未保存', 'Unsaved report draft')),
                  content: Text(draftMessage ??
                      tr('本次临时草稿只在当前窗口有效。',
                          'Temporary changes are local to this window.')),
                  actions: [
                    TextButton(
                        onPressed: () => Navigator.pop(ctx, false),
                        child: Text(tr('返回编辑', 'Keep editing'))),
                    TextButton(
                        onPressed: () => Navigator.pop(ctx, true),
                        child: Text(tr('放弃并离开', 'Discard and close')))
                  ]));
      if (confirm != true || !mounted) return;
    }
    Navigator.pop(context, record == null ? null : ('record', record));
  }

  Future<void> review() async {
    setState(() {
      busy = true;
      error = null;
      proof = null;
      flush();
    });
    try {
      final checked = await PrintProof.preview(widget.api, spec);
      if (!mounted) return;
      for (final row in checked.rows) {
        final item = choices[row['id']];
        final hash = item?['params']?['provenance']?['output_sha256'];
        if (item == null ||
            item['asset'] != row['asset'] ||
            (hash != null && hash != row['sha256'])) {
          throw FormatException(tr('引用结果已改变，请重新打开报告。',
              'A referenced result changed. Reopen the report.'));
        }
      }
      setState(() => proof = checked);
      page.currentState?.showPage();
    } catch (e) {
      if (mounted) setState(() => error = '$e');
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> export() async {
    final reviewed = proof;
    if (busy || reviewed == null || !reviewed.matches(spec)) return;
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final path = await reviewed.save(context, widget.api, widget.english);
      if (mounted && path != null) Navigator.pop(context, ('file', path));
    } on ExportCancelled {
      // Keep the preview available.
    } catch (e) {
      if (mounted) setState(() => error = '$e');
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  String name(Map r) => proofTitle({
        ...r,
        'version': r['params']?['provenance']?['version'],
        'method': r['operation'],
        'name': widget.methods[r['operation']] ?? r['operation']
      }, widget.english);

  Widget sources() {
    final shown = records
        .where((r) => '${files[r['asset']]} ${name(r)} ${r["id"]}'
            .toLowerCase()
            .contains(query))
        .toList();
    return Padding(
        padding: const EdgeInsets.all(10),
        child: Column(children: [
          StudioHeading(tr('归档版本', 'Archived versions'),
              icon: Icons.inventory_2_outlined),
          TextField(
              decoration: InputDecoration(
                  hintText: tr('原件、方法或编号', 'File, method or ID'),
                  isDense: true),
              onChanged: (v) => setState(() => query = v.toLowerCase().trim())),
          Wrap(children: [
            TextButton(
                onPressed: () => edit(() {
                      selected
                        ..clear()
                        ..addAll(choices.keys);
                    }),
                child: Text(tr('全部', 'All'))),
            if (choices.containsKey(widget.active))
              TextButton(
                  key: const Key('report-active'),
                  onPressed: () => edit(() {
                        selected
                          ..clear()
                          ..add(widget.active!);
                      }),
                  child: Text(tr('仅当前', 'Current only'))),
            TextButton(
                onPressed: selected.isEmpty ? null : () => edit(selected.clear),
                child: Text(tr('清空', 'None')))
          ]),
          Expanded(
              child: ListView.builder(
                  itemCount: shown.length,
                  itemBuilder: (context, i) {
                    final r = shown[i], key = r['id'] as String;
                    return CheckboxListTile(
                        key: ValueKey('report-item-$key'),
                        contentPadding: EdgeInsets.zero,
                        dense: true,
                        title: Text(name(r)),
                        subtitle: Text('${files[r['asset']] ?? r['asset']}',
                            maxLines: 2, overflow: TextOverflow.ellipsis),
                        value: selected.contains(key),
                        onChanged: (v) => edit(() {
                              if (v == true) {
                                selected.add(key);
                              } else {
                                selected.remove(key);
                              }
                            }));
                  }))
        ]));
  }

  Widget settings() => ListView(padding: const EdgeInsets.all(12), children: [
        StudioHeading(tr('报告设置', 'Report settings'), icon: Icons.tune),
        StudioChoice(
            tr('用途', 'Template'),
            template,
            {
              'lab': tr('实验记录', 'Lab record'),
              'comparison': tr('版本对照', 'Compare versions'),
              'appendix': tr('论文附表', 'Manuscript tables')
            },
            (v) => edit(() => template = v)),
        const SizedBox(height: 8),
        TextField(
            controller: title,
            key: const Key('report-title'),
            maxLength: 80,
            decoration:
                InputDecoration(labelText: tr('报告标题', 'Title'), isDense: true),
            onChanged: (_) => edit(() {})),
        TextField(
            controller: note,
            key: const Key('report-note'),
            maxLength: 500,
            decoration: InputDecoration(
                labelText: tr('作者说明', 'Author note'), isDense: true),
            onChanged: (_) => edit(() {})),
        _option(),
        Text(tr('可脱机打开 HTML。可用图件以位图嵌入，矢量稿请通过出版图表导出。',
            'Offline HTML with embedded images. Use Publication to export vector artwork.')),
        const SizedBox(height: 8),
        StudioNotice(
            draftMessage ??
                (local != null
                    ? tr('修改仅保存到本机草稿。', 'Edits are saved locally.')
                    : tr('临时草稿，请在关闭前导出。',
                        'Temporary draft. Export before closing.')),
            warning: dirty && _timer?.isActive != true || local == null),
        if (page.currentState?.compact == true)
          StudioAction(tr('返回预览', 'Back to preview'), Icons.preview,
              () => page.currentState?.showPage())
      ]);
  Widget _option() => CheckboxListTile(
      contentPadding: EdgeInsets.zero,
      dense: true,
      value: figures,
      title: Text(tr('嵌入可用图件', 'Include available images')),
      onChanged: (v) => edit(() => figures = v!));

  Widget draft() {
    final approved = proof?.rows;
    final scheme = Theme.of(context).colorScheme;
    final chosen = selected.toList();
    return ListView.builder(
        key: ValueKey(proof?.revision),
        padding: const EdgeInsets.fromLTRB(12, 10, 12, 16),
        itemCount: chosen.length + 1,
        itemBuilder: (ctx, index) {
          if (index == 0) {
            return Padding(
                padding: const EdgeInsets.fromLTRB(6, 5, 6, 9),
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                          title.text.trim().isEmpty
                              ? '${widget.sample["name"]} · ${{
                                  "lab": tr("实验记录", "Lab record"),
                                  "comparison": tr("版本对照", "Compare versions"),
                                  "appendix": tr("论文附表", "Appendix")
                                }[template]}'
                              : title.text,
                          style: Theme.of(context).textTheme.titleLarge),
                      if (note.text.trim().isNotEmpty) Text(note.text),
                      const SizedBox(height: 7),
                      StudioNotice(approved == null
                          ? tr('当前为报告草稿。核对版本后可查看选区、单位和质控提示。',
                              'Draft. Review versions to check ranges, units and quality notes.')
                          : tr('已按当前顺序核对 ${approved.length} 项引用。导出前可在下方返回来源复核。',
                              '${approved.length} references verified in order. Revisit any source below.')),
                      if (choices.isEmpty)
                        Text(tr('样品没有分析记录，仅列出原件。',
                            'Only original files are available.'))
                      else if (chosen.isEmpty)
                        Text(tr('请勾选归档版本。', 'Select archived versions.'))
                    ]));
          }
          final row = choices[chosen[index - 1]]!;
          final verified = approved?[index - 1];
          final record = row['id'] as String;
          void shift(int delta) => edit(() {
                final updated = [...chosen]..removeAt(index - 1);
                updated.insert(index - 1 + delta, record);
                selected
                  ..clear()
                  ..addAll(updated);
              });
          return Card(
              margin: const EdgeInsets.only(bottom: 8),
              elevation: 0,
              color: scheme.surface,
              child: Padding(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Row(children: [
                          Expanded(
                              child: Text('$index　${name(row)}',
                                  style: const TextStyle(
                                      fontWeight: FontWeight.w700))),
                          StudioAction(tr('上移', 'Move up'), Icons.arrow_upward,
                              index == 1 ? null : () => shift(-1),
                              tip: index == 1
                                  ? tr(
                                      '此项已在首位。', 'Already first in the report.')
                                  : null,
                              iconOnly: true),
                          StudioAction(
                              tr('下移', 'Move down'),
                              Icons.arrow_downward,
                              index == chosen.length ? null : () => shift(1),
                              tip: index == chosen.length
                                  ? tr('此项已在末位。', 'Already last in the report.')
                                  : null,
                              iconOnly: true),
                        ]),
                        Text(
                            '${files[row["asset"]]}  ·  ${row["created"] ?? ""}',
                            style: TextStyle(color: scheme.onSurfaceVariant)),
                        if (verified != null) ...[
                          const Divider(),
                          Text(proofScope(verified, widget.english),
                              key: ValueKey('report-scope-$record')),
                          Text(verified['summary'] ?? ''),
                          for (final warning in verified['warnings'])
                            StudioNotice('$warning', warning: true),
                          StudioValue('SHA-256', verified['sha256'],
                              copy: true),
                          if (figures && verified['figure'] == true)
                            _ReportFigure(
                                api: widget.api,
                                record: verified,
                                english: widget.english,
                                key: ValueKey((
                                  'inline-image',
                                  record,
                                  verified['sha256']
                                ))),
                        ],
                        Align(
                            alignment: Alignment.centerLeft,
                            child: StudioAction(
                                tr('返回结果与方法', 'Open result & method'),
                                Icons.account_tree_outlined,
                                busy ? null : () => close(record),
                                key: ValueKey('report-source-$record')))
                      ])));
        });
  }

  @override
  Widget build(BuildContext context) {
    final count = selected.length;
    final ok = count > 0 || choices.isEmpty;
    final blocked = busy
        ? tr('正在处理报告，请稍候。', 'Processing the report. Please wait.')
        : !ok
            ? tr('请先勾选至少一项归档版本。', 'Select at least one archived version.')
            : null;
    return PopScope(
        canPop: !busy && !dirty,
        onPopInvokedWithResult: (popped, _) {
          if (!popped && !busy) close();
        },
        child: ProofFrame(
            key: page,
            english: widget.english,
            busy: busy,
            error: error,
            onClose: close,
            title:
                '${tr("样品报告", "Sample report")}  ·  ${widget.sample["name"]}',
            summary:
                '$count / ${choices.length} ${tr("项归档版本", "archived results")}　·　HTML',
            leftName: tr('版本', 'Results'),
            leftIcon: Icons.inventory_2_outlined,
            rightName: tr('设置', 'Options'),
            left: sources(),
            // Read the pane mode after ProofFrame has laid out the dialog.
            right: LayoutBuilder(builder: (context, box) => settings()),
            page: draft(),
            actions: [
              StudioAction(tr('核对版本', 'Review'), Icons.fact_check_outlined,
                  busy || !ok ? null : review,
                  tip: blocked,
                  primary: proof == null && ok,
                  key: const Key('report-preview')),
              const SizedBox(width: 5),
              StudioAction(tr('导出', 'Export'), Icons.save_alt_outlined,
                  busy || !ok || proof == null ? null : export,
                  tip: blocked ??
                      (proof == null
                          ? tr('请先点击“核对版本”，确认报告内容。',
                              'Select Review before exporting the report.')
                          : null),
                  primary: proof != null,
                  key: const Key('report-save'))
            ]));
  }
}

class _ReportFigure extends StatefulWidget {
  const _ReportFigure(
      {super.key,
      required this.api,
      required this.record,
      required this.english});
  final Map record;
  final Api api;
  final bool english;
  @override
  State<_ReportFigure> createState() => _ReportFigureState();
}

class _ReportFigureState extends State<_ReportFigure> {
  PrintProof? _preview;
  String? _error;
  bool _loading = false;

  Future<void> _load() async {
    if (_loading || _preview != null) return;
    final record = widget.record;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final preview = await PrintProof.preview(widget.api, {
        'project': record['project'],
        'results': [record['id']],
        'kind': 'publication',
        'options': <String, dynamic>{},
      });
      if (!mounted) return;
      // The widget key includes the immutable result ID and content hash.
      // Check the reply before exposing an image as part of this report.
      if (preview.rows.single['sha256'] != record['sha256']) {
        throw FormatException(widget.english
            ? 'Version changed. Review again.'
            : '结果版本已经改变，请重新核对。');
      }
      setState(() {
        _preview = preview;
        _loading = false;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _error = error is FormatException ? error.message : '$error';
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return ExpansionTile(
      tilePadding: EdgeInsets.zero,
      title: Text(widget.english ? 'Review figure' : '查看引用图件'),
      onExpansionChanged: (open) {
        if (open) unawaited(_load());
      },
      children: [
        if (_loading)
          const LinearProgressIndicator()
        else if (_error != null) ...[
          StudioNotice(_error!, error: true),
          StudioAction(widget.english ? 'Retry' : '重新加载图件',
              Icons.refresh, _load),
        ] else if (_preview != null)
          ColoredBox(
            color: Colors.white,
            child: Image.memory(_preview!.image!,
                semanticLabel: widget.english ? 'Report figure' : '报告引用图件',
                fit: BoxFit.contain),
          ),
      ],
    );
  }
}
