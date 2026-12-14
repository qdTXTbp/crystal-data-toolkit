import 'dart:convert';
import 'package:flutter/material.dart';
import '../api.dart';
import 'curve_import.dart';
import 'peak_review.dart';
import 'publication.dart';
import 'gem_dialog.dart';

const _kinds = {
  'uvvis':'UV–Vis–NIR · nm',
  'raman': '拉曼 · cm⁻¹', 'ir': '红外 · cm⁻¹', 'xrd': '粉末 XRD · 2θ (°)',
  'structure': '晶体结构 · CIF', 'table': '普通表格',
};
const _methods = {
  'gem':'宝石观察记录','absorption':'吸光度换算',
  'cell':'晶胞参数表', 'sites':'分数坐标及占位表',
  'peaks': '找峰', 'fit': '分峰拟合', 'simulate': 'XRD 模拟', 'compare': 'XRD 比对',
};

class ProjectsDialog extends StatefulWidget {
  const ProjectsDialog({super.key, required this.api});
  final Api api;
  @override
  State<ProjectsDialog> createState() => _ProjectsDialogState();
}

class _ProjectsDialogState extends State<ProjectsDialog> {
  static const base = '/api/desktop';
  final _name = TextEditingController();
  List<dynamic> _projects = [];
  Map<String, dynamic>? _project;
  Map<String, dynamic>? _result;
  String _kind = 'raman';
  String _notice = '';
  bool _busy = false;
  Api get api => widget.api;
  String? get id => _project?['id'] as String?;

  @override
  void initState() {
    super.initState();
    _work(_refresh);
  }

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  Future<void> _work(Future<void> Function() action) async {
    if (_busy) return;
    setState(() { _busy = true; _notice = ''; });
    try {
      await action();
    } catch (e) {
      if (mounted) setState(() => _notice = e.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _refresh([String? select]) async {
    final payload = await api.getJson('$base/projects') as Map<String, dynamic>;
    final values = payload['projects'] as List<dynamic>;
    if (!mounted) return;
    setState(() => _projects = values);
    final target = select ?? id ?? (values.isEmpty ? null : values.first['id'] as String);
    if (target != null) await _pick(target);
  }

  Future<void> _pick(String projectId) async {
    final data = await api.getJson('$base/project?id=$projectId') as Map<String, dynamic>;
    if (mounted) setState(() { _project = data; _result = null; });
  }

  Future<void> _create() async {
    if (_name.text.trim().isEmpty) throw const FormatException('请输入样品名称。');
    final newProject = await api.postJson('$base/project/create', {'name': _name.text}) as Map<String, dynamic>;
    if (!mounted) return;
    _name.clear();
    await _refresh(newProject['id'] as String);
  }

  Future<void> _observe() async {
    final project=id!;
    final result=await showDialog<Map<String,dynamic>>(context:context,barrierDismissible:false,
      builder:(_)=>GemDialog(api:api,project:project,name:_project!['name'].toString()));
    if(result==null || !mounted)return;
    await _pick(project);
    if(mounted)setState(()=>_result=result);
  }

  Future<void> _import() async {
    final projectId = id;
    if (projectId == null) return;
    final picker = await api.getJson(_kind == 'structure' ? '/api/pick?kind=cif' : '/api/pick') as Map<String, dynamic>;
    final paths = picker['paths'] as List<dynamic>? ?? [];
    if (paths.isEmpty || !mounted) return;
    Map<String, dynamic>? checked;
    if (const {'raman', 'ir', 'xrd','uvvis'}.contains(_kind)) {
      final textPaths = paths.whereType<String>().where((p) =>
          const ['.csv', '.tsv', '.txt', '.dat', '.asc', '.xy'].any(p.toLowerCase().endsWith));
      if (textPaths.isNotEmpty) {
        checked = await showDialog<Map<String, dynamic>>(context: context,
          builder: (_) => CurveImportDialog(api: api, path: textPaths.first,
            kind: _kind, count: paths.length, projectName: _project!['name'].toString()));
        if (!mounted || checked == null) return;
      }
    }
    final reply = await api.postJson('$base/project/import',
        {'project': projectId, 'kind': _kind, 'paths': paths, ...?checked}) as Map<String, dynamic>;
    if (!mounted) return;
    await _pick(projectId);
    if (mounted) setState(() => _notice = [
      '已接收 ' + (reply['added'] as List).length.toString() + ' 个文件。',
      ...(reply['errors'] as List).map((e) => e.toString()),
    ].join('\n'));
  }

  Future<void> _open([String? asset]) async {
    final reply = await api.postJson('$base/project/open',
        {'project': id, if (asset != null) 'asset': asset}) as Map<String, dynamic>;
    if (mounted) Navigator.pop(context, reply);
  }

  Future<void> _readResult(String resultId) async {
    final reply = await api.getJson('$base/project/result?id=$id&result=$resultId') as Map<String, dynamic>;
    if (mounted) setState(() => _result = reply);
  }

  Future<void> _analyze(Map<String, dynamic> asset, String method) async {
    final projectId = id!;
    final options = const {'cell','sites'}.contains(method) ? <String,dynamic>{} : await showDialog<Map<String, dynamic>>(
      context: context, builder: (_) => _OptionsDialog(asset: asset, method: method,
        measured: (_project!['assets'] as List).where((e) => e['kind'] == 'xrd').toList()),
    );
    if (!mounted || options == null) return;
    final reply = await api.postJson('$base/project/analyze', {
      'project': projectId, 'asset': asset['id'], 'operation': method, 'options': options,
    }) as Map<String, dynamic>;
    if (!mounted) return;
    await _pick(projectId);
    if (mounted) setState(() => _result = reply);
  }

  Future<void> _export(String kind) async {
    final suffix = kind == 'report' ? '' : '&result=' + (_result!['id'] as String);
    final saved = await api.getJson('$base/project/$kind?id=$id$suffix') as Map<String, dynamic>;
    if (mounted) setState(() => _notice = '已导出 ' + saved['path'].toString());
  }

  Future<void> _repeat(Map<String,dynamic> record) async {
    final current = id!;
    final next = await api.postJson('$base/project/analyze', {
      'project': current, 'asset': record['asset'], 'operation': record['operation'],
      'parent': record['id'],
    }) as Map<String,dynamic>;
    if (!mounted) return;
    await _pick(current);
    if (mounted) setState(() {
      _result = next;
      final previous = record['params']?['provenance']?['output_sha256'];
      final matches = previous == next['params']['provenance']['output_sha256'];
      _notice = previous == null ? '已从旧记录复算，旧版无校验值。'
          : matches ? '复算完成，输出校验一致。' : '复算结果有差异，请核对引擎版本与参数。';
    });
  }

  Future<void> _publish(Map<String,dynamic> record) async {
    final file = await showDialog<String>(context:context, builder:(_) =>
      PublicationDialog(api:api, project:id!, record:record));
    if(mounted && file!=null) setState(()=>_notice='图表包已保存到 $file');
  }

  Widget _resultView(Map<String, dynamic> record) {
    final data = record['data'] as Map<String, dynamic>;
    final trace = record['params']?['provenance'];
    final rows = (data['rows'] as List? ?? []).take(30).whereType<Map>().toList();
    final headers = rows.expand((row) => row.keys).toSet().toList();
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(data['summary'].toString(), style: Theme.of(context).textTheme.titleSmall),
      if (trace != null)
        ExpansionTile(
          title: Text('结果 v${trace['version']} · ${trace['inputs'][0]['name']}'),
          subtitle: const Text('输入文件、测量条件与计算参数'),
          children: [SelectableText(const JsonEncoder.withIndent('  ').convert(record['params']))],
        ),
      if (data['series'] == null)
        for (final warning in data['warnings'] as List? ?? [])
          Text('需复核 · $warning', style: TextStyle(color: Theme.of(context).colorScheme.error)),
      if(data['photo_preview']!=null)
        Image.memory(base64Decode(data['photo_preview'] as String),height:240,fit:BoxFit.contain),
      if (data['metrics'] is Map)
        SelectableText((data['metrics'] as Map).entries.map((e) => '${e.key}: ${e.value}').join(' · ')),
      if (record['operation']!='absorption' && data['series'] is List && (data['series'] as List).isNotEmpty)
        PeakReview(key: ValueKey(record['id']), data: data)
      else if(record['operation']=='absorption')
        PeakReview(key:ValueKey(record['id']), data:{...data,'rows':[]})
      else if (rows.isNotEmpty)
        SingleChildScrollView(scrollDirection: Axis.horizontal, child: DataTable(
          columns: [for (final key in headers) DataColumn(label: Text(key.toString()))],
          rows: [for (final row in rows) DataRow(cells: [
            for (final key in headers) DataCell(SelectableText(row[key]?.toString() ?? '')),
          ])],
        )),
      Wrap(spacing: 8, children: [
        FilledButton.tonalIcon(onPressed:_busy ? null : ()=>_work(()=>_publish(record)),
          icon:const Icon(Icons.print_outlined), label:const Text('出版图表')),
        TextButton.icon(onPressed: _busy ? null : () => _work(() => _repeat(record)),
          icon: const Icon(Icons.replay), label: const Text('按原参数复算')),
        for (final kind in ['csv', 'json'])
          TextButton.icon(onPressed: _busy ? null : () => _work(() => _export(kind)),
            icon: const Icon(Icons.download_outlined), label: Text('导出结果 ' + kind.toUpperCase())),
      ]),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final assets = (_project?['assets'] as List? ?? []).cast<Map<String, dynamic>>();
    final records = _project?['results'] as List? ?? [];
    return AlertDialog(
      insetPadding: const EdgeInsets.all(12),
      title: const Text('样品与分析记录'),
      content: SizedBox(width: 720, child: ListView(shrinkWrap: true, children: [
        if (_busy) const LinearProgressIndicator(),
        Wrap(spacing: 8, runSpacing: 6, crossAxisAlignment: WrapCrossAlignment.center, children: [
          SizedBox(width: 205, child: TextField(controller: _name, maxLength: 100,
            decoration: const InputDecoration(labelText: '新样品名称', counterText: ''),
            onSubmitted: (_) => _work(_create))),
          FilledButton(onPressed: _busy ? null : () => _work(_create), child: const Text('新建样品')),
          if (_projects.isNotEmpty)
            DropdownButton<String>(value: id, hint: const Text('选择样品'),
              items: [for (final p in _projects) DropdownMenuItem(
                value: p['id'] as String,
                child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 180),
                  child: Text(p['name'].toString(), overflow: TextOverflow.ellipsis)))],
              onChanged: _busy ? null : (value) { if (value != null) _work(() => _pick(value)); }),
        ]),
        if (id != null) ...[
          const Divider(),
          Wrap(spacing: 8, crossAxisAlignment: WrapCrossAlignment.center, children: [
            DropdownButton<String>(value: _kind,
              items: [for (final e in _kinds.entries) DropdownMenuItem(value: e.key, child: Text(e.value))],
              onChanged: _busy ? null : (value) { if (value != null) setState(() => _kind = value); }),
            OutlinedButton.icon(onPressed:_busy?null:()=>_work(_observe),
              icon:const Icon(Icons.diamond_outlined),label:const Text('宝石观察')),
            OutlinedButton.icon(onPressed: _busy ? null : () => _work(_import),
              icon: const Icon(Icons.note_add_outlined), label: const Text('导入到样品')),
            OutlinedButton(onPressed: _busy || assets.isEmpty ? null : () => _work(_open),
              child: const Text('在工作区打开')),
          ]),
          for (final asset in assets) if(asset['kind']!='gem')
            ListTile(
              dense: true, contentPadding: EdgeInsets.zero,
              title: Text(asset['name'].toString()),
              subtitle: Text(_kinds[asset['kind']] ?? asset['kind'].toString()),
              onTap: _busy ? null : () => _work(() => _open(asset['id'] as String)),
              trailing: asset['kind'] == 'table' ? null : PopupMenuButton<String>(
                enabled: !_busy, tooltip: '分析并记录',
                onSelected: (method) => _work(() => _analyze(asset, method)),
                itemBuilder: (_) => [
                  for (final method in asset['kind'] == 'structure' ? ['cell', 'sites', 'simulate', 'compare'] : [
                    if (const {'ir','uvvis'}.contains(asset['kind'])) 'absorption',
                    'peaks','fit'])
                    PopupMenuItem(value: method, child: Text(_methods[method]!)),
                ],
              ),
            ),
          if (records.isNotEmpty) ...[
            const Divider(),
            Text('分析记录', style: Theme.of(context).textTheme.titleSmall),
            for (final record in records.take(30))
              ListTile(dense: true, contentPadding: EdgeInsets.zero,
                title: Text(_methods[record['operation']] ?? record['operation'].toString()),
                subtitle: Text([
                  if (record['params']?['provenance'] != null)
                    "v${record['params']['provenance']['version']} · ${record['params']['provenance']['inputs'][0]['name']}",
                  record['created'].toString(),
                ].join(' · ')),
                onTap: _busy ? null : () => _work(() => _readResult(record['id'] as String))),
          ],
          if (_result != null) _resultView(_result!),
        ],
        if (_notice.isNotEmpty) Padding(padding: const EdgeInsets.only(top: 10), child: SelectableText(_notice)),
      ])),
      actions: [
        if (id != null) TextButton(onPressed: _busy ? null : () => _work(() => _export('report')),
          child: const Text('导出样品报告')),
        TextButton(onPressed: () => Navigator.pop(context), child: const Text('关闭')),
      ],
    );
  }
}

class _OptionsDialog extends StatefulWidget {
  const _OptionsDialog({required this.asset, required this.method, required this.measured});
  final Map<String, dynamic> asset;
  final String method;
  final List<dynamic> measured;
  @override
  State<_OptionsDialog> createState() => _OptionsDialogState();
}

class _OptionsDialogState extends State<_OptionsDialog> {
  final _form = GlobalKey<FormState>();
  final Map<String, TextEditingController> fields = {};
  String? reference, unit;
  String baseline = 'none', shape = 'pseudo_voigt', background = 'const';
  int channel = 0;

  @override
  void initState() {
    super.initState();
    final meta = widget.asset['metadata'] as Map;
    final range = meta['range'] as List?;
    final limits = switch (widget.method) {
      'absorption' => <String,num>{},
      'fit' => {'lo': range![0], 'hi': range[1], 'max_peaks': 4, 'threshold': 7},
      'simulate' => {'lo': 5, 'hi': 90, 'wavelength': 1.5406, 'fwhm': .12},
      'compare' => {'wavelength': 1.5406, 'fwhm': .12, 'tolerance': .3},
      _ => {'threshold': 7},
    };
    for (final e in limits.entries) fields[e.key] = TextEditingController(text: e.value.toString());
    if (widget.measured.isNotEmpty) reference = widget.measured.first['id'] as String;
  }

  @override
  void dispose() {
    for (final field in fields.values) field.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    const labels = {'lo': '起点', 'hi': '终点', 'max_peaks': '最大峰数', 'threshold': '峰高阈值 (%)',
      'wavelength': '波长 (Å)', 'fwhm': '半高宽 (°)', 'tolerance': '峰位容差 (°)'};
    final compare = widget.method == 'compare';
    final source = compare ? widget.measured.where((e) => e['id'] == reference).firstOrNull : widget.asset;
    final names = (source?['metadata']?['channels'] as List? ?? []);
    return AlertDialog(
      title: Text(_methods[widget.method]!),
      content: Form(key: _form, child: SingleChildScrollView(child: Column(mainAxisSize: MainAxisSize.min, children: [
        if (compare && widget.measured.isEmpty) const Text('请先为这个样品导入实测 XRD。'),
        if (compare && widget.measured.isNotEmpty)
          DropdownButton<String>(value: reference,
            items: [for (final item in widget.measured)
              DropdownMenuItem(value: item['id'] as String, child: Text(item['name'].toString()))],
            onChanged: (value) => setState(() { reference = value; channel = 0; })),
        if (names.length > 1)
          DropdownButton<int>(value: channel,
            items: [for (var i = 0; i < names.length; i++) DropdownMenuItem(value: i, child: Text(names[i].toString()))],
            onChanged: (value) { if (value != null) setState(() => channel = value); }),
        if (widget.method == 'absorption')
          DropdownButtonFormField<String>(
            decoration: const InputDecoration(labelText:'原始纵轴单位'),
            items:const [
              DropdownMenuItem(value:'absorbance',child:Text('吸光度 A')),
              DropdownMenuItem(value:'fraction',child:Text('透过率 T（0–1）')),
              DropdownMenuItem(value:'percent',child:Text('透过率 %T（0–100）')),
            ],onChanged:(v)=>unit=v,validator:(v)=>v==null?'请选择原始单位':null),
        if (widget.method == 'fit') ...[
          DropdownButton<String>(value: shape, isExpanded: true,
            items: const [
              DropdownMenuItem(value: 'pseudo_voigt', child: Text('伪 Voigt · 自由混合')),
              DropdownMenuItem(value: 'gaussian', child: Text('高斯峰')),
              DropdownMenuItem(value: 'lorentzian', child: Text('洛伦兹峰')),
            ], onChanged: (v) { if (v != null) setState(() => shape = v); }),
          DropdownButton<String>(value: background, isExpanded: true,
            items: const [
              DropdownMenuItem(value: 'const', child: Text('常数背景')),
              DropdownMenuItem(value: 'linear', child: Text('线性背景')),
              DropdownMenuItem(value: 'none', child: Text('无背景项')),
            ], onChanged: (v) { if (v != null) setState(() => background = v); }),
        ],
        if (widget.method == 'peaks')
          DropdownButton<String>(value: baseline,
            items: const [
              DropdownMenuItem(value: 'none', child: Text('不扣基线')),
              DropdownMenuItem(value: 'linear', child: Text('线性基线')),
              DropdownMenuItem(value: 'asls', child: Text('AsLS 基线')),
              DropdownMenuItem(value: 'snip', child: Text('SNIP 基线')),
            ],
            onChanged: (value) { if (value != null) setState(() => baseline = value); }),
        for (final field in fields.entries)
          TextFormField(controller: field.value, decoration: InputDecoration(labelText: labels[field.key]),
            validator: (value) => double.tryParse(value ?? '')?.isFinite == true ? null : '请输入有效数字'),
      ]))),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context), child: const Text('取消')),
        FilledButton(onPressed: compare && reference == null ? null : () {
          if (!_form.currentState!.validate()) return;
          Navigator.pop(context, <String, dynamic>{
            'channel': channel, if(unit!=null)'unit':unit, if (compare) 'measured': reference,
            if (widget.method == 'peaks') 'baseline': baseline,
            if (widget.method == 'fit') ...{'shape':shape, 'background':background},
            for (final field in fields.entries) field.key: double.parse(field.value.text),
          });
        }, child: const Text('分析并保存')),
      ],
    );
  }
}
