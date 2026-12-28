import 'package:flutter/material.dart';
import '../api.dart';
import 'studio_controls.dart';
import 'import_advice.dart';
import 'workbench.dart' show chartMessage;
import 'research_labels.dart';
import 'studio_sources.dart' show sourceIcon;

const _previewPath = '/api/desktop/documents/inspect';
const textInputs = {'.csv', '.txt', '.dat', '.asc', '.xy', '.tsv', '.dpt'};
String inputName(String path) => path.split(RegExp(r'[\\/]')).last;
String inputSuffix(String path) {
  final name = inputName(path);
  final p = name.lastIndexOf('.');
  return p < 0 ? '' : name.substring(p).toLowerCase();
}

/// A suffix is only a routing hint. Parsers and column inspectors are the
/// authority for axes, blocks and techniques. Never infer IR from cm⁻¹ alone.
Set<String> compatibleInputs(String path) {
  final ext = inputSuffix(path);
  if (textInputs.contains(ext) || ext == '.xlsx')
    return {'raman', 'ir', 'uvvis', 'xrd', 'table'};
  if (ext == '.cif') return {'structure', 'gsas_cif'};
  if (ext == '.cif2') return {'structure'};
  if (const {'.jpeg', '.jpg', '.png'}.contains(ext)) return {'photo'};
  if (const {'.gsa', '.gsas', '.raw'}.contains(ext)) return {'xrd'};
  if (ext == '.opus' || RegExp(r'^\.\d{1,6}$').hasMatch(ext))
    return {'ir', 'raman', 'uvvis'};
  if (const {'.jws', '.jrs', '.spc', '.dx', '.jdx'}.contains(ext))
    return {'raman', 'ir', 'uvvis', 'xrd'};
  return {};
}

String kindLabel(String id, bool en) => switch (id) {
      'raman' => en ? 'Raman · cm⁻¹' : '拉曼 · cm⁻¹',
      'ir' => en ? 'IR · cm⁻¹' : '红外 · cm⁻¹',
      'uvvis' => 'UV–Vis–NIR · nm',
      'xrd' => en ? 'Powder XRD · 2θ (°)' : '粉末 XRD · 2θ (°)',
      'table' => en ? 'Worksheet · choose roles' : '数据表 · 自选列角色',
      'structure' => en ? 'Crystal structure · CIF' : '晶体结构 · CIF',
      'gsas_cif' => en ? 'GSAS-II exchange · CIF' : 'GSAS-II 精修交换 · CIF',
      'photo' => en ? 'Micrograph' : '显微照片',
      _ => id,
    };

class IntakePreview extends StatelessWidget {
  const IntakePreview(this.data,
      {super.key, required this.english, this.parsed = true});
  final Map data;
  final bool english, parsed;
  @override
  Widget build(BuildContext context) {
    final source = data['source_lines'] as List? ?? [];
    final rows = data['rows'] as List? ?? [];
    final encoding = data['encoding'] ?? '—';
    String t(String zh, String en) => english ? en : zh;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      if (source.isNotEmpty)
        ExpansionTile(
            tilePadding: EdgeInsets.zero,
            dense: true,
            title: Text('${t('原始文件预览', 'Source preview')} · $encoding',
                style: const TextStyle(fontSize: 13)),
            children: [
              _lines(context,
                  source.map((row) => '${row[0]}    ${row[1]}').join('\n'))
            ]),
      if (parsed && rows.isNotEmpty)
        ExpansionTile(
            tilePadding: EdgeInsets.zero,
            dense: true,
            title: Text(
                t('解析预览 · 行号取自原件', 'Parsed rows · original line numbers'),
                style: const TextStyle(fontSize: 13)),
            children: [
              _lines(
                  context,
                  rows
                      .map((row) =>
                          '${row[0]}    ${(row[1] as List).map((v) => v == '' ? '∅' : v).join('  │  ')}')
                      .join('\n'))
            ]),
    ]);
  }

  Widget _lines(BuildContext context, String text) => Container(
      width: double.infinity,
      padding: const EdgeInsets.all(10),
      color: Theme.of(context).colorScheme.surfaceContainer,
      child: SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: SelectableText(text,
              style: const TextStyle(
                  fontFeatures: [FontFeature.tabularFigures()],
                  fontSize: 13,
                  height: 1.55))));
}

typedef IntakeSelection = ({
  String kind,
  Map<String, String> reviewed,
  String? chart,
  bool header,
});

class DropReview extends StatefulWidget {
  const DropReview(
      {super.key,
      required this.api,
      required this.paths,
      required this.english,
      required this.sample,
      this.expectedSha256,
      this.automatic = false,
      this.workflow = false});
  final Api api;
  final List<String> paths;
  final String? sample, expectedSha256;
  final bool automatic, workflow;
  final bool english;
  @override
  State<DropReview> createState() => _DropReviewState();
}

class _DropReviewState extends State<DropReview> {
  late Set<String> options =
      widget.paths.map(compatibleInputs).reduce((a, b) => a.intersection(b));
  String? kind, chart;
  bool busy = false;
  Map? data;
  String? error;
  ImportAdvice? advice;
  final reviewed = <String, String>{};
  String t(String zh, String en) => widget.english ? en : zh;

  @override
  void initState() {
    super.initState();
    if (widget.workflow) options.removeAll({'gsas_cif', 'photo'});
    if (widget.paths.length > 500 ||
        widget.paths.toSet().length != widget.paths.length) {
      error = t('请选择至多 500 个不同的文件。', 'Select up to 500 distinct files.');
    } else if (options.isEmpty) {
      error = t('格式不受支持或不同技术混在一起。请分开拖入，未知变体可先在原厂工具导出带单位的文本。',
          'Unsupported or mixed file types. Drop compatible inputs together or export a text file with units from the instrument.');
    } else if (options.contains('photo') && widget.paths.length > 1) {
      error = t('显微照片请逐张打开，分别核对标尺。',
          'Open micrographs one at a time to confirm their scales.');
    } else {
      busy = true;
      _inspect();
    }
  }

  Future<void> _inspect() async {
    try {
      final hints = <Map>[];
      for (final path in widget.paths) {
        final text = textInputs.contains(inputSuffix(path));
        final snapshot = await widget.api.postJson(_previewPath, {
          'mode': text && !widget.automatic ? 'text' : 'identify',
          'path': path
        }) as Map;
        if (!mounted) return;
        if (snapshot['name'] != inputName(path) ||
            !RegExp(r'^[a-f0-9]{64}$')
                .hasMatch(snapshot['sha256']?.toString() ?? '')) {
          throw FormatException(
              t('预览与文件不符。', 'This preview does not match the file.'));
        }
        if (widget.expectedSha256 != null &&
            (widget.paths.length != 1 ||
                snapshot['sha256'] != widget.expectedSha256)) {
          throw FormatException(t('文件与参考库预览不一致。请重新核对并保存。',
              'The file differs from the reference preview. Review and save it again.'));
        }
        reviewed[path] = snapshot['sha256'];
        hints.add(snapshot['advice'] as Map? ?? const {});
        if (text && data == null) data = snapshot;
        if (widget.paths.length > 1) setState(() {});
      }
      advice = ImportAdvice.combine(options, hints);
      options = advice!.allowed;
      if (options.isEmpty) {
        error = t('文件对应不同测量技术或此入口不适用。请分批导入。',
            'Incompatible techniques or workflow. Import separately.');
      } else {
        kind = advice!.kind;
        if (!widget.workflow && kind == 'table' && advice!.charts.length == 1) {
          chart = advice!.charts.single;
        }
      }
    } catch (e) {
      if (!mounted) return;
      error = chartMessage(e.toString());
    }
    if (mounted) setState(() => busy = false);
  }

  @override
  Widget build(BuildContext context) {
    final photo = kind == 'photo';
    final sample = widget.sample;
    final one = widget.paths.length == 1;
    final hints = advice?.charts ?? const <String>[];
    final showCharts = kind == 'table' && hints.isNotEmpty && !widget.workflow;
    return AlertDialog(
        insetPadding: const EdgeInsets.all(16),
        scrollable: true,
        title: Text(widget.automatic
            ? t('文件识别与制图', 'Import and plot')
            : t('核对拖入的文件', 'Review dropped files')),
        content: SizedBox(
            width: 590,
            child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (busy)
                    LinearProgressIndicator(
                        value:
                            one ? null : reviewed.length / widget.paths.length),
                  if (!one) StudioValue(t('文件数', 'Files'), widget.paths.length),
                  if (one)
                    SelectableText(inputName(widget.paths.first),
                        style: const TextStyle(fontWeight: FontWeight.w600))
                  else
                    ExpansionTile(
                        title: Text(t('完整文件清单', 'All files')),
                        tilePadding: EdgeInsets.zero,
                        children: [
                          for (final p in widget.paths) SelectableText(p)
                        ]),
                  if (data != null) ...[
                    Text(one
                        ? '${data!['encoding']}  ·  ${data!['size']} B'
                        : '${data!['name']}  ·  ${data!['encoding']}  ·  ${data!['size']} B'),
                    IntakePreview(data!, english: widget.english),
                  ],
                  if (error != null)
                    StudioNotice(error!, error: true)
                  else ...[
                    if (advice != null)
                      StudioNotice(advice!.explanation(widget.english)),
                    if (!photo)
                      StudioValue(t('导入目标', 'Destination'),
                          sample ?? t('下一步命名新样品', 'Name a new sample next')),
                    if (photo)
                      StudioNotice(t('先看图，确认后再归档。每张照片单独校准。',
                          'Inspect the image before archiving. Calibrate each photograph separately.'))
                    else ...[
                      const SizedBox(height: 8),
                      StudioHeading(
                          t('选择测量技术与实际单位',
                              'Choose the technique and actual unit'),
                          icon: Icons.straighten),
                      Wrap(spacing: 8, runSpacing: 5, children: [
                        for (final k in options)
                          ChoiceChip(
                              key: ValueKey('drop-$k'),
                              avatar: Icon(sourceIcon(k), size: 18),
                              selected: kind == k,
                              label: Text(kindLabel(k, widget.english)),
                              onSelected: busy
                                  ? null
                                  : (_) => setState(() {
                                        if (kind != k) chart = null;
                                        kind = k;
                                      }))
                      ]),
                      const SizedBox(height: 8),
                      if (showCharts) ...[
                        StudioHeading(t('导入后打开', 'Open after import'),
                            icon: Icons.insights_outlined),
                        Wrap(spacing: 8, runSpacing: 5, children: [
                          for (final id in hints)
                            ChoiceChip(
                                key: ValueKey('suggest-chart-$id'),
                                label: Text((widget.english
                                    ? researchLabelsEn
                                    : researchLabels)[id]!),
                                selected: chart == id,
                                onSelected: (v) =>
                                    setState(() => chart = v ? id : null)),
                          ChoiceChip(
                              label: Text(t('仅导入', 'Import only')),
                              selected: chart == null,
                              onSelected: (_) => setState(() => chart = null)),
                        ]),
                      ],
                      if (advice == null || advice!.reason == 'unknown')
                        Text(t('保留原件，不自动换算单位或填补空值。',
                            'The source stays intact. No unit conversion or filling of missing values.')),
                    ]
                  ]
                ])),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context),
              child: Text(t('取消', 'Cancel'))),
          FilledButton(
              key: const Key('confirm-drop'),
              onPressed: kind == null || busy || error != null
                  ? null
                  : () => Navigator.pop<IntakeSelection>(context, (
                        kind: kind!,
                        reviewed: Map.unmodifiable(reviewed),
                        chart: showCharts ? chart : null,
                        header: kind == 'table' && advice?.header == true,
                      )),
              child: Text(
                  photo ? t('预览照片', 'Preview photo') : t('继续核对', 'Continue')))
        ]);
  }
}

Future<Map<String, dynamic>?> chooseTableLayout(BuildContext ctx,
    {required Api api,
    required String path,
    required bool english,
    required int index,
    required int count,
    String? expected,
    bool suggestHeader = false}) async {
  final data =
      await api.postJson(_previewPath, {'mode': 'table', 'path': path}) as Map;
  if (!ctx.mounted) return null;
  if (data['name'] != inputName(path) ||
      data['sha256'] is! String ||
      expected != null && data['sha256'] != expected) {
    throw FormatException(english
        ? 'Source changed. Inspect this file again.'
        : '文件内容已改变，请重新核对来源。');
  }
  return showDialog<Map<String, dynamic>>(
      context: ctx,
      builder: (_) => TableLayoutReview(data,
          english: english,
          index: index,
          count: count,
          suggestHeader: suggestHeader));
}

const tableRoles = {
  '普通': 'General',
  'X': 'X',
  'Y': 'Y',
  '右Y': 'Right Y',
  'Z': 'Z',
  '误差': 'Error',
  '标签': 'Label',
  '分组': 'Group',
  '备注': 'Notes'
};

// These presets only assign roles. Never infer a header or a unit from data.
const threeColumnLayouts = {
  '设为 X、Y、Z': ['X', 'Y', 'Z'],
  '设为 X、Y、误差': ['X', 'Y', '误差']
};

bool canAssignThreeColumns(List<Map> columns) =>
    columns.length == 3 && columns.every((c) => c['role'] == '普通');

String layoutCaption(String key, bool english) =>
    english ? (key == '设为 X、Y、Z' ? 'Set X, Y, Z' : 'Set X, Y, error') : key;

class TableLayoutReview extends StatefulWidget {
  const TableLayoutReview(this.data,
      {super.key,
      required this.english,
      this.index = 1,
      this.count = 1,
      this.suggestHeader = false});
  final Map data;
  final bool suggestHeader;
  final bool english;
  final int index, count;
  @override
  State<TableLayoutReview> createState() => _TableLayoutReviewState();
}

class _TableLayoutReviewState extends State<TableLayoutReview> {
  late bool header = widget.suggestHeader;
  late final columns = [
    for (final _ in widget.data['columns'])
      <String, String>{'role': '普通', 'unit': ''}
  ];
  String t(String zh, String en) => widget.english ? en : zh;
  @override
  Widget build(BuildContext context) {
    final data = widget.data;
    final irregular = data['irregular'] as List;
    final first = (data['labels'] as List? ?? const []).take(3).join('  │  ');
    final problems = [
      if (irregular.isNotEmpty)
        '${t('列数与首行不符，请检查原行', 'Width differs from first record at lines')} ${irregular.map((r) => "${r['line']} (${r['columns']})").join(', ')}',
      if (header && data['count'] < 2)
        t('只有一行，不能单独用作表头。', 'A header requires at least one data row.'),
      if (columns.where((col) => col['role'] == 'X').length > 1)
        t('只能指定一个 X 列。', 'Choose just one X column.'),
    ];
    return AlertDialog(
        insetPadding: const EdgeInsets.all(12),
        title: Text(
            '${t('数据表导入检查', 'Inspect worksheet')} · ${widget.index} / ${widget.count}'),
        content: SizedBox(
            width: 780,
            height: 620,
            child: ListView(children: [
              SelectableText(data['name'],
                  style: const TextStyle(fontWeight: FontWeight.w700)),
              Wrap(spacing: 20, children: [
                Text(
                    "${data['count']} × ${data['width']} · ${data['encoding']}"),
                Text("${t('空单元格', 'Empty cells')} ${data['blanks']}"),
                Text("${t('非有限值', 'Non-finite')} ${data['nonfinite']}")
              ]),
              IntakePreview(data, english: widget.english),
              if (problems.isNotEmpty)
                StudioNotice(problems.join('\n'), error: true),
              CheckboxListTile(
                  key: const Key('import-header'),
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  controlAffinity: ListTileControlAffinity.leading,
                  title: Text(t('首条记录是表头', 'Use first record as header')),
                  subtitle: first.isEmpty
                      ? null
                      : Text(columns.length > 3 ? '$first …' : first,
                          maxLines: 1, overflow: TextOverflow.ellipsis),
                  value: header,
                  onChanged: (v) => setState(() => header = v == true)),
              if (columns.length == 3 && irregular.isEmpty) ...[
                if (canAssignThreeColumns(columns))
                  Wrap(spacing: 8, children: [
                    for (final entry in threeColumnLayouts.entries)
                      OutlinedButton.icon(
                          key: ValueKey('import-layout-${entry.value.last}'),
                          onPressed: () => setState(() {
                                for (final (i, role) in entry.value.indexed) {
                                  columns[i]['role'] = role;
                                }
                              }),
                          icon: Icon(
                              entry.value.last == 'Z'
                                  ? Icons.grid_on_outlined
                                  : Icons.table_rows_outlined,
                              size: 17),
                          label: Text(layoutCaption(entry.key, widget.english)))
                  ])
                else
                  Padding(
                      padding: const EdgeInsets.symmetric(vertical: 10),
                      child: Text(
                          t('列角色已设置，可在下方逐列修改。导入后可直接保存派生版本。',
                              'Review roles below. You can save a derived version after import.'),
                          style: TextStyle(
                              color: Theme.of(context).colorScheme.primary))),
                Text(
                    t('网格图用 X、Y 坐标和 Z 读数。三线表可将 Y 与右邻误差合并。快捷设置保留原单位。',
                        'Use X, Y, Z for grid plots or pair Y with its error for tables. Presets retain units.'),
                    style: Theme.of(context).textTheme.bodySmall),
              ],
              Text(
                  t('不自动补零、删行或猜测单位。原文保留，分隔符后的未加引号前导空格按解析规则忽略。数值统计包含表头所在行。',
                      'No gap filling, row removal or unit inference. The original is retained. Unquoted leading spaces after a delimiter are ignored. Counts include the first record.'),
                  style: Theme.of(context).textTheme.bodySmall),
              const SizedBox(height: 10),
              for (final (i, col) in columns.indexed)
                LayoutBuilder(builder: (context, box) {
                  final stats = data['columns'][i];
                  final hint = header ? data['labels'][i] : '';
                  final title = Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Text('C${i + 1}  $hint',
                            style:
                                const TextStyle(fontWeight: FontWeight.w600)),
                        Text(
                            "${t('数值', 'Numeric')} ${stats['numeric']} · ${t('缺失', 'Empty')} ${stats['blank']}",
                            style: const TextStyle(fontSize: 12))
                      ]);
                  final inputs = Row(children: [
                    Expanded(
                        child: StudioChoice<String>(
                            t('列角色', 'Role'),
                            col['role']!,
                            {
                              for (final r in tableRoles.entries)
                                r.key: widget.english ? r.value : r.key
                            },
                            (v) => setState(() => col['role'] = v),
                            key: ValueKey('import-role-$i'))),
                    const SizedBox(width: 8),
                    Expanded(
                        child: TextFormField(
                            key: ValueKey('import-unit-$i'),
                            initialValue: col['unit'],
                            maxLength: 48,
                            decoration: InputDecoration(
                                labelText: t('单位 · 可留空', 'Unit · optional'),
                                isDense: true,
                                counterText: ''),
                            onChanged: (v) => col['unit'] = v.trim())),
                  ]);
                  if (box.maxWidth < 460)
                    return Column(children: [title, inputs]);
                  return Row(children: [
                    Expanded(flex: 4, child: title),
                    Expanded(flex: 6, child: inputs)
                  ]);
                })
            ])),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context),
              child: Text(t('取消', 'Cancel'))),
          FilledButton(
              key: const Key('import-table-accept'),
              onPressed: problems.isNotEmpty
                  ? null
                  : () => Navigator.pop(context, <String, dynamic>{
                        'columns': columns,
                        'header': header,
                        'sha256': data['sha256']
                      }),
              child: Text(widget.index < widget.count
                  ? t('下一份', 'Next')
                  : t('按此定义导入', 'Confirm import')))
        ]);
  }
}
