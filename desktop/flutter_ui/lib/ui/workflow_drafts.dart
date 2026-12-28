part of 'workflows.dart';

/// A draft is an editable configuration only. Restoring it neither resumes a
/// job nor reuses old results, confirmations or access to a different sample.
class _WorkflowDraft {
  _WorkflowDraft(Directory folder, String project, Map asset)
      : file = ToolDraftFile(
          folder,
          ToolWindowKey('workflow', project, asset['id'],
              jsonEncode([asset['kind'], asset['sha256']])),
        ) {
    try {
      final state = file.open();
      if (state.isEmpty && file.revision == 0) return;
      if (!_compatible(state, asset)) throw const FormatException();
      saved = state;
    } catch (_) {
      warning = '本机草稿损坏、无法读取或与当前原件不匹配，已保留原文件。';
    }
  }

  final ToolDraftFile file;
  Map<String, dynamic>? saved;
  String? warning;
  bool editing = false;

  // Permit unfinished numerical work. Only the workflow service can
  // validate a configuration for execution. Check shape before building UI.
  static bool _compatible(Map state, Map asset) {
    final raw = state['spec'];
    if (state['version'] != 1 ||
        state['title'] is! String ||
        state['canvas'] is! bool ||
        raw is! Map ||
        raw['kind'] != asset['kind'] ||
        raw['nodes'] is! List ||
        (raw['schema'] != 3 && raw['schema'] != (raw['output'] == null ? 1 : 2))) return false;
    final channel = raw['channel'];
    final channels = asset['metadata']?['channels'] as List? ?? [];
    if (channel is! int ||
        channel < 0 ||
        (channels.isEmpty ? channel != 0 : channel >= channels.length))
      return false;
    final basis=raw['basis'];
    if(basis!=null&&(basis is! Map||basis['kind']!=asset['kind']||basis['channel']!=channel||
       basis['version'] is! int||basis['operation'] is! String||
       !['source_sha256','result_sha256','mapping_sha256'].every((k)=>basis[k] is String&&
           RegExp(r'^[0-9a-f]{64}$').hasMatch(basis[k]))))return false;
    final allowed = {'quality', ...workflowMethodsFor(asset,_kinds[asset['kind']]!)};
    final seen = {'source'};
    for (final node in raw['nodes']) {
      if (node is! Map ||
          !allowed.contains(node['op']) ||
          !seen.contains(node['from']) ||
          (raw['schema']==3 ? node['id'] is! String : node.containsKey('id')) ||
          workflowMethod(workflowNodeId(node)) != node['op'] ||
          !workflowEdge(node['from'], workflowNodeId(node)) ||
          !seen.add(workflowNodeId(node)) ||
          node['options'] is! Map) return false;
      final options = node['options'];
      if (['windows', 'initial_peaks']
          .any((key) => options[key] != null && options[key] is! List))
        return false;
    }
    if (!seen.contains('quality') || !seen.contains(state['selected']))
      return false;
    final xy = raw['positions'] ?? {};
    if (xy is! Map) return false;
    for (final entry in xy.entries) {
      final point = entry.value;
      if (!(seen.contains(entry.key) || allowed.contains(entry.key)) ||
          point is! List ||
          point.length != 2 ||
          point.any((v) => v is! int || v < 0) ||
          point.first > 1200 ||
          point.last > (raw['schema']==3 ? 5000 : 800)) return false;
    }
    final output = raw['output'];
    if (output == null) return true;
    if (output is! List ||
        ![3, 4].contains(output.length) ||
        output.any((n) => n is! Map || n['options'] is! Map) ||
        !seen.contains(output.first['from'])) return false;
    final ops = [
      if (output.length == 4) 'statistics',
      'layout',
      'report',
      'export'
    ];
    for (var i = 0; i < ops.length; i++) {
      if (output[i]['op'] != ops[i]) return false;
    }
    final end = output.length - 1;
    final plate = output[end - 2]['options']['plate'];
    return reportTypes.containsKey(output[end - 1]['options']['kind']) &&
        output[end]['options']['formats'] is List &&
        (plate == null || (plate is Map && plate['panels'] is List));
  }

  void store(Map<String, dynamic>? state) {
    file.update(state);
    saved = state;
    editing = false;
  }
}

enum _WorkflowChoice { keep, discard }

Future<_WorkflowChoice?> _leaveWorkflow(
    BuildContext context, _WorkflowDraft? draft,
    {bool importing = false, bool restoring = false,bool english=false}) {
  String t(String zh,String en)=>english?en:zh;
  final canSave = draft != null && draft.warning == null && !restoring;
  final replace = draft?.saved != null && draft?.editing != true;
  return showDialog<_WorkflowChoice>(
    context: context,
    barrierDismissible: false,
    builder: (ctx) => AlertDialog(
      title: Text(importing
          ? t('切换到新原件？','Switch sources?')
          : restoring
              ? t('恢复本机草稿？','Restore the local draft?')
              : t('工作流有未保存的更改','Unsaved workflow changes')),
      content: Text([
        if (restoring)
          t('恢复草稿会放弃当前编辑。','Restoring replaces current edits.')
        else if (importing)
          t('导入成功后会新建流程。','A successful import starts a new workflow.')
        else
          t('离开前请选择如何处理当前编辑。','Choose what to do with these edits before leaving.'),
        if (canSave)
          t('草稿只保存在本机，包含节点参数、排版与画布位置。','Drafts stay on this computer and include node settings, layout and canvas positions.')
        else if (!restoring)
          t('保存为模板后可以继续使用。','Save as a template to reuse the settings.'),
        if (canSave && replace) t('此原件已有一份本机草稿，保留当前编辑会覆盖它。','Keeping these edits replaces the previous local draft for this source.'),
        t('已保存的模板和任务不受影响。','Saved templates and tasks stay unchanged.')
      ].join(english?' ':'')),
      actions: [
        TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: Text(importing ? t('返回编辑','Back to editor') : t('继续编辑','Keep editing'))),
        TextButton(
            onPressed: () => Navigator.pop(ctx, _WorkflowChoice.discard),
            child: Text(importing
                ? t('继续导入','Continue import')
                : restoring
                    ? t('放弃更改并恢复','Discard edits and restore')
                    : t('放弃更改','Discard edits'))),
        if (canSave)
          FilledButton(
              onPressed: () => Navigator.pop(ctx, _WorkflowChoice.keep),
              child: Text(replace
                  ? t('替换本机草稿','Replace draft')
                  : importing
                      ? t('保留草稿并导入','Keep draft and import')
                      : t('保留草稿','Keep draft'))),
      ],
    ),
  );
}
