import 'package:flutter/material.dart';

import '../api.dart';
import 'sample_browser.dart';

const _base = '/api/desktop/instruments/method';
const _vendorNames = {
  'jasco': 'JASCO',
  'bruker': 'Bruker',
};

class InstrumentMethodDialog extends StatefulWidget {
  const InstrumentMethodDialog({
    super.key,
    required this.api,
    required this.project,
    required this.asset,
    required this.english,
  });

  final Api api;
  final String project;
  final Map asset;
  final bool english;

  @override
  State<InstrumentMethodDialog> createState() => _InstrumentMethodDialogState();
}

class _InstrumentMethodDialogState extends State<InstrumentMethodDialog> {
  final _fields = <String, String>{};
  late String _vendor;
  String? _path, _error, _historyError;
  String _reference = '';
  List<Map> _versions = const [];
  bool _loading = true, _busy = false, _confirmed = false;
  Map? _preview;
  Map<String, dynamic>? _reviewed;

  String tr(String zh, String en) => widget.english ? en : zh;
  Map<String, dynamic> get _source =>
      {'project': widget.project, 'asset': widget.asset['id']};

  @override
  void initState() {
    super.initState();
    final metadata = widget.asset['metadata'] as Map? ?? const {};
    _vendor = metadata['opus'] != null
        ? 'bruker'
        : metadata['jws'] != null || const {'.jws', '.jrs'}.contains(widget.asset['suffix'])
            ? 'jasco'
            : 'other';
    if (metadata['instrument_source']?['profile'] case final Map profile) {
      if (const {'jasco', 'bruker', 'other'}.contains(profile['vendor'])) {
        _vendor = profile['vendor'] as String;
      }
      for (final key in ['model', 'software', 'firmware']) {
        _fields[key] = profile[key]?.toString() ?? '';
      }
    }
    _history();
  }

  Future<void> _history() async {
    try {
      final reply = await widget.api.postJson('${_base}s', _source);
      final seen = <String>{};
      final versions = (reply['items'] as List)
          .whereType<Map>()
          .where((v) => v['id'] is String && v['id'] != '' && seen.add(v['id']))
          .toList();
      if (!mounted) return;
      setState(() {
        _versions = versions;
        _loading = false;
        _historyError = null;
      });
    } catch (e) {
      if (mounted) {
        setState(() {
          _historyError = e.toString();
          _loading = false;
        });
      }
    }
  }

  Future<void> _pick() async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final reply = await widget.api.getJson('/api/pick?kind=instrument_method');
      if (!mounted) return;
      final paths = reply['paths'] as List;
      if (paths.isEmpty) return;
      if (paths.length != 1 || paths.single is! String || paths.single == '') {
        throw FormatException(tr('每次请选择一份方法或结果文件。',
            'Select one method or result file at a time.'));
      }
      setState(() => _path = paths.single as String);
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _back() {
    setState(() {
      _preview = null;
      _reviewed = null;
      _confirmed = false;
      _error = null;
    });
  }

  Future<void> _submit() async {
    if (_busy) return;
    final save = _preview != null;
    if (save && (!_confirmed || _reviewed == null)) return;
    final title = _fields['title']?.trim() ?? '';
    if (title.isEmpty) {
      setState(() => _error = tr('请填写方法名称。', 'Enter a method title.'));
      return;
    }
    final body = save
        ? <String, dynamic>{
            ..._reviewed!,
            'save': true,
            'review_sha256': _preview!['review_sha256'],
          }
        : <String, dynamic>{
            ..._source,
            'title': title,
            'vendor': _vendor,
            if (_path != null) 'path': _path,
            if (_reference.isNotEmpty) 'reference': _reference,
            for (final key in ['model', 'software', 'firmware'])
              key: _fields[key]?.trim() ?? '',
          };
    setState(() {
      _error = null;
      _busy = true;
    });
    try {
      final reply = await widget.api.postJson(_base, body) as Map;
      if (!mounted) return;
      if (save) {
        Navigator.of(context).pop(reply);
        return;
      }
      final digest = reply['review_sha256'];
      if (digest is! String ||
          !RegExp(r'^[a-fA-F0-9]{64}$').hasMatch(digest) ||
          reply['method'] is! Map ||
          reply['rows'] is! List ||
          !const {'embedded', 'exchange', 'opaque'}.contains(reply['method']['mode'])) {
        throw FormatException(tr('预览不完整，无法核对原件与参数。',
            'Incomplete preview. The source and parameters cannot be verified.'));
      }
      setState(() {
        _reviewed = body;
        _preview = reply;
        _confirmed = false;
      });
    } catch (e) {
      if (mounted) {
        setState(() {
          _error = e.toString();
          _confirmed = false;
          if (save) {
            // Re-read the source before the user can confirm a new save.
            _preview = null;
            _reviewed = null;
          }
        });
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Widget _text(String key, String label) => TextFormField(
        key: ValueKey('method-$key'),
        initialValue: _fields[key] ?? '',
        enabled: !_busy,
        decoration: InputDecoration(labelText: label, border: const OutlineInputBorder()),
        onChanged: (v) => _fields[key] = v,
      );

  String _version(Map item) => [
        'v${item['version']}',
        item['title'],
        _vendorNames[item['vendor']] ?? item['vendor'],
        item['name'],
        item['created'],
      ].where((v) => v != null && v != '').join(' · ');

  Widget _settings() {
    final theme = Theme.of(context);
    return ListView(key: const ValueKey('method-settings'), children: [
      Text(tr('来源', 'Source'), style: theme.textTheme.titleMedium),
      const SizedBox(height: 6),
      SelectableText(_path ?? tr('从已归档原谱读取可识别的测量设置。',
          'Read recognized settings from the archived spectrum.')),
      Wrap(spacing: 12, runSpacing: 4, children: [
        OutlinedButton.icon(
            onPressed: _busy ? null : _pick,
            icon: const Icon(Icons.attach_file),
            label: Text(tr('选择方法或结果文件', 'Choose method or result file'))),
        if (_path != null)
          TextButton(
              onPressed: _busy ? null : () => setState(() {
                _path = null;
                _error = null;
              }),
              child: Text(tr('改用原谱设置', 'Use spectrum settings'))),
      ]),
      Text(tr(
          '可读取 JWS/JRS、OPUS 或 JCAMP 原谱中的部分设置，也可选择 JSON、CSV、TSV、TXT、XML 或 XLSX 键值表。XPM、Q1、Q2、JWM、JWP 仅归档原件。',
          'Read selected JWS/JRS, OPUS or JCAMP settings, or attach a JSON, CSV, TSV, TXT, XML or XLSX key/value table. XPM, Q1, Q2, JWM and JWP are archived as files only.'),
          style: theme.textTheme.bodySmall),
      const SizedBox(height: 18),
      _text('title', tr('方法名称（必填）', 'Method title (required)')),
      const SizedBox(height: 14),
      LayoutBuilder(builder: (context, box) {
        final width = box.maxWidth < 490 ? box.maxWidth : (box.maxWidth - 12) / 2;
        return Wrap(spacing: 12, runSpacing: 14, children: [
          SizedBox(width: width, child: InputDecorator(
            decoration: InputDecoration(
              labelText: tr('仪器厂商', 'Instrument vendor'),
              border: const OutlineInputBorder(),
            ),
            child: DropdownButtonHideUnderline(child: DropdownButton<String>(
              isExpanded: true,
              isDense: true,
              value: _vendor,
              items: [
                for (final v in _vendorNames.entries)
                  DropdownMenuItem(value: v.key, child: Text(v.value)),
                DropdownMenuItem(value: 'other', child: Text(tr('其他或未知', 'Other or unknown'))),
              ],
              onChanged: _busy ? null : (value) => setState(() => _vendor = value!),
            )),
          )),
          SizedBox(width: width, child: _text('model', tr('仪器型号', 'Instrument model'))),
          SizedBox(width: width, child: _text('software', tr('软件与版本', 'Software and version'))),
          SizedBox(width: width, child: _text('firmware', tr('固件版本', 'Firmware version'))),
        ]);
      }),
      const SizedBox(height: 16),
      if (_loading)
        Text(tr('正在读取历史版本…', 'Loading saved versions…'))
      else if (_historyError != null) ...[
        SelectableText(_historyError!, style: TextStyle(color: theme.colorScheme.error)),
        Align(alignment: Alignment.centerLeft, child: TextButton(
          onPressed: _busy ? null : () {
            setState(() => _loading = true);
            _history();
          },
          child: Text(tr('重新读取历史版本', 'Reload saved versions')),
        )),
      ] else if (_versions.isEmpty)
        Text(tr('此原谱暂无历史方法，保存后可用于对照。', 'Save the first version to enable comparisons.'))
      else
        InputDecorator(
          decoration: InputDecoration(
            labelText: tr('对照版本（可选）', 'Compare with a saved version (optional)'),
            border: const OutlineInputBorder(),
          ),
          child: DropdownButtonHideUnderline(child: DropdownButton<String>(
            isExpanded: true,
            isDense: true,
            value: _reference,
            items: [
              DropdownMenuItem(value: '', child: Text(tr('不对照', 'No comparison'))),
              for (final v in _versions)
                DropdownMenuItem<String>(value: v['id'], child: Tooltip(
                  message: _version(v),
                  child: Text(_version(v), overflow: TextOverflow.ellipsis),
                )),
            ],
            onChanged: _busy ? null : (value) => setState(() => _reference = value!),
          )),
        ),
    ]);
  }

  Widget _review(Map preview) {
    final rows = preview['rows'] as List;
    final columns = {
      'section': tr('类别', 'Section'),
      'parameter': tr('参数', 'Parameter'),
      'value': tr('当前值', 'Value'),
      'unit': tr('单位', 'Unit'),
      if (_reference.isNotEmpty) 'previous': tr('历史值', 'Previous'),
      if (_reference.isNotEmpty) 'change': tr('变化', 'Change'),
    };
    return ListView(key: const ValueKey('method-preview'), children: [
      _MethodDetails(method: preview['method'], english: widget.english),
      if (_reference.isNotEmpty)
        SelectableText(tr('对照版本', 'Comparison') + ' · ' +
            _version(_versions.firstWhere((v) => v['id'] == _reference))),
      const SizedBox(height: 10),
      SelectableText(preview['summary']?.toString() ?? ''),
      for (final warning in preview['warnings'] ?? const [])
        SelectableText(warning.toString(),
            style: TextStyle(color: Theme.of(context).colorScheme.error)),
      if (rows.isNotEmpty)
        RecordTable(rows: [
          for (final row in rows)
            {for (final field in columns.entries) field.value: row[field.key]}
        ])
      else
        Text(tr('没有可展示的参数行。', 'No parameter rows available.')),
      const Divider(),
      CheckboxListTile(
        key: const ValueKey('method-confirm'),
        contentPadding: EdgeInsets.zero,
        controlAffinity: ListTileControlAffinity.leading,
        value: _confirmed,
        onChanged: _busy ? null : (v) => setState(() => _confirmed = v == true),
        title: Text(tr('已核对原件和记录，同意保存到本地项目。',
            'I reviewed the source and record and agree to save them locally.')),
        subtitle: Text(tr(
            '原件可能包含私人信息。项目包可包含所附文件和参数，分享前请检查。本次保存不会上传数据。',
            'The original may contain private metadata. Project packages can include attachments and parameters. Review before sharing. Saving does not upload data.')),
      ),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final preview = _preview;
    return PopScope(
      canPop: !_busy,
      child: Dialog(
        insetPadding: const EdgeInsets.all(14),
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 850, maxHeight: 740),
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Row(children: [
                Icon(Icons.description_outlined, color: theme.colorScheme.primary),
                const SizedBox(width: 10),
                Expanded(child: Text(
                  preview == null
                      ? tr('仪器方法与结果归档', 'Archive instrument method or result')
                      : tr('核对原件和参数', 'Review source and parameters'),
                  style: theme.textTheme.titleLarge,
                )),
              ]),
              Text(widget.asset['name'].toString(),
                  maxLines: 1, overflow: TextOverflow.ellipsis),
              const SizedBox(height: 10),
              LinearProgressIndicator(value: _busy ? null : preview == null ? .5 : 1),
              const SizedBox(height: 10),
              Text(tr(
                  '归档后，可按符合规范的参数表在本地重建线性外标。不会执行原方法。仪器控制在获得授权并完成实机核验前保持禁用。',
                  'Compatible parameter tables can be used to rebuild a local linear calibration after archiving. Original methods are never executed. Instrument control stays disabled until authorized and verified on hardware.'),
                  style: theme.textTheme.bodySmall),
              const SizedBox(height: 12),
              Expanded(child: preview == null ? _settings() : _review(preview)),
              if (_error != null)
                ConstrainedBox(
                  constraints: const BoxConstraints(maxHeight: 72),
                  child: SingleChildScrollView(
                    child: SelectableText(_error!,
                        style: TextStyle(color: theme.colorScheme.error)),
                  ),
                ),
              const SizedBox(height: 10),
              Wrap(alignment: WrapAlignment.end, spacing: 8, runSpacing: 6, children: [
                TextButton(
                    onPressed: _busy ? null : () => Navigator.of(context).pop(),
                    child: Text(tr('取消', 'Cancel'))),
                if (preview != null)
                  TextButton(
                      onPressed: _busy ? null : _back,
                      child: Text(tr('修改设置', 'Edit settings'))),
                FilledButton.icon(
                    key: const ValueKey('method-submit'),
                    onPressed: _busy || (preview != null && !_confirmed) ? null : _submit,
                    icon: Icon(preview == null ? Icons.preview_outlined : Icons.save_outlined),
                    label: Text(preview == null
                        ? tr('读取并预览', 'Read and preview')
                        : tr('保存版本', 'Save version'))),
              ]),
            ]),
          ),
        ),
      ),
    );
  }
}

class _MethodDetails extends StatelessWidget {
  const _MethodDetails({required this.method, required this.english});
  final Map method;
  final bool english;
  String tr(String zh, String en) => english ? en : zh;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final mode = switch (method['mode']) {
      'embedded' => tr('原谱内嵌设置', 'Embedded spectrum settings'),
      'exchange' => tr('可读参数表', 'Readable parameter table'),
      'opaque' => tr('仅保存原件，未解析内部参数', 'File only, internal parameters unavailable'),
      _ => tr('未知格式', 'Unknown format'),
    };
    final description = [
      _vendorNames[method['vendor']] ?? tr('其他或未知厂商', 'Other or unknown vendor'),
      method['model'], method['software'], method['firmware'],
    ].where((s) => s != null && s != '').join(' · ');
    return Container(
      padding: const EdgeInsets.all(12),
      margin: const EdgeInsets.only(bottom: 10),
      decoration: BoxDecoration(
        color: theme.colorScheme.primaryContainer,
        borderRadius: BorderRadius.circular(12),
      ),
      child: DefaultTextStyle.merge(
        style: TextStyle(color: theme.colorScheme.onPrimaryContainer),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          SelectableText('${method["title"]} · $mode',
              style: const TextStyle(fontWeight: FontWeight.w600)),
          SelectableText('${method["filename"]} · ${method["format"]}'),
          SelectableText(description),
          SelectableText('SHA-256  ${method["sha256"]}'),
        ]),
      ),
    );
  }
}

/// Only archived parameters can be used locally. Never execute an attachment.
class InstrumentMethodSummary extends StatefulWidget {
  const InstrumentMethodSummary({
    super.key,
    required this.api,
    required this.record,
    required this.english,
    this.reconstruct,
  });

  final Api api;
  final Map record;
  final bool english;
  final VoidCallback? reconstruct;

  @override
  State<InstrumentMethodSummary> createState() => _InstrumentMethodSummaryState();
}

class _InstrumentMethodSummaryState extends State<InstrumentMethodSummary> {
  bool _busy = false;
  String? _file, _error;
  String tr(String zh, String en) => widget.english ? en : zh;

  @override
  void didUpdateWidget(InstrumentMethodSummary oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.record['id'] != widget.record['id']) {
      _file = null;
      _error = null;
    }
  }

  Future<void> _export(String format) async {
    if (_busy) return;
    final id = widget.record['id'];
    setState(() {
      _busy = true;
      _file = null;
      _error = null;
    });
    try {
      final result = await widget.api.postJson('$_base/export', {
        'project': widget.record['project'],
        'result': id,
        'format': format,
      });
      if (mounted && id == widget.record['id']) {
        setState(() => _file = result['path'] as String);
      }
    } catch (e) {
      if (mounted && id == widget.record['id']) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final method = widget.record['data']['method'] as Map;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      _MethodDetails(method: method, english: widget.english),
      Text(tr(
          '保存的记录不会执行原方法。导出的文件可能包含私人信息，请在分享前检查。',
          'The original method is never executed. Review exported files for private information before sharing.')),
      Wrap(spacing: 10, runSpacing: 6, children: [
        if (method['mode'] == 'exchange' && widget.reconstruct != null)
          FilledButton.tonalIcon(
              key: const ValueKey('method-reconstruct'),
              onPressed: _busy ? null : widget.reconstruct,
              icon: const Icon(Icons.science_outlined),
              label: Text(tr('重建线性外标', 'Rebuild linear calibration'))),
        OutlinedButton.icon(
            onPressed: _busy ? null : () => _export('json'),
            icon: const Icon(Icons.data_object),
            label: Text(tr('导出记录 JSON', 'Export JSON record'))),
        if (const {'exchange', 'opaque'}.contains(method['mode']))
          OutlinedButton.icon(
              onPressed: _busy ? null : () => _export('original'),
              icon: const Icon(Icons.save_alt),
              label: Text(tr('导出原件副本', 'Export original copy'))),
      ]),
      if (_busy) const LinearProgressIndicator(),
      if (_file != null) SelectableText(tr('已保存到', 'Saved to') + '  $_file'),
      if (_error != null)
        SelectableText(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
    ]);
  }
}
