import 'dart:convert';
import 'package:flutter/material.dart';
import '../api.dart';
import 'scientific_labels.dart';
import 'microscopy.dart' show microPath;

const _gemLabels = {
  '测量信息': 'Acquisition',
  '折射率与密度': 'Refractive index and relative density',
  '肉眼与显微观察': 'Visual and microscopic observations',
  '观察者': 'Observer',
  '样品编号': 'Specimen ID',
  '测点': 'Point',
  '测次': 'Run',
  '测量方向': 'Direction',
  '处理状态': 'Treatment',
  '折射率下限': 'Lower refractive index',
  '折射率上限': 'Upper refractive index',
  '折射率测量条件': 'Refractometer settings',
  '双折射实测值': 'Measured birefringence',
  '相对密度': 'Relative density',
  '密度测法': 'Relative density method',
  '多色性': 'Pleochroism',
  '长波荧光': 'Long-wave fluorescence',
  '短波荧光': 'Short-wave fluorescence',
  '荧光条件': 'Fluorescence settings',
  '显微条件': 'Imaging conditions',
  '包裹体类别': 'Inclusion type',
  '包裹体描述': 'Inclusion description',
  '备注': 'Notes',
};
String gemLabel(String zh, bool english) => english ? _gemLabels[zh] ?? zh : gemFieldName(zh);

/// Optional references are archived with the observation. Do not copy files
/// into measurement data or infer a spatial correspondence to the image.
class GemLinks extends StatefulWidget {
  const GemLinks(
      {super.key,
      required this.api,
      required this.project,
      required this.english,
      required this.selected,
      required this.enabled,
      required this.changed});
  final Api api;
  final String project;
  final bool english, enabled;
  final List<Map<String, String>> selected;
  final ValueChanged<List<Map<String, String>>> changed;
  @override
  State<GemLinks> createState() => _GemLinksState();
}

class _GemLinksState extends State<GemLinks> {
  String t(String zh, String en) => widget.english ? en : zh;
  String? error;
  bool loading = false;
  Future<void> choose() async {
    final id = widget.project;
    setState(() {
      error = null;
      loading = true;
    });
    try {
      final sample = await widget.api
          .getJson('/api/desktop/project?id=${Uri.encodeQueryComponent(id)}');
      if (!mounted || widget.project != id || !widget.enabled) return;
      if (sample['id'] != id)
        throw FormatException(t('样品已变化。', 'The sample changed.'));
      const techniques = {
        'raman': 'Raman',
        'ir': 'IR',
        'uvvis': 'UV–Vis–NIR',
        'xrd': 'XRD',
        'structure': 'CIF',
        'gsas_cif': 'GSAS-II CIF'
      };
      final options = [
        for (final a in (sample['assets'] as List).whereType<Map>())
          if (techniques.containsKey(a['kind'])) a
      ];
      final chosen = {for (final e in widget.selected) e['id']!: e['sha256']!};
      setState(() => loading = false);
      final result = await showDialog<List<Map<String, String>>>(
          context: context,
          builder: (context) => StatefulBuilder(builder: (context, refresh) {
                final unavailable = chosen.keys.any((id) => !options
                    .any((a) => a['id'] == id && a['sha256'] == chosen[id]));
                return AlertDialog(
                    title: Text(
                        t('关联同一样品的原件', 'Link source files in this sample')),
                    content: SizedBox(
                        width: 495,
                        height: 330,
                        child: Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              Text(t('最多 32 份。仅供追溯，不用作显微计算输入。',
                                  'Up to 32 references. These files are not inputs to the measurement.')),
                              if (unavailable)
                                Text(t('部分原件已变化，请清除后重新选择。',
                                    'A source changed. Clear and select again.')),
                              if (options.isEmpty)
                                Text(t('此样品暂无光谱、CIF 或 XRD。',
                                    'No spectra, CIF or XRD in this sample.')),
                              Expanded(
                                  child: ListView.builder(
                                      itemCount: options.length,
                                      itemBuilder: (context, i) {
                                        final file = options[i],
                                            key = file['id'] as String,
                                            digest = file['sha256'] as String;
                                        final included = chosen[key] == digest;
                                        return CheckboxListTile(
                                            key: ValueKey('gem-link-$key'),
                                            value: included,
                                            title: Text(
                                                '${techniques[file['kind']]} · ${file['name']}'),
                                            subtitle: Text('SHA-256 $digest',
                                                maxLines: 1,
                                                overflow:
                                                    TextOverflow.ellipsis),
                                            onChanged: !included &&
                                                    chosen.length >= 32
                                                ? null
                                                : (v) => refresh(() {
                                                      if (v == true) {
                                                        chosen[key] = digest;
                                                      } else {
                                                        chosen.remove(key);
                                                      }
                                                    }));
                                      }))
                            ])),
                    actions: [
                      TextButton(
                          onPressed: chosen.isEmpty
                              ? null
                              : () => refresh(chosen.clear),
                          child: Text(t('清空', 'Clear'))),
                      TextButton(
                          onPressed: () => Navigator.pop(context),
                          child: Text(t('取消', 'Cancel'))),
                      FilledButton(
                          key: const Key('gem-link-confirm'),
                          onPressed: unavailable
                              ? null
                              : () => Navigator.pop(context, [
                                    for (final e in chosen.entries)
                                      {'id': e.key, 'sha256': e.value}
                                  ]),
                          child: Text(t('确认关联', 'Confirm links'))),
                    ]);
              }));
      if (mounted && widget.project == id && widget.enabled && result != null)
        widget.changed(result);
    } catch (e) {
      if (mounted) setState(() => error = e.toString());
    } finally {
      if (mounted) setState(() => loading = false);
    }
  }

  @override
  Widget build(BuildContext context) =>
      Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        OutlinedButton.icon(
            key: const Key('gem-links'),
            onPressed: widget.enabled && !loading ? choose : null,
            icon: const Icon(Icons.link),
            label: Text(t('关联光谱 / CIF / XRD · ${widget.selected.length}',
                'Link spectra / CIF / XRD · ${widget.selected.length}'))),
        if (loading) const LinearProgressIndicator(),
        if (error != null)
          Text(error!,
              style: TextStyle(color: Theme.of(context).colorScheme.error)),
      ]);
}

class GemDialog extends StatefulWidget {
  const GemDialog(
      {super.key,
      required this.api,
      required this.project,
      this.english = false,
      required this.name});
  final Api api;
  final bool english;
  final String project, name;
  @override
  State<GemDialog> createState() => _GemDialogState();
}

class _GemDialogState extends State<GemDialog> {
  final fields = <String, String>{};
  String? photo, error;
  Map? inspected;
  List<Map<String, String>> related = [];
  String t(String zh, String en) => widget.english ? en : zh;
  bool busy = false;

  Future<void> run(Future<void> Function() action) async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      await action();
    } catch (e) {
      if (mounted) setState(() => error = e.toString());
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> pick() async {
    final reply = await widget.api.getJson('/api/pick?kind=photo');
    final paths = reply['paths'] as List;
    if (!mounted || paths.isEmpty) return;
    final path = paths.first as String;
    final view = await widget.api
        .postJson(microPath, {'action': 'inspect', 'photo': path}) as Map;
    if (mounted)
      setState(() {
        photo = path;
        inspected = view;
      });
  }

  String? get measurementIssue {
    for (final key in ['折射率下限', '折射率上限', '双折射实测值', '相对密度']) {
      final raw = fields[key] ?? '';
      if (raw.isEmpty) continue;
      final value = double.tryParse(raw);
      final zeroAllowed = key == '双折射实测值';
      if (value == null ||
          !value.isFinite ||
          value < 0 ||
          !zeroAllowed && value == 0) {
        return t('${gemFieldName(key)}请输入${zeroAllowed ? "非负数" : "正数"}，未知时留空。',
            '${gemLabel(key, true)} must be ${zeroAllowed ? "nonnegative" : "positive"}. Leave blank if unknown.');
      }
    }
    final lo = double.tryParse(fields['折射率下限'] ?? '');
    final hi = double.tryParse(fields['折射率上限'] ?? '');
    if (lo != null && hi != null && lo > hi)
      return t('折射率下限不能高于上限。',
          'The lower refractive index cannot exceed the upper one.');
    return null;
  }

  Future<void> save() async {
    if (measurementIssue != null) return;
    final result = await widget.api.postJson('/api/desktop/project/observe', {
      'project': widget.project,
      'fields': fields,
      if (related.isNotEmpty) 'related': related,
      'photo': photo,
      if (photo != null) 'photo_sha256': inspected?['photo_sha256'],
    });
    if (mounted) Navigator.pop(context, result);
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
          title: Text('${t('宝石观察', 'Gem observation')} · ${widget.name}'),
          content: SizedBox(
              width: 680,
              child: SingleChildScrollView(
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                    Text(t('未知项留空。双折射率仅记录实测值，折射率上下限不会自动相减。',
                        'Leave unknowns blank. Enter measured birefringence separately.')),
                    for (final group in const {
                      '测量信息': ['样品编号', '观察者', '测点', '测次', '测量方向', '处理状态'],
                      '折射率与密度': [
                        '折射率下限',
                        '折射率上限',
                        '折射率测量条件',
                        '双折射实测值',
                        '相对密度',
                        '密度测法'
                      ],
                      '肉眼与显微观察': [
                        '多色性',
                        '长波荧光',
                        '短波荧光',
                        '荧光条件',
                        '显微条件',
                        '包裹体类别',
                        '包裹体描述',
                        '备注'
                      ],
                    }.entries) ...[
                      Padding(
                          padding: const EdgeInsets.symmetric(vertical: 12),
                          child: Text(gemLabel(group.key, widget.english),
                              style: Theme.of(context).textTheme.titleSmall)),
                      Wrap(spacing: 10, runSpacing: 10, children: [
                        for (final label in group.value)
                          SizedBox(
                              width: 208,
                              child: TextFormField(
                                key: ValueKey('gem-observation-$label'),
                                enabled: !busy,
                                maxLength: label == '样品编号' ? 32 : null,
                                decoration: InputDecoration(
                                    labelText: gemLabel(label, widget.english),
                                    counterText: '',
                                    border: const OutlineInputBorder(),
                                    isDense: true),
                                onChanged: (v) => setState(() {
                                  fields[label] = v.trim();
                                  error = null;
                                }),
                              )),
                      ]),
                    ],
                    const SizedBox(height: 12),
                    GemLinks(
                        api: widget.api,
                        project: widget.project,
                        english: widget.english,
                        enabled: !busy,
                        selected: related,
                        changed: (v) => setState(() => related = v)),
                    const SizedBox(height: 6),
                    OutlinedButton.icon(
                        onPressed: busy ? null : () => run(pick),
                        icon: const Icon(Icons.add_photo_alternate_outlined),
                        label: Text(photo == null
                            ? t('添加包裹体照片', 'Add photo')
                            : t('更换照片', 'Change photo'))),
                    if (photo != null)
                      Row(children: [
                        Expanded(
                            child: Image.memory(
                                base64Decode(inspected!['image']),
                                height: 125,
                                cacheWidth: 400,
                                fit: BoxFit.contain,
                                errorBuilder: (_, __, ___) =>
                                    Text(t('无法预览照片', 'Preview unavailable')))),
                        IconButton(
                            onPressed: busy
                                ? null
                                : () => setState(() {
                                      photo = null;
                                      inspected = null;
                                    }),
                            icon: const Icon(Icons.close)),
                      ]),
                  ]))),
          actions: [
            if ((measurementIssue ?? error) case final String issue)
              Text(issue,
                  style: TextStyle(color: Theme.of(context).colorScheme.error)),
            TextButton(
                onPressed: busy ? null : () => Navigator.pop(context),
                child: Text(t('取消', 'Cancel'))),
            FilledButton(
                onPressed:
                    busy || measurementIssue != null ? null : () => run(save),
                child: Text(busy
                    ? t('处理中…', 'Working…')
                    : t('保存观察表', 'Save observation'))),
          ]);
}
