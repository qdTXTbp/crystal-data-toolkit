import 'research_labels.dart';

/// The first occurrence retains its historic operation name. A copy always
/// keeps its suffix, including after removing another copy or moving a card.
String workflowNodeId(Map node) => (node['id'] ?? node['op']) as String;

final _copyPattern = RegExp(r'^([a-z][a-z0-9_]*?)__([2-9]|[1-9][0-9]{1,4})$');

String workflowMethod(String nodeId) {
  final match = _copyPattern.firstMatch(nodeId);
  if (match != null && !const {'source', 'quality'}.contains(match[1])) {
    return match[1]!;
  }
  return nodeId;
}

int workflowOrdinal(String key) =>
    int.tryParse(_copyPattern.firstMatch(key)?[2] ?? '') ?? 1;

String workflowNodeLabel(String key, Map<String,String> names) {
  final op = workflowMethod(key);
  return op == key
      ? names[op] ?? op
      : (names[op] ?? op) + ' · ' + workflowOrdinal(key).toString();
}

List<String> workflowMethodsFor(Map asset, List<String> ordinary) {
  final kind = asset['kind'];
  final rawTable = kind == 'table' && asset['metadata']?['sheet'] == null;
  final research = researchTemplates.where((op) =>
      (op == 'adp_table' ? 'structure' : 'table') == kind).toList()..sort();
  return [if (!rawTable) ...ordinary,...research];
}

List<String> orderedWorkflowCards(List<String> methods, Iterable<String> active) {
  final byMethod = <String,List<String>>{};
  for (final id in active) {
    final op = workflowMethod(id);
    if (op != id) (byMethod[op] ??= []).add(id);
  }
  for (final ids in byMethod.values) {
    ids.sort((a,b)=>workflowOrdinal(a).compareTo(workflowOrdinal(b)));
  }
  return [for (final op in methods) ...[op, ...?byMethod[op]]];
}

Map workflowNodeForCompare(Map node) =>
    {'op':node['op'],'from':node['from'],'options':node['options']};
