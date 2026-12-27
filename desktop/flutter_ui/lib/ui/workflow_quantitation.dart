import 'package:flutter/material.dart';

import 'sample_browser.dart';

/// A group-level calculation. Only the archived model and the new batch roles
/// are submitted. No single-run parameters or chart samples are carried over.
class WorkflowQuantitationDialog extends StatefulWidget {
  const WorkflowQuantitationDialog({
    super.key,
    required this.catalog,
    required this.items,
    required this.submit,
  });

  final Map catalog;
  final List<Map> items;
  final Future<Map> Function(String, Map<String, dynamic>) submit;

  @override
  State<WorkflowQuantitationDialog> createState() => _QuantitationState();
}

class _Member {
  bool qc = false;
  String level = '', material = '';
}

class _QuantitationState extends State<WorkflowQuantitationDialog> {
  late final models = (widget.catalog['models'] as List).cast<Map>();
  late final history = List<Map>.of((widget.catalog['saved'] as List).cast<Map>());
  late final members = List.generate(widget.items.length, (_) => _Member());
  Map? model, result;
  Map<String, dynamic>? reviewedRequest;
  String? error;
  bool busy = false, confirmed = false, reviewed = false;
  int edits = 0;

  bool get pls => model?['operation'] == 'pls';
  bool get previewing => reviewedRequest != null;
  int get controls => members.where((v) => v.qc).length;

  static const signals = {
    'absorbance': '吸光度',
    'fraction': '透过率（0–1）',
    'percent': '透过率（%）',
    'intensity': '强度',
    'counts': '计数',
  };

  String method(Map entry) => entry['operation'] == 'pls' ? 'PLS1' : '线性外标';
  String title(Map entry) =>
      '${method(entry)} · ${entry["analyte"]} (${entry["unit"]}) · v${entry["version"]} · ${entry["id"].toString().characters.take(8)}';

  void change(VoidCallback edit) {
    if (busy) return;
    setState(() {
      edit();
      edits++;
      confirmed = reviewed = false;
      reviewedRequest = null;
      result = null;
      error = null;
    });
  }

  void showResult(Map? entry) {
    if (busy) return;
    setState(() {
      result = entry;
      error = null;
      reviewed = confirmed = false;
      reviewedRequest = null;
    });
  }

  Map<String, dynamic> request() {
    final source = model;
    if (source == null) throw const FormatException('请选择已保存的定量结果。');
    if (controls == 0 || controls == members.length) {
      throw const FormatException('本批至少需要一份独立质控样和一份未知样。');
    }
    if (members.length + (source['retained'] as int) > 100) {
      throw const FormatException('原方法保留的样品与本批合计超过 100 份。请分批建立任务。');
    }
    final samples = <Map<String, dynamic>>[];
    for (var i = 0; i < members.length; i++) {
      final member = members[i];
      final level = double.tryParse(member.level.trim());
      if (member.qc && (level == null || !level.isFinite || level <= 0)) {
        throw FormatException('第 ${i + 1} 份质控样需填写大于零的参考浓度。');
      }
      if (pls && member.material.trim().isEmpty) {
        throw FormatException('请填写第 ${i + 1} 份样品的材料组名。');
      }
      samples.add({
        'asset': widget.items[i]['asset'],
        'role': member.qc ? 'qc' : 'unknown',
        if (member.qc) 'concentration': level,
        if (pls) 'group': member.material.trim(),
      });
    }
    if (!confirmed) throw const FormatException('请先核对样品用途、通道和测量条件。');
    return {'source_result': source['id'], 'samples': samples, 'confirmed': true};
  }

  Future<void> submit({bool save = false}) async {
    if (busy || save && (!previewing || !reviewed)) return;
    FocusScope.of(context).unfocus();
    final revision = edits;
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final payload = save ? reviewedRequest! : request();
      final reply = await widget.submit(save ? 'quant_save' : 'quant_preview', payload);
      if (!mounted || edits != revision) return;
      if (reply['model_sha256'] != model!['model_sha256'] ||
          reply['operation'] != model!['operation'] ||
          (reply['source_result'] != null && reply['source_result'] != payload['source_result']) ||
          (reply['rows'] as List).length != members.length) {
        throw const FormatException('模型摘要或返回的样品数量不符，请关闭后重新载入。');
      }
      if (save) {
        if (reply['id'] is! String || reply['version'] == null) {
          throw const FormatException('保存回执不完整，请重新打开定量历史核对。');
        }
        history.insert(0, reply);
        reviewedRequest = null;
      } else {
        final token = reply['review_sha256'];
        if (token is! String || token.isEmpty) {
          throw const FormatException('未收到复核摘要，请重新预览。');
        }
        reviewedRequest = {...payload, 'review_sha256': token};
      }
      result = reply;
      reviewed = false;
    } catch (e) {
      if (!mounted) return;
      if (save) {
        reviewedRequest = null;
        result = null;
        reviewed = confirmed = false;
      }
      error = save ? '$e　如保存状态不明，请重开定量历史核对后再试。' : e.toString();
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Widget memberRow(int i) {
    final item = widget.items[i];
    final member = members[i];
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('${i + 1}　${item["sample"]} · ${item["name"]}',
              style: Theme.of(context).textTheme.titleSmall),
          Text([
            if (item['point'] != null) '测点 ${item["point"]}',
            if (item['channel'] != null) '通道 ${item["channel"]}',
            if (item['unit'] != null) item['unit'],
            if ((item['conditions'] ?? '').isNotEmpty) item['conditions'],
          ].join(' · ')),
          for (final note in item['warnings'] ?? const []) Text('质检记录 · $note'),
          const SizedBox(height: 8),
          Wrap(spacing: 16, runSpacing: 8, crossAxisAlignment: WrapCrossAlignment.center,
              children: [
            DropdownButton<bool>(
              value: member.qc,
              items: const [
                DropdownMenuItem(value: false, child: Text('未知样')),
                DropdownMenuItem(value: true, child: Text('独立质控样')),
              ],
              onChanged: busy ? null : (v) => change(() => member.qc = v!),
            ),
            if (member.qc)
              SizedBox(
                width: 206,
                child: TextFormField(
                  key: ValueKey('level-$i'),
                  initialValue: member.level,
                  enabled: !busy,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  decoration: InputDecoration(labelText: '参考浓度 (${model!["unit"]})'),
                  onChanged: (v) => change(() => member.level = v),
                ),
              ),
            if (pls)
              SizedBox(
                width: 230,
                child: TextFormField(
                  key: ValueKey('group-$i'),
                  initialValue: member.material,
                  enabled: !busy,
                  decoration: const InputDecoration(labelText: '材料组名'),
                  onChanged: (v) => change(() => member.material = v),
                ),
              ),
          ]),
        ]),
      ),
    );
  }

  Widget editor() {
    final selected = model;
    return ListView(key: const ValueKey('editor'), children: [
      const Text('使用本批归档原谱和已保存的模型参数。前面各步的处理曲线、峰表及拟合结果不参与定量，原模型不会重新拟合。'),
      if (history.isNotEmpty)
        ExpansionTile(
          tilePadding: EdgeInsets.zero,
          title: Text('本任务已存定量结果（${history.length}）'),
          children: [
            for (final entry in history)
              ListTile(
                title: Text(title(entry)),
                subtitle: Text(entry['summary']),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => showResult(entry),
              ),
          ],
        ),
      const SizedBox(height: 12),
      if (models.isEmpty)
        const Text('没有可沿用的同项目模型。请先在项目中保存对应测量技术和通道的线性外标或 PLS1 模型。')
      else
        DropdownButton<Map>(
          value: selected,
          hint: const Text('选择已保存的定量模型与版本'),
          isExpanded: true,
          items: [
            for (final entry in models)
              DropdownMenuItem(
                value: entry,
                child: Text(title(entry), overflow: TextOverflow.ellipsis),
              )
          ],
          onChanged: busy ? null : (entry) {
            if (entry == null || entry == selected) return;
            change(() {
              model = entry;
              for (final member in members) {
                member.level = '';
              }
            });
          },
        ),
      if (selected != null) ...[
        const SizedBox(height: 6),
        Text([
          '通道 ${selected["channel"] + 1}',
          signals[selected["signal"]] ?? '${selected["signal"]}',
          '${selected["lo"]}–${selected["hi"]} ${widget.items.first["axis"] ?? ""}',
          '标定范围 ${(selected["range"] as List).join("–")} ${selected["unit"]}',
          '回收率 100% ± ${selected["tolerance_pct"]}%',
          if (pls) 'RMSEP 上限 ${selected["max_rmsep"]} ${selected["unit"]}',
        ].join(' · ')),
        SelectableText('模型 SHA-256  ${selected["model_sha256"]}',
            style: Theme.of(context).textTheme.bodySmall),
        const SizedBox(height: 8),
        Text('锁定原${pls ? "标准样和独立测试集" : "标准样及空白"}共 ${selected["retained"]} 份。每批须使用独立采集的质控样。质控不通过时未知样浓度留空。'),
        if (pls) const Text('同一材料的重复测量须使用相同的组名和用途。若为质控样，参考浓度也须相同。'),
        const SizedBox(height: 10),
        Text('本批 ${members.length} 份 · 质控 $controls 份 · 未知样 ${members.length - controls} 份',
            style: Theme.of(context).textTheme.titleMedium),
        for (int i = 0; i < members.length; i++)
          KeyedSubtree(key: ValueKey((selected['id'], i)), child: memberRow(i)),
        CheckboxListTile(
          contentPadding: EdgeInsets.zero,
          value: confirmed,
          onChanged: busy ? null : (v) => setState(() => confirmed = v == true),
          title: const Text('已核对样品用途、质控独立性及材料分组，确认信号、通道、光程和测量条件可比。'),
        ),
      ],
    ]);
  }

  Widget review(Map entry) {
    final qc = switch (entry['qc_status']) {
      'pass' => '质控通过',
      'fail' => '质控未通过',
      _ => '质控未确认',
    };
    final unit = entry['unit'];
    return ListView(key: ValueKey(entry['id'] ?? 'preview'), children: [
      Text(previewing ? '待复核 · ${title(model!)}' : '已保存 · ${title(entry)}',
          style: Theme.of(context).textTheme.titleMedium),
      const SizedBox(height: 6),
      SelectableText('${entry["summary"]}'),
      SelectableText('来源结果 ${entry["source_result"] ?? model?["id"]}\n模型 SHA-256  ${entry["model_sha256"]}',
          style: Theme.of(context).textTheme.bodySmall),
      const SizedBox(height: 8),
      Text(qc, style: TextStyle(
          color: entry['qc_status'] == 'pass'
              ? Theme.of(context).colorScheme.primary
              : Theme.of(context).colorScheme.error,
          fontWeight: FontWeight.w600)),
      if (entry['operation'] == 'pls' && entry['test_status'] != null)
        Text(entry['test_status'] == 'pass' ? '独立测试通过' : '独立测试未通过或缺失，未知样浓度留空。'),
      for (final warning in entry['warnings'] ?? const []) Text('• $warning'),
      const Text('只列出本批样品。空值不代表零浓度，请查看对应状态。'),
      RecordTable(rows: [
        for (final row in entry['rows'])
          {
            '样品': row['name'],
            '用途': row['role'] == 'qc' ? '质控' : '未知样',
            if (entry['operation'] == 'pls') '材料组': row['group'],
            '状态': row['status'],
            '预测 ($unit)': row['predicted'],
            '参考 ($unit)': row['reference'],
            '回收率 (%)': row['recovery_pct'],
          },
      ]),
      if (previewing)
        CheckboxListTile(
          contentPadding: EdgeInsets.zero,
          value: reviewed,
          onChanged: busy ? null : (v) => setState(() => reviewed = v == true),
          title: const Text('已复核本批逐样结果、质控状态和全部警告，确认按当前预览归档。'),
        ),
      Text(previewing
          ? '保存后该版本会自动纳入后续整批报告。'
          : '该版本会自动纳入后续整批报告。请在「对照统计与出版」中重新预览并导出。'),
    ]);
  }

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: !busy,
    child: AlertDialog(
      title: const Text('整批定量与质控 · 实验性'),
      content: SizedBox(
        width: 820,
        height: 540,
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          if (busy) const LinearProgressIndicator(),
          if (error != null)
            Text(error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
          Expanded(child: AbsorbPointer(
              absorbing: busy, child: result == null ? editor() : review(result!))),
        ]),
      ),
      actions: [
        TextButton(onPressed: busy ? null : () => Navigator.pop(context), child: const Text('关闭')),
        if (result != null)
          OutlinedButton(onPressed: busy ? null : () => showResult(null),
              child: Text(previewing ? '返回修改' : '返回定量设置')),
        if (result == null && model != null)
          FilledButton.icon(onPressed: busy || !confirmed ? null : () => submit(),
              icon: const Icon(Icons.preview_outlined), label: const Text('预览整批结果')),
        if (previewing)
          FilledButton.icon(onPressed: busy || !reviewed ? null : () => submit(save: true),
              icon: const Icon(Icons.save_outlined), label: const Text('保存复核版本')),
      ],
    ),
  );
}
