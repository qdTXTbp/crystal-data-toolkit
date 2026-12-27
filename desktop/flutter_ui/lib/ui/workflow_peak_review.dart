import 'package:flutter/material.dart';
import 'scientific_labels.dart';

/// A decision is bound to a single run's archived peak table and fit interval.
Future<Map<String, dynamic>?> chooseWorkflowPeaks(
    BuildContext context, Map review, String source) {
  final ids = <int>{};
  final limit = review['limit'] as int;
  final rows = review['rows'] as List;
  String fmt(num? n) => n?.toStringAsPrecision(7) ?? '—';
  return showDialog<Map<String, dynamic>>(
      context: context,
      barrierDismissible: false,
      builder: (_) => StatefulBuilder(builder: (context, update) {
            final widths = <num>[
              for (final r in rows)
                if (ids.contains(r['peak_id'])) r['fwhm'] as num
            ]..sort();
            final middle = widths.length ~/ 2;
            final shared = widths.isEmpty
                ? null
                : (widths[middle] + widths[(widths.length - 1) ~/ 2]) / 2;
            return AlertDialog(
                title: Text('复核拟合初始峰 · ${ids.length} / $limit'),
                content: SizedBox(
                    width: 645,
                    height: 490,
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                              '$source · 通道 ${review["channel"] + 1} · 峰表 v${review["version"]}',
                              maxLines: 2,
                              overflow: TextOverflow.ellipsis),
                          Text(
                              '${review["axis"]} · ${review["lo"]} – ${review["hi"]} · 区间外 ${review["omitted"]} 个'),
                          Text(review['share_width'] == true
                              ? '峰高初值取突出度。共享半高全宽的初值取所选峰实测半高全宽的中位数 ${fmt(shared)}。'
                              : '峰高初值取突出度，峰宽初值取实测半高全宽。'),
                          const Text('请核对峰位与原谱。未勾选的峰不参与初始化。'),
                          Expanded(
                              child: ListView.builder(
                            itemCount: rows.length + 1,
                            itemBuilder: (_, i) {
                              if (i == 0) {
                                return Column(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                      for (final warning in review["warnings"])
                                        Text('需复核 · $warning',
                                            style: TextStyle(
                                                color: Theme.of(context)
                                                    .colorScheme
                                                    .error)),
                                    ]);
                              }
                              final r = rows[i - 1];
                              final key = r['peak_id'] as int;
                              final blocked = r["reason"] != '';
                              return CheckboxListTile(
                                  key: ValueKey('peak-$key'),
                                  value: ids.contains(key),
                                  title: Text('峰 $key · ${fmt(r["x"])}'),
                                  subtitle: Text(blocked
                                      ? peakWidthLabel(r["reason"])
                                      : '突出度 ${fmt(r["prominence"])} · 半高全宽 ${fmt(r["fwhm"])}'),
                                  onChanged: blocked ||
                                          ids.length >= limit &&
                                              !ids.contains(key)
                                      ? null
                                      : (v) => update(() {
                                            if (v == true) {
                                              ids.add(key);
                                            } else {
                                              ids.remove(key);
                                            }
                                          }));
                            },
                          )),
                        ])),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(context),
                      child: const Text('稍后复核')),
                  FilledButton(
                      onPressed: ids.isEmpty
                          ? null
                          : () => Navigator.pop(context, <String, dynamic>{
                                'token': review['token'],
                                'ids': ids.toList()..sort(),
                              }),
                      child: const Text('确认并拟合'))
                ]);
          }));
}
