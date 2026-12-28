import 'package:flutter/material.dart';

import 'command_icons.dart' show commandIcon;
import 'command_registry.dart';

/// A suggestion only changes navigation order. It never assumes an instrument,
/// measurement unit or method, and never starts a calculation.
String? suggestedResearch(Iterable<String> columns) {
  final headers = columns.map((v) => v.trim().toLowerCase()).toSet();
  bool has(String pattern) => headers.any((v) => RegExp(pattern).hasMatch(v));
  if (has('内部结构|结构类别') || (has('体色|body colou?r') && has('磷光|phosphorescence')))
    return 'phosphorescence';
  if (has('生长位置|growth site')) return 'pearl_images';
  if (has('仪器l') && has('视觉l')) return 'lab_pairs';
  if (has(r'^fe(_| |$)') && has(r'^ga(_| |$)')) return 'element_screen';
  if (has('^sio[2₂]') && has('^na[2₂]o') && has('^k[2₂]o')) return 'tas';
  if (has(r'^h$') && has(r'^k$') && has(r'^l$') && has(r'^i$|散射强度'))
    return 'reciprocal_volume';
  if (has('e_m|easting|东坐标') && has('n_m|northing|北坐标') &&
      has('层位|layer|stratum|深度')) return 'kriging';
  if (has(r'经度|longitude|^lon$') && has(r'纬度|latitude|^lat$'))
    return 'sample_map';
  if (has('e_m|easting|东坐标') && has('n_m|northing|北坐标')) return 'kriging';
  if (has('u238|238u|²³⁸u') && has('207|²⁰⁷')) return 'tw_concordia';
  if (has('lu176|176lu|¹⁷⁶lu') && has('hf')) return 'luhf_isochron';
  if (has('速度|velocity') && has('透射|transmission')) return 'mossbauer';
  if (has('^p_gpa|压力') && has('^v_a|体积')) return 'eos_fit';
  if (has('^a[_ ]') && has('^b[_ ]') && has('^c[_ ]') && has('^t_k|温度|^p_gpa'))
    return 'strain_tensor';
  if (has('^z[ (]') &&
      has('^x[ (]') &&
      has('^y[ (]') &&
      has(r'^[\d.]+\s*(nm)?$')) return 'spectral_volume';
  if (has('波长|wavelength') && has('发光|发射|emission|^pl')) return 'emission_cie';
  if (has('组别|group') && has('nm|libs')) return 'libs_pca';
  return null;
}

class ResearchPicker extends StatefulWidget {
  const ResearchPicker(
      {super.key, required this.english, required this.headers});
  final bool english;
  final List<String> headers;
  @override
  State<ResearchPicker> createState() => _ResearchPickerState();
}

class _ResearchPickerState extends State<ResearchPicker> {
  String query = '';
  @override
  Widget build(BuildContext context) {
    final en = widget.english;
    final theme = Theme.of(context);
    final hint = suggestedResearch(widget.headers);
    final methods = commandRegistry
        .where((c) =>
            c.tableResearch &&
            [c.id, c.zh, c.en, c.keywords, c.groupLabel(en), c.helpText(en)]
                .join(' ')
                .toLowerCase()
                .contains(query.toLowerCase()))
        .toList();
    final groups = methods.map((c) => c.group).toSet();
    Widget item(ResearchCommand cmd) => ListTile(
        key: ValueKey('table-${cmd.id}'),
        leading: Icon(commandIcon(cmd.id), color: theme.colorScheme.primary),
        title: Text(cmd.label(en)),
        subtitle: Text(cmd.helpText(en)),
        onTap: () => Navigator.pop(context, cmd.id),
        trailing: const Icon(Icons.chevron_right));
    Widget heading(String text) => Padding(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
        child: Text(text,
            style: theme.textTheme.titleSmall
                ?.copyWith(color: theme.colorScheme.primary)));
    return Dialog(
        insetPadding: const EdgeInsets.all(18),
        child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 680, maxHeight: 700),
            child: Column(children: [
              ListTile(
                  leading: const Icon(Icons.science_outlined),
                  title: Text(en ? 'Research figures' : '科研图表'),
                  trailing:
                      CloseButton(onPressed: () => Navigator.pop(context))),
              Padding(
                  padding: const EdgeInsets.fromLTRB(14, 0, 14, 8),
                  child: TextField(
                      autofocus: true,
                      decoration: InputDecoration(
                          hintText: en
                              ? 'Search by method or discipline'
                              : '搜索方法、学科或缩写',
                          prefixIcon: const Icon(Icons.search)),
                      onChanged: (q) => setState(() => query = q.trim()),
                      onSubmitted: (_) {
                        if (methods.length == 1)
                          Navigator.pop(context, methods.single.id);
                      })),
              Expanded(
                  child: methods.isEmpty
                      ? Center(
                          child: Text(en ? 'No matching method' : '未找到对应方法'))
                      : ListView(key: ValueKey(query), children: [
                          if (query.isEmpty && hint != null) ...[
                            heading(
                                en ? 'Suggested by column titles' : '按表头推荐'),
                            item(commandById(hint))
                          ],
                          for (final group in groups)
                            if (methods.any((c) =>
                                c.group == group &&
                                (query.isNotEmpty || c.id != hint))) ...[
                              heading(methods
                                  .firstWhere((c) => c.group == group)
                                  .groupLabel(en)),
                              for (final cmd in methods)
                                if (cmd.group == group &&
                                    (query.isNotEmpty || cmd.id != hint))
                                  item(cmd)
                            ],
                        ]))
            ])));
  }
}
