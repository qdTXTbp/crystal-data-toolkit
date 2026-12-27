import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'analysis_plot.dart';
import 'command_icons.dart';
import 'studio_controls.dart';

/// A read-only view of the archived model. Never estimate a missing unknown by
/// evaluating a displayed regression line, nor infer validation from high R².
class CalibrationRecord {
  CalibrationRecord(this.result);
  final Map result;
  late final bool pls = result['operation'] == 'pls';
  late final Map data = result['data'];
  late final Map method = data[result['operation']] ?? {};
  late final Map metrics = data['metrics'] ?? {};
  late final List<Map> rows =
      (data['rows'] as List? ?? []).whereType<Map>().toList();
  late final List range = method['range'] is List ? method['range'] : [];
  late final double? low = finiteReading(range.firstOrNull),
      high = finiteReading(range.elementAtOrNull(1));
  late final String unit = method['unit'] ?? '—';
  late final Map? reconstruction = method['reconstruction'];
  bool get hasRange => low != null && high != null && high! > low!;
  bool get valid =>
      hasRange &&
      method['qc_status'] == 'pass' &&
      (reconstruction == null || reconstruction!['status'] == 'pass') &&
      (!pls ||
          (method['test_status'] == 'pass' &&
              (finiteReading(metrics['q2']) ?? 0) > 0 &&
              (method['gates'] as List? ?? []).isEmpty));
  int count(String role) => rows.where((row) => row['role'] == role).length;
  bool inRange(double value) =>
      hasRange &&
      value >= low! - low!.abs() * 1e-12 &&
      value <= high! + high!.abs() * 1e-12;

  double? estimate(Map row) {
    final y = finiteReading(row['predicted']);
    if (row['role'] != 'unknown') return y;
    if (!valid ||
        y == null ||
        !inRange(y) ||
        (pls && (finiteReading(row['distance']) ?? double.infinity) > 1))
      return null;
    return y;
  }

  String withheld(Map row, bool english) {
    String t(String zh, String en) => english ? en : zh;
    if (reconstruction != null && reconstruction!['status'] != 'pass')
      return t('重建未通过', 'Reconstruction failed');
    if (method['qc_status'] != 'pass') {
      return method['qc_status'] == 'fail'
          ? t('质控未通过', 'QC failed')
          : t('缺少独立质控', 'Independent QC missing');
    }
    if (pls && method['test_status'] != 'pass')
      return t('独立测试未通过或不足', 'Independent test failed or missing');
    if (pls && (finiteReading(metrics['q2']) ?? 0) <= 0)
      return t('交叉验证未通过', 'Cross-validation failed');
    if (!hasRange) return t('缺少标定范围', 'Missing calibration range');
    if (!valid) return t('验证未通过', 'Validation failed');
    if (pls && (finiteReading(row['distance']) ?? double.infinity) > 1)
      return t('谱域外或距离缺失', 'Outside spectral domain or distance missing');
    if (row['predicted'] != null || '${row["status"]}'.contains('范围'))
      return t('超出标定范围，不外推', 'Outside calibration range');
    return t('缺少有效预测', 'No valid prediction');
  }
}

class CalibrationReview extends StatefulWidget {
  const CalibrationReview(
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
  State<CalibrationReview> createState() => _CalibrationReviewState();
}

class _CalibrationReviewState extends State<CalibrationReview> {
  late CalibrationRecord record = CalibrationRecord(widget.result);
  int? selected;
  String filter = 'all';
  bool showCV = true;
  String t(String zh, String en) => widget.english ? en : zh;
  String role(String id) => switch (id) {
        'standard' => t('标准', 'Train'),
        'qc' => t('独立质控', 'QC'),
        'test' => t('独立测试', 'Test'),
        'blank' => t('空白', 'Blank'),
        'unknown' => t('未知', 'Unknown'),
        _ => t('全部', 'All'),
      };
  String status(Object? value) => switch (value) {
        'pass' => t('通过', 'Pass'),
        'fail' => t('失败', 'Fail'),
        _ => t('缺失', 'Missing'),
      };
  @override
  void didUpdateWidget(covariant CalibrationReview old) {
    super.didUpdateWidget(old);
    if (old.result != widget.result) {
      record = CalibrationRecord(widget.result);
      selected = null;
      filter = 'all';
    }
  }

  Widget tools() {
    Widget action(String id, String title, {bool enabled = true}) =>
        StudioAction(
            title, commandIcon(id), enabled ? () => widget.run(id) : null,
            key: ValueKey('calibration-$id'));
    return Wrap(spacing: 4, runSpacing: 4, children: [
      action(record.pls ? 'pls' : 'quant', t('新建标定', 'New calibration')),
      action('result.predict', t('沿用模型', 'Reuse model'), enabled: record.valid),
      action('result.drift', t('质控趋势', 'QC trend')),
      action('publication', t('排版出图', 'Publish')),
      if (widget.expert)
        action('result.json', t('导出结果 JSON', 'Export result JSON')),
    ]);
  }

  Widget summary(ColorScheme c) {
    final p = record, metrics = p.metrics;
    final version = widget.result['params']?['provenance']?['version'] ?? '—';
    final qc = status(p.method['qc_status']);
    final name = p.pls ? 'PLS1' : t('线性外标', 'External calibration');
    final unit = p.unit;
    final span = p.hasRange
        ? '${reading(p.low, digits: 7)} – ${reading(p.high, digits: 7)} $unit'
        : '—';
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Wrap(
          spacing: 16,
          runSpacing: 3,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            Text('${p.method["analyte"] ?? "—"} · $name v$version',
                style: Theme.of(context).textTheme.titleMedium),
            Text(t('标定范围  $span', 'Range  $span')),
            Text('QC · $qc',
                style: TextStyle(
                    fontWeight: FontWeight.w700,
                    color: p.method['qc_status'] == 'pass'
                        ? reviewColor(c, 2)
                        : c.error)),
            if (p.pls)
              Text('${role("test")} · ${status(p.method["test_status"])}',
                  style: TextStyle(
                      color:
                          p.method['test_status'] == 'pass' ? null : c.error)),
          ]),
      Wrap(spacing: 14, runSpacing: 4, children: [
        for (final key in [
          'standard',
          if (p.pls) 'test',
          if (!p.pls) 'blank',
          'qc',
          'unknown'
        ])
          Text('${role(key)}  ${p.count(key)}'),
        if (p.pls) ...[
          Text('${t("训练组", "Groups")}  ${metrics["groups"] ?? "—"}'),
          Text(
              '${t("交叉验证", "CV")}  ${metrics["folds"] ?? "—"} ${t("折", "folds")}'),
        ]
      ]),
      const SizedBox(height: 6),
      if (!p.valid)
        StudioNotice(
            '${p.withheld(const {}, widget.english)} · ${t("不报告未知样浓度", "Unknown estimates withheld")}',
            error: true),
      if (p.valid && p.count('unknown') > 0)
        for (final row in p.rows.where((r) => r['role'] == 'unknown').take(3))
          Builder(builder: (_) {
            final predicted = p.estimate(row);
            return Text(
                '${row["name"] ?? role("unknown")}   ${predicted == null ? p.withheld(row, widget.english) : "${reading(predicted, digits: 6)} $unit"}',
                style: TextStyle(
                    color: predicted == null ? c.error : reviewColor(c, 2),
                    fontWeight: FontWeight.w600));
          }),
      if (p.count('unknown') > 3)
        Text(t('点击「未知」核对全部结果。', 'Select Unknown to review all estimates.')),
    ]);
  }

  Widget calibrationPlot(ColorScheme c, double height) {
    final p = record, metrics = p.metrics;
    if (!p.hasRange) return const SizedBox.shrink();
    final lower = p.low!, upper = p.high!;
    double xmin = lower, xmax = upper;
    final slope = finiteReading(metrics['slope']),
        intercept = finiteReading(metrics['intercept']);
    final dots = <ReviewPoint>[], residuals = <ReviewPoint>[];
    for (final (i, row) in p.rows.indexed) {
      final x = finiteReading(row['reference']);
      if (x == null || row['role'] == 'unknown' || row['role'] == 'blank')
        continue;
      xmin = math.min(xmin, x);
      xmax = math.max(xmax, x);
      final symbol =
          switch (row['role']) { 'standard' => 0, 'test' => 1, _ => 2 };
      final y = p.pls ? p.estimate(row) : finiteReading(row['response']);
      if (y != null)
        dots.add(ReviewPoint(x, y, i, symbol, reviewColor(c, symbol)));
      final delta = finiteReading(row['residual']);
      if (delta != null)
        residuals.add(ReviewPoint(x, delta, i, symbol, reviewColor(c, symbol)));
      final cv = finiteReading(row['cv_predicted']);
      if (p.pls && showCV && cv != null) {
        dots.add(ReviewPoint(x, cv, i, 3, reviewColor(c, 3)));
        residuals.add(ReviewPoint(x, cv - x, i, 3, reviewColor(c, 3)));
      }
    }
    final span = xmax - xmin;
    if (dots.isEmpty || span <= 0 || !span.isFinite)
      return StudioNotice(t('缺少有效标准点。', 'No valid reference points.'),
          warning: true);
    final unit = p.pls ? p.unit : p.method['response_unit'] ?? '—';
    final yTitle =
        p.pls ? t('预测浓度', 'Predicted concentration') : t('响应', 'Response');
    final line = p.pls
        ? [lower, upper]
        : slope != null && intercept != null
            ? [slope * lower + intercept, slope * upper + intercept]
            : null;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Wrap(
          spacing: 14,
          runSpacing: 4,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            for (final (symbol, key) in ['standard', 'test', 'qc'].indexed)
              if (p.count(key) > 0)
                ReviewLegend(role(key), reviewColor(c, symbol), symbol: symbol),
            if (line != null)
              ReviewLegend(
                  p.pls ? 'y = x' : t('标定直线', 'Calibration'), c.outline),
            if (p.pls)
              StudioAction(t('折外预测', 'Out-of-fold'), Icons.diamond_outlined,
                  () => setState(() => showCV = !showCV),
                  key: const Key('calibration-cv'), selected: showCV),
          ]),
      AnalysisPlot(
          key: const Key('calibration-chart'),
          domain: (xmin - span * .04, xmax + span * .04),
          xTitle: '${t("标称浓度", "Reference concentration")} · ${p.unit}',
          yTitle: '$yTitle · $unit',
          height: height,
          residualTitle: p.pls
              ? t('残差 · 预测 − 标称 ($unit)',
                  'Residual · prediction − reference ($unit)')
              : t('标准样残差 · 响应 − 拟合 ($unit)',
                  'Standards · response − fit ($unit)'),
          points: dots,
          residuals: residuals,
          selected: selected,
          lines: [
            if (line != null) ReviewLine([lower, upper], line, c.outline)
          ],
          pickPoint: (i) => setState(() {
                selected = i;
                filter = 'all';
              })),
      Text(
          [
            'R²  ${reading(metrics["r2"])}',
            if (p.pls) ...[
              'Q²  ${reading(metrics["q2"])}',
              'RMSECV  ${reading(metrics["rmsecv"])} $unit',
              'RMSEP  ${reading(metrics["rmsep"])} $unit',
            ] else ...[
              '${t("斜率", "Slope")}  ${reading(slope)}',
              '${t("截距", "Intercept")}  ${reading(intercept)}',
              '${t("残差标准差", "Residual SD")}  ${reading(metrics["s"])} $unit',
            ]
          ].join('   ·   '),
          style: const TextStyle(
              fontSize: 12.5, fontFeatures: [FontFeature.tabularFigures()])),
    ]);
  }

  Widget table(ColorScheme c, double width) {
    final p = record;
    final entries = p.rows.indexed
        .where((entry) => filter == 'all' || entry.$2['role'] == filter)
        .toList();
    final focus = selected;
    final current = focus == null ? null : p.rows.elementAtOrNull(focus);
    final unit = p.unit;
    final compact = width < 490;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Wrap(spacing: 4, runSpacing: 4, children: [
        for (final (key, icon) in const [
          ('all', Icons.view_list),
          ('unknown', Icons.help_outline),
          ('qc', Icons.verified_outlined),
          ('test', Icons.assignment_turned_in_outlined),
          ('standard', Icons.science_outlined),
          ('blank', Icons.water_drop_outlined),
        ])
          if (key == 'all' || p.count(key) > 0)
            StudioAction(
                role(key),
                icon,
                () => setState(() {
                      filter = key;
                      selected = null;
                    }),
                key: ValueKey('model-$key'),
                selected: key == filter),
      ]),
      if (current != null) ...[
        StudioHeading('${current["name"] ?? "—"} · ${role(current["role"])}',
            icon: Icons.location_searching),
        SelectableText([
          if (current['group'] != null)
            '${t("材料组", "Group")} ${current["group"]}',
          if (current['reference'] != null)
            '${t("标称", "Reference")} ${reading(current["reference"], digits: 7)} $unit',
          if (p.estimate(current) case final value?)
            '${t("反算", "Estimate")} ${reading(value, digits: 7)} $unit',
          if (current['role'] == 'unknown' && p.estimate(current) == null)
            p.withheld(current, widget.english),
          if (!p.pls && current['response'] != null)
            '${t("响应", "Response")} ${reading(current["response"])} ${p.method["response_unit"] ?? ""}',
          if (current['residual'] != null && current['role'] != 'unknown')
            '${t("残差", "Residual")} ${reading(current["residual"])}',
          if (p.pls && current['fold'] != null)
            '${t("折外预测", "CV")} #${current["fold"]} · ${reading(current["cv_predicted"])} $unit',
          if (current['recovery_pct'] != null)
            '${t("回收率", "Recovery")} ${reading(current["recovery_pct"])}%',
          if (p.pls && current['distance'] != null)
            '${t("谱距 / 限值", "Distance / limit")} ${reading(current["distance"])}',
        ].join('   ·   ')),
      ],
      const SizedBox(height: 4),
      SizedBox(
          height:
              math.min(241, entries.length * (compact ? 82 : 61)).toDouble(),
          child: ListView.builder(
              key: ValueKey(filter),
              primary: false,
              itemCount: entries.length,
              itemBuilder: (ctx, i) {
                final (index, row) = entries[i];
                final value = p.estimate(row);
                final held = row['role'] == 'unknown' && value == null;
                final state = held
                    ? p.withheld(row, widget.english)
                    : row['status'] ?? '—';
                final measure = row['role'] == 'standard' && !p.pls
                    ? '${reading(row["response"])} ${p.method["response_unit"] ?? ""}'
                    : value == null
                        ? '—'
                        : '${reading(value, digits: 6)} $unit';
                final title = '${role(row["role"])}  ·  ${row["name"] ?? "—"}';
                return Material(
                    color: index == selected ? c.primaryContainer : c.surface,
                    child: InkWell(
                        key: ValueKey(('calibration-row', index)),
                        onTap: () => setState(() => selected = index),
                        child: Padding(
                            padding: const EdgeInsets.symmetric(
                                vertical: 7, horizontal: 8),
                            child: Column(
                                crossAxisAlignment: CrossAxisAlignment.stretch,
                                children: [
                                  if (compact) ...[
                                    Text(title),
                                    Text(measure)
                                  ] else
                                    Row(children: [
                                      Expanded(
                                          child: Text(title,
                                              maxLines: 1,
                                              overflow: TextOverflow.ellipsis)),
                                      Text(measure,
                                          style: const TextStyle(fontFeatures: [
                                            FontFeature.tabularFigures()
                                          ])),
                                    ]),
                                  Text(
                                      [
                                        if (row['group'] != null)
                                          '${row["group"]}',
                                        '$state',
                                        if (row['recovery_pct'] != null)
                                          '${reading(row["recovery_pct"])} %',
                                        if (p.pls && row['fold'] != null)
                                          'CV #${row["fold"]} · ${reading(row["cv_predicted"])} $unit',
                                      ].join('  ·  '),
                                      style: TextStyle(
                                          fontSize: 12.5,
                                          color: held
                                              ? c.error
                                              : c.onSurfaceVariant)),
                                ]))));
              })),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final c = Theme.of(context).colorScheme;
    final p = record;
    final m = p.method;
    return Material(child: LayoutBuilder(builder: (ctx, box) {
      return ListView(
          padding: const EdgeInsets.symmetric(horizontal: 13, vertical: 8),
          children: [
            tools(),
            const SizedBox(height: 7),
            summary(c),
            const SizedBox(height: 6),
            calibrationPlot(c, (box.maxHeight * .48).clamp(268.0, 470.0)),
            const Divider(),
            table(c, box.maxWidth),
            if (p.pls) ...[
              StudioHeading(t('分组交叉验证', 'Grouped cross-validation')),
              for (final f in m['validation'] ?? [])
                StudioValue(
                    '${t("验证折", "Fold")} ${f["fold"]} · RMSE ${reading(f["rmse"])}',
                    '${t("训练组", "Groups trained")} ${f["train_groups"]} · ${t("留出", "Held out")} ${(f["held_out"] as List? ?? []).join(", ")}'),
              StudioValue(t('潜变量数', 'Components'), p.metrics['components']),
              StudioValue('RMSEC', reading(p.metrics['rmsec'])),
              StudioValue(t('独立测试偏差', 'Test bias'), reading(p.metrics['bias'])),
            ] else ...[
              StudioValue(t('空白均值', 'Blank mean'), reading(m['blank_mean'])),
              StudioValue(
                  t('斜率标准误', 'Slope SE'), reading(p.metrics['slope_err'])),
              StudioValue(t('截距标准误', 'Intercept SE'),
                  reading(p.metrics['intercept_err'])),
            ],
            StudioValue(
                t('回收率容差 (%)', 'Recovery tolerance (%)'), m['tolerance_pct']),
            if (m['source'] case final Map source)
              StudioValue(t('沿用标定', 'Saved calibration'),
                  'v${source["version"]} · ${source["result"]}',
                  copy: true),
            StudioValue(t('算法', 'Method'), m['algorithm']),
            StudioValue('Model SHA-256', m['model_sha256'], copy: true),
            for (final warning in p.data['warnings'] ?? [])
              Padding(
                  padding: const EdgeInsets.only(top: 7),
                  child: StudioNotice('$warning', warning: true)),
          ]);
    }));
  }
}
