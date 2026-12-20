import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/joint_fit.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

Map<String, dynamic> _segment(String id, int lo, int hi) => {
      'id': id,
      'project': 'p',
      'asset': 's',
      'name': 'a.csv',
      'sample': 'S',
      'channel': 0,
      'shape': 'gaussian',
      'lo': lo,
      'hi': hi,
      'version': 1,
    };

class _Api extends Api {
  _Api() : super('http://localhost');
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    expect(path, '/api/desktop/spectroscopy/fits');
    expect(body, {'project': 'p', 'asset': 's'});
    return {
      'items': [
        _segment('second', 30, 40),
        _segment('touch', 20, 22),
        _segment('first', 10, 20),
      ]
    };
  }
}

void main() {
  testWidgets('a second fit can be added without losing the first one',
      (t) async {
    await t.binding.setSurfaceSize(const Size(1150, 1020));
    addTearDown(() => t.binding.setSurfaceSize(null));
    int opened = 0;
    await t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: JointFitDialog(
      api: _Api(),
      record: const {
        'operation': 'fit',
        'project': 'p',
        'asset': 's',
        'id': 'first',
        'params': {}
      },
      catalog: [_segment('first', 10, 20)],
      openFit: () async {
        opened++;
      },
    ))));
    await t.tap(find.text('补做下一段分峰拟合'));
    await t.pumpAndSettle();
    expect(opened, 1);
    expect(find.textContaining('刷新并勾选'), findsOneWidget);
    await t.tap(find.text('刷新可选区段'));
    await t.pumpAndSettle();
    CheckboxListTile tile(String id) => t.widget(find.byKey(ValueKey(id)));
    expect(tile('first').value, true);
    expect(tile('first').onChanged, isNull);
    expect(tile('touch').onChanged, isNull);
    await t.tap(find.byKey(const ValueKey('second')));
    await t.pumpAndSettle();
    expect(tile('second').value, true);
    expect(
        t
            .widget<FilledButton>(find.widgetWithText(FilledButton, '联合拟合并保存'))
            .onPressed,
        isNotNull);
  });
}
