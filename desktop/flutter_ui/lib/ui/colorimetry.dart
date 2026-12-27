import 'dart:convert';
import 'package:flutter/material.dart';
import '../api.dart';
import 'scientific_labels.dart';
import 'sample_browser.dart';

const colorOp = 'colorimetry';
const colorPath = '/api/desktop/gemology/colorimetry';

/// Keep the two XYZ triples, chromaticity and Lab values in the same order
/// in the preview and the archived result. Full precision is selectable.
class ColorCoordinates extends StatelessWidget {
  const ColorCoordinates({super.key, required this.rows});
  final List rows;
  static const _keys = ['X', 'Y', 'Z', 'x', 'y', 'L*', 'a*', 'b*'];

  @override
  Widget build(BuildContext context) {
    if (rows.isEmpty || rows.any((r) =>
        r is! Map || r['对象']==null || !_keys.every(r.containsKey))) {
      return RecordTable(rows: rows);
    }
    final c = Theme.of(context).colorScheme;
    return Column(crossAxisAlignment:CrossAxisAlignment.stretch, children:[
      for(final r in rows)
        Container(
          margin:const EdgeInsets.only(top:6),
          padding:const EdgeInsets.all(10),
          decoration:BoxDecoration(border:Border.all(color:c.outlineVariant),
              borderRadius: BorderRadius.circular(8)),
          child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
            Text(r['对象'].toString(),style:Theme.of(context).textTheme.titleSmall),
            Wrap(spacing:16,runSpacing:6,children:[
              for(final k in _keys)
                Tooltip(message:r[k]?.toString()??'—', child:
                  SelectableText('$k  ${r[k] is num ? r[k].toStringAsPrecision(6) : r[k]??'—'}')),
            ]),
            ExpansionTile(
              tilePadding: EdgeInsets.zero, dense:true, title:const Text('完整数值'),
              children:[SelectableText(_keys.map((k)=>'$k\t${r[k]??'—'}').join('\n'))]),
          ]),
        )
    ]);
  }
}

class ColorimetryDialog extends StatefulWidget {
  const ColorimetryDialog(
      {super.key,
      required this.api,
      required this.asset,
      required this.project,
      this.previous});
  final Api api;
  final Map asset;
  final String project;
  final Map? previous;
  @override
  State<ColorimetryDialog> createState() => _ColorimetryState();
}

class _ColorimetryState extends State<ColorimetryDialog> {
  late final Map old = widget.previous?['params'] ?? {};
  late final Map meta = widget.asset['metadata'];
  late final List channels = meta['channels'];
  late String? lamp = old['illuminant'],
      observer = old['observer'],
      unit = old['unit'],
      range = old['range'];
  late String length =
      (old['path_mm'] ?? meta['conditions']?['path_mm'] ?? '').toString();
  late int channel = old['channel'] ?? 0;
  bool busy = false, confirmed = false;
  Map? preview;
  String? error;
  final resultKey = GlobalKey();
  bool stale = false;
  int revision = 0;

  String? get _pathIssue {
    final path = double.tryParse(length.trim());
    return path == null || !path.isFinite || path <= 0
        ? '请输入以 mm 为单位的正数。'
        : null;
  }

  Widget _summary(Map data) {
    final rows = {for (final row in data['rows']) row['对象']: row};
    final sample = rows['样品'], white = rows['参比白'];
    String show(dynamic value) =>
        value is num && value.isFinite ? value.toStringAsPrecision(6) : '—';
    final params = preview!['params'];
    return Container(
      key: resultKey,
      width: double.infinity,
      margin: const EdgeInsets.only(top: 8, bottom: 4),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: Theme.of(context).colorScheme.primaryContainer,
        borderRadius: BorderRadius.circular(8),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(data['summary'], style: Theme.of(context).textTheme.titleMedium),
        const SizedBox(height: 6),
        Wrap(spacing: 20, runSpacing: 4, children: [
          SelectableText('样品 Y = ${show(sample?["Y"])}'),
          SelectableText('白点 Yₙ = ${show(white?["Y"])}'),
          if(sample?['x']!=null&&sample?['y']!=null)
            SelectableText('色度坐标　x ${show(sample?["x"])}　y ${show(sample?["y"])}'),
        ]),
        SelectableText(
            'CIE Lab · 光源 ${params["illuminant"]} · 观察者 ${params["observer"]}°'
            '　L* ${show(sample?["L*"])}　a* ${show(sample?["a*"])}　b* ${show(sample?["b*"])}'),
      ]),
    );
  }

  void change(VoidCallback update, {bool review = true}) => setState(() {
        update();
        revision++;
        stale = stale || preview != null || busy;
        if (review) confirmed = false;
        preview = null;
        error = null;
      });
  bool get ready =>
      confirmed &&
      lamp != null &&
      observer != null &&
      range != null &&
      unit != null &&
      _pathIssue == null;

  Future<void> submit(bool save) async {
    if (!ready || busy || (save && preview == null)) return;
    FocusScope.of(context).unfocus();
    final requested = revision;
    setState(() {
      if (!save) preview = null;
      busy = true;
      error = null;
    });
    try {
      final path = double.tryParse(length.trim());
      if (path == null || !path.isFinite || path <= 0)
        throw const FormatException('光程须为正数，单位 mm。');
      final result = await widget.api
          .postJson(save ? '/api/desktop/project/analyze' : colorPath, {
        'project': widget.project,
        'asset': widget.asset['id'],
        if (save) 'operation': colorOp,
        if (save && widget.previous != null) 'parent': widget.previous!['id'],
        'options': save
            ? preview!['params']
            : {
                'illuminant': lamp,
                'observer': observer,
                'unit': unit,
                'path_mm': path,
                'channel': channel,
                'range': range,
                'confirmed': confirmed
              }
      });
      if (!mounted) return;
      if (save) {
        Navigator.pop(context, result);
        return;
      }
      if (revision != requested) return;
      stale = false;
      preview = result;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && resultKey.currentContext != null)
          Scrollable.ensureVisible(resultKey.currentContext!);
      });
    } catch (e) {
      if (revision == requested) error = e.toString();
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Widget menu(String title, String? value, Map<String, String> labels,
          ValueChanged<String> update) =>
      SizedBox(
          width: 290,
          child: DropdownButtonFormField<String>(
              key: ValueKey(title),
              initialValue: value,
              isExpanded: true,
              decoration: InputDecoration(labelText: title),
              items: [
                for (final e in labels.entries)
                  DropdownMenuItem(
                      value: e.key,
                      child: Text(e.value, overflow: TextOverflow.ellipsis))
              ],
              onChanged: (v) {
                if (v != null) change(() => update(v));
              }));
  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    final Map? data = preview?['data'];
    return AlertDialog(
        title: const Text('CIE 透射色度 · 实验性'),
        content: SizedBox(
            width: 720,
            child: SingleChildScrollView(
                child: AbsorbPointer(
                    absorbing: busy,
                    child: Column(
                        mainAxisSize: MainAxisSize.min,
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                              '${widget.asset["name"]}　${meta["range"].first}–${meta["range"].last} nm',
                              style: Theme.of(context).textTheme.titleMedium),
                          const Text(
                              '使用原始透过率。参比白取同一光源下的完全透射体，光程按本次测量记录，不换算厚度。'),
                          if(meta['conditions']?['intensity_unit'] case final String u when {'fraction','percent','%t'}.contains(u.trim().toLowerCase()))
                            Text('原件记录 · ${signalUnitLabel(u,false)}，请核对透过率单位。'),
                          const SizedBox(height: 16),
                          Wrap(spacing: 14, runSpacing: 14, children: [
                            menu(
                                '强度通道',
                                channel.toString(),
                                {
                                  for (final e in channels.asMap().entries)
                                    e.key.toString(): e.value.toString()
                                },
                                (v) => channel = int.parse(v)),
                            menu(
                                '透过率单位',
                                unit,
                                {
                                  'fraction': '透过率 T（0–1）',
                                  'percent': '透过率 %T（0–100）'
                                },
                                (v) => unit = v),
                            menu(
                                '标准光源',
                                lamp,
                                {'D65': 'D65', 'D50': 'D50', 'A': 'A'},
                                (v) => lamp = v),
                            menu(
                                '标准观察者',
                                observer,
                                {'2': 'CIE 1931 · 2°', '10': 'CIE 1964 · 10°'},
                                (v) => observer = v),
                            menu(
                                '积分波段',
                                range,
                                {
                                  'full': '360–830 nm · 全波段',
                                  'visible': '380–780 nm · 截断估算'
                                },
                                (v) => range = v),
                            SizedBox(
                                width: 290,
                                child: TextFormField(
                                    initialValue: length,
                                    readOnly: busy,
                                    decoration: InputDecoration(
                                        labelText: '光程 (mm)',
                                        errorText:
                                            length.isEmpty ? null : _pathIssue),
                                    onChanged: (v) =>
                                        change(() => length = v))),
                          ]),
                          const SizedBox(height: 10),
                          if (range == 'visible')
                            Text('截断估算的白点也使用 380–780 nm，请单独比较。',
                                style: TextStyle(color: colors.error)),
                          const Text(
                              '1 nm 间隔求和。原谱须覆盖所选范围，采样间距不得超过 5 nm。色度图只标位置，不模拟外观。'),
                          CheckboxListTile(
                              contentPadding: EdgeInsets.zero,
                              value: confirmed,
                              title: const Text('已核对波长、透过率与参比条件，已排除发光贡献'),
                              onChanged: (v) =>
                                  change(() => confirmed = v!, review: false)),
                          if (stale && !busy) const Text('条件已变更，请重新核对并预览色度。'),
                          if (data != null) ...[
                            _summary(data),
                          ColorCoordinates(key: ObjectKey(data), rows: data['rows']),
                            if (preview!['plot'] != null)
                              Center(
                                  child: Image.memory(
                                      base64Decode(preview!['plot']),
                                      height: 480)),
                            for (final w in data['warnings'])
                              Text(w,
                                  style: TextStyle(
                                      color: colors.onSurfaceVariant)),
                            const Divider(),
                            const SelectableText(
                                'CIE 数据及光谱轨迹 · CC BY-SA 4.0 · https://creativecommons.org/licenses/by-sa/4.0/'),
                            for (final ref in preview!['params']['references'])
                              SelectableText(
                                  '${ref["file"]}　https://doi.org/${ref["doi"]}')
                          ],
                        ])))),
        actions: [
          if (error != null)
            Text(error!, style: TextStyle(color: colors.error)),
          if (busy) const LinearProgressIndicator(),
          TextButton(
              onPressed: busy ? null : () => Navigator.pop(context),
              child: const Text('取消')),
          OutlinedButton(
              onPressed: busy || !ready ? null : () => submit(false),
              child: const Text('预览色度')),
          FilledButton(
              onPressed:
                  busy || !ready || preview == null ? null : () => submit(true),
              child: const Text('归档色度'))
        ]);
  }
}
