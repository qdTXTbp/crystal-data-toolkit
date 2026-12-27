import 'package:flutter/material.dart';
import 'tool_drafts.dart';
import 'model_inputs.dart';

import '../api.dart';
import 'calibration_history.dart';
import 'sample_browser.dart';

const quantitationOp = 'quantitation';
const _roles = {
  'exclude': ('不参加', 'Exclude'),
  'standard': ('标准样', 'Standard'),
  'blank': ('空白', 'Blank'),
  'qc': ('质控样', 'QC'),
  'unknown': ('未知样', 'Unknown'),
};
const _signals = {
  'absorbance': ('吸光度', 'Absorbance'),
  'counts': ('计数', 'Counts'),
  'intensity': ('强度', 'Intensity'),
  'percent': ('透过率（%）', 'Transmittance (%)'),
  'fraction': ('透过率（0–1）', 'Transmittance (0–1)'),
};

class QuantitationDialog extends StatefulWidget {
  const QuantitationDialog(
      {super.key,
      required this.api,
      required this.project,
      required this.asset,
      required this.assets,
      required this.english,
      this.parent,
      this.recipe,
      this.history = const [],
      this.locked = false}) : assert(!locked || parent != null && recipe == null);
  final Api api;
  final String project;
  final Map asset;
  final List assets;
  final bool english;
  final Map? parent;
  final Map? recipe;
  final List history;
  final bool locked;
  @override
  State<QuantitationDialog> createState() => _QuantitationDialogState();
}

class _QuantitationDialogState extends State<QuantitationDialog> {
  final Map<String, String> _fields = {};
  final Map<String, String> _role = {};
  final Map<String, String> _concentration = {};
  late final List<Map> _files;
  final _fixed = <String, Map>{};
  final _oldQc = <String>{};
  final _oldUnknown = <String>{};
  String? _reviewedAsset;
  late int _channel;
  String _filter = '';
  final _input = ModelInputFocus();
  final _bounds = {
    'lo': TextEditingController(),
    'hi': TextEditingController(),
  };

  @override
  void dispose() {
    for (final field in _bounds.values) {
      field.dispose();
    }
    _input.dispose();
    super.dispose();
  }

  ModelChoice get _choice => ModelChoice(
      english: widget.english, files: _files, roles: _role, levels: _concentration,
      settings: _fields, channel: _channel);

  void _locate(String id, String field) {
    setState(() {
      _input.locate(id, field);
      _error = null;
    });
  }
  String? _signal;
  late String _feature, _baseline;
  bool _busy = false, _confirmed = false;
  int _step = 0;
  String? _error;
  Map? _preview;
  // Save exactly the options the user reviewed, even if defaults change.
  Map<String, dynamic>? _reviewed;

  String tr(String zh, String en) => widget.english ? en : zh;
  String get _anchor => widget.asset['id'];
  String get _axis => widget.asset['kind'] == 'uvvis' ? 'nm' : 'cm⁻¹';
  List get _channels => widget.asset['metadata']?['channels'] ?? const [];

  @override
  void initState() {
    super.initState();
    _files = [
      widget.asset,
      ...widget.assets
          .whereType<Map>()
          .where((a) => a['kind'] == widget.asset['kind'] && a['id'] != _anchor)
    ];
    final Map previous = widget.recipe ?? widget.parent?['params'] ?? const {};
    for (final key in ['analyte', 'unit', 'lo', 'hi', 'tolerance_pct']) {
      _fields[key] =
          previous[key]?.toString() ?? (key == 'tolerance_pct' ? '10' : '');
    }
    _channel = previous['channel'] ?? 0;
    _signal = previous['signal'];
    _feature = previous['feature'] ?? 'height';
    _baseline = previous['baseline'] ?? 'linear';
    if (widget.locked) {
      _priorAssignments();
    } else {
      _role[_anchor] = 'unknown';
    }
    for (final item in widget.parent?['params']?['samples'] ?? const []) {
      if (widget.locked) {
        if (!const {'blank', 'standard'}.contains(item['role'])) continue;
        _fixed[item['asset']] = item;
      }
      _role[item['asset']] = item['role'];
      if (item['concentration'] != null) {
        _concentration[item['asset']] = item['concentration'].toString();
      }
    }
    final draft=ToolDraftScope.restore(context,'quant');
    if(draft!=null){
      if(!widget.locked&&widget.recipe==null){
        _fields.addAll((draft['fields'] as Map).cast<String,String>());
        _channel=draft['channel']; _signal=draft['signal'];
        _feature=draft['feature']; _baseline=draft['baseline'];
      }
      for(final file in _files){
        final id=file['id'];
        if(_fixed.containsKey(id)||draft['hashes'][id]!=file['sha256'])continue;
        if(draft['roles'][id]!=null)_role[id]=draft['roles'][id];
        if(draft['levels'][id]!=null)_concentration[id]=draft['levels'][id];
      }
    }
    for (final entry in _bounds.entries) {
      entry.value.text = _fields[entry.key]!;
    }
  }

  void _priorAssignments() {
    for (final row in calibrationAssignments(quantitationOp, widget.parent!, widget.history)) {
      if (row['role'] == 'qc') _oldQc.add(row['asset']);
      if (row['role'] == 'unknown') _oldUnknown.add(row['asset']);
    }
  }

  void _edit(VoidCallback update) {
    setState(() {
      update();
      _error = null;
      _confirmed = false;
      _preview = null;
      _reviewed = null;
      _reviewedAsset = null;
    });
    ToolDraftScope.read(context)?.onChanged({
      'tool':'quant','version':1,'fields':Map.of(_fields),'roles':Map.of(_role),
      'levels':Map.of(_concentration),'signal':_signal,'channel':_channel,
      'feature':_feature,'baseline':_baseline,
      'hashes':{for(final f in _files)f['id']:f['sha256']}
    });
  }

  double _number(String? value, String label) {
    final number = double.tryParse(value?.trim() ?? '');
    if (number == null || !number.isFinite) {
      throw FormatException(
          tr('请输入有效数值 · $label', 'Enter a finite number · $label'));
    }
    return number;
  }

  Map<String, dynamic> _method() {
    if (widget.recipe case final Map recipe) {
      if (recipe['asset'] != _anchor || recipe['technique'] != widget.asset['kind'] ||
          recipe['method_result'] is! String || _channel < 0 || _channel >= _channels.length) {
        throw FormatException(tr('方法、原件或通道不匹配，请核对方法档案。',
            'Method, spectrum or channel mismatch. Check the archived method.'));
      }
      return {
        for (final key in const ['method_result', 'analyte', 'unit', 'signal', 'channel',
          'lo', 'hi', 'feature', 'baseline', 'tolerance_pct'])
          key: recipe[key],
      };
    }
    if (widget.locked) {
      final source = widget.parent!;
      final params = source['params'];
      final ids = _files.map((f) => f['id']).toSet();
      if (source['asset'] != _anchor || !_fixed.keys.every(ids.contains) ||
          !_fixed.values.any((r) => r['role'] == 'standard')) {
        throw FormatException(tr('来源原件或标定样品不完整，请重新打开标定结果。',
            'Source or calibration files missing. Reopen the saved calibration.'));
      }
      return {
        'source_result': source['id'],
        for (final key in const ['analyte', 'unit', 'signal', 'channel', 'lo', 'hi',
          'feature', 'baseline', 'tolerance_pct'])
          key: params[key],
      };
    }
    final analyte = _fields['analyte']!.trim(), unit = _fields['unit']!.trim();
    if (analyte.isEmpty || unit.isEmpty || _signal == null) {
      throw FormatException(tr('请填写待测物、浓度单位并选择输入信号。',
          'Enter the analyte, concentration unit and input signal.'));
    }
    final lo = _number(_fields['lo'], tr('下限', 'Lower limit'));
    final hi = _number(_fields['hi'], tr('上限', 'Upper limit'));
    final tolerance =
        _number(_fields['tolerance_pct'], tr('质控容差', 'QC tolerance'));
    if (lo >= hi)
      throw FormatException(tr(
          '区间下限须小于上限。', 'The lower limit must be less than the upper limit.'));
    if (tolerance <= 0 || tolerance > 100)
      throw FormatException(tr('质控容差必须大于 0 且不超过 100%。',
          'QC tolerance must be over 0 and at most 100%.'));
    return {
      'analyte': analyte,
      'unit': unit,
      'signal': _signal,
      'channel': _channel,
      'lo': lo,
      'hi': hi,
      'feature': _feature,
      'baseline': _baseline,
      'tolerance_pct': tolerance
    };
  }

  Map<String, dynamic> _options() {
    final samples = <Map<String, dynamic>>[
      for (final item in _fixed.values) Map<String, dynamic>.from(item)
    ];
    final levels = <double>{
      for (final item in _fixed.values)
        if (item['role'] == 'standard') (item['concentration'] as num).toDouble()
    };
    for (final a in _files) {
      final id = a['id'], role = _role[id] ?? 'exclude';
      if (role == 'exclude' || _fixed.containsKey(id)) continue;
      if (widget.locked && (_oldQc.contains(id) ||
          role != 'unknown' && (role != 'qc' || _oldUnknown.contains(id)))) {
        throw FormatException(tr('请选择本批质控或未知样，历史未知样不能改作质控。',
            'Choose current QC or unknowns. Prior unknowns cannot become QC.'));
      }
      final channels = a['metadata']?['channels'] as List? ?? const [];
      if (_channel >= channels.length)
        throw FormatException(
            tr('${a["name"]} 缺少所选通道。', 'Missing channel in ${a["name"]}.'));
      double? reference;
      if (role == 'standard' || role == 'qc') {
        reference = _number(_concentration[id], a['name']);
        if (reference < 0 || role == 'qc' && reference == 0) {
          throw FormatException(tr('标准浓度不能为负，质控浓度须为正 · ${a["name"]}',
              'Standards must be nonnegative and QC positive · ${a["name"]}'));
        }
        if (role == 'standard') levels.add(reference);
      }
      samples.add({
        'asset': id,
        'role': role,
        if (reference != null) 'concentration': reference
      });
    }
    if (widget.locked && samples.length == _fixed.length) {
      throw FormatException(tr('请至少选择一份本批质控样或未知样。',
          'Select at least one QC or unknown for this batch.'));
    }
    if (levels.length < 3)
      throw FormatException(tr('至少需要 3 个不同的标准浓度。',
          'Use at least three distinct standard concentrations.'));
    if (widget.recipe case final Map recipe) {
      final sorted = levels.toList()..sort();
      if (sorted.first != recipe['low'] || sorted.last != recipe['high']) {
        throw FormatException(tr('标准浓度范围须与原方法一致。', 'Match both ends of the original calibration range.'));
      }
      if (!samples.any((s) => s['role'] == 'qc')) {
        throw FormatException(tr('重建时请提供独立质控样。', 'Rebuilding requires independent QC.'));
      }
      if (samples.any((s) => s['role'] == 'blank') != (recipe['blank'] == 'mean')) {
        throw FormatException(tr('空白设置与原方法不符。', 'Blank selection must match the archived method.'));
      }
    }
    if (samples.length > 100)
      throw FormatException(tr('最多可选 100 份文件。', 'Select at most 100 files.'));
    if (!_confirmed)
      throw FormatException(tr('请先核对信号、光程和测量条件。',
          'Confirm signal, path length and acquisition settings.'));
    return {..._method(), 'samples': samples, 'confirmed': true};
  }

  String _requestAsset(Map options) {
    if (!widget.locked || (options['samples'] as List).any((s) => s['asset'] == _anchor)) {
      return _anchor;
    }
    return _fixed.values.firstWhere((s) => s['role'] == 'standard')['asset'];
  }

  Future<void> _next() async {
    if (_busy) return;
    FocusScope.of(context).unfocus();
    try {
      if (_step == 0) {
        _method();
        setState(() {
          _step = 1;
          _error = null;
        });
        return;
      }
      final save = _step == 2;
      final options = save ? _reviewed! : _options();
      final asset = save ? _reviewedAsset! : _requestAsset(options);
      setState(() {
        _busy = true;
        _error = null;
      });
      final reply = await widget.api.postJson(
          save
              ? '/api/desktop/project/analyze'
              : '/api/desktop/spectroscopy/quantitation',
          {
            'project': widget.project,
            'asset': asset,
            'options': options,
            if (save) 'operation': quantitationOp,
            if (save) 'review_sha256': _preview!['review_sha256'],
            if (save && widget.parent != null && asset == _anchor) 'parent': widget.parent!['id']
          }) as Map<String, dynamic>;
      if (!mounted) return;
      if (save) {
        Navigator.pop(context, reply);
      } else {
        final digest = reply['review_sha256'];
        final model = reply[quantitationOp];
        final expected = widget.parent?['data']?[quantitationOp]?['model_sha256'];
        final recipe = widget.recipe ?? widget.parent?['data']?[quantitationOp]?['reconstruction'];
        if (digest is! String || digest.isEmpty || model is! Map ||
            recipe != null && (model['reconstruction']?['method_result'] != recipe['method_result'] ||
                model['reconstruction']?['sha256'] != recipe['sha256'] ||
                model['reconstruction']?['output_sha256'] != recipe['output_sha256'] ||
                !const {'pass', 'fail'}.contains(model['reconstruction']?['status'])) ||
            widget.locked && (model['source']?['result'] != options['source_result'] ||
                expected != null && model['model_sha256'] != expected)) {
          throw FormatException(tr('标定预览缺少核对信息或来源不符，请重新预览。',
              'Unverified preview or wrong calibration source. Preview again.'));
        }
        setState(() {
          _reviewedAsset = asset;
          _preview = reply;
          _reviewed = options;
          _step = 2;
          _busy = false;
        });
      }
    } catch (e) {
      if (mounted && e is FormatException) {
        if (_step == 0 && !(widget.locked||widget.recipe!=null)) {
          _input.method(_fields, _signal);
        } else if (_step == 1) {
          final issue = _choice.issues.entries.firstOrNull;
          if (issue != null) _locate(issue.key, issue.value.field);
        }
      }
      if (mounted)
        setState(() {
          _busy = false;
          _error = e is FormatException ? e.message : e.toString();
        });
    }
  }

  Widget _field(String id, String label, {String? hint}) => SizedBox(
      width: 215,
      child: TextFormField(
          key: ValueKey('quant-$id'),
          focusNode: _input.field(id),
          controller: _bounds[id],
          initialValue: _bounds.containsKey(id) ? null : _fields[id],
          decoration: InputDecoration(labelText: label, hintText: hint),
          onChanged: (v) => _edit(() => _fields[id] = v)));

  Widget _select<T>(String id, String label, T? value, Map<T, String> choices,
          ValueChanged<T> change,
          {double width = 215}) =>
      SizedBox(
          width: width,
          child: InputDecorator(
              decoration: InputDecoration(labelText: label),
              child: DropdownButtonHideUnderline(
                  child: DropdownButton<T>(
                      key: ValueKey('quant-$id'),
                      focusNode: _input.field(id),
                      isExpanded: true,
                      isDense: true,
                      hint: Text(tr('请选择', 'Choose')),
                      value: value,
                      items: [
                        for (final item in choices.entries)
                          DropdownMenuItem<T>(
                              value: item.key,
                              child: Text(item.value,
                                  overflow: TextOverflow.ellipsis))
                      ],
                      onChanged: (v) {
                        if (v != null) _edit(() => change(v));
                      }))));

  String _channelName(Map asset, int i) {
    final meta = asset['metadata'] as Map;
    final channels = meta['channels'] as List;
    if (i >= channels.length) return tr('无此通道', 'Missing channel');
    final signals = meta['jws']?['signals'] as List? ?? const [];
    final signal = i < signals.length
        ? signals[i]['signal']
        : meta['conditions']?['intensity_unit'];
    final name = channels[i].toString().trim();
    final detail = signal?.toString().trim() ?? '';
    return detail.isEmpty || name == detail ? name : '$name · $detail';
  }

  String _assignmentGuide(Map recipe) {
    final range = '${recipe["low"]} – ${recipe["high"]} ${recipe["unit"]}';
    return [
      tr('至少 3 个标准浓度，最低和最高浓度须为 $range。须有独立质控样。',
          'Use at least 3 standard levels spanning exactly $range and include independent QC.'),
      recipe['blank'] == 'mean'
          ? tr('选择本批空白，扣除其平均响应。', 'Select blanks for this batch. Their mean response will be subtracted.')
          : tr('原方法不扣空白。', 'No blank subtraction.'),
    ].join(' ');
  }

  Widget _lockedMethod() {
    final record = widget.parent;
    final recipe = widget.recipe;
    final model = widget.locked ? record?['data']?[quantitationOp] ?? const {} : const {};
    final version = record?['params']?['provenance']?['version'] ?? '?';
    final signal = _signals[_signal];
    final metrics = widget.locked ? record?['data']?['metrics'] : null;
    final standards = _fixed.values.where((s) => s['role'] == 'standard').length;
    return ListView(children: [
      ListTile(contentPadding: EdgeInsets.zero,
          leading: const Icon(Icons.lock_outline),
          title: Text(['${_fields["analyte"]}', '${_fields["unit"]}', if (widget.locked) 'v$version'].join(' · ')),
          subtitle: Text(recipe != null
              ? tr('锁定参数表中的方法和限值，使用本地标准样重新拟合。此操作不会执行厂商软件。',
                  'Method and limits are locked. Local standards are refitted without running vendor software.')
              : tr('沿用已保存的线性外标。方法、回收率容差、空白和标准样均已锁定，不重新拟合。',
              'Saved linear calibration. Method, QC tolerance, blanks and standards are locked. No refit.'))),
      SelectableText([
        if (widget.locked)
          '${tr("标准样", "Standards")} $standards · ${tr("空白", "Blanks")} ${_fixed.length - standards}',
        if (metrics != null)
          '${tr("斜率", "Slope")} ${metrics["slope"]} · ${tr("截距", "Intercept")} ${metrics["intercept"]} · R² ${metrics["r2"]}',
        if (model['range'] case final List range)
          '${tr("标定范围", "Calibration range")} ${range.join(" – ")} ${_fields["unit"]}',
        '${tr("通道", "Channel")} ${_channel + 1} · ${signal == null ? _signal : tr(signal.$1, signal.$2)}',
        '${_fields["lo"]} – ${_fields["hi"]} $_axis · '
            '${_feature == "height" ? tr("峰高", "Peak height") : tr("积分面积", "Integrated area")} · '
            '${_baseline == "linear" ? tr("两端连线", "Endpoint line") : tr("不扣基线", "No baseline")}',
        '${tr("质控回收率容差", "QC recovery tolerance")} ±${_fields["tolerance_pct"]}%',
        if (model['model_sha256'] != null) 'Model SHA-256  ${model["model_sha256"]}',
      ].join('\n')),
      if (recipe != null)
        _Reconstruction(recipe: recipe, english: widget.english)
      else if (model['reconstruction'] case final Map original)
        _Reconstruction(recipe: original, english: widget.english),
      const Divider(),
      if (recipe != null)
        Text(_assignmentGuide(recipe))
      else Text(tr('下一步选择本批质控和未知样。旧质控不得复用，旧未知样可重新选为未知样。无合格新质控只保存诊断，不报告未知浓度。',
          'Select current QC and unknowns next. Prior QC cannot be reused. Prior unknowns may be selected only as unknowns. Without passing new QC, only diagnostics are saved.')),
    ]);
  }

  Widget _settings() {
    if (widget.locked || widget.recipe != null) return _lockedMethod();
    final range = widget.asset['metadata']?['range'];
    return ListView(key: const PageStorageKey('quant-settings'), children: [
      Text(tr('以同类原谱建立线性标定。核实每份样品的单位、通道和区间。',
          'Use original spectra of the same technique. Check every signal, unit and interval.')),
      const SizedBox(height: 16),
      Wrap(spacing: 14, runSpacing: 14, children: [
        _field('analyte', tr('待测物', 'Analyte'),
            hint: tr('例如总铁', 'e.g. total Fe')),
        _field('unit', tr('浓度单位', 'Concentration unit'), hint: 'mg/L'),
        _field('tolerance_pct', tr('质控回收率容差 ± %', 'QC recovery ± %')),
        _select(
            'channel',
            tr('共同通道', 'Shared channel'),
            _channel,
            {
              for (final i in _channels.indexed)
                i.$1: '${i.$1 + 1} · ${_channelName(widget.asset, i.$1)}'
            },
            (i) => _channel = i),
        _select(
            'signal',
            tr('输入信号', 'Input signal'),
            _signal,
            {
              for (final e in _signals.entries)
                if (widget.asset['kind'] != 'raman' ||
                    const {'counts', 'intensity'}.contains(e.key))
                  e.key: tr(e.value.$1, e.value.$2)
            },
            (v) => _signal = v),
        _select(
            'feature',
            tr('特征', 'Feature'),
            _feature,
            {
              'height': tr('峰高', 'Peak height'),
              'area': tr('积分面积', 'Integrated area')
            },
            (v) => _feature = v),
        _select(
            'baseline',
            tr('基线', 'Baseline'),
            _baseline,
            {'linear': tr('两端连线', 'Endpoint line'), 'none': tr('不扣基线', 'None')},
            (v) => _baseline = v),
        _field('lo', tr('下限 ($_axis)', 'Lower limit ($_axis)')),
        _field('hi', tr('上限 ($_axis)', 'Upper limit ($_axis)')),
      ]),
      const SizedBox(height: 14),
      if (range is List && range.length == 2)
        Wrap(
          spacing: 12,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            Text(tr('当前谱范围', 'Current spectrum') +
                '  ${range[0]} – ${range[1]} $_axis'),
            if (range case [num lo, num hi]
                when lo.isFinite && hi.isFinite && lo < hi)
              TextButton.icon(
                key: const ValueKey('quant-use-range'),
                icon: const Icon(Icons.horizontal_distribute, size: 18),
                label: Text(tr('填入当前谱范围', 'Use current spectrum range')),
                onPressed: () => _edit(() {
                  _bounds['lo']!.text = _fields['lo'] = lo.toString();
                  _bounds['hi']!.text = _fields['hi'] = hi.toString();
                }),
              ),
          ],
        ),
      if (_signal == 'percent' || _signal == 'fraction')
        Text(tr('透过率先转换为吸光度，再提取特征。',
            'Transmittance is converted to absorbance before extraction.')),
      Text(_feature == 'height'
          ? tr('峰高取正向最大值。', 'Height uses the positive maximum.')
          : tr('面积按梯形法积分，保留正负号。', 'Area uses signed trapezoidal integration.')),
      Text(tr('质控容差依据实验方法设定。空白、质控样和未知样均不参加拟合。',
          'Set QC tolerance for this method. Blanks, QC and unknowns are excluded from fitting.')),
    ]);
  }

  Widget _sample(Map a) {
    final String id = a['id'];
    final role = _role[id] ?? 'exclude';
    final range = a['metadata']?['range'];
    final conditions = a['metadata']?['conditions'] ?? const {};
    final info = [
      '${tr("通道", "Channel")} ${_channel + 1} · ${_channelName(a, _channel)}',
      if (range is List && range.length == 2)
        '${range[0]} – ${range[1]} $_axis',
      if (conditions['path_mm'] != null)
        '${tr("光程", "Path")} ${conditions["path_mm"]} mm',
      if (conditions['instrument'] != null) conditions['instrument'],
      if (conditions['integration_s'] != null)
        "${conditions['integration_s']} s",
      if (conditions['laser_nm'] != null) "${conditions['laser_nm']} nm",
      if (conditions['power_mw'] != null) "${conditions['power_mw']} mW",
      if (conditions['polarization'] != null) conditions['polarization'],
      if (a['sha256'] case final String hash when hash.length >= 10)
        hash.substring(0, 10),
    ].join(' · ');
    return Padding(
        key: ValueKey(id),
        padding: const EdgeInsets.symmetric(vertical: 6),
        child: LayoutBuilder(builder: (context, box) {
          final name =
              Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text((id == _anchor ? tr('当前 · ', 'Current · ') : '') + a['name'],
                style: Theme.of(context).textTheme.titleSmall),
            Text(info, style: Theme.of(context).textTheme.bodySmall),
          ]);
          if (_fixed.containsKey(id) || _oldQc.contains(id)) {
            final label = _roles[role]!;
            final assignment = _fixed.containsKey(id)
                ? [tr(label.$1, label.$2), if (role == 'standard') '${_concentration[id]} ${_fields["unit"]}'].join(' · ')
                : tr('历史质控 · 不可复用', 'Prior QC · unavailable');
            return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              name,
              Wrap(spacing: 6, children: [const Icon(Icons.lock_outline, size: 18), Text(assignment)]),
            ]);
          }
          final rolePicker = _select('role-$id', tr('用途', 'Role'), role, {
            for (final e in _roles.entries)
              if (widget.locked
                  ? e.key == 'exclude' || e.key == 'unknown' || e.key == 'qc' && !_oldUnknown.contains(id)
                  : (id != _anchor || e.key != 'exclude') &&
                      (widget.recipe?['blank'] != 'none' || e.key != 'blank'))
                e.key: tr(e.value.$1, e.value.$2)
          }, (v) {
            _role[id] = v;
            _concentration.remove(id);
          }, width: 138);
          final reference = role == 'standard' || role == 'qc'
              ? SizedBox(
                  width: 144,
                  child: TextFormField(
                    key: ValueKey('quant-concentration-$id-$role'),
                    focusNode: _input.field('value-$id'),
                    initialValue: _concentration[id],
                    decoration: InputDecoration(labelText: _fields['unit']),
                    onChanged: (v) => _edit(() => _concentration[id] = v),
                  ))
              : const SizedBox(width: 144);
          if (box.maxWidth < 540) {
            return Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  name,
                  Wrap(
                      spacing: 12,
                      runSpacing: 8,
                      children: [rolePicker, reference])
                ]);
          }
          return Row(children: [
            Expanded(child: name),
            const SizedBox(width: 12),
            rolePicker,
            const SizedBox(width: 12),
            reference
          ]);
        }));
  }

  Widget _samples() {
    final choice = _choice;
    final shown = _input.arrange(_files, (a) => a['id'] == _anchor ||
        '${a["name"]}'.toLowerCase().contains(_filter));
    final count = choice.selected.length;
    return ModelSamples(
      revision: _input.revision,
      summary: ModelAssignments(choice: choice, locate: _locate),
      files: ListView.builder(
              key: _input.revision == 0 ? ValueKey('quant-files-$_filter')
                  : ValueKey(('quant', _filter, _input.revision)),
              itemCount: shown.length + 1,
              itemBuilder: (_, i) => i == 0
                  ? Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                          if (widget.locked)
                            Text(tr('已固定空白和标准样。请选择本批质控或未知样。旧未知样仅可继续作为未知样。',
                                'Blanks and standards are fixed. Add QC or unknowns. Prior unknowns may only stay unknown.'))
                          else if (widget.recipe case final Map recipe)
                            Text(_assignmentGuide(recipe))
                          else Text(tr('至少 3 个不同的标准浓度。空白取平均响应后扣除，质控浓度须在标定范围内。',
                              'Use at least 3 distinct standard levels. The mean blank is subtracted. QC must fall within the calibration range.')),
                          Text(tr('缺少合格质控样或超出范围时，未知样不报告定量值。',
                              'Unknowns require passing QC and must be in range.')),
                          const Divider()
                        ])
                  : _sample(shown[i - 1])),
      filter: Row(children: [
        Expanded(
            child: TextField(key: const ValueKey('model-filter'), controller: _input.filter,
                decoration: InputDecoration(
                    prefixIcon: const Icon(Icons.search),
                    hintText:
                        tr('筛选同类原谱，保留已选', 'Filter files, keep selections'),
                    isDense: true),
                onChanged: (v) =>
                    setState(() { _input.pinned = null; _filter = v.trim().toLowerCase(); }))),
        const SizedBox(width: 12),
        Text(tr('已选 $count / 100', 'Selected $count / 100')),
      ]),
      confirm: CheckboxListTile(
          key: const ValueKey('quant-confirm'),
          contentPadding: EdgeInsets.zero,
          controlAffinity: ListTileControlAffinity.leading,
          dense: true,
          title: Text(widget.recipe != null
              ? tr('已核对原方法、容差、样品用途、浓度与单位，确认所有信号、通道、光程及测量条件可比。',
                  'I checked the method, limits, roles, concentrations and units. Signals, channels, path lengths and acquisition settings are comparable.')
              : tr('已核对所有入选文件的信号、通道、光程及测量条件一致。',
              'I checked that all selected files have matching signals, channels, path lengths and acquisition settings.')),
          value: _confirmed,
          onChanged: (v) => setState(() {
                _confirmed = v == true;
                _error = null;
              })),
    );
  }

  Widget _review() {
    final data = _preview!;
    return ListView(children: [
      if (_reviewedAsset != _anchor)
        Text(tr('原归档样品未入选，结果将保存在首个标准样下 · ', 'Original anchor excluded. Saving under the first standard · ') +
            _files.firstWhere((f) => f['id'] == _reviewedAsset)['name'].toString()),
      if (widget.locked && !_role.containsValue('qc'))
        Text(tr('本批未选择新质控。仅保存诊断，未知浓度留空。',
            'No new QC selected. Diagnostics only. Unknown concentrations remain blank.'),
            style: TextStyle(color: Theme.of(context).colorScheme.error)),
      SelectableText(data['summary'].toString(),
          style: Theme.of(context).textTheme.titleMedium),
      const SizedBox(height: 8),
      for (final message in data['warnings'] ?? const [])
        SelectableText(message.toString(),
            style: TextStyle(color: Theme.of(context).colorScheme.error)),
      QuantitationTable(
          data: data, unit: _fields['unit']!, english: widget.english),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final labels = [
      tr('方法', 'Method'),
      tr('样品', 'Samples'),
      tr('结果预览', 'Preview')
    ];
    final action = [
      tr('分配样品', 'Assign samples'),
      tr('计算预览', 'Preview'),
      tr('保存版本', 'Save version')
    ];
    return PopScope(
        canPop: !_busy,
        child: Dialog(
            insetPadding: const EdgeInsets.all(14),
            child: ConstrainedBox(
                constraints: BoxConstraints(
                    maxWidth: _step == 2 ? 1160 : 820, maxHeight: 690),
                child: Padding(
                    padding: const EdgeInsets.all(20),
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          Row(children: [
                            Icon(Icons.science_outlined,
                                color: theme.colorScheme.primary),
                            const SizedBox(width: 10),
                            Expanded(
                                child: Text(
                                    widget.locked ? tr('沿用线性外标预测 · 实验性', 'Predict with saved calibration · Experimental')
                                        : widget.recipe != null
                                            ? tr('重建线性外标 · 实验性', 'Rebuild linear calibration · Experimental')
                                            : tr('光谱定量 · 实验性', 'Spectral quantitation · Experimental'),
                                    style: theme.textTheme.titleLarge)),
                            IconButton(
                                onPressed:
                                    _busy ? null : () => Navigator.pop(context),
                                icon: const Icon(Icons.close),
                                tooltip: tr('取消', 'Cancel')),
                          ]),
                          Text(widget.asset['name'],
                              maxLines: 1, overflow: TextOverflow.ellipsis),
                          const SizedBox(height: 12),
                          Wrap(spacing: 16, children: [
                            for (final item in labels.indexed)
                              Text('${item.$1 + 1}  ${item.$2}',
                                  style: theme.textTheme.titleSmall?.copyWith(
                                      color: _step == item.$1
                                          ? theme.colorScheme.primary
                                          : theme.colorScheme.onSurfaceVariant,
                                      fontWeight: _step == item.$1
                                          ? FontWeight.bold
                                          : FontWeight.normal))
                          ]),
                          const SizedBox(height: 10),
                          LinearProgressIndicator(
                              value: _busy ? null : (_step + 1) / 3),
                          const SizedBox(height: 14),
                          Expanded(
                              child: AbsorbPointer(
                                  absorbing: _busy,
                                  child: switch (_step) {
                                    0 => _settings(),
                                    1 => _samples(),
                                    _ => _review()
                                  })),
                          if (_error != null)
                            ConstrainedBox(
                                constraints:
                                    const BoxConstraints(maxHeight: 65),
                                child: SingleChildScrollView(
                                    child: SelectableText(_error!,
                                        style: TextStyle(
                                            color: theme.colorScheme.error)))),
                          const SizedBox(height: 8),
                          Wrap(
                              alignment: WrapAlignment.end,
                              spacing: 12,
                              runSpacing: 6,
                              children: [
                                TextButton(
                                    onPressed: _busy
                                        ? null
                                        : () {
                                            if (_step == 0) {
                                              Navigator.pop(context);
                                              return;
                                            }
                                            setState(() {
                                              _step--;
                                              _filter = ''; _input.filter.clear();
                                              _error = null;
                                            });
                                          },
                                    child: Text(_step == 0
                                        ? tr('取消', 'Cancel')
                                        : tr('上一步', 'Back'))),
                                FilledButton.icon(
                                    key: const ValueKey('quant-next'),
                                    onPressed: _busy ? null : _next,
                                    icon: Icon(_step == 2
                                        ? Icons.save_outlined
                                        : Icons.arrow_forward),
                                    label: Text(action[_step])),
                              ])
                        ])))));
  }
}

class _Reconstruction extends StatelessWidget {
  const _Reconstruction({required this.recipe, required this.english});
  final Map recipe;
  final bool english;

  @override
  Widget build(BuildContext context) {
    String tr(String zh, String en) => english ? en : zh;
    String value(String key) {
      final v = recipe[key];
      return v is double ? v.toStringAsPrecision(7) : v.toString();
    }
    final theme = Theme.of(context);
    final passed = recipe['status'] == 'pass';
    final unit = recipe['unit'];
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      const SizedBox(height: 8),
      SelectableText('${tr("原方法", "Archived method")} · ${recipe["title"]} · v${recipe["version"]}',
          style: theme.textTheme.titleSmall),
      SelectableText([
        [recipe['filename'], recipe['vendor'], recipe['model'], recipe['software'], recipe['firmware']]
            .where((item) => item != null && item != '').join(' · '),
        '${tr("原斜率", "Original slope")} ${recipe["slope"]} · '
            '${tr("截距", "Intercept")} ${recipe["intercept"]} · '
            '${tr("扣除空白", "Blank offset")} ${recipe["blank_mean"]}',
        '${tr("原范围", "Original range")} ${recipe["low"]} – ${recipe["high"]} $unit · '
            '${tr("浓度差限值", "Concentration difference limit")} ±${recipe["max_delta"]} $unit',
        'SHA-256  ${recipe["sha256"]}',
      ].join('\n')),
      if (recipe['status'] != null) ...[
        SelectableText('${tr("低端差", "Low Δ")} ${value("delta_low")} · '
            '${tr("高端差", "High Δ")} ${value("delta_high")} · '
            '${tr("最大绝对差", "Max |Δ|")} ${value("worst_delta")} $unit'),
        Text(passed
            ? tr('曲线偏差在限值内。定量仍须通过本批质控。', 'Curve differences within limits. Batch QC must also pass.')
            : tr('曲线偏差超限。仅保存诊断，不报告未知样浓度，不能复用。', 'Curve difference exceeds the limit. Diagnostics only. Predictions and reuse are blocked.'),
            style: TextStyle(color: passed ? theme.colorScheme.primary : theme.colorScheme.error)),
      ] else
        Text(tr('按原方法反算本地曲线两个端点的浓度。偏差超限或质控未通过，仅保存诊断。',
            'Check both endpoints of the local curve against the archived equation. Only diagnostics can be saved if the difference exceeds the limit or QC fails.')),
      const SizedBox(height: 8),
    ]);
  }
}

class QuantitationTable extends StatelessWidget {
  const QuantitationTable(
      {super.key,
      required this.data,
      required this.unit,
      required this.english});
  final Map data;
  final String unit;
  final bool english;

  @override
  Widget build(BuildContext context) {
    String tr(String zh, String en) => english ? en : zh;
    final method = data[quantitationOp] as Map? ?? const {};
    final range = method['range'];
    final responseUnit = method['response_unit'] ?? '';
    final metrics = data['metrics'] as Map? ?? const {};
    final columns = {
      'name': tr('样品', 'Sample'),
      'role': tr('用途', 'Role'),
      'status': tr('状态', 'Status'),
      'predicted': tr('反算 ($unit)', 'Estimate ($unit)'),
      'reference': tr('标称 ($unit)', 'Reference ($unit)'),
      'recovery_pct': tr('回收率 (%)', 'Recovery (%)'),
      'uncertainty': method['inverse_stats'] is Map
          ? tr('反算标准误 ($unit)', 'Estimate SE ($unit)')
          : tr('不确定度 ($unit)', 'Uncertainty ($unit)'),
      'response': tr('响应 ($responseUnit)', 'Response ($responseUnit)'),
      'residual': tr('残差 ($responseUnit)', 'Residual ($responseUnit)'),
    };
    Object? display(String field, dynamic value) {
      if (field == 'role' && _roles[value] != null) {
        final role = _roles[value]!;
        return tr(role.$1, role.$2);
      }
      if (value is double) return value.toStringAsPrecision(6);
      return value;
    }

    final metricLabels = {
      'slope': tr('斜率', 'Slope'),
      'intercept': tr('截距', 'Intercept'),
      'r2': 'R²',
      's': tr('残差标准差', 'Residual SD'),
      'n': tr('标准样数', 'Standards'),
      'slope_err': tr('斜率标准误', 'Slope SE'),
      'intercept_err': tr('截距标准误', 'Intercept SE')
    };
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      if (method['reconstruction'] case final Map recipe) ...[
        _Reconstruction(recipe: recipe, english: english),
        if (method['qc_status'] != 'pass')
          Text(tr('本批质控未通过或缺失，无法用此版本预测。', 'QC failed or is missing. Prediction with this version is disabled.'),
              style: TextStyle(color: Theme.of(context).colorScheme.error)),
      ],
      if (method['source'] case final Map source) ...[
        Text(tr('已锁定线性外标 · 来源 v${source["version"]} · 未重新拟合',
            'Locked calibration · Source v${source["version"]} · No refit'),
            style: Theme.of(context).textTheme.titleSmall),
        SelectableText('${tr("来源结果", "Source result")} SHA-256  ${source["output_sha256"]}',
            style: Theme.of(context).textTheme.bodySmall),
      ],
      if (range is List && range.length == 2)
        SelectableText(tr('标定范围', 'Calibration range') +
            '  ${range[0]} – ${range[1]} $unit'
                '   ·   ' +
            tr('空白均值', 'Mean blank') +
            '  ${method["blank_count"] == 0 ? "—" : display("", method["blank_mean"])} $responseUnit'),
      Wrap(spacing: 16, children: [
        for (final item in metricLabels.entries)
          if (metrics.containsKey(item.key))
            SelectableText('${item.value} ${display(item.key, metrics[item.key])}'),
      ]),
      LayoutBuilder(builder: (context, box) {
        final rows = [
          for (final row in data['rows'] ?? const [])
            {for (final key in columns.keys) key: display(key, row[key])},
        ];
        final scale = MediaQuery.textScalerOf(context).scale(14) / 14;
        // Keep each sample beside its residual when the full table cannot fit.
        if (rows.isNotEmpty && box.maxWidth < (english ? 1120 : 1000) * scale) {
          return Column(
            key: const ValueKey('quant-compact-rows'),
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              for (final row in rows) ...[
                const Divider(),
                Wrap(spacing: 12, children: [
                  for (final value in [row['name'], row['role'], row['status']])
                    if (value != null)
                      SelectableText(value.toString(),
                          style: Theme.of(context).textTheme.titleSmall),
                ]),
                Wrap(spacing: 16, children: [
                  for (final field in columns.entries.skip(3))
                    if (row[field.key] != null)
                      SelectableText('${field.value}  ${row[field.key]}'),
                ]),
              ],
            ],
          );
        }
        return RecordTable(rows: [
          for (final row in rows)
            {for (final field in columns.entries) field.value: row[field.key]},
        ]);
      }),
      if (method['model_sha256'] case final String hash)
        SelectableText(tr('模型 SHA-256', 'Model SHA-256') + '  $hash',
            style: Theme.of(context).textTheme.bodySmall),
    ]);
  }
}
