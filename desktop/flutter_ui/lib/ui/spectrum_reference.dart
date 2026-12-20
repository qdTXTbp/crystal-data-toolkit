part of 'large_spectrum.dart';

/// Read-only reference. The horizontal extent follows the active document,
/// but the trace contains only measurements covered by the pinned source.
class SpectrumReference extends StatefulWidget {
  const SpectrumReference(
      {super.key,
      required this.api,
      required this.project,
      required this.source,
      required this.original,
      this.initial,
      this.primary,
      this.viewport});
  final Api api;
  final String project;
  final Map source;
  final Widget original;
  final Map? primary, viewport, initial;
  @override
  State<SpectrumReference> createState() => _SpectrumReferenceState();
}

class _SpectrumReferenceState extends State<SpectrumReference> {
  bool follow = true;
  late int channel;
  int generation = 0;
  Map? data, point;
  String error = '', hint = '';
  bool pending = false;
  SpectrumTask? task;

  @override
  void dispose() {
    task?.cancel();
    super.dispose();
  }
  (double, double, int)? cached;
  Map get meta => widget.source['metadata'];
  bool get compatible =>
      widget.primary?['metadata']?['large'] == true &&
      widget.primary!['kind'] == widget.source['kind'] &&
      widget.primary!['metadata']['axis'] == meta['axis'];
  bool get linked => follow && compatible;
  Map? get window => linked ? widget.viewport : widget.initial;
  List get bounds =>
      linked ? widget.primary!['metadata']['range'] : meta['range'];
  double get start => ((window?['lo'] ?? bounds[0]) as num).toDouble();
  double get end => ((window?['hi'] ?? bounds[1]) as num).toDouble();
  double? get target => (window?['target'] as num?)?.toDouble();

  (Object?, Object?, Object?, Object?, Object?) identity(SpectrumReference w) =>
      (
        w.primary?['id'],
        w.primary?['sha256'],
        w.viewport?['lo'],
        w.viewport?['hi'],
        w.viewport?['target']
      );

  @override
  void initState() {
    super.initState();
    channel = widget.initial?['channel'] ?? 0;
    load();
  }

  @override
  void didUpdateWidget(SpectrumReference old) {
    super.didUpdateWidget(old);
    if (old.project != widget.project ||
        old.source['id'] != widget.source['id'] ||
        old.source['sha256'] != widget.source['sha256']) {
      cached = null;
      channel = widget.initial?['channel'] ?? 0;
      load();
    } else if (identity(old) != identity(widget) && follow) {
      load();
    }
  }

  Future<void> load() async {
    final token = ++generation;
    task?.cancel();
    final reading = task = SpectrumTask(widget.api, widget.project,
        asset: widget.source['id'], changed: () {
      if (mounted && token == generation) setState(() {});
    });
    final lower = math.max(start, (meta['range'][0] as num).toDouble());
    final upper = math.min(end, (meta['range'][1] as num).toDouble());
    final key = (lower, upper, channel);
    final x = target;
    final body = <String, dynamic>{
      'project': widget.project,
      'asset': widget.source['id'],
      'sha256': widget.source['sha256'],
      'channel': channel,
      'lo': lower,
      'hi': upper
    };
    point = null;
    hint = error = '';
    pending = false;
    if (key != cached) data = null;
    if (lower >= upper) {
      error = '两幅谱图在当前区间没有足够的重叠范围。请放大范围或关闭跟随。';
      return;
    }
    if (lower > start || upper < end) hint = '参考谱只覆盖部分区间，空白处未测量。';
    try {
      if (data == null) {
        pending = true;
        final reply = await reading.run(
            spectrumWindowPath, {'action': 'preview', ...body});
        if (!mounted || token != generation) return;
        if (reply['sha256'] != body['sha256'] ||
            reply['channel'] != channel ||
            reply['lo'] < lower ||
            reply['hi'] > upper) throw const FormatException('参考谱来源或区间不符。');
        cached = key;
        data = reply;
      }
      if (x != null) {
        if (x < lower || x > upper) {
          hint = '定位位置超出参考谱测量范围，未外推。';
        } else {
          pending = true;
          final reply = await reading.run(
              spectrumWindowPath, {'action': 'probe', ...body, 'target': x});
          if (!mounted || token != generation) return;
          if (reply['sha256'] != body['sha256'] ||
              reply['values'].single['channel'] != channel ||
              reply['x'] < lower ||
              reply['x'] > upper) throw const FormatException('参考谱定位与文件不符。');
          point = reply;
        }
      }
    } catch (e) {
      if (mounted && token == generation) error = e.toString();
    } finally {
      if (mounted && token == generation && pending)
        setState(() => pending = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final v = data, p = point;
    final colors = Theme.of(context).colorScheme;
    final channels = meta['channels'] as List;
    final marker = p == null ? null : Offset(p['x'], p['values'].single['y']);
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text('参考谱 · ${meta["axis"]}',
          style: Theme.of(context).textTheme.titleSmall),
      if (compatible)
        FilterChip(
            label: const Text('跟随主图横轴与定位'),
            selected: follow,
            onSelected: (v) {
              setState(() => follow = v);
              load();
            })
      else
        const Text('在主窗打开同类大谱图即可同步横轴。'),
      if (channels.length > 1)
        DropdownButton<int>(
            isExpanded: true,
            value: channel,
            items: [
              for (final (i, label) in channels.indexed)
                DropdownMenuItem(
                    value: i,
                    child: Text('参考通道 ${i + 1} · $label',
                        overflow: TextOverflow.ellipsis))
            ],
            onChanged: (i) {
              if (i != null) {
                setState(() => channel = i);
                load();
              }
            }),
      if (pending) const LinearProgressIndicator(),
      if (pending && task?.canCancel == true)
        TextButton(
            onPressed: () => setState(task!.cancel), child: const Text('取消参考谱任务')),
      if (error.isNotEmpty) ...[
        Text(error, style: TextStyle(color: colors.error)),
        TextButton(
            onPressed: () {
              setState(() {
                cached = null;
              });
              load();
            },
            child: const Text('重试参考谱'))
      ],
      if (hint.isNotEmpty) Text(hint),
      if (v != null) ...[
        LayoutBuilder(builder: (context, box) {
          final cursor = target == null
              ? null
              : (target! - start) / (end - start) * box.maxWidth;
          return CustomPaint(
              key: const Key('reference-envelope'),
              size: Size(box.maxWidth, 158),
              painter: _Envelope({'lo': start, 'hi': end}, v, colors, null,
                  null, cursor, marker));
        }),
        Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
          Flexible(child: Text(start.toStringAsPrecision(7))),
          Flexible(child: Text(end.toStringAsPrecision(7)))
        ]),
        SelectableText('实际范围 ${v["lo"]} ～ ${v["hi"]} · ${v["count"]} 点'
            '\n独立纵轴 ${v["stats"]["minimum"]} ～ ${v["stats"]["maximum"]}'),
        if (p != null)
          SelectableText('参考实测 X = ${p["x"]} · Y = ${p["values"].single["y"]}'
              '\n原采集序号 ${p["sample"]}'
              '${linked ? " · 参考减主图 ΔX = ${(p["x"] - target!).toStringAsPrecision(7)}" : ""}'),
        if (linked) const Text('按原始坐标对照，未做峰位校正。ΔX 仅表示采样位置差。'),
      ],
      ExpansionTile(title: const Text('查看参考原始行'), children: [widget.original])
    ]);
  }
}
