import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'tool_drafts.dart';
import 'model_inputs.dart';

import '../api.dart';
import 'calibration_history.dart';
import 'sample_browser.dart';

const plsOp = 'pls';
const _roles = {
  'exclude': ('不参加', 'Exclude'),
  'standard': ('标定', 'Calibrate'),
  'test': ('独立测试', 'Test'),
  'qc': ('质控', 'QC'),
  'unknown': ('未知样', 'Unknown'),
};
const _signals = {
  'counts': ('计数', 'Counts'),
  'intensity': ('强度', 'Intensity'),
  'absorbance': ('吸光度', 'Absorbance'),
  'percent': ('透过率（%）', 'Transmittance (%)'),
  'fraction': ('透过率（0–1）', 'Transmittance (0–1)'),
};

class PlsDialog extends StatefulWidget {
  const PlsDialog({super.key, required this.api, required this.project,
    required this.asset, required this.assets, required this.english, this.parent,
    this.locked = false, this.history = const []}) : assert(!locked || parent != null);

  final Api api;
  final String project;
  final Map asset;
  final List assets;
  final bool english;
  final Map? parent;
  final bool locked;
  final List history;

  @override
  State<PlsDialog> createState() => _PlsDialogState();
}

class _PlsDialogState extends State<PlsDialog> {
  late final List<Map> _files;
  late int _channel;
  late String _transform;
  late bool _scale;
  String? _signal, _error;
  final _fields = <String, String>{};
  final _rolesById = <String, String>{};
  final _fixed = <String, Map>{};
  final _groups = <String, String>{};
  final _values = <String, String>{};
  int _page = 0;
  bool _confirmed = false, _busy = false;
  String _filter = '';
  final _input = ModelInputFocus();

  @override
  void dispose() {
    _input.dispose();
    super.dispose();
  }

  ModelChoice get _choice => ModelChoice(
      english: widget.english, files: _files, roles: _rolesById, levels: _values, groups: _groups,
      settings: _fields, channel: _channel);

  void _locate(String id, String field) {
    setState(() {
      _input.locate(id, field);
      _error = null;
    });
  }
  Map<String, dynamic>? _reviewed, _preview;
  Map? _imported, _draft;
  String? _transfer;
  bool get _locked => widget.locked || _imported != null;

  String tr(String zh, String en) => widget.english ? en : zh;
  String get _anchor => widget.asset['id'];
  String get _axis => widget.asset['kind'] == 'uvvis' ? 'nm' : 'cm⁻¹';

  @override
  void initState() {
    super.initState();
    _files = [widget.asset, ...widget.assets.whereType<Map>().where(
        (a) => a['kind'] == widget.asset['kind'] && a['id'] != _anchor)];
    _loadSettings(widget.parent?['params'] ?? const {});
    final draft=ToolDraftScope.restore(context,'pls');
    if(draft!=null){
      final settings=draft['settings'] as Map;
      if(!widget.locked)_loadSettings({...settings,'samples':const []});
      for(final row in settings['samples']){
        final id=row['asset'];
        if(!_files.any((f)=>f['id']==id&&draft['hashes'][id]==f['sha256']))continue;
        if(_fixed.containsKey(id)&&_fixed[id]!['role']!=row['role']&&row['role']!='exclude')continue;
        _rolesById[id]=row['role'];
        if(_fixed.containsKey(id))continue;
        _groups[id]=row['group'];
        if(row['concentration']!=null)_values[id]=row['concentration'];
      }
      if(draft['external']==true)_error=tr('请重新导入并核对外部模型。','Reimport and verify the external model.');
    }
  }

  void _loadSettings(Map previous) {
    _rolesById.clear();
    _fixed.clear();
    _groups.clear();
    _values.clear();
    _filter = ''; _input.filter.clear();
    const defaults = {'analyte': '', 'unit': '', 'lo': '', 'hi': '', 'points': '101',
      'components': '2', 'folds': '3', 'tolerance_pct': '10', 'max_rmsep': ''};
    for (final field in defaults.entries) {
      _fields[field.key] = previous[field.key]?.toString() ?? field.value;
    }
    _channel = previous['channel'] ?? 0;
    _signal = previous['signal'];
    _transform = previous['transform'] ?? 'none';
    _scale = previous['scale'] ?? false;
    _rolesById[_anchor] = 'unknown';
    final rows = widget.locked
        ? calibrationAssignments(plsOp, widget.parent!, widget.history)
        : (previous['samples'] as List? ?? const []).whereType<Map>();
    for (final row in rows) {
      final id = row['asset'];
      if (widget.locked && _fixed.containsKey(id)) continue;
      if (_locked) _fixed[id] = row;
      _rolesById[id] = widget.locked && (row['role'] == 'qc' || row['role'] == 'unknown')
          ? 'exclude' : row['role'];
      _groups[id] = row['group'];
      if (row['concentration'] != null) _values[id] = row['concentration'].toString();
    }
  }

  Map _currentDraft() => {
    ..._fields, 'channel': _channel, 'signal': _signal, 'transform': _transform, 'scale': _scale,
    'samples': [
      for (final item in _rolesById.entries)
        {'asset': item.key, 'role': item.value, 'group': _groups[item.key] ?? '',
          'concentration': _values[item.key]},
    ],
  };

  void _exitImport() => _edit(() {
    _imported = null;
    _transfer = null;
    _loadSettings(_draft!);
    _draft = null;
  });

  Future<String> _readModel(String path) async {
    const limit = 8 * 1024 * 1024;
    if (!path.toLowerCase().endsWith('.json')) {
      throw FormatException(tr('请选择本软件导出的 pls-model.json。', 'Choose a pls-model.json exported by this app.'));
    }
    final file = await File(path).open(mode: FileMode.read);
    try {
      final size = await file.length();
      if (size <= 0 || size > limit) {
        throw FormatException(tr('模型文件不能为空，最大 8 MiB。', 'Choose a nonempty model file up to 8 MiB.'));
      }
      final bytes = await file.read(size);
      if (bytes.length != size || await file.length() != size) {
        throw FormatException(tr('读取时模型文件发生变化，请重新选择。', 'The model file changed while reading. Select it again.'));
      }
      return base64Encode(bytes);
    } finally {
      await file.close();
    }
  }

  void _checkMapping(Map reply) {
    final params = reply['params'];
    final ids = _files.map((file) => file['id']).toSet();
    final invalid = FormatException(tr('重建信息不完整，或本项目缺少参考光谱，请核对原件后重新导入。',
        'Incomplete reconstruction or missing project references. Check the source spectra and import again.'));
    if (params is! Map || params['samples'] is! List || params['channel'] is! int ||
        params['channel'] < 0 || params['scale'] is! bool || !_signals.containsKey(params['signal']) ||
        !const {'none', 'linear', 'snv'}.contains(params['transform']) ||
        params['folds'] is! int || !_fields.keys.every((key) => params[key] != null) ||
        reply['result'] == null || reply['version'] == null ||
        reply['sha256'] == null || reply['model_sha256'] == null) {
      throw invalid;
    }
    final samples = params['samples'] as List;
    if (samples.isEmpty || samples.length > 100) throw invalid;
    for (final row in samples) {
      if (row is! Map || !ids.remove(row['asset']) || row['group'] is! String ||
          !const {'standard', 'test'}.contains(row['role']) || row['concentration'] is! num) {
        throw invalid;
      }
    }
  }

  Future<void> _importModel() async {
    if (_busy || widget.parent != null || _locked) return;
    FocusScope.of(context).unfocus();
    setState(() { _busy = true; _error = null; });
    try {
      final selection = await widget.api.getJson('/api/pick?kind=pls_model') as Map;
      final paths = selection['paths'] as List;
      if (!mounted || paths.isEmpty) return;
      if (paths.length != 1) {
        throw FormatException(tr('每次请选择一个模型文件。', 'Choose one model file at a time.'));
      }
      final transfer = await _readModel(paths.single as String);
      if (!mounted) return;
      final reply = await widget.api.postJson('/api/desktop/spectroscopy/pls/reconstruct', {
        'project': widget.project, 'asset': _anchor, 'transfer': transfer,
      }) as Map;
      if (!mounted) return;
      _checkMapping(reply);
      _edit(() {
        _draft = _currentDraft();
        _imported = reply;
        _transfer = transfer;
        _loadSettings(reply['params']);
      });
    } on FileSystemException {
      if (mounted) setState(() => _error = tr('无法读取模型文件，请核对文件及访问权限。',
          'Cannot read the model. Check file access and try again.'));
    } catch (e) {
      if (mounted) setState(() => _error = e is FormatException ? e.message : e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _edit(VoidCallback change) {
    setState(() {
      change();
      _confirmed = false;
      _error = null;
      _reviewed = null;
      _preview = null;
    });
    ToolDraftScope.read(context)?.onChanged({
      'tool':'pls','version':1,'settings':_draft??_currentDraft(),
      'hashes':{for(final f in _files)f['id']:f['sha256']},'external':_imported!=null
    });
  }

  double _number(String? raw, String label) {
    final value = double.tryParse(raw?.trim() ?? '');
    if (value == null || !value.isFinite) {
      throw FormatException(tr('请填写有效数值 · $label', 'Enter a finite number · $label'));
    }
    return value;
  }

  int _integer(String key, String label, int min, int max) {
    final value = int.tryParse(_fields[key]!.trim());
    if (value == null || value < min || value > max) {
      throw FormatException(tr('$label 应为 $min–$max 的整数。', '$label must be an integer from $min to $max.'));
    }
    return value;
  }

  Map<String, dynamic> _method() {
    if (_locked) {
      final parent = _imported ?? widget.parent!;
      final ids = _files.map((file) => file['id']).toSet();
      if ((widget.locked && (parent['asset'] != _anchor || !_fixed.containsKey(_anchor))) ||
          !_fixed.values.where((s) => s['role'] == 'standard' || s['role'] == 'test')
              .every((s) => ids.contains(s['asset']))) {
        throw FormatException(tr('原模型关联的光谱不完整，请核对项目。', 'Original model spectra are missing. Check the project.'));
      }
      return {
        if (_imported != null) 'transfer': _transfer! else 'source_result': parent['id'],
        for (final key in const ['analyte', 'unit', 'channel', 'signal', 'lo', 'hi',
            'points', 'transform', 'scale', 'components', 'folds', 'tolerance_pct', 'max_rmsep'])
          key: parent['params'][key],
      };
    }
    final analyte = _fields['analyte']!.trim(), unit = _fields['unit']!.trim();
    if (analyte.isEmpty || unit.isEmpty || _signal == null) {
      throw FormatException(tr('请填写待测物、浓度单位并选择输入信号。', 'Enter the analyte, concentration unit and signal.'));
    }
    final lo = _number(_fields['lo'], tr('下限', 'Lower limit'));
    final hi = _number(_fields['hi'], tr('上限', 'Upper limit'));
    if (lo >= hi) throw FormatException(tr('下限须小于上限。', 'Lower limit must be below upper limit.'));
    final tolerance = _number(_fields['tolerance_pct'], tr('质控容差', 'QC tolerance'));
    final limit = _number(_fields['max_rmsep'], tr('RMSEP 上限', 'RMSEP limit'));
    if (tolerance <= 0 || tolerance > 100 || limit <= 0) {
      throw FormatException(tr('质控容差须大于 0 且不超过 100%，RMSEP 上限须为正。',
          'QC tolerance must be over 0 and at most 100%. Set a positive RMSEP limit.'));
    }
    return {
      'analyte': analyte, 'unit': unit, 'channel': _channel, 'signal': _signal,
      'lo': lo, 'hi': hi, 'transform': _transform, 'scale': _scale,
      'points': _integer('points', tr('网格点数', 'Grid points'), 5, 4096),
      'components': _integer('components', tr('潜变量数', 'Components'), 1, 12),
      'folds': _integer('folds', tr('折数', 'Folds'), 2, 10),
      'tolerance_pct': tolerance, 'max_rmsep': limit,
    };
  }

  Map<String, dynamic> _options() {
    final method = _method();
    final samples = <Map<String, dynamic>>[];
    final materials = <String, (String, double?)>{};
    final levels = <double>{};
    for (final file in _files) {
      final String id = file['id'], name = file['name'];
      final role = _rolesById[id] ?? 'exclude';
      if (role == 'exclude') continue;
      final group = _groups[id]?.trim() ?? '';
      if (group.isEmpty) {
        throw FormatException(tr('请填写材料组 · $name', 'Enter a material group · $name'));
      }
      if (_channel >= (file['metadata']['channels'] as List).length) {
        throw FormatException(tr('缺少所选通道 · $name', 'Selected channel unavailable · $name'));
      }
      final concentration = role == 'unknown' ? null : _number(_values[id], name);
      if (concentration != null && (concentration < 0 || role == 'qc' && concentration == 0)) {
        throw FormatException(tr('浓度须非负，质控浓度须大于零 · $name', 'Use nonnegative references and positive QC · $name'));
      }
      final assignment = (role, concentration);
      if (materials.putIfAbsent(group, () => assignment) != assignment) {
        throw FormatException(tr('同一材料组须使用相同用途和浓度 · $group', 'Use one role and concentration per group · $group'));
      }
      if (role == 'standard') levels.add(concentration!);
      final fixed = _fixed[id];
      samples.add(fixed != null ? Map<String, dynamic>.from(fixed) : {
        'asset': id, 'role': role, 'group': group,
        if (concentration != null) 'concentration': concentration,
      });
    }
    final count = materials.values.where((m) => m.$1 == 'standard').length;
    if (count < 4 || levels.length < 3) {
      throw FormatException(tr('标定至少需要 4 个独立材料组、3 个不同浓度。',
          'Calibration needs at least 4 material groups and 3 distinct concentrations.'));
    }
    if (count < (method['folds'] as int)) {
      throw FormatException(tr('折数超过标定组数，请返回上一步调整。', 'Reduce the folds to the number of calibration groups or less.'));
    }
    if (samples.length > 100) throw FormatException(tr('最多选择 100 份光谱。', 'Select at most 100 spectra.'));
    if (widget.locked && !samples.any((s) => s['role'] == 'qc' || s['role'] == 'unknown')) {
      throw FormatException(tr('请至少选择一份本批质控或待测样品。', 'Select at least one QC or unknown.'));
    }
    if (_imported != null && !samples.any((s) => s['role'] == 'qc')) {
      throw FormatException(tr('重建模型须加入本批独立质控样并填写标称浓度。',
          'Add independent QC for this batch and enter its reference concentration.'));
    }
    if (!_confirmed) throw FormatException(tr('请先确认材料分组及测量条件。', 'Confirm material groups and measurement conditions.'));
    return {...method, 'confirmed': true, 'samples': samples};
  }

  Future<void> _next() async {
    if (_busy) return;
    FocusScope.of(context).unfocus();
    try {
      if (_page == 0) {
        _method();
        setState(() { _page = 1; _error = null; });
        return;
      }
      final save = _page == 2;
      final options = save ? _reviewed! : _options();
      final String anchor = widget.locked && !(options['samples'] as List).any((s) => s['asset'] == _anchor)
          ? _fixed.values.firstWhere((s) => s['role'] == 'standard')['asset'] : _anchor;
      setState(() { _busy = true; _error = null; });
      final reply = await widget.api.postJson(
          save ? '/api/desktop/project/analyze' : '/api/desktop/spectroscopy/pls', {
        'project': widget.project, 'asset': anchor, 'options': options,
        if (save) 'operation': plsOp,
        if (save) 'review_sha256': _preview!['review_sha256'],
        if (save && widget.parent != null && anchor == _anchor) 'parent': widget.parent!['id'],
      }) as Map<String, dynamic>;
      if (!mounted) return;
      if (save) {
        Navigator.pop(context, reply);
      } else {
        final model = reply[plsOp];
        if (widget.locked && (model is! Map || model['source']?['result'] != options['source_result'] ||
            model['model_sha256'] != widget.parent!['data'][plsOp]['model_sha256'])) {
          throw FormatException(tr('预览与来源模型不符，请重新打开已存结果。',
              'Preview does not match the saved model. Reopen the result.'));
        }
        if (reply['review_sha256'] is! String || (reply['review_sha256'] as String).isEmpty) {
          throw FormatException(tr('预览缺少核对摘要，请重新计算。', 'Preview digest missing. Recalculate the preview.'));
        }
        setState(() { _reviewed = options; _preview = reply; _busy = false; _page = 2; });
      }
    } catch (e) {
      if (mounted && e is FormatException) {
        if (_page == 0 && !(_locked)) {
          _input.method(_fields, _signal);
        } else if (_page == 1) {
          final issue = _choice.issues.entries.firstOrNull;
          if (issue != null) _locate(issue.key, issue.value.field);
        }
      }
      if (mounted) setState(() { _busy = false; _error = e is FormatException ? e.message : e.toString(); });
    }
  }

  Widget _field(String key, String title, {String? hint, double width = 208,
      Map<String, String>? source, String? id}) {
    final values = source ?? _fields;
    return SizedBox(width: width, child: TextFormField(
      key: ValueKey('pls-$key'), focusNode: _input.field(key), initialValue: values[id ?? key],
      decoration: InputDecoration(labelText: title, hintText: hint),
      onChanged: (v) => _edit(() => values[id ?? key] = v),
    ));
  }

  Widget _select<T>(String key, String label, T? value, Map<T, String> items, ValueChanged<T> change,
      {double width = 208}) => SizedBox(width: width, child: InputDecorator(
    decoration: InputDecoration(labelText: label),
    child: DropdownButtonHideUnderline(child: DropdownButton<T>(
      key: ValueKey('pls-$key'), focusNode: _input.field(key), isExpanded: true, isDense: true, value: value,
      hint: Text(tr('请选择', 'Choose')),
      items: [for (final item in items.entries)
        DropdownMenuItem(value: item.key, child: Text(item.value, overflow: TextOverflow.ellipsis))],
      onChanged: (v) { if (v != null) _edit(() => change(v)); },
    )),
  ));

  String _channelName(Map asset, int index) {
    final meta = asset['metadata'];
    final channels = meta['channels'] as List;
    if (index >= channels.length) return tr('缺少通道', 'Missing channel');
    final signals = meta['jws']?['signals'] as List? ?? const [];
    final signal = index < signals.length ? signals[index]['signal'] : meta['conditions']?['intensity_unit'];
    return [channels[index], if (signal != null && signal != '') signal].join(' · ');
  }

  Widget _lockedModel() {
    final source = _imported;
    final model = source ?? widget.parent!['data'][plsOp];
    final signal = _signals[_signal]!;
    final transform = {
      'none': tr('无', 'None'), 'snv': 'SNV', 'linear': tr('扣除端点连线', 'Endpoint baseline')
    }[_transform];
    final unit = _fields['unit'];
    final standards = _fixed.values.where((v) => v['role'] == 'standard').length;
    final tests = _fixed.values.where((v) => v['role'] == 'test').length;
    return ListView(children: [
      ListTile(contentPadding: EdgeInsets.zero, leading: const Icon(Icons.lock_outline),
        title: Text('${_fields["analyte"]} · $unit'),
        subtitle: Text(source == null
            ? tr('沿用已保存的系数、交叉验证和独立测试结果。方法、限值和参考样固定。',
                'Using saved coefficients, cross-validation and test results. Settings, limits and reference sets are fixed.')
            : tr('用本项目匹配的标定谱重建模型并重新验证。方法、限值、标定与独立测试集已锁定。',
                'Rebuild and validate with matched project spectra. Settings, limits, calibration and test sets are locked.'))),
      if (source != null) ...[
        SelectableText('${tr("来源结果", "Source result")} ${source["result"]} · v${source["version"]}'),
        SelectableText('${tr("文件", "File")} SHA-256  ${source["sha256"]}'),
      ],
      SelectableText('Model SHA-256  ${model["model_sha256"]}'),
      const Divider(),
      Text('${tr("标定谱", "Calibration")} $standards · ${tr("独立测试谱", "Independent test")} $tests'),
      Text('${tr("通道", "Channel")} ${_channel+1} · ${_channelName(widget.asset, _channel)} · ${tr(signal.$1,signal.$2)}'),
      Text('${_fields["lo"]} – ${_fields["hi"]} $_axis · ${_fields["points"]} ${tr("点", "points")}'),
      Text('${tr("预处理", "Pretreatment")} · $transform · ${_scale ? tr("标准差缩放", "Scaled") : tr("未缩放", "Unscaled")}'),
      Text('${tr("潜变量数", "Components")} ${_fields["components"]} · ${tr("分组折数", "Folds")} ${_fields["folds"]}'),
      Text('RMSEP ≤ ${_fields["max_rmsep"]} $unit · ${tr("质控容差", "QC tolerance")} ±${_fields["tolerance_pct"]}%'),
      const SizedBox(height: 12),
      if (source != null)
        Text(tr('请核对来源与模型摘要。下一步须补充本批独立质控、核对测量条件，并在保存前检查预览。',
            'Check the source and model digest. Add fresh QC, confirm acquisition conditions and review the preview before saving.'))
      else
        Text(tr('下一步选择本批独立质控和未知样。要更改标定，请在原标定结果选择「调整参数并重新拟合」，或另建模型。',
            'Next, select fresh QC and unknowns. To change calibration, choose “Edit and refit” on the original calibration or build a new model.')),
    ]);
  }

  Widget _settings() {
    if (_locked) return _lockedModel();
    final meta = widget.asset['metadata'];
    final channels = meta['channels'] as List;
    final range = meta['range'];
    return ListView(children: [
      Text(tr('选择所有光谱共有的区间。等距插值的网格点数不能超过各谱在该区间内的实测点数。',
          'Use a shared interval. Set the uniform grid size no higher than the measured point count in each window.')),
      if (range is List && range.length == 2)
        Text('${range.first} – ${range.last} $_axis · ${meta["points"] ?? "—"} ${tr("点", "points")}'),
      const SizedBox(height: 14),
      Wrap(spacing: 12, runSpacing: 14, children: [
        _field('analyte', tr('待测物', 'Analyte')),
        _field('unit', tr('浓度单位', 'Concentration unit'), hint: 'mg/L'),
        _select('channel', tr('共同通道', 'Shared channel'), _channel,
          {for (int i=0; i<channels.length; i++) i: '${i+1} · ${_channelName(widget.asset, i)}'},
          (i) => _channel = i),
        _select('signal', tr('输入信号', 'Input signal'), _signal,
          {for (final e in _signals.entries)
            if (widget.asset['kind'] != 'raman' || const {'counts','intensity'}.contains(e.key))
              e.key: tr(e.value.$1,e.value.$2)}, (v) => _signal = v),
        _field('lo', tr('下限 ($_axis)', 'Lower limit ($_axis)')),
        _field('hi', tr('上限 ($_axis)', 'Upper limit ($_axis)')),
        _field('points', tr('网格点数 5–4096', 'Grid points 5–4096')),
        _select('transform', tr('谱预处理', 'Pretreatment'), _transform, {
          'none': tr('不处理', 'None'), 'snv': tr('标准正态变量变换（SNV）', 'SNV'),
          'linear': tr('扣除端点连线', 'Endpoint baseline')}, (v) => _transform = v),
        _field('components', tr('潜变量数 1–12', 'Components 1–12')),
        _field('folds', tr('分组交叉验证折数 2–10', 'Grouped folds 2–10')),
        _field('tolerance_pct', tr('质控容差 ± %', 'QC recovery ± %')),
        _field('max_rmsep', tr('RMSEP 上限（浓度单位）', 'RMSEP limit (conc.)')),
      ]),
      CheckboxListTile(contentPadding: EdgeInsets.zero, value: _scale,
        title: Text(tr('按标定集各波段标准差缩放', 'Scale wavelengths by calibration standard deviations')),
        onChanged: (v) => _edit(() => _scale = v == true)),
      Text(tr('先按实验要求设定预测误差上限。独立测试集仅用于最终评估，避免据此反复调整潜变量数。',
          'Set the prediction error limit in advance. Reserve independent test spectra for final evaluation, not tuning.')),
    ]);
  }

  Widget _fixedAssignment(String id, Map fixed) {
    final String role = fixed['role'];
    final label = _roles[role]!;
    final description = [
      tr(label.$1, label.$2), fixed['group'],
      if (fixed['concentration'] != null) '${fixed["concentration"]} ${_fields["unit"]}',
    ].join(' · ');
    if (role == 'qc') {
      return ListTile(contentPadding: EdgeInsets.zero, dense: true,
        leading: const Icon(Icons.history), title: Text(description),
        subtitle: Text(tr('历史质控，已排除。请使用本批独立测量。', 'Previous QC excluded. Use a fresh measurement.')));
    }
    if (role == 'standard' || role == 'test') {
      return ListTile(contentPadding: EdgeInsets.zero, dense: true,
        leading: const Icon(Icons.lock_outline), title: Text(description));
    }
    return CheckboxListTile(contentPadding: EdgeInsets.zero, dense: true,
      title: Text(description), value: _rolesById[id] != 'exclude',
      onChanged: (checked) => _edit(() => _rolesById[id] = checked == true ? role : 'exclude'));
  }

  Widget _sample(Map file) {
    final String id = file['id'];
    final role = _rolesById[id] ?? 'exclude';
    final range = file['metadata']['range'];
    final conditions = file['metadata']['conditions'] ?? const {};
    final details = [
      _channelName(file, _channel),
      if (range is List && range.length == 2) '${range.first} – ${range.last} $_axis',
      if (conditions['instrument'] != null) conditions['instrument'],
      if (conditions['path_mm'] != null) '${conditions["path_mm"]} mm',
      if (conditions['laser_nm'] != null) '${conditions["laser_nm"]} nm',
      if (file['sha256'] case final String hash when hash.length >= 10) hash.substring(0, 10),
    ].join(' · ');
    return Padding(key: ValueKey(id), padding: const EdgeInsets.symmetric(vertical: 6),
      child: LayoutBuilder(builder: (context, box) {
        final name = Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text((id == _anchor ? tr('当前 · ', 'Current · ') : '') + file['name'],
              style: Theme.of(context).textTheme.titleSmall),
          Text(details, style: Theme.of(context).textTheme.bodySmall),
        ]);
        final fixed = _fixed[id];
        final controls = fixed != null ? _fixedAssignment(id, fixed)
            : Wrap(spacing: 10, runSpacing: 6, children: [
          _select('role-$id', tr('用途', 'Role'), role,
            {for (final e in _roles.entries)
              if ((e.key != 'exclude' || id != _anchor) &&
                  (!_locked || const {'exclude', 'qc', 'unknown'}.contains(e.key)))
                e.key: tr(e.value.$1, e.value.$2)},
            (v) {
              _rolesById[id] = v;
              if (v == 'unknown' || v == 'exclude') _values.remove(id);
            }, width: 136),
          if (role != 'exclude')
            _field('group-$id', tr('材料组', 'Material group'), width: 150, source: _groups, id: id),
          if (role != 'exclude' && role != 'unknown')
            _field('value-$id', _fields['unit']!, width: 120, source: _values, id: id),
        ]);
        if (box.maxWidth < 700) {
          return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [name, controls]);
        }
        return Row(children: [Expanded(child: name), const SizedBox(width: 12),
          SizedBox(width: 430, child: controls)]);
      }));
  }

  Widget _samples() {
    final choice = _choice;
    final shown = _input.arrange(_files, (a) => a['id'] == _anchor ||
        '${a["name"]} ${_groups[a["id"]] ?? ""}'.toLowerCase().contains(_filter));
    final count = choice.selected.length;
    return ModelSamples(
      revision: _input.revision,
      summary: ModelAssignments(choice: choice, locate: _locate),
      files: ListView.builder(key: _input.revision == 0 ? ValueKey('pls-list-$_filter')
                  : ValueKey(('pls', _filter, _input.revision)),
        itemCount: shown.length + 1,
        itemBuilder: (_, i) => i == 0 ? Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          if (_imported != null)
            Text(tr('已锁定标定与测试集。质控和未知样须使用本批新测光谱。请填写材料组及质控标称浓度。',
                'Reference sets are locked. Use fresh QC and unknown spectra. Enter material groups and QC concentrations.'))
          else if (widget.locked)
            Text(tr('标定和测试集已锁定。请选本批新测质控和待预测样品。历史质控已排除，旧未知样可按需勾选。',
                'Calibration and test sets are locked. Select fresh QC and samples. Prior unknowns are optional.'))
          else if (widget.parent != null)
            Text(tr('此操作将重新拟合。使用原标定组测新样品时，请移除历史质控并选本批新测质控。',
                'This will refit the model. For new samples, replace the previous QC with fresh measurements.'))
          else Text(tr('同一材料的重复测量填写相同组名、用途和浓度。标定至少需要 4 个独立材料组、3 个浓度。',
              'Replicates share a group, role and concentration. Calibrate with at least 4 groups across 3 concentrations.')),
          Text(tr('独立测试须含至少两个浓度。测试误差超限、质控缺失或未通过、超范围或光谱漂移时，不报告相应未知样浓度。',
              'Use at least two independent test levels. Predictions are withheld for failed or missing checks, extrapolation or spectral drift.')),
          const Divider(),
        ]) : _sample(shown[i - 1])),
      filter: Row(children: [
        Expanded(child: TextField(key: const ValueKey('model-filter'), controller: _input.filter,decoration: InputDecoration(
          prefixIcon: const Icon(Icons.search), hintText: tr('筛选文件或材料组', 'Filter by file or group'), isDense: true),
          onChanged: (v) => setState(() { _input.pinned = null; _filter = v.trim().toLowerCase(); }))),
        const SizedBox(width: 10), Text(tr('已选 $count / 100', 'Selected $count / 100')),
      ]),
      confirm: CheckboxListTile(contentPadding: EdgeInsets.zero, controlAffinity: ListTileControlAffinity.leading,
        dense: true, value: _confirmed,
        title: Text(tr('已核对信号、光程及测量条件，确认材料组独立，重复测量未跨用途。',
            'I checked signal, path length and acquisition conditions. Replicates stay within one group and role.')),
        onChanged: (v) => setState(() { _confirmed = v == true; _error = null; })),
    );
  }

  Widget _review() {
    final data = _preview!;
    return ListView(children: [
      SelectableText(data['summary'].toString(), style: Theme.of(context).textTheme.titleMedium),
      for (final warning in data['warnings'] ?? const [])
        SelectableText(warning.toString(), style: TextStyle(color: Theme.of(context).colorScheme.error)),
      const SizedBox(height: 10),
      PlsResults(data: data, english: widget.english),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final labels = [tr('方法', 'Method'), tr('材料分组', 'Material groups'), tr('验证结果', 'Validation')];
    final actions = [tr('分配样品', 'Assign samples'), tr('计算预览', 'Preview'), tr('保存版本', 'Save version')];
    final theme = Theme.of(context);
    return PopScope(canPop: !_busy, child: Dialog(insetPadding: const EdgeInsets.all(14),
      child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 960, maxHeight: 730),
        child: Padding(padding: const EdgeInsets.all(18), child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Row(children: [
              Icon(Icons.scatter_plot_outlined, color: theme.colorScheme.primary),
              const SizedBox(width: 10),
              Expanded(child: Text(_imported != null ? tr('从文件重建 PLS1 模型 · 实验性', 'Rebuild PLS1 from file · Experimental')
                  : widget.locked ? tr('沿用已保存模型预测 · 实验性', 'Predict with saved model · Experimental')
                  : tr('PLS1 多变量定量 · 实验性', 'PLS1 calibration · Experimental'),
                  style: theme.textTheme.titleLarge)),
              IconButton(onPressed: _busy ? null : () => Navigator.pop(context),
                  icon: const Icon(Icons.close), tooltip: tr('取消', 'Cancel')),
            ]),
            Text(widget.asset['name'], maxLines: 1, overflow: TextOverflow.ellipsis),
            const SizedBox(height: 10),
            Wrap(spacing: 16, children: [
              for (final e in labels.indexed)
                Text('${e.$1 + 1}  ${e.$2}', style: theme.textTheme.titleSmall?.copyWith(
                  color: _page == e.$1 ? theme.colorScheme.primary : theme.colorScheme.onSurfaceVariant)),
            ]),
            const SizedBox(height: 8),
            LinearProgressIndicator(value: _busy ? null : (_page + 1) / 3),
            const SizedBox(height: 12),
            Expanded(child: AbsorbPointer(absorbing: _busy, child: switch (_page) {
              0 => _settings(), 1 => _samples(), _ => _review(),
            })),
            if (_error != null) ConstrainedBox(constraints: const BoxConstraints(maxHeight: 64),
              child: SingleChildScrollView(child: SelectableText(_error!, style: TextStyle(color: theme.colorScheme.error)))),
            const SizedBox(height: 8),
            Wrap(alignment: WrapAlignment.end, spacing: 10, children: [
              if (_page == 0 && widget.parent == null)
                OutlinedButton.icon(key: const ValueKey('pls-transfer'),
                  onPressed: _busy ? null : (_imported == null ? _importModel : _exitImport),
                  icon: Icon(_imported == null ? Icons.file_open_outlined : Icons.undo),
                  label: Text(_imported == null
                      ? tr('导入 pls-model.json（≤ 8 MiB）', 'Import pls-model.json (≤ 8 MiB)')
                      : tr('退出导入，返回新建', 'Leave import and restore draft'))),
              TextButton(onPressed: _busy ? null : () {
                if (_page == 0) { Navigator.pop(context); return; }
                setState(() { _page--; _error = null; _filter = ''; _input.filter.clear(); });
              }, child: Text(_page == 0 ? tr('取消', 'Cancel') : tr('上一步', 'Back'))),
              FilledButton.icon(key: const ValueKey('pls-next'), onPressed: _busy ? null : _next,
                icon: Icon(_page == 2 ? Icons.save_outlined : Icons.arrow_forward), label: Text(actions[_page])),
            ]),
          ],
        )),
      )));
  }
}

Object? _display(dynamic value) => value is double ? value.toStringAsPrecision(6) : value;

class PlsResults extends StatelessWidget {
  const PlsResults({super.key, required this.data, required this.english});
  final Map data;
  final bool english;

  @override
  Widget build(BuildContext context) {
    String tr(String zh, String en) => english ? en : zh;
    final model = data[plsOp] as Map;
    final metrics = data['metrics'] as Map;
    final unit = model['unit'];
    final range = model['range'];
    final source = model['reconstruction'];
    final calibration = model['source'];
    final labels = {
      'n': tr('标定谱数', 'Spectra'), 'groups': tr('标定组数', 'Groups'),
      'components': tr('潜变量数', 'Components'), 'folds': tr('折数', 'Folds'),
      'r2': 'R²', 'q2': 'Q²', 'rmsec': 'RMSEC', 'rmsecv': 'RMSECV', 'rmsep': 'RMSEP',
      'bias': tr('偏差', 'Bias')
    };
    final columns = {
      'name': tr('样品', 'Sample'), 'group': tr('材料组', 'Group'), 'role': tr('用途', 'Role'),
      'status': tr('状态', 'Status'), 'predicted': tr('反算 ($unit)', 'Estimate ($unit)'),
      'reference': tr('标称 ($unit)', 'Reference ($unit)'), 'residual': tr('残差', 'Residual'),
      'cv_predicted': tr('交叉验证预测', 'CV prediction'), 'fold': tr('验证折', 'Fold'),
      'recovery_pct': tr('回收率 (%)', 'Recovery (%)'), 'distance': tr('光谱距离', 'Spectral distance'),
    };
    String status(dynamic s) => switch (s) {
      'pass' => tr('通过', 'Passed'), 'fail' => tr('未通过', 'Failed'), _ => tr('缺少数据', 'Missing'),
    };
    Object? entry(Map row, String key) {
      final role = _roles[row['role']];
      if (key == 'role' && role != null) return tr(role.$1, role.$2);
      return _display(row[key]);
    }
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text('${tr("独立测试", "Independent test")} · ${status(model["test_status"])}     '
           '${tr("质控", "QC")} · ${status(model["qc_status"])}',
           style: Theme.of(context).textTheme.titleSmall),
      if (range is List && range.length == 2)
        SelectableText('${tr("标定范围", "Calibration range")}   ${range.first} – ${range.last} $unit'),
      SelectableText([for (final e in labels.entries)
        '${e.value} ${_display(metrics[e.key]) ?? "—"}'].join('  ·  ')),
      RecordTable(rows: [
        for (final row in data['rows'] ?? const [])
          {for (final e in columns.entries) e.value: entry(row, e.key)}
      ]),
      if (calibration is Map)
        SelectableText('${tr("沿用标定 · 来源结果", "Saved calibration · source result")} '
            '${calibration["result"]} · v${calibration["version"]}'),
      if (source is Map) ...[
        SelectableText('${tr("本地重建 · 来源结果", "Local reconstruction · source result")} '
            '${source["result"]} · v${source["version"]}'),
        SelectableText('${tr("来源文件", "Source file")} SHA-256  ${source["sha256"]}',
            style: Theme.of(context).textTheme.bodySmall),
      ],
      SelectableText('Model SHA-256  ${model["model_sha256"]}', style: Theme.of(context).textTheme.bodySmall),
    ]);
  }
}

class DriftDialog extends StatefulWidget {
  const DriftDialog({super.key, required this.api, required this.record, required this.english});
  final Api api;
  final Map record;
  final bool english;
  @override
  State<DriftDialog> createState() => _DriftDialogState();
}

class _DriftDialogState extends State<DriftDialog> {
  static const _path = '/api/desktop/spectroscopy/drift';
  late final Future<dynamic> _request = widget.api.postJson(_path,
    {'project': widget.record['project'], 'result': widget.record['id']});
  bool _exporting = false;
  String? _saved, _error;

  Future<void> _export(Map data) async {
    if (_exporting || (data['rows'] as List).isEmpty) return;
    setState(() { _exporting = true; _saved = null; _error = null; });
    try {
      final result = await widget.api.postJson(_path, {
        'project': widget.record['project'], 'result': widget.record['id'],
        'export': true, 'history_sha256': data['history_sha256'],
      });
      if (!mounted) return;
      setState(() { _saved = result['path'] as String; _exporting = false; });
    } catch (e) {
      if (mounted) setState(() { _error = e.toString(); _exporting = false; });
    }
  }

  @override
  Widget build(BuildContext context) {
    String tr(String zh, String en) => widget.english ? en : zh;
    final unit = widget.record['params']['unit'];
    final columns = {
      'created': tr('保存时间', 'Saved'), 'version': tr('版本', 'Version'),
      'name': tr('质控样', 'QC sample'), 'reference': tr('标称 ($unit)', 'Reference ($unit)'),
      'predicted': tr('反算 ($unit)', 'Estimate ($unit)'),
      'recovery_pct': tr('回收率 (%)', 'Recovery (%)'),
      'delta_pct': tr('较同浓度首次有效值 (百分点)', 'From first valid QC at this level (pp)'),
      'tolerance_pct': tr('容差 ± %', 'Tolerance ± %'), 'status': tr('状态', 'Status'),
    };
    return AlertDialog(
      title: Text(tr('同一模型 · 质控漂移', 'QC drift for this model')),
      content: SizedBox(width: 860, height: 510, child: FutureBuilder<dynamic>(
        future: _request, builder: (context, snapshot) {
          if (snapshot.hasError) return SelectableText('${snapshot.error}');
          if (!snapshot.hasData) return const Center(child: CircularProgressIndicator());
          final data = snapshot.data as Map;
          return ListView(children: [
            SelectableText(data['summary'].toString()),
            for (final warning in data['warnings'] ?? const [])
              SelectableText(warning.toString(), style: TextStyle(color: Theme.of(context).colorScheme.error)),
            if (data['rows'] is List && (data['rows'] as List).isNotEmpty)
              Align(alignment: Alignment.centerLeft, child: OutlinedButton.icon(
                onPressed: _exporting || data['history_sha256'] == null ? null : () => _export(data),
                icon: const Icon(Icons.download_outlined),
                label: Text(_exporting ? tr('正在保存…', 'Saving…') : tr('导出全部质控记录 CSV', 'Export all QC records as CSV')))),
            if (_saved != null) SelectableText('${tr("已保存", "Saved")} · $_saved'),
            if (_error != null) SelectableText(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
            _RecoveryPlot(rows: data['rows'] ?? const [], unit: unit, english: widget.english),
            RecordTable(rows: [for (final row in data['rows'] ?? const [])
              {for (final e in columns.entries) e.value: _display(row[e.key])}]),
            SelectableText('Model SHA-256  ${data["model_sha256"]}', style: Theme.of(context).textTheme.bodySmall),
          ]);
        })),
      actions: [TextButton(onPressed: _exporting ? null : () => Navigator.pop(context), child: Text(tr('关闭', 'Close')))],
    );
  }
}

/// Keep separate QC levels apart. The service returns records in save order,
/// not necessarily in acquisition order or at equally spaced times.
class _RecoveryPlot extends StatefulWidget {
  const _RecoveryPlot({required this.rows, required this.unit, required this.english});
  final List rows;
  final String unit;
  final bool english;
  @override
  State<_RecoveryPlot> createState() => _RecoveryPlotState();
}

class _RecoveryPlotState extends State<_RecoveryPlot> {
  num? _level;
  int? _selected;

  @override
  Widget build(BuildContext context) {
    String tr(String zh, String en) => widget.english ? en : zh;
    final references = widget.rows.map((r) => r['reference']).whereType<num>().toSet().toList()..sort();
    if (references.isEmpty) return const SizedBox.shrink();
    final level = _level ?? references.first;
    final rows = widget.rows.whereType<Map>().where((r) => r['reference'] == level).toList();
    final index = _selected ?? rows.length - 1;
    final current = rows[index];
    final colors = Theme.of(context).colorScheme;
    double span = 1;
    for (final row in rows) {
      final recovery = row['recovery_pct'];
      final tolerance = row['tolerance_pct'];
      if (recovery is num) span = math.max(span, (recovery.toDouble() - 100).abs());
      if (tolerance is num) span = math.max(span, tolerance.toDouble());
    }
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Wrap(spacing: 10, crossAxisAlignment: WrapCrossAlignment.center, children: [
        Text(tr('按标称浓度查看回收率', 'Recovery by QC level')),
        DropdownButton<num>(value: level,
          items: [for (final ref in references)
            DropdownMenuItem(value: ref, child: Text('$ref ${widget.unit}'))],
          onChanged: (v) => setState(() { _level = v; _selected = null; })),
      ]),
      Text(tr('横轴按结果保存顺序排列，短线标出各次容差。点选查看记录。',
          'Save order with individual tolerance marks. Select a point to inspect it.')),
      Row(children: [
        SizedBox(height: 148, child: Column(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
          Text('${_display(100 + span)}%'), const Text('100%'), Text('${_display(100 - span)}%'),
        ])),
        Expanded(child: LayoutBuilder(builder: (context, box) => GestureDetector(
          behavior: HitTestBehavior.opaque,
          onTapDown: (event) {
            final fraction = (event.localPosition.dx - 8) / math.max(1.0, box.maxWidth - 16);
            setState(() => _selected = (fraction.clamp(0, 1) * (rows.length - 1)).round());
          },
          child: CustomPaint(size: Size(box.maxWidth, 148),
            painter: _RecoveryPainter(rows, colors, span, index)),
        ))),
      ]),
      Row(children: [
        IconButton(tooltip: tr('上一条', 'Previous'),
          onPressed: index > 0 ? () => setState(() => _selected = index - 1) : null,
          icon: const Icon(Icons.chevron_left)),
        Expanded(child: SelectableText('${index+1}/${rows.length} · ${current["created"]} · v${current["version"]}'
          ' · ${current["name"]} · ${current["recovery_pct"] == null ? "—" : "${_display(current["recovery_pct"])}%"} · ${current["status"]}')),
        IconButton(tooltip: tr('下一条', 'Next'),
          onPressed: index + 1 < rows.length ? () => setState(() => _selected = index + 1) : null,
          icon: const Icon(Icons.chevron_right)),
      ]),
    ]);
  }
}

class _RecoveryPainter extends CustomPainter {
  _RecoveryPainter(this.rows, this.colors, this.span, this.index);
  final List<Map> rows;
  final ColorScheme colors;
  final double span;
  final int index;

  @override
  void paint(Canvas canvas, Size size) {
    final mid = size.height / 2;
    final pen = Paint()..color = colors.outlineVariant..strokeWidth = 1.5;
    canvas.drawLine(Offset(0, mid), Offset(size.width, mid), pen);
    Offset? previous;
    for (int i = 0; i < rows.length; i++) {
      final x = rows.length == 1 ? size.width / 2 : 8 + (size.width - 16) * i / (rows.length - 1);
      final response = rows[i]['recovery_pct'];
      final tolerance = rows[i]['tolerance_pct'];
      if (i == index) {
        canvas.drawLine(Offset(x, 0), Offset(x, size.height), pen..color = colors.outline);
      }
      if (tolerance is num) {
        final edge = tolerance / span * (mid - 9);
        for (final y in [mid - edge, mid + edge]) {
          canvas.drawLine(Offset(x - 5, y), Offset(x + 5, y), pen..color = colors.outline);
        }
      }
      if (response is! num) {
        previous = null;
        continue;
      }
      final point = Offset(x, mid - (response - 100) / span * (mid - 9));
      if (previous != null) canvas.drawLine(previous, point, pen..color = colors.primary);
      final failed = tolerance is num && (response - 100).abs() > tolerance;
      canvas.drawCircle(point, i == index ? 5 : 3, pen..color = failed ? colors.error : colors.primary);
      previous = point;
    }
  }

  @override
  bool shouldRepaint(_RecoveryPainter old) =>
      rows != old.rows || index != old.index || colors != old.colors || span != old.span;
}
