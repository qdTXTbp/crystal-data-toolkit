import 'package:flutter/material.dart';

class XrdDifferenceDialog extends StatefulWidget {
  const XrdDifferenceDialog({super.key, this.lo, this.hi});
  final num? lo, hi;

  @override
  State<XrdDifferenceDialog> createState() => _XrdDifferenceDialogState();
}

class _XrdDifferenceDialogState extends State<XrdDifferenceDialog> {
  final _form = GlobalKey<FormState>();
  final _gridStep = TextEditingController(text: '0.02');
  final _scale = TextEditingController(text: '1');
  String grid = 'measured';
  String background = 'none';
  String scaleMode = 'least_squares';

  @override
  void dispose() {
    _gridStep.dispose();
    _scale.dispose();
    super.dispose();
  }

  String? _number(String? raw, double low, double high) {
    final value = double.tryParse((raw ?? '').trim());
    if (value == null || !value.isFinite) return '请输入有效数字';
    if (value < low || value > high) return '请输入 $low–$high 之间的数值';
    return null;
  }

  int? get _gridCount {
    final step = double.tryParse(_gridStep.text.trim());
    if (widget.lo == null || widget.hi == null || step == null ||
        !step.isFinite || step < .005 || step > 5) return null;
    final count = (widget.hi! - widget.lo!) / step;
    return count.isFinite ? (count + 1e-9).floor() + 1 : null;
  }

  String? _stepIssue(String? value) {
    final issue = _number(value, .005, 5);
    if (issue != null) return issue;
    final count = _gridCount;
    if (count == null) return null;
    if (count < 30) return '仅 $count 点，请减小间距，至少需要 30 点。';
    if (count > 20000) return '已有 $count 点，请增大间距，最多 20,000 点。';
    return null;
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
        title: const Text('生成 XRD 差值图'),
        content: SizedBox(
            width: 500,
            child: Form(
                key: _form,
                child: SingleChildScrollView(
                    child: Column(
                        mainAxisSize: MainAxisSize.min,
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                      const Text('保留原比对记录。实测与模拟分别按区间峰顶归一至 100，仅在对齐后的重合区间计算。强度比例用于扣背景后的模拟谱，1:1 保留归一化比例。'),
                      const SizedBox(height: 12),
                      DropdownButtonFormField<String>(
                          key: const Key('difference-grid'),
                          initialValue: grid,
                          decoration: const InputDecoration(labelText: '差值网格'),
                          items: const [
                            DropdownMenuItem(
                                value: 'measured', child: Text('实测采样网格')),
                            DropdownMenuItem(
                                value: 'uniform', child: Text('均匀网格')),
                          ],
                          onChanged: (value) {
                            if (value != null) setState(() => grid = value);
                          }),
                      if (grid == 'uniform')
                        TextFormField(
                            key: const Key('difference-grid-step'),
                            controller: _gridStep,
                            onChanged: (_) => setState(() {}),
                            autovalidateMode: AutovalidateMode.onUserInteraction,
                            decoration: InputDecoration(
                                labelText: '网格间距 (°)',
                                errorMaxLines: 2,
                                helperText: _gridCount == null
                                    ? '0.005–5°，最多 20,000 点'
                                    : '候选网格 $_gridCount 点 · 对齐后至少保留 30 点'),
                            validator: _stepIssue),
                      const SizedBox(height: 8),
                      DropdownButtonFormField<String>(
                          key: const Key('difference-background'),
                          initialValue: background,
                          decoration: const InputDecoration(labelText: '背景策略'),
                          items: const [
                            DropdownMenuItem(
                                value: 'none', child: Text('不扣背景')),
                            DropdownMenuItem(
                                value: 'linear_endpoints',
                                child: Text('两端点分别线性扣背景')),
                          ],
                          onChanged: (value) {
                            if (value != null) {
                              setState(() => background = value);
                            }
                          }),
                      const SizedBox(height: 8),
                      DropdownButtonFormField<String>(
                          key: const Key('difference-scale-mode'),
                          initialValue: scaleMode,
                          decoration: const InputDecoration(labelText: '强度比例'),
                          items: const [
                            DropdownMenuItem(
                                value: 'least_squares', child: Text('最小二乘比例')),
                            DropdownMenuItem(
                                value: 'none', child: Text('不缩放（1:1）')),
                            DropdownMenuItem(
                                value: 'manual', child: Text('手动比例')),
                          ],
                          onChanged: (value) {
                            if (value != null) {
                              setState(() => scaleMode = value);
                            }
                          }),
                      if (scaleMode == 'manual')
                        TextFormField(
                            key: const Key('difference-scale'),
                            controller: _scale,
                            decoration:
                                const InputDecoration(labelText: '模拟强度乘数'),
                            validator: (value) =>
                                _number(value, .000001, 1000000)),
                      const SizedBox(height: 12),
                      const Text('顺序：统一到所选网格 → 按所选策略扣背景 → 应用强度比例 → 实测减模拟。'),
                      const SizedBox(height: 6),
                      const Text('差值仅供目视比较，不是精修结果，不能用于物相定量分析。'),
                    ])))),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context), child: const Text('取消')),
          FilledButton(
              key: const Key('difference-generate'),
              onPressed: () {
                if (!_form.currentState!.validate()) return;
                Navigator.pop(context, <String, dynamic>{
                  'grid': grid,
                  if (grid == 'uniform')
                    'grid_step': double.parse(_gridStep.text),
                  'background': background,
                  'scale_mode': scaleMode,
                  if (scaleMode == 'manual')
                    'intensity_scale': double.parse(_scale.text),
                });
              },
              child: const Text('生成差值图'))
        ]);
  }
}
