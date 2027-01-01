import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'analysis_plot.dart';
import 'command_icons.dart';
import 'studio_controls.dart';

String _short(Object? value) {
  final id = value?.toString() ?? '';
  if (id.isEmpty) return '—';
  return id.length > 10 ? id.substring(0, 10) : id;
}

String _cell(Object? values) {
  if (values is! List || values.length != 6) return '—';
  return [
    values.take(3).map((v) => reading(v, digits: 7)).join(' · ') + ' Å',
    values.skip(3).map((v) => reading(v, digits: 6)).join(' · ') + '°'
  ].join('\n');
}

/// Normalize the two archived table schemas only at display time. A missing
/// measured reflection has neither an observation nor a numerical difference.
class Reflection {
  Reflection(this.raw, this.simulated);
  final Map raw;
  final bool simulated;
  int? get phase => raw['相号'] as int?;
  double? get predicted =>
      finiteReading(raw['预测 2θ (°)'] ?? raw['pred'] ?? raw['two_theta']);
  double? get measured => finiteReading(raw['实测 2θ (°)'] ?? raw['obs']);
  double? get offset => measured == null || predicted == null
      ? null
      : finiteReading(raw['实测 − 预测 (°)'] ?? raw['delta']);
  double? get intensity => finiteReading(raw['相内强度 (%)'] ?? raw['rel']);
  bool get unmatched => !simulated && (measured == null || predicted == null);
  bool get ambiguous => const {'多解', '平顶'}.contains(raw['状态']);
  String get hkl {
    final value = raw['hkl'];
    if (value is List) return value.isNotEmpty && value.first is List
        ? value.map((item)=>item is List ? item.join(' ') : item).join(' / ')
        : value.join(' ');
    return value?.toString() ??
      (raw['h'] == null ? '—' : ['h', 'k', 'l'].map((k) => raw[k]).join(' '));
  }
  String label(bool english) {
    if (simulated) return english ? 'Simulated' : '模拟反射';
    if (predicted == null) return english ? 'Unexplained' : '实测未解释';
    if (measured == null) return english ? 'Unmatched' : '未匹配';
    return switch (raw['状态']) {
      '多解' => english ? 'Ambiguous' : '多解',
      '平顶' => english ? 'Plateau' : '平顶',
      _ => english ? 'Candidate' : '候选',
    };
  }
}

class _Profile {
  _Profile(this.result);
  final Map result;
  late final Map data = result['data'];
  late final Map params = result['params'] ?? {};
  late final bool simulation = result['operation'] == 'simulate';
  late final bool multiple = result['operation'] == 'multiphase';
  late final Map? view = data['multiphase'];
  late final List<Map> series = (data['series'] as List? ?? [])
      .whereType<Map>()
      .map((row) => row['native'] as Map? ?? row)
      .toList();
  late final List x = view?['x'] ?? series.firstOrNull?['x'] ?? [];
  late final int pointCount = switch (series.firstOrNull?['native_points']) {
    final int n when view == null && n > x.length => n,
    _ => x.length,
  };
  bool get preview => pointCount != x.length;
  late final Map? residual =
      view != null ? {'x': x, 'y': view!['residual']} : data['residual'];
  late final phases =
      (view?['phases'] as List? ?? []).whereType<Map>().toList();
  late final rows = (data['rows'] as List? ?? [])
      .whereType<Map>()
      .map((row) => Reflection(row, simulation))
      .toList();
  late final List<ReviewStick> sticks = [
    for (final (lane, phase) in phases.indexed)
      for (final tick in phase['ticks'] ?? [])
        if (finiteReading(tick['x']) case final double x)
          ReviewStick(x, finiteReading(tick['rel']) ?? 0, lane),
    if (!multiple)
      for (final r in rows)
        if (r.predicted case final angle?)
          ReviewStick(angle, r.intensity ?? 0, 0),
  ];
  late final List<Map> inputs = (params['provenance']?['inputs'] as List? ?? [])
      .whereType<Map>()
      .toList();
  late final (double, double)? domain = x.length < 2
      ? null
      : ((x.first as num).toDouble(), (x.last as num).toDouble());
  int indexOf(double target) {
    int lo = 0, hi = x.length - 1;
    while (lo < hi) {
      final mid = (lo + hi) ~/ 2;
      if (x[mid] < target) {
        lo = mid + 1;
      } else {
        hi = mid;
      }
    }
    return lo > 0 && (target - x[lo - 1]).abs() < (x[lo] - target).abs()
        ? lo - 1
        : lo;
  }

  String get spacing {
    if (x.length < 2) return '—';
    double low = double.infinity, high = double.negativeInfinity;
    if (preview) {
      // A decimated plot is not a sampling grid. Earlier servers may omit
      // its full-resolution step range, in which case leave it unknown.
      final step = series.firstOrNull?['native_step'];
      if (step is! List || step.length != 2) return '—';
      low = finiteReading(step[0]) ?? double.infinity;
      high = finiteReading(step[1]) ?? double.negativeInfinity;
      if (high < low) return '—';
    } else {
      for (int i = 1; i < x.length; i++) {
        final dx = (x[i] as num).toDouble() - (x[i - 1] as num).toDouble();
        low = math.min(low, dx);
        high = math.max(high, dx);
      }
    }
    if (low <= 0 || !high.isFinite) return '—';
    return (high - low).abs() <= high * 1e-6
        ? reading(low)
        : '${reading(low)} – ${reading(high)}';
  }
}

class DiffractionReview extends StatefulWidget {
  const DiffractionReview(
      {super.key,
      required this.asset,
      required this.result,
      required this.english,
      required this.expert,
      required this.run});
  final Map asset, result;
  final bool english, expert;
  final ValueChanged<String> run;
  @override
  State<DiffractionReview> createState() => _DiffractionReviewState();
}

class _DiffractionReviewState extends State<DiffractionReview> {
  late _Profile profile = _Profile(widget.result);
  String t(String zh, String en) => widget.english ? en : zh;
  String filter = 'all';
  Reflection? picked;
  double? at;
  (double, double)? zoom;
  final scroll = ScrollController();
  @override
  void dispose() {
    scroll.dispose();
    super.dispose();
  }

  @override
  void didUpdateWidget(covariant DiffractionReview oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.result != widget.result) {
      profile = _Profile(widget.result);
      filter = 'all';
      picked = null;
      at = null;
      zoom = null;
    }
  }

  List<Reflection> get visible => switch (filter) {
        'missing' => profile.rows.where((r) => r.unmatched).toList(),
        'ambiguous' => profile.rows.where((r) => r.ambiguous).toList(),
        _ => profile.rows,
      };
  void choose(Reflection row) {
    setState(() {
      picked = row;
      at = row.measured ?? row.predicted;
      if (zoom != null && (at == null || at! < zoom!.$1 || at! > zoom!.$2))
        zoom = null;
    });
  }

  void _stick(ReviewStick mark) {
    final rows = visible;
    final same = rows.where((r) => (!profile.multiple || r.phase == mark.lane+1) &&
        r.predicted != null && (r.predicted! - mark.x).abs() <= 0.00001).toList();
    // Repeated clicks cycle true coincident reflections within this phase.
    // Never substitute another phase or silently reset a user filter.
    final last = picked == null ? -1 : same.indexOf(picked!);
    final match = same.isEmpty ? null : same[(last+1)%same.length];
    setState(() {
      at = mark.x;
      picked = match;
    });
    if (match != null && scroll.hasClients) {
      scroll.jumpTo((rows.indexOf(match)*40.0).clamp(0.0,scroll.position.maxScrollExtent));
    }
  }

  // Independent grids may have a different starting angle or sampling step.
  // Only display actual ordinate values at this abscissa.
  num? _ordinate(ReviewLine line, int index) {
    final target = profile.x[index] as num;
    if (line.length > index && line.x[index] == target) return finiteReading(line.y[index]);
    int lo=0,hi=line.length;
    while(lo<hi) {
      final mid = (lo+hi)~/2;
      final x=finiteReading(line.x[mid]);
      if (x == null) return null;
      if (x < target) {
        lo=mid+1;
      } else {
        hi=mid;
      }
    }
    return lo<line.length && line.x[lo] == target ? finiteReading(line.y[lo]) : null;
  }

  void pickAngle(double target) {
    final rows = visible;
    Reflection? hit;
    double distance = double.infinity;
    for (final r in rows) {
      for (final x in [r.predicted, r.measured]) {
        if (x != null && (target - x).abs() < distance) {
          distance = (target - x).abs();
          hit = r;
        }
      }
    }
    final view = zoom ?? profile.domain!;
    final nearby = distance <= (view.$2 - view.$1) * .015;
    setState(() {
      picked = nearby ? hit : null;
      at = (profile.x[profile.indexOf(target)] as num).toDouble();
    });
    if (hit != null && nearby && scroll.hasClients) {
      scroll.jumpTo(
          (rows.indexOf(hit) * 40.0).clamp(0, scroll.position.maxScrollExtent));
    }
  }

  Widget action(String id, String zh, String en, {bool primary = false}) =>
      StudioAction(t(zh, en), commandIcon(id), () => widget.run(id),
          key: ValueKey('diffraction-$id'), primary: primary);

  Widget tools() => Wrap(spacing: 4, runSpacing: 4, children: [
        if (profile.multiple) ...[
          action('xrd', '晶相与仪器', 'Phases & instrument', primary: true),
          action('xrd.annotate', '标注 hkl', 'Label hkl'),
        ] else if (profile.simulation)
          action('xrd.compare', '比对实测谱', 'Compare profile', primary: true)
        else
          action('xrd.difference', '计算差谱', 'Difference', primary: true),
        action('source', '原件', 'Source'),
        action('publication', '排版出图', 'Publish'),
        if (widget.expert) action('result.csv', '导出表格', 'Export table'),
        action('doc.info', '参数', 'Inspector'),
      ]);

  Widget chart(ColorScheme c, double height) {
    final p = profile;
    if (p.domain == null)
      return StudioNotice(t('当前版本缺少可显示的角度坐标。', 'No angles in this record.'),
          warning: true);
    final v = p.view;
    final lines = <ReviewLine>[];
    final names = <String>[];
    void add(String label, List x, Object? y, int color) {
      if (y is! List || y.isEmpty) return;
      names.add(label);
      lines.add(ReviewLine(x, y, reviewColor(c, color)));
    }

    if (v != null) {
      add(t('实测', 'Measured'), p.x, v['measured'], 0);
      add(t('计算', 'Calculated'), p.x, v['calculated'], 1);
      add(t('背景', 'Background'), p.x, v['background'], 2);
    } else {
      for (final (i, series) in p.series.indexed) {
        final name = p.simulation
            ? t('模拟', 'Simulated')
            : switch (i) {
                0 => t('实测', 'Measured'),
                1 => p.residual == null
                    ? t('未对齐', 'Original simulation')
                    : t('对齐模拟', 'Aligned simulation'),
                _ => t('对齐模拟', 'Aligned simulation'),
              };
        add(name, series['x'] ?? [], series['y'], i);
      }
    }
    final diff = p.residual;
    final residual = diff?['y'] is List
        ? ReviewLine(diff!['x'] ?? p.x, diff['y'], reviewColor(c, 4))
        : null;
    final index = at == null ? null : p.indexOf(at!);
    final lanes = p.multiple
        ? p.phases.length
        : p.sticks.isEmpty
            ? 0
            : 1;
    final axis = zoom ?? p.domain!;
    final unit = p.data['ylabel'] ?? '%';
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Wrap(
          spacing: 15,
          runSpacing: 4,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            for (final (i, line) in lines.indexed)
              ReviewLegend(names[i], line.color),
            if (lanes > 0)
              Text(t('棒图 · 相内相对强度', 'Sticks · relative per phase'),
                  style: const TextStyle(fontSize: 12)),
            if (zoom != null)
              StudioAction(t('全角度', 'Full range'), Icons.zoom_out_map,
                  () => setState(() => zoom = null))
            else if (at != null)
              StudioAction(t('局部放大', 'Zoom in'), Icons.zoom_in, () {
                final radius = (axis.$2 - axis.$1) / 14;
                setState(() => zoom = (
                      math.max(axis.$1, at! - radius),
                      math.min(axis.$2, at! + radius)
                    ));
              }),
          ]),
      AnalysisPlot(
          key: const Key('xrd-profile'),
          height: height + 13 * lanes,
          domain: axis,
          lines: lines,
          xTitle: '2θ (°)',
          yTitle: t('强度 · $unit', 'Intensity · $unit'),
          at: at,
          pickX: pickAngle,
          pickStick: _stick,
          activeLane: picked == null || picked!.predicted == null ? null :
              p.multiple ? (picked!.phase ?? 0)-1 : 0,
          activeStickX: picked?.predicted,
          onRange: (interval) {
            if (p.indexOf(interval.$2) <= p.indexOf(interval.$1)) return;
            setState(() {
              zoom=interval;
              if (at != null && (at! < interval.$1 || at! > interval.$2)) {
                at=null;
                picked=null;
              }
            });
          },
          onReset: () => setState(()=>zoom=null),
          bandIdentity: (widget.asset['id'],widget.result['id'],filter),
          lanes: lanes,
          sticks: p.sticks,
          difference: residual,
          residualTitle:
              t('差谱 · 实测 − 计算', 'Difference · measured − calculated')),
      if (index != null)
        SelectableText(
            [
              if (p.preview) t('预览点', 'Preview point'),
              '2θ ${reading(p.x[index], digits: 8)}°',
              for (final (i, line) in lines.indexed)
                if (_ordinate(line,index) case final value?)
                  '${names[i]} ${reading(value)}',
              if (residual != null)
                '${t("差值", "Difference")} ${reading(_ordinate(residual,index))}',
            ].join('   ·   '),
            style: const TextStyle(
                fontSize: 12.5, fontFeatures: [FontFeature.tabularFigures()]))
      else
        Text(
            p.preview
                ? t('点选读取预览点，出图使用完整网格。选择反射可查看角度。',
                    'Read preview points here. Output uses the full grid.')
                : t('点选曲线读取采样值，或选择反射查看角度。',
                    'Select a point to read the profile or choose a reflection.'),
            style: TextStyle(fontSize: 12, color: c.onSurfaceVariant)),
    ]);
  }

  Widget table(ColorScheme c, double width) {
    final p = profile;
    final rows = visible;
    final missing = p.rows.where((r) => r.unmatched).length;
    final ambiguous = p.rows.where((r) => r.ambiguous).length;
    final narrow = width < 530;
    Widget tab(String id, String title, IconData icon) =>
        StudioAction(title, icon, () {
          setState(() {
            filter = id;
            picked = null;
            at = null;
          });
          if (scroll.hasClients) scroll.jumpTo(0);
        }, selected: id == filter, key: ValueKey('reflection-$id'));
    Widget fields([Reflection? row]) {
      final entries = <String>[
        if (!narrow && p.multiple)
          row == null ? t('相', 'Phase') : '${row.phase ?? "—"}',
        row == null ? 'hkl' : row.hkl,
        row == null ? t('预测 °', 'Pred. °') : reading(row.predicted, digits: 7),
        if (!p.simulation) ...[
          if (!narrow)
            row == null
                ? t('实测 °', 'Obs. °')
                : reading(row.measured, digits: 7),
          row == null ? 'Δ 2θ (°)' : reading(row.offset, digits: 4),
          row == null ? t('状态', 'Status') : row.label(widget.english),
        ] else
          row == null ? 'I (%)' : reading(row.intensity),
      ];
      return Row(children: [
        for (final (i, v) in entries.indexed)
          Expanded(
              flex: i == 0 && p.multiple && !narrow ? 1 : 3,
              child: Tooltip(
                  message: v,
                  child: Text(v,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                          fontSize: 12.5,
                          fontWeight:
                              row == null ? FontWeight.w700 : FontWeight.w400,
                          fontFeatures: const [FontFeature.tabularFigures()],
                          color:
                              i == entries.length - 1 && row?.unmatched == true
                                  ? c.error
                                  : null)))),
      ]);
    }

    final selected = picked;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Wrap(spacing: 5, runSpacing: 3, children: [
        tab('all', t('全部 · ${p.rows.length}', 'All · ${p.rows.length}'),
            Icons.view_list),
        if (!p.simulation)
          tab('missing', t('未匹配 · $missing', 'Unmatched · $missing'),
              Icons.link_off),
        if (ambiguous > 0)
          tab('ambiguous', t('多解或平顶 · $ambiguous', 'Ambiguous · $ambiguous'),
              Icons.alt_route),
      ]),
      if (selected != null)
        Padding(
            padding: const EdgeInsets.symmetric(vertical: 5),
            child: SelectableText(
                [
                  if (selected.phase != null) '#${selected.phase}',
                  'hkl ${selected.hkl}',
                  'd ${reading(selected.raw['d (Å)'] ?? selected.raw['d'])} Å',
                  'I ${reading(selected.intensity)} %',
                  if (!p.simulation)
                    '${t("实测", "Observed")} ${reading(selected.measured, digits: 8)}°',
                  selected.label(widget.english),
                ].join('   ·   '),
                style: const TextStyle(fontSize: 13))),
      Container(
          color: c.surfaceContainer,
          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
          child: fields()),
      if (rows.isEmpty)
        Padding(
            padding: const EdgeInsets.all(12),
            child: Text(t('无对应记录', 'No matching records')))
      else
        SizedBox(
            height: math.min(205, rows.length * 40).toDouble(),
            child: Scrollbar(
                controller: scroll,
                child: ListView.builder(
                    controller: scroll,
                    itemCount: rows.length,
                    itemExtent: 40,
                    itemBuilder: (_, i) {
                      final row = rows[i];
                      return Material(
                          color: picked == row ? c.primaryContainer : c.surface,
                          child: InkWell(
                              key: ValueKey(('reflection', filter, i)),
                              onTap: () => choose(row),
                              child: Padding(
                                  padding:
                                      const EdgeInsets.symmetric(horizontal: 8),
                                  child: fields(row))));
                    }))),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final c = Theme.of(context).colorScheme;
    final p = profile;
    return Material(child: LayoutBuilder(builder: (ctx, box) {
      final chartHeight = (box.maxHeight * .49)
          .clamp(p.residual == null ? 196.0 : 278.0, 530.0);
      return ListView(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
          children: [
            tools(),
            const SizedBox(height: 7),
            Text(
                p.multiple
                    ? t('定性对照 · 权重不代表相含量',
                        'Qualitative comparison · weights are not phase fractions')
                    : p.simulation
                        ? t('模拟反射 · 未加入实测谱',
                            'Simulated reflections · no measured profile')
                        : p.residual == null
                            ? t('峰位比对 · 需单独计算差谱',
                                'Peak comparison · compute the difference separately')
                            : t('实测与模拟差值 · 仅供目视比较',
                                'Measured minus simulated · visual comparison only'),
                style: Theme.of(context).textTheme.titleSmall),
            const SizedBox(height: 5),
            chart(c, chartHeight),
            const Divider(),
            table(c, box.maxWidth),
            if (p.data['warnings'] case final List warnings)
              for (final warning in warnings)
                Padding(
                    padding: const EdgeInsets.only(top: 8),
                    child: StudioNotice('$warning', warning: true)),
          ]);
    }));
  }
}

class DiffractionInspector extends StatelessWidget {
  const DiffractionInspector(
      {super.key,
      required this.asset,
      required this.result,
      required this.english,
      required this.metadata});
  final Map asset, result;
  final bool english;
  final Widget metadata;
  String t(String zh, String en) => english ? en : zh;
  Widget value(String zh, String en, Object? v) => StudioValue(t(zh, en), v);

  @override
  Widget build(BuildContext context) {
    final p = _Profile(result);
    final params = p.params;
    final Map instrument = params['instrument'] ?? {};
    final measured = p.inputs.where((r) => r['kind'] == 'xrd').firstOrNull;
    final Map conditions = measured?['conditions'] ?? {};
    final references = p.inputs.where((r) => r['kind'] == 'structure').toList();
    final bg = switch (params['background']) {
      'linear' || 'linear_endpoints' => t('端点连线', 'Linear endpoints'),
      'snip' => 'SNIP',
      'none' => t('不扣背景', 'None'),
      _ => null,
    };
    final phaseCount = math.max(references.length, p.phases.length);
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      StudioHeading(t('衍射方法', 'Diffraction method'), operation: true,
          icon: commandIcon('doc.info')),
      if (!p.simulation) ...[
        value(
            '实测谱',
            'Profile',
            measured?['name'] ??
                (asset['kind'] == 'xrd' ? asset['name'] : null)),
        value('测点 · 测次', 'Point · run',
            '${conditions["point"] ?? "—"} / ${conditions["run"] ?? "—"}'),
        value('仪器', 'Instrument', conditions['instrument']),
        value('温度 (°C)', 'Temperature (°C)', conditions['temperature_c']),
      ],
      value('方案', 'Profile name', instrument['name']),
      value(
          '辐射源',
          'Radiation',
          instrument['radiation'] ??
              conditions['radiation'] ??
              t('未记录', 'Unspecified')),
      value('波长 (Å)', 'Wavelength (Å)',
          instrument['wavelength'] ?? params['wavelength']),
      value('范围 2θ (°)', 'Range 2θ (°)',
          '${reading(params["lo"], digits: 7)} – ${reading(params["hi"], digits: 7)}'),
      value(p.residual != null && !p.multiple ? '差谱步宽 (°)' : '网格步宽 (°)',
          'Grid spacing (°)', p.spacing),
      value(p.simulation ? '模拟点数' : '采样点',
          p.simulation ? 'Simulation points' : 'Points', p.pointCount),
      if (p.preview) value('预览点数', 'Preview points', p.x.length),
      if (!p.simulation) value('背景', 'Background', bg),
      if (instrument['caglioti'] case final List factors)
        StudioValue('U · V · W (°²)', factors.join(' · '))
      else
        StudioValue('FWHM (°)', instrument['fwhm'] ?? params['fwhm']),
      if (instrument['zero'] != null)
        value('零点偏移 (°)', 'Zero shift (°)', instrument['zero']),
      if (params['tolerance'] != null)
        value('容差 (°)', 'Tolerance (°)', params['tolerance']),
      if (params['intensity_scale'] != null)
        value('强度系数', 'Intensity scale', reading(params['intensity_scale'])),
      if (params['alignment_shift'] != null)
        value('对齐偏移 (°)', 'Alignment shift (°)',
            reading(params['alignment_shift'])),
      if (p.data['metrics'] case final Map metrics) ...[
        value('相关系数', 'Correlation', reading(metrics['r'])),
        value('峰位命中', 'Peak matches',
            '${metrics["hit"] ?? "—"} / ${metrics["total"] ?? "—"}'),
      ],
      const Divider(),
      StudioHeading(t('参考晶相', 'Reference phases'), operation: true,
          icon: commandIcon('structure')),
      for (int i = 0; i < phaseCount; i++) ...[
        Builder(builder: (_) {
          final source = references.elementAtOrNull(i);
          final phase = p.phases.elementAtOrNull(i);
          final method = (params['phases'] as List?)?.elementAtOrNull(i);
          return Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                SelectableText(
                    '#${i + 1}  ${source?["name"] ?? phase?["name"] ?? "—"}',
                    style: TextStyle(
                        color:
                            reviewColor(Theme.of(context).colorScheme, i + 2),
                        fontWeight: FontWeight.w600)),
                value(
                    '样品 ID',
                    'Sample ID',
                    _short(source?['project'] ??
                        method?['project'] ??
                        result['project'])),
                value(
                    '文件 ID', 'File ID', _short(source?['id'] ?? method?['id'])),
                value('晶胞', 'Unit cell',
                    _cell(phase?['cell'] ?? asset['metadata']?['cell'])),
                if (method != null)
                  value('显示权重', 'Display weight', method['weight']),
                if (source?['sha256'] != null)
                  StudioValue('SHA-256', source?['sha256'], copy: true),
              ]);
        }),
        const Divider(),
      ],
      ExpansionTile(
          tilePadding: EdgeInsets.zero,
          title: Text(t('完整来源与参数', 'Provenance and settings')),
          children: [metadata])
    ]);
  }
}
