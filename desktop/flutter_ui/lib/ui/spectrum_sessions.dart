import 'dart:async';
import 'dart:io';
import 'package:flutter/material.dart';
import '../api.dart';
import 'spectrum_document.dart';
import 'studio_controls.dart';
import 'batch_review.dart' show batchOperation;
import 'tool_session.dart';

class SpectrumSessions extends ChangeNotifier {
  SpectrumSessions(this.api, this.directory, this.archived);
  final Api api;
  final Directory? Function() directory;
  final ValueChanged<SpectrumPacket> archived;
  final items = <ToolWindowKey, SpectrumDocument>{};
  final activity = <SpectrumActivity>[];
  final checks = <String, Set<String>>{};
  bool _closed = false;
  bool get working => items.values.any((d) => d.mustWait || d.cancellable);
  static bool compatible(Map? file, Map? record) =>
      file != null &&
      const {'raman', 'ir', 'uvvis', 'xrd'}.contains(file['kind']) &&
      file['review_jws'] != true &&
      file['metadata']?['large'] != true &&
      (record == null ||
          const {'peaks', 'fit', 'preprocess'}.contains(record['operation']));
  static ToolWindowKey identity(String project, Map file, Map? record) =>
      ToolWindowKey('spectrum-v1', project, file['id'],
          '${file['sha256']}|${record?['id'] ?? ''}|${record?['params']?['provenance']?['output_sha256'] ?? ''}');

  SpectrumDocument obtain(String project, Map file, Map? record) {
    final id = identity(project, file, record);
    final existing = items.remove(id);
    if (existing != null) {
      items[id] = existing;
      return existing;
    }
    // Evict only reproducible, clean content. No unsaved input is displaced.
    if (items.length >= 12) {
      for (final entry in [...items.entries]) {
        final d = entry.value;
        if (!d.running &&
            !d.hasDraft &&
            d.preview == null &&
            d.recovery == null &&
            d.persistenceError == null &&
            (d.frozen ||
                d.inspectTool == null &&
                    d.selection == null &&
                    !d.canUndo &&
                    d.reference == null)) {
          items.remove(entry.key);
          d.dispose();
          if (items.length < 12) break;
        }
      }
    }
    final folder = directory();
    final document = SpectrumDocument(
        api: api,
        project: project,
        asset: file,
        result: record?['id'],
        draftFile:
            record == null && folder != null ? ToolDraftFile(folder, id) : null,
        onArchived: archived,
        onActivity: (a) {
          if (_closed) return;
          if (!activity.contains(a)) activity.insert(0, a);
          if (activity.length > 90) {
            final idx = activity.lastIndexWhere((v) => !v.running);
            if (idx >= 0) activity.removeAt(idx);
          }
        });
    items[id] = document;
    document.addListener(_updated);
    scheduleMicrotask(() {
      if (!_closed && items[id] == document) document.open();
    });
    return document;
  }

  void bindDraftFolder() {
    final root = directory();
    if (_closed || root == null) return;
    for (final entry in items.entries.toList()) {
      entry.value.attachDraft(ToolDraftFile(root, entry.key));
    }
  }

  void _updated() {
    if (!_closed) notifyListeners();
  }

  void flush() {
    for (final d in items.values) d.flush();
  }

  @override
  void dispose() {
    _closed = true;
    for (final item in items.values) item.dispose();
    items.clear();
    super.dispose();
  }
}

Future<void> chooseSpectrumExport(BuildContext context, SpectrumDocument d,
    String sample, bool english) async {
  if (d.original == null || d.running) return;
  String t(String zh, String en) => english ? en : zh;
  final p = d.original!;
  final (lo, hi) = d.range;
  final (start, end) = spectrumRows(d.input.x, lo, hi);
  final count = end - start;
  final fmt = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
              title: Text(t('核对导出内容', 'Review export')),
              scrollable: true,
              content: SizedBox(
                  width: 470,
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        StudioValue(t('样品 · 1 份', 'Sample · 1'), sample),
                        StudioValue(t('文件', 'File'), d.asset['name']),
                        StudioValue(
                            t('版本', 'Version'),
                            d.frozen
                                ? '${batchOperation(p.operation, english)} v${p.raw['version']}'
                                : t('原件', 'Source')),
                        StudioValue(t('通道', 'Channel'),
                            '#${d.channel + 1} · ${p.source['channel_name']}'),
                        StudioValue(t('请求范围', 'Requested range'),
                            '$lo – $hi ${d.xUnit}'),
                        StudioValue(
                            t('实际采样', 'Samples'),
                            count == 0
                                ? '—'
                                : '${d.input.x[start]} – ${d.input.x[end - 1]} · $count ${t('点', 'pts')}'),
                        StudioValue(
                            t('强度单位', 'Intensity'),
                            p.yUnit.isEmpty
                                ? t('未确认', 'Unconfirmed')
                                : p.yUnit),
                        if (p.raw['output_unit'] != null &&
                            p.raw['output_unit'] != p.yUnit)
                          StudioValue(
                              t('处理后单位', 'Output unit'), p.raw['output_unit']),
                        if (p.result != null)
                          StudioValue(t('记录 ID', 'Result ID'), p.result,
                              copy: true),
                        for (final line in p.warnings)
                          Text('• $line', style: const TextStyle(fontSize: 12)),
                        const SizedBox(height: 12),
                        StudioNotice(t(
                            '导出选区内全部采样点，不含叠加谱。缩放不影响导出。选好格式后指定文件名和保存位置。',
                            'Exports use all samples within the range. Zoom and overlays are excluded. Choose the filename and destination in the next dialog.')),
                      ])),
              actions: [
                TextButton(
                    onPressed: () => Navigator.pop(ctx),
                    child: Text(t('取消', 'Cancel'))),
                for (final format in ['csv', 'svg'])
                  FilledButton.tonalIcon(
                      key: ValueKey('save-$format'),
                      onPressed: count < (format == 'svg' ? 2 : 1)
                          ? null
                          : () => Navigator.pop(ctx, format),
                      icon: Icon(format == 'svg'
                          ? Icons.show_chart
                          : Icons.table_rows_outlined),
                      label: Text(format == 'svg'
                          ? t('SVG 矢量图', 'SVG · vector')
                          : t('逐点 CSV', 'CSV · all rows'))),
              ]));
  if (fmt != null && context.mounted && p == d.original && d.range == (lo, hi))
    await d.export(fmt);
}

/// Only the chosen project is queried, with exact IDs. Names, file order and
/// the checkboxes in the batch tree are never used to infer the reference.
Future<(Map, Map)?> chooseCompanion(BuildContext context, Api api, List samples,
    String project, Map asset, bool english,
    {bool method = false, Map? version}) async {
  String t(String zh, String en) => english ? en : zh;
  Map? selected =
      samples.whereType<Map>().where((s) => s['id'] == project).firstOrNull;
  if (selected == null) return null;
  Future<Map> read(String key) async {
    final data = await api.getJson('/api/desktop/project?id=$key') as Map;
    if (data['id'] != key) throw const FormatException('样品来源已改变。');
    return data;
  }

  var request = read(project);
  return showDialog<(Map, Map)>(
      context: context,
      builder: (ctx) => StatefulBuilder(
          builder: (ctx, update) => AlertDialog(
                  title: Text(method
                      ? t('选择已归档方法', 'Choose an archived method')
                      : t('叠加对照谱', 'Add an overlay')),
                  insetPadding: const EdgeInsets.all(16),
                  content: SizedBox(
                      width: 570,
                      height: 415,
                      child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            StudioChoice<String>(
                                t('样品', 'Sample'),
                                selected!['id'],
                                {
                                  for (final p in samples)
                                    p['id']: '${p['name']} · ${_short(p['id'])}'
                                },
                                (id) => update(() {
                                      selected = samples
                                          .where((s) => s['id'] == id)
                                          .first;
                                      request = read(id);
                                    })),
                            Text(method
                                ? t('仅复制方法，使用目标原件重新计算。',
                                    'Copy settings and recompute on the target.')
                                : t('按原始采样点叠加。测量技术和单位须一致，横轴须有重叠区间。',
                                    'Original grids. Technique, units and overlap are checked on load.')),
                            const Divider(),
                            Expanded(
                                child: FutureBuilder<Map>(
                                    key: ValueKey(selected!['id']),
                                    future: request,
                                    builder: (context, snap) {
                                      if (snap.hasError)
                                        return StudioNotice(snap.error is FormatException ? (snap.error as FormatException).message : '${snap.error}',
                                            error: true);
                                      if (!snap.hasData)
                                        return const Center(
                                            child: CircularProgressIndicator());
                                      final info = snap.requireData;
                                      final files = {
                                        for (final file in info['assets'])
                                          file['id']: file
                                      };
                                      final candidates = <Widget>[];
                                      for (final item in method
                                          ? info['results']
                                          : info['assets']) {
                                        final file = method
                                            ? files[item['asset']]
                                            : item;
                                        if (file?['kind'] != asset['kind'] ||
                                            !SpectrumSessions.compatible(
                                                file, method ? item : null))
                                          continue;
                                        if (!method &&
                                            project == info['id'] &&
                                            file['id'] == asset['id']) continue;
                                        final channels = file['metadata']
                                                ?['channels'] as List? ??
                                            const [];
                                        final n = method || channels.isEmpty
                                            ? 1
                                            : channels.length;
                                        for (int i = 0; i < n; i++)
                                          candidates.add(ListTile(
                                            leading: Icon(method
                                                ? Icons.history
                                                : Icons.multiline_chart),
                                            title: Text(
                                                '${file['name']} · ${_short(file['id'])}'),
                                            subtitle: Text(method
                                                ? '${batchOperation(item['operation'], english)} v${item['params']?['provenance']?['version']} · ${_short(item['id'])}'
                                                : '#${i + 1}  ${channels.isEmpty ? '' : channels[i]}  ${file['metadata']?['axis'] ?? ''}'),
                                            trailing: version != null &&
                                                    item['id'] == version['id']
                                                ? const Icon(Icons.check)
                                                : null,
                                            onTap: () => Navigator.pop(ctx, (
                                              selected!,
                                              method
                                                  ? item as Map
                                                  : <String, dynamic>{
                                                      ...file,
                                                      'selectedChannel': i
                                                    }
                                            )),
                                          ));
                                      }
                                      if (candidates.isEmpty)
                                        return Center(
                                            child: SingleChildScrollView(child: Text(samples.length > 1
                                              ? t('本样品没有可用来源。请在上方切换样品。', 'No compatible sources here. Select another sample above.')
                                              : method ? t('请先归档同一测量技术的分析结果。', 'Archive an analysis using the same technique first.')
                                              : t('请先导入另一条同一测量技术的谱线。', 'Import another spectrum measured with the same technique.'), textAlign: TextAlign.center)));
                                      return ListView(children: candidates);
                                    }))
                          ])),
                  actions: [
                    TextButton(
                        onPressed: () => Navigator.pop(ctx),
                        child: Text(t('取消', 'Cancel')))
                  ])));
}

String _short(Object? id) {
  final text = id.toString();
  return text.length > 8 ? text.substring(0, 8) : text;
}
