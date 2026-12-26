import 'dart:convert';
import 'package:flutter/material.dart';
import 'batch_review.dart';

/// A comparison is calculated on the selected snapshots only. The original
/// maps are never modified or submitted for execution.
typedef TaskSnapshot = ({String title, String id, Map fields});

Map<String, String> _parameters(TaskSnapshot snapshot) {
  final result = <String, String>{};
  void flatten(String path, Object? value) {
    if (value is Map && value.isNotEmpty) {
      for (final entry in value.entries) {
        final key =
            entry.key.toString().replaceAll('~', '~0').replaceAll('/', '~1');
        flatten(path.isEmpty ? key : '$path/$key', entry.value);
      }
    } else {
      result[path] = jsonEncode(value);
    }
  }

  flatten('', snapshot.fields);
  return result;
}

class TaskCompare extends StatefulWidget {
  const TaskCompare(
      {super.key,
      required this.left,
      required this.right,
      required this.english});
  final TaskSnapshot left, right;
  final bool english;
  @override
  State<TaskCompare> createState() => _CompareState();
}

class _CompareState extends State<TaskCompare> {
  late final left = _parameters(widget.left), right = _parameters(widget.right);
  late final keys = (left.keys.toSet()..addAll(right.keys)).toList()
    ..sort((a, b) {
      final delta = _rank(a) - _rank(b);
      return delta == 0 ? a.compareTo(b) : delta;
    });
  late final changes = keys.where((k) => left[k] != right[k]).toList();
  bool all = false, technical = false;
  String t(String zh, String en) => widget.english ? en : zh;

  bool _proof(String path) {
    final field = path.split('/').last;
    return field.endsWith('sha256') ||
        const {
          'id',
          'job',
          'asset',
          'template',
          'project',
          'result',
          'parent',
          'origin',
          'request',
          'request_id',
          'proof',
          'inputs'
        }.contains(field);
  }

  int _rank(String path) {
    if (_proof(path)) return 8;
    if (path == 'order') return 0;
    if (path.startsWith('files/') && !path.contains('/source/')) {
      return switch (path.split('/').last) {
        'status' => 1,
        'error' => 2,
        'review' => 3,
        'result_version' => 4,
        _ => 6,
      };
    }
    if (path.contains('/source/')) return 7;
    return 5;
  }

  String _field(String path) {
    final parts = path.split('/');
    final labels = const {
      'asset': ('原件编号', 'File ID'),
      'files': ('文件', 'Files'),
      'order': ('文件及次序', 'Files in order'),
      'error': ('失败原因', 'Error'),
      'review': ('复核信息', 'Review'),
      'result_version': ('结果版本', 'Result version'),
      'operation': ('操作', 'Operation'),
      'status': ('状态', 'Status'),
      'origin': ('来源', 'Origin'),
      'source': ('来源', 'Source'),
      'scope': ('选区', 'Scope'),
      'channel': ('通道', 'Channel'),
      'threshold': ('阈值', 'Threshold'),
      'range': ('范围', 'Range'),
      'x_unit': ('横轴单位', 'X unit'),
      'y_unit': ('信号单位', 'Signal unit'),
      'options': ('参数', 'Options'),
      'preparation': ('预处理', 'Preparation'),
      'workspace': ('工作区', 'Workspace'),
      'parameters': ('方法', 'Method'),
      'publication': ('出版', 'Publication'),
      'parent': ('父版本', 'Parent'),
      'result': ('结果编号', 'Result ID'),
      'job': ('任务编号', 'Job ID'),
      'provenance': ('溯源', 'Provenance'),
      'version': ('版本', 'Version'),
      'name': ('名称', 'Name'),
      'size': ('字节数', 'Bytes'),
      'bytes': ('字节数', 'Bytes'),
      'points': ('点数', 'Points'),
      'action': ('操作', 'Action'),
      'template': ('模板编号', 'Template ID'),
      'normalize': ('归一化', 'Normalization'),
      'baseline': ('基线', 'Baseline'),
      'output_unit': ('输出单位', 'Output unit'),
      'method': ('方法', 'Method'),
      'revision': ('修订号', 'Revision'),
    };
    String label(String name) {
      final value = labels[name];
      return value == null
          ? name.replaceAll('~1', '/').replaceAll('~0', '~')
          : t(value.$1, value.$2);
    }

    if (parts.length > 2 && parts.first == 'files') {
      final id = parts[1];
      final file =
          widget.left.fields['files']?[id] ?? widget.right.fields['files']?[id];
      return [
        '${file?['name'] ?? '—'}  ·  ${batchShort(id)}',
        ...parts.skip(2).map(label)
      ].join(' › ');
    }
    return parts.map(label).join(' › ');
  }

  String _value(Map<String, String> source, String key) {
    final raw = source[key];
    if (raw == null) return t('未记录', 'Missing');
    final value = jsonDecode(raw);
    if (value == null) return '—';
    if (key == 'order' && value is List && widget.left.fields['files'] is Map) {
      final files = (identical(source, left) ? widget.left : widget.right)
          .fields['files'];
      return [
        for (final id in value)
          '${files?[id]?['name'] ?? '—'} · ${batchShort(id)}'
      ].join('\n');
    }
    if (key.endsWith('/status')) return batchStatus(value, widget.english);
    if (key.endsWith('/action') && value == 'copy') return t('复用', 'Copy');
    if (key.endsWith('/action') && value == 'retry') return t('重试', 'Retry');
    if (key.endsWith('operation')) return batchOperation(value, widget.english);
    if (key.endsWith('/channel') && value is int) return '${value + 1}';
    if (key.endsWith('/range') && value is List && value.length == 2) {
      final unit = source['${key.substring(0, key.length - 5)}x_unit'];
      return '${batchBounds(value)}${unit != null ? ' ${jsonDecode(unit)}' : ''}';
    }
    if (value is List && value.isEmpty) return t('无', 'None');
    if (value is List && value.every((v) => v is String))
      return value.join(' · ');
    return value is String ? value : raw;
  }

  Widget _values(String a, String b) {
    Widget part(String side, String value) =>
        SelectableText('$side   $value', style: const TextStyle(fontSize: 13));
    return LayoutBuilder(builder: (ctx, box) {
      if (box.maxWidth < 510)
        return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [part('A', a), part('B', b)]);
      return Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Expanded(child: part('A', a)),
        const SizedBox(width: 12),
        Expanded(child: part('B', b))
      ]);
    });
  }

  @override
  Widget build(BuildContext context) {
    final fields = all ? keys : changes;
    final proofCount = fields.where(_proof).length;
    final visible =
        technical ? fields : fields.where((v) => !_proof(v)).toList();
    final count = changes.length;
    return Dialog(
        insetPadding: const EdgeInsets.all(16),
        child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 760, maxHeight: 606),
            child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(children: [
                        Expanded(
                            child: Text(
                                t('比较参数与来源', 'Compare parameters and sources'),
                                style:
                                    Theme.of(context).textTheme.titleMedium)),
                        const CloseButton()
                      ]),
                      _values('${widget.left.title}\n${widget.left.id}',
                          '${widget.right.title}\n${widget.right.id}'),
                      Wrap(
                          spacing: 10,
                          runSpacing: 3,
                          crossAxisAlignment: WrapCrossAlignment.center,
                          children: [
                            Text(t('共 $count 处不同', '$count differences')),
                            FilterChip(
                                label: Text(t('显示相同项', 'Show equal fields')),
                                selected: all,
                                onSelected: (v) => setState(() => all = v)),
                            if (proofCount > 0)
                              FilterChip(
                                  label: Text(t('编号与摘要 ($proofCount)',
                                      'IDs and hashes ($proofCount)')),
                                  selected: technical,
                                  onSelected: (v) =>
                                      setState(() => technical = v)),
                          ]),
                      if (visible.isEmpty)
                        Text(proofCount > 0
                            ? t('当前仅有来源编号或摘要等字段，请展开核对。',
                                'Only identifiers and hashes remain. Expand to inspect them.')
                            : t('所列参数和来源字段相同。',
                                'All listed parameter and source fields match.')),
                      Expanded(
                          child: ListView.builder(
                              itemCount: visible.length,
                              itemBuilder: (ctx, i) {
                                final key = visible[i];
                                return Column(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                      const Divider(),
                                      Tooltip(
                                          message: key,
                                          child: SelectableText(_field(key),
                                              style: TextStyle(
                                                  fontWeight: FontWeight.w600,
                                                  color: left[key] != right[key]
                                                      ? Theme.of(ctx)
                                                          .colorScheme
                                                          .primary
                                                      : null))),
                                      _values(_value(left, key),
                                          _value(right, key)),
                                    ]);
                              })),
                    ]))));
  }
}
