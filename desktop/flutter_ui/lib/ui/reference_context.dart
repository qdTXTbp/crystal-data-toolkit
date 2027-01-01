part of 'reference_desk.dart';

/// Ephemeral and local to a workspace window. Never store source paths,
/// download handles, authorization decisions, search results or browser state.
class ReferenceViews {
  final _views = <Object, ReferenceView>{};

  ReferenceView open(Object objectId, {
    Map? asset,
    String? unit,
    double? cursor,
  }) {
    final view = _views.remove(objectId) ?? ReferenceView();
    if (_views.length >= 20) _views.remove(_views.keys.first);
    _views[objectId] = view;
    view.raman = asset?['kind'] == 'raman' && unit == 'cm⁻¹' &&
        cursor != null && cursor.isFinite && cursor >= 0 && cursor < 1e8
        ? cursor : null;
    view.publicTerm = _identifier(asset);
    return view;
  }

  // Only explicitly labelled public identifiers or a structure's declared
  // composition are candidates. The operator still reviews the search word.
  static String _identifier(Map? asset) {
    if (asset == null) return '';
    final meta = asset['metadata'];
    final name = asset['name']?.toString() ?? '';
    final identifiers = <String>{};
    final tagged = RegExp(
      r'(?:^|[^a-zA-Z0-9])(?:RRUFF(?:ID)?[ _:-]*([RX][0-9]{6}(?:-[0-9]+)?)|AMCSD[ _:-]*([0-9]{7}))(?![a-zA-Z0-9-])',
      caseSensitive: false);
    for (final match in tagged.allMatches(name)) {
      identifiers.add((match[1] ?? match[2]!).toUpperCase());
    }
    for (final match in RegExp(r'__([RX][0-9]{6}(?:-[0-9]+)?)__', caseSensitive:false).allMatches(name)) {
      identifiers.add(match[1]!.toUpperCase());
    }
    if (meta is Map) {
      for (final key in ['rruff_id', 'RRUFFID', 'amcsd_id']) {
        final term = meta[key]?.toString().trim().toUpperCase();
        if (term != null && RegExp(r'^(?:[RX][0-9]{6}(?:-[0-9]+)?|[0-9]{7})$').hasMatch(term)) {
          identifiers.add(term);
        }
      }
    }
    if (identifiers.isNotEmpty) return identifiers.length == 1 ? identifiers.single : '';
    if (asset['kind'] == 'structure' && meta is Map) {
      final v = meta['formula_sum'];
      if (v is String && v.length <= 100 &&
          RegExp(r'^(?:[A-Z][a-z]?[0-9]*(?:\.[0-9]+)? *)+$').hasMatch(v.trim())) {
        return v.replaceAll(' ', '');
      }
    }
    return '';
  }
}

class ReferenceView {
  String publicTerm = '', tab = 'discover';
  double? raman;
  final _pages = <String, ({String scope, String query, String group, Map<String,num> filters})>{};

  void _capture(String active, Map<String,_Page> pages) {
    tab = active;
    for (final entry in pages.entries) {
      final p = entry.value;
      _pages[entry.key] = (scope:p.scope, query:p.query, group:p.group, filters:Map.of(p.filters));
    }
  }

  void _restore(Map<String,_Page> pages) {
    if (_pages.isEmpty) {
      // An offline hint for the first explicit search, never a network call.
      pages['sources']!.query = publicTerm;
      return;
    }
    for (final entry in _pages.entries) {
      final p = pages[entry.key];
      if (p == null) continue;
      final saved = entry.value;
      p.scope = saved.scope;
      p.query = saved.query;
      p.group = saved.group;
      p.filters = Map.of(saved.filters);
      if (entry.key == 'sources') p.started = true;
    }
  }
}
