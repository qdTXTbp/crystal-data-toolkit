import 'dart:convert';
import 'package:flutter/material.dart';
import '../api.dart';

const widthPath = '/api/desktop/crystallography/width';
const widthStandard = 'width_standard', widthSample = 'crystallite';

class WidthSummary extends StatelessWidget {
  const WidthSummary({super.key, required this.data});
  final Map data;
  @override
  Widget build(BuildContext context) {
    final Map view = data['line_width'];
    String number(dynamic value) =>
        value == null ? '不可估' : (value as num).toStringAsPrecision(6);
    if (view['mode'] == 'standard') {
      return SelectableText(
          '校准范围 ${view["lo"]}–${view["hi"]}°　最大相对残差 ${number(view["max_relative_error"] * 100)}%\n'
          '${view["usable"] ? "可在范围内引用" : "仅供复核，不能用于样品校正"}');
    }
    final Map? wh = view['wh'];
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(view['power'] == 1
          ? 'W–H　β cos θ = Kλ/D + 4ε sin θ'
          : 'W–H　(β cos θ)² = (Kλ/D)² + (4ε sin θ)²'),
      if (wh != null) ...[
        SelectableText(
            'D = ${number(wh["size_nm"])} nm　ε = ${number(wh["strain"])}　R² = ${number(wh["r2"])}\n'
            '截距 ${number(wh["intercept"])} ± ${number(wh["intercept_se"])}　斜率 ${number(wh["slope"])} ± ${number(wh["slope_se"])}\n'
            '± 表示回归标准误　自由度 ${wh["dof"]}　条件数 ${number(wh["condition"])}')
      ] else
        const Text('未得到 W–H 回归，逐峰结果和排除原因见表。')
    ]);
  }
}

class WidthDialog extends StatefulWidget {
  const WidthDialog(
      {super.key,
      required this.api,
      required this.project,
      required this.asset,
      required this.operation,
      required this.standards,
      required this.fits,
      this.parent});
  final Api api;
  final String project, operation;
  final Map asset;
  final Map? parent;
  final List standards, fits;
  @override
  State<WidthDialog> createState() => _WidthDialogState();
}

class _WidthDialogState extends State<WidthDialog> {
  bool get sample => widget.operation == widthSample;
  bool get table => widget.asset['kind'] == 'table';
  late final Map old = widget.parent?['operation'] == widget.operation
      ? widget.parent!['params']
      : {};
  late final Map conditions = widget.asset['metadata']?['conditions'] ?? {};
  late final Map<String, String> fields = {
    'instrument': old['instrument'] ?? conditions['instrument'] ?? '',
    'standard': old['standard'] ?? '',
    'wavelength': (old['wavelength'] ?? conditions['wavelength_angstrom'] ?? '')
        .toString(),
    'k': (old['k'] ?? .9).toString(),
    'columns': (old['columns'] ?? [1, 2]).join(' '),
    'margin': (old['margin'] ?? 0).toString(),
    for (final k in ['instrument_deg', 'lo', 'hi']) k: (old[k] ?? '').toString()
  };
  late String mode = old['mode'] ??
      (widget.standards.isNotEmpty
          ? 'reference'
          : table
              ? 'column'
              : 'fixed');
  late String? shape =
      old['shape'] ?? (table ? null : widget.parent?['params']['shape']);
  late String? unit = old['unit'];
  late String? reference = old['reference']?['id'];
  late bool header = old['header'] ?? true;
  late final List<String> ids = table
      ? <String>[]
      : List<String>.from(old['fits'] ?? [widget.parent!['id']]);
  late String model =
      old['wh_model'] ?? (shape == 'lorentzian' ? 'linear' : 'quadratic');
  int revision = 0;
  bool confirmed = false, busy = false;
  String? error;
  Map? preview;
  final resultsKey = GlobalKey();
  final scroll = ScrollController();
  @override
  void initState() {
    super.initState();
    if (!['lorentzian', 'gaussian'].contains(shape)) shape = null;
    if (sample && mode == 'column' && old.isEmpty) fields['columns'] = '1 2 3';
  }

  @override
  void dispose() {
    scroll.dispose();
    super.dispose();
  }

  void change(VoidCallback fn, {bool review = true}) => setState(() {
        fn();
        preview = null;
        error = null;
        if (review) confirmed = false;
      });
  Map? get standard =>
      widget.standards.where((s) => s['id'] == reference).firstOrNull;
  double numField(String field) {
    final value = double.tryParse(fields[field]!.trim().replaceAll('−', '-'));
    if (value == null || !value.isFinite)
      throw const FormatException('请填写完整的有限数值。');
    return value;
  }

  Map<String, dynamic> options() {
    if (shape == null) throw const FormatException('请选择已核对的峰形。');
    if (table && unit == null) throw const FormatException('请声明 FWHM 单位。');
    if (sample && mode == 'reference' && standard == null)
      throw const FormatException('请选择标准样校准。');
    return {
      'shape': shape,
      'instrument': fields['instrument']!.trim(),
      'wavelength': numField('wavelength'),
      if (table) ...{
        'header': header,
        'unit': unit,
        'columns': fields['columns']!
            .trim()
            .split(RegExp(r'[\s,，]+'))
            .map(int.parse)
            .toList()
      } else
        'fits': ids,
      if (!sample || mode != 'reference')
        'standard': fields['standard']!.trim(),
      if (sample) ...{
        'mode': mode,
        'k': numField('k'),
        'margin': numField('margin'),
        'confirmed': confirmed,
        'wh_model': model,
        if (mode == 'reference')
          'reference': {'id': reference, 'project': standard!['project']},
        if (mode == 'fixed')
          for (final k in ['instrument_deg', 'lo', 'hi']) k: numField(k)
      }
    };
  }

  Future<void> run(bool save) async {
    if (busy) return;
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final body = <String, dynamic>{
        'project': widget.project,
        'asset': widget.asset['id'],
        'operation': widget.operation,
        if (widget.parent != null) 'parent': widget.parent!['id'],
        'options': options()
      };
      final response = await widget.api
          .postJson(save ? '/api/desktop/project/analyze' : widthPath, body);
      if (!mounted) return;
      if (save) {
        Navigator.pop(context, response);
        return;
      }
      preview = response;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && resultsKey.currentContext != null)
          Scrollable.ensureVisible(resultsKey.currentContext!,
              alignment: 0, duration: const Duration(milliseconds: 180));
      });
    } catch (e) {
      error = e.toString();
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Widget field(String key, String label, {double width = 190}) => SizedBox(
      width: width,
      child: TextFormField(
          key: ValueKey((key, revision)),
          initialValue: fields[key],
          decoration: InputDecoration(labelText: label),
          onChanged: (s) => change(() => fields[key] = s)));
  Widget select(String title, String? selected, Map<String, String> choices,
          ValueChanged<String> update) =>
      DropdownButtonFormField<String>(
          key: ValueKey((title, revision)),
          isExpanded: true,
          decoration: InputDecoration(labelText: title),
          initialValue: choices.containsKey(selected) ? selected : null,
          items: [
            for (final e in choices.entries)
              DropdownMenuItem(
                  value: e.key,
                  child: Text(e.value, overflow: TextOverflow.ellipsis))
          ],
          onChanged: (v) {
            if (v != null) change(() => update(v));
          });
  Widget results(Map reply) {
    final data = reply['data'];
    final rows = data['rows'] as List;
    return Column(
        key: resultsKey,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Divider(),
          Text(data['summary'], style: Theme.of(context).textTheme.titleMedium),
          if (reply['params']?['column_labels'] case final List labels)
            Text('原表选列顺序　${labels.join("  /  ")}'),
          WidthSummary(data: data),
          for (final entry in (data['metrics'] as Map).entries)
            Text('${entry.key}　${(entry.value as num).toStringAsPrecision(6)}'),
          for (final w in data['warnings'])
            Text(w,
                style: TextStyle(color: Theme.of(context).colorScheme.error)),
          if (reply['plot'] != null)
            Center(
                child: Image.memory(base64Decode(reply['plot']),
                    height: 340, fit: BoxFit.contain)),
          ExpansionTile(title: Text('逐峰复核 · ${rows.length} 条'), children: [
            SizedBox(
                height: 220,
                child: ListView.builder(
                    primary: false,
                    itemCount: rows.length,
                    itemBuilder: (_, i) {
                      final Map row = rows[i];
                      return SelectableText(row.entries
                          .map((e) => '${e.key} ${e.value ?? "—"}')
                          .join('　'));
                    }))
          ])
        ]);
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
        title: Text(sample ? '晶粒尺寸与微应变 · 实验性' : '仪器展宽校准 · 实验性'),
        content: SizedBox(
            width: 770,
            child: SingleChildScrollView(
                controller: scroll,
                child: AbsorbPointer(
                    absorbing: busy,
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Text(widget.asset['name'],
                              style: Theme.of(context).textTheme.titleMedium),
                          Text(sample
                              ? '采用 2θ 峰位和 FWHM。仅适用于单相孤立衍射峰，不能把峰宽直接解释为粒径。'
                              : '用至少 4 个不同角度的标准样峰拟合 FWHM² = U tan²θ + V tanθ + W。标准样自身展宽应可忽略或已修正。'),
                          if (sample) ...[
                            select('仪器展宽来源', mode, {
                              if (widget.standards.isNotEmpty)
                                'reference': '引用已归档的标准样校准',
                              if (table) 'column': '逐行仪器 FWHM',
                              'fixed': '校准区间内固定 FWHM'
                            }, (v) {
                              if ((mode == 'column') != (v == 'column'))
                                fields['columns'] =
                                    v == 'column' ? '1 2 3' : '1 2';
                              mode = v;
                              revision++;
                            }),
                            if (mode == 'reference') ...[
                              select('选择已归档校准', reference, {
                                for (final s in widget.standards)
                                  s['id']:
                                      '${s["sample"]} · ${s["name"]} v${s["version"]} · ${s["standard"]}'
                              }, (v) {
                                reference = v;
                                final ref = standard!;
                                if (conditions['instrument'] == null)
                                  fields['instrument'] = ref['instrument'];
                                if (conditions['wavelength_angstrom'] == null)
                                  fields['wavelength'] =
                                      ref['wavelength'].toString();
                                if (table) shape = ref['shape'];
                                model = shape == 'lorentzian'
                                    ? 'linear'
                                    : 'quadratic';
                                revision++;
                              }),
                              if (standard case final Map s)
                                Text(
                                    '标定范围 ${s["lo"]}–${s["hi"]}°　λ ${s["wavelength"]} Å　${s["instrument"]}　${s["shape"]}')
                            ]
                          ],
                          if (table) ...[
                            for (final r in (widget.asset['metadata']?['rows']
                                        as List? ??
                                    [])
                                .take(2))
                              Text(r.take(8).join('　'),
                                  maxLines: 1, overflow: TextOverflow.ellipsis),
                            CheckboxListTile(
                                title: const Text('第一行为表头'),
                                value: header,
                                onChanged: (v) => change(() => header = v!)),
                            field(
                                'columns',
                                sample && mode == 'column'
                                    ? '列号 · 2θ (°)、实测宽、仪器宽'
                                    : '列号 · 2θ (°)、实测宽',
                                width: 320),
                            select(
                                '表格内 FWHM 单位',
                                unit,
                                {'deg': '度 (°)', 'rad': '弧度 (rad)'},
                                (v) => unit = v),
                            const Text(
                                '峰位列始终使用 2θ 度。只填半高全宽，不能填 σ、半高半宽或积分宽度。若有两列宽度，须使用相同单位。')
                          ] else ...[
                            const Text(
                                '来自相同原件、同一通道的拟合区间。可合并不重叠区间；有风险警告的拟合请先复核。'),
                            for (final f in widget.fits)
                              CheckboxListTile(
                                  dense: true,
                                  title: Text(
                                      'v${f["params"]["provenance"]["version"]}　${f["params"]["lo"]}–${f["params"]["hi"]}°　${f["params"]["shape"]}'),
                                  value: ids.contains(f['id']),
                                  onChanged: f['id'] == ids.first
                                      ? null
                                      : (v) => change(() {
                                            if (v!) {
                                              ids.add(f['id']);
                                            } else {
                                              ids.remove(f['id']);
                                            }
                                          }))
                          ],
                          select('峰形近似', shape, {
                            'gaussian': '高斯 · 平方差开根',
                            'lorentzian': '洛伦兹 · 线性扣除'
                          }, (v) {
                            shape = v;
                            model = v == 'lorentzian' ? 'linear' : 'quadratic';
                            revision++;
                          }),
                          Wrap(spacing: 12, runSpacing: 6, children: [
                            field('instrument', '仪器及光路标识', width: 260),
                            field('wavelength', '波长 λ (Å)'),
                            if (!sample || mode != 'reference')
                              field('standard', '标准样编号及校准条件', width: 340),
                            if (sample) ...[
                              if (mode == 'fixed') ...[
                                field('instrument_deg', '固定仪器 FWHM (°)'),
                                field('lo', '校准起点 2θ (°)'),
                                field('hi', '校准终点 2θ (°)')
                              ],
                              field('k', '形状因子 K'),
                              field('margin', '最小可分辨峰宽差 (°)', width: 220)
                            ]
                          ]),
                          if (sample) ...[
                            select(
                                'W–H 尺寸与应变相加模型',
                                model,
                                {
                                  'linear': '线性相加 · β cos θ 对 4 sin θ',
                                  'quadratic': '平方相加 · (β cos θ)² 对 (4 sin θ)²'
                                },
                                (v) => model = v),
                            const Text(
                                '峰宽差未超过设定值或两倍校准 RMSE 时不估计尺寸。宽度单位仅作用于输入列。'),
                            CheckboxListTile(
                                title: const Text('已核对同一测量条件、孤立单相峰和半高宽定义'),
                                value: confirmed,
                                onChanged: (v) =>
                                    change(() => confirmed = v!, review: false))
                          ],
                          if (preview case final Map reply) results(reply)
                        ])))),
        actions: [
          if (error != null)
            Text(error!,
                style: TextStyle(color: Theme.of(context).colorScheme.error)),
          if (busy) const LinearProgressIndicator(),
          TextButton(
              onPressed: busy ? null : () => Navigator.pop(context),
              child: const Text('取消')),
          OutlinedButton(
              onPressed: busy || sample && !confirmed ? null : () => run(false),
              child: const Text('预览结果')),
          FilledButton(
              onPressed: busy || preview == null ? null : () => run(true),
              child: const Text('归档结果'))
        ]);
  }
}
