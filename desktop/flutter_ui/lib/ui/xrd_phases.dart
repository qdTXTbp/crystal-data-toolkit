import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'tool_drafts.dart';
import '../api.dart';
import 'preset_buttons.dart';

double xrdNumber(dynamic v, String key) {
  final n = double.tryParse(v.toString().trim().replaceAll('−', '-'));
  if (n == null || !n.isFinite) throw FormatException('请填写有效数值 · $key');
  return n;
}

class PhasesDialog extends StatefulWidget {
  const PhasesDialog(
      {super.key,
      required this.api,
      required this.asset,
      required this.catalog,
      this.previous});
  final Api api;
  final Map asset;
  final List catalog;
  final Map? previous;
  @override
  State<PhasesDialog> createState() => _PhasesDialogState();
}

class _PhasesDialogState extends State<PhasesDialog> {
  @override
  void initState(){
    super.initState();
    final d=ToolDraftScope.restore(context,'xrd');
    if(d==null)return;
    channel=d['channel'];background=d['background'];variable=d['variable'];
    fields.addAll((d['fields'] as Map).cast<String,dynamic>());
    picked.clear();
    for(final p in (d['picked'] as List).cast<Map>()){
      if(widget.catalog.any((a)=>a['id']==p['id']&&a['project']==p['project'])){
        picked[p['id']]=Map.of(p);
      }else{error='部分参考相已变化，请重新选择并核对。';}
    }
  }
  void _draft(){
    ToolDraftScope.read(context)?.onChanged({
      'tool':'xrd','version':1,'fields':Map.of(fields),'channel':channel,
      'background':background,'variable':variable,
      'picked':[for(final p in picked.values)Map.of(p)]
    });
  }
  void _edit(VoidCallback update){setState(update);_draft();}
  late final Map meta = widget.asset['metadata'];
  late final Map old = widget.previous?['params'] ?? {};
  late final Map profile = old['instrument'] ?? {};
  late int channel = old['channel'] ?? 0;
  late String background = old['background'] ?? 'none';
  late bool variable = profile['caglioti'] != null;
  int revision = 0;
  String query = '';
  String? error;
  late final fields = <String, dynamic>{
    'name': '手动方案',
    'wavelength': meta['conditions']?['wavelength_angstrom'] ?? 1.5406,
    'zero': 0,
    'fwhm': 0.12,
    'eta': 0.5,
    ...profile,
    for (int i = 0; i < 3; i++) 'uvw'[i]: profile['caglioti']?[i] ?? '',
    'lo': math.max(1, meta['range'][0] as num),
    'hi': math.min(175, meta['range'][1] as num),
    'tolerance': .15,
    'distance': .1,
    'threshold': 5,
    'cutoff': 1,
    for (final k in [
      'lo',
      'hi',
      'tolerance',
      'distance',
      'threshold',
      'cutoff'
    ])
      if (old[k] != null) k: old[k]
  };
  late final picked = <String, Map>{
    for (final p in old['phases'] ?? []) p['id']: Map.of(p)
  };
  static const keys = {
    'wavelength': 'λ (Å)',
    'zero': '零点偏移 (°)',
    'fwhm': '固定半高宽 (°)',
    'eta': '洛伦兹比例'
  };
  static const analysis = {
    'lo': '起点 2θ (°)',
    'hi': '终点 2θ (°)',
    'tolerance': '匹配容差 (°)',
    'distance': '实测峰距 (°)',
    'threshold': '实测峰高阈值 (%)',
    'cutoff': '刻线阈值 (%)'
  };
  Map<String, dynamic> instrument() => {
        'name': fields['name'].toString().trim(),
        for (final e in keys.entries)
          e.key: variable && e.key == 'fwhm'
              ? .12
              : xrdNumber(fields[e.key], e.value),
        if (variable)
          'caglioti': [
            for (final k in ['u', 'v', 'w']) xrdNumber(fields[k], k)
          ]
      };
  Map? preset() {
    try {
      return instrument();
    } on FormatException {
      return null;
    }
  }

  Widget field(String key, String title) => SizedBox(
      width: 144,
      child: TextFormField(
          key: ValueKey((key, revision)),
          initialValue: fields[key].toString(),
          decoration: InputDecoration(labelText: title),
          onChanged: (v) => _edit(() => fields[key] = v)));
  Map? _source(Map phase) => widget.catalog.whereType<Map>()
      .where((a) => a['kind'] == 'structure' &&
          a['id'] == phase['id'] && a['project'] == phase['project']).firstOrNull;

  String? _duplicate(Map item) {
    final hash = item['sha256'];
    if (hash is! String || hash.isEmpty) return null;
    for (final entry in picked.entries) {
      if (entry.key == item['id']) continue;
      final source = _source(entry.value);
      if (source != null && source['sha256'] == hash) {
        return '内容与已选 ${source["sample"]} · ${source["name"]} 相同，不能重复叠加。';
      }
    }
    return null;
  }

  String? get _phaseIssue {
    for (final phase in picked.values) {
      final item = _source(phase);
      if (item == null) return '原参考相已失效，请移除失效项后重新选择。';
      final issue = _duplicate(item);
      if (issue != null) return issue;
    }
    return null;
  }

  void save() {
    if (_phaseIssue != null) return;
    try {
      final lo = xrdNumber(fields['lo'], analysis['lo']!);
      final hi = xrdNumber(fields['hi'], analysis['hi']!);
      if (hi - lo < 2 || lo < 1 || hi > 175 ||
          lo < meta['range'][0] - 1e-9 || hi > meta['range'][1] + 1e-9) {
        throw const FormatException('请选择实测范围内至少 2° 的区间，角度限于 1–175°。');
      }
      for (final phase in picked.values) {
        final value = xrdNumber(phase['weight'], '显示权重');
        if (value < .001 || value > 1000) {
          throw const FormatException('显示权重应为 0.001–1000。');
        }
      }
      final options = {
        'instrument': instrument(),
        'channel': channel,
        'background': background,
        for (final e in analysis.entries)
          e.key: xrdNumber(fields[e.key], e.value),
        'phases': [
          for (final p in picked.values)
            {...p, 'weight': xrdNumber(p['weight'], '显示权重')}
        ]
      };
      Navigator.pop(context, options);
    } catch (e) {
      _edit(() => error = e.toString());
    }
  }

  @override
  Widget build(BuildContext context) {
    final items = widget.catalog
        .where((a) =>
            a['kind'] == 'structure' &&
            ('${a["sample"]} ${a["name"]}'.toLowerCase().contains(query) ||
                picked.containsKey(a['id'])))
        .toList();
    return AlertDialog(
        title: const Text('XRD 多相对照 · 实验性'),
        content: SizedBox(
            width: 765,
            height: 610,
            child: ListView(children: [
              Wrap(
                  spacing: 12,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    field('name', '仪器方案'),
                    PresetButtons(
                        domain: 'xrd',
                        api: widget.api,
                        value: preset(),
                        apply: (p) => _edit(() {
                              revision++;
                              fields.addAll(Map<String, dynamic>.from(p));
                              variable = p['caglioti'] != null;
                              for (int i = 0; i < 3; i++) {
                                fields['uvw'[i]] = p['caglioti']?[i] ?? '';
                              }
                            })),
                    FilterChip(
                        label: const Text('Caglioti 展宽'),
                        selected: variable,
                        onSelected: (v) => _edit(() => variable = v))
                  ]),
              Wrap(spacing: 12, children: [
                for (final e in keys.entries)
                  if (e.key != 'fwhm' || !variable) field(e.key, e.value),
                if (variable)
                  for (final k in ['u', 'v', 'w'])
                    field(k, '${k.toUpperCase()} (°²)')
              ]),
              const Text('预测 2θ = 理论值 + 零点偏移。强度按各相模拟峰值归一后叠加，显示权重不能用于物相定量。'),
              if (variable) const Text('FWHM² = U tan²θ + V tanθ + W，按未偏移角计算。'),
              Wrap(spacing: 12, children: [
                SizedBox(
                    width: 220,
                    child: DropdownButton<int>(
                        isExpanded: true,
                        value: channel,
                        items: [
                          for (int i = 0; i < meta['channels'].length; i++)
                            DropdownMenuItem(
                                value: i,
                                child: Text('实测 · ${meta["channels"][i]}'))
                        ],
                        onChanged: (i) => _edit(() => channel = i!))),
                DropdownButton<String>(
                    value: background,
                    items: [
                      for (final e in const {
                        'none': '不扣背景',
                        'linear': '两端点背景',
                        'snip': 'SNIP 背景'
                      }.entries)
                        DropdownMenuItem(value: e.key, child: Text(e.value))
                    ],
                    onChanged: (v) => _edit(() => background = v!))
              ]),
              Wrap(spacing: 12, children: [
                for (final e in analysis.entries) field(e.key, e.value)
              ]),
              TextField(
                  decoration: InputDecoration(
                      labelText: '搜索参考 CIF · 已选 ${picked.length}/6 · 选中项始终显示'),
                  onChanged: (v) =>
                      setState(() => query = v.trim().toLowerCase())),
              if (items.isEmpty) const Text('请先导入参考 CIF，或检查检索条件。'),
              SizedBox(
                  height: 210,
                  child: ListView.builder(
                      itemCount: items.length,
                      itemBuilder: (_, i) {
                        final a = items[i], id = a['id'], p = picked[id];
                        final duplicate = _duplicate(a);
                        return Row(key: ValueKey(id), children: [
                          Expanded(
                              child: CheckboxListTile(
                                  title: Text('${a["sample"]} · ${a["name"]}'),
                                  subtitle: duplicate == null ? null : Text(duplicate),
                                  value: p != null,
                                  onChanged: p == null && (picked.length >= 6 || duplicate != null)
                                      ? null
                                      : (checked) => _edit(() {
                                            error = null;
                                            if (checked == true) {
                                              picked[id] = {
                                                'project': a['project'],
                                                'id': id,
                                                'weight': 1.0
                                              };
                                            } else {
                                              picked.remove(id);
                                            }
                                          }))),
                          if (p != null)
                            SizedBox(
                                width: 120,
                                child: TextFormField(
                                    initialValue: p['weight'].toString(),
                                    decoration: InputDecoration(
                                        labelText:
                                            '相 ${picked.keys.toList().indexOf(id) + 1} 权重'),
                                    onChanged: (v) => _edit(() {
                                      p['weight'] = v;
                                      error = null;
                                    })))
                        ]);
                      }))
            ])),
        actions: [
          if (picked.values.any((p) => _source(p) == null))
            TextButton(onPressed: () => _edit(() {
              picked.removeWhere((_, p) => _source(p) == null);
              error = null;
            }), child: const Text("移除失效项")),
          if ((_phaseIssue ?? error) case final String issue)
            Text(issue,
                style: TextStyle(color: Theme.of(context).colorScheme.error)),
          TextButton(
              onPressed: () => Navigator.pop(context), child: const Text('取消')),
          FilledButton(
              onPressed: picked.isEmpty || _phaseIssue != null ? null : save,
              child: const Text('计算并归档'))
        ]);
  }
}

class TickSelector extends StatefulWidget {
  const TickSelector({super.key, required this.data});
  final Map data;
  @override
  State<TickSelector> createState() => _TickSelectorState();
}

class _TickSelectorState extends State<TickSelector> {
  late final view = widget.data['multiphase'];
  late final chosen = Set<int>.from(view['labels']);
  late final items = <dynamic>[
    for (final p in view['phases'])
      for (final g in p['ticks'])
        {
          ...g,
          'phase': p['name'],
          'hkl': (g['hkl'] as List).map((v) => v.join(' ')).join(' / ')
        }
  ];
  String term = '';
  bool selected = false;
  @override
  Widget build(BuildContext context) {
    final filtered = items
        .where((r) =>
            (!selected || chosen.contains(r['id'])) &&
            '${r["phase"]} ${r["x"]} ${r["hkl"]}'.toLowerCase().contains(term))
        .toList();
    return AlertDialog(
        title: Text('标注 hkl · ${chosen.length}/12'),
        content: SizedBox(
            width: 590,
            height: 440,
            child: Column(children: [
              TextField(
                  decoration:
                      const InputDecoration(labelText: '按相文件名、角度或 h k l 筛选'),
                  onChanged: (v) =>
                      setState(() => term = v.trim().toLowerCase())),
              CheckboxListTile(
                  title: const Text('仅显示已标注 · 重合反射显示首个指数，完整列表保留在表格中'),
                  value: selected,
                  onChanged: (v) => setState(() => selected = v!)),
              Expanded(
                  child: ListView.builder(
                      itemCount: filtered.length,
                      itemBuilder: (_, i) {
                        final r = filtered[i], id = r['id'];
                        return CheckboxListTile(
                            title: Text(
                                '${r["phase"]} · ${r["x"].toStringAsFixed(4)}°'),
                            subtitle: Text(r['hkl']),
                            value: chosen.contains(id),
                            onChanged:
                                chosen.length == 12 && !chosen.contains(id)
                                    ? null
                                    : (v) => setState(() {
                                          if (v == true) {
                                            chosen.add(id);
                                          } else {
                                            chosen.remove(id);
                                          }
                                        }));
                      }))
            ])),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context), child: const Text('取消')),
          FilledButton(
              onPressed: () => Navigator.pop(context, chosen.toList()),
              child: const Text('另存标注版本'))
        ]);
  }
}

class PhaseReadout extends StatefulWidget {
  const PhaseReadout({super.key, required this.view});
  final Map view;
  @override
  State<PhaseReadout> createState() => _PhaseReadoutState();
}

class _PhaseReadoutState extends State<PhaseReadout> {
  int picked = 0;
  late final List x = widget.view['x'];
  late RangeValues range = RangeValues(0, x.length - 1.0);
  @override
  Widget build(BuildContext context) {
    final v = widget.view;
    final lo = range.start.round(), hi = range.end.round();
    final left = x[lo] as num, right = x[hi] as num;
    final unassigned =
        (v['peaks'] as List).where((p) => p['status'] == '实测未解释').toList();
    void locate(int index) => setState(() {
          picked = index;
          if (index < lo || index > hi) range = RangeValues(0, x.length - 1.0);
        });
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Wrap(spacing: 14, children: [
        for (int i = 0; i < v['phases'].length; i++)
          Text('相 ${i + 1} · ${v["phases"][i]["name"]}'),
        TextButton(
            onPressed: () =>
                setState(() => range = RangeValues(0, x.length - 1.0)),
            child: const Text('全角度'))
      ]),
      SelectableText('2θ ${x[picked].toStringAsFixed(5)}°    ${[
        for (final e in _lines.entries)
          "${e.value} ${v[e.key][picked].toStringAsPrecision(6)}"
      ].join("    ")}'),
      LayoutBuilder(builder: (context, box) {
        void at(double fraction) {
          final t = left + (right - left) * fraction.clamp(0, 1);
          int l = lo, r = hi;
          while (l < r) {
            final m = (l + r) ~/ 2;
            if (x[m] < t) {
              l = m + 1;
            } else {
              r = m;
            }
          }
          locate(l > lo && t - x[l - 1] < x[l] - t ? l - 1 : l);
        }

        return MouseRegion(
            onHover: (e) => at(e.localPosition.dx / box.maxWidth),
            child: GestureDetector(
                onTapDown: (e) => at(e.localPosition.dx / box.maxWidth),
                child: CustomPaint(
                    size: Size(box.maxWidth, 215),
                    painter: _PhasePlot(
                        v, lo, hi, picked, Theme.of(context).colorScheme))));
      }),
      Row(children: [
        Text('${left.toStringAsFixed(2)}°'),
        Expanded(
            child: RangeSlider(
                min: 0,
                max: x.length - 1.0,
                values: range,
                onChanged: (r) {
                  if (r.end.round() - r.start.round() >= 2)
                    setState(() {
                      range = r;
                      picked = picked.clamp(r.start.round(), r.end.round());
                    });
                })),
        Text('${right.toStringAsFixed(2)}°')
      ]),
      if (unassigned.isNotEmpty)
        ExpansionTile(title: Text('未解释实测峰 · ${unassigned.length}'), children: [
          SizedBox(
              height: 130,
              child: ListView.builder(
                  itemCount: unassigned.length,
                  itemBuilder: (_, i) {
                    final p = unassigned[i];
                    return ListTile(
                        dense: true,
                        title: Text('${p["x"]}° · 扣背景强度 ${p["y"]}'),
                        onTap: () {
                          final j = x.indexWhere((e) => e >= p['x']);
                          if (j >= 0) locate(j);
                        });
                  }))
        ])
    ]);
  }
}

const _lines = {
  'measured': '实测',
  'calculated': '模拟含背景',
  'background': '背景',
  'residual': '差值'
};

class _PhasePlot extends CustomPainter {
  _PhasePlot(this.v, this.lo, this.hi, this.pick, this.colors);
  final Map v;
  final int lo, hi, pick;
  final ColorScheme colors;
  @override
  void paint(Canvas canvas, Size size) {
    final x = v['x'] as List;
    double xx(num t) => (t - x[lo]) / (x[hi] - x[lo]) * size.width;
    double mn = 0, mx = 0, delta = 1e-12;
    for (final key in _lines.keys) {
      final List y = v[key];
      for (int i = lo; i <= hi; i++) {
        final val = (y[i] as num).toDouble();
        if (key == 'residual') {
          delta = math.max(delta, val.abs());
        } else {
          mn = math.min(mn, val);
          mx = math.max(mx, val);
        }
      }
    }
    final line = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1;
    final palette = [
      colors.onSurface,
      colors.error,
      colors.tertiary,
      colors.primary
    ];
    final height = size.height - 60 - 7.0 * v['phases'].length;
    canvas.clipRect(Offset.zero & size);
    canvas.drawLine(Offset(0, size.height - 22),
        Offset(size.width, size.height - 22), line..color = colors.outline);
    int index = 0;
    for (final key in _lines.keys) {
      final List y = v[key];
      final path = Path();
      for (int i = lo; i <= hi; i++) {
        final double h = key == 'residual'
            ? size.height - 22 - y[i] * 20 / delta
            : height - (y[i] - mn) * height / math.max(1e-12, mx - mn);
        if (i == lo) {
          path.moveTo(0, h);
        } else {
          path.lineTo(xx(x[i]), h);
        }
      }
      canvas.drawPath(path, line..color = palette[index++]);
    }
    for (int i = 0; i < v['phases'].length; i++) {
      for (final t in v['phases'][i]['ticks']) {
        final pos = xx(t['x']);
        final y = height + 6 + 7 * i;
        canvas.drawLine(
            Offset(pos, y), Offset(pos, y + 5), line..color = palette[i % 4]);
      }
    }
    final at = xx(x[pick]);
    canvas.drawLine(
        Offset(at, 0), Offset(at, size.height), line..color = colors.outline);
  }

  @override
  bool shouldRepaint(_PhasePlot old) =>
      old.lo != lo ||
      old.hi != hi ||
      old.pick != pick ||
      old.colors != colors ||
      old.v != v;
}
