import 'package:flutter/material.dart';
import '../api.dart';
import 'peak_review.dart';
import 'fit_parameters.dart';
import 'fit_limits.dart';
import 'tool_drafts.dart';
import 'fit_seed_editor.dart';
import 'dart:convert';

class FitDialog extends StatefulWidget {
  const FitDialog(
      {super.key,
      required this.api,
      required this.project,
      required this.asset,
      this.parent});
  final Api api;
  final String project;
  final Map<String, dynamic> asset;
  final Map<String, dynamic>? parent;
  @override
  State<FitDialog> createState() => _FitDialogState();
}

// First index >= value, or > value when locating the inclusive upper boundary.
int _bound(List xs, double value, {bool upper = false}) {
  int lo = 0, hi = xs.length;
  while (lo < hi) {
    final mid = (lo + hi) ~/ 2;
    if (xs[mid] < value || (upper && xs[mid] == value)) {
      lo = mid + 1;
    } else {
      hi = mid;
    }
  }
  return lo;
}

class _FitDialogState extends State<FitDialog> {
  static const labels = {
    'lo': '起点',
    'hi': '终点',
    'distance': '最小峰距',
    'max_peaks': '峰数上限',
    'threshold': '峰高阈值 (%)'
  };
  final fields = <String, TextEditingController>{};
  late final Map old = widget.parent?['params'] ?? {};
  late final Map meta = widget.asset['metadata'];
  late final bool fromPrep = widget.parent?['operation'] == 'preprocess';
  late final Map? preparation = fromPrep ? old : old['preparation'];
  late final List range = fromPrep
      ? [
          widget.parent!['data']['rows'].first['x'],
          widget.parent!['data']['rows'].last['x']
        ]
      : widget.parent?['data']?['prepared_range'] ?? meta['range'];
  late int channel = old['channel'] ?? 0;
  late String shape = old['shape'] ?? 'pseudo_voigt',
      background = old['background'] ?? 'const';
  late bool shareWidth = old['share_width'] ?? false;
  late bool shareEta = old['share_eta'] ?? false;
  final drafts = <int, List<SeedRow>>{};
  late List<SeedRow> seeds = <SeedRow>[
    for (final row in old['initial_peaks'] ?? []) Map<String, dynamic>.from(row)
  ];
  Map? source;
  String? error;
  bool saving = false;
  static const _numeric = ['center', 'height', 'fwhm'];
  final _inputs = Expando<Map<String, String>>();

  // Keep incomplete input, including a lone "-" or exponent, outside the
  // numerical payload. It must round-trip without introducing JSON NaN.
  Map<String, dynamic> _snapshot(SeedRow row) => {
        for (final key in _numeric)
          key: _inputs[row]?[key] ?? row[key]?.toString() ?? '',
        'fixed': row['fixed'] ?? false,
        for (final key in ['shape', 'bounds', 'area_ratio'])
          if (row[key] != null) key: row[key],
      };

  SeedRow? _readPeak(dynamic saved) {
    if (saved is! Map ||
        saved['fixed'] is! bool ||
        _numeric.any((k) => saved[k] is! String) ||
        (saved['shape'] != null && !peakShapes.containsKey(saved['shape'])))
      return null;
    final bounds = saved['bounds'], ratio = saved['area_ratio'];
    if (bounds != null) {
      if (bounds is! Map) return null;
      for (final entry in bounds.entries) {
        final pair = entry.value;
        if (!_numeric.contains(entry.key) ||
            pair is! List ||
            pair.length != 2 ||
            pair.any((v) => v is! num || !v.isFinite) ||
            pair.first >= pair.last ||
            (entry.key != 'center' && pair.first <= 0)) return null;
      }
    }
    if (ratio != null &&
        (ratio is! num ||
            !ratio.isFinite ||
            ratio <= 0 ||
            bounds?['height'] != null)) return null;

    final row = <String, dynamic>{
      for (final key in _numeric) key: double.tryParse(saved[key]),
      'fixed': saved['fixed'],
      for (final key in ['shape', 'bounds', 'area_ratio'])
        if (saved[key] != null) key: saved[key],
    };
    _inputs[row] = {for (final key in _numeric) key: saved[key] as String};
    return row;
  }

  void _restore() {
    final data = ToolDraftScope.restore(context, 'fit');
    if (data == null) return;
    final values = data['fields'], saved = data['peaks'];
    final active = data['channel'];
    final count = (meta['channels'] as List).length;
    if (values is! Map ||
        labels.keys.any((key) => values[key] is! String) ||
        !peakShapes.containsKey(data['shape']) ||
        !const ['const', 'linear', 'none', 'exponential']
            .contains(data['background']) ||
        data['shareWidth'] is! bool ||
        data['shareEta'] is! bool ||
        active is! int ||
        saved is! Map ||
        !saved.containsKey('$active') ||
        (preparation != null && (active != channel || saved.length != 1)))
      return;
    final restored = <int, List<SeedRow>>{};
    for (final entry in saved.entries) {
      final idx = int.tryParse(entry.key.toString());
      final rows = entry.value;
      if (idx == null ||
          idx < 0 ||
          idx >= count ||
          entry.key != '$idx' ||
          rows is! List ||
          rows.length > 8) return;
      final list = <SeedRow>[];
      for (final item in rows) {
        final row = _readPeak(item);
        if (row == null) return;
        list.add(row);
      }
      restored[idx] = list;
    }
    for (final e in fields.entries) {
      e.value.text = values[e.key];
    }
    channel = active;
    shape = data['shape'];
    background = data['background'];
    shareWidth = data['shareWidth'];
    shareEta = data['shareEta'];
    seeds = restored.remove(active)!;
    drafts.addAll(restored);
  }

  void _publish() {
    ToolDraftScope.read(context)?.onChanged({
      'tool': 'fit',
      'version': 1,
      'fields': {for (final e in fields.entries) e.key: e.value.text},
      'channel': channel,
      'shape': shape,
      'background': background,
      'shareWidth': shareWidth,
      'shareEta': shareEta,
      'peaks': {
        '$channel': seeds.map(_snapshot).toList(),
        for (final e in drafts.entries)
          '${e.key}': e.value.map(_snapshot).toList(),
      },
    });
  }

  void _edit(VoidCallback change) {
    setState(change);
    _publish();
  }

  @override
  void initState() {
    super.initState();
    final defaults = {
      'lo': range.first,
      'hi': range.last,
      'max_peaks': 4,
      'threshold': 7,
      'distance': ''
    };
    for (final key in labels.keys) {
      fields[key] =
          TextEditingController(text: (old[key] ?? defaults[key]).toString());
    }
    _restore();
    load();
  }

  @override
  void dispose() {
    for (final controller in fields.values) {
      controller.dispose();
    }
    super.dispose();
  }

  Future<Map> fetchSource(int requested, {List<double>? window}) async {
    final data = await widget.api.postJson('/api/desktop/project/fit-source', {
      'project': widget.project,
      'asset': widget.asset['id'],
      if (fromPrep)
        'processedResult': widget.parent!['id']
      else if (preparation != null)
        'preparation': preparation,
      'channel': requested,
      if (window != null) 'peakWindow': window,
    }) as Map;
    if (data['channel'] != requested)
      throw const FormatException('通道已变化，请重新加载。');
    if (window != null) {
      final range = data['peakWindow'];
      final curve = data['series']?.single;
      final x = curve?['x'];
      if (range is! List ||
          range.length != 2 ||
          range[0] != window[0] ||
          range[1] != window[1] ||
          x is! List ||
          x.length < 10 ||
          x.length > 5000 ||
          x.length != curve['y']?.length ||
          x.first < window.first ||
          x.last > window.last) {
        throw const FormatException('请使用支持全分辨率区间的分析服务。');
      }
    }
    return data;
  }

  Future<void> editSeeds(double lo, double hi, int limit) async {
    FocusScope.of(context).unfocus();
    final requested = channel;
    final edited = await editFitSeeds(context,
        fetch: () => fetchSource(requested, window: [lo, hi]),
        initial: seeds,
        limit: limit,
        shareWidth: shareWidth,
        noBackground: background == 'none');
    if (!mounted || edited == null || channel != requested) return;
    _edit(() {
      seeds = edited;
      error = null;
    });
  }

  Future<void> load() async {
    final requested = channel;
    setState(() {
      source = null;
      error = null;
    });
    try {
      final data = await fetchSource(requested);
      if (mounted && requested == channel) setState(() => source = data);
    } catch (e) {
      if (mounted && requested == channel) setState(() => error = e.toString());
    }
  }

  void select(double start, double end) {
    final xs = source!['samples'] as List;
    num nearest(double value) {
      final i = _bound(xs, value);
      if (i == xs.length) return xs.last;
      return i > 0 && value - xs[i - 1] < xs[i] - value ? xs[i - 1] : xs[i];
    }

    _edit(() {
      fields['lo']!.text = nearest(start).toString();
      fields['hi']!.text = nearest(end).toString();
      error = null;
    });
  }

  Future<void> save(Map<String, dynamic> options) async {
    FocusScope.of(context).unfocus();
    setState(() {
      saving = true;
      error = null;
    });
    try {
      final reply = await ToolDraftScope.whileBusy(
          context,
          () => widget.api.postJson('/api/desktop/project/analyze', {
                'project': widget.project,
                'asset': widget.asset['id'],
                'operation': 'fit',
                if (widget.parent != null) 'parent': widget.parent!['id'],
                'options': options
              })) as Map<String, dynamic>;
      if (mounted) {
        ToolDraftScope.read(context)?.onChanged(null);
        Navigator.pop(context, reply);
      }
    } catch (e) {
      if (mounted)
        setState(() {
          saving = false;
          error = e.toString();
        });
    }
  }

  @override
  Widget build(BuildContext context) {
    final channels = meta['channels'] as List;
    final values = {
      for (final e in fields.entries) e.key: double.tryParse(e.value.text)
    };
    // An omitted distance on a new fit lets the engine cap its default at hi-lo.
    final automatic = (widget.parent == null || fromPrep) &&
        fields['distance']!.text.trim().isEmpty;
    if (automatic) values.remove('distance');
    final hasEta = seeds.isEmpty
        ? shape == 'pseudo_voigt'
        : seeds.any((s) => (s['shape'] ?? shape) == 'pseudo_voigt');
    final options = <String, dynamic>{
      ...values,
      'channel': channel,
      'shape': shape,
      if (shareWidth || old.containsKey('share_width'))
        'share_width': shareWidth,
      if (shareEta || old.containsKey('share_eta'))
        'share_eta': hasEta && shareEta,
      if (seeds.isNotEmpty || old.containsKey('initial_peaks'))
        'initial_peaks': seeds,
      'background': background
    };
    final dirty = widget.parent != null &&
        !fromPrep &&
        options.entries.any((e) => e.key == 'initial_peaks'
            ? seeds.any((r) => r.values.any((v) => v is num && !v.isFinite)) ||
                jsonEncode(seeds) != jsonEncode(old['initial_peaks'] ?? [])
            : old[e.key] != e.value);
    final lo = values['lo'], hi = values['hi'];
    final xs = source?['samples'] as List?;
    final valid = lo != null &&
        hi != null &&
        lo >= range.first &&
        hi <= range.last &&
        lo < hi;
    final count =
        valid && xs != null ? _bound(xs, hi, upper: true) - _bound(xs, lo) : 0;
    String? issue;
    if (!valid) {
      issue = '起点须小于终点，且在 ${range.first}–${range.last} 内。';
    } else if (xs != null && (count < 10 || count > 5000)) {
      issue = '拟合需要 10–5,000 个采样点，请调整区间。';
    } else if (values.values.any((v) => v == null || !v.isFinite)) {
      issue = '请输入有限数值。';
    } else if (!automatic &&
        (values['distance']! < 0 || values['distance']! > hi - lo)) {
      issue = '最小峰距须在 0 与区间宽度之间。';
    } else if (values['max_peaks']! < 1 ||
        values['max_peaks']! > 8 ||
        values['max_peaks']! % 1 != 0) {
      issue = '峰数上限须为 1–8 的整数。';
    } else if (values['threshold']! < 0 || values['threshold']! > 100) {
      issue = '峰高阈值须在 0–100% 之间。';
    }
    if (issue == null &&
        (seeds.length > values['max_peaks']! ||
            seeds.any((r) =>
                ['center', 'height', 'fwhm']
                    .any((k) => r[k] == null || !(r[k] as num).isFinite) ||
                r['center'] < lo! ||
                r['center'] > hi! ||
                r['height'] <= 0 ||
                r['fwhm'] <= 0))) {
      issue = '初始峰数不得超过上限，峰位须在拟合区间内，峰高和半高全宽须为正数。';
    }
    if (issue == null) {
      for (final entry in seeds.indexed) {
        final row = entry.$2;
        const titles = {'center': '峰位', 'height': '峰高', 'fwhm': '半高全宽'};
        for (final k in _numeric) {
          final pair = row['bounds']?[k];
          if (pair != null && (row[k] < pair.first || row[k] > pair.last)) {
            issue =
                '第 ${entry.$1 + 1} 峰${titles[k]}超出上下界 ${pair.first}–${pair.last}，请修改初值或约束。';
            break;
          }
        }
        if (issue != null) break;
      }
    }
    final warning = TextStyle(color: Theme.of(context).colorScheme.error);
    return PopScope(
        canPop: !saving,
        child: AlertDialog(
            title: Text(dirty ? '分峰拟合 · 待重算' : '分峰拟合'),
            content: SizedBox(
                width: 680,
                child: SingleChildScrollView(
                    child: AbsorbPointer(
                        absorbing: saving,
                        child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              if (widget.parent != null && !fromPrep)
                                Text(
                                    '原结果 v${old["provenance"]?["version"] ?? "?"} · ${old["lo"]}–${old["hi"]} · ${widget.parent!["data"]["summary"]}'),
                              if (dirty)
                                Text('原峰表和残差仅适用于原参数。重算将保存新版本。', style: warning),
                              if (preparation != null)
                                const Text('使用预处理谱 · 请检查是否仍需拟合背景。'),
                              if (channels.length > 1 && preparation == null)
                                DropdownButton<int>(
                                    isExpanded: true,
                                    value: channel,
                                    items: [
                                      for (var i = 0; i < channels.length; i++)
                                        DropdownMenuItem(
                                            value: i, child: Text(channels[i]))
                                    ],
                                    onChanged: (v) {
                                      if (v != null && v != channel) {
                                        drafts[channel] = seeds;
                                        seeds = drafts.remove(v) ?? <SeedRow>[];
                                        channel = v;
                                        load();
                                        _publish();
                                      }
                                    }),
                              if (source != null) ...[
                                Text(
                                    '${preparation == null ? "原谱" : "处理谱"} · 横向拖选区间，边界吸附至最近采样点'),
                                FitSourcePlot(
                                    source: source!,
                                    window: valid ? (lo, hi) : null,
                                    select: select),
                                Wrap(
                                    crossAxisAlignment:
                                        WrapCrossAlignment.center,
                                    children: [
                                      Text('区间内 $count / ${xs!.length} 点'),
                                      TextButton(
                                          onPressed: () => select(
                                              xs.first.toDouble(),
                                              xs.last.toDouble()),
                                          child: const Text('全谱')),
                                      TextButton.icon(
                                          icon: const Icon(
                                              Icons.add_location_alt_outlined),
                                          onPressed: issue != null
                                              ? null
                                              : () => editSeeds(lo!, hi!,
                                                  values['max_peaks']!.toInt()),
                                          label: const Text('图上选峰')),
                                      if (widget.parent != null && !fromPrep)
                                        TextButton(
                                            onPressed: () => _edit(() {
                                                  fields['lo']!.text =
                                                      old['lo'].toString();
                                                  fields['hi']!.text =
                                                      old['hi'].toString();
                                                  error = null;
                                                }),
                                            child: const Text('恢复原区间')),
                                    ]),
                              ] else if (error == null)
                                const LinearProgressIndicator()
                              else
                                TextButton(
                                    onPressed: load,
                                    child: const Text('重新加载原谱')),
                              Wrap(spacing: 12, runSpacing: 12, children: [
                                for (final e in fields.entries)
                                  SizedBox(
                                      width: 118,
                                      child: TextField(
                                          controller: e.value,
                                          decoration: InputDecoration(
                                              labelText: labels[e.key],
                                              hintText: e.key == 'distance' &&
                                                      (widget.parent == null ||
                                                          fromPrep)
                                                  ? '自动'
                                                  : null),
                                          onChanged: (_) =>
                                              _edit(() => error = null))),
                              ]),
                              Wrap(spacing: 16, children: [
                                DropdownButton<String>(
                                    value: shape,
                                    items: const [
                                      DropdownMenuItem(
                                          value: 'pseudo_voigt',
                                          child: Text('伪 Voigt · 自由混合')),
                                      DropdownMenuItem(
                                          value: 'gaussian',
                                          child: Text('高斯峰')),
                                      DropdownMenuItem(
                                          value: 'lorentzian',
                                          child: Text('洛伦兹峰')),
                                      DropdownMenuItem(
                                          value: 'voigt',
                                          child: Text('Voigt 卷积')),
                                      DropdownMenuItem(
                                          value: 'split_gaussian',
                                          child: Text('非对称高斯峰'))
                                    ],
                                    onChanged: (v) => _edit(() {
                                          shape = v!;
                                          error = null;
                                        })),
                                DropdownButton<String>(
                                    value: background,
                                    items: const [
                                      DropdownMenuItem(
                                          value: 'const', child: Text('常数背景')),
                                      DropdownMenuItem(
                                          value: 'linear', child: Text('线性背景')),
                                      DropdownMenuItem(
                                          value: 'exponential',
                                          child: Text('指数衰减背景')),
                                      DropdownMenuItem(
                                          value: 'none', child: Text('无背景项'))
                                    ],
                                    onChanged: (v) => _edit(() {
                                          background = v!;
                                          error = null;
                                        })),
                              ]),
                              Wrap(
                                  crossAxisAlignment: WrapCrossAlignment.center,
                                  children: [
                                    Checkbox(
                                        value: shareWidth,
                                        onChanged: (v) => _edit(() {
                                              shareWidth = v!;
                                              error = null;
                                            })),
                                    const Text('共享半高全宽'),
                                    if (hasEta) ...[
                                      Checkbox(
                                          value: shareEta,
                                          onChanged: (v) => _edit(() {
                                                shareEta = v!;
                                                error = null;
                                              })),
                                      const Text('共享混合系数 η')
                                    ]
                                  ]),
                              if (background == 'exponential')
                                const Text(
                                    '实验性 · A exp[−k(x−x₀)]，x₀ 为区间内最小采样坐标。'
                                    '起始强度 A、衰减率 k 均非负，与各峰共同拟合，无常数项。'
                                    '横轴递增时背景衰减，反向显示不改变计算。'),
                              if (background == 'exponential' ||
                                  shape == 'voigt' ||
                                  shape == 'split_gaussian' ||
                                  seeds.any((s) =>
                                      s['shape'] != null ||
                                      s['bounds'] != null ||
                                      s['area_ratio'] != null))
                                const Text(
                                    '实验性约束拟合 · 初始峰序号按初始峰位升序确定，结果峰号按拟合峰位排列。'),
                              PeakSeeds(
                                  rows: seeds,
                                  axis: source?['axis'] ?? meta['axis'] ?? '',
                                  signal: meta['conditions']
                                          ?['intensity_unit'] ??
                                      '',
                                  rawInputs: _inputs,
                                  changed: () => _edit(() => error = null),
                                  add: !valid || seeds.length >= 8
                                      ? null
                                      : () => _edit(() {
                                            error = null;
                                            seeds.add({
                                              'center': (lo + hi) / 2,
                                              'height': 1.0,
                                              'fwhm':
                                                  shareWidth && seeds.isNotEmpty
                                                      ? seeds.first['fwhm']
                                                      : (hi - lo) / 10,
                                              'fixed': false
                                            });
                                          })),
                            ])))),
            actions: [
              if (error != null || issue != null)
                Text(error ?? issue!, style: warning),
              TextButton(
                  onPressed: saving
                      ? null
                      : () {
                          if (!ToolDraftScope.requestClose(context))
                            Navigator.pop(context);
                        },
                  child: const Text('取消')),
              FilledButton(
                  onPressed: saving || source == null || issue != null
                      ? null
                      : () => save(options),
                  child: Text(saving
                      ? '正在拟合…'
                      : dirty
                          ? '重算并保存新版本'
                          : '分析并保存'))
            ]));
  }
}
