import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/material.dart';

import '../api.dart';
import 'api_payloads.dart';

/// A missing or different interval cannot stand in for the selected data.
void checkCurveWindow(Map response, List<double>? interval) {
  final actual = response['window'];
  if (response.containsKey('window') &&
      (interval == null
          ? actual == null
          : actual is List &&
              actual.length == 2 &&
              interval.first == actual.first &&
              interval.last == actual.last)) {
    return;
  }
  throw const FormatException('返回范围与当前光谱不一致，请重新选择区间。');
}

final _digest = RegExp(r'^[a-f0-9]{64}$');

/// Retain the fingerprint only for the most recent successfully rendered
/// chart. The workspace dialog and the regular chart tab have separate state.
class QuickChartPreview {
  int _request = 0;
  String? _stamp;
  Map? composition;

  Future<Uint8List> load(Api api, String url, String? version) async {
    final request = ++_request;
    _stamp = null;
    composition = null;
    final q = Uri.parse(url).queryParameters;
    final data = await api.getJson(ToolCall('/api/chart', {
      ...q,
      'meta': '1',
      if (version != null) 'source_sha256': version,
    }).url) as Map;
    checkCurveWindow(data, manualWindow(q['xmin'] ?? '', q['xmax'] ?? ''));
    final stamp = data['chart_preview'];
    if (stamp is! String || !_digest.hasMatch(stamp)) {
      throw const FormatException('图表来源未确认，请重新绘图。');
    }
    final bytes = base64Decode(data['png'] as String);
    if (request == _request) {
      _stamp = stamp;
      composition = data['composition'] as Map?;
    }
    return bytes;
  }

  String get stamp {
    if (_stamp == null) throw const FormatException('请先完成图表预览，再导出。');
    return _stamp!;
  }
}

/// Includes the actual request because the plotting dialog may have its own
/// applied window. Neither the current camera nor an edited field can replace it.
class QuickCurveSummary {
  final Uri request;
  final List<String> names, versions;
  final List<int> counts;
  final String unit, confirmation;
  final List<double>? window;

  const QuickCurveSummary._(this.request, this.names, this.versions,
      this.counts, this.unit, this.confirmation, this.window);

  factory QuickCurveSummary.read(Uri request, Map data) {
    final q = request.queryParameters;
    final paths = q['paths']?.split('|') ?? [q['expected']!];
    if (q.containsKey('chart_preview') &&
        data['chart_preview'] != q['chart_preview']) {
      throw const FormatException('图表已变化，请重新预览后再导出。');
    }
    final sources = data['sources'];
    final points = data['counts'];
    final token = data['confirmation'];
    if (sources is! List ||
        sources.length != paths.length ||
        points is! List ||
        points.isEmpty ||
        points.any((n) => n is! int || n <= 0) ||
        (paths.length > 1 && paths.length != points.length) ||
        token is! String ||
        !_digest.hasMatch(token)) {
      throw const FormatException('未能核对来源与点数，请重新预览光谱。');
    }
    final names = <String>[], versions = <String>[];
    for (var i = 0; i < paths.length; i++) {
      final source = sources[i];
      final name = leafName(paths[i]);
      if (source is! Map ||
          source['name'] != name ||
          source['sha256'] is! String ||
          !_digest.hasMatch(source['sha256'] as String)) {
        throw const FormatException('导出来源与当前选择不一致，请重新预览。');
      }
      names.add(name);
      versions.add(source['sha256'] as String);
    }
    final interval = manualWindow(q['xmin'] ?? '', q['xmax'] ?? '');
    checkCurveWindow(data, interval);
    if (q.containsKey('lo') || q.containsKey('hi')) {
      checkCurveWindow(data, manualWindow(q['lo'] ?? '', q['hi'] ?? ''));
    }
    return QuickCurveSummary._(request, names, versions, points.cast<int>(),
        axisUnit(data), token, interval);
  }

  void checkSource(String? currentVersion) {
    final q = request.queryParameters;
    final paths = q['paths']?.split('|') ?? [q['expected']!];
    final i = paths.indexOf(q['expected']!);
    if (i >= 0 && currentVersion != null && versions[i] != currentVersion) {
      throw const FormatException('光谱版本与预览不符，请重新选择原件。');
    }
  }

  String get confirmedUrl => ToolCall(request.path, {
        ...request.queryParameters,
        'confirmation': confirmation,
      }).url;

  Future<bool> confirm(
    BuildContext context, {
    required bool english,
    required bool workbench,
    required bool selected,
    String? sample,
  }) async {
    String t(String zh, String en) => english ? en : zh;
    final q = request.queryParameters;
    final kind = q['type'];
    final ternary = kind == 'ternary';
    final scope = ternary
        ? t('整张成分表', 'Entire composition table')
        : window == null
            ? t('全谱', 'Full spectrum')
            : workbench
                ? t('工作台已应用范围', 'Applied plotting range')
                : selected
                    ? t('选区优先', 'Selected interval')
                    : t('当前视野', 'Visible range');
    final range = window == null
        ? scope
        : '$scope · ${window!.first} – ${window!.last} $unit';
    final format = switch (q['fmt']) {
      'peaks' => t('CSV 自动寻峰表 · 第一通道', 'CSV peak table · first channel'),
      'csv' => t('CSV · 原始采样点', 'CSV · original samples'),
      'xlsx' => t('Excel · 原始采样点和图表', 'Excel · original samples and chart'),
      'svg' => t('SVG · 矢量图', 'SVG · vector figure'),
      'png' => kind == null
          ? t('PNG · 位图', 'PNG · raster image')
          : t('PNG · 300 dpi 位图', 'PNG · 300 dpi image'),
      'pdf' => t('PDF · 300 dpi 位图', 'PDF · 300 dpi image'),
      _ => throw const FormatException('未知的导出格式。'),
    };
    final points = counts.toSet().length == 1
        ? (counts.length == 1
            ? t('${counts.first} 点', '${counts.first} points')
            : t('每条 ${counts.first} 点', '${counts.first} points each'))
        : t('各 ${counts.join(' / ')} 点',
            '${counts.join(' / ')} points respectively');
    final count = ternary
        ? t('1 份表格 · $points', '1 table · $points')
        : t('${names.length} 个文件 · ${counts.length} 条谱 · $points',
            'Files ${names.length} · Traces ${counts.length} · $points');
    final source = names.length == 1
        ? sample ?? t('快速文件', 'Quick file')
        : t('按勾选顺序', 'Checked files in order');
    const chartNames = {
      'line': '折线图', 'stem': '峰棒图', 'scatter': '散点图', 'bar': '峰强柱状图',
      'box': '箱线图', 'waterfall': '瀑布图', 'mirror': '镜像图', 'polar': '极坐标图',
      'diffraction': '衍射图', 'heatmap': '强度热图', 'ternary': '三元成分图',
    };
    final chart = kind == null ? '' : ' · ${english ? kind : chartNames[kind] ?? kind}';
    final items = [
      '$source · $count',
      '${t('范围', 'Range')} · $range',
      if (!ternary && window == null)
        '${t('横轴单位', 'Axis unit')} · ${english && unit == '单位未标明' ? 'unspecified' : unit}',
      '${t('格式', 'Format')} · $format$chart',
      if (!ternary &&
          !{'csv', 'xlsx'}.contains(q['fmt']) &&
          (kind == null || kind == 'stem' || kind == 'bar'))
        t('峰阈值 ${q['pthr']}% · 最小间距 ${q['pdist']} $unit',
            'Peak threshold ${q['pthr']}% · Min. separation ${q['pdist']} $unit'),
    ];
    return await showDialog<bool>(
          context: context,
          builder: (dialog) => AlertDialog(
            title: Text(t('确认导出', 'Confirm export')),
            scrollable: true,
            content: SizedBox(
                width: 460,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    for (final item in items)
                      Padding(
                          padding: const EdgeInsets.only(bottom: 6),
                          child: Text(item)),
                    const Divider(),
                    Text(
                        t('原件版本 · SHA-256 前 12 位',
                            'Source versions · SHA-256 prefixes'),
                        style: Theme.of(dialog).textTheme.labelMedium),
                    for (var i = 0; i < names.length; i++)
                      Text('${names[i]} · ${versions[i].substring(0, 12)}'),
                    const SizedBox(height: 12),
                    Text(t('下一步选择保存目录和文件名，原件保持不变。',
                        'Choose the destination and filename next. Source files stay unchanged.')),
                  ],
                )),
            actions: [
              TextButton(
                  onPressed: () => Navigator.pop(dialog, false),
                  child: Text(t('取消', 'Cancel'))),
              FilledButton(
                  onPressed: () => Navigator.pop(dialog, true),
                  child: Text(t('选择保存位置', 'Choose destination'))),
            ],
          ),
        ) ??
        false;
  }
}

/// The read-only summary never opens a picker. The export call still uses
/// Api's X-Crystal-Export header and the original native Save As workflow.
Future<String> exportQuickCurve({
  required BuildContext context,
  required Api api,
  required String url,
  required bool Function() current,
  required String? Function() version,
  required bool english,
  required bool selected,
  required bool workbench,
  String? sample,
}) async {
  void checkCurrent() {
    if (!current()) {
      throw const FormatException('来源、区间或绘图参数已更改，请重新核对。');
    }
  }

  checkCurrent();
  final input = Uri.parse(url);
  final digest = version();
  final request = input.replace(queryParameters: {
    ...input.queryParameters,
    if (digest != null) 'source_sha256': digest,
  });
  final data = await api
      .getJson(ToolCall('/api/curve/summary', request.queryParameters).url);
  checkCurrent();
  if (!context.mounted) throw const ExportCancelled();
  final summary = QuickCurveSummary.read(request, data as Map);
  summary.checkSource(version());
  final accepted = await summary.confirm(context,
      english: english,
      workbench: workbench,
      selected: selected,
      sample: sample);
  if (!accepted) throw const ExportCancelled();
  checkCurrent();
  summary.checkSource(version());
  final result = await api.getJson(summary.confirmedUrl) as Map;
  final path = result['path'] ?? result['saved'];
  if (path is! String || path.trim().isEmpty) {
    throw const FormatException('未返回有效的导出位置，请检查目标目录。');
  }
  return path;
}
