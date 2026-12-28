part of 'workflows.dart';

String _short(Object? sha) {
  if (sha is! String || sha.isEmpty) return '—';
  return sha.substring(0, sha.length.clamp(0, 12));
}

String _range(Object? raw) =>
    raw is List && raw.length == 2 ? '${raw[0]} – ${raw[1]}' : '—';

/// Changes contain only the editable recipe, never a task's results or consent.
extension _StudioFlow on _FlowState {
  bool get en => widget.english;
  String t(String zh, String english) => en ? english : zh;
  String name(Object? op) => _nodeTitle(op, en);

  Map _capture() => jsonDecode(jsonEncode({
        'spec': spec,
        'selected': selected,
        'canvas': canvas,
        'title': title.text,
      }));
  void change(VoidCallback callback) {
    final before = _capture();
    _update(() {
      callback();
      if (!_sameRecipe(before['spec'], spec)) {
        undoSteps.add(before);
        if (undoSteps.length > 60) undoSteps.removeAt(0);
        redoSteps.clear();
        error = null;
      }
    });
  }

  void rewind(bool back) {
    final src = back ? undoSteps : redoSteps,
        dst = back ? redoSteps : undoSteps;
    if (busy || src.isEmpty) return;
    _update(() {
      dst.add(_capture());
      final next = src.removeLast();
      final currentTitle = title.text, editing = draft?.editing;
      load(next['spec'], saved: flow, execution: run, rewinding: true);
      title.text = currentTitle;
      draft?.editing = editing ?? false;
      selected = next['selected'];
      canvas = next['canvas'];
      error = null;
    });
  }

  Future<T?> _modal<T>(WidgetBuilder child) async {
    if (!mounted) return null;
    _update(() => checking = true);
    try {
      return await showDialog<T>(context: context, builder: child);
    } finally {
      if (mounted) _update(() => checking = false);
    }
  }

  Map<String, dynamic> get identity =>
      {'asset': asset['id'], 'asset_sha256': asset['sha256']};
  bool _same(Map response) =>
      response['asset'] == asset['id'] &&
      response['sha256'] == asset['sha256'] &&
      response['project'] == widget.project;
  void _requireTarget(Map response) {
    if (!_same(response))
      throw FormatException(t('响应来自其他原件，请重新核对。',
          'The response belongs to a different source. Refresh the sample.'));
  }

  Map? get selectedResult {
    final r = widget.reviewedResult;
    if (r == null ||
        r['asset'] != asset['id'] ||
        r['project'] != widget.project ||
        r['id'] is! String ||
        r['params']?['provenance']?['output_sha256'] is! String ||
        r['params']?['provenance']?['version'] is! int) return null;
    return r;
  }

  Future<void> importMethod() async {
    final data = await call('method_catalog', identity);
    if (!mounted) return;
    _requireTarget(data);
    final list = data['methods'] as List;
    final current = selectedResult;
    final proof = current?['params']?['provenance'];
    final choice = await _modal<Map>((ctx) => SimpleDialog(
            title:
                Text(t('从已核对的方法创建草稿', 'Create a draft from a reviewed method')),
            children: [
              Padding(
                  padding: const EdgeInsets.fromLTRB(23, 0, 23, 8),
                  child: Text(t('目标原件 ${asset['name']}。仅读取方法，不继承读数、人工确认或出版样式。',
                      'Target ${asset['name']}. Read method settings only. Results, approvals and publication styles stay separate.'))),
              if (current != null)
                ListTile(
                    key: const Key('workflow-from-result'),
                    leading: const Icon(Icons.verified_outlined),
                    title: Text(t('当前归档结果', 'Current archived result')),
                    subtitle: Text(
                        '${name(current['operation'])} · v${proof['version']} · ${_short(proof['output_sha256'])}'),
                    onTap: () => Navigator.pop(ctx, {
                          'result': current['id'],
                          'version': proof['version'],
                          'result_sha256': proof['output_sha256']
                        })),
              if (current == null)
                Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 23),
                    child: Text(t('需要从当前原件的归档版本复用时，请先在工作台选中该版本。',
                        'Select an archived version of this source in the workspace to reuse it.'))),
              const Divider(),
              Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 23),
                  child: Text(
                      t('同类型的已存方法模板', 'Saved methods for this source type'))),
              if (list.isEmpty)
                Padding(
                    padding:
                        const EdgeInsets.symmetric(horizontal: 23, vertical: 9),
                    child: Text(t('暂无模板。从单文件分析结果中保存方法后可在这里选择。',
                        'Save a method from a single-file result to list it here.'))),
              for (final entry in list)
                ListTile(
                    key: ValueKey('workflow-method-${entry['id']}'),
                    leading: const Icon(Icons.science_outlined),
                    title: Text('${entry['title']} · v${entry['version']}'),
                    subtitle: Text(
                        '${name(entry['operation'])} · ${entry['created'] ?? ''}'),
                    onTap: () => Navigator.pop(ctx, {'template': entry['id']})),
              Align(
                  alignment: Alignment.centerRight,
                  child: TextButton(
                      onPressed: () => Navigator.pop(ctx),
                      child: Text(t('取消', 'Cancel')))),
            ]));
    if (!mounted || choice == null) return;
    final plan = await call(
        'draft_method', {...identity, ...Map<String, dynamic>.from(choice)});
    if (!mounted) return;
    _requireTarget(plan['target']);
    final origin = plan['spec']?['basis'];
    if (origin == null ||
        (choice['result'] != null &&
            origin['result_sha256'] != choice['result_sha256'])) {
      throw FormatException(
          t('方法来源不匹配，请重新选择。', 'Method origin changed. Select it again.'));
    }
    if (!await reviewPlan(plan, create: true) ||
        !mounted ||
        !await _guard() ||
        !mounted) return;
    load(plan['spec']);
    final from = plan['title']?.toString().trim() ?? '';
    final base = from.isEmpty ? name(origin['operation']) : from;
    title.text =
        ('$base · ' + t('流程', 'Workflow')).characters.take(80).toString();
    selected = nodes.keys.last;
  }

  Future<void> checkPlan() async {
    final snapshot = jsonEncode(spec);
    final plan =
        await call('preflight', {...identity, 'spec': jsonDecode(snapshot)});
    if (!mounted) return;
    _requireTarget(plan['target']);
    if (snapshot != jsonEncode(spec))
      throw FormatException(
          t('配方已变化，请重新检查。', 'The recipe changed. Check it again.'));
    await reviewPlan(plan);
  }

  Future<bool> reviewPlan(Map plan, {bool create = false}) async {
    final target = plan['target'] as Map, recipe = plan['spec'] as Map;
    final origin = recipe['basis'];
    final formats = (plan['formats'] as List? ?? []).join(', ');
    final checkpoints = {for (final v in plan['nodes']) v['op']: v};
    final free = plan['free_bytes'];
    return await _modal<bool>((ctx) => AlertDialog(
                title: Text(create
                    ? t('核对方法与目标原件', 'Review method and target')
                    : t('运行前检查', 'Preflight')),
                content: SizedBox(
                    width: 620,
                    child: SingleChildScrollView(
                        child: Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                          SelectableText(
                              '${target['sample']} · ${target['name']} · ${target['kind']}\nSHA-256 ${target['sha256']}'),
                          if (target['axis'] != null)
                            Text([
                              '${target['axis']} · ${_range(target['limits'])}',
                              if (target['points'] != null)
                                t('${target['points']} 点',
                                    '${target['points']} points'),
                              t('通道 ${target['channel'] + 1}',
                                  'Channel ${target['channel'] + 1}'),
                              '${target['channel_name'] ?? '—'}',
                              target['unit']?.toString() ??
                                  t('信号单位未注明', 'Signal unit unspecified'),
                            ].join(' · ')),
                          if (target['conditions']?.toString().isNotEmpty ==
                              true)
                            Text('${target['conditions']}'),
                          if (origin != null) ...[
                            const Divider(),
                            Text(t('方法来源', 'Method source') +
                                ' · ${name(origin['operation'])} v${origin['version']} · ${origin['engine']}'),
                            SelectableText(
                                'SHA-256 ${origin['result_sha256']}'),
                            if (plan['method_version'] != null)
                              Text(
                                  '${plan['title']} v${plan['method_version']}'),
                          ],
                          for (final warning in plan['warnings'] ?? const [])
                            Text('$warning',
                                style: TextStyle(
                                    color: Theme.of(ctx).colorScheme.error)),
                          for (final node in [
                            ...recipe['nodes'],
                            ...?recipe['output']
                          ]) ...[
                            const Divider(),
                            Text('${name(node['from'])} → ${name(workflowNodeId(node))}',
                                style: Theme.of(ctx).textTheme.titleSmall),
                            if (checkpoints[workflowNodeId(node)]?['limits'] != null)
                              Text(
                                  '${_range(checkpoints[workflowNodeId(node)]['limits'])} · ${checkpoints[workflowNodeId(node)]['points']} ' +
                                      t('点', 'points')),
                            nodeDetails(node),
                          ],
                          const Divider(),
                          Text(t(
                              '仅检查，不运行。全部成功时归档 ${plan['planned_results']} 个结果版本。',
                              'Read-only check. A successful full run archives ${plan['planned_results']} result versions.')),
                          if (formats.isNotEmpty)
                            Text(t('预览确认后另选目录导出',
                                    'Preview, then choose an export destination') +
                                ' · $formats'),
                          if (free is num)
                            Text(t('样品库磁盘可用',
                                    'Free on the sample storage volume') +
                                ' · ${(free / 1073741824).toStringAsFixed(2)} GiB'),
                          Text(t('请预留结果与导出空间，实际大小由计算和图件决定。',
                              'Allow space for results and exports. Size depends on the calculations and figures.')),
                        ]))),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(ctx, false),
                      child: Text(create
                          ? t('取消', 'Cancel')
                          : t('返回编辑', 'Back to editor'))),
                  if (create)
                    FilledButton(
                        key: const Key('workflow-apply-method'),
                        onPressed: () => Navigator.pop(ctx, true),
                        child: Text(t('创建配方草稿', 'Create recipe draft'))),
                ])) ??
        false;
  }

  Widget nodeDetails(Map node) {
    final options = node['options'] as Map;
    final op = node['op'] as String;
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(t('输出 · ', 'Output · ') + _outputLabel(op, en)),
      Text(_requirements(op, options, en, parent: workflowMethod(node['from'])),
          style:
              TextStyle(color: Theme.of(context).colorScheme.onSurfaceVariant)),
      if (options.isNotEmpty)
        SelectableText(
            [
              for (final e in options.entries)
                '${_fieldTitle(e.key, en)}  ${_valueSummary(e.value, en)}'
            ].join('   '),
            style: const TextStyle(fontSize: 13)),
    ]);
  }

  Widget studioToolbar() {
    final narrow = MediaQuery.sizeOf(context).width < 1020;
    Widget action(String id, IconData icon, String label, VoidCallback? fn,
        {bool compact = false}) {
      final onTap = busy ? null : fn;
      return narrow || compact
          ? IconButton(
              key: ValueKey(id),
              tooltip: label,
              onPressed: onTap,
              icon: Icon(icon, size: 19))
          : TextButton.icon(
              key: ValueKey(id),
              onPressed: onTap,
              icon: Icon(icon, size: 17),
              label: Text(label));
    }

    return Wrap(
        alignment: WrapAlignment.spaceBetween,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          Text(t('科研工作流', 'Research workflow')),
          Wrap(
              spacing: 2,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                action('workflow-method', Icons.science_outlined,
                    t('复用方法', 'Use method'), () => work(importMethod)),
                action('workflow-check', Icons.fact_check_outlined,
                    t('运行前检查', 'Preflight'), () => work(checkPlan)),
                action('workflow-history', Icons.history,
                    t('任务历史', 'Run history'), () => work(history)),
                action(
                    'workflow-undo',
                    Icons.undo,
                    t('撤销配方修改', 'Undo recipe edit'),
                    undoSteps.isEmpty ? null : () => rewind(true),
                    compact: true),
                action(
                    'workflow-redo',
                    Icons.redo,
                    t('重做配方修改', 'Redo recipe edit'),
                    redoSteps.isEmpty ? null : () => rewind(false),
                    compact: true),
              ]),
        ]);
  }

  Widget sourceLine() {
    final m = asset['metadata'] as Map? ?? const {};
    final status = cancelled
        ? t('已取消', 'Cancelled')
        : paused
            ? t('已暂停', 'Paused')
            : run?['state']?['error'] != null
                ? t('执行失败', 'Failed')
                : _pending
                    ? t('未保存草稿', 'Unsaved draft')
                    : flow == null
                        ? t('新配方', 'New recipe')
                        : run == null
                            ? t('已保存配方', 'Saved recipe')
                            : finished
                                ? t('已归档', 'Archived')
                                : t('执行中断点', 'Checkpoint');
    final c = Theme.of(context).colorScheme;
    return Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
        decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(7),
            color: c.surfaceContainerLow),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(
              [
                status,
                '${asset['kind']}',
                if (m['axis'] != null) '${m['axis']}',
                if (m['range'] != null) _range(m['range']),
                if (m['points'] != null)
                  t('${m['points']} 点', '${m['points']} points'),
                if (channels.isNotEmpty)
                  m['conditions']?['intensity_unit'] ??
                      t('核对信号单位', 'Verify signal unit'),
                if (asset['sha256'] != null)
                  'SHA-256 ${_short(asset['sha256'])}',
                if (basis != null)
                  t('源方法', 'Method') +
                      ' ${name(basis!['operation'])} v${basis!['version']}',
              ].join(' · '),
              style: TextStyle(fontSize: 12, color: c.onSurfaceVariant)),
          if (run?['state']?['error'] case final Map failure)
            TextButton.icon(
                key: const Key('workflow-failed-node'),
                onPressed: () => _focusNode(failure['op']),
                icon: Icon(Icons.error_outline, size: 17, color: c.error),
                label: Text(
                    '${t('定位失败节点', 'Locate failure')} · ${name(failure['op'])} · ${failure['message']}',
                    style: TextStyle(color: c.error))),
        ]));
  }

  void _focusNode(String op) {
    if (!nodes.containsKey(op)) return;
    _update(() => selected = op);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted && inspectorKey.currentContext != null) {
        Scrollable.ensureVisible(inspectorKey.currentContext!,
            duration: const Duration(milliseconds: 170));
      }
    });
  }

  void checkedRun(Map next, {String? id, Map? source}) {
    final ref = source ?? asset;
    if ((id != null && next['id'] != id) ||
        (next['project'] != null && next['project'] != widget.project) ||
        (next['asset'] != null && next['asset'] != ref['id']) ||
        (next['state']?['sha256'] != null &&
            next['state']['sha256'] != ref['sha256']) ||
        next['state']?['done'] is! Map) {
      throw FormatException(t('返回任务与当前样品或原件不符，请从任务历史重新打开。',
          'Returned run does not match this sample or source. Reopen it from history.'));
    }
  }
}
