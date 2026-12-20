import 'package:flutter/material.dart';

import '../api.dart';
import 'sample_browser.dart';

const beamCorrectionOp = 'beam_correction';
const beamPath = '/api/desktop/spectroscopy/beam';

String _role(dynamic key, bool english) => switch (key) {
  'sample' => english ? 'Sample' : '样品',
  'reference' => english ? 'Reference' : '参考',
  'dark' => english ? 'Dark' : '暗信号',
  _ => key.toString(),
};

// Only the single-channel V-730 R2 headers have a verified input role here.
String? _v730Role(Map file) {
  final header = file['metadata']?['jws'];
  if (file['kind'] != 'uvvis' || header is! Map ||
      header['instrument'] != 'V-730' || header['version'] != 'R2.0.0' ||
      !const {'SPECMAN', 'SPECIRM'}.contains(header['container'])) {
    return null;
  }
  final signals = header['signals'];
  if (signals is! List || signals.length != 1 || signals.first is! Map) return null;
  return switch (signals.first['code']) {
    9 => 'reference',
    10 => 'sample',
    _ => null,
  };
}

bool _canUse(Map file, String role) {
  final recorded = _v730Role(file);
  return recorded == null || recorded == role;
}

String _diagnostic(dynamic raw, bool english) {
  if (raw == null || raw == '') return '—';
  if (!english) return raw.toString();
  return switch (raw) {
    '透过率大于 1' => 'Transmittance above 1',
    '样品扣暗后非正' => 'Non-positive sample after dark subtraction',
    '参考扣暗后非正' => 'Non-positive reference after dark subtraction',
    '透过率低于数值范围' => 'Transmittance below numeric range',
    '透过率比例 T' => 'Transmittance fraction T',
    '吸光度 A' => 'Absorbance A',
    '强度差' => 'Intensity difference',
    _ => raw.toString(),
  };
}

class BeamSources extends StatelessWidget {
  const BeamSources({super.key, required this.data, required this.english, this.open});
  final Map data;
  final bool english;
  final ValueChanged<String>? open;

  @override
  Widget build(BuildContext context) {
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      for (final s in (data['sources'] as List? ?? const []).whereType<Map>())
        Padding(
          padding: const EdgeInsets.symmetric(vertical: 4),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            SelectableText([
              _role(s['role'], english), s['name'],
              if ((s['block'] ?? '') != '') '${s["block_format"] ?? "OPUS"} ${s["block"]}',
              if (s['channel'] is int) '#${s["channel"] + 1} ${s["label"] ?? ""}',
              if (s['jasco_beam'] case final Map beam)
                '${beam["instrument"]} ${beam["container"]} ${beam["version"]} · '
                '${english ? "Code" : "代码"} ${beam["code"]}',
              if ((s['signal_unit'] ?? '') != '') s['signal_unit'],
              if ((s['axis'] ?? '') != '') s['axis'],
            ].join(' · ')),
            SelectableText('SHA-256 ${s["sha256"]}',
                style: Theme.of(context).textTheme.bodySmall),
            if (open != null && s['asset'] is String)
              TextButton.icon(
                  onPressed: () => open!(s['asset']),
                  icon: const Icon(Icons.open_in_new, size: 16),
                  label: Text(english ? 'View original' : '查看原件')),
          ]),
        ),
    ]);
  }
}

class BeamSummary extends StatelessWidget {
  const BeamSummary({super.key, required this.data, required this.english});
  final Map data;
  final bool english;
  String tr(String zh, String en) => english ? en : zh;

  @override
  Widget build(BuildContext context) {
    final beam = data[beamCorrectionOp] as Map;
    final examples = beam['examples'] as List? ?? const [];
    final dark = (beam['sources'] as List? ?? const []).any((s) => s['role'] == 'dark');
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      SelectableText('${beam["axis"]} · ${beam["lo"]} – ${beam["hi"]}   /   ${_diagnostic(beam["unit"], english)}'
          ' · ${beam["align"] == "linear" ? tr("线性插值", "Linear interpolation") : tr("逐点一致", "Exact grid")}'),
      RecordTable(rows: [
        for (final row in data['rows'] as List)
          {
            tr('样品点数', 'Points'): row['points'],
            tr('无效点', 'Invalid'): row['invalid'],
            tr('插值点', 'Interpolated'): row['interpolated'],
            tr('最小值', 'Minimum'): row['min'],
            tr('最大值', 'Maximum'): row['max'],
          }
      ]),
      if (beam['can_derive'] != true)
        Text(tr('仅保存诊断结果，不可生成派生谱。请检查无效点及信号范围。',
            'Diagnostics only. Check invalid points and signal ranges before deriving a spectrum.'),
            style: TextStyle(color: Theme.of(context).colorScheme.error)),
      if (examples.isNotEmpty)
        ExpansionTile(
          title: Text(tr('逐点示例与诊断', 'Point examples and diagnostics')),
          initiallyExpanded: beam['can_derive'] != true,
          children: [
            RecordTable(rows: [
              for (final e in examples)
                {
                  '${beam["axis"]}': e['x'],
                  _role('sample', english): e['sample'],
                  _role('reference', english): e['reference'],
                  if (dark) _role('dark', english): e['dark'],
                  tr('校正值', 'Corrected'): e['value'],
                  tr('原因', 'Reason'): _diagnostic(e['reason'], english),
                }
            ])
          ],
        ),
      ExpansionTile(
          title: Text(tr('来源文件与通道', 'Source files and channels')),
          children: [BeamSources(data: beam, english: english)]),
    ]);
  }
}

class BeamCorrectionDialog extends StatefulWidget {
  const BeamCorrectionDialog({super.key, required this.api, required this.project,
      required this.asset, required this.assets, required this.english, this.parent});
  final Api api;
  final String project;
  final Map asset;
  final List assets;
  final bool english;
  final Map? parent;

  @override
  State<BeamCorrectionDialog> createState() => _BeamCorrectionDialogState();
}

class _BeamCorrectionDialogState extends State<BeamCorrectionDialog> {
  late final Map<String, Map> _files;
  final _selected = <String, String>{};
  final _channels = <String, int>{};
  late String _mode, _align, _lo, _hi;
  bool _busy = false, _confirmed = false, _accepted = false;
  Map? _preview;
  Map<String, dynamic>? _reviewed;
  String? _error;

  bool get _raman => widget.asset['kind'] == 'raman';
  String get _unit => widget.asset['kind'] == 'uvvis' ? 'nm' : 'cm⁻¹';
  String tr(String zh, String en) => widget.english ? en : zh;
  List _names(Map file) => file['metadata']['channels'] as List? ?? const [];

  @override
  void initState() {
    super.initState();
    _files = {
      for (final f in widget.assets.whereType<Map>())
        if (f['kind'] == widget.asset['kind'] && f['metadata']?['derivation'] == null &&
            _names(f).isNotEmpty)
          f['id'] as String: f,
    };
    final Map prev = widget.parent?['params'] ?? const {};
    _selected['sample'] = widget.asset['id'];
    _channels['sample'] = prev['channel'] ?? 0;
    for (final key in ['reference', if (!_raman) 'dark']) {
      final entry = prev[key];
      if (entry != null && _files.containsKey(entry['asset']) && _canUse(_files[entry['asset']]!, key)) {
        _selected[key] = entry['asset'];
        _channels[key] = entry['channel'];
      } else if (entry != null) {
        _error = tr('旧来源缺失或与光束角色不符，请重新选择并核对。',
            'A previous source is unavailable or has the wrong beam role. Reselect and review it.');
      }
    }
    _mode = _raman ? 'subtract' : prev['mode'] ?? 'fraction';
    _align = prev['align'] ?? 'exact';
    _lo = prev['lo']?.toString() ?? '';
    _hi = prev['hi']?.toString() ?? '';
  }

  void _edit(VoidCallback change) {
    setState(() {
      change();
      _confirmed = false;
      _accepted = false;
      _error = null;
      _preview = null;
      _reviewed = null;
    });
  }

  String? get _sourceIssue {
    // The same archived signal can be selected via two distinct asset IDs.
    final used = <(String, String, int), String>{};
    for (final role in ['sample', 'reference', 'dark']) {
      final file = _files[_selected[role]];
      final channel = _channels[role];
      if (file == null || channel == null || channel < 0 || channel >= _names(file).length) {
        continue;
      }
      final meta = file['metadata'];
      final digest = file['sha256']?.toString();
      final origin = digest == null || digest.isEmpty ? file['id'].toString() : digest;
      final opus = meta['opus'], jc = meta['jcamp'];
      final block = (jc?['count'] ?? 0) > 1 ? jc['id'] : opus?['id'] ?? '';
      final traces = (opus?['series']?['selected'] ?? meta['spc']?['selected']) as List?;
      final cols = meta['quality']?['channels'] as List?;
      final col = traces != null && channel < traces.length
          ? (traces[channel]['index'] as int) + 1
          : cols != null && channel < cols.length
              ? (cols[channel]['column'] as int?) ?? channel + 1
              : channel + 1;
      final key = (origin, block.toString(), col);
      final other = used[key];
      if (other != null) {
        final first = _role(other, widget.english), second = _role(role, widget.english);
        return tr('$first 与 $second 使用了同一原件的同一通道，请更换文件或通道。',
            '$first and $second use the same source channel. Choose a different file or channel.');
      }
      used[key] = role;
    }
    return null;
  }

  Map<String, dynamic> _options() {
    if (_sourceIssue case final String message) throw FormatException(message);
    if (!_confirmed || !_selected.containsKey('reference')) {
      throw FormatException(tr('请选择参考并确认采集条件。', 'Select a reference and confirm the acquisition conditions.'));
    }
    for (final key in _selected.keys) {
      final file = _files[_selected[key]];
      final channel = _channels[key];
      if (file == null || channel == null || channel < 0 || channel >= _names(file).length) {
        throw FormatException(tr('请为每个文件选择通道。', 'Choose a channel for each file.'));
      }
      if (!_canUse(file, key)) {
        throw FormatException(tr('请核对 V-730 文件中的光束角色。', 'Check the V-730 beam roles.'));
      }
    }
    final lo = double.tryParse(_lo), hi = double.tryParse(_hi);
    if ((_lo.isNotEmpty || _hi.isNotEmpty) &&
        (lo == null || hi == null || !lo.isFinite || !hi.isFinite || lo >= hi)) {
      throw FormatException(tr('同时填写上下限且下限小于上限，或两者留空。',
          'Enter finite lower and upper limits in increasing order, or leave both empty.'));
    }
    return {
      'channel': _channels['sample'],
      for (final role in ['reference', 'dark'])
        if (_selected.containsKey(role)) role: {'asset': _selected[role], 'channel': _channels[role]},
      'mode': _mode, 'align': _align,
      if (lo != null) 'lo': lo,
      if (hi != null) 'hi': hi,
      'confirmed': true,
    };
  }

  Future<void> _submit() async {
    if (_busy) return;
    final save = _preview != null;
    if (save && !_accepted) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final body = _reviewed ?? <String, dynamic>{
        'project': widget.project, 'asset': widget.asset['id'],
        if (widget.parent != null) 'parent': widget.parent!['id'],
        'options': _options(),
      };
      final reply = await widget.api.postJson(beamPath, {
        ...body, 'action': save ? 'save' : 'preview',
        if (save) 'review_sha256': _preview!['review_sha256'],
      }) as Map<String, dynamic>;
      if (!mounted) return;
      if (save) {
        Navigator.pop(context, reply);
      } else {
        final digest = reply['review_sha256'];
        if (digest is! String || digest.isEmpty || reply[beamCorrectionOp] is! Map || reply['rows'] is! List) {
          throw FormatException(tr('预览不完整，请重试。', 'Incomplete preview. Try again.'));
        }
        setState(() {
          _reviewed = body;
          _preview = reply;
          _accepted = false;
        });
      }
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Widget _choice<T>(String title, T? current, Map<T, String> values, ValueChanged<T> change) {
    return InputDecorator(
        decoration: InputDecoration(labelText: title, isDense: true),
        child: DropdownButtonHideUnderline(
            child: DropdownButton<T>(
                isDense: true, isExpanded: true,
                hint: Text(tr('请选择', 'Select')),
                value: values.containsKey(current) ? current : null,
                items: [
                  for (final e in values.entries)
                    DropdownMenuItem<T>(value: e.key,
                        child: Tooltip(message: e.value,
                            child: Text(e.value, maxLines: 1, overflow: TextOverflow.ellipsis)))
                ],
                onChanged: _busy ? null : (v) {
                  if (v != null) _edit(() => change(v));
                })));
  }

  String _name(Map f) {
    final block = f['metadata']['opus'];
    final beam = _v730Role(f);
    return [
      if (beam != null)
        'V-730 · ${_role(beam, widget.english)} · ${tr("代码", "Code")} ${f["metadata"]["jws"]["signals"][0]["code"]}',
      f['name'],
      if (block != null) 'OPUS ${block["id"]} · ${block["label"]}',
      if (f['metadata']['jcamp'] case final Map jc) 'JCAMP-DX ${jc["id"]} · ${jc["signal"]}',
      if (f['id'] == widget.asset['id']) tr('当前文件', 'Current file'),
      '#${f["id"]}',
    ].join(' · ');
  }

  Widget _source(String role) {
    final id = _selected[role];
    final file = _files[id];
    final meta = file?['metadata'];
    final channels = file == null ? const [] : _names(file);
    final title = _role(role, widget.english);
    final cond = meta?['conditions'] as Map? ?? const {};
    final range = meta?['range'] as List?;
    final opus = meta?['opus'];
    return Card(
        margin: const EdgeInsets.only(bottom: 10),
        child: Padding(padding: const EdgeInsets.all(12),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          if (role == 'sample')
            SelectableText('$title · ${_name(widget.asset)}',
                style: Theme.of(context).textTheme.titleSmall)
          else
            _choice<String>(title, id ?? (role == 'dark' ? '' : null), {
              if (role == 'dark') '': tr('不扣暗信号（D = 0）', 'No dark signal (D = 0)'),
              for (final e in _files.entries)
                if (_canUse(e.value, role)) e.key: _name(e.value),
            }, (key) {
              _channels.remove(role);
              if (key.isEmpty) {
                _selected.remove(role);
              } else {
                _selected[role] = key;
                if (_names(_files[key]!).length == 1) _channels[role] = 0;
              }
            }),
          if (file != null) ...[
            const SizedBox(height: 12),
            _choice<int>(tr('$title通道', '$title channel'), _channels[role], {
              for (final (i, label) in channels.indexed) i: '${i + 1} · $label'
            }, (i) => _channels[role] = i),
            const SizedBox(height: 6),
            SelectableText([
              if (range != null) range.join(' – '),
              meta['axis'] ?? _unit,
              if (meta['points'] != null) tr('${meta["points"]} 点', '${meta["points"]} points'),
              if (cond['intensity_unit'] != null) cond['intensity_unit'],
              if (opus != null) 'OPUS ${opus["id"]} · ${opus["unit"]}',
              if (meta['jcamp'] case final Map jc) 'JCAMP-DX ${jc["id"]} · ${jc["signal"]}',
            ].join(' · '), style: Theme.of(context).textTheme.bodySmall),
            ExpansionTile(
                tilePadding: EdgeInsets.zero,
                title: Text(tr('核对文件和采集条件', 'Review file and acquisition details')),
                children: [
                  SelectableText([
                    file['name'], 'SHA-256 ${file["sha256"]}',
                    for (final e in cond.entries) '${e.key} · ${e.value ?? "—"}',
                    if (cond.isEmpty) tr('未记录采集条件', 'Acquisition details not recorded'),
                    if (opus?['settings'] is Map)
                      for (final e in (opus['settings'] as Map).entries) '${e.key} · ${e.value}',
                  ].join('\n')),
                ]),
          ],
        ])));
  }

  Widget _limit(bool lower) {
    final text = lower ? _lo : _hi;
    return TextFormField(
        initialValue: text, enabled: !_busy,
        decoration: InputDecoration(
            labelText: lower ? tr('下限', 'Lower limit') : tr('上限', 'Upper limit'),
            suffixText: _unit),
        onChanged: (v) => _edit(() {
          if (lower) {
            _lo = v.trim();
          } else {
            _hi = v.trim();
          }
        }));
  }

  Widget _settings() {
    if (!_canUse(widget.asset, 'sample')) {
      return SelectableText(tr(
          '当前 V-730 原件是参考光束（代码 9）。请取消，选中样品光束（代码 10）后打开校正，再选这份参考。',
          'This V-730 file is a reference beam (code 9). Cancel and reopen correction from the sample beam (code 10), then select this reference.'));
    }
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      if (_files.values.any((file) => _v730Role(file) != null))
        Text(tr('V-730 样品光束（代码 10）和参考光束（代码 9）仅用于对应位置，不能用作暗信号。',
            'V-730 sample (code 10) and reference (code 9) beams can only be used in their recorded roles, never as dark signals.')),
      Text(tr('只用同项目、同类型原始信号。同一文件请选不同列，OPUS 和 JCAMP-DX 可选分别归档的原始强度块。',
          'Use raw signals from this project and technique. Choose different columns or separately archived raw OPUS or JCAMP-DX blocks within one file.')),
      const SizedBox(height: 10),
      _source('sample'),
      _source('reference'),
      if (!_raman) _source('dark'),
      const SizedBox(height: 6),
      if (!_raman)
        _choice<String>(tr('输出', 'Output'), _mode, {
          'fraction': tr('透过率比例 T', 'Transmittance fraction T'),
          'absorbance': tr('吸光度 A = −log₁₀(T)', 'Absorbance A = −log₁₀(T)'),
        }, (v) => _mode = v),
      Padding(padding: const EdgeInsets.symmetric(vertical: 10),
        child: Text(_raman
            ? tr('拉曼强度差 = 样品 − 参考', 'Raman intensity difference = sample − reference')
            : tr('T = (样品 − D) / (参考 − D)，D 为暗信号。请勿输入已换算的透过率或吸光度。',
                'T = (sample − D) / (reference − D), where D is the dark signal. Do not use transmittance or absorbance as input.'))),
      _choice<String>(tr('横轴对齐', 'Axis alignment'), _align, {
        'exact': tr('逐点一致', 'Exact match'),
        'linear': tr('线性插值至样品坐标，不外推', 'Linear interpolation to sample coordinates, no extrapolation'),
      }, (v) => _align = v),
      const SizedBox(height: 14),
      Row(children: [Expanded(child: _limit(true)), const SizedBox(width: 12), Expanded(child: _limit(false))]),
      Text(tr('留空使用整个样品区间。限定区间内需有 3 至 150,000 个样品点。',
          'Leave both limits empty for the full sample. The selected range must contain 3 to 150,000 sample points.')),
      CheckboxListTile(
          contentPadding: EdgeInsets.zero, controlAffinity: ListTileControlAffinity.leading,
          value: _confirmed,
          onChanged: _busy ? null : (v) => setState(() {
            _confirmed = v == true;
            _error = null;
          }),
          title: Text(tr('已核对横轴单位。各通道均为同量纲的原始信号，采集参数一致。',
              'I checked the axis units. All channels are raw signals with matching units and acquisition settings.'))),
    ]);
  }

  Widget _review(Map data) {
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Text(data['summary'].toString(), style: Theme.of(context).textTheme.titleMedium),
      for (final warning in (data['warnings'] as List? ?? const []))
        Text(tr('需复核 · $warning', 'Review · $warning'),
            style: TextStyle(color: Theme.of(context).colorScheme.error)),
      BeamSummary(data: data, english: widget.english),
      CheckboxListTile(
          contentPadding: EdgeInsets.zero, controlAffinity: ListTileControlAffinity.leading,
          value: _accepted,
          onChanged: _busy ? null : (v) => setState(() => _accepted = v == true),
          title: Text(tr('我已复核来源、校正区间与诊断，确认保存本次结果。',
              'I reviewed the sources, range and diagnostics. Save this result.'))),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final preview = _preview;
    final sourceIssue = preview == null ? _sourceIssue : null;
    return PopScope(
        canPop: !_busy,
        child: Dialog(
            insetPadding: const EdgeInsets.all(18),
            child: SizedBox(width: 760, height: 800,
                child: Padding(padding: const EdgeInsets.all(18),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Text(tr('样品与参考校正', 'Sample and reference correction'),
              style: Theme.of(context).textTheme.titleLarge),
          const SizedBox(height: 8),
          LinearProgressIndicator(value: _busy ? null : (preview == null ? .5 : 1)),
          Expanded(child: SingleChildScrollView(
              key: ValueKey(preview != null),
              padding: const EdgeInsets.symmetric(vertical: 12),
              child: preview == null ? _settings() : _review(preview))),
          if ((sourceIssue ?? _error) case final String message)
            SelectableText(message, maxLines: 3,
                style: TextStyle(color: Theme.of(context).colorScheme.error)),
          Wrap(alignment: WrapAlignment.end, spacing: 8, children: [
            TextButton(onPressed: _busy ? null : () => Navigator.pop(context),
                child: Text(tr('取消', 'Cancel'))),
            if (preview != null)
              OutlinedButton(onPressed: _busy ? null : () => _edit(() {}),
                  child: Text(tr('返回修改', 'Edit settings'))),
            FilledButton.icon(
                onPressed: _busy || sourceIssue != null || !(preview == null ? _confirmed : _accepted) ? null : _submit,
                icon: Icon(preview == null ? Icons.preview_outlined : Icons.save_outlined),
                label: Text(preview == null ? tr('预览校正', 'Preview') : tr('确认保存', 'Save result'))),
          ]),
        ])))));
  }
}
