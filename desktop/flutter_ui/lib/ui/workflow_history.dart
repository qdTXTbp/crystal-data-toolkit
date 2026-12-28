part of 'workflows.dart';

extension _WorkflowEvidence on _FlowState {
  String _status(Map entry) {
    if (entry['cancelled'] == 1) return t('已取消', 'Cancelled');
    if (entry['paused'] == 1) return t('已暂停', 'Paused');
    if (entry['failed'] != null)
      return t('失败 · ', 'Failed · ') + name(entry['failed']);
    if (entry['total'] != null && entry['total'] == entry['completed'])
      return t('已完成', 'Completed');
    return t('待继续', 'Pending');
  }

  Future<void> history() async {
    await refresh();
    if (!mounted) return;
    final picked = <String>{};
    final chosen = await _modal<List<String>>((ctx) =>
        StatefulBuilder(builder: (ctx, set) {
          return AlertDialog(
              title: Text(t('工作流任务历史', 'Workflow history')),
              content: SizedBox(
                  width: 640,
                  height: 390,
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Text(t('勾选一条任务可查看、复制或恢复，勾选两条可对照输入、参数与归档版本。',
                            'Select one run to inspect, copy or resume, or two to compare inputs, settings and versions.')),
                        if (runs.isEmpty)
                          Text(t('当前样品没有已启动的工作流。',
                              'No workflow runs for this sample.')),
                        Expanded(
                            child: ListView.builder(
                                itemCount: runs.length,
                                itemBuilder: (ctx, i) {
                                  final r = runs[i] as Map,
                                      key = r['id'] as String;
                                  final file = assets
                                      .where((a) => a['id'] == r['asset'])
                                      .firstOrNull;
                                  final include = picked.contains(key);
                                  return CheckboxListTile(
                                      key: ValueKey('workflow-history-$key'),
                                      value: include,
                                      controlAffinity:
                                          ListTileControlAffinity.leading,
                                      title: Text(
                                          '${r['title']} v${r['version']} · ${file?['name'] ?? r['asset']}'),
                                      subtitle: Text([
                                        _status(r),
                                        if (r['total'] != null)
                                          '${r['completed']}/${r['total']}',
                                        r['updated'],
                                        _short(key)
                                      ].join(' · ')),
                                      onChanged: !include && picked.length == 2
                                          ? null
                                          : (v) => set(() {
                                                if (v == true) {
                                                  picked.add(key);
                                                } else {
                                                  picked.remove(key);
                                                }
                                              }));
                                })),
                      ])),
              actions: [
                TextButton(
                    onPressed: () => Navigator.pop(ctx),
                    child: Text(t('关闭', 'Close'))),
                FilledButton(
                    key: const Key('workflow-history-open'),
                    onPressed: picked.isEmpty
                        ? null
                        : () => Navigator.pop(ctx, picked.toList()),
                    child: Text(picked.length == 2
                        ? t('对照两条任务', 'Compare runs')
                        : t('查看记录', 'Inspect run'))),
              ]);
        }));
    if (chosen == null || !mounted) return;
    final response = await call('inspect_runs', {'runs': chosen});
    if (!mounted) return;
    final entries = (response['records'] as List).cast<Map>();
    if (response['project'] != widget.project ||
        entries.length != chosen.length)
      throw FormatException(t('没有找到匹配的任务。', 'No matching task records.'));
    for (final (i, r) in entries.indexed) {
      final opened = r['run'];
      final source =
          assets.where((a) => a['id'] == opened['asset']).firstOrNull;
      if (source == null)
        throw FormatException(
            t('记录原件不存在。', 'The recorded source is unavailable.'));
      checkedRun(opened, id: chosen[i], source: source);
    }
    final decision =
        await _modal<String>((ctx) => _historyDetails(ctx, entries));
    if (decision == null || !mounted || entries.length != 1) return;
    final prior = entries.single['run'];
    if (decision == 'resume') {
      await restore(prior['id']);
      return;
    }
    if (!await _guard() || !mounted) return;
    final version = prior['flow'];
    asset = assets.firstWhere((a) => a['id'] == prior['asset']);
    reset();
    load(version['spec'], saved: version);
    // Reuse only the immutable recipe. A new run begins at quality review.
  }

  Widget _historyDetails(BuildContext ctx, List<Map> records) {
    final compare = records.length == 2;
    final narrow = MediaQuery.sizeOf(ctx).width < 860;
    final colors = Theme.of(ctx).colorScheme;
    final nodes = [
      for (final r in records)
        {
          for (final n in [
            ...r['run']['flow']['spec']['nodes'],
            ...?r['run']['flow']['spec']['output']
          ])
            workflowNodeId(n): n
        }
    ];
    Widget matrix(String label, List<String> values, {bool important = false}) {
      final changed = compare && values[0] != values[1];
      Widget value(int i) => Padding(
          padding: const EdgeInsets.all(6),
          child: SelectableText(
              '${compare ? (i == 0 ? 'A  ' : 'B  ') : ''}${values[i]}',
              style: TextStyle(
                  fontSize: 13,
                  fontWeight: important ? FontWeight.w600 : null)));
      return Container(
          color:
              changed ? colors.primaryContainer.withValues(alpha: .45) : null,
          margin: const EdgeInsets.only(top: 3),
          padding: const EdgeInsets.all(5),
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Text(label,
                style: TextStyle(
                    color: colors.primary,
                    fontSize: 12,
                    fontWeight: FontWeight.w600)),
            if (compare && !narrow)
              Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                for (final i in [0, 1]) Expanded(child: value(i))
              ])
            else
              for (int i = 0; i < values.length; i++) value(i),
          ]));
    }

    String runInfo(Map r) {
      final task = r['run'], f = task['flow'], s = task['state'];
      return [
        '${f['title']} v${f['version']} · ${task['updated']}',
        '${task['id']} · r${task['revision']}',
        if (s['cancelled'] == true)
          t('已取消', 'Cancelled')
        else if (s['paused'] == true)
          t('已暂停', 'Paused'),
        if (s['error'] != null)
          '${name(s['error']['op'])} · ${s['error']['message']}',
      ].join('\n');
    }

    String sourceInfo(Map r) {
      final task = r['run'], cfg = task['flow']['spec'];
      return [
        '${r['name']} · ${cfg['kind']}',
        if (r['axis'] != null)
          '${r['axis']} · ${_range(r['limits'])} · ${r['unit'] ?? '—'}',
        if (r['points'] != null)
          t('通道 ${cfg['channel'] + 1} · ${r['points']} 点',
              'Channel ${cfg['channel'] + 1} · ${r['points']} points'),
        if (r['channel_name'] != null) '${r['channel_name']}',
        if (r['conditions']?.toString().isNotEmpty == true)
          '${r['conditions']}',
        'SHA-256 ${task['state']['sha256']}',
        if (cfg['basis'] != null)
          t('复用方法', 'Method') +
              ' ${name(cfg['basis']['operation'])} v${cfg['basis']['version']} · ${cfg['basis']['result_sha256']}',
      ].join('\n');
    }

    String stepInfo(Map? node, Map r) {
      if (node == null) return '—';
      final key = workflowNodeId(node);
      final done = r['run']['state']['done'][key];
      final version = r['versions'][key];
      return [
        '${name(node['from'])} → ${_outputLabel(key, en)}',
        for (final e in (node['options'] as Map).entries)
          '${_fieldTitle(e.key, en)}  ${_valueSummary(e.value, en)}',
        if (done != null) '${done['summary']}',
        if (done == null && (_names.containsKey(node['op'])||researchTemplates.contains(node['op']))) t('未归档', 'Pending'),
        if (version != null)
          'v${version['version']} · ${version['result']}\nSHA-256 ${version['sha256']}',
        for (final warning in done?['warnings'] ?? const []) '$warning',
      ].join('\n');
    }

    String attempts(Map r) {
      final list = r['attempts'] as List;
      if (list.isEmpty) return t('无失败记录', 'No recorded failures');
      return [
        for (final item in list)
          '${item['updated']} · ${item['title']} v${item['version']} · r${item['revision']}\n'
              '${name(item['op'])} · ${item['message']}\n'
              '${t('参数', 'Options')} ${jsonEncode(item['options'])}\n'
              '${t('已保留上游', 'Upstream records')} ${jsonEncode(item['upstream'])}'
      ].join('\n\n');
    }

    return AlertDialog(
        title: Text(compare
            ? t('任务对照', 'Run comparison')
            : t('任务与归档版本', 'Run and archived versions')),
        content: SizedBox(
            width: compare ? 860 : 585,
            child: SingleChildScrollView(
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                  if (compare)
                    Text(t('蓝色标出不同的字段。原件、范围和单位不同时请分别解读。',
                        'Blue indicates differences. Interpret different sources, ranges or units separately.')),
                  matrix(t('任务', 'Run'), records.map(runInfo).toList(),
                      important: true),
                  matrix(t('来源', 'Source'), records.map(sourceInfo).toList()),
                  for (final key in {for (final map in nodes) ...map.keys})
                    matrix(name(key), [
                      for (final (i, record) in records.indexed)
                        stepInfo(nodes[i][key], record)
                    ]),
                  matrix(t('失败记录与原参数', 'Failures and previous settings'),
                      records.map(attempts).toList()),
                  if (!compare)
                    Text(t('复制只带入方法和原件，运行时生成新任务并重新质检。恢复将读取原任务的当前进度。',
                        'A copy starts a new run at quality review. Resume reloads the original checkpoint.')),
                ]))),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: Text(t('关闭', 'Close'))),
          if (!compare) ...[
            OutlinedButton(
                key: const Key('workflow-copy-run'),
                onPressed: () => Navigator.pop(ctx, 'copy'),
                child: Text(t('复制到新任务', 'Copy to new run'))),
            FilledButton(
                key: const Key('workflow-resume-run'),
                onPressed: () => Navigator.pop(ctx, 'resume'),
                child: Text(t('恢复任务', 'Resume run'))),
          ],
        ]);
  }
}
