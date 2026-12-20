/// Related archives in both directions. The service additionally checks every
/// branch with the same model digest, including renamed and re-encoded spectra.
Iterable<Map> calibrationAssignments(
    String operation, Map parent, List history) sync* {
  final records = <String, Map>{
    for (final r in history.whereType<Map>())
      if (r['operation'] == operation) r['id'] as String: r,
    parent['id'] as String: parent,
  };
  final edges = <String, List<String>>{};
  for (final entry in records.entries) {
    final source = entry.value['params']?['source_result'];
    if (source is String) {
      (edges[source] ??= []).add(entry.key);
      (edges[entry.key] ??= []).add(source);
    }
  }
  final pending = <String>[parent['id']];
  final visited = <String>{};
  while (pending.isNotEmpty) {
    final key = pending.removeLast();
    if (!visited.add(key)) continue;
    pending.addAll(edges[key] ?? const []);
    for (final row in records[key]?['params']?['samples'] ?? const []) {
      yield row as Map;
    }
  }
}
