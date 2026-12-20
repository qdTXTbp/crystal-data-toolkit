import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter/services.dart';
import '../api.dart';
import 'spectrum_task.dart';

part 'spectrum_comparison.dart';
part 'spectrum_reference.dart';

const spectrumWindowPath = '/api/desktop/spectroscopy/window';

class LargeSpectrum extends StatefulWidget {
  const LargeSpectrum(
      {super.key,
      required this.api,
      required this.project,
      required this.asset,
      required this.sha,
      this.initial,
      this.onViewport,
      required this.saved,
      required this.derived});
  final Map? initial;
  final ValueChanged<Map<String, dynamic>>? onViewport;
  final ValueChanged<String> derived;
  final Api api;
  final String project, asset, sha;
  final ValueChanged<Map<String, dynamic>> saved;
  @override
  State<LargeSpectrum> createState() => _LargeSpectrumState();
}

class _LargeSpectrumState extends State<LargeSpectrum> {
  final left = TextEditingController(), right = TextEditingController();
  Map? view;
  String note = '';
  bool busy = false;
  Map? point;
  bool probing = false;
  int query = 0;
  SpectrumTask? task;

  SpectrumTask begin(int token) {
    task?.cancel();
    return task = SpectrumTask(widget.api, widget.project, asset: widget.asset, changed: () {
      if (mounted && token == query) setState(() {});
    });
  }
  List<int> compare(Map? source) =>
      [for (final m in source?['comparisons'] ?? const []) m['channel'] as int];

  Future<void> inspect(double target, [int shift = 0]) async {
    final v = view;
    if (v == null || busy || (shift != 0 && probing)) return;
    final token = ++query;
    final extras = compare(v);
    setState(() {
      probing = true;
      note = '';
    });
    try {
      final p = await begin(token).run(spectrumWindowPath, {
        'project': widget.project,
        'asset': widget.asset,
        'sha256': widget.sha,
        'action': 'probe',
        'target': target,
        'shift': shift,
        'lo': v['lo'],
        'hi': v['hi'],
        'channel': v['channel'],
        if (extras.isNotEmpty) 'compare': extras,
      });
      if (!mounted || token != query) return;
      final keys = [v['channel'], ...extras];
      if (p['sha256'] != widget.sha ||
          p['x'] < v['lo'] ||
          p['x'] > v['hi'] ||
          p['values'].length != keys.length ||
          keys.indexed
              .any((pair) => p['values'][pair.$1]['channel'] != pair.$2)) {
        throw const FormatException('实测点和当前预览不一致，请重试。');
      }
      point = p;
      remember();
    } catch (e) {
      if (mounted && token == query) note = e.toString();
    } finally {
      if (mounted && token == query) setState(() => probing = false);
    }
  }

  final history = <(double, double)>[];

  @override
  void initState() {
    super.initState();
    restore();
  }

  @override
  void didUpdateWidget(LargeSpectrum oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.asset != widget.asset ||
        oldWidget.project != widget.project ||
        oldWidget.sha != widget.sha) {
      query++;
      busy = probing = false;
      view = point = null;
      history.clear();
      left.clear();
      right.clear();
      restore();
    }
  }

  void remember() {
    final v = view;
    if (v == null) return;
    widget.onViewport?.call({
      'sha256': widget.sha,
      'channel': v['channel'],
      'compare': compare(v),
      'lo': v['lo'],
      'hi': v['hi'],
      if (point != null) 'target': point!['x']
    });
  }

  Future<void> restore() async {
    final state = widget.initial;
    if (state == null || state['sha256'] != widget.sha) {
      await load();
      return;
    }
    final token = query + 1;
    await load(
        lo: (state['lo'] as num).toDouble(),
        hi: (state['hi'] as num).toDouble(),
        channel: state['channel'],
        extras: List<int>.from(state['compare'] ?? const []));
    if (!mounted || query != token) return;
    if (view == null) {
      final warning = note;
      await load(reset: true);
      if (mounted && query == token + 1 && view != null) {
        setState(() => note = '原区间无法恢复，已显示全谱 · $warning');
      }
    } else if (state['target'] is num) {
      await inspect((state['target'] as num).toDouble());
    }
  }

  @override
  void dispose() {
    task?.cancel();
    left.dispose();
    right.dispose();
    super.dispose();
  }

  Future<void> load(
      {double? lo,
      double? hi,
      int? channel,
      List<int>? extras,
      bool back = false,
      bool reset = false,
      String action = "preview"}) async {
    if (busy) return;
    final old = view;
    final primary = channel ?? old?['channel'] ?? 0;
    final other = extras ?? compare(old);
    if (old != null && channel != null && other.contains(channel)) {
      other[other.indexOf(channel)] = old['channel'];
    }
    final token = ++query;
    setState(() {
      busy = true;
      note = '';
      probing = false;
    });
    try {
      final request = <String, dynamic>{
        'action': action,
        'project': widget.project,
        'asset': widget.asset,
        'channel': primary,
        if (other.isNotEmpty) 'compare': other,
        if (lo != null) 'lo': lo,
        if (hi != null) 'hi': hi,
        'sha256': widget.sha
      };
      final Map? reply;
      if (action == 'preview') {
        reply = await begin(token).run(spectrumWindowPath, request);
      } else {
        // Keep the source document in place while a write can still commit.
        // A late cancellation must return the actual database receipt.
        task?.cancel();
        task = null;
        final source = widget;
        reply = await showDialog<Map>(
            context: context,
            barrierDismissible: false,
            builder: (_) => SpectrumImportProgress.save(
                source.api, source.project, source.asset, request));
      }
      if (reply == null || !mounted || token != query) return;
      if (action != 'preview') {
        final record = reply['record'] as Map<String, dynamic>;
        if (record['project'] != widget.project ||
            record['asset'] != widget.asset)
          throw const FormatException('样品已切换，请检查导出记录。');
        widget.saved(record);
        if (action == 'derive') {
          widget.derived(reply['asset'] as String);
          return;
        }
        note = '已保存区间统计和 ${reply["points"]} 个实测点 · ${reply["path"]}';
      } else {
        if (reply['channel'] != primary ||
            compare(reply).join(',') != other.join(',')) {
          throw const FormatException('返回的通道与所选通道不一致，请重试。');
        }
        if (reply['sha256'] != widget.sha)
          throw const FormatException('原件已变化，请重新打开。');
        if (reset) {
          history.clear();
        } else if (back) {
          history.removeLast();
        } else if (old != null &&
            channel == null &&
            (reply['lo'] != old['lo'] || reply['hi'] != old['hi'])) {
          history.add((old['lo'], old['hi']));
          if (history.length > 30) history.removeAt(0);
        }
        point = null;
        view = reply;
        left.text = reply['lo'].toString();
        right.text = reply['hi'].toString();
        if (old != null || reset) remember();
      }
    } on SpectrumCancelled {
      if (mounted && token == query) {
        query++; // A cancelled restored viewport must not trigger an automatic retry.
        setState(() {
          busy = false;
          note = '已取消谱图任务。';
        });
      }
    } catch (e) {
      if (mounted && token == query) note = e.toString();
    } finally {
      if (mounted && token == query) setState(() => busy = false);
    }
  }

  void save(Map v, String action) {
    if (left.text != v['lo'].toString() || right.text != v['hi'].toString()) {
      setState(() => note = '请先点击“查看区间”，核对实际范围。');
      return;
    }
    load(action: action, lo: v['lo'], hi: v['hi']);
  }

  void manual() {
    final a = double.tryParse(left.text), b = double.tryParse(right.text);
    if (a == null || b == null || !a.isFinite || !b.isFinite) {
      setState(() => note = '请输入有限的起止坐标。');
      return;
    }
    load(lo: a, hi: b);
  }

  String fmt(num v) => v.toStringAsPrecision(7);
  @override
  Widget build(BuildContext context) {
    final v = view;
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      if (busy || probing) const LinearProgressIndicator(),
      if ((busy || probing) && task != null && task!.state.isNotEmpty)
        Wrap(crossAxisAlignment: WrapCrossAlignment.center, children: [
          Text(task!.requested && task!.state == 'running' ? '正在取消' : task!.message),
          TextButton(
              onPressed: task!.canCancel ? () => setState(task!.cancel) : null,
              child: const Text('取消谱图任务')),
        ]),
      if (note.isNotEmpty) SelectableText(note),
      if (v == null && !busy)
        OutlinedButton(onPressed: load, child: const Text('重试谱图预览')),
      if (v != null) ...[
        Wrap(
            spacing: 10,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Text('大谱图 · 实验性', style: Theme.of(context).textTheme.titleMedium),
              SizedBox(
                  width: 168,
                  child: DropdownButton<int>(
                      isExpanded: true,
                      value: v['channel'],
                      items: [
                        for (int i = 0; i < v['channels'].length; i++)
                          DropdownMenuItem(
                              value: i,
                              child: Text('${i + 1} · ${v["channels"][i]}',
                                  overflow: TextOverflow.ellipsis))
                      ],
                      onChanged: busy
                          ? null
                          : (i) => load(channel: i, lo: v['lo'], hi: v['hi']))),
              Text('${v["axis"]} · ${v["total"]} 点'),
            ]),
        if (v['channels'].length > 1)
          Wrap(
              spacing: 6,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                const Text('同步对照'),
                for (int i = 0; i < v['channels'].length; i++)
                  if (i != v['channel'])
                    FilterChip(
                        key: ValueKey('compare-$i'),
                        label: Text('${i + 1} · ${v["channels"][i]}'),
                        selected: compare(v).contains(i),
                        onSelected: busy
                            ? null
                            : (active) {
                                final others = compare(v);
                                if (active) {
                                  others.add(i);
                                } else {
                                  others.remove(i);
                                }
                                load(lo: v['lo'], hi: v['hi'], extras: others);
                              })
              ]),
        Text('横向拖动放大，Ctrl + 滚轮缩放，Shift 拖动平移，双击复位，单击定位实测点'
                ' · 区间 ${v["count"]} 点 · 显示 ${v["x"].length} 点' +
            (v['step'] == 1 ? '（逐点）' : '（每 ${v["step"]} 点保留极值）')),
        if (compare(v).isNotEmpty)
          const Text('各通道共用横轴，纵轴分别缩放。统计、导出和派生包含全部已选通道。'),
        _LinkedPlots(
          view: v,
          point: point,
          busy: busy,
          reset: () => load(reset: true),
          inspect: inspect,
          range: (a, b) => load(lo: a, hi: b),
        ),
        if (probing) const Text('正在读取实测点…'),
        if (point != null) ...[
          SelectableText(
              '实测 X = ${point!["x"]} · 原采集序号 ${point!["sample"]}（从 1 起）'),
          for (final value in point!['values'])
            SelectableText(
                '通道 ${value["channel"] + 1} · ${value["label"]}（原列 ${value["column"]}）  Y = ${value["y"]}'),
          Wrap(spacing: 6, children: [
            for (final shift in [-1, 1])
              TextButton.icon(
                  onPressed: busy ||
                          probing ||
                          point![shift < 0 ? 'hasLower' : 'hasHigher'] != true
                      ? null
                      : () => inspect(point!['x'], shift),
                  icon: Icon(
                      shift < 0 ? Icons.chevron_left : Icons.chevron_right),
                  label: Text(shift < 0 ? '前一实测点' : '后一实测点')),
            TextButton(
                onPressed: busy
                    ? null
                    : () => setState(() {
                          query++;
                          probing = false;
                          point = null;
                          remember();
                        }),
                child: const Text('清除定位'))
          ])
        ],
        Wrap(
            spacing: 8,
            runSpacing: 6,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              for (final e in [(left, '起点'), (right, '终点')])
                SizedBox(
                    width: 130,
                    child: TextField(
                        controller: e.$1,
                        enabled: !busy,
                        onSubmitted: (_) => manual(),
                        decoration:
                            InputDecoration(labelText: e.$2, isDense: true))),
              OutlinedButton(
                  onPressed: busy ? null : manual, child: const Text('查看区间')),
              TextButton(
                  onPressed: busy || history.isEmpty
                      ? null
                      : () => load(
                          lo: history.last.$1, hi: history.last.$2, back: true),
                  child: const Text('上一区间')),
              TextButton(
                  onPressed: busy ? null : () => load(reset: true),
                  child: const Text('全谱'))
            ]),
        const SizedBox(height: 6),
        for (final t in [v, ...?v['comparisons']])
          SelectableText(
              '${compare(v).isEmpty ? "" : "通道 ${t["channel"] + 1} · "}'
              '实测强度 ${fmt(t["stats"]["minimum"])} ～ ${fmt(t["stats"]["maximum"])}'
              ' · 最大值位置 ${fmt(t["stats"]["peak_x"])} · 均值 ${fmt(t["stats"]["mean"])}'
              ' · 有符号积分 ${fmt(t["stats"]["area"])}'),
        const Text('按横轴升序计算当前区间全部实测点的梯形积分，未扣底。边界取区间内首末实测点。'),
        Wrap(spacing: 8, children: [
          FilledButton.tonalIcon(
              icon: const Icon(Icons.download_outlined),
              label: Text('保存统计并导出当前 ${v["count"]} 点 CSV'),
              onPressed: busy ? null : () => save(v, 'export')),
          OutlinedButton.icon(
              icon: const Icon(Icons.content_cut_outlined),
              label: const Text('派生分析曲线'),
              onPressed: busy || v['count'] < 3 || v['count'] > 150000
                  ? null
                  : () => save(v, 'derive')),
        ]),
        const Text('选择 3–150,000 点可派生曲线，继续预处理、寻峰和拟合。保留原件及实验条件。'),
        const Divider()
      ]
    ]);
  }
}

class _Envelope extends CustomPainter {
  _Envelope(this.view, this.trace, this.colors, this.anchor, this.tip,
      this.cursor, this.pinned);
  final Map trace;
  final Offset? pinned;
  final Map view;
  final ColorScheme colors;
  final double? anchor, tip, cursor;
  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()..color = colors.surfaceContainerLow;
    canvas.drawRect(Offset.zero & size, paint);
    paint.color = colors.outlineVariant;
    for (int i = 1; i < 4; i++) {
      final y = size.height * i / 4;
      canvas.drawLine(Offset(0, y), Offset(size.width, y), paint);
    }
    final path = Path();
    final double lo = view['lo'],
        hi = view['hi'],
        min = trace['stats']['minimum'],
        max = trace['stats']['maximum'];
    for (int i = 0; i < trace['x'].length; i++) {
      final dx = (trace['x'][i] - lo) / (hi - lo) * size.width;
      final dy = min == max
          ? size.height / 2
          : 6 + (max - trace['y'][i]) / (max - min) * (size.height - 12);
      if (i == 0) {
        path.moveTo(dx, dy);
      } else {
        path.lineTo(dx, dy);
      }
    }
    paint
      ..color = colors.primary
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.4;
    canvas.drawPath(path, paint);
    if (pinned != null) {
      final dx = (pinned!.dx - lo) / (hi - lo) * size.width;
      final dy = min == max
          ? size.height / 2
          : 6 + (max - pinned!.dy) / (max - min) * (size.height - 12);
      paint
        ..color = colors.onSurface
        ..strokeWidth = 1;
      canvas.drawLine(Offset(dx, 0), Offset(dx, size.height), paint);
      canvas.drawLine(Offset(0, dy), Offset(size.width, dy), paint);
      canvas.drawCircle(Offset(dx, dy), 4, paint..style = PaintingStyle.fill);
      paint
        ..color = colors.primary
        ..style = PaintingStyle.stroke;
    }
    if (cursor != null)
      canvas.drawLine(Offset(cursor!, 0), Offset(cursor!, size.height), paint);
    if (anchor != null && tip != null) {
      paint
        ..style = PaintingStyle.fill
        ..color = colors.primary.withValues(alpha: .17);
      canvas.drawRect(
          Rect.fromPoints(Offset(anchor!, 0), Offset(tip!, size.height)),
          paint);
    }
  }

  @override
  bool shouldRepaint(_Envelope old) =>
      view != old.view ||
      trace != old.trace ||
      pinned != old.pinned ||
      colors != old.colors ||
      anchor != old.anchor ||
      tip != old.tip ||
      cursor != old.cursor;
}
