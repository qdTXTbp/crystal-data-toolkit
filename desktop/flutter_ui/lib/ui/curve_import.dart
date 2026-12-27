import 'preset_buttons.dart';
import 'instrument_text.dart';
import 'package:flutter/material.dart';
import 'studio_intake.dart';
import '../api.dart';
import 'spectrum_task.dart';

const reflectionWarning = '%R 仅用于反射率数据，不能用于透射吸光度换算或 CIE 透射色度计算。';

final _reflectionLabel = RegExp(
    r'(?:^|[^a-z])(?:%\s*r|r[\s(/（]*%|reflect(?:ance|ivity|ion)|spec_?r)(?![a-z])|反射',
    caseSensitive: false);

bool _reflection(Object? value) =>
    _reflectionLabel.hasMatch((value ?? '').toString().replaceAll('％', '%'));

/// A shared declaration applies to every channel. A single labelled channel
/// in a mixed file only blocks calculation when that channel is selected.
bool isReflectanceSource(Map? asset, {int? channel}) {
  if (!const {'uvvis', 'ir'}.contains(asset?['kind'])) return false;
  final meta = asset?['metadata'];
  final declared = meta?['conditions']?['intensity_unit'];
  if (_reflection(declared) || declared?.toString().trim().toLowerCase() == 'r') return true;
  final names = meta?['channels'] as List? ?? const [];
  if (channel != null) {
    return channel >= 0 && channel < names.length && _reflection(names[channel]);
  }
  return names.isNotEmpty && names.every(_reflection);
}

/// Read-only until the user accepts the checked column mapping.
class CurveImportDialog extends StatefulWidget {
  const CurveImportDialog(
      {super.key,
      required this.api,
      required this.path,
      required this.kind,
      required this.count,
      this.project,
      this.gsasFiles = 0,
      this.english = false,
      required this.projectName});
  final Api api;
  final String? project;
  final String path, kind, projectName;
  final int count, gsasFiles;
  final bool english;

  @override
  State<CurveImportDialog> createState() => _CurveImportDialogState();
}

class _CurveImportDialogState extends State<CurveImportDialog> {
  Map<String, dynamic>? data;
  bool checking = true;
  SpectrumTask? preflight;
  final conditions = <String, String>{};
  final _intensity = TextEditingController();
  int? _shortcutColumn;
  String _beforeShortcut = '';
  static const _units = {
    '%R': '%R · 反射率百分数',
    '%T': '%T · 透过率百分数',
    'fraction': 'T · 透过率（0–1）',
    'A': 'A · 吸光度',
  };

  @override
  void dispose() {
    preflight?.cancel();
    _intensity.dispose();
    super.dispose();
  }

  void _setUnit(String text, {int? shortcut}) {
    if (shortcut != null && _shortcutColumn == null) {
      _beforeShortcut = _intensity.text;
    }
    _shortcutColumn = shortcut;
    if (_intensity.text != text) {
      _intensity.value = TextEditingValue(
          text: text, selection: TextSelection.collapsed(offset: text.length));
    }
    if (text.trim().isEmpty) {
      conditions.remove('intensity_unit');
    } else {
      conditions['intensity_unit'] = text.trim();
    }
  }

  Widget _opticalUnit(List<int> ys) {
    final unit = conditions['intensity_unit'];
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      TextFormField(
          controller: _intensity,
          key: const ValueKey('intensity_unit'),
          onChanged: (value) => setState(() => _setUnit(value)),
          decoration: InputDecoration(
            labelText: '强度单位（选填，可手填）',
            border: const OutlineInputBorder(),
            suffixIcon: IconButton(
                tooltip: '清空强度单位',
                onPressed: _intensity.text.isEmpty
                    ? null
                    : () => setState(() => _setUnit('')),
                icon: const Icon(Icons.clear)),
          )),
      if (ys.length == 1)
        Wrap(spacing: 6, children: [
          for (final entry in _units.entries)
            ChoiceChip(
                label: Text(entry.value),
                selected: unit == entry.key,
                onSelected: (on) => setState(() => on
                    ? _setUnit(entry.key, shortcut: ys.single)
                    : _setUnit(''))),
        ])
      else
        const Text('多通道共用一个单位，请留空或手填。不同单位请分次选择通道导入。'),
      if (widget.count > 1)
        const Text('强度单位将应用于本批次全部文件，单位不同请分批导入。'),
      Text('按仪器记录核对，未知请留空。$reflectionWarning',
          style: _reflection(unit)
              ? TextStyle(color: Theme.of(context).colorScheme.primary)
              : null),
    ]);
  }

  Map<String, String> get fields => {
        'point': '测点编号',
        'run': '测次',
        'instrument': '仪器型号',
        'temperature_c': '温度 (°C)',
        'intensity_unit': '强度单位',
        if (const {'raman', 'ir', 'uvvis'}.contains(widget.kind)) ...{
          'direction': '测量方向',
          'treatment': '处理前 / 后',
          'path_mm': '光程 (mm)',
          'polarization': '偏振状态',
          'integration_s': '积分时间 (s)',
        },
        if (widget.kind == 'raman') ...{
          'laser_nm': '激光波长 (nm)',
          'power_mw': '功率 (mW)'
        },
        if (widget.kind == 'xrd') 'wavelength_angstrom': '衍射波长 (Å)',
      };
  String? error;
  String policy = 'reject';
  final errors = <String, int>{};
  final notes = <int>[];

  String role(int col) {
    if (notes.contains(col)) return 'note';
    for (final entry in errors.entries) {
      if (entry.value == col) return entry.key;
    }
    return 'skip';
  }

  @override
  void initState() {
    super.initState();
    check();
  }

  Future<void> check([int? x, List<int>? ys]) async {
    if (ys == null) {
      errors.clear();
      notes.clear();
    } else {
      errors.removeWhere((key, col) =>
          !ys.contains(int.parse(key)) || ys.contains(col) || col == x);
      notes.removeWhere((col) => col == x || ys.contains(col));
    }
    setState(() {
      checking = true;
      error = null;
    });
    try {
      final body = <String, dynamic>{
        'path': widget.path,
        'kind': widget.kind,
        if (x != null)
          'mapping': {
            'x_column': x,
            if (ys != null) 'y_columns': ys,
            if (errors.isNotEmpty) 'error_columns': Map.of(errors),
            if (notes.isNotEmpty) 'note_columns': List.of(notes),
            'missing_policy': policy
          },
      };
      const path = '/api/desktop/project/check';
      final project = widget.project;
      final task = preflight = project == null ? null : SpectrumTask(widget.api, project);
      final reply = Map<String, dynamic>.from(task == null
          ? await widget.api.postJson(path, body) as Map
          : await task.run(path, body));
      if (!mounted) return;
      setState(() {
        final columns = reply['mapping']?['y_columns'] as List? ?? const [];
        if (_shortcutColumn != null &&
            (columns.length != 1 || columns.single != _shortcutColumn)) {
          _setUnit(_beforeShortcut);
        }
        data = reply;
        error = reply['error'] as String?;
      });
    } catch (e) {
      if (mounted)
        setState(() {
          data = null;
          error = e.toString();
        });
    } finally {
      if (mounted) setState(() => checking = false);
    }
  }

  Future<void> exportIssues() async {
    final current = data!;
    setState(() => checking = true);
    String message;
    try {
      final saved = await widget.api.postJson('/api/desktop/project/issues', {
        'path': widget.path,
        'kind': widget.kind,
        'mapping': current['mapping'],
        'sha256': current['sha256']
      });
      message = '已导出 ${saved["count"]} 条记录\n${saved["path"]}';
    } catch (e) {
      message = e.toString();
    }
    if (!mounted) return;
    setState(() => checking = false);
    await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
                title: const Text('导入质检清单'),
                content: SelectableText(message),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(ctx),
                      child: const Text('关闭'))
                ]));
  }

  @override
  Widget build(BuildContext context) {
    final choice = data?['mapping'] as Map?;
    final headers = (choice?['header'] as List? ?? []).cast<String>();
    final x = choice?['x_column'] as int? ?? 1;
    final ys = (choice?['y_columns'] as List? ?? []).cast<int>();
    final rows = data?['rows'] as List? ?? [];
    final issue = data?['issue'] as Map?;
    final quality = data?['quality'] as Map?;
    final theme = Theme.of(context);
    final optical = const {'uvvis', 'ir'}.contains(widget.kind);
    String label(int i) =>
        '第 $i 列 · ' + (headers[i - 1].isEmpty ? '未命名' : headers[i - 1]);
    return AlertDialog(
      title: Text('导入检查 · ' + widget.projectName,
          maxLines: 1, overflow: TextOverflow.ellipsis),
      content: SizedBox(
          width: 780,
          child: SingleChildScrollView(
              child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              if (checking) const LinearProgressIndicator(),
              if(!checking && data?['source_lines']!=null)
                IntakePreview(data!,english:widget.english,parsed:false),
              if (!checking && choice != null)
                PresetButtons(
                    api: widget.api,
                    domain: 'instrument',
                    value: quality == null
                        ? null
                        : {'kind': widget.kind, 'mapping': choice},
                    apply: (v) {
                      final m = v['mapping'] as Map;
                      final saved = (m['header'] as List).cast<String>();
                      if (v['kind'] != widget.kind ||
                          saved.length != headers.length ||
                          List.generate(headers.length, (i) => i)
                              .any((i) => saved[i] != headers[i])) {
                        throw const FormatException('数据类型或表头已变化，请重新确认仪器列映射。');
                      }
                      errors
                        ..clear()
                        ..addAll((m['error_columns'] as Map? ?? {})
                            .cast<String, int>());
                      notes
                        ..clear()
                        ..addAll(
                            (m['note_columns'] as List? ?? []).cast<int>());
                      policy = 'reject';
                      check(
                          m['x_column'], (m['y_columns'] as List).cast<int>());
                    }),
              if (data?['instrument_text'] case final Map instrumentText)
                InstrumentTextDetails(
                  info: instrumentText,
                  english: widget.english,
                  firstFileOnly: widget.count > 1,
                  selectedColumns: ys,
                ),
              if (choice != null) ...[
                Text(data!['name'].toString(),
                    style: theme.textTheme.titleMedium),
                if (widget.gsasFiles > 0)
                  Text('仅预览首个分隔文本，列映射只用于分隔文本。'
                      '${widget.gsasFiles} 个 GSAS 文件按 CONST STD 独立读取。'
                      '测量条件用于本批全部文件，条件不同时请分批导入。')
                else if (widget.count > 1)
                  Text(
                      '预览首个文本文件。共选中 ${widget.count} 个文件，其他文本曲线逐个核验表头和数据，不符合的文件将跳过。'),
                const SizedBox(height: 12),
                DropdownButtonFormField<int>(
                  key: ValueKey(x),
                  initialValue: x,
                  isExpanded: true,
                  decoration: InputDecoration(
                      labelText: '横坐标 · ${data!['axis']}',
                      border: const OutlineInputBorder()),
                  items: [
                    for (var i = 1; i <= headers.length; i++)
                      DropdownMenuItem(
                          value: i,
                          child:
                              Text(label(i), overflow: TextOverflow.ellipsis))
                  ],
                  onChanged: checking
                      ? null
                      : (v) {
                          if (v != null) check(v);
                        },
                ),
                const SizedBox(height: 12),
                const Text('强度通道 · 取消勾选后可指定为误差或备注列'),
                if (ys.length > 1)
                  Wrap(crossAxisAlignment: WrapCrossAlignment.center, spacing: 8, children: [
                    Text('按选中顺序导入 · ${ys.map((i) => '第 $i 列').join(' → ')}'),
                    if (ys.indexed.any((e) => e.$1 > 0 && ys[e.$1 - 1] > e.$2))
                      TextButton(
                        onPressed: checking ? null : () => check(x, [...ys]..sort()),
                        child: const Text('按原始列号排序'),
                      ),
                  ]),
                Wrap(spacing: 6, runSpacing: 4, children: [
                  for (var i = 1; i <= headers.length; i++)
                    if (i != x)
                      FilterChip(
                          label: Text(label(i)),
                          selected: ys.contains(i),
                          onSelected: checking
                              ? null
                              : (selected) {
                                  final next = [...ys];
                                  if (selected) {
                                    next.add(i);
                                  } else {
                                    next.remove(i);
                                  }
                                  check(x, next);
                                }),
                ]),
                if (headers.length > ys.length + 1)
                  ExpansionTile(
                      title:
                          Text('误差与备注 · 已指定 ${errors.length + notes.length} 列'),
                      subtitle: const Text('误差为原始强度的非负不确定度，仅随峰表记录，不参与拟合加权。'),
                      children: [
                        for (var i = 1; i <= headers.length; i++)
                          if (i != x && !ys.contains(i))
                            DropdownButtonFormField<String>(
                                key: ValueKey('role-$i-${role(i)}'),
                                initialValue: role(i),
                                isExpanded: true,
                                decoration:
                                    InputDecoration(labelText: label(i)),
                                items: [
                                  const DropdownMenuItem(
                                      value: 'skip', child: Text('忽略')),
                                  const DropdownMenuItem(
                                      value: 'note', child: Text('备注')),
                                  for (final y in ys)
                                    if (!errors.containsKey('$y') ||
                                        errors['$y'] == i)
                                      DropdownMenuItem(
                                          value: '$y',
                                          child: Text('误差 · ${label(y)}')),
                                ],
                                onChanged: checking
                                    ? null
                                    : (v) {
                                        if (v == null) return;
                                        errors
                                            .removeWhere((_, col) => col == i);
                                        notes.remove(i);
                                        if (v == 'note') {
                                          notes
                                            ..add(i)
                                            ..sort();
                                        } else if (v != 'skip') {
                                          errors[v] = i;
                                        }
                                        check(x, ys);
                                      })
                      ]),
              ],
              if (choice != null)
                DropdownButton<String>(
                    value: policy,
                    isExpanded: true,
                    items: const [
                      DropdownMenuItem(
                          value: 'reject', child: Text('空值 · 阻止导入')),
                      DropdownMenuItem(
                          value: 'mask', child: Text('空值 · 删除所选通道任一缺失的整行')),
                      DropdownMenuItem(
                          value: 'interpolate',
                          child: Text('空值 · 按横坐标线性插值，不外推')),
                    ],
                    onChanged: checking
                        ? null
                        : (v) {
                            policy = v!;
                            check(x, ys);
                          }),
              if (quality != null &&
                  (quality['corrections'] as List? ?? []).isNotEmpty)
                Text("缺失 ${quality['corrections'].length} 处 · 位置已记录，保留原始文件"),
              if (error != null)
                SelectableText(error!,
                    style: TextStyle(color: theme.colorScheme.error)),
              if (issue != null) ...[
                SelectableText('${data!["name"]} · ${issue["hint"]}'),
                if ((issue["cells"] as List? ?? []).isNotEmpty)
                  ExpansionTile(
                      key: ValueKey((issue["line"], issue["column"])),
                      title: Text(
                          '定位原行 ${issue["line"]} · 第 ${issue["column"]} 列'),
                      children: [
                        for (final cell in issue["cells"])
                          ListTile(
                              dense: true,
                              selected: cell[0] == issue["column"],
                              title: SelectableText(
                                  '第 ${cell[0]} 列 · ${cell[1] == "" ? "（空值）" : cell[1]}')),
                      ]),
                const Text('显示首个阻止导入的问题。修正后重新检查。')
              ],
              if (issue != null ||
                  (quality?["corrections"] as List? ?? []).isNotEmpty)
                OutlinedButton.icon(
                    onPressed: checking ? null : exportIssues,
                    icon: const Icon(Icons.download_outlined),
                    label: const Text('导出质检清单')),
              if (!checking && data?['large'] == true)
                const Text('大谱图 · 导入后可框选放大、查看区间统计及导出实测点。拟合和预处理仍限 15 万点。'),
              if (!checking && quality != null)
                Padding(
                    padding: const EdgeInsets.symmetric(vertical: 10),
                    child: Text(
                        '全文件检查通过 · ${quality['points']} 点 · ${ys.length} 个通道 · ' +
                            (quality['direction'] == 'descending'
                                ? '降序采集'
                                : '升序采集'),
                        style: theme.textTheme.titleSmall
                            ?.copyWith(color: theme.colorScheme.primary))),
              if (optical && choice != null && !checking) _opticalUnit(ys),
              ExpansionTile(
                title: const Text('测量条件 · 空白表示未知'),
                leading: const Icon(Icons.science_outlined),
                subtitle: !optical || widget.count > 1 ? Text([
                    if (!optical) widget.english
                        ? 'For overlays, enter the intensity unit here if the header omits it.'
                        : '表头未注明强度单位时，请在此补填后再叠加对照。',
                    if (widget.count > 1) widget.english ? 'Applies to the whole batch.' : '这些条件将应用于本批次全部曲线',
                  ].join('\n')) : null,
                children: [
                  Wrap(spacing: 12, runSpacing: 12, children: [
                    for (final entry in fields.entries
                        .where((e) => !optical || e.key != 'intensity_unit'))
                      SizedBox(
                          width: 205,
                          child: TextFormField(
                            key: ValueKey(entry.key),
                            initialValue: conditions[entry.key],
                            onChanged: (v) => conditions[entry.key] = v.trim(),
                            decoration: InputDecoration(
                                labelText: entry.value,
                                border: const OutlineInputBorder()),
                          )),
                  ])
                ],
              ),
              if (rows.isNotEmpty) ...[
                const Text('原始数据预览 · 前 20 行'),
                SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: DataTable(
                      columnSpacing: 20,
                      horizontalMargin: 10,
                      dataRowMinHeight: 32,
                      dataRowMaxHeight: 40,
                      headingRowHeight: 40,
                      columns: [
                        const DataColumn(label: Text('原行')),
                        for (var i = 1; i <= headers.length; i++)
                          DataColumn(
                              label: Text((i == x
                                      ? 'X  '
                                      : ys.contains(i)
                                          ? 'Y${ys.indexOf(i) + 1}  '
                                          : notes.contains(i)
                                              ? '备注  '
                                              : errors.containsValue(i)
                                                  ? '误差  '
                                                  : '—  ') +
                                  label(i))),
                      ],
                      rows: [
                        for (final row in rows)
                          DataRow(cells: [
                            DataCell(Text(row[0].toString())),
                            for (var i = 0; i < headers.length; i++)
                              DataCell(Text(
                                  i < (row[1] as List).length
                                      ? row[1][i].toString()
                                      : '缺列',
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis)),
                          ])
                      ],
                    )),
              ],
            ],
          ))),
      actions: [
        TextButton(
            onPressed: () => Navigator.pop(context), child: const Text('取消')),
        if ((data == null || issue != null) && !checking)
          TextButton(
              onPressed: choice == null ? check : () => check(x, ys),
              child: const Text('重试')),
        FilledButton(
            onPressed: checking || quality == null || error != null
                ? null
                : () => Navigator.pop(context, {
                      'mapping': choice,
                      'sha256': data!['sha256'],
                      'conditions': conditions,
                      'checked_path': widget.path
                    }),
            child: const Text('确认单位并导入')),
      ],
    );
  }
}
