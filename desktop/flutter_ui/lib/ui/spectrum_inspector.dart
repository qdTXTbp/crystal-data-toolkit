import 'package:flutter/material.dart';
import 'spectrum_document.dart';
import 'studio_controls.dart';
import 'fit_parameters.dart' show FitDiagnostics;

class SpectrumInspector extends StatelessWidget {
  const SpectrumInspector(
      {super.key,
      required this.doc,
      required this.english,
      required this.expert,
      required this.run,
      required this.metadata});
  final SpectrumDocument doc;
  final bool english, expert;
  final ValueChanged<String> run;
  final Widget metadata;
  String t(String zh, String en) => english ? en : zh;
  JsonMap get p => doc.options;
  String get none => t('无', 'None');

  Widget _pick(String name, String label, Map<String, String> entries,
          {ValueChanged<String>? onSelect}) =>
      StudioChoice<String>(
          label,
          p[name] ?? 'none',
          entries,
          onSelect ??
              (value) => doc.configure({name: value}, resetControls: true),
          key: ValueKey('spectrum-$name'),
          enabled: !doc.running);
  Widget _number(String name, String label, num min, num max,
          {String? unit, bool integer = false, bool odd = false}) =>
      StudioNumber(label, p[name], (value) => doc.configure({name: value}),
          min: min,
          max: max,
          key: ValueKey('spectrum-$name'),
          units: unit,
          integer: integer,
          enabled: !doc.running,
          issue: doc.issue(name),
          onIssue: (v) => doc.fieldError(name, v),
          validator: (v) =>
              odd && v % 2 != 1 ? t('请输入奇数', 'Use an odd number') : null);
  List<List<num>> _ends() {
    final input = doc.input;
    final rows = spectrumRows(input.x, doc.range.$1, doc.range.$2);
    return [
      for (final idx in [rows.$1, rows.$2 - 1]) [input.x[idx], input.y[idx]]
    ];
  }

  Widget _check(String label, bool active, ValueChanged<bool> change) =>
      CheckboxListTile(
          dense: true,
          contentPadding: EdgeInsets.zero,
          controlAffinity: ListTileControlAffinity.leading,
          title: Text(label, style: const TextStyle(fontSize: 13)),
          value: active,
          onChanged: doc.running ? null : (v) => change(v == true));
  Widget _hint(String zh, String en) => Padding(
      padding: const EdgeInsets.only(bottom: 8, top: 4),
      child: Text(t(zh, en),
          style: const TextStyle(fontSize: 12.5, height: 1.45)));

  List<Widget> _prep() {
    final smoothing = {
      'none': none,
      'sg': 'Savitzky–Golay',
      'mean': t('移动平均', 'Moving average'),
      'median': t('中值', 'Median'),
      'haar': t('Haar 小波', 'Haar wavelet')
    };
    final useWindow = const ['sg', 'mean', 'median'].contains(p['smooth']);
    return [
      _pick('baseline', t('基线校正', 'Baseline'), {
        'none': none,
        'linear': t('端点连线', 'Linear endpoints'),
        'asls': 'AsLS',
        'snip': 'SNIP',
        'poly': t('多项式', 'Polynomial'),
        'adaptive': t('自适应', 'Adaptive'),
        'anchors': t('手动锚点', 'Manual anchors')
      }, onSelect: (v) {
        doc.mode = v == 'anchors' ? 'anchors' : 'range';
        doc.configure(
            {'baseline': v, 'anchors': v == 'anchors' ? _ends() : null},
            resetControls: true);
      }),
      if (p['baseline'] == 'anchors') ...[
        _hint('点图添加锚点，可拖动。右键删除中间点。两端必须覆盖选区。',
            'Click to add, drag to move, right-click to remove interior points. Cover the entire range.'),
        Wrap(children: [
          StudioAction(t('编辑锚点', 'Edit anchors'), Icons.polyline_outlined, () {
            doc.mode = doc.mode == 'anchors' ? 'range' : 'anchors';
            doc.update();
          }, selected: doc.mode == 'anchors'),
          StudioAction(
              t('重设两端', 'Reset ends'),
              Icons.restart_alt,
              doc.running
                  ? null
                  : () =>
                      doc.configure({'anchors': _ends()}, resetControls: true)),
        ]),
        ExpansionTile(
            title: Text(t('锚点坐标', 'Anchor coordinates')),
            tilePadding: EdgeInsets.zero,
            children: [
              for (final (i, pt) in (p['anchors'] as List).indexed)
                Row(children: [
                  for (final j in [0, 1])
                    Expanded(
                        child: StudioNumber(j == 0 ? 'X' : 'Y', pt[j], (v) {
                      final items = [
                        for (final row in p['anchors']) List<num>.from(row)
                      ];
                      items[i][j] = v;
                      doc.configure({'anchors': items});
                    },
                            key: ValueKey((i, j)),
                            issue: doc.issue('anchor-$i-$j'),
                            onIssue: (v) => doc.fieldError('anchor-$i-$j', v),
                            enabled: !doc.running &&
                                (j == 1 ||
                                    i > 0 && i < p['anchors'].length - 1)))
                ])
            ])
      ],
      if (p['baseline'] == 'poly' || p['baseline'] == 'adaptive')
        _number('degree', t('多项式阶数', 'Degree'), 1, 6, integer: true),
      _pick('smooth', t('去噪与平滑', 'Smoothing'), smoothing,
          onSelect: (v) => doc.configure({
                'smooth': v,
                'compare': v == p['compare'] ? 'off' : p['compare'] ?? 'off'
              }, resetControls: true)),
      if (useWindow ||
          const {'sg', 'mean', 'median'}.contains(p['compare'])) ...[
        _number('window', t('平滑窗口', 'Window'),
            p['smooth'] == 'sg' || p['compare'] == 'sg' ? 5 : 3, 101,
            integer: true, unit: t('点', 'pts'), odd: true),
        Slider(
            value: (p['window'] as num).toDouble(),
            min: 3,
            max: 101,
            divisions: 49,
            label: '${p['window']}',
            onChanged: doc.running
                ? null
                : (v) {
                    final n = v.round();
                    if (n == 3 && (p['smooth'] == 'sg' || p['compare'] == 'sg'))
                      return;
                    doc.configure({'window': n});
                  }),
      ],
      _pick('normalize', t('归一化', 'Normalize'), {
        'none': none,
        'max': t('最大值', 'Maximum'),
        'area': t('面积', 'Area'),
        'l2': 'L₂'
      }),
      _hint('先检查背景和尖峰。平滑可能减小峰高，归一化会改变强度单位。默认值仅作起点。',
          'Check background and spikes first. Smoothing can lower peaks. Normalization changes units. Defaults are starting points.'),
      if (expert ||
          doc.issue('sigma') != null ||
          doc.issue('step') != null) ...[
        StudioChoice<String>(
            t('对照平滑方法', 'Compare smoothing'),
            p['compare'] ?? 'off',
            {'off': t('关闭', 'Off'), ...smoothing}..remove(p['smooth']),
            (key) => doc.configure({'compare': key}, resetControls: true),
            enabled: !doc.running),
        _pick('spikes', t('尖峰', 'Spikes'), {
          'none': none,
          'mark': t('只标记', 'Mark only'),
          'repair': t('在派生版修复', 'Repair in derived signal')
        }),
        if (p['spikes'] != 'none')
          _number('sigma', t('尖峰阈值', 'Spike threshold'), 1, 100, unit: 'σ'),
        _number('step', t('重采样步长 · 0 保持', 'Resample · 0 keeps grid'), 0,
            doc.range.$2 - doc.range.$1,
            unit: doc.xUnit),
        StudioChoice<int>(
            t('求导', 'Derivative'),
            p['derivative'],
            {0: none, 1: t('一阶', 'First'), 2: t('二阶', 'Second')},
            (v) => doc.configure({'derivative': v}),
            enabled: !doc.running),
      ]
    ];
  }

  List<Widget> _find() {
    final fit = doc.operation == 'fit';
    final seeds = (p['initial_peaks'] as List? ?? []).cast<Map>();
    return [
      if (doc.preparation != null || doc.original!.source['parent'] != null)
        StudioNotice(t('输入来自已处理谱，请核对扣底与归一化。',
            'Input is processed. Check baseline and normalization.'))
      else if (!fit)
        _pick('baseline', t('基线', 'Baseline'), {
          'none': none,
          'linear': t('端点连线', 'Linear endpoints'),
          'asls': 'AsLS',
          'snip': 'SNIP'
        }),
      if (fit) ...[
        _pick('shape', t('峰型', 'Profile'), {
          'pseudo_voigt': 'Pseudo-Voigt',
          'gaussian': 'Gaussian',
          'lorentzian': 'Lorentzian',
          'voigt': 'Voigt',
          'split_gaussian': 'Split Gaussian'
        }),
        _pick('background', t('拟合背景', 'Background'), {
          'none': none,
          'const': t('常数', 'Constant'),
          'linear': t('线性', 'Linear'),
          'exponential': t('指数 · 实验性', 'Exponential · experimental')
        }),
        _number('max_peaks', t('最多峰数', 'Peak limit'), 1, 8, integer: true),
      ],
      _number('threshold', t('相对峰高阈值', 'Height threshold'), 0, 100, unit: '%'),
      _number('distance', t('最小峰距', 'Minimum separation'), 0,
          doc.range.$2 - doc.range.$1,
          unit: doc.xUnit),
      if (fit) ...[
        _hint('选择 10–5,000 点。拖动初值后重新预览。请核对背景、残差、约束和收敛状态，R² 不能证明物相或峰数。',
            'Use 10–5,000 points. Preview after moving a seed. Check residuals, constraints and convergence. R² alone cannot establish phase or peak count.'),
        Wrap(children: [
          StudioAction(
              t('图上设初峰', 'Pick seeds'),
              Icons.add_location_alt_outlined,
              doc.running
                  ? null
                  : () {
                      doc.mode = doc.mode == 'initial' ? 'range' : 'initial';
                      doc.update();
                    },
              selected: doc.mode == 'initial'),
          if (seeds.isNotEmpty)
            StudioAction(
                t('自动初选', 'Auto'),
                Icons.auto_fix_high,
                doc.running
                    ? null
                    : () => doc.configure({'initial_peaks': null},
                        resetControls: true))
        ]),
        if (doc.mode == 'initial')
          _hint('在谱线上点击、拖动初峰，右键去除。点选时高度取该实测点的正强度，宽度起点为范围的 1/20，需核对。',
              'Click or drag a seed, right-click to remove. Check the positive point intensity and initial width (span / 20).'),
        if (seeds.isNotEmpty) ...[
          for (final (i, row) in seeds.indexed)
            ExpansionTile(
                tilePadding: EdgeInsets.zero,
                initiallyExpanded: i == 0,
                title: Text(
                    '#${i + 1} · ${spectrumNumber(row['center'])} ${doc.xUnit}'),
                children: [
                  for (final key in ['center', 'height', 'fwhm'])
                    StudioNumber(
                        {
                          'center': t('峰位', 'Center'),
                          'height': t('峰高', 'Height'),
                          'fwhm': 'FWHM'
                        }[key]!,
                        row[key], (v) {
                      final items = [for (final r in seeds) JsonMap.from(r)];
                      items[i][key] = v;
                      doc.configure({'initial_peaks': items});
                    },
                        key: ValueKey((i, key)),
                        issue: doc.issue('seed-$i-$key'),
                        onIssue: (v) => doc.fieldError('seed-$i-$key', v),
                        units: key == 'height' ? doc.input.unit : doc.xUnit,
                        enabled: !doc.running,
                        min: key == 'center' ? doc.range.$1 : 0,
                        max: key == 'center' ? doc.range.$2 : null),
                  _check(t('固定峰位', 'Fix center'), row['fixed'] == true, (v) {
                    final items = [for (final r in seeds) JsonMap.from(r)];
                    items[i]['fixed'] = v;
                    doc.configure({'initial_peaks': items});
                  }),
                ]),
          _check(t('共享峰宽', 'Share FWHM'), p['share_width'] == true,
              (v) => doc.configure({'share_width': v})),
          if (expert && p['shape'] == 'pseudo_voigt')
            _check(t('共享混合系数', 'Share η'), p['share_eta'] == true,
                (v) => doc.configure({'share_eta': v})),
        ],
      ] else
        _hint('至少 11 个实测点。阈值按相对峰高筛选，峰距使用当前横轴单位。建议先检查弱峰再决定阈值。',
            'Use at least 11 measured points. Check weak peaks before setting relative height and separation.'),
    ];
  }

  @override
  Widget build(BuildContext context) {
    final source = doc.original;
    if (source == null) return metadata;
    final layer = doc.displayed!;
    final frozen = doc.frozen;
    final channels = source.raw['channels'] as List? ?? [];
    final op = doc.operation;
    final name = switch (op) {
      'preprocess' => t('光谱预处理', 'Preprocessing'),
      'fit' => t('分峰拟合', 'Peak fitting'),
      _ => t('找峰', 'Peak detection'),
    };
    final advanced = switch (op) {
      'preprocess' => 'spectrum.advancedPreprocess',
      'fit' => 'spectrum.advancedFit',
      _ => 'spectrum.advancedPeaks'
    };
    final canEdit = !doc.running && doc.recovery == null && !frozen;
    final details = layer.raw;
    final help = doc.inspectTool;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      StudioHeading(
          frozen
              ? t('冻结版本 · v${details['version']}',
                  'Archived · v${details['version']}')
              : help == null
                  ? t('原件与选区', 'Source and range')
                  : name,
          icon: frozen ? Icons.lock_outline : Icons.tune,
          action: !frozen && help != null
              ? StudioAction(t('查看来源', 'Source'), Icons.info_outline, () {
                  doc.inspectTool = null;
                  doc.update();
                }, iconOnly: true)
              : null),
      if (!frozen &&
          (doc.hasDraft ||
              doc.preview != null ||
              doc.fromParent ||
              doc.invalid.isNotEmpty))
        Align(
            alignment: Alignment.centerLeft,
            child: StudioAction(
                t('放弃草稿并返回原件', 'Discard draft and open source'),
                Icons.restart_alt,
                canEdit ? () => run('spectrum.discard') : null)),
      if (!frozen && channels.length > 1)
        StudioChoice<int>(t('选择通道', 'Channel'), doc.channel, {
          for (int i = 0; i < channels.length; i++)
            i: '#${i + 1}  ${channels[i]}'
        }, (i) async {
          if (i == doc.channel) return;
          if (doc.hasChanges &&
              !await studioConfirm(context,
                  title: t('切换通道', 'Switch channel'),
                  body: Text(t('切换后当前草稿、选区和撤销记录将被清除。已归档版本不变。',
                      'Switching clears the current draft, interval and undo history. Archives remain.')),
                  accept: t('切换并清除', 'Switch and clear'),
                  cancel: t('返回', 'Back'))) return;
          await doc.open(channelIndex: i, restoreDraft: false);
        }, enabled: canEdit),
      if (!frozen)
        _SpectrumRange(
            key: ValueKey((doc, doc.editVersion)), doc: doc, english: english)
      else
        StudioValue(t('冻结范围', 'Frozen range'),
            '${doc.range.$1} – ${doc.range.$2} ${doc.xUnit}'),
      if (frozen || help == null) ...[
        StudioValue(t('信号', 'Signal'), source.source['channel_name']),
        StudioValue(t('强度单位', 'Y unit'),
            doc.input.unit.isEmpty ? t('待确认', 'Unconfirmed') : doc.input.unit),
        StudioValue(
            t('轴向', 'Direction'),
            source.source['direction'] == 'descending'
                ? t('递减', 'Descending')
                : t('递增', 'Ascending')),
        StudioValue(t('采样点', 'Points'), doc.input.x.length),
        if (source.source['parent'] != null)
          StudioValue(t('预处理来源', 'Prepared source'),
              'v${source.source['parent_version']}'),
        if (!frozen) ...[
          _hint('拖动框选分析范围。单击图点定位原始行。滚轮缩放只改变视野。',
              'Drag to select a range. Click a point to locate its row. The mouse wheel changes only the view.'),
          StudioHeading(t('建议操作', 'Suggested'), icon: Icons.lightbulb_outline),
          for (final (id, zh, en, icon) in [
            if (!doc.xrd)
              ('spectrum.baseline', '校正基线', 'Correct baseline', Icons.timeline),
            ('peaks', '找峰', 'Find peaks', Icons.multiline_chart),
            if (doc.xrd)
              ('xrd', '多相衍射对照', 'Compare phases', Icons.stacked_line_chart)
            else
              ('fit', '分峰拟合', 'Fit peaks', Icons.analytics_outlined),
          ])
            Align(
                alignment: Alignment.centerLeft,
                child: StudioAction(
                    t(zh, en), icon, canEdit ? () => run(id) : null)),
        ] else ...[
          _hint('此版本已冻结。调整方法前请先返回来源，重新预览并归档另一版本。',
              'This version is frozen. Return to its source to review a new version.'),
          Wrap(children: [
            StudioAction(t('返回原件', 'Source'), Icons.reply, () => run('source')),
            StudioAction(t('复用参数', 'Reuse method'), Icons.copy,
                source.locked ? null : () => run('spectrum.recipe')),
            StudioAction(t('排版出图', 'Publish'), Icons.image_outlined,
                () => run('publication')),
          ]),
          ExpansionTile(
              title: Text(t('方法与参数', 'Method and settings')),
              tilePadding: EdgeInsets.zero,
              children: [
                StudioValue(t('操作', 'Operation'), name),
                for (final item in doc.options.entries)
                  StudioValue(item.key, item.value),
                StudioValue('SHA-256', details['output_sha256'], copy: true)
              ]),
        ],
      ] else ...[
        if (doc.preparation != null)
          Align(
              alignment: Alignment.centerLeft,
              child: StudioAction(t('改用原谱', 'Use raw'), Icons.restart_alt,
                  canEdit ? () => doc.choose(op, raw: true) : null)),
        KeyedSubtree(
            key: ValueKey((doc.editVersion, op)),
            child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (op == 'preprocess') ..._prep() else ..._find(),
                  if (expert && op != 'fit')
                    _check(
                        t('轻量自动预览 · ≤ 5000 点', 'Auto preview · ≤ 5000 points'),
                        doc.autoPreview, (v) {
                      doc.autoPreview = v;
                      doc.update();
                    }),
                ])),
        Align(
            alignment: Alignment.centerLeft,
            child: StudioAction(
                t('完整参数 · 原件全谱', 'Full controls · original scan'),
                Icons.open_in_new,
                canEdit ? () => run(advanced) : null,
                tip: t('单独启动原件分析，请在新任务内核对范围，不继承当前草稿。',
                    'Starts a separate analysis from the source. Check its range.'))),
      ],
      if (layer.operation != null) ...[
        const Divider(),
        StudioHeading(
            frozen
                ? t('结果', 'Results')
                : doc.preview == doc.applied
                    ? t('已应用草稿', 'Applied draft')
                    : t('预览结果', 'Preview'),
            icon: Icons.fact_check_outlined),
        SelectableText(details['summary'] ?? '',
            style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
        if (details['spike_count'] != null)
          StudioValue(t('尖峰候选', 'Spike candidates'), details['spike_count']),
        if (details['metrics'] case final Map metrics)
          for (final item in metrics.entries)
            StudioValue('${item.key}',
                item.value is num ? spectrumNumber(item.value) : item.value),
        if (details['boundary'] case final List hits)
          for (final hit in hits)
            StudioNotice('${t('边界', 'Boundary')} · $hit', warning: true),
        if (details['fit_diagnostics'] case final Map diagnostic
            when diagnostic['parameters'] is List)
          FitDiagnostics(stats: diagnostic),
      ],
      for (final warning in {...source.warnings, ...layer.warnings})
        Padding(
            padding: const EdgeInsets.only(top: 6),
            child: StudioNotice(warning, warning: true)),
      ExpansionTile(
          title: Text(t('条件与溯源', 'Conditions and source')),
          tilePadding: EdgeInsets.zero,
          children: [
            StudioValue(t('算法', 'Algorithm'), source.source['algorithm']),
            StudioValue(
                t('原件 SHA-256', 'Source SHA-256'), source.source['sha256'],
                copy: true),
            metadata
          ]),
    ]);
  }
}

class _SpectrumRange extends StatefulWidget {
  const _SpectrumRange({super.key, required this.doc, required this.english});
  final SpectrumDocument doc;
  final bool english;
  @override
  State<_SpectrumRange> createState() => _RangeState();
}

class _RangeState extends State<_SpectrumRange> {
  SpectrumDocument get d => widget.doc;
  String t(String zh, String en) => widget.english ? en : zh;
  late final lo =
      TextEditingController(text: d.rangeInput?.$1 ?? '${d.range.$1}');
  late final hi =
      TextEditingController(text: d.rangeInput?.$2 ?? '${d.range.$2}');
  @override
  void dispose() {
    lo.dispose();
    hi.dispose();
    super.dispose();
  }

  void commit() {
    final a = double.tryParse(lo.text.trim()),
        b = double.tryParse(hi.text.trim());
    if (a == null || b == null) {
      d.error = t('请输入数值范围。', 'Enter numeric bounds.');
      d.update();
      return;
    }
    d.setRange(a, b, fromText: true);
  }

  @override
  Widget build(BuildContext context) {
    final editable = !d.running && d.recovery == null;
    const style =
        TextStyle(fontSize: 13, fontFeatures: [FontFeature.tabularFigures()]);
    Widget field(String label, TextEditingController ctrl, double width) =>
        SizedBox(
            width: width,
            child: TextField(
                key: Key(ctrl == lo ? 'scope-low' : 'scope-high'),
                controller: ctrl,
                enabled: editable,
                style: style,
                textAlign: TextAlign.end,
                onChanged: (_) {
                  d.editBounds(lo.text, hi.text);
                  setState(() {});
                },
                onSubmitted: (_) => commit(),
                decoration: InputDecoration(
                    labelText: label,
                    isDense: true,
                    contentPadding: const EdgeInsets.symmetric(
                        vertical: 11, horizontal: 8))));
    final confirm = IconButton(
        onPressed: editable ? commit : null,
        tooltip: t('确认范围', 'Set range'),
        icon: const Icon(Icons.check, size: 20));
    return Padding(
        padding: const EdgeInsets.only(top: 8),
        child: LayoutBuilder(builder: (context, box) {
          // Move complete decimal bounds onto two lines if needed. Mutating
          // controller text to fit would change which rows are selected.
          final half = (box.maxWidth - 60) / 2;
          final measure = TextPainter(
              textScaler: MediaQuery.textScalerOf(context),
              textDirection: Directionality.of(context),
              maxLines: 1);
          bool fits(String text) {
            measure.text = TextSpan(
                style: DefaultTextStyle.of(context).style.merge(style),
                text: text);
            measure.layout();
            return measure.width + 21 <= half;
          }

          final stacked = !fits(lo.text) || !fits(hi.text);
          measure.dispose();
          final width = stacked ? box.maxWidth : half;
          return Column(children: [
            Wrap(
                spacing: 6,
                runSpacing: 11,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  field(t('起点', 'From'), lo, width),
                  field(t('终点', 'To'), hi, width),
                  if (!stacked) confirm
                ]),
            if (d.invalid.contains('range'))
              Align(
                  alignment: Alignment.centerLeft,
                  child: Text(
                      t('按 Enter 或点击 ✓ 更新范围。',
                          'Press Enter or ✓ to set the range.'),
                      style: TextStyle(
                          color: Theme.of(context).colorScheme.primary,
                          fontSize: 12))),
            Row(children: [
              Expanded(
                  child: Text(
                      '${d.xUnit} · ${d.selectedCount} ${t('点', 'points')}',
                      style: const TextStyle(fontSize: 13))),
              if (stacked) confirm,
              StudioAction(
                  t('全谱', 'Full'),
                  Icons.unfold_more_double,
                  editable
                      ? () {
                          lo.text = '${d.full.$1}';
                          hi.text = '${d.full.$2}';
                          d.setRange(d.full.$1, d.full.$2, fromText: true);
                        }
                      : null)
            ])
          ]);
        }));
  }
}
