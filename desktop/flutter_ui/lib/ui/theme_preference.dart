import '../api.dart';

/// Theme selection is immediate. Serialize writes so that late completions
/// cannot restore a previous choice after rapid menu or keyboard toggles.
class ThemePreference {
  bool _dark = false;
  Future<bool> _last = Future.value(true);
  int _generation = 0;

  bool restore(Object? stored) {
    ++_generation;
    _dark = stored == 'dark';
    return _dark;
  }

  Future<bool> toggle(Api api, void Function(bool) apply) {
    _dark = !_dark;
    apply(_dark);
    final name = _dark ? 'dark' : 'light';
    final current = ++_generation;
    return _last = _last.then((_) async {
      if (current != _generation) return true;
      try {
        final saved = await api.postJson('/api/theme', {'theme': name});
        return current != _generation || saved is Map && saved['theme'] == name;
      } on Exception {
        return current != _generation;
      }
    });
  }
}
