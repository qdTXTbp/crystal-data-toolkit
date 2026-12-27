import 'dart:convert';
import 'dart:math' as math;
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
      : List<String>.from(old['fits'] ??
          [if (widget.parent?['operation'] == 'fit') widget.parent!['id']]);
  late String model =
      old['wh_model'] ?? (shape == 'lorentzian' ? 'linear' : 'quadratic');
  int revision = 0;
  bool confirmed = false, busy = false;
  String? error;
  Map? preview;
  final resultsKey = GlobalKey();
  final scroll = ScrollController();
  final _anchors = <String, GlobalKey>{};
  final _focus = <String, FocusNode>{};
  GlobalKey _anchor(String key) => _anchors.putIfAbsent(key, () => GlobalKey());
  FocusNode _node(String key) => _focus.putIfAbsent(key, () => FocusNode());

  void _jump(String key) {
    final target = _anchors[key]?.currentContext;
    if (target == null) return;
    _focus[key]?.requestFocus();
    Scrollable.ensureVisible(target,
        alignment: .35, duration: const Duration(milliseconds: 180));
  }

  @override
  void initState() {
    super.initState();
    if (!['lorentzian', 'gaussian'].contains(shape)) shape = null;
    if (sample && mode == 'column' && old.isEmpty) fields['columns'] = '1 2 3';
  }

  @override
  void dispose() {
    for (final node in _focus.values) {
      node.dispose();
    }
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

  static bool _closeWave(double actual, num expected) =>
      (actual - expected).abs() <=
      1e-6 * math.max(actual.abs(), expected.abs());

  // Check only the available table preview. The service rechecks every row,
  // headers, source integrity and calibration quality before calculation.
  String? _tableIssue() {
    final perPeak = sample && mode == 'column';
    final count = perPeak ? 3 : 2;
    final numbers = fields['columns']!
        .trim()
        .split(RegExp(r'[\s,，]+'))
        .map((text) => int.tryParse(text, radix: 10) ?? 0)
        .toList();
    if (numbers.length != count ||
        numbers.toSet().length != count ||
        numbers.any((n) => n < 1 || n > 4096)) {
      return perPeak ? '逐峰校正须指定三个不同列号（2θ、实测宽、仪器宽）' : '请指定两个不同列号（2θ、实测宽），从 1 开始';
    }
    final metadata = widget.asset['metadata'];
    final rows = metadata?['rows'];
    if (rows is! List) return null;
    final truncated = metadata['truncated'] == true;
    final start = header ? 1 : 0;
    if (!truncated && rows.length < start + (sample ? 1 : 4)) {
      return sample ? '表头下没有可用峰宽，请核对表头设置' : '校准需要至少 4 个独立标准峰，请核对表头和原表';
    }
    for (var i = start; i < rows.length; i++) {
      final row = rows[i];
      if (row is! List) continue;
      for (var j = 0; j < count; j++) {
        final col = numbers[j];
        if (truncated && col > 64) continue;
        final label = ['2θ 峰位', '实测 FWHM', '逐峰仪器 FWHM'][j];
        if (col > row.length) return '第 ${i + 1} 行缺少 $label（第 $col 列）';
        if (j > 0 && unit == null) continue;
        final raw = row[col - 1]?.toString().trim() ?? '';
        if (truncated && raw.length >= 512) continue;
        final value = double.tryParse(raw);
        final radians = j > 0 && unit == 'rad';
        if (value == null ||
            !value.isFinite ||
            value <= 0 ||
            value >= (radians ? math.pi : 180)) {
          return '第 ${i + 1} 行第 $col 列 $label 须大于 0 且小于 ${radians ? 'π rad' : '180°'}';
        }
      }
    }
    return null;
  }

  Map<String, String> get _missing {
    final issues = <String, String>{};
    void requiredText(String key, String label) {
      final value = fields[key]!.trim();
      if (value.isEmpty) {
        issues[key] = '请填写$label';
      } else if (value.runes.length > 150 || value.runes.any((c) => c < 32)) {
        issues[key] = '${label}须为 1–150 个有效字符';
      }
    }

    double? bounded(String key, String label, num min, num max) {
      final raw = fields[key]!.trim().replaceAll('−', '-');
      final value = double.tryParse(raw);
      if (value == null || !value.isFinite || value < min || value > max) {
        issues[key] = raw.isEmpty ? '请填写$label' : '${label}需在 $min–$max 范围内';
        return null;
      }
      return value;
    }

    requiredText('instrument', '仪器及光路标识');
    final wave = bounded('wavelength', '波长 λ（Å）', .01, 10);
    final instrument = fields['instrument']!.trim();
    if (instrument.isNotEmpty &&
        (conditions['instrument'] ?? '') != '' &&
        instrument != conditions['instrument']) {
      issues['instrument'] = '仪器标识须与原件记录一致';
    }
    if (wave != null &&
        conditions['wavelength_angstrom'] is num &&
        !_closeWave(wave, conditions['wavelength_angstrom'])) {
      issues['wavelength'] = '波长须与原件记录一致';
    }
    if (sample && mode == 'reference') {
      final ref = standard;
      if (ref == null || ref['project'] == null) {
        issues['reference'] = '请选择可用的标准样校准，或切换展宽来源';
      } else {
        if (instrument.isNotEmpty && instrument != ref['instrument']) {
          issues['reference'] = '请选择仪器及光路一致的标准样';
        } else if (wave != null &&
            ref['wavelength'] is num &&
            !_closeWave(wave, ref['wavelength'])) {
          issues['reference'] = '请选择波长一致的标准样';
        } else if (shape != null && shape != ref['shape']) {
          issues['shape'] = '峰形须与标准样一致';
        }
      }
    } else {
      requiredText('standard', sample ? '仪器展宽来源和校准条件' : '标准样编号和校准条件');
    }
    if (sample && mode == 'fixed') {
      bounded('instrument_deg', '固定仪器 FWHM（°）', 1e-8, 179.99);
      final lo = bounded('lo', '校准起点 2θ（°）', 0, 180);
      final hi = bounded('hi', '校准终点 2θ（°）', 0, 180);
      if (lo != null && hi != null && hi <= lo) issues['hi'] = '校准终点须大于起点';
    }
    if (table) {
      if (!const {'deg', 'rad'}.contains(unit))
        issues['unit'] = '请声明 FWHM 单位（度或弧度）';
      final problem = _tableIssue();
      if (problem != null) issues['columns'] = problem;
    } else if (ids.isEmpty ||
        ids.length > 64 ||
        ids.toSet().length != ids.length ||
        !ids.every((id) => widget.fits.any((f) => f['id'] == id))) {
      issues['fits'] = '请从原件选择 1–64 个已归档的拟合结果';
    }
    if (shape == null) issues['shape'] = '请选择高斯或洛伦兹峰形';
    if (sample) {
      if (!{'reference', 'fixed', if (table) 'column'}.contains(mode)) {
        issues['mode'] = '请选择仪器展宽来源';
      }
      bounded('k', '形状因子 K', .01, 5);
      bounded('margin', '最小可分辨峰宽差（°）', 0, 90);
      if (!{'linear', 'quadratic'}.contains(model))
        issues['model'] = '请选择 W–H 模型';
      if (!confirmed) issues['confirmed'] = '请确认测量条件一致、所选峰为单相孤立峰，且峰宽采用半高全宽（FWHM）';
    }
    return issues;
  }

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
    if (busy || _missing.isNotEmpty || (save && preview == null)) return;
    FocusScope.of(context).unfocus();
    setState(() {
      busy = true;
      error = null;
      if (!save) preview = null;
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
      key: _anchor(key),
      width: width,
      child: TextFormField(
          key: ValueKey((key, revision)),
          focusNode: _node(key),
          enabled: !busy,
          initialValue: fields[key],
          decoration: InputDecoration(labelText: label),
          onChanged: (s) => change(() => fields[key] = s)));
  Widget select(String id, String title, String? selected,
          Map<String, String> choices, ValueChanged<String> update) =>
      KeyedSubtree(
          key: _anchor(id),
          child: DropdownButtonFormField<String>(
              key: ValueKey((title, revision)),
              focusNode: _node(id),
              isExpanded: true,
              decoration: InputDecoration(labelText: title),
              initialValue: choices.containsKey(selected) ? selected : null,
              items: [
                for (final e in choices.entries)
                  DropdownMenuItem(
                      value: e.key,
                      child: Text(e.value, overflow: TextOverflow.ellipsis))
              ],
              onChanged: busy
                  ? null
                  : (v) {
                      if (v != null) change(() => update(v));
                    }));

  Widget _requirements(Map<String, String> missing) {
    final colors = Theme.of(context).colorScheme;
    return Container(
      key: const Key('width-checklist'),
      width: double.infinity,
      margin: const EdgeInsets.symmetric(vertical: 10),
      padding: const EdgeInsets.symmetric(vertical: 8, horizontal: 12),
      decoration: BoxDecoration(
        color: colors.primaryContainer.withValues(alpha: .32),
        borderRadius: BorderRadius.circular(8),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(
            missing.isEmpty
                ? '必填条件已齐 · 预览时将核验完整峰表和来源'
                : '待核对 ${missing.length} 项 · 点击条目定位',
            style: Theme.of(context).textTheme.titleSmall),
        if (missing.isNotEmpty)
          Wrap(spacing: 6, children: [
            for (final item in missing.entries)
              TextButton.icon(
                key: ValueKey('width-issue-${item.key}'),
                style: TextButton.styleFrom(
                    visualDensity: VisualDensity.compact,
                    tapTargetSize: MaterialTapTargetSize.shrinkWrap),
                onPressed: busy ? null : () => _jump(item.key),
                icon: const Icon(Icons.arrow_downward, size: 15),
                label: Text(item.value),
              ),
          ]),
      ]),
    );
  }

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
    final missing = _missing;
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
                              ? '采用 2θ 峰位和半高全宽（FWHM）。仅适用于单相孤立衍射峰，不能把峰宽直接解释为粒径。'
                              : '用至少 4 个不同角度的标准样峰拟合 FWHM² = U tan²θ + V tanθ + W。标准样自身展宽应可忽略或已修正。'),
                          _requirements(missing),
                          if (sample) ...[
                            select('mode', '仪器展宽来源', mode, {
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
                              select('reference', '选择已归档校准', reference, {
                                for (final s in widget.standards)
                                  s['id']:
                                      '${s["sample"]} · ${s["name"]} v${s["version"]} · ${s["standard"]}'
                              }, (v) {
                                reference = v;
                                final ref = standard!;
                                if ((conditions['instrument'] ?? '') == '')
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
                                'unit',
                                '表格内 FWHM 单位',
                                unit,
                                {'deg': '度 (°)', 'rad': '弧度 (rad)'},
                                (v) => unit = v),
                            const Text(
                                '峰位列用度（°）表示 2θ。峰宽列只填半高全宽（FWHM），不能填 σ、半高半宽（HWHM）或积分宽度。若有两列峰宽，须使用相同单位。')
                          ] else ...[
                            Text('使用同一原件和通道的非重叠拟合区间。请先复核收敛状态、峰形和参数约束。',
                                key: _anchor('fits')),
                            for (final f in widget.fits)
                              CheckboxListTile(
                                  dense: true,
                                  title: Text(
                                      'v${f["params"]["provenance"]["version"]}　${f["params"]["lo"]}–${f["params"]["hi"]}°　${f["params"]["shape"]}'),
                                  value: ids.contains(f['id']),
                                  onChanged: f['id'] == ids.firstOrNull
                                      ? null
                                      : (v) => change(() {
                                            if (v!) {
                                              ids.add(f['id']);
                                            } else {
                                              ids.remove(f['id']);
                                            }
                                          }))
                          ],
                          select('shape', '峰形近似', shape, {
                            'gaussian': '高斯 · 平方差的平方根',
                            'lorentzian': '洛伦兹 · 峰宽相减'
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
                                'model',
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
                                key: _anchor('confirmed'),
                                focusNode: _node('confirmed'),
                                title: const Text('已确认测量条件一致，所选峰为单相孤立峰，峰宽采用半高全宽（FWHM）'),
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
          if (missing.isNotEmpty)
            Tooltip(
                message: missing.values.join('\n'),
                child: TextButton.icon(
                    key: const ValueKey('width-next-issue'),
                    onPressed: busy ? null : () => _jump(missing.keys.first),
                    icon: const Icon(Icons.my_location_outlined, size: 17),
                    label: Text('定位待核对项（${missing.length}）'))),
          TextButton(
              onPressed: busy ? null : () => Navigator.pop(context),
              child: const Text('取消')),
          OutlinedButton(
              onPressed: busy || missing.isNotEmpty ? null : () => run(false),
              child: const Text('预览结果')),
          FilledButton(
              onPressed: busy || missing.isNotEmpty || preview == null
                  ? null
                  : () => run(true),
              child: const Text('归档结果'))
        ]);
  }
}
