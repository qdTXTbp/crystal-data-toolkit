import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../theme.dart' show Dim;
import '../api.dart';
import 'tool_session.dart';
import 'mol3d.dart';

/// The projection is an orthonormal basis. Include its depth component.
String sectionReadout(List rows, List<int> ids) {
  if (ids.length < 2) return '请依次选择原子，第二个原子 B 为夹角顶点。';
  final sites = <Atom3>[];
  for (final id in ids) {
    if (id < 1 || id > rows.length || rows[id - 1][0] != id)
      return '原子序号已变化，请重新选择。';
    final r = rows[id - 1];
    sites.add(
        Atom3(r[2], r[5].toDouble(), r[6].toDouble(), r[7].toDouble(), .4, 0));
  }
  final values = measureSnapshot(
      StructGeometry(sites, []),
      '?i=0&j=1' +
          (sites.length > 2 ? '&k=2' : '') +
          (sites.length > 3 ? '&l=3' : ''));
  if (values.entries.any((v) => v.key.startsWith('d') && v.value < 1e-8)) {
    return '所选原子的位置重合，请重新选择。';
  }
  String length(String key) => values[key].toStringAsFixed(3) + ' Å';
  return [
    'A–B ' + length('d12'),
    if (sites.length > 2) ...[
      'B–C ' + length('d23'),
      '∠ABC（顶点 B） ' + values['angle'].toStringAsFixed(2) + '°'
    ],
    // workbench.coordination uses the opposite signed viewing direction
    // from the free crystal viewer. Preserve the archived convention.
    if (sites.length == 4) ...[
      'C–D ' + length('d34'),
      values['torsion'] == null
          ? '相邻三点共线，二面角未定义'
          : '二面角 ABCD ' + (-values['torsion']).toStringAsFixed(2) + '°'
    ]
  ].join('    ');
}

class SectionDialog extends StatefulWidget {
  const SectionDialog(
      {super.key,
      required this.api,
      required this.project,
      required this.asset,
      this.previous});
  final Api api;
  final String project;
  final Map asset;
  final Map? previous;
  @override
  State<SectionDialog> createState() => _SectionDialogState();
}

class _SectionDialogState extends State<SectionDialog> {
  late final Map old = widget.previous?['params'] ?? {};
  late final values = <String, String>{
    'hkl': old['hkl']?.join(' ') ?? '0 0 1',
    'reps': old['reps']?.join(' ') ?? '1 1 1',
    for (final k in ['offset', 'thickness', 'radius', 'element'])
      k: old[k]?.toString() ?? ''
  };
  late final selected = List<int>.from(old['selected'] ?? []);
  List atoms = [];
  String query = '', summary = '';
  String? error;
  bool busy = false;

  @override
  void initState() {
    super.initState();
    compute(false);
  }

  List<int> triple(String key) => values[key]!
      .trim()
      .replaceAll('−', '-')
      .split(RegExp(r'[,，\s]+'))
      .map(int.parse)
      .toList();
  Future<void> compute(bool save) async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final options = {
        'hkl': triple('hkl'),
        'reps': triple('reps'),
        for (final key in ['thickness', 'offset'])
          if (values[key]!.trim().isNotEmpty) key: double.parse(values[key]!),
        if (save) 'selected': selected,
        if (save && values['radius']!.trim().isNotEmpty) ...{
          'radius': double.parse(values['radius']!),
          'element': values['element']!.trim()
        }
      };
      final reply = await widget.api.postJson(
          save
              ? '/api/desktop/project/analyze'
              : '/api/desktop/crystallography/section',
          {
            'project': widget.project,
            'asset': widget.asset['id'],
            'options': options,
            if (save) 'operation': 'section',
            if (save && widget.previous != null)
              'parent': widget.previous!['id']
          });
      if (!mounted) return;
      if (save) {
        Navigator.pop(context, reply);
        return;
      }
      atoms = reply['atoms'];
      summary = reply['summary'];
    } on FormatException {
      error = '指数与复制数各需三个整数，偏移、厚度与半径需为数值。';
    } catch (e) {
      error = e.toString();
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  void toggle(int id) => setState(() {
        error = null;
        if (!selected.remove(id)) {
          if (selected.length == 4) {
            error = '最多选择四个原子，请先取消一个。';
            return;
          }
          selected.add(id);
        }
      });

  Widget field(String k, String title, {bool geometry = true}) => SizedBox(
      width: 124,
      child: TextFormField(
          key: ValueKey(k),
          initialValue: values[k],
          decoration: InputDecoration(labelText: title),
          onChanged: (v) => setState(() {
                values[k] = v;
                error = null;
                if (geometry) {
                  selected.clear();
                  atoms = [];
                  summary = '';
                }
              })));

  Widget diagram() => LayoutBuilder(builder: (context, box) {
        final draw =
            _Slice(atoms, List.of(selected), Theme.of(context).colorScheme);
        return GestureDetector(
            onTapUp: (e) {
              final near = draw.nearest(e.localPosition, box.biggest);
              if (near != null) toggle(near);
            },
            child: CustomPaint(painter: draw, size: box.biggest));
      });

  Widget atomList() {
    final filtered = query.isEmpty
        ? atoms
        : atoms
            .where((a) =>
                a[0].toString() == query ||
                '${a[1]} ${a[2]}'.toLowerCase().contains(query))
            .toList();
    return ListView.builder(
        itemCount: filtered.length,
        itemBuilder: (_, i) {
          final a = filtered[i];
          final order = selected.indexOf(a[0]);
          return ListTile(
              dense: true,
              contentPadding: EdgeInsets.zero,
              selected: order >= 0,
              title: Text(
                  '${order < 0 ? "" : "ABCD"[order]} #${a[0]} · ${a[1]} · 平移 [${a[3]}] · 占位 ${a[4]}'),
              subtitle: Text('${[
                for (final v in a.skip(5)) v.toStringAsFixed(3)
              ].join(" / ")} Å'),
              onTap: () => toggle(a[0]));
        });
  }

  @override
  Widget build(BuildContext context) => PopScope(
      canPop: !busy,
      child: AlertDialog(
          title:
              Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(values['thickness']!.trim().isEmpty
                ? '晶面法向全投影 · 原子测量'
                : '晶面切片 · 原子测量'),
            if (atoms.isNotEmpty)
              Row(children: [
                Expanded(
                    child: SelectableText(sectionReadout(atoms, selected),
                        style: Theme.of(context).textTheme.bodyMedium)),
                IconButton(
                    tooltip: '撤回最后一点',
                    onPressed: selected.isEmpty || busy
                        ? null
                        : () => toggle(selected.last),
                    icon: const Icon(Icons.undo)),
                IconButton(
                    tooltip: '清除选点',
                    onPressed: selected.isEmpty || busy
                        ? null
                        : () => setState(selected.clear),
                    icon: const Icon(Icons.clear))
              ])
          ]),
          content: SizedBox(
              width: 850,
              height: 630,
              child: AbsorbPointer(
                  absorbing: busy,
                  child: LayoutBuilder(builder: (context, box) {
                    final compact = box.maxWidth < 550;
                    return SingleChildScrollView(
                        child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                          Wrap(
                              spacing: 14,
                              crossAxisAlignment: WrapCrossAlignment.center,
                              children: [
                                field('hkl', '晶面 (h k l)'),
                                field('reps', '复制 a b c'),
                                field('offset', '中心偏移 Å'),
                                field('thickness', '厚度 Å · 空为全投影'),
                                TextButton(
                                    onPressed: () => compute(false),
                                    child: const Text('更新切片'))
                              ]),
                          const Text(
                              '实验性 · 原点为超胞中心，正偏移沿倒易法向。读数包含法向深度，重叠点请在列表选择。'),
                          if (busy) const LinearProgressIndicator(),
                          if (atoms.isNotEmpty) ...[
                            Text(summary),
                            TextField(
                                decoration: const InputDecoration(
                                    labelText:
                                        '查找序号、标签或元素 · 列表显示投影 X / Y / 深度'),
                                onChanged: (v) => setState(
                                    () => query = v.trim().toLowerCase())),
                            if (compact) ...[
                              SizedBox(height: 210, child: diagram()),
                              SizedBox(height: 160, child: atomList())
                            ] else
                              SizedBox(
                                  height: 280,
                                  child: Row(children: [
                                    Expanded(child: diagram()),
                                    const SizedBox(width: 12),
                                    Expanded(child: atomList())
                                  ])),
                            Wrap(
                                spacing: 8,
                                crossAxisAlignment: WrapCrossAlignment.center,
                                children: [
                                  for (int i = 0; i < selected.length; i++)
                                    InputChip(
                                        label: Text(
                                            '${"ABCD"[i]} · #${selected[i]}'),
                                        onDeleted: () => toggle(selected[i])),
                                  field('radius', 'A 配位半径 Å', geometry: false),
                                  field('element', '邻位元素 · 可选', geometry: false)
                                ]),
                            const Text(
                                '选两点测距离，三点测夹角，四点测有向二面角。填写半径后按周期晶格搜索 A 周围的邻位。')
                          ],
                          if (error != null)
                            Text(error!,
                                style: TextStyle(
                                    color: Theme.of(context).colorScheme.error))
                        ]));
                  }))),
          actions: [
            TextButton(
                onPressed: busy ? null : () => Navigator.pop(context),
                child: const Text('取消')),
            FilledButton(
                onPressed: busy || atoms.isEmpty ? null : () => compute(true),
                child: const Text('测量并归档'))
          ]));
}

class _Slice extends CustomPainter {
  _Slice(this.atoms, this.ids, this.colors);
  final List atoms;
  final List<int> ids;
  final ColorScheme colors;
  List<Offset> screen(Size size) {
    double x = 0.1, y = 0.1;
    for (final a in atoms) {
      x = math.max(x, (a[5] as num).abs().toDouble());
      y = math.max(y, (a[6] as num).abs().toDouble());
    }
    final scale =
        math.min((size.width - 36) / 2 / x, (size.height - 36) / 2 / y);
    return [
      for (final a in atoms)
        size.center(Offset.zero) + Offset(a[5] * 1.0, -a[6] * 1.0) * scale
    ];
  }

  int? nearest(Offset point, Size size) {
    int? hit;
    double dist = 12;
    final coords = screen(size);
    for (int i = 0; i < coords.length; i++) {
      final d = (coords[i] - point).distance;
      if (d < dist) {
        dist = d;
        hit = i + 1;
      }
    }
    return hit;
  }

  @override
  void paint(Canvas canvas, Size size) {
    final points = screen(size);
    final style = Paint()..color = colors.primary;
    for (final p in points) {
      canvas.drawCircle(p, points.length > 1000 ? 2 : 4, style);
    }
    style.color = colors.error;
    for (int i = 0; i < ids.length; i++) {
      final pos = points[ids[i] - 1];
      if (i > 0) canvas.drawLine(points[ids[i - 1] - 1], pos, style);
      canvas.drawCircle(pos, 5, style);
      final text = TextPainter(
          text: TextSpan(
              text: 'ABCD'[i], style: TextStyle(fontFamily: Dim.font, fontFamilyFallback: Dim.fallback, color: colors.onSurface)),
          textDirection: TextDirection.ltr)
        ..layout();
      text.paint(canvas, pos + const Offset(4, -18));
      text.dispose();
    }
  }

  @override
  bool shouldRepaint(_Slice old) => true;
}

class Neighbors extends StatelessWidget {
  const Neighbors({super.key, required this.rows});
  final List rows;
  @override
  Widget build(BuildContext context) =>
      ExpansionTile(title: Text('周期邻位 · ${rows.length}'), children: [
        for (final n in rows)
          SelectableText(
              '${n["label"]} · 相对平移 ${n["shift"]} · ${n["distance"]} Å')
      ]);
}
