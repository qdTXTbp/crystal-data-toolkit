import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import '../theme.dart';
import 'command_icons.dart';
import 'tool_windows.dart';
import 'tool_session.dart';

const stages = ['导入', '处理', '分析', '制图', '报告'];
const stageIcons = [
  Icons.input,
  Icons.transform,
  Icons.analytics_outlined,
  Icons.auto_graph,
  Icons.assignment_outlined
];
const groups = ['晶体与 XRD', '光谱分析', '宝石观察'];
const groupIcons = [Icons.grain, Icons.multiline_chart, Icons.diamond_outlined];
const tasks = <String, (String, String)>{
  'home': ('科研工作台', 'Workspace'),
  'data': ('数据', 'Data'),
  'structure': ('结构', 'Structure'),
  'library': ('检索', 'Search'),
  'learn': ('学习中心', 'Learning'),
  'import': ('导入到样品', 'Import to sample'),
  'cif': ('导入 CIF', 'Open CIF'),
  'inbox': ('仪器档案', 'Instruments'),
  'table': ('编辑数据表', 'Edit table'),
  'preprocess': ('预处理', 'Preprocess'),
  'batch': ('批量分析', 'Batch'),
  'workflow': ('科研工作流', 'Workflow'),
  'stats': ('样品对照', 'Compare'),
  'quick': ('快速分析', 'Quick analysis'),
  'plot': ('绘图', 'Plot'),
  'open': ('打开原件绘图', 'Plot source'),
  'publication': ('出版排版', 'Publication'),
  'outputs': ('导出历史', 'Export history'),
  'assistant': ('科研助手', 'Assistant'),
  'report': ('样品报告', 'Sample report'),
  'panels': ('多子图排版', 'Panel layout'),
  'spectrumReport': ('光谱报告', 'Spectrum report'),
  'crystal': ('三维测量', '3D measurement'),
  'section': ('晶面切片', 'Section'),
  'xrd': ('多相 XRD', 'Multiphase XRD'),
  'index': ('CIF 索引', 'CIF index'),
  'lattice': ('晶胞几何', 'Lattice'),
  'peaks': ('找峰', 'Peaks'),
  'fit': ('分峰拟合', 'Peak fitting'),
  'quant': ('光谱定量', 'Quantitation'),
  'pls': ('PLS1 定量', 'PLS1 calibration'),
  'observe': ('观察记录', 'Observation'),
  'micro': ('显微测量', 'Microscopy'),
  'compare': ('联合对照', 'Gem comparison'),
  'color': ('透射色度', 'Colorimetry')
};
const _primary = [
  ['home', 'import', 'data', 'cif', 'inbox'],
  ['home', 'data', 'table', 'preprocess', 'batch'],
  ['home', 'quick', 'stats', 'workflow', 'library'],
  ['home', 'plot', 'structure', 'panels', 'publication'],
  ['home', 'report', 'publication', 'outputs', 'spectrumReport', 'assistant']
];
const _special = [
  ['crystal', 'section', 'xrd', 'index', 'lattice', 'structure'],
  ['fit', 'peaks', 'quant', 'pls', 'preprocess'],
  ['observe', 'micro', 'compare', 'color']
];
const _en = [
  'Import',
  'Process',
  'Analyze',
  'Plot',
  'Report',
  'Crystal & XRD',
  'Spectra',
  'Gemology'
];

class ResearchPreferences {
  ResearchPreferences();
  List<int> order = [0, 1, 2];
  final pinned = <int>{}, hidden = <int>{};
  bool automatic = true;
  ResearchPreferences.from(Map data) {
    List<int> indices(String key) =>
        (data[key] is List ? (data[key] as List) : const [])
            .whereType<int>()
            .where((i) => i >= 0 && i < groups.length)
            .toSet()
            .toList();
    order = {...indices('order'), 0, 1, 2}.toList();
    hidden.addAll(indices('hidden'));
    pinned.addAll(indices('pinned').where((i) => !hidden.contains(i)));
    automatic = data['auto'] != false;
  }
  Map<String, dynamic> json() => {
        'order': order,
        'hidden': hidden.toList(),
        'pinned': pinned.toList(),
        'auto': automatic
      };
  List<int> expanded(String? kind) {
    final focus = switch (kind?.toLowerCase()) {
      'structure' || 'cif' || 'xrd' => 0,
      'raman' || 'ir' || 'uvvis' || 'ftir' || 'spectrum' => 1,
      'gem' || 'json' || 'photo' => 2,
      _ => -1
    };
    return order
        .where((i) =>
            !hidden.contains(i) &&
            (pinned.contains(i) || automatic && focus == i))
        .toList();
  }
}

class ResearchNavigation extends StatefulWidget {
  const ResearchNavigation(
      {super.key,
      required this.tok,
      required this.stage,
      required this.kind,
      required this.english,
      required this.changeStage,
      required this.run,
      this.windows,
      this.preferences});
  final Tok tok;
  final bool english;
  final int stage;
  final String? kind;
  final ValueChanged<int> changeStage;
  final ValueChanged<String> run;
  final ToolWindows? windows;
  final File? preferences;
  @override
  State<ResearchNavigation> createState() => _ResearchNavigationState();
}

class _ResearchNavigationState extends State<ResearchNavigation> {
  ResearchPreferences prefs = ResearchPreferences();
  String text(String cn, String en) => widget.english ? en : cn;
  String task(String id) => text(tasks[id]!.$1, tasks[id]!.$2);
  String group(int i) => text(groups[i], _en[5 + i]);
  @override
  void initState() {
    super.initState();
    final file = widget.preferences;
    try {
      if (file != null && file.existsSync())
        prefs = ResearchPreferences.from(jsonDecode(file.readAsStringSync()));
    } catch (_) {
      /* Use visible defaults until settings are explicitly saved. */
    }
  }

  Future<void> customize() async {
    var edit = ResearchPreferences.from(prefs.json());
    final ok = await showDialog<bool>(
        context: context,
        builder: (c) => StatefulBuilder(
            builder: (c, update) => AlertDialog(
                    title: Text(text('自定义专业入口', 'Customize tools')),
                    content: SizedBox(
                        width: 460,
                        child: SingleChildScrollView(
                            child: Column(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                              SwitchListTile(
                                  value: edit.automatic,
                                  title: Text(text(
                                      '跟随当前原件展开', 'Expand for active source')),
                                  subtitle: Text(text('固定项保持展开，隐藏项只在搜索中显示。',
                                      'Pinned items stay open. Hidden tools remain searchable.')),
                                  onChanged: (v) =>
                                      update(() => edit.automatic = v)),
                              for (final i in edit.order)
                                Row(children: [
                                  Expanded(child: Text(group(i))),
                                  IconButton(
                                      tooltip: text('上移', 'Move up'),
                                      icon: const Icon(Icons.arrow_upward),
                                      onPressed: i == edit.order.first
                                          ? null
                                          : () => update(() {
                                                final k = edit.order.indexOf(i);
                                                edit.order.removeAt(k);
                                                edit.order.insert(k - 1, i);
                                              })),
                                  IconButton(
                                      tooltip: text('下移', 'Move down'),
                                      icon: const Icon(Icons.arrow_downward),
                                      onPressed: i == edit.order.last
                                          ? null
                                          : () => update(() {
                                                final k = edit.order.indexOf(i);
                                                edit.order.removeAt(k);
                                                edit.order.insert(k + 1, i);
                                              })),
                                  IconButton(
                                      tooltip: text('固定', 'Pin'),
                                      isSelected: edit.pinned.contains(i),
                                      icon: const Icon(Icons.push_pin_outlined),
                                      selectedIcon: const Icon(Icons.push_pin),
                                      onPressed: () => update(() {
                                            edit.hidden.remove(i);
                                            if (!edit.pinned.add(i))
                                              edit.pinned.remove(i);
                                          })),
                                  IconButton(
                                      tooltip:
                                          text('隐藏或显示', 'Toggle visibility'),
                                      icon: Icon(edit.hidden.contains(i)
                                          ? Icons.visibility_off
                                          : Icons.visibility_outlined),
                                      onPressed: () => update(() {
                                            edit.pinned.remove(i);
                                            if (!edit.hidden.add(i))
                                              edit.hidden.remove(i);
                                          }))
                                ])
                            ]))),
                    actions: [
                      TextButton(
                          onPressed: () =>
                              update(() => edit = ResearchPreferences()),
                          child: Text(text('恢复默认', 'Reset'))),
                      TextButton(
                          onPressed: () => Navigator.pop(c),
                          child: Text(text('取消', 'Cancel'))),
                      FilledButton(
                          onPressed: () => Navigator.pop(c, true),
                          child: Text(text('应用', 'Apply')))
                    ])));
    if (!mounted || ok != true) return;
    setState(() => prefs = edit);
    final file = widget.preferences;
    if (file == null) return;
    try {
      file.parent.createSync(recursive: true);
      final tmp = File(file.path + '.$pid.tmp');
      tmp.writeAsStringSync(jsonEncode(prefs.json()), flush: true);
      tmp.renameSync(file.path);
    } on FileSystemException {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content:
              Text(text('本次设置生效，无法保存到本机。', 'Could not persist preferences.'))));
    }
  }

  Widget _button(String label, VoidCallback run,
      {required IconData icon, bool selected = false, Key? key}) {
    final t = widget.tok;
    return TextButton(
        key: key,
        onPressed: run,
        style: TextButton.styleFrom(
            padding: const EdgeInsets.symmetric(horizontal: 9),
            minimumSize: const Size(24, 32),
            tapTargetSize: MaterialTapTargetSize.shrinkWrap,
            foregroundColor: selected ? t.accent : t.text,
            backgroundColor: selected ? t.accentBg : null),
        child: Row(mainAxisSize: MainAxisSize.min, children: [
          Icon(icon, size: 16),
          const SizedBox(width: 5),
          Text(label,
              style: TextStyle(
                  fontSize: 13,
                  fontWeight: selected ? FontWeight.w700 : FontWeight.w500))
        ]));
  }

  Widget _menuLabel(String id, String label) => Row(children: [
        Icon(commandIcon(id), size: 17),
        const SizedBox(width: 8),
        Expanded(
            child: Text(label, maxLines: 2, overflow: TextOverflow.ellipsis)),
      ]);

  Widget _strip(List<Widget> items) => Expanded(
      child: SingleChildScrollView(
          scrollDirection: Axis.horizontal, child: Row(children: items)));
  @override
  Widget build(BuildContext context) {
    final t = widget.tok, expanded = prefs.expanded(widget.kind);
    final commands = {
      ..._primary[widget.stage],
      for (final i in expanded) ..._special[i]
    };
    return Material(
        color: t.panel,
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          Padding(
              padding: const EdgeInsets.symmetric(horizontal: 8),
              child: Row(children: [
                _strip([
                  for (int i = 0; i < 5; i++)
                    _button(
                        text(stages[i], _en[i]), () => widget.changeStage(i),
                        selected: i == widget.stage,
                        icon: stageIcons[i],
                        key: ValueKey('stage-$i')),
                  const SizedBox(width: 12),
                  for (final i in prefs.order)
                    if (!prefs.hidden.contains(i))
                      PopupMenuButton<String>(
                          tooltip: group(i),
                          onSelected: widget.run,
                          itemBuilder: (_) => [
                                for (final id in _special[i])
                                  PopupMenuItem(
                                      value: id,
                                      child: _menuLabel(id, task(id)))
                              ],
                          child: Padding(
                              padding: const EdgeInsets.symmetric(
                                  horizontal: 7, vertical: 8),
                              child: Row(children: [
                                Icon(groupIcons[i],
                                    size: 16,
                                    color: expanded.contains(i)
                                        ? t.accent
                                        : t.dim),
                                const SizedBox(width: 4),
                                if (prefs.pinned.contains(i)) ...[
                                  Icon(Icons.push_pin,
                                      size: 13, color: t.accent),
                                  const SizedBox(width: 3),
                                ],
                                Text(group(i) + ' ▾',
                                    style: TextStyle(
                                        color: expanded.contains(i)
                                            ? t.accent
                                            : t.text,
                                        fontSize: 13)),
                              ])))
                ]),
                IconButton(
                    tooltip: text('自定义专业入口', 'Customize tools'),
                    onPressed: customize,
                    icon: const Icon(Icons.tune, size: 19)),
                if (widget.windows case final windows?)
                  ListenableBuilder(
                      listenable: windows,
                      builder: (_, __) => PopupMenuButton<ToolWindowKey>(
                          tooltip: text('编辑窗口', 'Editors'),
                          enabled: windows.active,
                          icon: Badge.count(
                              count: windows.titles.length,
                              isLabelVisible: windows.active,
                              child: const Icon(Icons.filter_none, size: 18)),
                          onSelected: windows.focus,
                          itemBuilder: (_) => [
                                for (final e in windows.titles.entries)
                                  PopupMenuItem(
                                      value: e.key,
                                      child: Tooltip(
                                          message: e.value,
                                          child:
                                              _menuLabel(e.key.tool, e.value)))
                              ])),
                _button(task('learn'), () => widget.run('learn'),
                    icon: commandIcon('learn'))
              ])),
          Container(
              color: t.panel2,
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
              child: Row(children: [
                _strip([
                  for (final id in commands)
                    _button(task(id), () => widget.run(id),
                        icon: commandIcon(id))
                ]),
                PopupMenuButton<String>(
                    tooltip: text('全部任务', 'All tasks'),
                    icon: const Icon(Icons.more_horiz, size: 18),
                    onSelected: widget.run,
                    itemBuilder: (_) => [
                          for (final id in tasks.keys)
                            PopupMenuItem(
                                value: id, child: _menuLabel(id, task(id)))
                        ])
              ]))
        ]));
  }
}
