import 'dart:async';
import 'dart:convert';
import 'print_proof.dart';
import 'drag_guard.dart';
import 'volume_run.dart';
import 'studio_controls.dart';
import 'preset_buttons.dart';
import 'publication_rules.dart';
import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'tool_drafts.dart';
import '../api.dart';

part 'studio_publication.dart';

class PublicationDialog extends StatefulWidget {
  const PublicationDialog(
      {super.key,
      required this.api,
      required this.project,
      this.templateTitle,
      this.studio=false, this.english=false,
      this.records = const [],
      this.methods = const {},
      required this.record});
  final String? templateTitle;
  final bool studio,english;
  final List records;
  final Map<String, String> methods;
  final Api api;
  final String project;
  final Map<String, dynamic> record;
  @override
  State<PublicationDialog> createState() => _PublicationDialogState();
}

class _PublicationDialogState extends State<PublicationDialog> {
  int width = 85, dpi = 300, digits = 4, font = 8;
  double line = 1;
  bool mono = false, reverse = false, legend = true, busy = false;
  String? error;
  final _page=GlobalKey<ProofFrameState>();
  final _proofFocus = FocusNode();
  Map<String,dynamic> _appearance={};
  final _undoStyle=<Map>[],_redoStyle=<Map>[];
  Timer? _schedule;
  VolumeRun? _volume;
  int _revision=0,_fieldSeq=0;
  int _failedProofRevision = -1;
  String _section='paper';
  bool _rendering=false,_queued=false,_invalidWidth=false;
  List<Map> _layers=const [];
  PrintProof? _proof;
  final _panelScroll=ScrollController();
  bool get useProof=>widget.studio&&!templateMode;
  void _paint(VoidCallback update){if(mounted)setState(update);}
  @override void dispose(){
    _schedule?.cancel();
    unawaited(_volume?.cancel());
    _panelScroll.dispose();
    _proofFocus.dispose();
    super.dispose();
  }
  String footnote = '';
  static const extras = {
    'tiff': 'TIFF',
    'eps': 'EPS',
    'docx': 'Word 三线表',
    'transparent': '透明背景（EPS 除外）'
  };
  final selectedExtras = <String>{};
  void restoreExtras(Map saved) {
    selectedExtras
      ..clear()
      ..addAll(extras.keys.where((key) => saved[key] == true));
  }

  bool serif = true;
  late final records = ToolDraftScope.read(context)==null ? publicationRecords(widget.records) : const [];
  late Map<String, dynamic> record = widget.record;
  late PublicationControls? plot = PublicationControls.forData(record['data']);
  bool switching = false;
  late String title = widget.templateTitle ?? '';
  bool get templateMode => widget.templateTitle != null;

  void confirmTemplate() {
    if (title.trim().isEmpty) {
      setState(() => error = '请填写模板名。');
      return;
    }
    Navigator.pop(context, <String, dynamic>{
      'title': title.trim(),
      'publication': {
        'width': width,
        'font': font,
        'dpi': dpi,
        'line': line,
        'decimals': digits,
        'mono': mono,
        'reverse': reverse,
        'legend': legend,
        for (final key in selectedExtras) key: true,
        if (serif) 'family': 'serif',
        if (footnote.isNotEmpty) 'footnote': footnote
      }
    });
  }

  late Future<Uint8List> image;
  String get url =>
      Uri(path: '/api/desktop/project/publication', queryParameters: {
        'id': widget.project,
        'result': record['id'].toString(),
        for (final key in extras.keys)
          key: selectedExtras.contains(key) ? '1' : '0',
        'footnote': footnote,
        'family': serif ? 'serif' : 'sans',
        'width': '$width',
        'dpi': '$dpi',
        'decimals': '$digits',
        'font': '$font',
        'line': '$line',
        'legend': legend ? '1' : '0',
        'mono': mono ? '1' : '0',
        'reverse': reverse ? '1' : '0',
      }).toString();

  @override
  void initState() {
    super.initState();
    final draft=ToolDraftScope.restore(context,'publication');
    final saved = draft??widget.record['params']?['provenance']?['batch']?['publication'];
    if (saved != null) {
      width = saved['width'];
      font = saved['font'];
      dpi = saved['dpi'];
      line = (saved['line'] as num).toDouble();
      digits = saved['decimals'];
      mono = saved['mono'];
      reverse = saved['reverse'];
      legend = saved['legend'];
      footnote = saved['footnote'] ?? '';
      serif = saved['family'] == 'serif';
      restoreExtras(saved);
    }
    if (saved == null) {
      if (record['operation'] == 'paper_table') {
        width = 180;
        if ((record['data']['paper_table']['headings'] as List).length <= 63)
          selectedExtras.add('docx');
      }
      reverse = record['data']?['axes']?['xReverse'] == true;
      final spectral = widget.record['data']['spectral_view'];
      if (widget.record['data']['projection'] != null || spectral != null)
        width = 180;
      if (spectral != null) mono = spectral['palette'] == 'mono';
    }
    if(useProof){
      if(saved?['appearance'] is Map)_appearance=Map<String,dynamic>.from(saved['appearance']);
      _render(_revision);
    }else{
      image = widget.api.getBytes('$url&preview=1');
    }
  }

  void change(VoidCallback update) {
    if(useProof){_refreshStyle(update);return;}
    setState(() {
      update();
      error = null;
      image = widget.api.getBytes('$url&preview=1');
    });
    ToolDraftScope.read(context)?.onChanged({
      'tool':'publication','version':1,'width':width,'font':font,'dpi':dpi,'line':line,
      'decimals':digits,'mono':mono,'reverse':reverse,'legend':legend,
      'footnote':footnote,'family':serif?'serif':'sans',
      for(final key in extras.keys)key:selectedExtras.contains(key)
    });
  }

  Future<void> editPage() async {
    final form = GlobalKey<FormState>();
    var input = width.toString();
    var note = footnote;
    final ok = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
                title: const Text('自定义版宽与脚注'),
                content: SizedBox(
                    width: 420,
                    child: SingleChildScrollView(
                        child: Form(
                            key: form,
                            child: Column(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  TextFormField(
                                      initialValue: input,
                                      keyboardType: TextInputType.number,
                                      decoration: const InputDecoration(
                                          labelText: '版宽 (mm)',
                                          helperText: '70–220 的整数'),
                                      onChanged: (v) => input = v.trim(),
                                      validator: (_) {
                                        final n =
                                            int.tryParse(input, radix: 10);
                                        return n == null || n < 70 || n > 220
                                            ? '请输入 70–220 之间的整数'
                                            : null;
                                      }),
                                  TextFormField(
                                      initialValue: note,
                                      maxLength: 160,
                                      decoration: const InputDecoration(
                                          labelText: '图表脚注',
                                          hintText: '例如 拉曼位移已用硅峰校准'),
                                      onChanged: (v) => note = v,
                                      validator: (_) => note.runes.length > 160
                                          ? '脚注最多 160 个字符'
                                          : null)
                                ])))),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(ctx),
                      child: const Text('取消')),
                  FilledButton(
                      onPressed: () {
                        if (form.currentState!.validate())
                          Navigator.pop(ctx, true);
                      },
                      child: const Text('应用'))
                ]));
    if (mounted && ok == true)
      change(() {
        width = int.parse(input);
        footnote = note.trim();
      });
  }

  Future<void> selectResult(String id) async {
    if (id == record['id'] || switching || busy) return;
    setState(() {
      switching = true;
      error = null;
    });
    try {
      final next = await widget.api.getJson(Uri(
              path: '/api/desktop/project/result',
              queryParameters: {'id': widget.project, 'result': id}).toString())
          as Map<String, dynamic>;
      if (!canPublish(next)) throw StateError('仪器方法请从方法档案导出。');
      if (next['id'] != id || next['project'] != widget.project)
        throw StateError('结果与当前项目不匹配');
      if (mounted)
        change(() {
          record = next;
          if(useProof){
            _appearance={};
            _layers=const [];
            _section='paper';
            _invalidWidth=false;
            _fieldSeq++;
            _proof=null;
          }
          plot = PublicationControls.forData(next['data']);
          // Physical axis direction and notes belong to the selected measurement.
          reverse = record['data']?['axes']?['xReverse'] ??
              record['params']?['provenance']?['batch']?['publication']
                  ?['reverse'] ??
              false;
          footnote = record['params']?['provenance']?['batch']?['publication']
                  ?['footnote'] ??
              '';
        });
    } catch (e) {
      if (mounted) setState(() => error = e.toString());
    } finally {
      if (mounted) setState(() => switching = false);
    }
  }

  Widget resultList() => ListView.builder(
      itemCount: records.length,
      itemBuilder: (context, index) {
        final item = records[index];
        final trace = item['params']?['provenance'];
        final inputs = trace?['inputs'] as List?;
        final name = inputs?.firstOrNull?['name'] ?? item['asset'];
        return ListTile(
            dense: true,
            selected: item['id'] == record['id'],
            title: Text(
                '${widget.methods[item["operation"]] ?? item["operation"]} · v${trace?["version"] ?? "?"}'),
            subtitle:
                Text('$name', maxLines: 2, overflow: TextOverflow.ellipsis),
            onTap: busy || switching ? null : () => selectResult(item['id']));
      });

  Future<void> save() async {
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final response = await widget.api.getJson(url);
      if (mounted) Navigator.pop(context, response['path']);
    } catch (e) {
      if (mounted)
        setState(() {
          error = e.toString();
          busy = false;
        });
    }
  }

  Widget choice<T>(
          String label, T value, List<T> values, ValueChanged<T> apply) =>
      SizedBox(
          width: 124,
          child: DropdownButtonFormField<T>(
              key: ValueKey("$label-$value"),
              initialValue: value,
              decoration: InputDecoration(labelText: label, isDense: true),
              items: [
                for (final v in values)
                  DropdownMenuItem(value: v, child: Text('$v'))
              ],
              onChanged: busy
                  ? null
                  : (v) {
                      if (v != null) change(() => apply(v));
                    }));

  @override
  Widget build(BuildContext context) {
    if(useProof)return EditHistoryKeys(
        focusNode:_proofFocus,
        onHistory:(back)=>_history(!back),
        child:_studioPublication());
    final data = record['data'];
    final graph = plot;
    final grid = data['grid_plot'] != null;
    final accessible = data['spectral_view'] != null ||
        (data['series'] != null &&
            ![
              'sheet_plot',
              'extension_chart',
              'facets',
              'grid_plot',
              'spectral_stats',
              'projection',
              'evidence',
              'joint_fit',
              'gem_report',
              'line_width',
              'multiphase'
            ].any((key) => data[key] != null));
    final selectable = !templateMode && records.length > 1;
    final wide = selectable && MediaQuery.sizeOf(context).width >= 1120;
    final controls =
        Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      if (templateMode)
        TextFormField(
            initialValue: title,
            maxLength: 80,
            decoration: const InputDecoration(
                labelText: '模板名', helperText: '同名保存为新版本，旧任务保留原参数和版式。'),
            onChanged: (v) => title = v),
      if (!busy)
        PresetButtons(
            api: widget.api,
            domain: 'publication',
            value: {
              'width': width,
              'dpi': dpi,
              'digits': digits,
              'font': font,
              'line': line,
              'mono': mono,
              'reverse': reverse,
              'legend': legend,
              for (final key in selectedExtras) key: true,
              if (serif) 'family': 'serif',
              if (footnote.isNotEmpty) 'footnote': footnote
            },
            apply: (v) => change(() {
                  width = v['width'];
                  dpi = v['dpi'];
                  digits = v['digits'];
                  font = v['font'];
                  line = (v['line'] as num).toDouble();
                  mono = v['mono'];
                  reverse = v['reverse'];
                  legend = v['legend'];
                  footnote = v['footnote'] ?? '';
                  serif = v['family'] == 'serif';
                  restoreExtras(v);
                })),
      const SizedBox(height: 10),
      Wrap(spacing: 6, runSpacing: 4, children: [
        for (final size in [
          ('单栏 85 mm', 85, 8, 1.0),
          ('双栏 180 mm', 180, 9, 1.0),
          ('A4 版心 170 mm', 170, 10, 1.5),
        ])
          ActionChip(
              label: Text(size.$1),
              onPressed: busy
                  ? null
                  : () => change(() {
                        width = size.$2;
                        font = size.$3;
                        line = size.$4;
                      })),
        if (accessible)
          ActionChip(
              label: const Text('色觉友好线型'),
              onPressed: busy
                  ? null
                  : () => change(() {
                        mono = false;
                        legend = true;
                      })),
      ]),
      const SizedBox(height: 14),
      Wrap(spacing: 16, runSpacing: 14, children: [
        choice('版宽 (mm)', width, ({85, 120, 180, width}.toList()..sort()),
            (v) => width = v),
        TextButton.icon(
            onPressed: busy ? null : editPage,
            icon: const Icon(Icons.edit_note),
            label: const Text('版宽与脚注')),
        choice('位图 (dpi)', dpi, [300, 600], (v) => dpi = v),
        choice('字体', serif ? '衬线' : '无衬线', ['无衬线', '衬线'],
            (v) => serif = v == '衬线'),
        choice('字号 (pt)', font, [7, 8, 9, 10], (v) => font = v),
        if (record['operation'] == 'paper_table')
          const Text('小数位和不确定度沿用已保存的三线表设置。')
        else
          choice('表格小数位', digits, [2, 3, 4, 5, 6], (v) => digits = v),
        if (graph?.line == true)
          choice<double>('线宽 (pt)', line, [0.6, 1, 1.5, 2], (v) => line = v),
      ]),
      if (graph != null)
        Wrap(spacing: 8, children: [
          FilterChip(
              label: Text(grid
                  ? '灰度打印'
                  : data['projection'] != null
                      ? '黑白符号'
                      : '黑白线型'),
              selected: mono,
              onSelected: busy ? null : (v) => change(() => mono = v)),
          if (graph.reverse)
            FilterChip(
                label: const Text('横轴反向'),
                selected: reverse,
                onSelected: busy ? null : (v) => change(() => reverse = v)),
          if (graph.legend)
            FilterChip(
                label: const Text('图例'),
                selected: legend,
                onSelected: busy ? null : (v) => change(() => legend = v)),
        ]),
      const SizedBox(height: 8),
      const Text('附件和背景'),
      Wrap(spacing: 8, children: [
        for (final item in extras.entries)
          FilterChip(
              label: Text(item.value),
              selected: selectedExtras.contains(item.key),
              onSelected: busy
                  ? null
                  : (yes) => change(() {
                        if (yes) {
                          selectedExtras.add(item.key);
                        } else {
                          selectedExtras.remove(item.key);
                        }
                      }))
      ]),
      if (footnote.isNotEmpty) Text('脚注 · $footnote'),
    ]);
    final preview =
        Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(record['data']['summary'].toString()),
      Text('版宽 $width mm · $dpi dpi · ${(width * dpi / 25.4).floor()} px'),
      if (switching) const LinearProgressIndicator(),
      const SizedBox(height: 12),
      SizedBox(
          height: 330,
          child: Center(
              child: FutureBuilder<Uint8List>(
                  future: image,
                  builder: (context, snapshot) {
                    if (snapshot.connectionState != ConnectionState.done)
                      return const CircularProgressIndicator();
                    if (snapshot.hasError)
                      return SelectableText(snapshot.error.toString());
                    final bytes = snapshot.requireData;
                    final header = ByteData.sublistView(bytes);
                    final aspect = header.getUint32(16) / header.getUint32(20);
                    return InteractiveViewer(
                        key: ObjectKey(image),
                        maxScale: 8,
                        child: Center(
                            child: AspectRatio(
                                aspectRatio: aspect,
                                child: CustomPaint(
                                    foregroundPainter: _MillimeterScale(width,
                                        Theme.of(context).colorScheme.primary),
                                    child: Image.memory(bytes,
                                        fit: BoxFit.contain)))));
                  }))),
      const SizedBox(height: 8),
      const Text('上沿刻度每格 5 mm · 滚轮缩放，拖动查看细节'),
      const Text('图件 PNG / SVG / PDF · 数据 XLSX / CSV / LaTeX · 图注、参数及校验清单'),
      if (error != null)
        SelectableText(error!,
            style: TextStyle(color: Theme.of(context).colorScheme.error))
    ]);
    return AlertDialog(
        title: Text(templateMode ? '保存分析与图表模板' : '出版图表 · 版式预览'),
        content: SizedBox(
            width: wide ? 1240 : 740,
            height: wide ? 560 : null,
            child: wide
                ? Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    SizedBox(width: 212, child: resultList()),
                    const VerticalDivider(),
                    Expanded(child: SingleChildScrollView(child: preview)),
                    const VerticalDivider(),
                    SizedBox(
                        width: 286,
                        child: SingleChildScrollView(child: controls))
                  ])
                : SingleChildScrollView(
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                        if (selectable)
                          ExpansionTile(title: const Text('切换结果'), children: [
                            SizedBox(height: 168, child: resultList())
                          ]),
                        controls,
                        preview
                      ]))),
        actions: [
          TextButton(
              onPressed: busy ? null : () => Navigator.pop(context),
              child: const Text('取消')),
          if (templateMode)
            FilledButton.icon(
                onPressed: confirmTemplate,
                icon: const Icon(Icons.bookmark_add_outlined),
                label: const Text('保存模板'))
          else
            FilledButton.icon(
                onPressed: busy || switching ? null : save,
                icon: const Icon(Icons.archive_outlined),
                label: Text(busy ? '正在生成…' : '导出图表包')),
        ]);
  }
}

class _MillimeterScale extends CustomPainter {
  const _MillimeterScale(this.width, this.color);
  final int width;
  final Color color;
  @override
  void paint(Canvas canvas, Size size) {
    final pen = Paint()
      ..color = color
      ..strokeWidth = 1;
    for (int mm = 0; mm <= width; mm += 5) {
      final x = size.width * mm / width;
      canvas.drawLine(Offset(x, 0), Offset(x, mm % 10 == 0 ? 6 : 3), pen);
    }
  }

  @override
  bool shouldRepaint(_MillimeterScale old) =>
      old.width != width || old.color != color;
}
