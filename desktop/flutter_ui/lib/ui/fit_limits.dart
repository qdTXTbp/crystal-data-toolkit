import 'package:flutter/material.dart';

const peakShapes = {
  'gaussian': '高斯峰',
  'lorentzian': '洛伦兹峰',
  'pseudo_voigt': '伪 Voigt',
  'voigt': 'Voigt 卷积',
  'split_gaussian': '非对称高斯峰'
};

class PeakLimits extends StatefulWidget {
  const PeakLimits(
      {super.key, required this.row, this.axis = '', this.signal = ''});
  final String axis, signal;
  final Map row;
  @override
  State<PeakLimits> createState() => _PeakLimitsState();
}

class _PeakLimitsState extends State<PeakLimits> {
  static const fields = {'center': '峰位', 'height': '峰高', 'fwhm': '半高全宽'};
  late String shape = widget.row['shape'] ?? 'default';
  late final ratio =
      TextEditingController(text: widget.row['area_ratio']?.toString() ?? '');
  late final limits = {
    for (final k in fields.keys)
      k: [
        for (int i = 0; i < 2; i++)
          TextEditingController(
              text: widget.row['bounds']?[k]?[i]?.toString() ?? '')
      ]
  };
  String? issue;
  String? invalidField;

  @override
  void initState() {
    super.initState();
    _validate();
  }

  @override
  void dispose() {
    ratio.dispose();
    for (final row in limits.values) {
      for (final c in row) {
        c.dispose();
      }
    }
    super.dispose();
  }

  Map<String, dynamic>? _validate() {
    issue = null;
    invalidField = null;
    final bounds = <String, List<double>>{};
    for (final e in limits.entries) {
      final lo = e.value[0].text.trim(), hi = e.value[1].text.trim();
      if (lo.isEmpty && hi.isEmpty) continue;
      final a = double.tryParse(lo), b = double.tryParse(hi);
      final initial = widget.row[e.key];
      if (a == null ||
          b == null ||
          !a.isFinite ||
          !b.isFinite ||
          a >= b ||
          initial is! num ||
          !initial.isFinite ||
          initial < a ||
          initial > b ||
          (e.key != 'center' && a <= 0)) {
        invalidField = e.key;
        issue = '${fields[e.key]}上下界需成对填写，包含初值且下限小于上限。峰高与半高全宽须为正。';
        return null;
      }
      bounds[e.key] = [a, b];
    }
    final text = ratio.text.trim();
    final r = double.tryParse(text);
    if (text.isNotEmpty &&
        (r == null || !r.isFinite || r <= 0 || bounds.containsKey('height'))) {
      invalidField = 'ratio';
      issue = '面积比须为正，不能同时指定峰高上下界。';
      return null;
    }
    return <String, dynamic>{
      if (shape != 'default') 'shape': shape,
      if (bounds.isNotEmpty) 'bounds': bounds,
      if (r != null) 'area_ratio': r,
    };
  }

  void _changed(String _) => setState(() {
        _validate();
      });

  void save() {
    final options = _validate();
    if (options != null) Navigator.pop(context, options);
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
          title: Text('分量约束 · 初始峰位 ${widget.row["center"] ?? "—"}'),
          content: SizedBox(
              width: 440,
              child: SingleChildScrollView(
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      mainAxisSize: MainAxisSize.min,
                      children: [
                    DropdownButton<String>(
                        isExpanded: true,
                        value: shape,
                        items: [
                          for (final e in const {
                            'default': '沿用整体峰型',
                            ...peakShapes
                          }.entries)
                            DropdownMenuItem(value: e.key, child: Text(e.value))
                        ],
                        onChanged: (v) => setState(() => shape = v!)),
                    const Text('不约束的上下界请同时留空。共享半高全宽时取各峰允许区间的交集。'),
                    for (final e in fields.entries) ...[
                      Row(children: [
                        for (int i = 0; i < 2; i++)
                          Expanded(
                              child: Padding(
                                  padding: const EdgeInsets.all(5),
                                  child: TextField(
                                      key: ValueKey('${e.key}-$i'),
                                      controller: limits[e.key]![i],
                                      onChanged: _changed,
                                      decoration: InputDecoration(
                                          suffixText: e.key == 'height'
                                              ? widget.signal
                                              : widget.axis,
                                          labelText:
                                              '${e.value}${i == 0 ? "下限" : "上限"}'))))
                      ]),
                      if (invalidField == e.key)
                        Text(issue!,
                            style: TextStyle(
                                color: Theme.of(context).colorScheme.error)),
                    ],
                    TextField(
                        key: const ValueKey('area-ratio'),
                        onChanged: _changed,
                        controller: ratio,
                        decoration: const InputDecoration(
                            labelText: '峰面积 / 基准峰面积（选填）')),
                    const Text(
                        '基准峰是初始峰位最小的峰，其面积比请留空。填写后由面积比推导该分量峰高。移动或删除峰后请核对基准。'),
                    if (invalidField == 'ratio')
                      Text(issue!,
                          style: TextStyle(
                              color: Theme.of(context).colorScheme.error)),
                  ]))),
          actions: [
            TextButton(
                onPressed: () => Navigator.pop(context, <String, dynamic>{}),
                child: const Text('清除约束与独立峰型')),
            TextButton(
                onPressed: () => Navigator.pop(context),
                child: const Text('取消')),
            FilledButton(
                onPressed: issue == null ? save : null,
                child: const Text('应用约束'))
          ]);
}
