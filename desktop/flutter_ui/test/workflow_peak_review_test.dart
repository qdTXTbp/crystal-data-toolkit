import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/workflows.dart';
import 'package:crystal_ui/ui/workflow_groups.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'workflows_test.dart' show FlowApi;
import 'workflow_groups_test.dart' show GroupApi;

const pending = {
  'version': 2,
  'token': 'bound-peak-result',
  'channel': 0,
  'limit': 1,
  'axis': 'cm⁻¹',
  'omitted': 0,
  'warnings': ['请检查平顶'],
  'lo': 10,
  'hi': 90,
  'share_width': true,
  'rows': [
    {'peak_id': 1, 'x': 25, 'prominence': 3, 'fwhm': 4, 'reason': ''},
    {'peak_id': 2, 'x': 44, 'prominence': 7, 'fwhm': null, 'reason': '半高宽缺失'},
    {'peak_id': 3, 'x': 68, 'prominence': 1, 'fwhm': 2, 'reason': ''}
  ]
};

class ReviewApi extends FlowApi {
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    final step = body['action'] == 'step';
    if (step &&
        done.containsKey('peaks') &&
        !done.containsKey('fit') &&
        body['peak_selection'] == null) {
      calls.add(body);
      return {
        'id': 'run',
        'revision': calls.length,
        'state': {'done': done, 'reviewed': true, 'peak_review': pending}
      };
    }
    return super.postJson(path, body);
  }
}

class GroupReviewApi extends GroupApi {
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (body['action'] == 'peak_candidates') {
      calls.add(body);
      return pending;
    }
    final result = await super.postJson(path, body);
    if (body['action'] == 'start') {
      result['items']
          [0] = {...row(0, step: 1, review: true), 'needs_peaks': true};
    }
    return result;
  }
}

void main() {
  Future<void> launch(WidgetTester tester, Widget child) async {
    await tester.binding.setSurfaceSize(const Size(1350, 1120));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    await tester.pumpWidget(MaterialApp(
        theme: buildTheme(Tok.light, Brightness.light),
        home: Scaffold(body: child)));
    await tester.pumpAndSettle();
  }

  Future<void> tap(WidgetTester t, String text) async {
    final f = find.text(text).first;
    await t.ensureVisible(f);
    await t.tap(f);
    await t.pumpAndSettle();
  }

  Future<void> choose(WidgetTester t) async {
    // The archived reason retains the prior wording.
    expect(find.text('半高全宽缺失'), findsOneWidget);
    expect(find.text('半高宽缺失'), findsNothing);
    expect(
        t
            .widget<CheckboxListTile>(find.byKey(const ValueKey('peak-2')))
            .onChanged,
        isNull);
    expect(
        t
            .widget<FilledButton>(find.widgetWithText(FilledButton, '确认并拟合'))
            .onPressed,
        isNull);
    await t.tap(find.byKey(const ValueKey('peak-1')));
    await t.pumpAndSettle();
    expect(
        t
            .widget<CheckboxListTile>(find.byKey(const ValueKey('peak-3')))
            .onChanged,
        isNull);
    await tap(t, '确认并拟合');
  }

  testWidgets(
      'review stops playback, retains explicit picks and protects template',
      (t) async {
    final api = ReviewApi();
    expect(workflowEdge('peaks', 'fit'), isTrue);
    expect(workflowEdge('fit', 'peaks'), isFalse);
    await launch(
        t,
        WorkflowDialog(api: api, project: 'p', assets: const [
          {
            'id': 'a',
            'name': 'synthetic.csv',
            'kind': 'raman',
            'metadata': {
              'channels': ['y']
            }
          }
        ]));
    await t.enterText(find.byType(TextField).first, '人工复核');
    await t.pumpAndSettle();
    await tap(t, '峰型拟合');
    await tap(t, '接在寻峰后');
    await tap(t, '保存模板');
    expect(api.flow!['spec']['nodes'].last['from'], 'peaks');
    await tap(t, '运行全部');
    await tap(t, '确认复核并继续');
    expect(api.done.containsKey('fit'), isFalse);
    await tap(t, '复核峰表并拟合');
    await tap(t, '稍后复核');
    expect(api.done.containsKey('fit'), isFalse);
    await tap(t, '复核峰表并拟合');
    await choose(t);
    expect(api.calls.last['peak_selection'], {
      'token': pending['token'],
      'ids': [1]
    });
    expect(api.flow!['spec']['nodes'].last['options'], isEmpty);
    expect(api.done.containsKey('fit'), isTrue);
  });

  testWidgets('multi sample review submits selection for that item only',
      (t) async {
    final api = GroupReviewApi();
    await launch(
        t,
        WorkflowGroupsDialog(
            api: api, project: 'p0', anchor: 'a0', flow: api.flow));
    await tap(t, '选中可用项');
    await tap(t, '建立任务');
    await tap(t, '复核此样品峰表并拟合');
    await choose(t);
    expect(api.calls.last['run'], 'r0');
    expect(api.calls.last['peak_selection'], {
      'token': pending['token'],
      'ids': [1]
    });
  });
}
