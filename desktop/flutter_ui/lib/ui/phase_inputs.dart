import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'analysis_plot.dart';
import 'studio_controls.dart';

String phaseIdentity(Map item) {
  String short(Object? value, int n) {
    final text = value?.toString() ?? '—';
    return text.substring(0, math.min(n, text.length));
  }

  final cell = item['cell'];
  final group = item['space_group'];
  return [
    '${short(item['project'], 8)} / ${short(item['id'], 8)}',
    if (item['sha256'] != null) 'SHA-256 ${short(item['sha256'], 12)}',
    if (group != null && group != '') '$group',
    if (cell is List && cell.length == 6)
      '${cell.take(3).map((v) => reading(v, digits: 6)).join(' × ')} Å  ${cell.skip(3).map((v) => reading(v)).join(' / ')}°'
  ].join('  ·  ');
}

/// Preflight only. The analysis still resolves every selected asset by project
/// and ID and validates its actual sampling grid before calculating.
class AngleScope {
  const AngleScope(this.lo, this.hi, this.channel, this.wavelength);
  final double lo, hi, wavelength;
  final int channel;

  String? issue(Map source, bool en) {
    String t(String zh, String eng) => en ? eng : zh;
    final r = source['range'];
    if (r is! List ||
        r.length != 2 ||
        !r.every((v) => finiteReading(v) != null)) {
      return t('角度范围缺失', 'Missing range');
    }
    if (finiteReading(r[0])! > lo + 1e-9 || finiteReading(r[1])! < hi - 1e-9)
      return t('未覆盖所选范围', 'Range not covered');
    if (source['channels'] is! List || source['channels'].length <= channel)
      return t('缺少所选通道', 'Missing channel');
    final points = finiteReading(source['points']);
    if (points != null && points < 30)
      return t('原件不足 30 个实测点', 'Under 30 measured points');
    final recorded =
        finiteReading(source['conditions']?['wavelength_angstrom']);
    if (recorded == null) return t('波长未记录，需复核', 'Review missing wavelength');
    if ((recorded - wavelength).abs() > math.max(recorded, wavelength) * 1e-6) {
      return t('波长不一致', 'Wavelength mismatch');
    }
    return null;
  }
}

class AngleScopeDialog extends StatefulWidget {
  const AngleScopeDialog(
      {super.key,
      required this.scope,
      required this.sources,
      required this.current,
      required this.english});
  final AngleScope scope;
  final List<Map> sources;
  final Map current;
  final bool english;

  @override
  State<AngleScopeDialog> createState() => _AngleScopeDialogState();
}

class _AngleScopeDialogState extends State<AngleScopeDialog> {
  final selected = <int>{};
  String t(String zh, String en) => widget.english ? en : zh;
  @override
  Widget build(BuildContext context) {
    final files = [widget.current, for (final i in selected) widget.sources[i]];
    final scope = widget.scope;
    double lower = 1, upper = 175;
    bool complete = true;
    for (final row in files) {
      final r = row['range'];
      if (r is! List ||
          r.length != 2 ||
          !r.every((v) => finiteReading(v) != null)) {
        complete = false;
        continue;
      }
      lower = math.max(lower, finiteReading(r[0])!);
      upper = math.min(upper, finiteReading(r[1])!);
    }
    final overlap = !complete
        ? t('范围缺失', 'Missing limits')
        : lower < upper
            ? '${reading(lower, digits: 7)} – ${reading(upper, digits: 7)}°'
            : t('无共同区间', 'No overlap');
    final count =
        files.where((f) => scope.issue(f, widget.english) != null).length;
    return AlertDialog(
        insetPadding: const EdgeInsets.all(12),
        scrollable: true,
        title: Text(t('XRD 批量范围预检', 'XRD batch range check')),
        content: SizedBox(
            width: 620,
            child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  StudioValue('2θ  ·  #${scope.channel + 1}',
                      '${scope.lo} – ${scope.hi}°  ·  λ ${scope.wavelength} Å'),
                  StudioValue(t('共同区间', 'Common range'), overlap),
                  StudioNotice(
                      t('已选 ${files.length} 份 · $count 份需复核。仅读取目录，不更改处理范围或提交任务。',
                          '${files.length} selected · $count to review. Catalog only. No range changes or job submission.'),
                      warning: count > 0),
                  SizedBox(
                      height: math.min(
                          310.0, MediaQuery.sizeOf(context).height * .38),
                      child: ListView.builder(
                          itemCount: widget.sources.length + 1,
                          itemBuilder: (_, i) {
                            final row =
                                i == 0 ? widget.current : widget.sources[i - 1];
                            final issue = scope.issue(row, widget.english);
                            final values = row['range'];
                            return CheckboxListTile(
                                value: i == 0 || selected.contains(i - 1),
                                onChanged: i == 0
                                    ? null
                                    : (check) => setState(() {
                                          if (check == true) {
                                            selected.add(i - 1);
                                          } else {
                                            selected.remove(i - 1);
                                          }
                                        }),
                                title: Text(
                                    '${row["sample"] ?? ""} · ${row["name"]}'),
                                subtitle: Text(
                                    [
                                      phaseIdentity(row),
                                      if (values is List)
                                        '${values.join(" – ")}°',
                                      'λ ${row["conditions"]?["wavelength_angstrom"] ?? "—"} Å',
                                      issue ?? t('范围覆盖', 'In range'),
                                    ].join(' · '),
                                    style: TextStyle(
                                        color: issue == null
                                            ? null
                                            : Theme.of(context)
                                                .colorScheme
                                                .error)));
                          })),
                ])),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context),
              child: Text(t('关闭', 'Close')))
        ]);
  }
}
