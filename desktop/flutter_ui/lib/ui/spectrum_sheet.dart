import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'spectrum_document.dart';
import 'scientific_labels.dart';
import 'command_icons.dart';
import 'studio_controls.dart';

class SpectrumSheet extends StatefulWidget {
  const SpectrumSheet({super.key, required this.doc, required this.english});
  final SpectrumDocument doc;
  final bool english;
  @override
  State<SpectrumSheet> createState() => _SpectrumSheetState();
}

class _SpectrumSheetState extends State<SpectrumSheet> {
  final _rows = ScrollController();
  final _cols = ScrollController();
  static const double height = 30;
  static const double _rowWidth = 70;
  int? _anchor;
  Object? _location;
  SpectrumDocument get doc => widget.doc;
  String t(String zh, String en) => widget.english ? en : zh;
  @override
  void dispose() {
    _rows.dispose();
    _cols.dispose();
    super.dispose();
  }

  void _reveal(int i) {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted || !_rows.hasClients || !_rows.position.hasContentDimensions)
        return;
      final pos = _rows.position;
      if (i * height < pos.pixels ||
          (i + 1) * height > pos.pixels + pos.viewportDimension) {
        _rows.jumpTo(
            (i * height - math.max(0, pos.viewportDimension - height) * .4)
                .clamp(0.0, pos.maxScrollExtent));
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final c = Theme.of(context).colorScheme;
    final packet = doc.displayed!;
    final trace = doc.input;
    final peakRows = packet.rows;
    final peaks = doc.tableTab == 'peaks' && peakRows.isNotEmpty;
    final extra = packet.traces.where((s) => s.role != 'input').toList();
    final x = doc.xUnit;
    final y = trace.unit.isEmpty ? t('单位待确认', 'unconfirmed') : signalUnitLabel(trace.unit, widget.english);
    final fields = [
      'center',
      'x',
      'height',
      'y',
      'area',
      'fwhm',
      'prominence',
      'fixed',
      'bounds',
      'shape',
      'status'
    ].where((key) => peakRows.any((row) => row.containsKey(key))).toList();
    final labels = {
      'center': t('峰位', 'Center') + ' ($x)',
      'x': t('峰位', 'Position') + ' ($x)',
      'height': t('峰高', 'Height') + ' ($y)',
      'y': t('强度', 'Intensity') + ' ($y)',
      'fwhm': 'FWHM ($x)',
      'area': t('面积', 'Area') + ' ($y · $x)',
      'shape': t('峰型', 'Shape'),
      'prominence': t('突出度', 'Prominence') + ' ($y)',
      'fixed': t('固定', 'Fixed'),
      'bounds': t('边界', 'Bounds'),
      'status': t('状态', 'State')
    };
    final titles = peaks
        ? [for (final key in fields) labels[key]!]
        : [
            'X ($x)',
            'Y ($y)',
            for (final s in extra)
              '${s.name}${s.unit.isEmpty ? "" : " (${s.unit})"}'
          ];
    List<Object?> values(int i) {
      if (peaks) return [for (final key in fields) peakRows[i][key]];
      return [
        trace.x[i],
        trace.y[i],
        for (final s in extra)
          if (s.exact(trace.x[i]) case final int pos) s.y[pos] else null
      ];
    }

    final range = spectrumRows(trace.x, doc.range.$1, doc.range.$2);
    int? rowAtPeak(int i) {
      final p = peakRows[i]['center'] ?? peakRows[i]['x'];
      return p is num ? trace.nearest(p.toDouble()) : null;
    }

    final current = doc.cursor;
    final reveal = (current, peaks, trace);
    if (_location != reveal) {
      _location = reveal;
      if (!peaks && current != null) _reveal(current);
    }
    void select(int i, {bool shift = false}) {
      if (peaks) {
        final index = rowAtPeak(i);
        if (index != null) doc.focusRow(index);
        return;
      }
      if (!doc.frozen &&
          !doc.running &&
          shift &&
          (_anchor ?? current) != null &&
          (_anchor ?? current) != i) {
        final a = (_anchor ?? current)!;
        if (a >= 0 && a < trace.x.length) doc.setRange(trace.x[a], trace.x[i]);
      } else {
        _anchor = i;
      }
      doc.focusRow(i);
    }

    Future<void> copy() async {
      final text = StringBuffer()..writeln(titles.join('\t'));
      final first = peaks ? 0 : range.$1;
      final last = peaks ? peakRows.length : range.$2;
      for (var i = first; i < last; i++) {
        text.writeln(values(i).map((e) => e?.toString() ?? '').join('\t'));
      }
      try {
        await Clipboard.setData(ClipboardData(text: text.toString()));
        if (mounted) {
          doc.notice = t('已复制 ${last - first} 行，剪贴板保留完整数值。',
              'Copied ${last - first} rows at full precision.');
          doc.update();
        }
      } catch (e) {
        if (mounted) {
          doc.error = '$e';
          doc.update();
        }
      }
    }

    return CallbackShortcuts(
        bindings: {
          const SingleActivator(LogicalKeyboardKey.keyC, control: true): copy,
          for (final delta in [-1, 1])
            for (final shift in [false, true])
              SingleActivator(
                  delta < 0
                      ? LogicalKeyboardKey.arrowUp
                      : LogicalKeyboardKey.arrowDown,
                  shift: shift): () {
                if (!peaks)
                  select(
                      ((current ?? range.$1) + delta)
                          .clamp(0, trace.x.length - 1),
                      shift: shift);
              },
        },
        child: Material(
            color: c.surface,
            child: Column(children: [
              Row(children: [
                StudioAction(t('数据', 'Data'), commandIcon('table'), () {
                  doc.tableTab = 'input';
                  doc.update();
                }, key: const Key('trace-tab-data'), selected: !peaks),
                if (peakRows.isNotEmpty)
                  StudioAction(t('峰表', 'Peaks') + ' (${peakRows.length})',
                      commandIcon('quick.peakTable'), () {
                    doc.tableTab = 'peaks';
                    doc.update();
                  }, key: const Key('trace-tab-peaks'), selected: peaks),
                const SizedBox(width: 7),
                Expanded(
                    child: Text(
                        peaks
                            ? t('单击行定位峰位', 'Click a row to locate its peak')
                            : doc.frozen ? t('只读 · 单击行定位', 'Read-only · click a row to locate')
                            : t('Shift 连选 · ${doc.selectedCount} / ${trace.x.length} 行',
                                'Shift to select · ${doc.selectedCount} / ${trace.x.length}'),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                            fontSize: 12, color: c.onSurfaceVariant))),
                StudioAction(peaks ? t('复制全部峰', 'Copy all peaks') : t('复制选区', 'Copy range'), Icons.copy, copy,
                    iconOnly: true),
                              ]),
              Expanded(child: LayoutBuilder(builder: (context, box) {
                final w = math.max(132.0,
                    (box.maxWidth - _rowWidth) / math.max(1, titles.length));
                Widget row(int i) {
                  final header = i < 0;
                  final sel = !header &&
                      !peaks &&
                      doc.selection != null &&
                      i >= range.$1 &&
                      i < range.$2;
                  final here = !header &&
                      current != null &&
                      current == (peaks ? rowAtPeak(i) : i);
                  Widget cell(Object? value, double width) {
                    final text = value is num
                        ? spectrumNumber(value, 10)
                        : value?.toString() ?? '—';
                    return Container(
                        width: width,
                        height: height,
                        padding: const EdgeInsets.symmetric(horizontal: 9),
                        alignment: Alignment.centerRight,
                        decoration: BoxDecoration(
                            border: Border(
                                right: BorderSide(color: c.outlineVariant),
                                bottom: BorderSide(
                                    color: c.outlineVariant
                                        .withValues(alpha: .5)))),
                        child: Tooltip(
                            message: value?.toString() ??
                                t('当前网格无此点，不以零填充。', 'No match on this grid.'),
                            child: Text(text,
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: TextStyle(
                                    fontFeatures: const [
                                      FontFeature.tabularFigures()
                                    ],
                                    fontSize: 13,
                                    color: here ? c.onPrimary : c.onSurface,
                                    fontWeight: header || here
                                        ? FontWeight.w600
                                        : FontWeight.normal))));
                  }

                  final cells = Row(children: [
                    cell(header ? '#' : '${i + 1}', _rowWidth),
                    for (final val in header ? titles : values(i)) cell(val, w)
                  ]);
                  return Material(
                      color: header
                          ? c.surfaceContainer
                          : here
                              ? c.primary
                              : sel
                                  ? c.primaryContainer
                                  : c.surface,
                      child: header
                          ? cells
                          : InkWell(
                              key: ValueKey(('trace', peaks, i)),
                              onTap: () => select(i,
                                  shift:
                                      HardwareKeyboard.instance.isShiftPressed),
                              child: cells));
                }

                return Scrollbar(
                    controller: _cols,
                    thumbVisibility:
                        w * titles.length + _rowWidth > box.maxWidth + 1,
                    notificationPredicate: (n) =>
                        n.metrics.axis == Axis.horizontal,
                    child: SingleChildScrollView(
                        controller: _cols,
                        scrollDirection: Axis.horizontal,
                        child: SizedBox(
                            width: _rowWidth + w * titles.length,
                            child: Column(children: [
                              row(-1),
                              Expanded(
                                  child: ListView.builder(
                                      controller: _rows,
                                      itemExtent: height,
                                      itemCount: peaks
                                          ? peakRows.length
                                          : trace.x.length,
                                      itemBuilder: (_, i) => row(i))),
                            ]))));
              }))
            ])));
  }
}
