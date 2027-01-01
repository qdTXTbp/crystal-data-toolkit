import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';

import '../api.dart';
import 'gsas_exchange.dart' show parseGsasExcludedRanges, isGsasStdPath, chooseGsasIntervals;
import 'professional_components.dart';

const _route = '/api/desktop/crystallography/gsas/run';
const _jobs = '/api/desktop/jobs';
const _instrument = ['Zero', 'Polariz.', 'U', 'V', 'W', 'X', 'Y', 'Z', 'SH/L'];
const _cellUnits = {
  'length_a': 'a (Å)',
  'length_b': 'b (Å)',
  'length_c': 'c (Å)',
  'angle_alpha': 'α (°)',
  'angle_beta': 'β (°)',
  'angle_gamma': 'γ (°)',
  'volume': 'V (Å³)',
};
const _stages = {
  'background': ('背景', 'Background'),
  'scale': ('分相标度', 'Phase scales'),
  'cell': ('晶胞参数', 'Unit cell'),
  'zero': ('零点偏移', 'Zero offset')
};

class GsasRefinementDialog extends StatefulWidget {
  const GsasRefinementDialog(
      {super.key,
      required this.api,
      required this.project,
      required this.asset,
      required this.assets,
      required this.english,
      this.previous});
  final Api api;
  final String project;
  final Map asset;
  final List assets;
  final Map? previous;
  final bool english;
  @override
  State<GsasRefinementDialog> createState() => _GsasRefinementDialogState();
}

class _GsasRefinementDialogState extends State<GsasRefinementDialog> {
  final selected = <String>{};
  final values = <String, String>{};
  final stages = <String>{'background', 'scale'};
  final scroll = ScrollController();
  Timer? timer;
  Map? state, job, review;
  List<Map> history = [];
  String? error, weights;
  int channel = 0, sigma = 1, revision = 0, generation = 0;
  bool confirmed = false, instrumentChecked = false, busy = false;
  bool previewVisible = false, missingSavedPhases = false;
  final tableController = TransformationController();
  bool get std => isGsasStdPath(widget.asset['name']);
  Map get meta => widget.asset['metadata'] ?? {};
  List get channels => meta['channels'] ?? const ['I'];
  List<Map> get phases => widget.assets
      .whereType<Map>()
      .where((e) => e['kind'] == 'structure')
      .toList();
  bool get running =>
      const {'queued', 'running', 'cancelling'}.contains(job?['status']);
  bool get pending => job?['status'] == 'review';
  bool get ready => state?['ready'] == true;
  Map<String, dynamic> get target =>
      {'project': widget.project, 'asset': widget.asset['id']};
  String t(String cn, String en) => widget.english ? en : cn;
  String _short(Object? value, int length) {
    final text = value?.toString() ?? '—';
    return text.length <= length ? text : text.substring(0, length);
  }

  void _verifyTarget(Map response, {String? id}) {
    if (response['project'] != widget.project ||
        response['asset'] != widget.asset['id'] ||
        (id != null && response['id'] != id)) {
      throw FormatException(t('任务与当前样品或实测谱不一致，请刷新。',
          'This job belongs to another sample or pattern. Refresh.'));
    }
  }

  @override
  void initState() {
    super.initState();
    values['wavelength'] =
        meta['conditions']?['wavelength_angstrom']?.toString() ?? '';
    values['cycles'] = '5';
    values['background_terms'] = '3';
    if (std) weights = 'gsas_std';
    if (widget.previous?['params'] case final Map params) {
      _loadSaved(params);
    }
    _refresh();
  }

  @override
  void dispose() {
    timer?.cancel();
    tableController.dispose();
    scroll.dispose();
    super.dispose();
  }

  void _loadSaved(Map params) {
    final sourceIds = (params['phases'] as List).cast<String>();
    final known = phases.map((p) => p['id']).toSet();
    selected
      ..clear()
      ..addAll(sourceIds.where(known.contains));
    missingSavedPhases = sourceIds.any((id) => !known.contains(id));
    stages
      ..clear()
      ..addAll((params['stages'] as List).cast<String>());
    channel = params['channel'] ?? 0;
    weights = params['weights'];
    sigma = params['sigma_channel'] ?? 1;
    if (channel < 0 || channel >= channels.length) channel = 0;
    if (sigma < 0 || sigma >= channels.length) sigma = 1;
    if (std) {
      weights = 'gsas_std';
    } else if (weights != 'counts' &&
        !(weights == 'sigma' && channels.length > 1)) {
      weights = null;
    }
    for (final key in ['cycles', 'background_terms', 'wavelength']) {
      values[key] = params[key].toString();
    }
    values['ranges'] = [
      for (final pair in params['excluded_ranges'] ?? [])
        (pair as List).join(', ')
    ].join('\n');
    for (final key in _instrument) {
      values[key] = params['instrument'][key].toString();
    }
    confirmed = false;
    instrumentChecked = false;
    revision++;
  }

  void _example() {
    setState(() {
      values.addAll({
        'Zero': '0.036',
        'Polariz.': '0.7',
        'U': '2',
        'V': '-2',
        'W': '5',
        'X': '0.5',
        'Y': '0.4',
        'Z': '0',
        'SH/L': '0.002',
        'wavelength': '1.5406',
        'ranges': '30, 32',
        'cycles': '5',
        'background_terms': '3'
      });
      selected
        ..clear()
        ..addAll(phases
            .where((a) => const {'Al.cif', 'Ni.cif'}.contains(a['name']))
            .map((a) => a['id'] as String));
      stages
        ..clear()
        ..addAll(_stages.keys);
      missingSavedPhases = false;
      weights = 'sigma';
      channel = 0;
      sigma = 1;
      revision++;
      confirmed = false;
      instrumentChecked = false;
      error = null;
    });
  }

  Future<Map> _request(String action,
          {String? id, Map<String, dynamic> extra = const {}}) async =>
      await widget.api.postJson(_jobs, {
        ...target,
        'action': action,
        if (id != null) 'id': id,
        ...extra
      }) as Map;

  Future<void> _refresh() async {
    timer?.cancel();
    final run = ++generation;
    setState(() {
      busy = true;
      review = null;
      previewVisible = false;
      state = null;
      error = null;
    });
    try {
      final response = await _request('list');
      if (!mounted || generation != run) return;
      final fetched = (response['jobs'] as List).cast<Map>();
      for (final row in fetched) {
        _verifyTarget(row);
      }
      history = fetched;
      job = history
          .where((j) => const {'review', 'running', 'queued', 'cancelling'}
              .contains(j['status']))
          .firstOrNull;
      if (pending) {
        await _showReview();
      } else if (running) {
        _poll();
      } else {
        final status =
            await widget.api.postJson(componentRoute, {'action': 'status'});
        if (mounted && run == generation) state = status;
      }
    } catch (e) {
      if (mounted && run == generation) error = e.toString();
    } finally {
      if (mounted && run == generation) setState(() => busy = false);
    }
  }

  Future<void> _showReview() async {
    final run = generation;
    final key = job!['id'] as String;
    final reply = await _request('review', id: key);
    if (!mounted || run != generation || key != job?['id']) return;
    _verifyTarget(reply, id: key);
    final settings = reply['params'] as Map;
    final ids = settings['phases'] as List;
    final hashes = settings['phase_sha256'] as List;
    final reported = reply['refinement']['phases'] as List;
    if (reply['status'] != 'review' ||
        settings['source_sha256'] != widget.asset['sha256'] ||
        ids.isEmpty ||
        ids.length != hashes.length ||
        ids.length != reported.length ||
        ids.toSet().length != ids.length ||
        ids.asMap().entries.any((e) =>
            !phases.any(
                (p) => p['id'] == e.value && p['sha256'] == hashes[e.key]) ||
            reported[e.key]['asset'] != e.value ||
            reported[e.key]['sha256'] != hashes[e.key])) {
      throw FormatException(t('原件或物相与当前样品不一致，请重新打开样品。',
          'Pattern or phases changed. Reopen the sample.'));
    }
    final bytes = base64Decode(reply['figure'] as String);
    if (reply['review_sha256'] is! String ||
        (reply['review_sha256'] as String).isEmpty ||
        bytes.length < 24) {
      throw FormatException(
          t('精修预览不完整，请刷新。', 'Incomplete refinement preview. Refresh.'));
    }
    _loadSaved(settings);
    review = {...reply, 'image': bytes};
    tableController.value = Matrix4.identity();
    if (scroll.hasClients) scroll.jumpTo(0);
  }

  void _poll() {
    timer?.cancel();
    final run = generation;
    timer = Timer(const Duration(milliseconds: 700), () async {
      if (!mounted || !running || run != generation) return;
      final key = job!['id'] as String;
      try {
        final r = await _request('status', id: key);
        if (!mounted || run != generation || key != job?['id'] || busy) return;
        _verifyTarget(r, id: key);
        setState(() {
          job = r;
          error = null;
        });
        if (running) {
          _poll();
        } else {
          await _refresh();
        }
      } catch (e) {
        if (mounted && run == generation) setState(() => error = e.toString());
      }
    });
  }

  Future<void> _components() async {
    await showProfessionalComponents(context, widget.api,
        english: widget.english);
    if (mounted) await _refresh();
  }

  double _read(String key) {
    final v = double.tryParse((values[key] ?? '').trim());
    if (v == null || !v.isFinite)
      throw FormatException(t('请填写 $key。', 'Enter $key.'));
    return v;
  }

  int _integer(String key, int max) {
    final v = int.tryParse((values[key] ?? '').trim());
    if (v == null || v < 1 || v > max)
      throw FormatException(t('$key 需为 1–$max 的整数。', '$key must be 1–$max.'));
    return v;
  }

  Map<String, dynamic> _options() {
    if (selected.isEmpty || selected.length > 8)
      throw FormatException(t('请选择 1–8 个物相 CIF。', 'Select 1–8 phase CIFs.'));
    if (selected.any((id) => !phases.any((phase) => phase['id'] == id))) {
      throw FormatException(t('已有物相不在当前样品中，请重新选择。',
          'A phase no longer belongs to this sample. Select it again.'));
    }
    final phaseHashes = [
      for (final id in selected)
        phases.firstWhere((p) => p['id'] == id)['sha256']
    ];
    if (phaseHashes.toSet().length != phaseHashes.length) {
      throw FormatException(t('不同文件含有相同的结构原件，请取消重复选择。',
          'Duplicate phase files. Select each structure once.'));
    }
    if (!confirmed || !instrumentChecked)
      throw FormatException(
          t('请核对测量与仪器参数。', 'Confirm measurement and instrument settings.'));
    if (weights == null ||
        weights == 'sigma' && (sigma == channel || sigma >= channels.length)) {
      throw FormatException(t('请选择有效权重来源，标准差应单独选列。',
          'Select weights and a separate standard deviation column.'));
    }
    if (stages.isEmpty)
      throw FormatException(t('请至少选择一个步骤。', 'Select at least one stage.'));
    return {
      'confirmed': true,
      'source_sha256': widget.asset['sha256'],
      'instrument_confirmed': true,
      'wavelength': _read('wavelength'),
      'phases': selected.toList(),
      'phase_sha256': phaseHashes,
      'channel': channel,
      'weights': weights,
      if (weights == 'sigma') 'sigma_channel': sigma,
      'excluded_ranges': parseGsasExcludedRanges(values['ranges'] ?? ''),
      'instrument': {for (final key in _instrument) key: _read(key)},
      'cycles': _integer('cycles', 20),
      'background_terms': _integer('background_terms', 12),
      'stages': [
        for (final key in _stages.keys)
          if (stages.contains(key)) key
      ],
    };
  }

  Future<void> _act(String action, {String? key}) async {
    if (busy || action == 'archive' && (!previewVisible || review == null))
      return;
    if (action == 'discard') {
      final reviewedJob = job?['id'];
      final ok = await showDialog<bool>(
          context: context,
          builder: (ctx) => AlertDialog(
                  scrollable: true,
                  title: Text(t('放弃这次精修结果？', 'Discard this refinement?')),
                  content: Text(t('将保留原件和已归档版本。',
                      'Your source and saved versions are retained.')),
                  actions: [
                    TextButton(
                        onPressed: () => Navigator.pop(ctx, false),
                        child: Text(t('保留', 'Keep'))),
                    FilledButton(
                        onPressed: () => Navigator.pop(ctx, true),
                        child: Text(t('放弃', 'Discard')))
                  ]));
      if (ok != true ||
          !mounted ||
          busy ||
          !pending ||
          reviewedJob != job?['id']) return;
    }
    timer?.cancel();
    final run = ++generation;
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final Map r = action == 'run'
          ? await widget.api
              .postJson(_route, {...target, 'options': _options()})
          : await _request(action, id: key ?? job!['id'], extra: {
              if (action == 'archive') 'review_sha256': review!['review_sha256']
            });
      if (!mounted || run != generation) return;
      _verifyTarget(r,
          id: const {'archive', 'discard', 'cancel'}.contains(action)
              ? job!['id']
              : null);
      job = r;
      if (action == 'archive' && r['result'] != null) {
        Navigator.pop(context, r['result']);
        return;
      }
      if (running) {
        _poll();
      } else {
        await _refresh();
      }
    } catch (e) {
      if (mounted && run == generation) {
        setState(() => error = e.toString());
        if (running) _poll();
      }
    } finally {
      if (mounted && run == generation) setState(() => busy = false);
    }
  }

  Widget _value(String key, String label, {int lines = 1}) => TextFormField(
        key: ValueKey((key, revision)),
        initialValue: values[key],
        minLines: lines,
        maxLines: lines,
        onChanged: (v) {
          values[key] = v;
          if (instrumentChecked && _instrument.contains(key)) {
            setState(() => instrumentChecked = false);
          } else if (confirmed &&
              const {'wavelength', 'ranges'}.contains(key)) {
            setState(() => confirmed = false);
          }
        },
        decoration: InputDecoration(isDense: true, labelText: label,
          suffixIcon:key!='ranges'?null:IconButton(
            tooltip:t('图上选择排除区','Select exclusions on plot'),
            icon:const Icon(Icons.select_all),
            onPressed:busy || running ? null : ()async{
              final owner=(channel,generation,revision,widget.asset['sha256']);
              final value=await chooseGsasIntervals(context,widget.api,widget.project,
                  widget.asset,channel,values[key]??'',english:widget.english);
              if(!mounted || busy || running || value==null || value==values[key] ||
                  owner!=(channel,generation,revision,widget.asset['sha256']))return;
              setState((){
                values[key]=value;
                revision++;
                confirmed=false;
              });
            })),
      );

  Widget _group(String label, List<Widget> children) => Padding(
      padding: const EdgeInsets.symmetric(vertical: 8),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Text(label,
            style: Theme.of(context)
                .textTheme
                .titleMedium
                ?.copyWith(color: Theme.of(context).colorScheme.primary)),
        const SizedBox(height: 10),
        ...children,
      ]));

  Widget _channel(bool err) => DropdownButtonFormField<int>(
        key: ValueKey((err, revision)),
        isExpanded: true,
        initialValue: err ? sigma : channel,
        decoration: InputDecoration(
            isDense: true,
            labelText: err ? t('标准差列', 'Sigma') : t('强度列', 'Intensity')),
        items: [
          for (var i = 0; i < channels.length; i++)
            DropdownMenuItem(
                value: i,
                child: Text('${i + 1} · ${channels[i]}',
                    overflow: TextOverflow.ellipsis))
        ],
        onChanged: (c) => setState(() {
          if (err) {
            sigma = c!;
          } else {
            channel = c!;
          }
          confirmed = false;
        }),
      );

  Widget _inputs() =>
      Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        if (widget.asset['name'] == 'raw.csv' &&
            channels.length > 1 &&
            {'Al.cif', 'Ni.cif'}
                .every((n) => phases.where((p) => p['name'] == n).length == 1))
          Align(
              alignment: Alignment.centerLeft,
              child: TextButton.icon(
                  onPressed: _example,
                  icon: const Icon(Icons.school_outlined),
                  label:
                      Text(t('填入铝镍合成练习参数', 'Fill Al–Ni exercise settings')))),
        _group(t('实测谱 · 单色恒波长', 'Pattern · monochromatic'), [
          _value('wavelength', t('波长 (Å)', 'Wavelength (Å)')),
          if (!std && channels.isNotEmpty) ...[
            const SizedBox(height: 12),
            _channel(false),
            const SizedBox(height: 12),
            DropdownButtonFormField<String>(
                key: ValueKey(('weights', revision)),
                initialValue: weights,
                isExpanded: true,
                decoration: InputDecoration(
                    isDense: true, labelText: t('权重来源', 'Weights')),
                items: [
                  DropdownMenuItem(
                      value: 'counts', child: Text(t('原始计数', 'Raw counts'))),
                  if (channels.length > 1)
                    DropdownMenuItem(
                        value: 'sigma',
                        child: Text(t('独立标准差列', 'Measured sigma'))),
                ],
                onChanged: (v) => setState(() {
                      weights = v;
                      confirmed = false;
                    })),
            if (weights == 'sigma' && channels.length > 1) ...[
              const SizedBox(height: 12),
              _channel(true)
            ],
          ] else
            Text(t('使用 GSAS STD 原始计数权重', 'Use GSAS STD weights')),
          const SizedBox(height: 12),
          _value(
              'ranges',
              t('排除区 2θ (°) · 每行 起点,终点',
                  'Excluded 2θ (°) · start,end per line'),
              lines: 2),
          CheckboxListTile(
              value: confirmed,
              contentPadding: EdgeInsets.zero,
              title: Text(
                  t('已核对 2θ、波长和权重', 'I verified 2θ, wavelength and weights')),
              onChanged: (v) => setState(() => confirmed = v!)),
        ]),
        _group(
            t('物相 · ${selected.length}/8', 'Phases · ${selected.length}/8'), [
          if (missingSavedPhases)
            Text(
                t('部分历史物相已移除，请重新选择。',
                    'Some previous phases are unavailable. Select the phases again.'),
                style: TextStyle(color: Theme.of(context).colorScheme.error)),
          for (final a in phases)
            CheckboxListTile(
                value: selected.contains(a['id']),
                contentPadding: EdgeInsets.zero,
                title: Text(a['name']),
                subtitle: Text('SHA-256 · ${_short(a['sha256'], 12)}'),
                onChanged: selected.length >= 8 && !selected.contains(a['id'])
                    ? null
                    : (v) => setState(() {
                          missingSavedPhases = false;
                          if (v == true) {
                            selected.add(a['id']);
                          } else {
                            selected.remove(a['id']);
                          }
                        })),
        ]),
        _group(t('仪器标定 · GSAS-II PXC', 'Instrument calibration · PXC'), [
          Text(t('按仪器参数文件填写，Zero 单位为 °。不能用教学参数代替标定。',
              'Use the calibrated parameters. Zero is in degrees. Exercise settings are not a calibration.')),
          const SizedBox(height: 12),
          Wrap(runSpacing: 12, spacing: 10, children: [
            for (final k in _instrument)
              SizedBox(width: 114, child: _value(k, k))
          ]),
          CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              value: instrumentChecked,
              title: Text(t(
                  '已核对本谱的仪器参数', 'I verified the calibration for this pattern')),
              onChanged: (v) => setState(() => instrumentChecked = v!)),
        ]),
        _group(t('精修步骤', 'Refinement stages'), [
          Row(children: [
            Expanded(child: _value('cycles', t('每步循环上限', 'Cycles per stage'))),
            const SizedBox(width: 12),
            Expanded(
                child:
                    _value('background_terms', t('背景项数', 'Background terms'))),
          ]),
          const SizedBox(height: 10),
          Wrap(spacing: 8, children: [
            for (final e in _stages.entries)
              FilterChip(
                  label: Text(t(e.value.$1, e.value.$2)),
                  selected: stages.contains(e.key),
                  onSelected: (on) => setState(() {
                        if (on) {
                          stages.add(e.key);
                        } else {
                          stages.remove(e.key);
                        }
                      }))
          ]),
        ]),
      ]);

  Widget _conditions(Map p) {
    final weightsLabel = switch (p['weights']) {
      'counts' => t('原始计数 · 1/I', 'Raw counts · 1/I'),
      'sigma' => t('标准差列 ${p['sigma_channel'] + 1} · 1/σ²',
          'Sigma column ${p['sigma_channel'] + 1} · 1/σ²'),
      _ => 'GSAS STD · n/I',
    };
    final ranges = [
      for (final pair in p['excluded_ranges'] ?? const [])
        '${pair[0]}–${pair[1]}°'
    ];
    return ExpansionTile(
      title: Text(t('原件与精修条件', 'Sources and settings')),
      children: [
        SelectableText([
          'GSAS-II · ${p['engine_version'] ?? '—'}',
          '${widget.asset['name']} · SHA-256 ${_short(p['source_sha256'], 12)}',
          t('波长 ${p["wavelength"]} Å · 强度列 ${p['channel'] + 1}',
              'Wavelength ${p["wavelength"]} Å · Intensity column ${p['channel'] + 1}'),
          weightsLabel,
          '${t('排除区', 'Excluded')} 2θ · ${ranges.isEmpty ? t('无', 'None') : ranges.join(', ')}',
          t('每步循环上限 ${p['cycles']} · 背景项 ${p['background_terms']}',
              'Cycles per stage ${p['cycles']} · Background terms ${p['background_terms']}'),
          _instrument
              .map((k) => '$k = ${p['instrument'][k]}${k == 'Zero' ? '°' : ''}')
              .join('   '),
        ].join('\n')),
      ],
    );
  }

  Widget _review(Map r) {
    final info = r['refinement'];
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Text(r['summary'], style: Theme.of(context).textTheme.titleMedium),
      SizedBox(
          height: (MediaQuery.sizeOf(context).height * .45).clamp(140.0, 360.0),
          child: InteractiveViewer(
              transformationController: tableController,
              maxScale: 8,
              child: Image.memory(
                r['image'],
                fit: BoxFit.contain,
                semanticLabel: r['summary'],
                frameBuilder: (context, child, frame, synchronous) {
                  if (frame != null && !previewVisible) {
                    WidgetsBinding.instance.addPostFrameCallback((_) {
                      if (mounted && identical(r, review) && !previewVisible)
                        setState(() => previewVisible = true);
                    });
                  }
                  return child;
                },
                errorBuilder: (context, error, stack) => Center(
                    child: Text(
                        t('图像解码失败，请刷新后复核。',
                            'Preview could not be decoded. Refresh.'),
                        style: TextStyle(
                            color: Theme.of(context).colorScheme.error))),
              ))),
      Align(
          alignment: Alignment.centerRight,
          child: TextButton.icon(
              onPressed: () => tableController.value = Matrix4.identity(),
              icon: const Icon(Icons.fit_screen_outlined),
              label: Text(t('适应窗口', 'Fit to window')))),
      Wrap(spacing: 16, runSpacing: 8, children: [
        for (final e in (r['metrics'] as Map).entries)
          Text(
              '${e.key}  ${e.value is num ? (e.value as num).toStringAsPrecision(6) : e.value}')
      ]),
      const SizedBox(height: 12),
      for (final msg in r['warnings'])
        ListTile(
            contentPadding: EdgeInsets.zero,
            dense: true,
            leading: const Icon(Icons.info_outline),
            title: SelectableText(msg)),
      _conditions(r['params']),
      for (final phase in info['phases'])
        ExpansionTile(
            title: Text('${phase['name']} · ${phase['space_group']}'),
            children: [
              SelectableText([
                '${phase['alias']} · SHA-256 ${_short(phase['sha256'], 12)}',
                '${t("分相标度", "Scale")}  ${phase['scale']}',
                t('晶胞参数 ± 标准不确定度（— 表示未提供）',
                    'Cell ± standard uncertainty (— unavailable)'),
                for (final e in _cellUnits.entries)
                  '${e.value}  ${phase["cell"][e.key]} ± ${phase["cell_esd"][e.key] ?? "—"}',
              ].join('\n'))
            ]),
      for (final stage in info['stages'])
        ExpansionTile(
            title: Text('${_label(stage['stage'])} · Rwp ${stage['rwp']}%'),
            subtitle: Text(stage['converged'] == true
                ? t('已收敛', 'Converged')
                : t('收敛未确认，请复核', 'Convergence not confirmed')),
            children: [
              for (final v in stage['variables'] ?? const [])
                ListTile(
                    title: Text(v['name']),
                    subtitle:
                        SelectableText('${v['value']} ± ${v['esd'] ?? "—"}')),
            ]),
      ExpansionTile(
          title: Text(t('计算日志', 'Run log')),
          children: [SelectableText((info['log'] as List).join('\n'))]),
    ]);
  }

  String _label(String key) {
    final pair = _stages[key];
    return pair == null ? key : t(pair.$1, pair.$2);
  }

  Widget _history() => Column(children: [
        if (history.isNotEmpty) const Divider(height: 20),
        for (final past in history)
          if (!const {'running', 'queued', 'cancelling', 'review'}
              .contains(past['status']))
            ListTile(
                contentPadding: EdgeInsets.zero,
                title: Text(past['message']),
                subtitle: Text('${past['created']} · ${_short(past['id'], 8)}'),
                trailing: past['result'] != null
                    ? TextButton(
                        onPressed: busy
                            ? null
                            : () => Navigator.pop(context, past['result']),
                        child: Text(t('打开', 'Open')))
                    : const {'cancelled', 'interrupted', 'failed'}
                                .contains(past['status']) &&
                            ready
                        ? TextButton(
                            onPressed: busy
                                ? null
                                : () => _act('retry', key: past['id']),
                            child: Text(t('原参数重试', 'Retry original')))
                        : null),
      ]);

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final media = MediaQuery.of(context);
    final compact = media.size.height < 400 ||
        media.size.width < media.textScaler.scale(555);
    final heading =
        t('GSAS-II 多相精修 · 实验性', 'GSAS-II refinement · experimental');
    return PopScope(
        canPop: !busy,
        child: Dialog(
            insetPadding: EdgeInsets.symmetric(
                horizontal: compact ? 10 : 18, vertical: compact ? 8 : 18),
            clipBehavior: Clip.antiAlias,
            child: ConstrainedBox(
                constraints:
                    const BoxConstraints(maxWidth: 1040, maxHeight: 860),
                child: Column(children: [
                  ListTile(
                      dense: compact,
                      title: Tooltip(
                          message: heading,
                          child: Text(
                              compact
                                  ? t('GSAS-II 精修 · 实验性',
                                      'GSAS-II · Experimental')
                                  : heading,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis)),
                      subtitle: Text(widget.asset['name'],
                          maxLines: 1, overflow: TextOverflow.ellipsis),
                      trailing: Wrap(children: [
                        IconButton(
                            onPressed: busy ? null : _refresh,
                            icon: const Icon(Icons.refresh),
                            tooltip: t('刷新任务', 'Refresh')),
                        IconButton(
                            onPressed:
                                busy ? null : () => Navigator.pop(context),
                            icon: const Icon(Icons.close),
                            tooltip:
                                t('关闭 · 保留后台任务', 'Close and keep running')),
                      ])),
                  if (busy)
                    const LinearProgressIndicator()
                  else
                    const Divider(height: 2),
                  if (error != null && !(pending && review == null))
                    ConstrainedBox(
                        constraints: BoxConstraints(
                            maxHeight: compact ? media.size.height * .20 : 104),
                        child: SingleChildScrollView(
                            padding: EdgeInsets.all(compact ? 6 : 12),
                            child: SelectableText(error!,
                                style: TextStyle(
                                    color: theme.colorScheme.error)))),
                  Expanded(
                      child: Scrollbar(
                          controller: scroll,
                          thumbVisibility: compact,
                          child: ListView(
                              controller: scroll,
                              padding: const EdgeInsets.fromLTRB(20, 8, 20, 15),
                              children: [
                                if (error != null && pending && review == null)
                                  SelectableText(error!,
                                      style: TextStyle(
                                          color: theme.colorScheme.error)),
                                if (running) ...[
                                  const SizedBox(height: 24),
                                  Text(job!['message'],
                                      style: theme.textTheme.titleMedium),
                                  const SizedBox(height: 18),
                                  LinearProgressIndicator(
                                      value: ((job!['percent'] as num) / 100)
                                          .clamp(0, 1)),
                                  const SizedBox(height: 12),
                                  Text(t(
                                      '可以关闭并切换样品。回到此谱的「GSAS-II 多相精修」复核，确认前不会归档。',
                                      'You may switch samples. Return to this pattern to review and save.')),
                                ] else if (review != null)
                                  _review(review!)
                                else if (!pending) ...[
                                  ListTile(
                                      contentPadding: EdgeInsets.zero,
                                      leading: Icon(ready
                                          ? Icons.verified_outlined
                                          : Icons.download_outlined),
                                      title: Text(ready
                                          ? t('本机组件已就绪',
                                              'Ready on this computer')
                                          : t('需要 GSAS-II 组件',
                                              'GSAS-II required')),
                                      subtitle: Text(t('本机处理，分相标度不等于质量分数。',
                                          'Local processing. Phase scales are not mass fractions.')),
                                      trailing: ready
                                          ? OutlinedButton(
                                              onPressed:
                                                  busy ? null : _components,
                                              child: Text(t('管理', 'Manage')))
                                          : null),
                                  if (!busy &&
                                      history.isNotEmpty &&
                                      const {'failed', 'interrupted', 'stale'}
                                          .contains(history.first['status']))
                                    Text(history.first['message'],
                                        style: TextStyle(
                                            color: theme.colorScheme.error)),
                                  if (phases.isEmpty)
                                    Text(
                                        t('请先导入物相 CIF。',
                                            'Import phase CIFs first.'),
                                        style: TextStyle(
                                            color: theme.colorScheme.error))
                                  else
                                    AbsorbPointer(
                                        absorbing: busy, child: _inputs()),
                                  _history(),
                                ]
                              ]))),
                  const Divider(height: 1),
                  Padding(
                      padding: EdgeInsets.all(compact ? 6 : 12),
                      child: Wrap(
                          spacing: compact ? 6 : 12,
                          runSpacing: compact ? 2 : 8,
                          alignment: WrapAlignment.end,
                          children: [
                            if (running)
                              OutlinedButton.icon(
                                  onPressed:
                                      busy || job!['status'] == 'cancelling'
                                          ? null
                                          : () => _act('cancel'),
                                  icon: const Icon(Icons.stop_circle_outlined),
                                  label: Text(t('取消计算', 'Cancel')))
                            else if (pending) ...[
                              TextButton(
                                  onPressed:
                                      busy ? null : () => _act('discard'),
                                  child: Text(t('放弃结果', 'Discard'))),
                              FilledButton.icon(
                                  onPressed:
                                      busy || review == null || !previewVisible
                                          ? null
                                          : () => _act('archive'),
                                  icon: const Icon(Icons.inventory_2_outlined),
                                  label: Text(t(
                                      '确认归档',
                                      compact
                                          ? 'Save'
                                          : 'Save reviewed result'))),
                            ] else ...[
                              FilledButton.icon(
                                  onPressed: busy
                                      ? null
                                      : ready
                                          ? (phases.isEmpty
                                              ? null
                                              : () => _act('run'))
                                          : _components,
                                  icon: Icon(ready
                                      ? Icons.play_arrow
                                      : Icons.extension_outlined),
                                  label: Text(ready
                                      ? t('开始精修', 'Start refinement')
                                      : t('配置组件', 'Set up component'))),
                            ]
                          ]))
                ]))));
  }
}
