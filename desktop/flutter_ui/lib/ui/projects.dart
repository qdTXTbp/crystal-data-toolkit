import 'dart:convert';
import 'package:flutter/material.dart';
import '../api.dart';
import 'curve_import.dart';
import 'peak_review.dart';
import 'fit_dialog.dart';
import 'publication.dart';
import 'output_history.dart';
import 'sample_browser.dart';
import 'gem_dialog.dart';
import 'comparison.dart';
import 'batch_dialog.dart';
import 'reference_dialog.dart';
import 'xrd_difference_dialog.dart';

const _kinds = {
  'uvvis': 'UV–Vis–NIR · nm',
  'raman': '拉曼 · cm⁻¹',
  'ir': '红外 · cm⁻¹',
  'xrd': '粉末 XRD · 2θ (°)',
  'structure': '晶体结构 · CIF',
  'table': '普通表格',
};
const _methods = {
  'contrast': '样品对照与统计',
  'gem': '宝石观察记录',
  'absorption': '吸光度换算',
  'cell': '晶胞参数表',
  'sites': '分数坐标及占位表',
  'peaks': '找峰',
  'baselines': '基线比较',
  'fit': '分峰拟合',
  'simulate': 'XRD 模拟',
  'compare': 'XRD 比对',
  'difference': 'XRD 差值图',
};

Future<void> showResearchTerms(BuildContext context) async {
  const sections = {
    '归一化 · 怎样比较谱形':
        '峰表用处理后强度除以全谱处理强度的最大绝对值。样品对照则按每条入选谱分别缩放。例如两条谱的最大强度分别为 100 和 500，归一化后都可达到 1。比较绝对强度时请回到原始列，核对单位、激光功率和积分时间。',
    '峰面积 · 为什么峰高相同，面积不同':
        '分峰表的面积来自拟合峰型的积分，取决于峰高、半高宽和峰型。拉曼横轴用 cm⁻¹ 时，面积单位为强度单位乘以 cm⁻¹。比较前请核对背景模型和拟合区间。定量还需要适用的标定关系。',
    '拟合误差 · 怎样读 σ 和残差':
        '残差为实测值减拟合值。连续同向的偏差可能提示背景或峰型不合适。参数旁的 σ 为局部线性近似下的标准误差。空值表示缺少可靠估计，不能按零处理。请同时检查收敛状态和重叠峰。',
    '匹配分数 · 怎样复核候选':
        '匹配分数用于排列候选，不能解读为鉴定、产地或处理概率。RRUFF 峰位证据按命中峰数优先、总绝对偏差其次排序。复核激光波长、容差、谱段及未解释峰，避免只依据首条结果判断。',
    '离线使用 · 缺少参考库时':
        '本地 CSV 的找峰、拟合和出版导出可独立使用。RRUFF 检索需要本地数据包，请在环境自检中核对库和数据目录。在线检索需要网络。缺库或断网时不能据此排除矿物候选。',
  };
  await showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
              title: const Text('科研术语卡'),
              content: SizedBox(
                  width: 620,
                  child: SingleChildScrollView(
                      child: SelectionArea(
                          child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                        for (final item in sections.entries) ...[
                          Text(item.key,
                              style: Theme.of(ctx).textTheme.titleSmall),
                          const SizedBox(height: 4),
                          Text(item.value),
                          const SizedBox(height: 16),
                        ]
                      ])))),
              actions: [
                TextButton(
                    onPressed: () => Navigator.pop(ctx),
                    child: const Text('返回'))
              ]));
}

const tutorialTitles = {
  'raman': '拉曼出峰表',
  'xrd': 'CIF 与实测 XRD 比对',
  'gem': '宝石观察记录',
};

const _guideNotes = {
  'raman': [
    '合成拉曼谱 · 激光 532 nm。核对原件、测点和位移单位。',
    '线性扣底后，点选峰表或谱线核对 464 和 608 cm⁻¹ 附近的双峰。'
  ],
  'xrd': [
    '教学用 CIF 与合成偏移谱。此处用模拟谱代替实测 XRD，横轴人为增加 0.08°。',
    '查看匹配反射和 2θ 偏差。区分原始偏移与校正后的残差。'
  ],
  'gem': [
    '查看同一测点的三次模拟观察记录。相对密度为 2.65、2.64、2.66。',
    '核对有效读数 3、均值 2.65 和样本标准差 0.01。教学数据不用于鉴定。'
  ],
};

class ProjectsDialog extends StatefulWidget {
  const ProjectsDialog(
      {super.key, required this.api, this.workspace, this.tutorialKind});
  final String? tutorialKind;
  final Map<String, dynamic>? workspace;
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
  String? _assetId;
  String _tab = '原始数据';
  bool _guiding = false;

  void _showResult(Map<String, dynamic> record) {
    if (record['project'] != id ||
        !(_project!['assets'] as List).any((a) => a['id'] == record['asset'])) {
      throw const FormatException('结果与当前样品不一致，请重新选择。');
    }
    _result = record;
    _assetId = record['asset'];
    _tab = '图与分析';
  }

  void _selectSource(String asset) {
    _assetId = asset;
    _result = null;
    _tab = '原始数据';
    _notice = '';
  }

  bool _busy = false;
  Api get api => widget.api;
  String? get id => _project?['id'] as String?;

  @override
  void initState() {
    super.initState();
    if (widget.workspace?['structure'] == true) _kind = 'structure';
    _work(() async {
      if (widget.tutorialKind != null) {
        await _tutorial(widget.tutorialKind!);
        return;
      }
      final links = widget.workspace?['links'] as List? ?? [];
      final origin = links
              .where((v) => v['id'] == widget.workspace?['origin'])
              .firstOrNull ??
          (links.length == 1 ? links.first : null);
      if (origin != null) _kind = origin['kind'];
      await _refresh(origin?['project']);
      if (mounted && origin != null && id == origin['project']) {
        setState(() => _selectSource(origin['id']));
      }
    });
  }

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  Future<void> _work(Future<void> Function() action) async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _notice = '';
    });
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
    final target =
        select ?? id ?? (values.isEmpty ? null : values.first['id'] as String);
    if (target != null) await _pick(target);
  }

  Future<void> _pick(String projectId) async {
    final data = await api.getJson('$base/project?id=$projectId')
        as Map<String, dynamic>;
    if (mounted)
      setState(() {
        final files = data['assets'] as List;
        if (id != projectId || !files.any((a) => a['id'] == _assetId)) {
          _assetId = files.firstOrNull?['id'];
        }
        _guiding = false;
        _project = data;
        _result = null;
        _tab = '原始数据';
      });
  }

  Future<void> _create() async {
    if (_name.text.trim().isEmpty) throw const FormatException('请输入样品名称。');
    final newProject =
        await api.postJson('$base/project/create', {'name': _name.text})
            as Map<String, dynamic>;
    if (!mounted) return;
    _name.clear();
    await _refresh(newProject['id'] as String);
  }

  Future<void> _archive(String action) async {
    String? path;
    if (action == 'restore') {
      final files = await api.getJson('/api/pick?kind=backup');
      if ((files['paths'] as List).isEmpty || !mounted) return;
      path = files['paths'].first;
    }
    final reply = await api
        .postJson('$base/project/archive', {'action': action, 'path': path});
    if (!mounted) return;
    await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
                title: Text(action == 'restore'
                    ? '已恢复至独立数据目录'
                    : action == 'backup'
                        ? '样品库备份完成'
                        : '脱敏诊断已导出'),
                content: SelectableText([
                  if (action == 'restore') '原库已保留。通过主菜单「数据目录」选择以下目录打开副本。',
                  if (action == 'backup')
                    '含样品、原件、观察照片、分析记录和模板。参考库、外部会话与单独导出的文件不在备份内。请妥善保存。',
                  if (action == 'diagnostics') '仅含版本、计数、数据库完整性和参考库可用状态。',
                  reply['path'].toString(),
                ].join('\n')),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(ctx),
                      child: const Text('知道了'))
                ]));
  }

  Future<void> _tutorial(String kind, {bool fresh = false}) async {
    final data = await api.postJson('$base/project/tutorial',
        {'kind': kind, 'action': fresh ? 'create' : 'start'});
    if (!mounted) return;
    await _refresh(data['project']);
    if (mounted && id == data['project']) await _guideStep();
  }

  Future<void> _guideStep([int? next]) async {
    final guide = _project!['tutorial'] as Map;
    final project = id!;
    final step = next ?? guide['step'] as int;
    final target = step == 1
        ? null
        : await api.getJson(
                '$base/project/result?id=$project&result=${guide["result"]}')
            as Map<String, dynamic>;
    if (!mounted || id != project) return;
    if (target != null &&
        (target['id'] != guide['result'] ||
            target['project'] != project ||
            target['asset'] != guide['asset'])) {
      throw const FormatException('教学结果与项目不匹配。');
    }
    final state = next == null
        ? guide
        : await api.postJson('$base/project/tutorial',
            {'action': 'step', 'project': project, 'step': step});
    if (!mounted || id != project) return;
    setState(() {
      if (target == null) {
        _selectSource(guide['asset']);
      } else {
        _showResult(target);
      }
      _project!['tutorial'] = state;
      _guiding = true;
    });
  }

  Widget _guideCard(Map guide) {
    final kind = guide['kind'] as String;
    final step = guide['step'] as int;
    final active = _guiding &&
        (step == 1
            ? _assetId == guide['asset'] && _result == null
            : _result?['id'] == guide['result']);
    final done = guide['exported'] == true;
    final label = ['核对原件', '复核结果', '出版图表'][step - 1];
    return Card(
        child: Padding(
            padding: const EdgeInsets.all(12),
            child:
                Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(
                  '${tutorialTitles[kind]} · $step/3 $label${done ? " · 已有导出记录" : ""}',
                  style: Theme.of(context).textTheme.titleSmall),
              if (active)
                Text(step == 3
                    ? '检查版宽、单位与脚注，确认后导出图表包。取消预览可稍后继续。'
                    : _guideNotes[kind]![step - 1]),
              Wrap(spacing: 6, children: [
                if (!active)
                  TextButton(
                      onPressed: _busy ? null : () => _work(() => _guideStep()),
                      child: const Text('继续引导'))
                else ...[
                  if (step > 1)
                    TextButton(
                        onPressed: _busy
                            ? null
                            : () => _work(() => _guideStep(step - 1)),
                        child: const Text('上一步')),
                  if (step < 3)
                    FilledButton.tonal(
                        onPressed: _busy
                            ? null
                            : () => _work(() => _guideStep(step + 1)),
                        child: Text(step == 1 ? '下一步 · 复核结果' : '下一步 · 出版图表'))
                  else
                    FilledButton.tonal(
                        onPressed: _busy
                            ? null
                            : () =>
                                _work(() => _publish(_result!, guided: true)),
                        child: const Text('预览教学图表包')),
                  TextButton(
                      onPressed:
                          _busy ? null : () => setState(() => _guiding = false),
                      child: const Text('退出引导')),
                ],
                TextButton(
                    onPressed: _busy
                        ? null
                        : () => _work(() => _tutorial(kind, fresh: true)),
                    child: const Text('新建同类示例'))
              ])
            ])));
  }

  Future<void> _saveTemplate(Map<String, dynamic> record) async {
    final chosen = await showDialog<Map<String, dynamic>>(
        context: context,
        builder: (_) => PublicationDialog(
            api: api,
            project: id!,
            record: record,
            templateTitle: _methods[record['operation']] ?? '分析模板'));
    if (chosen == null || !mounted) return;
    final t = await api.postJson(batchPath,
        {'action': 'save', 'project': id, ...chosen, 'result': record['id']});
    if (mounted) setState(() => _notice = '已保存 ${t["title"]} v${t["version"]}');
  }

  Future<void> _batch() async {
    final project = id!;
    final result = await showDialog<String>(
        context: context,
        barrierDismissible: false,
        builder: (_) => BatchDialog(api: api, project: project));
    if (!mounted) return;
    await _pick(project);
    if (mounted && result != null) await _readResult(result);
  }

  Future<void> _contrast() async {
    final project = id!;
    final catalog = await api.getJson('$base/project/catalog');
    final items = (catalog['items'] as List).cast<Map<String, dynamic>>();
    if (!items.any((v) => v['project'] == project))
      throw const FormatException('请先导入曲线、CIF 或添加宝石观察。');
    if (!mounted) return;
    final result = await showDialog<Map<String, dynamic>>(
        context: context,
        builder: (_) =>
            ComparisonDialog(api: api, project: project, items: items));
    if (!mounted || result == null) return;
    await _pick(project);
    if (mounted) setState(() => _showResult(result));
  }

  Future<void> _observe() async {
    final project = id!;
    final result = await showDialog<Map<String, dynamic>>(
        context: context,
        barrierDismissible: false,
        builder: (_) => GemDialog(
            api: api, project: project, name: _project!['name'].toString()));
    if (result == null || !mounted) return;
    await _pick(project);
    if (mounted) setState(() => _showResult(result));
  }

  Future<void> _import({bool workspace = false}) async {
    final projectId = id;
    if (projectId == null) return;
    final source = workspace ? widget.workspace : null;
    final List<dynamic> paths;
    if (source != null) {
      paths = [source['path']];
    } else {
      final picker = await api.getJson(
              _kind == 'structure' ? '/api/pick?kind=cif' : '/api/pick')
          as Map<String, dynamic>;
      paths = picker['paths'] as List<dynamic>? ?? [];
    }
    if (paths.isEmpty || !mounted) return;
    Map<String, dynamic>? checked;
    if (const {'raman', 'ir', 'xrd', 'uvvis'}.contains(_kind)) {
      final textPaths = paths.whereType<String>().where((p) => const [
            '.csv',
            '.tsv',
            '.txt',
            '.dat',
            '.asc',
            '.xy'
          ].any(p.toLowerCase().endsWith));
      if (textPaths.isNotEmpty) {
        checked = await showDialog<Map<String, dynamic>>(
            context: context,
            builder: (_) => CurveImportDialog(
                api: api,
                path: textPaths.first,
                kind: _kind,
                count: paths.length,
                projectName: _project!['name'].toString()));
        if (!mounted || checked == null) return;
      }
    }
    final reply = await api.postJson('$base/project/import', {
      'project': projectId,
      'kind': _kind,
      'paths': paths,
      if (source != null) 'workspace_sha256': source['sha256'],
      ...?checked
    }) as Map<String, dynamic>;
    if (!mounted) return;
    await _pick(projectId);
    if (mounted && (reply['added'] as List).isNotEmpty) {
      setState(() => _selectSource(reply['added'].first['id']));
    }
    if (mounted)
      setState(() => _notice = [
            '已接收 ' + (reply['added'] as List).length.toString() + ' 个文件。',
            if (reply['issues'] != null) '问题清单 · ${reply['issues']}',
            ...(reply['errors'] as List).map((e) => e.toString()),
          ].join('\n'));
  }

  Widget _workspaceCard(Map source, List<Map<String, dynamic>> assets) {
    final matches = assets
        .where((a) =>
            a['sha256'] == source['sha256'] &&
            a['kind'] == _kind &&
            a['name'] == source['name'])
        .toList();
    final links = source['links'] as List;
    final compatible = source['structure'] == true
        ? _kind == 'structure'
        : _kind != 'structure' && (_kind != 'table' || source['text'] == true);
    return Card(
        child: Padding(
            padding: const EdgeInsets.all(12),
            child:
                Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text('工作区原件 · ${source["name"]}',
                  style: Theme.of(context).textTheme.titleSmall),
              SelectableText(source['path']),
              if (links.isNotEmpty)
                Wrap(spacing: 6, children: [
                  for (final item in links)
                    ActionChip(
                        label: Text(
                            '${item["sample"]} · ${item["name"]} · ${_kinds[item["kind"]] ?? item["kind"]}'),
                        onPressed: _busy
                            ? null
                            : () => _work(() async {
                                  await _pick(item['project']);
                                  if (mounted)
                                    setState(() {
                                      _kind = item['kind'];
                                      _selectSource(item['id']);
                                    });
                                }))
                ]),
              if (id == null)
                const Text('新建或选择样品后即可归档。')
              else if (!compatible)
                const Text('请在下方选择与文件格式相符的数据类型。')
              else if (matches.isNotEmpty)
                TextButton(
                    onPressed: _busy
                        ? null
                        : () =>
                            setState(() => _selectSource(matches.first['id'])),
                    child: const Text('当前样品已有相同内容 · 查看原件'))
              else
                FilledButton.icon(
                    icon: const Icon(Icons.inventory_2_outlined),
                    onPressed: _busy
                        ? null
                        : () => _work(() => _import(workspace: true)),
                    label: Text('按${_kinds[_kind]}归档到「${_project!["name"]}」'))
            ])));
  }

  Future<void> _open([String? asset]) async {
    final reply = await api.postJson('$base/project/open', {
      'project': id,
      if (asset != null) 'asset': asset
    }) as Map<String, dynamic>;
    if (mounted) Navigator.pop(context, reply);
  }

  Future<void> _readResult(String resultId) async {
    final project = id;
    final reply =
        await api.getJson('$base/project/result?id=$project&result=$resultId')
            as Map<String, dynamic>;
    if (mounted && project == id && reply['id'] == resultId)
      setState(() => _showResult(reply));
  }

  Future<void> _analyze(Map<String, dynamic> asset, String method,
      {Map<String, dynamic>? parent}) async {
    final projectId = id!;
    if (method == 'fit') {
      final result = await showDialog<Map<String, dynamic>>(
          context: context,
          barrierDismissible: false,
          builder: (_) => FitDialog(
              api: api, project: projectId, asset: asset, parent: parent));
      if (!mounted || result == null) return;
      await _pick(projectId);
      if (mounted) setState(() => _showResult(result));
      return;
    }
    final options = const {'cell', 'sites'}.contains(method)
        ? <String, dynamic>{}
        : await showDialog<Map<String, dynamic>>(
            context: context,
            builder: (_) => _OptionsDialog(
                asset: asset,
                method: method,
                previous: parent?['params'],
                measured: (_project!['assets'] as List)
                    .where((e) => e['kind'] == 'xrd')
                    .toList()),
          );
    if (!mounted || options == null) return;
    final reply = await api.postJson('$base/project/analyze', {
      'project': projectId,
      'asset': asset['id'],
      'operation': method,
      if (parent != null) 'parent': parent['id'],
      'options': options,
    }) as Map<String, dynamic>;
    if (!mounted) return;
    await _pick(projectId);
    if (mounted) setState(() => _showResult(reply));
  }

  Future<void> _outputs() async {
    final project = id!;
    final data =
        await api.postJson(outputPath, {'action': 'list', 'project': project});
    if (!mounted || id != project) return;
    final result = await showDialog<String>(
        context: context,
        builder: (_) => OutputHistory(
            api: api,
            project: project,
            items: data['items'],
            methods: _methods));
    if (mounted && result != null && id == project) await _readResult(result);
  }

  Future<void> _export(String kind) async {
    final suffix =
        kind == 'report' ? '' : '&result=' + (_result!['id'] as String);
    final saved = await api.getJson('$base/project/$kind?id=$id$suffix')
        as Map<String, dynamic>;
    if (mounted) setState(() => _notice = '已导出 ' + saved['path'].toString());
  }

  Future<void> _derivePeaks(Map record, [String? baseline]) async {
    final project = id!;
    final reply = await api.postJson('$base/project/analyze', {
      'project': project,
      'asset': record['asset'],
      'parent': record['id'],
      'operation': baseline == null ? 'baselines' : 'peaks',
      'options': {if (baseline != null) 'baseline': baseline}
    }) as Map<String, dynamic>;
    if (!mounted || id != project) return;
    await _pick(project);
    if (mounted) setState(() => _showResult(reply));
  }

  Future<void> _repeat(Map<String, dynamic> record) async {
    final current = id!;
    final next = await api.postJson('$base/project/analyze', {
      'project': current,
      'asset': record['asset'],
      'operation': record['operation'],
      'parent': record['id'],
    }) as Map<String, dynamic>;
    if (!mounted) return;
    await _pick(current);
    if (mounted)
      setState(() {
        _showResult(next);
        final previous = record['params']?['provenance']?['output_sha256'];
        final matches =
            previous == next['params']['provenance']['output_sha256'];
        _notice = previous == null
            ? '已从旧记录复算，旧版无校验值。'
            : matches
                ? '复算完成，输出校验一致。'
                : '复算结果有差异，请核对引擎版本与参数。';
      });
  }

  Future<void> _publish(Map<String, dynamic> record,
      {bool guided = false}) async {
    final file = await showDialog<String>(
        context: context,
        builder: (_) => PublicationDialog(
            api: api,
            project: id!,
            record: record,
            records: guided ? const [] : _project?['results'] as List? ?? [],
            methods: _methods));
    if (!mounted || file == null) return;
    setState(() => _notice = '图表包已保存到 $file');
    if (_project?['tutorial'] != null) {
      final updated = await api.getJson('$base/project?id=$id');
      if (mounted && updated['id'] == id)
        setState(() => _project!['tutorial'] = updated['tutorial']);
    }
  }

  Future<void> _difference(Map record) async {
    final project = id!;
    final options = await showDialog<Map<String, dynamic>>(
        context: context, builder: (_) => const XrdDifferenceDialog());
    if (!mounted || options == null) return;
    final reply = await api.postJson('$base/project/analyze', {
      'project': project,
      'asset': record['asset'],
      'parent': record['id'],
      'operation': 'difference',
      'options': options,
    }) as Map<String, dynamic>;
    if (!mounted || id != project) return;
    await _pick(project);
    if (mounted) setState(() => _showResult(reply));
  }

  Widget _resultView(Map<String, dynamic> record) {
    final data = record['data'] as Map<String, dynamic>;
    final trace = record['params']?['provenance'];
    final asset = (_project?['assets'] as List? ?? [])
        .cast<Map<String, dynamic>>()
        .where((a) => a['id'] == record['asset'])
        .firstOrNull;
    final changes = trace?['changes'] as Map?;
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(data['summary'].toString(),
          style: Theme.of(context).textTheme.titleSmall),
      if (trace?['parent'] != null)
        Wrap(crossAxisAlignment: WrapCrossAlignment.center, children: [
          TextButton.icon(
              icon: const Icon(Icons.history),
              label: Text(
                  '查看父结果 ${_methods[trace["parent_method"]] ?? ""} ${trace["parent_version"] == null ? "" : "v${trace["parent_version"]}"}'),
              onPressed: _busy
                  ? null
                  : () => _work(() => _readResult(trace['parent']))),
          if (changes != null)
            Text(changes.isEmpty
                ? '参数未变'
                : changes.entries
                    .map((e) =>
                        '${parameterNames[e.key] ?? e.key} ${e.value[0]} → ${e.value[1]}')
                    .join(' · '))
        ]),
      if (trace != null)
        ExpansionTile(
          title:
              Text('结果 v${trace['version']} · ${trace['inputs'][0]['name']}'),
          subtitle: const Text('输入文件、测量条件与计算参数'),
          children: [
            SelectableText(
                const JsonEncoder.withIndent('  ').convert(record['params']))
          ],
        ),
      if (data['series'] == null || data['spectral_view'] != null)
        for (final warning in data['warnings'] as List? ?? [])
          Text('需复核 · $warning',
              style: TextStyle(color: Theme.of(context).colorScheme.error)),
      if (data['photo_preview'] != null)
        Image.memory(base64Decode(data['photo_preview'] as String),
            height: 240, fit: BoxFit.contain),
      if (data['difference'] != null)
        Padding(
            padding: const EdgeInsets.only(bottom: 6),
            child: Text('差值仅用于目视比较，不是精修、相含量或定量结果。查看方法与限制请展开结果参数。',
                key: const Key('xrd-difference-note'),
                style: TextStyle(color: Theme.of(context).colorScheme.error))),
      if (data['projection'] != null)
        ComparisonPreview(
            key: ValueKey(record['id']),
            api: api,
            project: record['project'],
            result: record['id']),
      if (data['metrics'] is Map)
        SelectableText((data['metrics'] as Map)
            .entries
            .map((e) => '${e.key}: ${e.value}')
            .join(' · ')),
      if (data['statistics'] != null) StatisticsView(rows: data['statistics']),
      if (const {'contrast', 'baselines'}.contains(record['operation']) &&
          data['series'] != null) ...[
        if (data['spectral_view'] != null)
          ComparisonPreview(
              key: ValueKey(record['id']),
              api: api,
              project: record['project'],
              result: record['id'],
              spectra: true)
        else
          PeakReview(key: ValueKey(record['id']), data: {...data, 'rows': []}),
        if (record['operation'] == 'baselines') ...[
          const Text('选择处理方式生成独立峰表，保留本次比较记录。'),
          Wrap(spacing: 8, children: [
            for (final method in const {
              'none': '不扣基线',
              'linear': '线性基线',
              'asls': 'AsLS',
              'snip': 'SNIP'
            }.entries)
              if (data['baseline_counts'][method.key] != null)
                OutlinedButton(
                    onPressed: _busy
                        ? null
                        : () => _work(() => _derivePeaks(record, method.key)),
                    child: Text(
                        '${method.value} · ${data["baseline_counts"][method.key]} 峰'))
          ]),
          ExpansionTile(
              title: const Text('各方法峰表'),
              children: [RecordTable(rows: data['rows'])])
        ] else
          ExpansionTile(
              title: const Text('原始读数与排除记录'),
              children: [StatisticsView(rows: data['rows'])]),
      ] else if (record['operation'] != 'absorption' &&
          data['series'] is List &&
          (data['series'] as List).isNotEmpty)
        PeakReview(key: ValueKey(record['id']), data: data)
      else if (record['operation'] == 'absorption')
        PeakReview(key: ValueKey(record['id']), data: {...data, 'rows': []})
      else if (data['rows'] is List)
        RecordTable(key: ValueKey(record['id']), rows: data['rows']),
      Wrap(spacing: 8, children: [
        if (record['operation'] == 'peaks')
          TextButton.icon(
              onPressed: _busy ? null : () => _work(() => _derivePeaks(record)),
              icon: const Icon(Icons.multiline_chart),
              label: const Text('比较基线')),
        if (record['operation'] == 'compare')
          TextButton.icon(
              key: const Key('xrd-difference-action'),
              onPressed: _busy ? null : () => _work(() => _difference(record)),
              icon: const Icon(Icons.show_chart),
              label: const Text('生成 XRD 差值图')),
        if (const {'peaks', 'fit'}.contains(record['operation']) &&
            (_project?['assets'] as List? ?? [])
                .any((a) => a['id'] == record['asset'] && a['kind'] == 'raman'))
          TextButton.icon(
              onPressed: _busy
                  ? null
                  : () => showDialog<void>(
                      context: context,
                      builder: (_) => ReferenceDialog(
                          api: api, project: id!, result: record['id'])),
              icon: const Icon(Icons.manage_search),
              label: const Text('RRUFF 峰位证据')),
        if (const {'peaks', 'fit', 'absorption', 'simulate', 'cell', 'sites'}
            .contains(record['operation']))
          TextButton.icon(
              onPressed:
                  _busy ? null : () => _work(() => _saveTemplate(record)),
              icon: const Icon(Icons.bookmark_add_outlined),
              label: const Text('保存模板')),
        FilledButton.tonalIcon(
            onPressed: _busy ? null : () => _work(() => _publish(record)),
            icon: const Icon(Icons.print_outlined),
            label: const Text('出版图表')),
        if (asset != null &&
            const {'peaks', 'fit', 'simulate', 'baselines'}
                .contains(record['operation']))
          TextButton.icon(
              onPressed: _busy
                  ? null
                  : () => _work(() =>
                      _analyze(asset, record['operation'], parent: record)),
              icon: const Icon(Icons.tune),
              label: const Text('调整参数生成新版本')),
        TextButton.icon(
            onPressed: _busy ? null : () => _work(() => _repeat(record)),
            icon: const Icon(Icons.replay),
            label: const Text('按原参数复算')),
        for (final kind in ['csv', 'json'])
          TextButton.icon(
              onPressed: _busy ? null : () => _work(() => _export(kind)),
              icon: const Icon(Icons.download_outlined),
              label: Text('导出结果 ' + kind.toUpperCase())),
      ]),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    final assets =
        (_project?['assets'] as List? ?? []).cast<Map<String, dynamic>>();
    final records = _project?['results'] as List? ?? [];
    final active = assets.where((a) => a['id'] == _assetId).firstOrNull;
    final meta = active?['metadata'] as Map?;
    final cond = meta?['conditions'] as Map? ?? {};
    final channels = meta?['channels'] as List? ?? [];
    final params = _result?['params'] as Map? ?? {};
    final index = params['channel'] as int?;
    final trace = params['provenance'];
    final title = [
      if (id != null) _project!['name'],
      if (active != null) ...[
        '测点 ${pointOf(active)}',
        '测次 ${runOf(active)}',
        active['name'],
        if (index != null && index >= 0 && index < channels.length)
          '通道 ${index + 1} · ${channels[index]}',
        if (meta?['axis'] != null) meta!['axis'],
        if (cond['intensity_unit'] != null) cond['intensity_unit'],
        if (trace != null)
          '${_methods[_result!["operation"]]} v${trace["version"]}',
      ]
    ].join('  /  ');
    final tree = SampleTree(
        key: ValueKey(id),
        assets: assets,
        records: records,
        current: _assetId,
        result: _result?['id'],
        methods: _methods,
        busy: _busy,
        select: (v) => setState(() => _selectSource(v)),
        open: (v) => _work(() => _readResult(v)));
    final info =
        Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Text('测量条件', style: Theme.of(context).textTheme.titleSmall),
      for (final c in cond.entries)
        SelectableText(
            '${conditionNames[c.key] ?? c.key} · ${c.value ?? "未知"}'),
      if (cond.isEmpty) const Text('未记录'),
      if (params.isNotEmpty) ...[
        const Divider(),
        Text('处理参数', style: Theme.of(context).textTheme.titleSmall),
        for (final e in params.entries)
          if (e.key != 'provenance' && e.key != 'items')
            SelectableText('${parameterNames[e.key] ?? e.key} · ${e.value}')
      ],
      if (active != null) ...[
        const Divider(),
        SelectableText('原件 SHA-256\n${active["sha256"]}')
      ],
    ]);
    return AlertDialog(
      insetPadding: const EdgeInsets.all(12),
      title: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        const Text('样品与分析记录'),
        if (title.isNotEmpty)
          Tooltip(
              message: title,
              child: Text(title,
                  key: const Key('sample-context'),
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: Theme.of(context).textTheme.bodyMedium)),
        if (_busy) const LinearProgressIndicator()
      ]),
      content: SizedBox(
          width: 1320,
          height: 780,
          child: LayoutBuilder(builder: (context, box) {
            final wide = box.maxWidth >= 900;
            final side = box.maxWidth >= 1150 && active != null;
            final controls =
                Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              ExpansionTile(
                  title: const Text('示例与操作指南'),
                  initiallyExpanded: _projects.isEmpty && !_busy,
                  children: [
                    const Text('首次打开将创建合成教学样品，之后继续最近的同类示例。可随时退出并保留步骤。'),
                    Wrap(spacing: 8, children: [
                      for (final entry in tutorialTitles.entries)
                        OutlinedButton(
                            onPressed: _busy
                                ? null
                                : () => _work(() => _tutorial(entry.key)),
                            child: Text(entry.value))
                    ]),
                  ]),
              Wrap(
                  spacing: 8,
                  runSpacing: 6,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    SizedBox(
                        width: 205,
                        child: TextField(
                            controller: _name,
                            maxLength: 100,
                            decoration: const InputDecoration(
                                labelText: '新样品名称', counterText: ''),
                            onSubmitted: (_) => _work(_create))),
                    FilledButton(
                        onPressed: _busy ? null : () => _work(_create),
                        child: const Text('新建样品')),
                    if (_projects.isNotEmpty)
                      DropdownButton<String>(
                          value: id,
                          hint: const Text('选择样品'),
                          items: [
                            for (final p in _projects)
                              DropdownMenuItem(
                                  value: p['id'] as String,
                                  child: ConstrainedBox(
                                      constraints:
                                          const BoxConstraints(maxWidth: 180),
                                      child: Text(p['name'].toString(),
                                          overflow: TextOverflow.ellipsis)))
                          ],
                          onChanged: _busy
                              ? null
                              : (value) {
                                  if (value != null) _work(() => _pick(value));
                                }),
                  ]),
              if (assets.isNotEmpty)
                if (wide)
                  tree
                else
                  ExpansionTile(
                      title: Text('测点与测次 · ${assets.length} 个原件'),
                      children: [tree]),
            ]);
            final body = ListView(
                key: ValueKey((_assetId, _result?['id'], _tab)),
                children: [
                  if (_project?['tutorial'] case final Map guide)
                    _guideCard(guide),
                  if (!wide) controls,
                  if (widget.workspace != null)
                    _workspaceCard(widget.workspace!, assets),
                  if (id != null) ...[
                    const Divider(),
                    Wrap(
                        spacing: 8,
                        crossAxisAlignment: WrapCrossAlignment.center,
                        children: [
                          DropdownButton<String>(
                              value: _kind,
                              items: [
                                for (final e in _kinds.entries)
                                  DropdownMenuItem(
                                      value: e.key, child: Text(e.value))
                              ],
                              onChanged: _busy
                                  ? null
                                  : (value) {
                                      if (value != null)
                                        setState(() => _kind = value);
                                    }),
                          OutlinedButton.icon(
                              onPressed: _busy ? null : () => _work(_batch),
                              icon: const Icon(Icons.playlist_play),
                              label: const Text('批量分析')),
                          OutlinedButton.icon(
                              onPressed: _busy ? null : () => _work(_contrast),
                              icon: const Icon(Icons.compare_arrows),
                              label: const Text('样品对照')),
                          OutlinedButton.icon(
                              onPressed: _busy ? null : () => _work(_observe),
                              icon: const Icon(Icons.diamond_outlined),
                              label: const Text('宝石观察')),
                          OutlinedButton.icon(
                              onPressed: _busy ? null : () => _work(_import),
                              icon: const Icon(Icons.note_add_outlined),
                              label: const Text('导入到样品')),
                          OutlinedButton(
                              onPressed: _busy ||
                                      active == null ||
                                      active['kind'] == 'gem'
                                  ? null
                                  : () => _work(() => _open(active['id'])),
                              child: const Text('在工作区打开')),
                        ]),
                    for (final asset
                        in assets.where((a) => a["id"] == _assetId))
                      if (asset['kind'] != 'gem')
                        ListTile(
                          dense: true,
                          contentPadding: EdgeInsets.zero,
                          title: Text(asset['name'].toString()),
                          subtitle: Text(_kinds[asset['kind']] ??
                              asset['kind'].toString()),
                          onTap: _busy
                              ? null
                              : () => _work(() => _open(asset['id'] as String)),
                          trailing: asset['kind'] == 'table'
                              ? null
                              : PopupMenuButton<String>(
                                  enabled: !_busy,
                                  tooltip: '分析并记录',
                                  onSelected: (method) =>
                                      _work(() => _analyze(asset, method)),
                                  itemBuilder: (_) => [
                                    for (final method
                                        in asset['kind'] == 'structure'
                                            ? [
                                                'cell',
                                                'sites',
                                                'simulate',
                                                'compare'
                                              ]
                                            : [
                                                if (const {'ir', 'uvvis'}
                                                    .contains(asset['kind']))
                                                  'absorption',
                                                'peaks',
                                                'baselines',
                                                'fit'
                                              ])
                                      PopupMenuItem(
                                          value: method,
                                          child: Text(_methods[method]!)),
                                  ],
                                ),
                        ),
                    if (active != null) ...[
                      if (!side)
                        ExpansionTile(
                            title: const Text('测量条件与处理参数'), children: [info]),
                      Wrap(spacing: 6, children: [
                        for (final tab in [
                          '原始数据',
                          if (_result != null) ...['图与分析', '结果表']
                        ])
                          ChoiceChip(
                              label: Text(tab),
                              selected: _tab == tab,
                              onSelected: _busy
                                  ? null
                                  : (_) => setState(() => _tab = tab)),
                      ]),
                      const SizedBox(height: 8),
                      if (_tab == '原始数据')
                        SourceView(
                            key: ValueKey(active['id']),
                            api: api,
                            project: id!,
                            asset: active['id'])
                      else if (_tab == '结果表' && _result != null)
                        RecordTable(
                            key: ValueKey(_result!['id']),
                            rows: _result!['data']['rows'] ?? [])
                      else if (_result != null)
                        _resultView(_result!),
                    ] else
                      const Text('导入原件或添加宝石观察后，可按测点和测次查看。'),
                  ]
                ]);
            return Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(
                      child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                        if (wide) ...[
                          SizedBox(
                              width: 248,
                              child: SingleChildScrollView(child: controls)),
                          const VerticalDivider()
                        ],
                        Expanded(child: body),
                        if (side) ...[
                          const VerticalDivider(),
                          SizedBox(
                              width: 218,
                              child: SingleChildScrollView(child: info))
                        ],
                      ])),
                  if (meta?['quality'] != null)
                    Text(
                        '质检 · ${meta!["quality"]["points"]} 点 · 缺值处理 ${(meta["quality"]["corrections"] as List? ?? []).length} 处 · ${_busy ? "处理中" : "就绪"}'),
                  if (_notice.isNotEmpty)
                    ConstrainedBox(
                        constraints:
                            BoxConstraints(maxHeight: box.maxHeight * .25),
                        child: SingleChildScrollView(
                            child: SelectableText(_notice))),
                ]);
          })),
      actions: [
        PopupMenuButton<String>(
            enabled: !_busy,
            onSelected: (a) => _work(() => _archive(a)),
            itemBuilder: (_) => const [
                  PopupMenuItem(value: 'backup', child: Text('备份全部样品')),
                  PopupMenuItem(value: 'restore', child: Text('恢复为独立副本')),
                  PopupMenuItem(value: 'diagnostics', child: Text('导出脱敏诊断')),
                ],
            child: const Text('样品库管理 ▾')),
        TextButton(
            onPressed: _busy ? null : () => showResearchTerms(context),
            child: const Text('科研术语卡')),
        if (id != null)
          TextButton(
              onPressed: _busy ? null : () => _work(_outputs),
              child: const Text('导出历史')),
        if (id != null)
          TextButton(
              onPressed: _busy ? null : () => _work(() => _export('report')),
              child: const Text('导出样品报告')),
        TextButton(
            onPressed: () => Navigator.pop(context), child: const Text('关闭')),
      ],
    );
  }
}

const conditionNames = {
  'point': '测点',
  'run': '测次',
  'instrument': '仪器',
  'temperature_c': '温度 (℃)',
  'intensity_unit': '强度单位',
  'laser_nm': '激光 (nm)',
  'power_mw': '功率 (mW)',
  'integration_s': '积分时间 (s)',
  'polarization': '偏振',
  'direction': '方向',
  'treatment': '处理状态',
  'path_mm': '光程 (mm)',
  'wavelength_angstrom': '波长 (Å)'
};

const parameterNames = {
  'channel': '通道索引',
  'baseline': '基线',
  'background': '背景',
  'shape': '峰型',
  'distance': '最小峰距',
  'lo': '起点',
  'hi': '终点',
  'max_peaks': '最大峰数',
  'threshold': '峰高阈值 (%)',
  'wavelength': '波长 (Å)',
  'fwhm': '半高宽 (°)',
  'tolerance': '峰位容差 (°)',
  'grid': '差值网格',
  'grid_step': '网格间距 (°)',
  'scale_mode': '比例方法',
  'intensity_scale': '强度比例',
  'alignment_shift': '对齐零点 (°)',
  'alignment_scale': '对齐晶格比例',
};

class _OptionsDialog extends StatefulWidget {
  const _OptionsDialog(
      {required this.asset,
      required this.method,
      required this.measured,
      this.previous});
  final Map? previous;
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
  String baseline = 'none';
  int channel = 0;

  @override
  void initState() {
    super.initState();

    final Map<String, dynamic> limits = <String, dynamic>{
      ...switch (widget.method) {
        'absorption' => <String, num>{},
        'simulate' => {'lo': 5, 'hi': 90, 'wavelength': 1.5406, 'fwhm': .12},
        'compare' => {'wavelength': 1.5406, 'fwhm': .12, 'tolerance': .3},
        _ => {'threshold': 7},
      }
    };
    final previous = widget.previous;
    if (previous != null) {
      baseline = previous['baseline'] ?? baseline;
      channel = previous['channel'] ?? channel;

      if (previous['distance'] != null)
        limits['distance'] = previous['distance'];
    }
    for (final e in limits.entries) {
      fields[e.key] =
          TextEditingController(text: (previous?[e.key] ?? e.value).toString());
    }
    if (widget.measured.isNotEmpty)
      reference = widget.measured.first['id'] as String;
  }

  @override
  void dispose() {
    for (final field in fields.values) field.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final compare = widget.method == 'compare';
    final source = compare
        ? widget.measured.where((e) => e['id'] == reference).firstOrNull
        : widget.asset;
    final names = (source?['metadata']?['channels'] as List? ?? []);
    return AlertDialog(
      title: Text(widget.previous == null
          ? _methods[widget.method]!
          : '${_methods[widget.method]} · 修改后需重新计算，原版本保留'),
      content: Form(
          key: _form,
          child: SingleChildScrollView(
              child: Column(mainAxisSize: MainAxisSize.min, children: [
            if (compare && widget.measured.isEmpty)
              const Text('请先为这个样品导入实测 XRD。'),
            if (compare && widget.measured.isNotEmpty)
              DropdownButton<String>(
                  value: reference,
                  items: [
                    for (final item in widget.measured)
                      DropdownMenuItem(
                          value: item['id'] as String,
                          child: Text(item['name'].toString()))
                  ],
                  onChanged: (value) => setState(() {
                        reference = value;
                        channel = 0;
                      })),
            if (names.length > 1)
              DropdownButton<int>(
                  value: channel,
                  items: [
                    for (var i = 0; i < names.length; i++)
                      DropdownMenuItem(
                          value: i, child: Text(names[i].toString()))
                  ],
                  onChanged: (value) {
                    if (value != null) setState(() => channel = value);
                  }),
            if (widget.method == 'absorption')
              DropdownButtonFormField<String>(
                  decoration: const InputDecoration(labelText: '原始纵轴单位'),
                  items: const [
                    DropdownMenuItem(value: 'absorbance', child: Text('吸光度 A')),
                    DropdownMenuItem(
                        value: 'fraction', child: Text('透过率 T（0–1）')),
                    DropdownMenuItem(
                        value: 'percent', child: Text('透过率 %T（0–100）')),
                  ],
                  onChanged: (v) => unit = v,
                  validator: (v) => v == null ? '请选择原始单位' : null),
            if (widget.method == 'peaks')
              DropdownButton<String>(
                  value: baseline,
                  items: const [
                    DropdownMenuItem(value: 'none', child: Text('不扣基线')),
                    DropdownMenuItem(value: 'linear', child: Text('线性基线')),
                    DropdownMenuItem(value: 'asls', child: Text('AsLS 基线')),
                    DropdownMenuItem(value: 'snip', child: Text('SNIP 基线')),
                  ],
                  onChanged: (value) {
                    if (value != null) setState(() => baseline = value);
                  }),
            for (final field in fields.entries)
              TextFormField(
                  controller: field.value,
                  decoration:
                      InputDecoration(labelText: parameterNames[field.key]),
                  validator: (value) =>
                      double.tryParse(value ?? '')?.isFinite == true
                          ? null
                          : '请输入有效数字'),
          ]))),
      actions: [
        TextButton(
            onPressed: () => Navigator.pop(context), child: const Text('取消')),
        FilledButton(
            onPressed: compare && reference == null
                ? null
                : () {
                    if (!_form.currentState!.validate()) return;
                    Navigator.pop(context, <String, dynamic>{
                      'channel': channel,
                      if (unit != null) 'unit': unit,
                      if (compare) 'measured': reference,
                      if (widget.method == 'peaks') 'baseline': baseline,
                      for (final field in fields.entries)
                        field.key: double.parse(field.value.text),
                    });
                  },
            child: const Text('分析并保存')),
      ],
    );
  }
}
