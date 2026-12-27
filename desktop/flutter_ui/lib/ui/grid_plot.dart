import 'package:flutter/material.dart';

const _modes = {
  'heatmap': '热力图',
  'contour': '等高线图',
  'surface': '三维曲面',
  'waterfall': '三维瀑布图'
};

class GridPlotDialog extends StatefulWidget {
  const GridPlotDialog({super.key, this.previous});
  final Map? previous;
  @override
  State<GridPlotDialog> createState() => _GridPlotDialogState();
}

class _GridPlotDialogState extends State<GridPlotDialog> {
  late String mode = widget.previous?['mode'] ?? 'heatmap';
  late String palette = widget.previous?['palette'] ?? 'viridis';
  late int levels = widget.previous?['levels'] ?? 8;
  late int azimuth = widget.previous?['azimuth'] ?? -60;
  late int elevation = widget.previous?['elevation'] ?? 30;
  late bool xReverse = widget.previous?['xReverse'] ?? false;
  late bool yReverse = widget.previous?['yReverse'] ?? false;

  Widget scale(
          String label, int value, int lo, int hi, ValueChanged<int> change) =>
      Row(children: [
        SizedBox(width: 120, child: Text('$label  $value')),
        Expanded(
            child: Slider(
                value: value.toDouble(),
                min: lo.toDouble(),
                max: hi.toDouble(),
                divisions: hi - lo,
                onChanged: (v) => setState(() => change(v.round()))))
      ]);

  @override
  Widget build(BuildContext context) => AlertDialog(
          title: const Text('网格制图 · X / Y / Z'),
          scrollable: true,
          content: SizedBox(
              width: 490,
              child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const Text(
                        '每行一个测点。X、Y 各需至少两个不同坐标，坐标对不能重复。Z 为读数，留空表示缺测。'),
                    const SizedBox(height: 4),
                    Text('按已保存的列角色和单位绘图，缺测处不补零。',
                        style: Theme.of(context).textTheme.bodySmall),
                    const SizedBox(height: 12),
                    Wrap(spacing: 6, children: [
                      for (final e in _modes.entries)
                        ChoiceChip(
                            label: Text(e.value),
                            selected: e.key == mode,
                            onSelected: (_) => setState(() => mode = e.key))
                    ]),
                    DropdownButton<String>(
                        value: palette,
                        isExpanded: true,
                        items: [
                          for (final e in const {
                            'viridis': '蓝绿黄 · Viridis',
                            'cividis': '色觉友好 · Cividis',
                            'magma': '紫红黄 · Magma',
                            'coolwarm': '冷暖 · Coolwarm',
                            'gray': '灰度'
                          }.entries)
                            DropdownMenuItem(value: e.key, child: Text(e.value))
                        ],
                        onChanged: (v) => setState(() => palette = v!)),
                    Wrap(spacing: 8, children: [
                      FilterChip(
                          label: const Text('反向 X'),
                          selected: xReverse,
                          onSelected: (v) => setState(() => xReverse = v)),
                      FilterChip(
                          label: const Text('反向 Y'),
                          selected: yReverse,
                          onSelected: (v) => setState(() => yReverse = v))
                    ]),
                    if (mode == 'contour')
                      scale('分级数', levels, 2, 24, (v) => levels = v),
                    if (mode == 'surface' || mode == 'waterfall') ...[
                      scale('方位角 °', azimuth, -180, 180, (v) => azimuth = v),
                      scale('仰角 °', elevation, 5, 85, (v) => elevation = v),
                    ],
                    Text(const {
                      'heatmap': '按真实坐标的中点划分色块。',
                      'contour': '至少需要一个完整的 2×2 网格，四角读数不能全相同。',
                      'surface': '至少需要一个完整的 2×2 网格。只连接相邻测点，缺测处留空。',
                      'waterfall': '按 Y 位置排列 X–Z 曲线，缺测处断开。'
                    }[mode]!),
                  ])),
          actions: [
            TextButton(
                onPressed: () => Navigator.pop(context),
                child: const Text('取消')),
            FilledButton(
                onPressed: () => Navigator.pop(context, <String, dynamic>{
                      'mode': mode,
                      'palette': palette,
                      'levels': levels,
                      'azimuth': azimuth,
                      'elevation': elevation,
                      'xReverse': xReverse,
                      'yReverse': yReverse
                    }),
                child: const Text('生成网格图'))
          ]);
}

class GridReadout extends StatefulWidget {
  const GridReadout({super.key, required this.grid});
  final Map grid;
  @override
  State<GridReadout> createState() => _GridReadoutState();
}

class _GridReadoutState extends State<GridReadout> {
  int x = 0, y = 0;
  @override
  void didUpdateWidget(GridReadout old) {
    super.didUpdateWidget(old);
    if (old.grid != widget.grid) {
      x = 0;
      y = 0;
    }
  }

  Widget axis(String key, int i, ValueChanged<int> update) {
    final values = widget.grid[key] as List;
    return Row(children: [
      SizedBox(
          width: 110,
          child: Text('${key.toUpperCase()}  ${values[i]}',
              overflow: TextOverflow.ellipsis)),
      IconButton(
          tooltip: '上一个 ${key.toUpperCase()} 坐标',
          onPressed: i == 0 ? null : () => setState(() => update(i - 1)),
          icon: const Icon(Icons.chevron_left)),
      Expanded(
          child: Slider(
              value: i.toDouble(),
              max: values.length - 1.0,
              divisions: values.length - 1,
              onChanged: (v) => setState(() => update(v.round())))),
      IconButton(
          tooltip: '下一个 ${key.toUpperCase()} 坐标',
          onPressed: i == values.length - 1
              ? null
              : () => setState(() => update(i + 1)),
          icon: const Icon(Icons.chevron_right)),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final grid = widget.grid;
    final labels = grid['labels'] as List;
    final value = grid['matrix'][y][x];
    return ExpansionTile(
        title: Text('${_modes[grid['mode']]} · 查看测点'),
        subtitle: Text(
            'Z 范围 ${grid['minimum']} – ${grid['maximum']} · 缺测 ${grid['missing']}'),
        children: [
          axis('x', x, (i) => x = i),
          axis('y', y, (i) => y = i),
          SelectableText(
              '${labels[0]} = ${grid['x'][x]}   ${labels[1]} = ${grid['y'][y]}   ${labels[2]} = ${value ?? "缺测"}')
        ]);
  }
}
