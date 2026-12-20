import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/absorption_bands.dart';
import 'package:crystal_ui/ui/colorimetry.dart';
import 'package:crystal_ui/ui/crystal_sync.dart';
import 'package:crystal_ui/ui/lattice.dart';
import 'package:crystal_ui/ui/peak_review.dart';
import 'package:crystal_ui/ui/preprocessing.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'crystal_camera_test.dart' show sample;
import 'lattice_test.dart' show LatticeApi;
import 'preprocessing_test.dart' show PrepApi;

class _Api extends Api {
  _Api() : super('http://localhost');
  @override
  Future<dynamic> postJson(String path, Map<String, dynamic> body) async {
    if (path == colorPath) {
      return {
        'params': {...body['options'], 'references': []},
        'data': {
          'summary': '透射测量',
          'warnings': [],
          'rows': [
            {'对象': '参比白', 'Y': 100.0},
            {'对象': '样品', 'Y': 50.0, 'L*': 76.069, 'a*': 0, 'b*': 0}
          ]
        }
      };
    }
    expect(path, bandPath);
    return {
      'params': body['options'],
      'data': {
        'summary': '两组积分',
        'warnings': [],
        'windows': [
          {'lo': 400, 'hi': 420, 'label': '左'},
          {'lo': 440, 'hi': 460, 'label': '右'},
        ],
        'rows': [
          {'窗口': '左', '积分面积 (A · nm)': 2.0},
          {'窗口': '右', '积分面积 (A · nm)': 5.0},
        ]
      }
    };
  }
}

Future<void> _open(WidgetTester t, Widget w) async {
  await t.binding.setSurfaceSize(const Size(1300, 1100));
  addTearDown(() => t.binding.setSurfaceSize(null));
  await t.pumpWidget(MaterialApp(home: Scaffold(body: w)));
  await t.pumpAndSettle();
}

Future<void> _tap(WidgetTester t, String name) async {
  final f = find.text(name).last;
  await t.ensureVisible(f);
  await t.pumpAndSettle();
  await t.tap(f);
  await t.pumpAndSettle();
}

void main() {
  testWidgets(
      'invalid direction keeps the crystal, pasted minus and Y rotation are accepted',
      (t) async {
    Map? request;
    await _open(
        t,
        CrystalSync(
            data: sample(1),
            reload: (v) async {
              request = v;
              return {
                'data':
                    sample(1, camera: v['camera'], direction: v['direction'])
              };
            }));
    await _tap(t, '晶向与角度');
    await t.enterText(find.byType(TextFormField).first, '000');
    await _tap(t, '应用视角');
    expect(request, isNull);
    expect(find.text('请输入三个有效指数。'), findsOneWidget);
    await t.enterText(find.byType(TextFormField).first, '[1 −1 0]');
    await t.enterText(find.byType(TextFormField).at(1), '30');
    await _tap(t, '应用视角');
    expect(request!['direction'], '1 -1 0');
    expect(request!['camera']['yaw'], 30);
    expect(find.textContaining('Y 30.0°'), findsOneWidget);
  });

  testWidgets('lattice changes remove old volume and copy action', (t) async {
    await _open(t, LatticeDialog(api: LatticeApi()));
    await _tap(t, '计算');
    expect(find.text('复制参数与结果'), findsOneWidget);
    await t.enterText(find.byType(TextFormField).first, '0');
    await t.pumpAndSettle();
    expect(find.text('复制参数与结果'), findsNothing);
    expect(find.text('result'), findsNothing);
    expect(find.textContaining('参数已变更'), findsOneWidget);
    expect(
        t
            .widget<FilledButton>(find.widgetWithText(FilledButton, '计算'))
            .onPressed,
        isNull);
  });

  testWidgets('SG comparison requires an odd window and discards old plot',
      (t) async {
    final api = PrepApi();
    await _open(
        t,
        PreprocessDialog(api: api, project: 'p', asset: const {
          'id': 'a',
          'kind': 'ir',
          'metadata': {
            'channels': ['A']
          }
        }, previous: const {
          'compare': 'sg'
        }));
    await _tap(t, '预览处理');
    expect(find.text('11 个测点'), findsOneWidget);
    final field = find.byKey(const ValueKey('window'));
    await t.enterText(field, '6');
    await t.pumpAndSettle();
    expect(find.textContaining('请输入 5–101 的奇数'), findsOneWidget);
    expect(find.text('11 个测点'), findsNothing);
    expect(
        t
            .widget<OutlinedButton>(find.widgetWithText(OutlinedButton, '预览处理'))
            .onPressed,
        isNull);
    await t.enterText(field, '7');
    await _tap(t, '预览处理');
    expect(api.calls, 2);
    expect(api.last!['window'], 7);
  });

  testWidgets(
      'sample and white are labeled by identity, changing path invalidates preview',
      (t) async {
    await _open(
        t,
        ColorimetryDialog(api: _Api(), project: 'p', asset: const {
          'id': 'a',
          'name': 't',
          'metadata': {
            'channels': ['A'],
            'range': [360, 830]
          }
        }, previous: const {
          'params': {
            'illuminant': 'D65',
            'observer': '2',
            'unit': 'percent',
            'path_mm': 1,
            'channel': 0,
            'range': 'full'
          }
        }));
    await _tap(t, '已核对波长、透过率与参比条件，已排除发光贡献');
    await _tap(t, '预览色度');
    expect(find.textContaining('样品 Y = 50'), findsOneWidget);
    expect(find.textContaining('白点 Yₙ = 100'), findsOneWidget);
    expect(find.textContaining('Lab · 光源 D65'), findsOneWidget);
    await t.enterText(find.byType(TextFormField).first, '2');
    await t.pumpAndSettle();
    expect(find.textContaining('样品 Y = 50'), findsNothing);
    expect(
        t
            .widget<FilledButton>(find.widgetWithText(FilledButton, '归档色度'))
            .onPressed,
        isNull);
  });

  testWidgets(
      'select an area row to inspect its interval, adding a window invalidates it',
      (t) async {
    await _open(
        t,
        AbsorptionBandDialog(api: _Api(), project: 'p', record: {
          'id': 'x',
          'asset': 'a',
          'params': {'unit': 'percent'},
          'data': {
            'axis': '波长 (nm)',
            'rows': [
              for (int x = 400; x <= 500; x += 5)
                {'x': x, 'absorbance': x % 20 / 20}
            ]
          }
        }));
    await _tap(t, '预览吸收带');
    await _tap(t, '右');
    expect(t.widget<FitSourcePlot>(find.byType(FitSourcePlot)).window,
        (440.0, 460.0));
    expect(find.textContaining('下限 440 nm　上限 460 nm'), findsOneWidget);
    await _tap(t, '添加指定窗口');
    expect(find.byType(FitSourcePlot), findsNothing);
    expect(
        t
            .widget<FilledButton>(find.widgetWithText(FilledButton, '归档结果'))
            .onPressed,
        isNull);
  });
}
