import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../api.dart';

class LatticeDialog extends StatefulWidget {
  const LatticeDialog(
      {super.key, required this.api, this.asset, this.project, this.previous});
  final Api api;
  final Map? asset, previous;
  final String? project;
  @override
  State<LatticeDialog> createState() => _LatticeDialogState();
}

class _LatticeDialogState extends State<LatticeDialog> {
  static const labels = ['a (Å)', 'b (Å)', 'c (Å)', 'α (°)', 'β (°)', 'γ (°)'];
  late bool cif = widget.asset != null;
  String system = 'cubic';
  final values = ['5', '5', '5', '90', '90', '90'];
  late final Map initial = widget.previous?['params'] ?? {};
  late final Map<String, String> opts = {
    'hkl': initial['hkl']?.join(' ') ?? '1 0 0',
    'uvw': initial['uvw']?.join(' ') ?? '0 1 0',
    'hkl2': initial['hkl2']?.join(' ') ?? '',
    'uvw2': initial['uvw2']?.join(' ') ?? '',
    'wavelength': initial['wavelength']?.toString() ?? ''
  };
  bool busy = false;
  String? error;
  Map? result;

  List get cell {
    if (cif) return widget.asset!['metadata']['cell'];
    final [a, b, c, alpha, beta, gamma] = values;
    return switch (system) {
      'cubic' => [a, a, a, 90, 90, 90],
      'tetragonal' => [a, a, c, 90, 90, 90],
      'trigonal_hex' || 'hexagonal' => [a, a, c, 90, 90, 120],
      'trigonal_rhombo' => [a, a, a, alpha, alpha, alpha],
      'orthorhombic' => [a, b, c, 90, 90, 90],
      'monoclinic' => [a, b, c, 90, beta, 90],
      _ => [a, b, c, alpha, beta, gamma]
    };
  }

  List<int> get editable => cif
      ? []
      : switch (system) {
          'cubic' => [0],
          'trigonal_rhombo' => [0, 3],
          'tetragonal' || 'trigonal_hex' || 'hexagonal' => [0, 2],
          'orthorhombic' => [0, 1, 2],
          'monoclinic' => [0, 1, 2, 4],
          _ => [0, 1, 2, 3, 4, 5]
        };
  void changed() => setState(() {
        result = null;
        error = null;
      });
  Future<void> calculate({bool save = false}) async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final args = <String, dynamic>{
        if (!cif) 'system': system,
        'cell': [for (final v in cell) double.parse(v.toString())],
        for (final key in ['hkl', 'uvw', 'hkl2', 'uvw2'])
          if (opts[key]!.trim().isNotEmpty)
            key: opts[key]!
                .trim()
                .replaceAll('−', '-')
                .split(RegExp(r'[,，\s]+'))
                .map(int.parse)
                .toList(),
        if (opts['wavelength']!.trim().isNotEmpty)
          'wavelength': double.parse(opts['wavelength']!)
      };
      if (save) {
        final record =
            await widget.api.postJson('/api/desktop/project/analyze', {
          'project': widget.project,
          'asset': widget.asset!['id'],
          'operation': 'lattice',
          'options': args,
          if (widget.previous != null) 'parent': widget.previous!['id']
        });
        if (mounted) Navigator.pop(context, record);
      } else {
        result =
            await widget.api.postJson('/api/desktop/crystallography/lattice', {
          ...args,
          if (cif) ...{'project': widget.project, 'asset': widget.asset!['id']}
        });
      }
    } on FormatException {
      error = '请检查数值。晶面和晶向均用空格分隔三个整数。';
    } catch (e) {
      error = e.toString();
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Widget edge(int i) {
    final enabled = editable.contains(i);
    return SizedBox(
        width: 104,
        child: TextFormField(
            key: ValueKey((cif, system, i, enabled ? '' : cell[i])),
            initialValue: cell[i].toString(),
            readOnly: !enabled,
            decoration: InputDecoration(labelText: labels[i], filled: !enabled),
            onChanged: (v) {
              values[i] = v;
              changed();
            }));
  }

  @override
  Widget build(BuildContext context) {
    final data = result?['data'];
    return PopScope(
        canPop: !busy,
        child: AlertDialog(
            title: const Text('晶胞几何 · 实验性'),
            content: SizedBox(
                width: 710,
                height: 580,
                child: AbsorbPointer(
                    absorbing: busy,
                    child: SingleChildScrollView(
                        child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                          if (widget.asset != null)
                            CheckboxListTile(
                                contentPadding: EdgeInsets.zero,
                                title: Text(
                                    '使用 CIF 原晶胞 · ${widget.asset!["name"]}'),
                                value: cif,
                                onChanged: (v) {
                                  cif = v!;
                                  changed();
                                }),
                          if (!cif)
                            DropdownButton<String>(
                                value: system,
                                items: [
                                  for (final e in crystalSystems.entries)
                                    DropdownMenuItem(
                                        value: e.key, child: Text(e.value))
                                ],
                                onChanged: (v) {
                                  system = v!;
                                  changed();
                                }),
                          Wrap(
                              spacing: 10,
                              runSpacing: 6,
                              children: [for (int i = 0; i < 6; i++) edge(i)]),
                          const SizedBox(height: 10),
                          const Text('三指数记法，负指数带负号。夹角按实空间与倒易空间分别计算。'),
                          Wrap(spacing: 12, children: [
                            for (final e in const {
                              'hkl': '晶面 (h k l)',
                              'uvw': '晶向 [u v w]',
                              'hkl2': '第二晶面 · 可选',
                              'uvw2': '第二晶向 · 可选',
                              'wavelength': '波长 Å · 可选'
                            }.entries)
                              SizedBox(
                                  width: 128,
                                  child: TextFormField(
                                      key: ValueKey(e.key),
                                      initialValue: opts[e.key],
                                      decoration:
                                          InputDecoration(labelText: e.value),
                                      onChanged: (v) {
                                        opts[e.key] = v;
                                        changed();
                                      }))
                          ]),
                          const SizedBox(height: 12),
                          if (error != null)
                            Text(error!,
                                style: TextStyle(
                                    color:
                                        Theme.of(context).colorScheme.error)),
                          if (data != null) ...[
                            SelectableText(data['summary'],
                                style: Theme.of(context).textTheme.titleMedium),
                            for (final warning in data['warnings'])
                              Text(warning),
                            const Divider(),
                            for (final r in data['rows'])
                              Row(children: [
                                Expanded(child: Text(r['指标'])),
                                Expanded(
                                    child:
                                        SelectableText('${r["数值"]} ${r["单位"]}'))
                              ]),
                            const Text('笛卡尔坐标以 a 为 x 轴，b 位于 xy 平面。倒易矢量不含 2π。')
                          ]
                        ])))),
            actions: [
              TextButton(
                  onPressed: busy ? null : () => Navigator.pop(context),
                  child: const Text('关闭')),
              if (result != null)
                TextButton(
                    onPressed: () => Clipboard.setData(
                        ClipboardData(text: jsonEncode(result))),
                    child: const Text('复制参数与结果')),
              FilledButton.tonal(
                  onPressed: busy ? null : () => calculate(),
                  child: const Text('计算')),
              if (cif)
                FilledButton(
                    onPressed: busy ? null : () => calculate(save: true),
                    child: const Text('按原晶胞计算并归档'))
            ]));
  }
}

const crystalSystems = {
  'triclinic': '三斜',
  'monoclinic': '单斜 · b 唯一轴',
  'orthorhombic': '正交',
  'tetragonal': '四方',
  'trigonal_hex': '三方 · 六方轴',
  'trigonal_rhombo': '三方 · 菱方轴',
  'hexagonal': '六方',
  'cubic': '立方'
};
