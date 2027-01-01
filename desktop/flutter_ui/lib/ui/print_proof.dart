import 'dart:convert';
import 'dart:typed_data';
import 'package:flutter/material.dart';

import '../api.dart';
import 'studio_controls.dart';
import 'tool_drafts.dart';
import 'volume_run.dart';
import 'proof_objects.dart';

const proofPath = '/api/desktop/figures/proof';

String proofScope(Map row, bool en) {
  final range = row['range'];
  if (range is List && range.length == 2) {
    final x = row['x'] ?? (en ? 'unit unspecified' : '单位未标明');
    final y = row['y'];
    return '${range.first} – ${range.last} $x  ·  ${row["points"]} ${en ? "points" : "点"}${y == null ? "" : "  ·  Y $y"}';
  }
  final axes = row['limits'];
  if (axes is Map && axes.isNotEmpty) {
    return '${en ? "Plot limits" : "绘图范围"}  ${axes.entries.map((e) => "${e.key} ${(e.value as List).join(" – ")}").join(" · ")}';
  }
  final labels = [row['x'], row['y']]
      .whereType<String>()
      .where((v) => v.trim().isNotEmpty);
  return labels.isNotEmpty
      ? labels.join(' · ')
      : en
          ? 'As archived · see method'
          : '沿用归档结果，详见方法';
}

String proofTitle(Map row, bool en, [Map<String, String> methods = const {}]) {
  final name =
      methods[row['method']] ?? (en ? row['method'] : row['name']) ?? '—';
  final version = row['version'];
  final id = row['id'] as String;
  return '$name  ${version == null ? (en ? "legacy" : "旧版") : "v$version"}  ·  ${id.substring(0, id.length.clamp(0, 8))}';
}

/// Keep a snapshot of the exact JSON that was previewed. Mutable inspector or
/// layout state must never find its way into the reviewed export.
class PrintProof {
  PrintProof._(this._payload, this.description, this.image);
  final String _payload;
  final Map description;
  final Uint8List? image;
  Map<String, dynamic> get spec => jsonDecode(_payload);
  String get revision => description['revision'];
  List<Map> get rows => (description['results'] as List).cast<Map>();
  List<Map> get layers => (description['layers'] as List).cast<Map>();
  Map<String, dynamic> get _context => {
        'project': description['project'],
        'kind': description['kind'],
        'revision': revision
      };
  bool matches(Map<String, dynamic> other) => jsonEncode(other) == _payload;

  static Future<PrintProof> preview(Api api, Map<String, dynamic> spec, {VolumeRun? volume}) async {
    final payload = jsonEncode(spec);
    final sent = jsonDecode(payload) as Map<String, dynamic>;
    final query = {...sent, 'action': 'preview'};
    final reply = volume == null ? await api.postJson(proofPath, query)
        : await volume.post(proofPath, query);
    final expected = sent['results'] as List? ??
        [for (final panel in sent['options']['panels']) panel['result']];
    if (reply is! Map ||
        reply['project'] != sent['project'] ||
        reply['kind'] != sent['kind'] ||
        reply['results'] is! List ||
        reply['layers'] is! List ||
        reply['options'] is! Map ||
        reply['formats'] is! List ||
        reply['revision'] is! String ||
        !RegExp(r'^[0-9a-f]{64}$').hasMatch(reply['revision']) ||
        reply['results'].length != expected.length ||
        !expected.indexed.every((r) =>
            reply['results'][r.$1]['id'] == r.$2 &&
            reply['results'][r.$1]['project'] == sent['project'])) {
      throw const FormatException('预览的样品或版本不匹配，请重新打开结果。');
    }
    Uint8List? bytes;
    if (sent['kind'] != 'report') {
      bytes = base64Decode(reply['image']);
      if (bytes.length < 24 ||
          ByteData.sublistView(bytes).getUint32(0) != 0x89504e47 ||
          ByteData.sublistView(bytes).getUint32(16) == 0 ||
          ByteData.sublistView(bytes).getUint32(20) == 0) {
        throw const FormatException('无法读取图形预览，请检查版面后重试。');
      }
    }
    return PrintProof._(payload, {...reply}..remove('image'), bytes);
  }

  Future<String?> save(BuildContext context, Api api, bool english, {VolumeRun? volume, VoidCallback? onStart}) async {
    final response = await _deliver(context, api, english, volume: volume, onStart: onStart);
    return response?['path'] as String?;
  }

  static Future<Map?> workflow(BuildContext context, Api api, bool english,
      String project, Map review, Map<String, dynamic> config) async {
    if (review['kind'] != 'workflow' ||
        review['project'] != project ||
        review['revision'] != config['token'] ||
        review['results'] is! List ||
        review['revision'] is! String ||
        !RegExp(r'^[0-9a-f]{64}$').hasMatch(review['revision'])) {
      throw const FormatException('报告版本或来源不匹配，请重新核对。');
    }
    final spec = {
      'kind': 'workflow',
      'project': project,
      'options': {...config}..remove('token')
    };
    return PrintProof._(jsonEncode(spec), review, null)
        ._deliver(context, api, english);
  }

  Future<Map?> _deliver(BuildContext context, Api api, bool english, {VolumeRun? volume, VoidCallback? onStart}) async {
    return ToolDraftScope.whileBusy<Map?>(context, () async {
      final choice =
          await api.postJson(proofPath, {..._context, 'action': 'choose'});
      if (choice is! Map ||
          choice['revision'] != revision ||
          choice['ticket'] is! String ||
          choice['path'] is! String ||
          (choice['path'] as String).isEmpty) {
        throw const FormatException('保存位置与当前预览不匹配，请重新选择。');
      }
      final args = {..._context, 'ticket': choice['ticket']};
      bool consumed = false;
      try {
        if (!context.mounted) return null;
        final ok = await showDialog<bool>(
            context: context,
            builder: (ctx) => _ReviewExport(
                proof: this, english: english, path: choice['path']));
        if (!context.mounted || ok != true) return null;
        final query = {...spec, ...args, 'action': 'save'};
        final saved = volume == null ? await api.postJson(proofPath, query)
            : await volume.post(proofPath, query, onStart: onStart);
        consumed = true;
        if (description['kind'] == 'workflow') {
          if (saved is! Map ||
              saved['job'] is! String ||
              saved['status'] is! String)
            throw const FormatException('报告任务未确认。');
          return saved;
        }
        if (saved is! Map ||
            saved['revision'] != revision ||
            saved['path'] != choice['path'] ||
            saved['output'] is! String ||
            saved['sha256'] is! String ||
            saved['bytes'] is! int ||
            saved['bytes'] <= 0) {
          throw const FormatException('未能核对交付回执，请检查目标文件和导出历史。');
        }
        return saved;
      } finally {
        if (!consumed) {
          // Closing the view can close its client as well. The server also
          // forgets unused tickets after a short interval or on process exit.
          try {
            await api.postJson(proofPath, {...args, 'action': 'discard'});
          } catch (_) {}
        }
      }
    });
  }
}

class _ReviewExport extends StatelessWidget {
  const _ReviewExport(
      {required this.proof, required this.english, required this.path});
  final PrintProof proof;
  final bool english;
  final String path;
  @override
  Widget build(BuildContext context) {
    String tr(String cn, String en) => english ? en : cn;
    final m = proof.description, o = m['options'];
    final range = m['ranges'];
    final c = Theme.of(context).colorScheme;
    return Dialog(
        insetPadding: const EdgeInsets.all(14),
        child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 640, maxHeight: 660),
            child: Padding(
                padding: const EdgeInsets.fromLTRB(18, 10, 18, 12),
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      StudioHeading(tr('核对导出内容', 'Review export'),
                          icon: Icons.inventory_2_outlined),
                      Text(
                          '${m["name"]}  ·  ${m["samples"]} ${tr("个样品", "samples")}  ·  ${m["assets"]} ${m['kind'] == 'workflow' ? tr('份输入', 'inputs') : tr("份本样品原件", "local sources")}  ·  ${proof.rows.length} ${tr("项引用", "references")}'),
                      const SizedBox(height: 6),
                      DecoratedBox(
                          decoration: BoxDecoration(
                              color: c.primaryContainer.withValues(alpha: .5),
                              borderRadius: BorderRadius.circular(7)),
                          child: Padding(
                              padding: const EdgeInsets.all(9),
                              child: ConstrainedBox(
                                  constraints: BoxConstraints(
                                      maxHeight:
                                          MediaQuery.sizeOf(context).height *
                                              .16),
                                  child: SingleChildScrollView(
                                      child: SelectableText(path,
                                          key: const Key('proof-target'),
                                          style: TextStyle(
                                              color: c.onSurface,
                                              fontWeight: FontWeight.w600)))))),
                      const SizedBox(height: 5),
                      Expanded(
                          child: ListView(
                              padding: const EdgeInsets.only(right: 10),
                              children: [
                            StudioValue(tr('文件内容', 'Contents'),
                                (m['formats'] as List).join(' · ')),
                            if (o['width'] != null)
                              StudioValue(tr('尺寸', 'Size'),
                                  '${o["width"]}${o["height"] == null ? "" : " × ${o["height"]}"} mm  ·  ${o["dpi"]} dpi'),
                            if (m['kind'] == 'workflow') ...[
                              Text(tr('报告内图件为位图，另附出版图表包。',
                                  'Images are embedded as rasters. Separate figure packages included.')),
                              if (m['skipped'] != 0)
                                StudioNotice(
                                    tr('${m['skipped']} 份输入尚未完成，仅说明原因。',
                                        '${m['skipped']} unfinished inputs will show status only.'),
                                    warning: true),
                              if (m['window'] is List)
                                StudioValue(tr('统计窗口', 'Statistics window'),
                                    '${m['window'].join(" – ")} ${m["axis"] ?? ""}'),
                            ],
                            if (range is Map)
                              for (final e in range.entries)
                                StudioValue('${tr("共享", "Linked")} ${e.key}',
                                    (e.value['view'] as List).join(' – ')),
                            if (o['title'] != null && o['title'] != '')
                              StudioValue(tr('标题', 'Title'), o['title']),
                            for (final (i, row) in proof.rows.indexed) ...[
                              const Divider(),
                              Text('${i + 1}   ${proofTitle(row, english)}',
                                  style: const TextStyle(
                                      fontWeight: FontWeight.w700)),
                              Text(
                                  '${row["file"]}  ·  ${proofScope(row, english)}'),
                              for (final warning in row['warnings'])
                                StudioNotice('$warning', warning: true)
                            ],
                            StudioValue(
                                tr('版面校验', 'Proof digest'), proof.revision,
                                copy: true),
                            Text(
                                tr('在所选位置保存一份，工具内留存一份供回溯。取消不写文件。',
                                    'A local copy is retained for verification. Cancelling writes nothing.'),
                                style: Theme.of(context).textTheme.bodySmall)
                          ])),
                      const Divider(),
                      Row(mainAxisAlignment: MainAxisAlignment.end, children: [
                        StudioAction(tr('取消', 'Cancel'), Icons.close,
                            () => Navigator.pop(context, false),
                            key: const Key('proof-cancel')),
                        const SizedBox(width: 8),
                        Flexible(
                            child: StudioAction(
                                tr('确认保存', 'Confirm save'),
                                Icons.save_alt_outlined,
                                () => Navigator.pop(context, true),
                                primary: true,
                                key: const Key('proof-confirm')))
                      ])
                    ]))));
  }
}

/// Two optional rails flank the page. At high DPI show one full-width
/// pane at a time and keep the save action on the same bottom edge.
class ProofFrame extends StatefulWidget {
  const ProofFrame(
      {super.key,
      required this.left,
      required this.right,
      required this.page,
      required this.title,
      required this.summary,
      required this.english,
      required this.busy,
      required this.leftName,
      required this.rightName,
      required this.actions,
      this.leftIcon = Icons.layers_outlined,
      this.working = false,
      this.error,
      this.onClose,
      this.onRetry});
  final Widget left, right, page;
  final String title, summary, leftName, rightName;
  final IconData leftIcon;
  final String? error;
  final bool english, busy, working;
  final List<Widget> actions;
  final VoidCallback? onClose, onRetry;
  @override
  State<ProofFrame> createState() => ProofFrameState();
}

class ProofFrameState extends State<ProofFrame> {
  int tab = 0;
  bool compact = false, medium = false;
  void showPage() => setState(() => tab = 0);
  void showProperties() {
    if (compact || medium) setState(() => tab = 2);
  }

  void showLayers() {
    if (compact || medium) setState(() => tab = 1);
  }

  @override
  Widget build(BuildContext context) {
    String tr(String cn, String en) => widget.english ? en : cn;
    final c = Theme.of(context).colorScheme;
    return PopScope(
        canPop: !widget.busy,
        child: Dialog(
            insetPadding:
                const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
            clipBehavior: Clip.antiAlias,
            child: LayoutBuilder(builder: (context, box) {
              compact = box.maxWidth < 770;
              medium = !compact && box.maxWidth < 1080;
              final tiny = box.maxWidth < 495;
              final btnStyle = box.maxWidth < (widget.english ? 720 : 565);
              Widget button(String label, int i, IconData icon) => StudioAction(
                  label,
                  icon,
                  widget.busy ? null : () => setState(() => tab = i),
                  key: ValueKey('print-pane-$i'),
                  selected: tab == i,
                  iconOnly: btnStyle);
              final page =
                  ColoredBox(color: c.surfaceContainerLow, child: widget.page);
              final body = compact
                  ? IndexedStack(
                      index: tab,
                      sizing: StackFit.expand,
                      children: [page, widget.left, widget.right])
                  : Row(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                          if (!medium) ...[
                            SizedBox(
                                width: (box.maxWidth * .18).clamp(205, 260),
                                child: widget.left),
                            const VerticalDivider(width: 1)
                          ],
                          Expanded(child: page),
                          const VerticalDivider(width: 1),
                          SizedBox(
                              width: medium
                                  ? 278
                                  : (box.maxWidth * .235).clamp(285, 345),
                              child: medium
                                  ? IndexedStack(
                                      index: tab == 1 ? 0 : 1,
                                      sizing: StackFit.expand,
                                      children: [widget.left, widget.right])
                                  : widget.right)
                        ]);
              return Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Padding(
                        padding: const EdgeInsets.symmetric(
                            horizontal: 10, vertical: 5),
                        child: Row(children: [
                          if (!tiny) ...[
                            Icon(Icons.auto_stories_outlined,
                                color: c.primary, size: 19),
                            const SizedBox(width: 7)
                          ],
                          Expanded(
                              child: Tooltip(
                                  message: widget.title,
                                  child: Text(widget.title,
                                      maxLines: 1,
                                      overflow: TextOverflow.ellipsis,
                                      style: const TextStyle(
                                          fontWeight: FontWeight.bold,
                                          fontSize: 16)))),
                          if (compact)
                            button(tr('画布', 'Page'), 0, Icons.crop_free),
                          if (compact || medium) ...[
                            button(widget.leftName, 1, widget.leftIcon),
                            button(widget.rightName, 2, Icons.tune)
                          ],
                          if (ToolDraftScope.read(context) == null)
                            StudioAction(
                              tr('关闭', 'Close'),
                              Icons.close,
                              widget.busy
                                  ? null
                                  : widget.onClose ??
                                      () {
                                        if (!ToolDraftScope.requestClose(
                                            context))
                                          Navigator.maybePop(context);
                                      },
                              iconOnly: true,
                              key: const Key('print-close'))
                        ])),
                    if ((widget.busy || widget.working) &&
                        ModalRoute.isCurrentOf(context) != false)
                      const LinearProgressIndicator(minHeight: 2)
                    else
                      const Divider(height: 1),
                    Expanded(
                        child:
                            AbsorbPointer(absorbing: widget.busy, child: body)),
                    if (widget.error != null)
                      ConstrainedBox(
                          constraints:
                              BoxConstraints(maxHeight: box.maxHeight * .22),
                          child: SingleChildScrollView(
                              child: StudioNotice(widget.error!,
                                  error: true,
                                  action: widget.onRetry == null
                                      ? null
                                      : StudioAction(tr('重试', 'Retry'),
                                          Icons.refresh, widget.onRetry,
                                          iconOnly: tiny)))),
                    const Divider(height: 1),
                    Padding(
                        padding: const EdgeInsets.fromLTRB(12, 6, 10, 6),
                        child: Row(children: [
                          Expanded(
                              child: Tooltip(
                                  message: widget.summary,
                                  child: Text(widget.summary,
                                      style: TextStyle(
                                          fontSize: 12.5,
                                          color: c.onSurfaceVariant),
                                      maxLines: 2,
                                      overflow: TextOverflow.ellipsis))),
                          const SizedBox(width: 6),
                          ...widget.actions
                        ]))
                  ]);
            })));
  }
}

class ProofImage extends StatefulWidget {
  const ProofImage(
      {super.key,
      required this.bytes,
      required this.width,
      required this.english,
      this.objects = const {},
      this.place,
      this.transparent = false});
  final Map objects;
  final PlaceObject? place;
  final Uint8List bytes;
  final num width;
  final bool english, transparent;
  @override
  State<ProofImage> createState() => _ProofImageState();
}

class _ProofImageState extends State<ProofImage> {
  final camera = TransformationController();
  @override
  void dispose() {
    camera.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final header = ByteData.sublistView(widget.bytes);
    final aspect = header.getUint32(16) / header.getUint32(20);
    Widget image = Image.memory(widget.bytes,
        fit: BoxFit.contain,
        semanticLabel: widget.english ? 'Print proof' : '出版图预览');
    if (widget.objects.isNotEmpty && widget.place != null) {
      image = ProofObjects(objects: widget.objects, english: widget.english,
          place: widget.place!, child: image);
    }
    return LayoutBuilder(
        builder: (ctx, b) => Column(children: [
              Expanded(
                  child: InteractiveViewer(
                      transformationController: camera,
                      maxScale: 8,
                      child: Center(
                          child: Padding(
                              padding:
                                  const EdgeInsets.fromLTRB(14, 20, 14, 10),
                              child: AspectRatio(
                                  aspectRatio: aspect,
                                  child: DecoratedBox(
                                      decoration: BoxDecoration(
                                          color: Colors.white,
                                          border: Border.all(
                                              color: const Color(0xffd4dfec)),
                                          boxShadow: const [
                                            BoxShadow(
                                                color: Color(0x180a2b53),
                                                blurRadius: 9,
                                                offset: Offset(0, 3))
                                          ]),
                                      child: CustomPaint(
                                          painter: _PaperGuide(
                                              widget.width.toDouble()),
                                          child: image))))))),
              if (b.maxHeight >= 170)
                Padding(
                    padding:
                        const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                    child: Row(children: [
                      Expanded(
                          child: Text(
                              widget.english
                                  ? '5 mm divisions · wheel to zoom · drag to pan'
                                  : '上方每格 5 mm · 滚轮放大，拖动查看细节',
                              style: Theme.of(context).textTheme.bodySmall,
                              maxLines: 2,
                              overflow: TextOverflow.ellipsis)),
                      StudioAction(
                          widget.english ? 'Fit page' : '适应窗口',
                          Icons.fit_screen_outlined,
                          () => camera.value = Matrix4.identity(),
                          iconOnly: b.maxWidth < 460,
                          key: const Key('proof-fit'))
                    ]))
            ]));
  }
}

class _PaperGuide extends CustomPainter {
  const _PaperGuide(this.mm);
  final double mm;
  @override
  void paint(Canvas canvas, Size size) {
    final pen = Paint()
      ..color = const Color(0xff7395c8)
      ..strokeWidth = 1;
    for (int i = 0; i <= mm; i += 5) {
      final x = i * size.width / mm;
      canvas.drawLine(Offset(x, -3), Offset(x, i % 20 == 0 ? -12 : -8), pen);
    }
  }

  @override
  bool shouldRepaint(_PaperGuide old) => old.mm != mm;
}
