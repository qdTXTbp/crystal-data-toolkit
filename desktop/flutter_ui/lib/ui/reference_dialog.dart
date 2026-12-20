import 'package:flutter/material.dart';
import '../api.dart';

class ReferenceDialog extends StatefulWidget {
  const ReferenceDialog(
      {super.key,
      required this.api,
      required this.project,
      required this.result});
  final Api api;
  final String project, result;
  @override
  State<ReferenceDialog> createState() => _ReferenceDialogState();
}

class _ReferenceDialogState extends State<ReferenceDialog> {
  final query = TextEditingController();
  final tolerance = TextEditingController(text: '3');
  Map? response;
  String error = '';
  String? queryIssue, toleranceIssue;
  bool busy = false;

  @override
  void dispose() {
    query.dispose();
    tolerance.dispose();
    super.dispose();
  }

  void clear() => setState(() {
        response = null;
        error = '';
        queryIssue = toleranceIssue = null;
      });

  Future<void> search() async {
    if (busy) return;
    final value = double.tryParse(tolerance.text.trim());
    setState(() {
      response = null;
      error = '';
      queryIssue = query.text.trim().isEmpty ? '请输入矿物名或 RRUFF 编号。' : null;
      toleranceIssue = value == null || !value.isFinite || value < .01 || value > 50
          ? '容差范围为 0.01–50 cm⁻¹。' : null;
      busy = queryIssue == null && toleranceIssue == null;
    });
    if (!busy) return;
    try {
      final data = await widget.api.postJson('/api/desktop/project/reference', {
        'project': widget.project,
        'result': widget.result,
        'query': query.text.trim(),
        'tolerance': value
      });
      if (mounted) setState(() => response = data as Map);
    } catch (e) {
      final message = e.toString();
      if (!mounted) return;
      setState(() {
        if (message.contains('缺少本地 RRUFF 拉曼数据包') ||
            message.contains('尚未下载数据包')) {
          error = '本机缺少 RRUFF 拉曼数据包，无法使用本地峰位索引。请在数据包管理中导入已有的拉曼 ZIP 后重试。';
        } else if (message.contains('RRUFF') && message.contains('索引') &&
            (message.contains('缺少') || message.contains('不存在'))) {
          error = '缺少本地 RRUFF 索引，请核对数据包并离线补建。';
        } else {
          error = message;
        }
      });
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  String numText(num v) => v.toStringAsFixed(3);

  Widget candidate(Map row) {
    final pairs = row['pairs'] as List;
    final other = row['unmatched'] as List;
    final wave = row['wavelength'] as String;
    return ExpansionTile(
        title: Text(
            '${row["name"]} · ${row["id"]}   命中 ${pairs.length}/${pairs.length + other.length} 个实测峰'),
        subtitle: Text(
            '激光波长${row["condition"]} · 参考 ${wave.isEmpty ? "未记录" : wave} · 区间内参考峰 ${row["reference_count"]} 个'),
        expandedCrossAxisAlignment: CrossAxisAlignment.start,
        childrenPadding: const EdgeInsets.all(12),
        children: [
          SelectableText('${row["package"]} / ${row["entry"]}  ${row["type"]}'),
          if (pairs.isNotEmpty)
            SelectableText([
              '实测 → 参考  (实测 − 参考) / cm⁻¹',
              for (final p in pairs)
                '${numText(p[0])} → ${numText(p[1])}  (${numText(p[0] - p[1])})'
            ].join('\n')),
          SelectableText(
              '未解释峰 / cm⁻¹  ${other.isEmpty ? "无" : other.cast<num>().map(numText).join("、")}'),
        ]);
  }

  @override
  Widget build(BuildContext context) {
    final data = response;
    final conditions = data?['conditions'];
    final candidates = (data?['candidates'] as List? ?? const []).whereType<Map>();
    final noHits = candidates.isNotEmpty &&
        candidates.every((row) => row['pairs'] is List && (row['pairs'] as List).isEmpty);
    return AlertDialog(
        title: const Text('RRUFF 拉曼峰位证据'),
        content: SizedBox(
            width: 680,
            height: 510,
            child: ListView(children: [
              Wrap(
                  spacing: 16,
                  runSpacing: 8,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    SizedBox(
                        width: 245,
                        child: TextField(
                            controller: query,
                            enabled: !busy,
                            onChanged: (_) => clear(),
                            onSubmitted: (_) => search(),
                            decoration: InputDecoration(
                                errorText: queryIssue, errorMaxLines: 2,
                                labelText: '矿物名或 RRUFF 编号',
                                hintText: 'Quartz'))),
                    SizedBox(
                        width: 145,
                        child: TextField(
                            controller: tolerance,
                            enabled: !busy,
                            onChanged: (_) => clear(),
                            onSubmitted: (_) => search(),
                            decoration: InputDecoration(
                                errorText: toleranceIssue, errorMaxLines: 3,
                                labelText: '容差 ± cm⁻¹'))),
                    FilledButton(
                        onPressed: busy ? null : search,
                        child: const Text('检索本地库')),
                  ]),
              const SizedBox(height: 12),
              const Text(
                  '按一对一命中数降序、总绝对偏差升序显示前 20 条。参考索引仅收录主要峰，未命中不能排除矿物。请结合波长、偏振与晶向复核，勿据此直接定名。'),
              if (busy) ...[
                const LinearProgressIndicator(),
                const Text('正在检索，首次建立本地索引可能较慢。')
              ],
              if (error.isNotEmpty)
                Text(error,
                    style:
                        TextStyle(color: Theme.of(context).colorScheme.error)),
              if (data != null) ...[
                const Divider(),
                Text(
                    '实测激光 ${conditions["laser_nm"] ?? "未知"} nm · 偏振 ${conditions["polarization"] ?? "未知"} · 方向 ${conditions["direction"] ?? "未知"}'),
                Text(
                    '区间 ${data["window"].join("–")} cm⁻¹ · 容差 ±${data["tolerance"]} cm⁻¹ · 候选 ${data["total"]} 条'),
                for (final warning in data['warnings'])
                  Text(warning.toString(),
                      style: TextStyle(
                          color: Theme.of(context).colorScheme.error)),
                if (data['total'] == 0)
                  const Text('没有可比候选。请核对名称、编号和实测区间。仅凭这次查询无法确认索引是否完整。')
                else if (noHits)
                  const Text('峰位零命中。已有可比参考峰，但当前容差内没有配对。请核对波数校准和测量条件。'),
                for (final row in candidates) candidate(row),
              ]
            ])),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context), child: const Text('关闭'))
        ]);
  }
}
