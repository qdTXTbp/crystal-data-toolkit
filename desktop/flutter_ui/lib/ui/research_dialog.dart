import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';

import '../api.dart';
import 'research_layers.dart';
import 'research_labels.dart';
import 'research_terms_en.dart';
import 'volume_run.dart';
import 'workbench.dart' show chartMessage;
import 'command_icons.dart';
import 'research_figure.dart';

/// Parameter editor, preview and review for source-bound publication methods.
class ResearchDialog extends StatefulWidget {
  const ResearchDialog({
    super.key,
    required this.api,
    required this.project,
    required this.asset,
    required this.assets,
    required this.operation,
    required this.english,
    this.previous,
    this.workflow = false,
  });

  final Api api;
  final String project, operation;
  final Map asset;
  final List assets;
  final bool english, workflow;
  final Map? previous;

  @override
  State<ResearchDialog> createState() => _ResearchDialogState();
}

class _ResearchDialogState extends State<ResearchDialog> {
  static const _path = '/api/desktop/research';
  Map? schema, proof;
  final values = <String, dynamic>{};
  final _viewer = TransformationController();
  final _scroll = ScrollController();
  String? error;
  bool loading = true, saving = false, running = false, showTable = false;
  int generation = 0, pickGeneration = 0;
  Timer? timer;
  VolumeRun? _volume;
  bool get _isVolume => VolumeRun.supports(widget.operation);

  Future<dynamic> _request(
      String path, String intent, Map<String, dynamic> body) {
    if (!_isVolume) return widget.api.postJson(path, body);
    final job = VolumeRun(widget.api, target, intent);
    _volume = job;
    return job.post(path, body).whenComplete(() {
      if (identical(_volume, job)) _volume = null;
    });
  }

  void _stopVolume() {
    final job = _volume;
    if (job == null || job.stopping) return;
    unawaited(job.cancel());
    setState(() {});
  }

  String _failure(Object e) {
    if (e is VolumeStopped)
      return t('任务已取消，可调整参数后重试。', 'Cancelled. Adjust the parameters or retry.');
    if (_isVolume && e.toString().contains('所选测点已被掩码排除')) {
      return t('该测点已排除，请选择有效测点。', 'Masked voxel. Select an included point.');
    }
    return chartMessage(e.toString());
  }

  String t(String zh, String en) => widget.english ? en : zh;

  // Only translate fixed UI terms, never source values or option identifiers.
  String _caption(String zh) => widget.english ? researchTermsEn[zh] ?? zh : zh;
  String get _title {
    if (widget.english && researchLabelsEn.containsKey(widget.operation)) {
      return researchLabelsEn[widget.operation]!;
    }
    return schema?['title'] ?? t('科研制图', 'Research figures');
  }

  List<String> get columns =>
      (schema?['columns'] as List? ?? []).cast<String>();
  List<Map> get fields => (schema?['fields'] as List? ?? []).cast<Map>();
  Map<String, dynamic> get target => {
        'project': widget.project,
        'asset': widget.asset['id'],
        'operation': widget.operation,
      };

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    timer?.cancel();
    unawaited(_volume?.cancel());
    _viewer.dispose();
    _scroll.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      loading = true;
      error = null;
    });
    try {
      final reply =
          await widget.api.postJson(_path, {...target, 'action': 'fields'});
      if (!mounted) return;
      schema = reply as Map;
      if (widget.asset['sha256'] != null &&
          reply['sha256'] != widget.asset['sha256']) {
        throw FormatException(
            t('原件已改变，请重新选择。', 'The source changed. Reopen the document.'));
      }
      values.clear();
      var staleColumns = false;
      for (final f in fields) {
        final key = f['key'] as String;
        var initial = widget.previous?['params']?[key] ?? f['default'];
        if (f['type'] == 'column' &&
            initial != null &&
            !columns.contains(initial)) {
          initial = null;
          staleColumns = true;
        }
        if (f['type'] == 'columns' &&
            initial is List &&
            initial.any((c) => !columns.contains(c))) {
          initial = null;
          staleColumns = true;
        }
        if (f['type'] == 'column' &&
            initial == null &&
            widget.previous == null) {
          final aliases = (f['aliases'] as List? ?? const [])
              .map((s) => s.toString().toLowerCase());
          final hits =
              columns.where((c) => aliases.contains(c.toLowerCase())).toList();
          if (hits.length == 1) initial = hits.first;
        }
        if (initial != null) values[key] = jsonDecode(jsonEncode(initial));
      }
      setState(() => loading = false);
      if (staleColumns) {
        setState(() => error = t('原列名已变，请重新指定列后预览。',
            'Some source columns changed. Select columns and preview again.'));
        return;
      }
      if (_ready && schema?['manual'] != true) await _preview();
    } catch (e) {
      if (mounted)
        setState(() {
          loading = false;
          error = _failure(e);
        });
    }
  }

  bool _visible(Map f) {
    final name = f['key'];
    if (widget.operation == 'spectral_volume') {
      if (name == 'spectra') return values['format'] == 'wide';
      if (name == 'wavelength' || name == 'intensity')
        return values['format'] == 'long';
      if (name == 'reference') return values['decomposition'] == 'reference';
      if (f['group'] == '积分') return values['decomposition'] == 'bands';
    }
    if (widget.operation == 'tas' && name == 'total')
      return values['basis'] == 'total';
    if (widget.operation == 'tw_concordia' &&
        {'common_pb', 'sigma_common'}.contains(name))
      return values['correction'] == 'common';
    if (widget.operation == 'tilt_modes' && name == 'amplitude')
      return values['scale'] != 'observed';
    if (widget.operation == 'coordination_ivton' &&
        {'r0', 'b', 'source'}.contains(name))
      return values['bvs_preset'] == 'manual';
    if (widget.operation == 'sample_map' && name == 'credit')
      return values['base'] != null;
    return true;
  }

  Map<String, dynamic> get options => {
        for (final f in fields)
          if (_visible(f) && values.containsKey(f['key']))
            f['key'] as String: values[f['key']]
      };

  // These fields are optional in the shared schema only because their
  // alternatives are mutually exclusive. Once visible they are required.
  bool _optional(Map f) =>
      f['optional'] == true &&
      !(switch (widget.operation) {
        'spectral_volume' => const {
            'spectra',
            'wavelength',
            'intensity',
            'reference'
          }.contains(f['key']),
        'sample_map' => f['key'] == 'credit',
        'tas' => f['key'] == 'total',
        'tw_concordia' =>
          const {'common_pb', 'sigma_common'}.contains(f['key']),
        'coordination_ivton' => const {'r0', 'b', 'source'}.contains(f['key']),
        _ => false,
      });

  bool _completeRule(dynamic row) => row is Map &&
      row['column'] is String && columns.contains(row['column']) &&
      ['low', 'high'].every((k) => double.tryParse(row[k]?.toString() ?? '')?.isFinite == true);

  bool _hasInput(Map f) {
    final v = values[f['key']];
    if (f['type'] == 'filters') return v is List && v.every(_completeRule);
    if (_optional(f)) return true;
    if (f['key'] == 'spectra' && widget.operation == 'spectral_volume') {
      return v is List && v.length >= 3;
    }
    return v != null &&
        (v is! String || v.trim().isNotEmpty) &&
        (v is! List || v.isNotEmpty || f['type'] == 'filters');
  }

  Map? get _missing =>
      fields.where(_visible).where((f) => !_hasInput(f)).firstOrNull;
  bool get _ready => _missing == null;
  String get _nextInput {
    final f = _missing;
    if (f == null) return t('原件只读', 'Read-only source');
    if (f['type'] == 'filters' && values[f['key']] is List) {
      final step = (values[f['key']] as List).indexWhere((row) => !_completeRule(row)) + 1;
      return t('请补齐第 $step 步的元素和上下限。','Complete the element and limits in step $step.');
    }
    if (f['key'] == 'spectra' && widget.operation == 'spectral_volume') {
      return t(
          '请选择至少 3 个不同波长的光谱列。', 'Select at least 3 different wavelengths.');
    }
    final title = _caption(f['title'] as String);
    return t('请设置「$title」', 'Set $title');
  }

  void _change(String k, dynamic v) {
    timer?.cancel();
    unawaited(_volume?.cancel());
    setState(() {
      if (v == null || v == '') {
        values.remove(k);
      } else {
        values[k] = v;
      }
      if ((k == 'sample' || k == 'point') && values.containsKey('pairs'))
        values['pairs'] = [];
      if (v is String &&
          fields.any((f) =>
              f['key'] == k && f['type'] == 'column' && f['unique'] == true)) {
        for (final other in fields
            .where((f) => f['type'] == 'columns' && f['unique'] == true)) {
          final selected = values[other['key']];
          if (selected is List && selected.contains(v)) {
            final remaining = [...selected]..remove(v);
            if (remaining.isEmpty) {
              values.remove(other['key']);
            } else {
              values[other['key']] = remaining;
            }
          }
        }
      }
      generation++;
      proof = null;
      error = null;
    });
    if (_ready && schema?['manual'] != true) {
      timer = Timer(const Duration(milliseconds: 550), _preview);
    }
  }

  Future<void> _pickVoxel(Map<String, double> point) async {
    if (saving || running || proof == null) return;
    final previous = proof;
    final original = Map.of(values);
    final nextGeneration = generation + 1;
    timer?.cancel();
    setState(() {
      values.addAll(point);
      pickGeneration++;
    });
    await _preview(retainView: true);
    if (mounted &&
        generation == nextGeneration &&
        proof == null &&
        error != null) {
      // Keep the last valid section interactive when the picked voxel is
      // masked. The retained digest belongs only to the restored inputs.
      setState(() {
        values
          ..clear()
          ..addAll(original);
        proof = previous;
        pickGeneration++;
        error = t('已保留原测点。', 'Previous point retained. ') + error!;
      });
    }
  }

  Future<void> _preview({bool retainView = false}) async {
    timer?.cancel();
    if (saving || !mounted) return;
    if (!_ready) {
      setState(() => error = _nextInput);
      return;
    }
    if (running) {
      timer = Timer(const Duration(milliseconds: 350), _preview);
      return;
    }
    final run = ++generation;
    setState(() {
      running = true;
      error = null;
      proof = null;
    });
    try {
      final result = await _request(_path, 'preview', {
        ...target,
        'action': 'preview',
        'options': jsonDecode(jsonEncode(options)),
      });
      if (mounted && generation == run) {
        if (!retainView) _viewer.value = Matrix4.identity();
        setState(() => proof = result as Map);
      }
    } catch (e) {
      if (mounted && generation == run) setState(() => error = _failure(e));
    } finally {
      if (mounted) setState(() => running = false);
    }
  }

  Future<void> _save() async {
    final selected = proof;
    if (selected == null || running || saving) return;
    if (widget.workflow) {
      Navigator.pop(context, Map<String, dynamic>.from(selected['options']));
      return;
    }
    timer?.cancel();
    setState(() {
      saving = true;
      error = null;
    });
    try {
      final result = await _request('/api/desktop/project/analyze', 'archive', {
        ...target,
        if (widget.previous != null) 'parent': widget.previous!['id'],
        'options': selected['options'],
        'review_sha256': selected['review_sha256'],
      });
      if (mounted) Navigator.pop(context, result);
    } catch (e) {
      if (mounted)
        setState(() {
          saving = false;
          if (e is! VolumeStopped) proof = null;
          error = _failure(e);
        });
    }
  }

  Widget _select(String key, String label, Map<String, String> choices,
      dynamic value, ValueChanged<dynamic> apply,
      {bool optional = false}) {
    final selected = choices.containsKey(value) ? value as String : null;
    return DropdownButtonFormField<String>(
      key: ValueKey((key, selected)),
      initialValue: selected,
      isExpanded: true,
      menuMaxHeight: 360,
      decoration: InputDecoration(labelText: label, isDense: true),
      hint: Text(optional ? t('可选', 'Optional') : t('请选择', 'Select')),
      items: [
        if (optional)
          DropdownMenuItem(value: '', child: Text(t('不使用', 'None'))),
        for (final e in choices.entries)
          DropdownMenuItem(
              value: e.key,
              child: Tooltip(
                  message: e.value,
                  child: Text(e.value,
                      maxLines: 1, overflow: TextOverflow.ellipsis))),
      ],
      onChanged: apply,
    );
  }

  Widget _text(
          String key, String title, dynamic value, ValueChanged<String> apply,
          {bool numeric = false}) =>
      TextFormField(
        key: key.startsWith('pick_')
            ? ValueKey((key, pickGeneration))
            : ValueKey(key),
        initialValue: value?.toString() ?? '',
        keyboardType: numeric
            ? const TextInputType.numberWithOptions(signed: true, decimal: true)
            : TextInputType.text,
        decoration: InputDecoration(labelText: title, isDense: true),
        onChanged: apply,
        onFieldSubmitted: (_) => _preview(),
      );

  Widget _filters(String key) {
    final rules = ((values[key] as List?) ?? []).cast<Map>();
    void update(int i, String k, dynamic v) {
      final next = [...rules];
      next[i] = {...rules[i], k: v};
      _change(key, next);
    }

    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      for (var i = 0; i < rules.length; i++)
        Padding(
            key: ValueKey((rules.length, i)),
            padding: const EdgeInsets.only(bottom: 10),
            child: Column(children: [
              Row(children: [
                Expanded(
                    child: _select(
                        '$key.$i',
                        t('第 ${i + 1} 步', 'Step ${i + 1}'),
                        {for (final c in columns) c: c},
                        rules[i]['column'],
                        (v) => update(i, 'column', v))),
                IconButton(
                    tooltip: t('移除此区间', 'Remove range'),
                    onPressed: () {
                      final next = [...rules]..removeAt(i);
                      _change(key, next);
                    },
                    icon: const Icon(Icons.remove_circle_outline)),
              ]),
              const SizedBox(height: 8),
              Row(children: [
                Expanded(
                    child: _text('$key.$i.low', t('下限', 'Minimum'),
                        rules[i]['low'], (v) => update(i, 'low', v),
                        numeric: true)),
                const SizedBox(width: 8),
                Expanded(
                    child: _text('$key.$i.high', t('上限', 'Maximum'),
                        rules[i]['high'], (v) => update(i, 'high', v),
                        numeric: true)),
              ]),
            ])),
      OutlinedButton.icon(
          onPressed: rules.length >= 32
              ? null
              : () => _change(key, [
                    ...rules,
                    {'column': null, 'low': '', 'high': ''}
                  ]),
          icon: const Icon(Icons.add),
          label: Text(t('添加筛选区间', 'Add range'))),
    ]);
  }

  Widget _doublets(String k, String label) {
    final items = ((values[k] as List?) ?? const []).cast<Map>();
    void update(int i, String name, String raw) {
      final next = [...items];
      final value = name == 'label' ? raw : double.tryParse(raw);
      next[i] = {
        ...items[i],
        name: value is double && !value.isFinite ? null : value
      };
      _change(k, next);
    }

    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Text(label),
      for (var i = 0; i < items.length; i++)
        Padding(
            key: ValueKey((k, i, items.length)),
            padding: const EdgeInsets.symmetric(vertical: 8),
            child: Column(children: [
              Row(children: [
                Expanded(
                    child: _text('$k.$i.label', t('组分', 'Component'),
                        items[i]['label'], (s) => update(i, 'label', s))),
                IconButton(
                    tooltip: t('移除双峰', 'Remove doublet'),
                    onPressed: items.length == 1
                        ? null
                        : () => _change(k, [...items]..removeAt(i)),
                    icon: const Icon(Icons.remove_circle_outline))
              ]),
              const SizedBox(height: 10),
              Row(children: [
                for (final entry
                    in {'shift': 'δ', 'split': 'Δ', 'fwhm': 'FWHM'}.entries)
                  Expanded(
                      child: Padding(
                          padding: const EdgeInsets.only(right: 4),
                          child: _text(
                              '$k.$i.${entry.key}',
                              entry.value,
                              items[i][entry.key],
                              (s) => update(i, entry.key, s),
                              numeric: true))),
              ])
            ])),
      OutlinedButton.icon(
          icon: const Icon(Icons.add),
          label: Text(t('增加双峰', 'Add doublet')),
          onPressed: items.length >= 5
              ? null
              : () {
                  var n = 1;
                  while (items.any((e) => e['label'] == 'D$n')) {
                    n++;
                  }
                  _change(k, [
                    ...items,
                    {
                      'label': 'D$n',
                      'shift': .3 * n,
                      'split': .6 * n,
                      'fwhm': .3
                    }
                  ]);
                }),
    ]);
  }

  Widget _images(Map f) {
    final k = f['key'] as String;
    final sample = values['sample'], point = values['point'];
    final records = (schema!['records'] as List).cast<Map>();
    final photos = (schema!['photos'] as List).cast<Map>();
    if (sample == null)
      return Text(t('请先选择样品编号列。', 'Select an ID column first.'));
    if (photos.isEmpty)
      return Text(t('请向当前样品导入照片，再从表格打开此工具。',
          'Import photos into this sample before pairing.'));
    final existing = (values[k] as List? ?? const []).cast<Map>();
    final freePairs = <Map>[];
    final used = {
      for (final selected in existing)
        for (final p in photos)
          if (selected['asset'] == p['id']) p['digest'] ?? p['id']
    };
    final seen = <String>{};
    final result = <Widget>[];
    for (final row in records) {
      final ids = [
        (row[sample] ?? '').toString().trim(),
        if (point != null) (row[point] ?? '').toString().trim()
      ];
      if (!seen.add(jsonEncode(ids)) || ids.contains(''))
        return Text(t('编号或测点重复、缺失，请调整列。',
            'Missing or repeated sample and spot. Check your columns.'));
      result.add(Padding(
          padding: const EdgeInsets.only(top: 8),
          child: Text(ids.join(' · '))));
      for (final entry in (f['slots'] as Map).entries) {
        bool match(Map item) =>
            jsonEncode(item['key']) == jsonEncode(ids) &&
            item['slot'] == entry.key;
        final old = existing.where(match).firstOrNull?['asset'];
        final eligible = photos
            .where((p) =>
                (p['sample'] == null || p['sample'] == ids.first) &&
                (ids.length == 1 ||
                    p['point'] == null ||
                    p['point'] == ids.last) &&
                (p['modality'] == null || p['modality'] == entry.value) &&
                (old == p['id'] || !used.contains(p['digest'] ?? p['id'])))
            .toList();
        final exact = eligible
            .where((p) =>
                p['sample'] == ids.first &&
                (ids.length == 2
                    ? ids.last == p['point']
                    : p['point'] == null) &&
                p['modality'] == entry.value)
            .toList();
        if (old == null && exact.length == 1) {
          freePairs.add({
            'key': ids,
            'slot': entry.key,
            'asset': exact.single['id'],
            'digest': exact.single['digest'] ?? exact.single['id']
          });
        }
        final options = <String, String>{
          for (final p in eligible)
            p['id'] as String: [
              p['name'],
              p['sample'],
              p['point'],
              p['modality'],
              p['id']
                  .toString()
                  .split('-')
                  .first
                  .padRight(6)
                  .substring(0, 6)
                  .trim()
            ].whereType<String>().join(' · '),
        };
        result.add(Padding(
            padding: const EdgeInsets.only(top: 9),
            child: _select('$k.${jsonEncode(ids)}.${entry.key}',
                _caption(entry.value), options, old, (selected) {
              _change(k, [
                ...existing.where((item) => !match(item)),
                if (selected != null && selected != '')
                  {'key': ids, 'slot': entry.key, 'asset': selected}
              ]);
            }, optional: true)));
      }
    }
    final uniquePairs = freePairs
        .where((p) =>
            freePairs.where((other) => other['digest'] == p['digest']).length ==
            1)
        .toList();
    if (uniquePairs.isNotEmpty) {
      result.insert(
          0,
          OutlinedButton.icon(
            onPressed: () => _change(k, [
              ...existing,
              for (final item in uniquePairs)
                {
                  'key': item['key'],
                  'slot': item['slot'],
                  'asset': item['asset']
                }
            ]),
            icon: const Icon(Icons.link_rounded),
            label: Text(t('按编号、测点和影像类别匹配 ${uniquePairs.length} 张',
                'Match ${uniquePairs.length} by specimen, point and imaging type')),
          ));
    }
    return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch, children: result);
  }

  Future<void> _editLayers(String k) async {
    final next = await showDialog<List>(
        context: context,
        barrierDismissible: false,
        builder: (_) => ObservationLayers(
            english: widget.english,
            photo: schema!['photo'],
            initial: values[k] ?? [],
            insets: widget.operation == 'micro_insets'));
    if (mounted && next != null) _change(k, next);
  }

  Future<void> _neighbors(List rows) async {
    await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
                title: Text(t('候选邻位与周期平移', 'Neighbors and periodic translations')),
                content: SizedBox(
                    width: 550,
                    child: ListView.builder(
                        itemCount: rows.length,
                        shrinkWrap: true,
                        itemBuilder: (_, i) {
                          final n = rows[i];
                          return ListTile(
                              dense: true,
                              leading: Text('#${n['number']}'),
                              title: Text(
                                  "${n['center']} → ${n['label']}   ${(n['distance'] as num).toStringAsFixed(5)} Å"),
                              subtitle:
                                  Text("${n['symmetry_op']}   ${n['shift']}"),
                              trailing: n['selected'] == true
                                  ? const Icon(Icons.done)
                                  : null);
                        })),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(ctx),
                      child: Text(t('关闭', 'Close')))
                ]));
  }

  Widget _control(Map f) {
    final k = f['key'] as String, type = f['type'] as String;
    final name = _caption(f['title'] as String), optional = _optional(f);
    final v = values[k];
    void set(dynamic value) => _change(k, value);
    switch (type) {
      case 'column':
        return _select(k, name, {for (final c in columns) c: c}, v, set,
            optional: optional);
      case 'choice':
        return _select(
            k,
            name,
            Map<String, String>.from(f['choices'])
                .map((id, label) => MapEntry(id, _caption(label))),
            v,
            set,
            optional: optional);
      case 'sources':
        final chosen = (v as List? ?? const []).cast<String>();
        final choices = widget.assets.where((a) =>
            a['id'] != widget.asset['id'] &&
            (f['kind'] == null || a['kind'] == f['kind']));
        return ExpansionTile(
            title: Text(name),
            tilePadding: EdgeInsets.zero,
            subtitle: Text(t('已选 ${chosen.length} 份 · 原件自动包含',
                '${chosen.length} extra sources')),
            children: [
              if (choices.isEmpty)
                Text(t('没有其他可选原件。', 'No other eligible sources.')),
              for (final a in choices)
                CheckboxListTile(
                    title: Text(a['name']),
                    subtitle: Text(a['id'].toString().substring(0, 8)),
                    dense: true,
                    value: chosen.contains(a['id']),
                    onChanged: (on) => set(on == true
                        ? [...chosen, a['id']]
                        : ([...chosen]..remove(a['id'])))),
            ]);
      case 'source':
        return _select(
            k,
            name,
            {
              for (final a in widget.assets)
                if (a['id'] != widget.asset['id'] &&
                    (f['kind'] == null || f['kind'] == a['kind']))
                  a['id'] as String:
                      '${a['name']} · ${a['id'].toString().substring(0, 8)}',
            },
            v,
            set,
            optional: optional);
      case 'bool':
        return CheckboxListTile(
            value: v == true,
            onChanged: set,
            dense: true,
            title: Text(name),
            contentPadding: EdgeInsets.zero);
      case 'doublets':
        return _doublets(k, name);
      case 'images':
        return _images(f);
      case 'shapes':
        return OutlinedButton.icon(
            onPressed: () => _editLayers(k),
            icon: const Icon(Icons.polyline_outlined),
            label: Text(t('编辑图层 · ${(v as List?)?.length ?? 0}',
                'Edit layers · ${v?.length ?? 0}')));
      case 'filters':
        return _filters(k);
      case 'columns':
        final selected = (v as List? ?? const []).cast<String>();
        final used = {
          for (final item in fields)
            if (_visible(item) &&
                item['type'] == 'column' &&
                item['unique'] == true)
              values[item['key']]
        };
        final available = columns.where((c) => !used.contains(c)).toList();
        return ExpansionTile(
            title: Text(name),
            subtitle: Text(
                t('已选 ${selected.length} 列', '${selected.length} selected')),
            tilePadding: EdgeInsets.zero,
            children: [
              Wrap(children: [
                TextButton(
                    onPressed: () => set(available),
                    child: Text(t('全选', 'Select all'))),
                TextButton(
                    onPressed: () => set(
                        available.where((c) => !selected.contains(c)).toList()),
                    child: Text(t('反选', 'Invert'))),
                TextButton(
                    onPressed: () => set(null), child: Text(t('清空', 'Clear'))),
              ]),
              SizedBox(
                  height: 220,
                  child: ListView.builder(
                      primary: false,
                      itemCount: available.length,
                      itemBuilder: (_, i) {
                        final col = available[i];
                        return CheckboxListTile(
                            title: Text(col),
                            dense: true,
                            value: selected.contains(col),
                            onChanged: (on) => set(on == true
                                ? [...selected, col]
                                : ([...selected]..remove(col))));
                      })),
            ]);
      default:
        return _text(
            k, optional ? '$name · ${t("可选", "optional")}' : name, v, set,
            numeric: type == 'number' || type == 'integer');
    }
  }

  Widget _inputs() {
    final theme = Theme.of(context);
    final fs = fields.where(_visible).toList();
    return Scrollbar(
        controller: _scroll,
        child: ListView(
          controller: _scroll,
          padding: const EdgeInsets.fromLTRB(16, 6, 16, 12),
          children: [
            Text(_caption(schema!['hint'].toString()),
                style: theme.textTheme.bodySmall),
            for (var i = 0; i < fs.length; i++) ...[
              if (i == 0 || fs[i]['group'] != fs[i - 1]['group'])
                Padding(
                    padding: const EdgeInsets.only(top: 12),
                    child: Text(_caption(fs[i]['group']),
                        style: theme.textTheme.titleSmall
                            ?.copyWith(color: theme.colorScheme.primary))),
              const SizedBox(height: 13),
              _control(fs[i]),
              if (fs[i]['help'] case final String help)
                Padding(
                    padding: const EdgeInsets.only(top: 4),
                    child:
                        Text(_caption(help), style: theme.textTheme.bodySmall)),
            ],
          ],
        ));
  }

  Widget _output() {
    final reply = proof;
    if (reply == null) {
      return Center(
          child: SingleChildScrollView(
              padding: const EdgeInsets.all(22),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (running)
                    const CircularProgressIndicator()
                  else
                    Icon(
                        error != null
                            ? Icons.warning_amber_outlined
                            : Icons.tune,
                        size: 38),
                  const SizedBox(height: 10),
                  SelectableText(
                      error ??
                          (running
                              ? t('正在计算…', 'Calculating…')
                              : t('选好参数后预览图和数据。',
                                  'Choose inputs to preview the chart and table.')),
                      textAlign: TextAlign.center),
                ],
              )));
    }
    final warnings =
        [if (error != null) error!, ...?reply['warnings'] as List?].join('\n');
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Padding(
          padding: const EdgeInsets.symmetric(horizontal: 12),
          child: Wrap(
              spacing: 6,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                ChoiceChip(
                    label: Text(t('图', 'Chart')),
                    selected: !showTable,
                    onSelected: (_) => setState(() => showTable = false)),
                ChoiceChip(
                    label: Text(t(
                        '表 · ${reply['count']}', 'Table · ${reply['count']}')),
                    selected: showTable,
                    onSelected: (_) => setState(() => showTable = true)),
                if (reply['interaction']?['kind'] == 'voxel' && !showTable)
                  Text(t('点选切片查看体素', 'Pick a voxel on a section')),
                if (reply['interaction']?['neighbors'] case final List rows)
                  TextButton.icon(
                      icon: const Icon(Icons.hub_outlined),
                      onPressed: () => _neighbors(rows),
                      label: Text(t('邻位', 'Neighbors'))),
                if (!showTable)
                  IconButton(
                      tooltip: t('适应窗口', 'Fit to window'),
                      onPressed: () => _viewer.value = Matrix4.identity(),
                      icon: const Icon(Icons.fit_screen_outlined)),
                Text(reply['summary']),
              ])),
      if (warnings.isNotEmpty)
        Container(
            color: Theme.of(context).colorScheme.secondaryContainer,
            constraints: const BoxConstraints(maxHeight: 92),
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
            child: SingleChildScrollView(child: SelectableText(warnings))),
      Expanded(
          child: showTable
              ? SingleChildScrollView(
                  child: SingleChildScrollView(
                      scrollDirection: Axis.horizontal,
                      child: DataTable(columns: [
                        for (final h in reply['headers'])
                          DataColumn(label: Text(h.toString()))
                      ], rows: [
                        for (final row in reply['rows'])
                          DataRow(cells: [
                            for (final v in row)
                              DataCell(SelectableText(v == null
                                  ? '—'
                                  : v is double
                                      ? v.toStringAsPrecision(8)
                                      : v.toString())),
                          ])
                      ])))
              : ResearchFigure(
                  reply: reply,
                  viewer: _viewer,
                  pick: _pickVoxel,
                  english: widget.english)),
      if (showTable && reply['count'] > reply['rows'].length)
        Text(t('预览前 200 行，导出完整结果。',
            'Showing 200 rows. Export includes all rows.')),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return PopScope(
        canPop: !saving,
        child: Dialog(
          insetPadding:
              const EdgeInsets.symmetric(horizontal: 18, vertical: 18),
          clipBehavior: Clip.antiAlias,
          child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 1320, maxHeight: 880),
              child: Column(children: [
                ListTile(
                  leading: Icon(
                      commandIcons[widget.operation] ?? Icons.science_outlined,
                      color: theme.colorScheme.primary),
                  title: Text(_title,
                      maxLines: 1, overflow: TextOverflow.ellipsis),
                  subtitle: Tooltip(
                      message: widget.asset['name'],
                      child: Text(widget.asset['name'],
                          maxLines: 1, overflow: TextOverflow.ellipsis)),
                  trailing: IconButton(
                      onPressed: saving ? null : () => Navigator.pop(context),
                      tooltip:
                          MaterialLocalizations.of(context).closeButtonTooltip,
                      icon: const Icon(Icons.close)),
                ),
                if (loading || running || saving)
                  const LinearProgressIndicator()
                else
                  const Divider(height: 2),
                Expanded(
                    child: loading
                        ? const Center(child: CircularProgressIndicator())
                        : schema == null
                            ? Center(
                                child: Column(
                                    mainAxisSize: MainAxisSize.min,
                                    children: [
                                    Text(error ?? ''),
                                    TextButton(
                                        onPressed: _load,
                                        child: Text(t('重试', 'Retry')))
                                  ]))
                            : AbsorbPointer(
                                absorbing: saving,
                                child: LayoutBuilder(builder: (_, box) {
                                  if (box.maxWidth < 680) {
                                    return Column(children: [
                                      Expanded(flex: 4, child: _inputs()),
                                      const Divider(height: 1),
                                      Expanded(flex: 5, child: _output()),
                                    ]);
                                  }
                                  return Row(
                                      crossAxisAlignment:
                                          CrossAxisAlignment.stretch,
                                      children: [
                                        SizedBox(
                                            width:
                                                box.maxWidth < 900 ? 292 : 342,
                                            child: _inputs()),
                                        const VerticalDivider(width: 1),
                                        Expanded(child: _output()),
                                      ]);
                                }))),
                const Divider(height: 1),
                Padding(
                    padding: const EdgeInsets.all(10),
                    child: Row(children: [
                      Expanded(
                          child: Text(
                              saving
                                  ? t('正在归档…', 'Saving…')
                                  : proof == null
                                      ? _nextInput
                                      : widget.workflow
                                          ? t('仅应用参数', 'Apply options only')
                                          : t('归档后可排版导出',
                                              'Publish after saving'),
                              maxLines: 2,
                              overflow: TextOverflow.ellipsis,
                              style: theme.textTheme.bodySmall)),
                      if (_volume != null)
                        OutlinedButton.icon(
                            onPressed: _volume!.stopping ? null : _stopVolume,
                            icon: const Icon(Icons.stop_circle_outlined),
                            label: Text(_volume!.stopping
                                ? t('正在停止…', 'Stopping…')
                                : t('取消', 'Cancel')))
                      else
                        OutlinedButton.icon(
                            onPressed: schema == null || running || saving
                                ? null
                                : _preview,
                            icon: const Icon(Icons.preview_outlined),
                            label: Text(t('预览', 'Preview'))),
                      const SizedBox(width: 8),
                      FilledButton.icon(
                          onPressed:
                              proof == null || running || saving ? null : _save,
                          icon: Icon(widget.workflow
                              ? Icons.done
                              : Icons.inventory_2_outlined),
                          label: Text(widget.workflow
                              ? t('应用到节点', 'Apply to node')
                              : t('归档', 'Save'))),
                    ])),
              ])),
        ));
  }
}
