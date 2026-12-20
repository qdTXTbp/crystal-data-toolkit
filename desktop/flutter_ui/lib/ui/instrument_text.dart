import 'package:flutter/material.dart';

/// Original instrument declarations, kept separate from user-entered conditions.
class InstrumentTextDetails extends StatelessWidget {
  const InstrumentTextDetails({
    super.key,
    required this.info,
    required this.english,
    this.selectedColumns,
    this.firstFileOnly = false,
  });

  final Map info;
  final bool english, firstFileOnly;
  final List<int>? selectedColumns;

  String tr(String zh, String en) => english ? en : zh;

  String _value(Object? value) {
    final text = value?.toString().trim() ?? '';
    return text.isEmpty ? tr('未声明', 'Unspecified') : text;
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final separator = switch (info['separator']) {
      'tab' => tr('制表符', 'Tab'),
      'comma' => tr('逗号', 'Comma'),
      'semicolon' => tr('分号', 'Semicolon'),
      _ => _value(info['separator']),
    };
    final fields = (info['fields'] as List? ?? const []).whereType<Map>();
    final signals = info['signals'] as List? ?? const [];
    final n = info['points'];
    final range = '${info["start_line"]}–${info["end_line"]}';
    final channels = <String>[];
    for (final (i, signal) in signals.indexed) {
      final column = i + 2;
      final selected = selectedColumns?.contains(column);
      channels.add([
        tr('第 $column 列', 'Col $column'),
        _value(signal),
        if (selected == true) tr('已选为 Y', 'Selected as Y'),
      ].join(' · '));
    }
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 8),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Text([
          tr('仪器文本', 'Instrument text'),
          _value(info['format']),
          if (firstFileOnly) tr('仅首个文本文件', 'First text file only'),
        ].join(' · '), style: theme.textTheme.titleSmall),
        SelectableText([
          [tr('来源', 'Source'), _value(info['origin']), _value(info['data_type'])].join(' · '),
          [
            tr('原始 $n 点', '$n original points'),
            tr('原件第 $range 行', 'Source lines $range'),
            separator,
          ].join(' · '),
          '${tr("横轴", "Axis")} · ${info["first"]} → ${info["last"]} ${_value(info["axis"])}',
          ...channels,
        ].join('\n')),
        for (final message in info['warnings'] as List? ?? const [])
          Text('$message', style: TextStyle(color: theme.colorScheme.error)),
        if (fields.isNotEmpty)
          ExpansionTile(
            tilePadding: EdgeInsets.zero,
            childrenPadding: const EdgeInsets.only(bottom: 8),
            expandedCrossAxisAlignment: CrossAxisAlignment.stretch,
            title: Text(tr('原件测量记录与行号', 'Acquisition records and source lines')),
            children: [
              for (final section in ['header', 'extended'])
                if (fields.any((f) => f['section'] == section)) ...[
                  Text(section == 'header'
                      ? tr('文件头', 'File header')
                      : tr('扩展信息', 'Extended information'),
                      style: theme.textTheme.labelLarge),
                  SelectableText([
                    for (final f in fields.where((f) => f['section'] == section))
                      '${tr("第 ${f['line']} 行", "Line ${f['line']}")} · ${f["label"]} · ${_value(f["value"])}',
                  ].join('\n')),
                ],
            ],
          ),
      ]),
    );
  }
}
