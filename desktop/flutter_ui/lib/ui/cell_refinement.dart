import 'package:flutter/material.dart';
import '../api.dart';
import 'lattice.dart';

class RefinedCell extends StatelessWidget {
  const RefinedCell({super.key, required this.fit});
  final Map fit;
  @override
  Widget build(BuildContext context) {
    String format(num? v) => v == null ? '—' : v.toStringAsPrecision(8);
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(
          '收敛 · ${fit["iterations"]} 次迭代 · 自由度 ${fit["dof"]} · 缩放条件数 ${format(fit["condition"])}'),
      SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: DataTable(
              headingRowHeight: 36,
              dataRowMinHeight: 30,
              dataRowMaxHeight: 36,
              columnSpacing: 20,
              columns: [
                for (final k in ['参数', '精修值', '标准不确定度', '单位', '状态'])
                  DataColumn(label: Text(k))
              ],
              rows: [
                for (final p in fit['parameters'])
                  DataRow(cells: [
                    for (final v in [
                      p['参数'],
                      format(p['值']),
                      format(p['标准不确定度']),
                      p['单位'],
                      p['状态']
                    ])
                      DataCell(SelectableText(v))
                  ])
              ])),
      if (fit['reduced_chi2'] != null)
        Text('约化 χ² = ${format(fit["reduced_chi2"])}'),
      if (fit['covariance'] != null)
        ExpansionTile(title: const Text('协方差矩阵'), children: [
          SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: SelectableText([
                ['参数', for (final p in fit['parameters']) p['参数']].join('\t'),
                for (final e in (fit['covariance'] as List).asMap().entries)
                  [
                    fit['parameters'][e.key]['参数'],
                    for (final n in e.value) format(n)
                  ].join('\t')
              ].join('\n')))
        ])
    ]);
  }
}

class CellRefineDialog extends StatefulWidget {
  const CellRefineDialog(
      {super.key,
      required this.api,
      required this.project,
      required this.asset,
      this.source,
      this.previous});
  final Api api;
  final String project;
  final Map asset;
  final Map? source, previous;
  @override
  State<CellRefineDialog> createState() => _CellRefineDialogState();
}

class _CellRefineDialogState extends State<CellRefineDialog> {
  late final Map old = widget.previous?['params'] ?? {};
  late final Map? origin = widget.source;
  late final List phases = origin?['data']['multiphase']['phases'] ?? [];
  late String? system = old['system'];
  late bool header = old['header'] ?? true, free = old['fit_zero'] ?? false;
  late int phase = old['phase'] ?? 1;
  late String columns = (old['columns'] ?? [1, 2, 3, 4]).join(' ');
  late String wave = old['wavelength']?.toString() ?? '',
      zero = (old['zero'] ?? 0).toString();
  late final picks = Set<int>.from(old['reflections'] ?? []);
  Map? result;
  String? error;
  bool busy = false;
  List get lines => (origin?['data']['rows'] as List? ?? [])
      .where((r) => r['相号'] == phase && r['状态'] == '候选')
      .toList();
  void change(VoidCallback fn) => setState(() {
        fn();
        result = null;
        error = null;
      });
  Future<void> run(bool save) async {
    if (busy) return;
    setState(() {
      busy = true;
      error = null;
    });
    try {
      if (system == null) throw const FormatException('请根据晶胞轴设置选择晶系。');
      final opts = <String, dynamic>{
        'system': system,
        'fit_zero': free,
        if (origin == null) ...{
          'header': header,
          'columns':
              columns.trim().split(RegExp(r'[\s,，]+')).map(int.parse).toList(),
          'wavelength': double.parse(wave),
          'zero': double.parse(zero.replaceAll('−', '-'))
        } else ...{
          'phase': phase,
          'reflections': picks.toList()
        }
      };
      final body = <String, dynamic>{
        'asset': widget.asset['id'],
        'project': widget.project,
        'operation': 'cell_refine',
        'options': opts,
        if ((widget.previous ?? origin) != null)
          'parent': (widget.previous ?? origin)!['id']
      };
      final reply = await widget.api.postJson(
          save
              ? '/api/desktop/project/analyze'
              : '/api/desktop/crystallography/refine',
          body);
      if (!mounted) return;
      if (save) {
        Navigator.pop(context, reply);
        return;
      }
      result = reply['data'];
    } catch (e) {
      error = e.toString();
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final candidates = lines;
    final selected = result;
    final inst = origin?['params']['instrument'];
    return AlertDialog(
        title: const Text('晶胞参数精修 · 实验性'),
        content: SizedBox(
            width: 800,
            child: SingleChildScrollView(
                child: AbsorbPointer(
                    absorbing: busy,
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          const Text(
                              '仅拟合已索引反射的 2θ。请核对单色波长、反射归属和轴设置，不用于结构精修或物相定量。'),
                          DropdownButton<String>(
                              isExpanded: true,
                              hint: const Text('选择晶系及轴设置'),
                              value: system,
                              items: [
                                for (final e in crystalSystems.entries)
                                  DropdownMenuItem(
                                      value: e.key, child: Text(e.value))
                              ],
                              onChanged: (v) => change(() => system = v)),
                          if (origin == null) ...[
                            Text('索引峰表 · ${widget.asset["name"]}'),
                            for (final row in (widget.asset['metadata']?['rows']
                                        as List? ??
                                    [])
                                .take(2))
                              Text(row.take(8).join('　'),
                                  maxLines: 1, overflow: TextOverflow.ellipsis),
                            TextFormField(
                                initialValue: columns,
                                decoration: const InputDecoration(
                                    labelText:
                                        '列号依次为 h k l 2θ [u(2θ)]，从 1 起，空格分隔'),
                                onChanged: (v) => change(() => columns = v)),
                            CheckboxListTile(
                                value: header,
                                title: const Text('第一行为表头'),
                                onChanged: (v) => change(() => header = v!)),
                            Row(children: [
                              Expanded(
                                  child: TextFormField(
                                      initialValue: wave,
                                      decoration: const InputDecoration(
                                          labelText: '波长 (Å)'),
                                      onChanged: (v) =>
                                          change(() => wave = v))),
                              const SizedBox(width: 14),
                              Expanded(
                                  child: TextFormField(
                                      initialValue: zero,
                                      decoration: const InputDecoration(
                                          labelText: '零点偏移 (°)'),
                                      onChanged: (v) => change(() => zero = v)))
                            ]),
                            const Text('角度均用度。第五列可选，须为峰位标准不确定度，不可填峰宽。未提供时使用等权。')
                          ] else ...[
                            DropdownButton<int>(
                                isExpanded: true,
                                value: phase,
                                items: [
                                  for (int i = 0; i < phases.length; i++)
                                    DropdownMenuItem(
                                        value: i + 1,
                                        child: Text(
                                            '相 ${i + 1} · ${phases[i]["name"]}'))
                                ],
                                onChanged: (v) => change(() {
                                      phase = v!;
                                      picks.clear();
                                    })),
                            Text(
                                '原晶胞 (Å, °)　${phases[phase - 1]["cell"].join("　")}'),
                            Text(
                                'λ = ${inst["wavelength"]} Å　零点 ${inst["zero"]}°。仅列出唯一候选，离散峰顶采用等权。'),
                            Wrap(
                                crossAxisAlignment: WrapCrossAlignment.center,
                                children: [
                                  Text(
                                      '已选 ${picks.length} / ${candidates.length}'),
                                  TextButton(
                                      onPressed: () => change(() =>
                                          picks.addAll(candidates
                                              .map<int>((r) => r['反射号']))),
                                      child: const Text('选中全部候选')),
                                  TextButton(
                                      onPressed: () => change(picks.clear),
                                      child: const Text('清空'))
                                ]),
                            if (candidates.isEmpty)
                              const Text('没有唯一匹配，请回到多相对照检查匹配容差或平顶峰。')
                            else
                              SizedBox(
                                  height: 180,
                                  child: ListView.builder(
                                      primary: false,
                                      itemCount: candidates.length,
                                      itemBuilder: (_, i) {
                                        final r = candidates[i], id = r['反射号'];
                                        return CheckboxListTile(
                                            dense: true,
                                            value: picks.contains(id),
                                            title: Text(
                                                '#$id　${r["实测 2θ (°)"]}°　${r["hkl"]}',
                                                maxLines: 2,
                                                overflow:
                                                    TextOverflow.ellipsis),
                                            onChanged: (v) => change(() {
                                                  if (v!) {
                                                    picks.add(id);
                                                  } else {
                                                    picks.remove(id);
                                                  }
                                                }));
                                      }))
                          ],
                          CheckboxListTile(
                              value: free,
                              title: const Text('联合拟合零点偏移'),
                              subtitle:
                                  const Text('预测角 = 布拉格角 2θ + 零点。勾选后增加一个自由参数。'),
                              onChanged: (v) => change(() => free = v!)),
                          if (selected != null) ...[
                            Text(selected['summary'],
                                style: Theme.of(context).textTheme.titleMedium),
                            RefinedCell(fit: selected['cell_refinement']),
                            for (final msg in selected['warnings'])
                              Text(msg,
                                  style: TextStyle(
                                      color:
                                          Theme.of(context).colorScheme.error)),
                            ExpansionTile(
                                title: const Text('检查残差 · 按绝对偏差降序'),
                                children: [
                                  for (final r in (List.of(selected['rows'])
                                        ..sort((a, b) => b['实测 − 计算 (°)']
                                            .abs()
                                            .compareTo(a['实测 − 计算 (°)'].abs())))
                                      .take(30))
                                    Text(
                                        '(${r["h"]} ${r["k"]} ${r["l"]})　${r["实测 2θ (°)"]}°　Δ = ${r["实测 − 计算 (°)"].toStringAsPrecision(5)}°')
                                ])
                          ]
                        ])))),
        actions: [
          if (busy) const LinearProgressIndicator(),
          if (error != null)
            Text(error!,
                style: TextStyle(color: Theme.of(context).colorScheme.error)),
          TextButton(
              onPressed: busy ? null : () => Navigator.pop(context),
              child: const Text('取消')),
          OutlinedButton(
              onPressed: busy ? null : () => run(false),
              child: const Text('预览精修')),
          FilledButton(
              onPressed: busy || selected == null ? null : () => run(true),
              child: const Text('归档精修结果'))
        ]);
  }
}
