part of 'crystal_studio_view.dart';

/// Staged changes do not touch the live model. Re-indexing requires an explicit
/// confirmation when a path would otherwise acquire a different set of images.
class _GeometryDialog extends StatefulWidget {
  const _GeometryDialog(this.p, this.target);
  final CrystalPanel p;
  final String target;
  @override
  State<_GeometryDialog> createState() => _GeometryDialogState();
}

class _GeometryDialogState extends State<_GeometryDialog> {
  late final d = widget.p.d;
  late final t = widget.p.t;
  late final String oldView = d.viewId;
  late bool limited =
      widget.target != 'full' && (widget.target == 'slice' || d.sliced);
  late final values = <TextEditingController>[
    for (final n in [
      ...d.options['hkl'],
      ...d.options['reps'],
      d.options['offset'],
      d.options['thickness'] ?? d.summary['d_spacing']
    ])
      TextEditingController(text: '$n'),
  ];
  String? error;
  @override
  void dispose() {
    for (final ctrl in values) {
      ctrl.dispose();
    }
    super.dispose();
  }

  void fail(String message) => setState(() => error = message);
  Future<void> submit() async {
    final ints = [
      for (final item in values.take(6)) int.tryParse(item.text.trim())
    ];
    if (ints.any((v) => v == null)) {
      fail(t('晶面指数和各轴的复制次数必须为整数。', 'Use integers for indices and repeats.'));
      return;
    }
    final hkl = ints.take(3).cast<int>().toList(),
        reps = ints.skip(3).cast<int>().toList();
    if (hkl.every((v) => v == 0) || hkl.any((v) => v.abs() > 999)) {
      fail(t('晶面指数不能全为零，每项绝对值最多 999。',
          'Choose a nonzero plane with each index within ±999.'));
      return;
    }
    if (reps.any((v) => v < 1 || v > 12)) {
      fail(t('三个方向的复制数均为 1–12。', 'Use 1–12 repeats per axis.'));
      return;
    }
    final offset = limited ? double.tryParse(values[6].text.trim()) : 0.0;
    final thickness = limited ? double.tryParse(values[7].text.trim()) : null;
    if (offset == null ||
        !offset.isFinite ||
        limited &&
            (thickness == null || !thickness.isFinite || thickness <= 0)) {
      fail(t('请输入有限偏移值和正厚度，单位为 Å。',
          'Use a finite offset and positive thickness in Å.'));
      return;
    }
    final changed = hkl.join(',') != (d.options['hkl'] as List).join(',') ||
        reps.join(',') != (d.options['reps'] as List).join(',') ||
        d.options['offset'] != offset ||
        d.options['thickness'] != thickness;
    if (changed && d.hasMarks) {
      if (!await studioConfirm(context,
          title: t('更改几何并重新选点？', 'Change geometry and reset picks?'),
          body: Text(t(
              '新范围会重新编号，清除当前选点和 ${d.paths.length} 条保留测量。要保留它们，请取消后先归档。',
              'Re-indexing clears the current selection and ${d.paths.length} pinned paths. Cancel to archive them first.')),
          accept: t('重新选点', 'Reset picks'),
          cancel: t('取消', 'Cancel'))) return;
    }
    if (!mounted || d.viewId != oldView || !widget.p.enabled) return;
    final next = switch (widget.target) {
      'projection' => 'projection',
      'atoms' => 'atoms',
      _ => limited ? 'slice' : 'space'
    };
    Navigator.pop(context, <String, dynamic>{
      'hkl': hkl,
      'reps': reps,
      'offset': offset,
      'thickness': thickness,
      'mode': next
    });
  }

  @override
  Widget build(BuildContext context) {
    Widget field(int i, String name, {String? unit}) => TextField(
          key: ValueKey('crystal-param-$i'),
          controller: values[i],
          keyboardType:
              TextInputType.numberWithOptions(decimal: i >= 6, signed: true),
          textInputAction: TextInputAction.next,
          decoration:
              InputDecoration(labelText: name, suffixText: unit, isDense: true),
        );
    Widget triple(int start, String labels) => Row(children: [
          for (var i = 0; i < 3; i++) ...[
            if (i > 0) const SizedBox(width: 9),
            Expanded(child: field(start + i, labels[i])),
          ],
        ]);
    return AlertDialog(
        scrollable: true,
        insetPadding: const EdgeInsets.all(12),
        title: Text(t('晶面、超胞与切片', 'Plane, supercell & slice')),
        content: SizedBox(
            width: 455,
            child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text('${widget.p.group}  ·  ${d.plane}  ·  ${d.replicas}',
                      style: _mono),
                  StudioHeading(t('晶面指数', 'Miller indices')),
                  triple(0, 'hkl'),
                  StudioHeading(t('沿晶轴复制 · 各 1–12', 'Repeats · 1–12 per axis')),
                  triple(3, 'abc'),
                  Text(
                      t('对称展开后超胞最多 60 000 个位点。',
                          'Up to 60,000 sites after expansion.'),
                      style: _mono),
                  SwitchListTile(
                      contentPadding: EdgeInsets.zero,
                      value: limited,
                      key: const Key('crystal-slab'),
                      title: Text(t('限定切片厚度', 'Limit slice thickness')),
                      onChanged: (v) => setState(() => limited = v)),
                  if (limited) ...[
                    field(6, t('偏移', 'Offset'), unit: 'Å'),
                    const SizedBox(height: 9),
                    field(7, t('厚度', 'Thickness'), unit: 'Å'),
                    const SizedBox(height: 8),
                    Text(
                        t('从超胞中心沿 (hkl) 法向量计偏移。厚度覆盖偏移两侧各一半。',
                            'Offset is measured from the supercell centre along the (hkl) normal. Thickness spans both sides equally.'),
                        style: _mono),
                  ] else
                    Text(t('保留整个超胞深度。', 'Include the entire supercell depth.'),
                        style: _mono),
                  if (error != null) StudioNotice(error!, error: true),
                ])),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context),
              child: Text(t('取消', 'Cancel'))),
          FilledButton(
              onPressed: submit,
              key: const Key('crystal-apply'),
              child: Text(t('更新模型', 'Apply'))),
        ]);
  }
}
