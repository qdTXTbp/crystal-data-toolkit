import 'dart:convert';
import 'package:flutter/material.dart';
import '../api.dart';
import 'analysis_plot.dart';
import 'large_spectrum.dart' show spectrumWindowPath;
import 'plot_band.dart';
import 'spectrum_document.dart' show SpectrumDocument, spectrumRows;
import 'spectrum_task.dart';

part 'gsas_intervals.dart';

const gsasPath = '/api/desktop/crystallography/gsas';
const gsasProfile = 'gsas_profile';

bool isGsasStdPath(String path) =>
    const ['.raw', '.gsa', '.gsas'].any(path.toLowerCase().endsWith);

/// GSAS-II Histogram exclusions are closed intervals in 2θ degrees.
/// Preserve the order entered by the operator so errors are not silently fixed.
List<List<double>> parseGsasExcludedRanges(String text) {
  final ranges = <List<double>>[];
  for (final (index, raw) in const LineSplitter().convert(text).indexed) {
    if (raw.trim().isEmpty) continue;
    if (ranges.length >= 100) throw const FormatException('最多填写 100 段排除区间。');
    final pair = raw.replaceAll('，', ',').split(',');
    final lo = double.tryParse(pair.first.trim());
    final hi = pair.length == 2 ? double.tryParse(pair.last.trim()) : null;
    if (lo == null ||
        hi == null ||
        !lo.isFinite ||
        !hi.isFinite ||
        lo <= 0 ||
        lo > hi ||
        hi >= 180) {
      throw FormatException('第 ${index + 1} 行应为起点,终点，且 0 < 起点 ≤ 终点 < 180。');
    }
    if (ranges.isNotEmpty && lo <= ranges.last.last) {
      throw FormatException('第 ${index + 1} 行须在上一区间之后，闭区间不能共用端点。');
    }
    ranges.add([lo, hi]);
  }
  return ranges;
}

class GsasExchangeDialog extends StatefulWidget {
  const GsasExchangeDialog(
      {super.key,
      required this.api,
      required this.project,
      required this.asset,
      required this.tables,
      this.refinementFiles = const []});
  final Api api;
  final String project;
  final Map asset;
  final List tables;
  final List refinementFiles;
  @override
  State<GsasExchangeDialog> createState() => _GsasExchangeState();
}

class _GsasExchangeState extends State<GsasExchangeDialog> {
  bool busy = false, confirmed = false, reading = false;
  int channel = 0;
  int? sigma;
  String? table, reflections, weights, error;
  Map? result;
  String? refinement, refinementBlock, massUnit;
  Map? get refinementAsset => widget.refinementFiles
      .whereType<Map>()
      .where((a) => a['id'] == refinement)
      .firstOrNull;
  Iterable<Map> get blocks =>
      ((refinementAsset?['metadata']?['blocks'] as List?) ?? const [])
          .whereType<Map>();
  Map? get selectedBlock =>
      blocks.where((b) => b['block'] == refinementBlock).firstOrNull;
  bool get withRefinement => reading && refinement != null;
  bool get refinementReady =>
      !withRefinement ||
      selectedBlock != null &&
          refinementAsset?['sha256'] is String &&
          massUnit != null;

  late final Map metadata = widget.asset['metadata'];
  late final bool gsasStd = isGsasStdPath(
      (widget.asset['suffix'] ?? widget.asset['name']).toString());
  late String wave =
      metadata['conditions']?['wavelength_angstrom']?.toString() ?? '';
  late List channels = metadata['channels'];
  final bottom = GlobalKey();
  final exclusions = TextEditingController();
  List<List<double>> ranges = const [];
  String? rangeError;
  bool radiationConfirmed = false;
  String? get radiationType =>
      result?['params']?['instrument']?['Type']?.toString();
  static const radiationNames = {
    'PXC': '恒波长 X 射线',
    'PNC': '恒波长中子',
  };
  String? get waveIssue {
    final value = double.tryParse(wave.trim());
    if (value == null || !value.isFinite || value < .01 || value > 10) {
      return '请填写 0.01–10 Å 的有效波长。';
    }
    final recorded = metadata['conditions']?['wavelength_angstrom'];
    if (recorded is num && recorded > 0 &&
        (value - recorded).abs() > 1e-6 * (value > recorded ? value : recorded)) {
      return '与原件归档波长 $recorded Å 不一致，请重新核对。';
    }
    return null;
  }

  String? get tableIssue {
    if (!reading || table == null || reflections == null) return null;
    final sources = {for (final f in widget.tables) f['id']: f['sha256']};
    if (table == reflections ||
        sources[table] != null && sources[table] == sources[reflections]) {
      return 'Powder CSV 与反射表内容相同，请改选独立的反射表，或选择不附加。';
    }
    return null;
  }

  bool get canArchive =>
      result != null &&
      radiationNames.containsKey(radiationType) &&
      radiationConfirmed;

  @override
  void dispose() {
    exclusions.dispose();
    super.dispose();
  }

  void edit(VoidCallback fn) => setState(() {
        final source = (reading, table, reflections, channel);
        fn();
        if (source != (reading, table, reflections, channel)) {
          exclusions.clear();
          ranges = const [];
          rangeError = null;
        }
        confirmed = false;
        radiationConfirmed = false;
        result = null;
        error = null;
      });

  Future<void> send(String action) async {
    if (busy ||
        !confirmed ||
        rangeError != null ||
        waveIssue != null || tableIssue != null ||
        !refinementReady ||
        action == 'save' && !canArchive) return;
    setState(() {
      busy = true;
      if (action == 'preview') {
        radiationConfirmed = false;
        result = null;
      }
      error = null;
    });
    try {
      final wavelength = double.tryParse(wave.trim());
      if (wavelength == null || !wavelength.isFinite || wavelength <= 0)
        throw const FormatException('请填写波长，单位 Å。');
      final saving = action == 'save';
      final response = await widget.api
          .postJson(saving ? '/api/desktop/project/analyze' : gsasPath, {
        'project': widget.project,
        'asset': widget.asset['id'],
        if (saving) 'operation': gsasProfile else 'action': action,
        'options': {
          'channel': channel,
          'wavelength': wavelength,
          'confirmed': confirmed,
          if (reading) 'table': table,
          if (reading && ranges.isNotEmpty) 'excluded_ranges': ranges,
          if (reading && reflections != null) 'reflections': reflections,
          if (withRefinement) ...{
            'refinement': refinement,
            'refinement_sha256': saving
                ? result!['params']['refinement_sha256']
                : refinementAsset!['sha256'],
            'refinement_block': refinementBlock,
            'mass_unit': massUnit,
            'same_refinement': confirmed,
          },
          if (saving) ...{
            'source_sha256': result!['params']['source_sha256'],
            'table_sha256': result!['params']['table_sha256'],
            if (reflections != null)
              'reflections_sha256': result!['params']['reflections_sha256'],
          },
          if (!reading) 'weights': gsasStd ? 'gsas_std' : weights,
          if (!reading && !gsasStd && weights == 'sigma')
            'sigma_channel': sigma,
        }
      });
      if (!mounted) return;
      if (saving) {
        Navigator.pop(context, response);
        return;
      }
      if (withRefinement &&
          response['params']?['refinement_sha256'] !=
              refinementAsset!['sha256']) {
        throw const FormatException('精修 CIF 与预览的原件不一致，请重新选择。');
      }
      result = response;
    } catch (e) {
      error = e.toString();
    } finally {
      if (mounted) {
        setState(() => busy = false);
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted && bottom.currentContext != null)
            Scrollable.ensureVisible(bottom.currentContext!);
        });
      }
    }
  }

  Widget channelField(bool uncertainty) => DropdownButtonFormField<int>(
      isExpanded: true,
      initialValue: uncertainty ? sigma : channel,
      decoration:
          InputDecoration(labelText: uncertainty ? '强度标准差 σ 通道' : '实测强度通道'),
      items: [
        for (int i = 0; i < channels.length; i++)
          DropdownMenuItem(
              value: i,
              child: Text('${i + 1} · ${channels[i]}',
                  overflow: TextOverflow.ellipsis))
      ],
      onChanged: (v) => edit(() {
            if (uncertainty) {
              sigma = v;
            } else {
              channel = v!;
            }
          }));

  List<Widget> refinementControls(BuildContext context) {
    final hint = Theme.of(context).textTheme.bodySmall;
    if (widget.refinementFiles.isEmpty) {
      return [
        Text('如需复核物相含量与位点，请先按「GSAS-II 精修交换 CIF」导入同轮报告。', style: hint),
      ];
    }
    final quantitative = selectedBlock?['quantitative'];
    return [
      const SizedBox(height: 14),
      DropdownButtonFormField<String>(
        key: ValueKey('gsas-cif-$table'),
        initialValue: refinement ?? '',
        isExpanded: true,
        decoration: const InputDecoration(labelText: '可选的精修交换 CIF · pdCIF'),
        items: [
          const DropdownMenuItem(value: '', child: Text('不附加精修 CIF')),
          for (final item in widget.refinementFiles)
            DropdownMenuItem(
              value: item['id'],
              child: Text(
                '${item['name']} · ${item['sha256'].toString().substring(0, 8)}',
                overflow: TextOverflow.ellipsis,
              ),
            ),
        ],
        onChanged: (value) => edit(() {
          refinement = value == '' ? null : value;
          refinementBlock = massUnit = null;
        }),
      ),
      if (withRefinement) ...[
        const SizedBox(height: 14),
        DropdownButtonFormField<String>(
          key: ValueKey('gsas-block-$refinement'),
          initialValue: refinementBlock,
          isExpanded: true,
          decoration: const InputDecoration(labelText: '本轮 Histogram 对应的数据块'),
          items: [
            for (final entry in blocks)
              DropdownMenuItem(
                value: entry['block'],
                child: Text(
                  '${entry['block']} · ${entry['phases']} 相 · '
                  '${entry['wavelength'] == null ? '未列波长' : "${entry['wavelength']} Å"}',
                  overflow: TextOverflow.ellipsis,
                ),
              ),
          ],
          onChanged: (value) => edit(() {
            refinementBlock = value;
            massUnit = null;
          }),
        ),
        if (blocks.isEmpty) const Text('精修 CIF 缺少可用的数据块，请检查导出的原件。'),
        if (selectedBlock != null) ...[
          const SizedBox(height: 14),
          DropdownButtonFormField<String>(
            key: ValueKey('gsas-unit-$refinement-$refinementBlock'),
            initialValue: massUnit,
            isExpanded: true,
            decoration: const InputDecoration(labelText: '原报告的质量分数的表示方式'),
            items: [
              if (quantitative != false) ...const <DropdownMenuItem<String>>[
                DropdownMenuItem(value: 'fraction', child: Text('分数 · 0–1')),
                DropdownMenuItem(value: 'percent', child: Text('百分数 · 0–100 %')),
              ],
              if (quantitative == false ||
                  quantitative == null && selectedBlock?['phases'] == 1)
                const DropdownMenuItem(value: 'none', child: Text('无定量 · 仅复核结构')),
            ],
            onChanged: (value) => edit(() => massUnit = value),
          ),
          Text(
            quantitative == false
                ? '未报告含量，不能将单相视为 100%。'
                : '请与 GSAS-II 原报告对照后选择，不能仅凭字段名中的 % 判断单位。',
            style: hint,
          ),
        ],
      ],
    ];
  }

  List<Widget> refinementPreview(BuildContext context, Map data) {
    final phases = data['gsas_phases'] as List? ?? const [];
    final sites = data['gsas_sites'] as List? ?? const [];
    final count = data['gsas_site_count'] ?? sites.length;
    return [
      const Divider(),
      Text('外部精修报告 · $refinementBlock',
          style: Theme.of(context).textTheme.titleSmall),
      const Text('以下数据来自所选精修 CIF，仅供复核。不能作为物相鉴定结论。'),
      if (phases.isNotEmpty) ...[
        const Text('物相与晶胞'),
        for (final phase in phases) refinementRow(phase),
      ],
      if (sites.isNotEmpty)
        ExpansionTile(
          tilePadding: EdgeInsets.zero,
          title: Text('分数坐标与占位 · 预览 ${sites.length} / $count 个位点'),
          children: [
            ConstrainedBox(
              constraints: const BoxConstraints(maxHeight: 260),
              child: ListView.separated(
                primary: false,
                shrinkWrap: true,
                itemCount: sites.length,
                itemBuilder: (_, index) => refinementRow(sites[index]),
                separatorBuilder: (_, __) => const Divider(),
              ),
            ),
          ],
        ),
    ];
  }

  Widget refinementRow(Map row) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 4),
        child: SelectableText(row.entries
            .map((e) => '${e.key} ${e.value ?? "—"}')
            .join('  ·  ')),
      );

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    final ready = waveIssue == null && tableIssue == null &&
        (reading
            ? table != null && rangeError == null && refinementReady
            : gsasStd ||
                weights == 'counts' ||
                weights == 'sigma' && sigma != null && sigma != channel);
    return AlertDialog(
        title: const Text('GSAS-II 交换 · 实验性'),
        content: SizedBox(
            width: 650,
            child: SingleChildScrollView(
                child: AbsorbPointer(
                    absorbing: busy,
                    child: Column(
                        mainAxisSize: MainAxisSize.min,
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(widget.asset['name'],
                              style: Theme.of(context).textTheme.titleMedium),
                          const SizedBox(height: 12),
                          SegmentedButton<bool>(
                              segments: const [
                                ButtonSegment(
                                    value: false,
                                    icon: Icon(Icons.file_upload_outlined),
                                    label: Text('导出 XYE')),
                                ButtonSegment(
                                    value: true,
                                    icon: Icon(Icons.file_download_outlined),
                                    label: Text('读回精修谱'))
                              ],
                              selected: {
                                reading
                              },
                              onSelectionChanged: (v) =>
                                  edit(() => reading = v.single)),
                          const SizedBox(height: 14),
                          Text(reading
                              ? '在 GSAS-II 的 Powder 导出中选 histogram CSV file，可加选同轮的 reflection list CSV file。先将两者按普通表格导入本样品。逐点核对角度、强度和 Q (Å⁻¹)。'
                              : '在本机 GSAS-II 用 Topas XYE 读取导出的文件，并加载匹配的仪器参数。零强度点在该读取器中权重为零。'),
                          Text(
                              '请按仪器配置核对辐射类型及单波长 (Å)。原始计数不能区分 X 射线与中子，勿将中子谱按 X 射线解释。',
                              style: Theme.of(context).textTheme.bodySmall),
                          const SizedBox(height: 14),
                          channelField(false),
                          const SizedBox(height: 14),
                          TextFormField(
                              enabled: !busy,
                              initialValue: wave,
                              decoration:
                                  InputDecoration(labelText: '单波长 λ (Å)', errorText: waveIssue, errorMaxLines: 2),
                              onChanged: (v) => edit(() => wave = v)),
                          const SizedBox(height: 14),
                          if (reading) ...[
                            if (widget.tables.isEmpty)
                              const Text('当前样品中还没有 CSV 表格。')
                            else
                              DropdownButtonFormField<String>(
                                  initialValue: table,
                                  isExpanded: true,
                                  decoration: const InputDecoration(
                                      labelText: '已归档的 Powder CSV'),
                                  items: [
                                    for (final item in widget.tables)
                                      DropdownMenuItem(
                                          value: item['id'],
                                          child: Text(
                                              '${item["name"]} · ${item["sha256"].toString().substring(0, 8)}',
                                              overflow: TextOverflow.ellipsis))
                                  ],
                                  onChanged: (v) => edit(() {
                                        if (table != v) {
                                          reflections = null;
                                          refinement = null;
                                          refinementBlock = null;
                                          massUnit = null;
                                        }
                                        table = v;
                                      })),
                            if (table != null && widget.tables.length > 1) ...[
                              const SizedBox(height: 14),
                              DropdownButtonFormField<String>(
                                key: ValueKey('reflections-$table'),
                                initialValue: reflections ?? '',
                                isExpanded: true,
                                decoration: const InputDecoration(
                                    labelText:
                                        '可选的反射表 · reflection list CSV file'),
                                items: [
                                  const DropdownMenuItem(
                                      value: '', child: Text('不附加反射表')),
                                  for (final item in widget.tables)
                                    if (item['id'] != table)
                                      DropdownMenuItem(
                                          value: item['id'],
                                          child: Text(
                                              '${item["name"]} · ${item["sha256"].toString().substring(0, 8)}',
                                              overflow: TextOverflow.ellipsis))
                                ],
                                onChanged: (v) => edit(
                                    () => reflections = v == '' ? null : v),
                              ),
                              if (tableIssue case final String message)
                                Text(message, style: TextStyle(color: colors.error))
                              else if (reflections != null)
                                const Text(
                                    '支持常规 hkl，最多 12 相、5 万条反射。核对 d (Å) 与校正后 2θ (°)，不推断含量。'),
                            ],
                            const Text(
                                '支持恒波长 PXC / PNC，单个 Histogram。不会读取 GPX 或执行外部程序。'),
                            if (table != null) ...[
                              ...refinementControls(context),
                              const SizedBox(height: 12),
                              TextField(
                                  key: const ValueKey('gsas-exclusions'),
                                  controller: exclusions,
                                  enabled: !busy,
                                  minLines: 1,
                                  maxLines: 3,
                                  decoration: InputDecoration(
                                      isDense: true,
                                      labelText: '排除闭区间 · 2θ (°)（选填）',
                                      suffixIcon: IconButton(
                                        tooltip:'图上选择排除区',
                                        icon:const Icon(Icons.select_all),
                                        onPressed:busy?null:() async {
                                          final target=(channel,table,reflections,reading);
                                          final value=await chooseGsasIntervals(context,widget.api,
                                              widget.project,widget.asset,channel,exclusions.text);
                                          if(!mounted || busy || value==null || value==exclusions.text ||
                                              target!=(channel,table,reflections,reading)) return;
                                          edit((){
                                            exclusions.text=value;
                                            ranges=parseGsasExcludedRanges(value);
                                            rangeError=null;
                                          });
                                        }),
                                      hintText: '30,32\n74,76',
                                      errorText: rangeError,
                                      errorMaxLines: 3),
                                  onChanged: (text) => edit(() {
                                        try {
                                          ranges =
                                              parseGsasExcludedRanges(text);
                                          rangeError = null;
                                        } on FormatException catch (e) {
                                          ranges = const [];
                                          rangeError = e.message;
                                        }
                                      })),
                              Text(
                                  '请核对原 Histogram 后逐行填写起点,终点（如 30,32），最多 100 段，按角度递增且不重叠。'
                                  '屏蔽行仅按原件定位，计算、背景和差值留空，不计入 RMSE。',
                                  style: Theme.of(context).textTheme.bodySmall),
                            ],
                          ] else if (gsasStd) ...[
                            const Text(
                                'GSAS STD · 由每点贡献数 n 和计数 I 计算 σ = √(I/n)，零计数权重为零。'
                                'σ 为计数统计估算值，非实测标准差。'),
                          ] else ...[
                            DropdownButtonFormField<String>(
                                initialValue: weights,
                                isExpanded: true,
                                decoration:
                                    const InputDecoration(labelText: '强度权重来源'),
                                items: [
                                  const DropdownMenuItem(
                                      value: 'counts',
                                      child: Text('原始整数计数 · 两列，按计数赋权')),
                                  if (channels.length > 1)
                                    const DropdownMenuItem(
                                        value: 'sigma',
                                        child: Text('有独立标准差 · 三列 X Y σ'))
                                ],
                                onChanged: (v) => edit(() => weights = v)),
                            if (weights == 'sigma') ...[
                              const SizedBox(height: 14),
                              channelField(true),
                              if (sigma == channel)
                                Text('标准差和实测值不能用同一通道。',
                                    style: TextStyle(color: colors.error))
                            ]
                          ],
                          CheckboxListTile(
                              contentPadding: EdgeInsets.zero,
                              value: confirmed,
                              title: Text(reading
                                  ? '已核对同一原件、同轮精修、2θ (°) 和仪器配置中的辐射类型、波长 (Å)'
                                  : '已核对仪器配置中的辐射类型、波长 (Å)、2θ (°) 和原始强度权重，未使用扣底或归一化数据'),
                              subtitle: withRefinement
                                  ? const Text('已按原报告确认精修 CIF 的样品、数据块、物相和质量分数的表示方式与本轮一致。')
                                  : null,
                              onChanged: rangeError != null || waveIssue != null || tableIssue != null || !refinementReady
                                  ? null
                                  : (v) => setState(() {
                                        confirmed = v!;
                                        result = null;
                                      })),
                          if (result case final Map r) ...[
                            const Divider(),
                            if (reading) ...[
                              SelectableText(r['summary']),
                              if (radiationType == null)
                                Text('未读到仪器辐射类型，请检查导出文件。',
                                    style: TextStyle(color: colors.error))
                              else if (radiationType case final String type)
                                if (radiationNames.containsKey(type))
                                  CheckboxListTile(
                                      key: const ValueKey('gsas-radiation'),
                                      contentPadding: EdgeInsets.zero,
                                      value: radiationConfirmed,
                                      title: Text(
                                          '读回 $type（${radiationNames[type]}） · λ = ${r['params']['instrument']['Lam'] ?? wave.trim()} Å'),
                                      subtitle: const Text('确认与本轮仪器配置一致后归档'),
                                      onChanged: busy
                                          ? null
                                          : (v) => setState(
                                              () => radiationConfirmed = v!))
                                else
                                  Text('不支持的辐射类型 $type，请核对仪器配置。',
                                      style: TextStyle(color: colors.error)),
                              if (r['params']['phase_summary']
                                  case final List phases)
                                for (final phase in phases)
                                  SelectableText(
                                      '相 ${phase['相号']} · ${phase['相名']} · 谱内反射 ${phase['谱内反射数']} / ${phase['反射数']}'),
                              if (withRefinement)
                                ...refinementPreview(context, r['data'] ?? r),
                              for (final warning in r['warnings'])
                                Text(warning),
                              if (r['plot'] != null)
                                Center(
                                    child: Image.memory(base64Decode(r['plot']),
                                        height: 320))
                            ] else
                              SelectableText(
                                  '已导出 ${r["points"]} 点\n${r["path"]}\nSHA-256  ${r["sha256"]}'),
                          ],
                          if (error != null)
                            Text(error!, style: TextStyle(color: colors.error)),
                          if (busy) const LinearProgressIndicator(),
                          SizedBox(key: bottom, height: 1)
                        ])))),
        actions: [
          TextButton(
              onPressed: busy ? null : () => Navigator.pop(context),
              child: const Text('关闭')),
          if (reading)
            OutlinedButton(
                onPressed:
                    busy || !ready || !confirmed ? null : () => send('preview'),
                child: const Text('核对并预览')),
          FilledButton(
              onPressed: busy || !ready || !confirmed || reading && !canArchive
                  ? null
                  : () => send(reading ? 'save' : 'export'),
              child: Text(reading ? '归档结果' : '保存 XYE'))
        ]);
  }
}
