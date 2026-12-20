import 'package:flutter/material.dart';

import '../api.dart';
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
      this.parent});
  final Api api;
  final String project;
  final Map asset;
  final List assets;
  final bool english;
  final Map? parent;
  @override
  State<QuantitationDialog> createState() => _QuantitationDialogState();
}

class _QuantitationDialogState extends State<QuantitationDialog> {
  final Map<String, String> _fields = {};
  final Map<String, String> _role = {};
  final Map<String, String> _concentration = {};
  late final List<Map> _files;
  late int _channel;
  String _filter = '';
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
    final Map previous = widget.parent?['params'] ?? const {};
    for (final key in ['analyte', 'unit', 'lo', 'hi', 'tolerance_pct']) {
      _fields[key] =
          previous[key]?.toString() ?? (key == 'tolerance_pct' ? '10' : '');
    }
    _channel = previous['channel'] ?? 0;
    _signal = previous['signal'];
    _feature = previous['feature'] ?? 'height';
    _baseline = previous['baseline'] ?? 'linear';
    _role[_anchor] = 'unknown';
    for (final item in previous['samples'] ?? const []) {
      _role[item['asset']] = item['role'];
      if (item['concentration'] != null) {
        _concentration[item['asset']] = item['concentration'].toString();
      }
    }
  }

  void _edit(VoidCallback update) {
    setState(() {
      update();
      _error = null;
      _confirmed = false;
      _preview = null;
      _reviewed = null;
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
    final samples = <Map<String, dynamic>>[];
    final levels = <double>{};
    for (final a in _files) {
      final id = a['id'], role = _role[id] ?? 'exclude';
      if (role == 'exclude') continue;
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
    if (levels.length < 3)
      throw FormatException(tr('至少需要 3 个不同的标准浓度。',
          'Use at least three distinct standard concentrations.'));
    if (samples.length > 100)
      throw FormatException(tr('最多可选 100 份文件。', 'Select at most 100 files.'));
    if (!_confirmed)
      throw FormatException(tr('请先核对信号、光程和测量条件。',
          'Confirm signal, path length and acquisition settings.'));
    return {..._method(), 'samples': samples, 'confirmed': true};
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
            'asset': _anchor,
            'options': options,
            if (save) 'operation': quantitationOp,
            if (save && widget.parent != null) 'parent': widget.parent!['id']
          }) as Map<String, dynamic>;
      if (!mounted) return;
      if (save) {
        Navigator.pop(context, reply);
      } else {
        setState(() {
          _preview = reply;
          _reviewed = options;
          _step = 2;
          _busy = false;
        });
      }
    } catch (e) {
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
          initialValue: _fields[id],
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
    return [channels[i], if (signal != null && signal != '') signal]
        .join(' · ');
  }

  Widget _settings() {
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
        Text(tr('当前谱范围', 'Current spectrum') +
            '  ${range[0]} – ${range[1]} $_axis'),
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
      _channelName(a, _channel),
      if (range is List && range.length == 2)
        '${range[0]} – ${range[1]} $_axis',
      if (conditions['path_mm'] != null) '${conditions['path_mm']} mm',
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
          final rolePicker = _select('role-$id', tr('用途', 'Role'), role, {
            for (final e in _roles.entries)
              if (id != _anchor || e.key != 'exclude')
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
    final shown = _files
        .where((s) =>
            s['id'] == _anchor ||
            s['name'].toString().toLowerCase().contains(_filter))
        .toList();
    final count = _role.values.where((v) => v != 'exclude').length;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Expanded(
          child: ListView.builder(
              key: ValueKey('quant-files-$_filter'),
              itemCount: shown.length + 1,
              itemBuilder: (_, i) => i == 0
                  ? Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                          Text(tr('至少 3 个标准浓度。空白取平均响应后扣除，质控浓度须在标定范围内。',
                              'Use at least 3 standard levels. The mean blank is subtracted. QC must fall within the calibration range.')),
                          Text(tr('缺少合格质控样或超出范围时，未知样不报告定量值。',
                              'Unknowns require passing QC and must be in range.')),
                          const Divider()
                        ])
                  : _sample(shown[i - 1]))),
      Row(children: [
        Expanded(
            child: TextField(
                decoration: InputDecoration(
                    prefixIcon: const Icon(Icons.search),
                    hintText:
                        tr('筛选同类原谱，保留已选', 'Filter files, keep selections'),
                    isDense: true),
                onChanged: (v) =>
                    setState(() => _filter = v.trim().toLowerCase()))),
        const SizedBox(width: 12),
        Text(tr('已选 $count / 100', 'Selected $count / 100')),
      ]),
      CheckboxListTile(
          key: const ValueKey('quant-confirm'),
          contentPadding: EdgeInsets.zero,
          controlAffinity: ListTileControlAffinity.leading,
          dense: true,
          title: Text(tr('已核对所有入选文件的信号、通道、光程及测量条件一致。',
              'I checked that all selected files have matching signals, channels, path lengths and acquisition settings.')),
          value: _confirmed,
          onChanged: (v) => setState(() {
                _confirmed = v == true;
                _error = null;
              })),
    ]);
  }

  Widget _review() {
    final data = _preview!;
    return ListView(children: [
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
                constraints:
                    const BoxConstraints(maxWidth: 820, maxHeight: 690),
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
                                    tr('光谱定量 · 实验性',
                                        'Spectral quantitation · Experimental'),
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
                                              _filter = '';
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
      'uncertainty': tr('不确定度 ($unit)', 'Uncertainty ($unit)'),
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
      if (range is List && range.length == 2)
        SelectableText(tr('标定范围', 'Calibration range') +
            '  ${range[0]} – ${range[1]} $unit'
                '   ·   ' +
            tr('空白均值', 'Mean blank') +
            '  ${method["blank_count"] == 0 ? "—" : display("", method["blank_mean"])} $responseUnit'),
      SelectableText([
        for (final item in metricLabels.entries)
          if (metrics.containsKey(item.key))
            '${item.value} ${display(item.key, metrics[item.key])}'
      ].join('  ·  ')),
      RecordTable(rows: [
        for (final row in data['rows'] ?? const [])
          {for (final e in columns.entries) e.value: display(e.key, row[e.key])}
      ]),
      if (method['model_sha256'] case final String hash)
        SelectableText(tr('模型 SHA-256', 'Model SHA-256') + '  $hash',
            style: Theme.of(context).textTheme.bodySmall),
    ]);
  }
}
