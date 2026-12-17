import 'dart:async';

import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/theme_preference.dart';
import 'package:flutter_test/flutter_test.dart';

class ThemeApi extends Api {
  ThemeApi() : super('http://localhost');
  String stored = 'light';
  bool failNext = false;
  final calls = <String>[];
  Completer<void>? delay;

  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> payload) async {
    expect(path, '/api/theme');
    expect(payload.keys, ['theme']);
    calls.add(payload['theme']);
    if (failNext) {
      failNext = false;
      throw ApiError('read only');
    }
    await delay?.future;
    stored = payload['theme'];
    return {'theme': stored};
  }
}

void main() {
  test('restore does not write, both directions survive restart', () async {
    final api = ThemeApi();
    final changes = <bool>[];
    final t = ThemePreference();
    expect(t.restore(null), false);
    expect(api.calls, isEmpty);
    expect(await t.toggle(api, changes.add), true);
    final second = ThemePreference();
    expect(second.restore(api.stored), true);
    expect(await second.toggle(api, changes.add), true);
    expect(ThemePreference().restore(api.stored), false);
    expect(changes, [true, false]);
    expect(api.calls, ['dark', 'light']);
  });
  test('a delayed write cannot win over a newer selection', () async {
    final api = ThemeApi()..delay = Completer<void>();
    final changes = <bool>[];
    final t = ThemePreference();
    final first = t.toggle(api, changes.add);
    await Future<void>.delayed(Duration.zero);
    expect(api.calls, ['dark']);
    final second = t.toggle(api, changes.add);
    expect(changes, [true, false]);
    expect(api.calls, ['dark']);
    api.delay!.complete();
    await Future.wait([first, second]);
    expect(api.calls, ['dark', 'light']);
    expect(api.stored, 'light');
  });
  test(
      'failure is visible without losing local contrast or blocking later saves',
      () async {
    final api = ThemeApi()..failNext = true;
    final changes = <bool>[];
    final t = ThemePreference();
    expect(await t.toggle(api, changes.add), false);
    expect(changes, [true]);
    expect(api.stored, 'light');
    expect(await t.toggle(api, changes.add), true);
    expect(changes, [true, false]);
  });
}
