import 'package:flutter/material.dart';

import '../api.dart';
import 'sample_browser.dart';

const vendorComparisonOp = 'vendor_comparison';
const _endpoint = '/api/desktop/instruments/compare';
const _required = {'sample', 'value', 'unit', 'analyte'};
const _columns = {
  'sample': ('样品标识', 'Sample ID'),
  'value': ('厂商浓度值', 'Vendor concentration'),
  'unit': ('浓度单位', 'Concentration unit'),
  'analyte': ('待测物', 'Analyte'),
  'sha256': ('原谱 SHA-256', 'Spectrum SHA-256'),
  'status': ('厂商状态', 'Vendor status'),
};

String _vendorName(String key, bool english) => switch (key) {
  'jasco' => 'JASCO',
  'bruker' => 'Bruker',
  _ => english ? 'Other' : '其他',
};

class VendorComparisonDialog extends StatefulWidget {
  const VendorComparisonDialog({super.key, required this.api, required this.source,
      required this.english});
  final Api api;
  final Map source;
  final bool english;

  @override
  State<VendorComparisonDialog> createState() => _VendorComparisonDialogState();
}

class _VendorComparisonDialogState extends State<VendorComparisonDialog> {
  String tr(String zh, String en) => widget.english ? en : zh;
  final _software = TextEditingController();
  final _title = TextEditingController();
  final _absolute = TextEditingController(text: '0');
  final _relative = TextEditingController(text: '0');
  final _mapping = <String, String>{};
  Map<String, dynamic>? _inspection, _review, _reviewed;
  String _path = '', _vendor = '', _method = '';
  String? _error;
  bool _busy = false, _confirmed = false;

  @override
  void dispose() {
    for (final field in [_software, _title, _absolute, _relative]) {
      field.dispose();
    }
    super.dispose();
  }

  Future<Map<String, dynamic>> _call(String action, Map<String, dynamic> payload) async {
    return await widget.api.postJson(_endpoint, {
      'action': action, 'project': widget.source['project'],
      'result': widget.source['id'], ...payload,
    }) as Map<String, dynamic>;
  }

  Future<void> _work(Future<void> Function() task) async {
    if (_busy) return;
    FocusScope.of(context).unfocus();
    setState(() { _busy = true; _error = null; });
    try {
      await task();
    } catch (e) {
      if (mounted) setState(() => _error = e is FormatException ? e.message : e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _pick() async {
    final reply = await widget.api.getJson('/api/pick?kind=vendor_results');
    final paths = reply['paths'] as List;
    if (!mounted || paths.isEmpty) return;
    final path = paths.single as String;
    setState(() {
      _path = path;
      _inspection = null;
      _mapping.clear();
      _method = '';
      _vendor = '';
      _software.clear();
      _title.clear();
      _absolute.text = '0';
      _relative.text = '0';
    });
    final data = await _call('inspect', {'path': path});
    if (!mounted) return;
    final columns = data['columns'] as List;
    final suggested = data['mapping'] as Map;
    setState(() {
      _inspection = data;
      for (final key in _columns.keys) {
        if (columns.contains(suggested[key])) _mapping[key] = suggested[key];
      }
    });
  }

  double _tolerance(TextEditingController field) {
    final value = double.tryParse(field.text.trim());
    if (value == null || !value.isFinite || value < 0) {
      throw FormatException(tr('容差需要非负有限数值。', 'Enter finite, nonnegative tolerances.'));
    }
    return value;
  }

  Future<void> _preview() async {
    final mapping = Map<String, String>.from(_mapping)..removeWhere((_, v) => v.isEmpty);
    if (!_required.every(mapping.containsKey) || mapping.values.toSet().length != mapping.length) {
      throw FormatException(tr('请选齐 4 个必填列，每个字段使用不同的列。',
          'Map all four required fields. Assign each column only once.'));
    }
    if (_vendor.isEmpty || _software.text.trim().isEmpty || _title.text.trim().isEmpty) {
      throw FormatException(tr('请选择厂商，填写软件名称及版本和外部方法名。',
          'Choose a vendor and enter the software version and external method name.'));
    }
    final request = <String, dynamic>{
      'path': _path, 'sha256': _inspection!['sha256'], 'mapping': mapping,
      'vendor': _vendor, 'software': _software.text.trim(), 'title': _title.text.trim(),
      if (_method.isNotEmpty) 'method': _method,
      'absolute': _tolerance(_absolute), 'relative_pct': _tolerance(_relative),
    };
    final preview = await _call('preview', request);
    if (!mounted) return;
    if (preview['review_sha256'] is! String || (preview['review_sha256'] as String).isEmpty) {
      throw FormatException(tr('对照摘要缺失，请重新预览。', 'Missing comparison digest. Preview again.'));
    }
    setState(() {
      _reviewed = request;
      _review = preview;
      _confirmed = false;
    });
  }

  Future<void> _save() async {
    if (!_confirmed || _reviewed == null || _review == null) return;
    final result = await _call('save', {
      ..._reviewed!, 'review_sha256': _review!['review_sha256'],
    });
    if (mounted) Navigator.pop(context, result);
  }

  Widget _choice(String title, String value, Map<String, String> items,
      ValueChanged<String> change, {double width = 248, bool locked = false}) {
    return SizedBox(width: width, child: InputDecorator(
      decoration: InputDecoration(labelText: title, suffixIcon: locked ? const Icon(Icons.lock_outline) : null),
      child: DropdownButtonHideUnderline(child: DropdownButton<String>(
        isExpanded: true, isDense: true, value: value,
        items: [for (final entry in items.entries)
          DropdownMenuItem(value: entry.key, child: Tooltip(message: entry.value,
            child: Text(entry.value, overflow: TextOverflow.ellipsis)))],
        onChanged: _busy || locked ? null : (v) { if (v != null) setState(() => change(v)); },
      ))));
  }

  Widget _field(TextEditingController field, String label) => SizedBox(width: 248,
      child: TextField(controller: field, enabled: !_busy, decoration: InputDecoration(labelText: label)));

  Widget _input(Map data) {
    final columns = (data['columns'] as List).cast<String>();
    final methods = (data['methods'] as List).where((m) => m['vendor'] == _vendor);
    final preview = (data['preview'] as List).cast<List>();
    final unit = data['unit'];
    final protected = {'sha256', 'status'}.where((k) => columns.contains(data['mapping'][k])).toSet();
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      SelectableText('${data["count"]} ${tr("条厂商记录", "vendor rows")} · SHA-256 ${data["sha256"]}'),
      ExpansionTile(
        title: Text(tr('核对厂商表头与样例', 'Review headers and example rows')),
        children: [RecordTable(rows: [
          for (final cells in preview)
            {for (final c in columns.indexed) c.$2: c.$1 < cells.length ? cells[c.$1] : null}
        ])]),
      ExpansionTile(
        title: Text(tr('查看本地定量样品标识', 'View local sample identifiers')),
        children: [RecordTable(rows: [
          for (final sample in data['samples']) {
            tr('原件名', 'Filename'): sample['name'], 'ID': sample['id'],
            tr('用途', 'Role'): sample['role'], 'SHA-256': sample['sha256'],
          }
        ])]),
      const SizedBox(height: 8),
      Text(tr('样品标识可用原件名、原件 ID 或原谱 SHA-256。请分别为样品标识、厂商浓度值、浓度单位和待测物选择对应列。未匹配记录保留在报告中。',
          'Match by filename, file ID or spectrum SHA-256. Map Sample ID, Vendor concentration, Concentration unit and Analyte to separate columns. Unmatched rows stay in the report.')),
      if (protected.isNotEmpty)
        Text(tr('自动识别的原谱摘要和厂商状态列会锁定，以保留原始质控信息。',
            'Detected digest and status columns are locked to preserve the reported quality controls.')),
      const SizedBox(height: 12),
      Wrap(spacing: 12, runSpacing: 14, children: [
        for (final entry in _columns.entries)
          _choice(tr(entry.value.$1, entry.value.$2), _mapping[entry.key] ?? '', {
            '': _required.contains(entry.key) ? tr('必选', 'Required') : tr('不使用（可选）', 'Optional'),
            for (final column in columns) column: column,
          }, (v) => _mapping[entry.key] = v, locked: protected.contains(entry.key)),
      ]),
      const Divider(height: 24),
      Wrap(spacing: 12, runSpacing: 14, children: [
        _choice(tr('厂商', 'Vendor'), _vendor, {
          '': tr('请选择', 'Choose'),
          for (final key in ['jasco', 'bruker', 'other']) key: _vendorName(key, widget.english),
        }, (v) {
          if (v != _vendor) {
            _vendor = v;
            _method = '';
          }
        }),
        _field(_software, tr('软件名称及版本', 'Software and version')),
        _field(_title, tr('外部方法名', 'External method name')),
        _choice(tr('关联仪器方法记录', 'Link instrument method'), _method, {
          '': tr('不关联（可选）', 'None (optional)'),
          for (final method in methods)
            method['id'] as String: '${method["title"]} · ${method["name"]} · v${method["version"]}',
        }, (v) => _method = v),
        _field(_absolute, tr('绝对容差 ($unit)', 'Absolute tolerance ($unit)')),
        _field(_relative, tr('相对容差 (%)', 'Relative tolerance (%)')),
      ]),
      const SizedBox(height: 12),
      Text(tr('容差限取绝对容差与「厂商值的绝对值 × 相对容差百分比」中的较大值。差值的绝对值不超过容差限即在范围内。两项容差均为 0 时，本地值与厂商值须完全相等。',
          'A match must fall within the larger of the absolute tolerance and the percentage of the absolute vendor value. If both tolerances are zero, the values must match exactly.')),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final params = widget.source['params'];
    final review = _review;
    return PopScope(canPop: !_busy, child: Dialog(insetPadding: const EdgeInsets.all(14),
      child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 890, maxHeight: 732),
        child: Padding(padding: const EdgeInsets.all(18), child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Row(children: [
              Icon(Icons.compare_arrows, color: theme.colorScheme.primary),
              const SizedBox(width: 12),
              Expanded(child: Text(tr('厂商结果对照', 'Compare vendor results'), style: theme.textTheme.titleLarge)),
              IconButton(onPressed: _busy ? null : () => Navigator.pop(context),
                icon: const Icon(Icons.close), tooltip: tr('关闭', 'Close')),
            ]),
            Text('${params["analyte"]} · ${params["unit"]} · ${widget.source["operation"] == "pls" ? "PLS1" : tr("线性外标", "External standard")} v${params["provenance"]["version"]}'),
            if (_busy) const LinearProgressIndicator() else const Divider(),
            Expanded(child: ListView(key: ValueKey((review != null, _path)), children: [
              if (review == null) ...[
                Text(tr('选择已有的厂商导出结果，核对同一待测物和单位。不会执行厂商方法或修改原始定量。',
                    'Compare exported values for the same analyte and unit. The vendor method is not run and the local quantitation stays unchanged.')),
                const SizedBox(height: 10),
                Align(alignment: Alignment.centerLeft, child: FilledButton.tonalIcon(
                  onPressed: _busy ? null : () => _work(_pick), icon: const Icon(Icons.folder_open),
                  label: Text(tr('选择厂商结果表', 'Choose vendor result file')))),
                const Text('CSV · TSV · TXT · XLSX · JSON · XML'),
                if (_path.isNotEmpty) SelectableText(_path),
                if (_inspection case final Map data) _input(data),
              ] else ...[
                SelectableText(review['summary'].toString(), style: theme.textTheme.titleMedium),
                for (final note in review['warnings'] ?? const [])
                  SelectableText(note.toString(), style: TextStyle(color: theme.colorScheme.error)),
                _ComparisonTable(data: review, english: widget.english),
              ]
            ])),
            if (_error != null) ConstrainedBox(constraints: const BoxConstraints(maxHeight: 76),
              child: SingleChildScrollView(child: SelectableText(_error!, style: TextStyle(color: theme.colorScheme.error)))),
            if (review != null) CheckboxListTile(dense: true, contentPadding: EdgeInsets.zero,
              value: _confirmed, controlAffinity: ListTileControlAffinity.leading,
              title: Text(tr('已核对样品、单位、未匹配项和容差。同意将厂商结果原件随记录保存到本地项目。',
                  'I reviewed identities, units, unmatched rows and tolerances. Store a copy of the vendor file in this local project.')),
              onChanged: _busy ? null : (v) => setState(() => _confirmed = v == true)),
            Wrap(alignment: WrapAlignment.end, spacing: 12, runSpacing: 6, children: [
              TextButton(onPressed: _busy ? null : () {
                if (review == null) { Navigator.pop(context); return; }
                setState(() { _review = null; _reviewed = null; _confirmed = false; _error = null; });
              }, child: Text(review == null ? tr('取消', 'Cancel') : tr('修改对照条件', 'Edit comparison'))),
              FilledButton.icon(
                onPressed: _busy || _inspection == null || (review != null && !_confirmed)
                    ? null : () => _work(review == null ? _preview : _save),
                icon: Icon(review == null ? Icons.preview_outlined : Icons.save_outlined),
                label: Text(review == null ? tr('预览对照', 'Preview') : tr('保存对照', 'Save comparison'))),
            ]),
          ])),
      )));
  }
}

class _ComparisonTable extends StatelessWidget {
  const _ComparisonTable({required this.data, required this.english});
  final Map data;
  final bool english;

  @override
  Widget build(BuildContext context) {
    String tr(String zh, String en) => english ? en : zh;
    final info = data[vendorComparisonOp] as Map;
    final metrics = data['metrics'] as Map;
    final unit = info['unit'];
    final columns = {
      'sample': tr('厂商样品标识', 'Vendor sample'),
      'name': tr('本地原件名', 'Local file'),
      'role': tr('用途', 'Role'),
      'status': tr('对照状态', 'Comparison'),
      'analyte': tr('厂商待测物', 'Vendor analyte'),
      'raw_value': tr('厂商原文', 'Reported text'),
      'external': tr('厂商值', 'Vendor value'),
      'unit': tr('厂商单位', 'Vendor unit'),
      'local': tr('本地值 ($unit)', 'Local ($unit)'),
      'delta': tr('差值 ($unit)', 'Difference ($unit)'),
      'relative_pct': tr('相对差 (%)', 'Relative difference (%)'),
      'limit': tr('容差限 ($unit)', 'Limit ($unit)'),
      'source_status': tr('厂商状态', 'Vendor status'),
      'local_status': tr('本地状态', 'Local status'),
    };
    String metric(String key, [Map? group]) {
      final value = (group ?? metrics)[key];
      return value is double ? value.toStringAsPrecision(7) : value?.toString() ?? '—';
    }
    final roles = {
      'standard': tr('标准样', 'Standard'), 'unknown': tr('未知样', 'Unknown'),
      'test': tr('独立测试', 'Independent test'), 'blank': tr('空白', 'Blank'), 'qc': tr('质控', 'QC')
    };
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      const SizedBox(height: 10),
      Card.outlined(child: Padding(padding: const EdgeInsets.all(12), child: Column(
        crossAxisAlignment: CrossAxisAlignment.start, children: [
          SelectableText('${info["analyte"]} · $unit · ${_vendorName(info["vendor"], english)} · '
              '${info["software"]} · ${info["title"]}', style: Theme.of(context).textTheme.titleSmall),
          SelectableText('${info["filename"]} · SHA-256 ${info["sha256"]}'),
          if (info['method_record'] case final Map ref)
            SelectableText('${tr("关联方法", "Linked method")} ${ref["title"]} · v${ref["version"]} · SHA-256 ${ref["sha256"]}'),
          SelectableText('${tr("本地模型", "Local model")} SHA-256 ${info["model_sha256"]}'),
          Text(tr('实验性逐样对照，仅供复核，不能据此判定方法等效。',
              'Experimental sample comparison. Agreement alone cannot establish method equivalence.')),
          Text(tr('差值为本地值减厂商值。允许差取 ${info["absolute"]} $unit 与厂商值绝对值的 ${info["relative_pct"]}% 中的较大值。',
              'Difference = local − vendor. The limit is the larger of ${info["absolute"]} $unit and ${info["relative_pct"]}% of the absolute vendor value.')),
          const Divider(),
          SelectableText('${tr("已配对", "Paired")} ${metric("paired")} / ${metric("total")}   ·   '
              '${tr("容差内", "Within limits")} ${metric("within")}'),
          SelectableText('${tr("偏差", "Bias")} ${metric("bias")}   ·   RMSE ${metric("rmse")}   ·   '
              'MAE ${metric("mae")}   ·   ${tr("最大绝对差", "Max absolute difference")} ${metric("max_abs")} ($unit)'),
          for (final role in ['unknown', 'test', 'qc'])
            if (data['by_role']?[role] case final Map group)
              if (group['total'] > 0)
                SelectableText('${roles[role]} · ${metric("paired", group)}/${metric("total", group)}  '
                    '${tr("偏差", "Bias")} ${metric("bias", group)} · RMSE ${metric("rmse", group)} $unit'),
        ]))),
      RecordTable(rows: [
        for (final row in data['rows'] ?? const [])
          {for (final field in columns.entries) field.value:
            field.key == 'role' ? roles[row[field.key]] ?? row[field.key] : row[field.key]}
      ]),
    ]);
  }
}

class VendorComparisonResult extends StatefulWidget {
  const VendorComparisonResult({super.key, required this.api, required this.record,
      required this.english, required this.source});
  final Api api;
  final Map record;
  final bool english;
  final ValueChanged<String> source;

  @override
  State<VendorComparisonResult> createState() => _VendorComparisonResultState();
}

class _VendorComparisonResultState extends State<VendorComparisonResult> {
  bool _busy = false;
  String? _file, _error;
  String tr(String zh, String en) => widget.english ? en : zh;

  Future<void> _export() async {
    if (_busy) return;
    setState(() { _busy = true; _file = null; _error = null; });
    try {
      final result = await widget.api.postJson(_endpoint, {
        'project': widget.record['project'], 'result': widget.record['id'], 'action': 'original',
      });
      if (mounted) setState(() => _file = result['path']);
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final data = widget.record['data'] as Map;
    final sourceId = data[vendorComparisonOp]['source_result'];
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      _ComparisonTable(data: data, english: widget.english),
      Wrap(spacing: 10, runSpacing: 6, children: [
        if (sourceId != null && widget.record['params']?['provenance']?['parent'] != sourceId)
          TextButton.icon(onPressed: _busy ? null : () => widget.source(sourceId),
            icon: const Icon(Icons.history), label: Text(tr('查看原定量结果', 'Source quantitation'))),
        OutlinedButton.icon(onPressed: _busy ? null : _export, icon: const Icon(Icons.save_alt),
          label: Text(tr('导出厂商原件副本', 'Export vendor file copy'))),
      ]),
      Text(tr('厂商原件可能包含私人信息，请在分享前核对。', 'Vendor files may contain private details. Review before sharing.')),
      if (_busy) const LinearProgressIndicator(),
      if (_file != null) SelectableText('${tr("已保存到", "Saved to")}  $_file'),
      if (_error != null) SelectableText(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
    ]);
  }
}
