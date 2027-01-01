import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/main.dart' show HomePage;
import 'package:crystal_ui/theme.dart';
import 'package:crystal_ui/ui/mcp_link.dart' show McpLocalOnly;
import 'package:crystal_ui/ui/reference_desk.dart';
import 'package:crystal_ui/ui/studio_intake.dart' show DropReview;
import 'package:flutter/gestures.dart' show PointerDeviceKind;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart' show LogicalKeyboardKey,MethodChannel,MethodCall,Uint8List;
import 'package:flutter_test/flutter_test.dart';
import 'research_home_test.dart' show BootApi;

typedef _Map = Map<String, dynamic>;

const _mp = 'materials_project';
const _id = 'mp-523';
const _path = r'F:\合成\教学晶胞.CIF';
final _original = 'a' * 64;
// SHA-256 of the two equally sized synthetic CIFs written by _Shell.
const _derived =
    '588a3b8121ccfaea8b2de743c0f3125021464d3ace37b744dd5c9e451acef4d5';
const _swapped =
    '62a1f544075d6c59ad9cd70f489fdba0481591cd5323368c6a05edd01d58e810';
_Map get _jsonChoice =>
    {'format': 'json', 'size': 610, 'sha256': _original, 'derived': false};
_Map get _cifChoice =>
    {'format': 'cif', 'size': 290, 'sha256': _derived, 'derived': true};
const _sources = [
  ('cod', 'COD', 'cod', 'www.crystallography.net/cod/'),
  (_mp, 'Materials Project', 'optimade', 'materialsproject.org/'),
  ('oqmd', 'OQMD', 'optimade', 'oqmd.org/'),
  ('nomad', 'NOMAD', 'optimade', 'nomad-lab.eu/'),
  ('aflow', 'AFLOW', 'optimade', 'aflow.org/'),
  ('amcsd', 'AMCSD', 'reader', 'www.rruff.net/amcsd/'),
  ('heas', 'HEAS 材料数据库', 'heas', 'heas.labs.gt.ac.cn/'),
  ('nimrf', '国家岩矿化石标本资源库', 'reader', 'bm.cugb.edu.cn/nimrf/'),
  ('cugb_gem', '珠宝玉石资源库', 'reader', 'cugbzb.nimrf.net.cn/gemstone-portal'),
  ('jogg', '宝石和宝石学杂志', 'reader', 'jogg.cug.edu.cn/cn/to_advance_search'),
  (
    'refractiveindex',
    'RefractiveIndex.INFO',
    'optics',
    'refractiveindex.info/'
  ),
];

_Map _copy(_Map map) => jsonDecode(jsonEncode(map)) as _Map;

// No HTTP client or native picker. Requests and responses are separate wire
// snapshots so a UI mutation cannot silently update this simulated library.
class _Library implements Api {
  final calls = <_Map>[];
  final bookmarks = <String, _Map>{};
  final unexpected = <String>[];
  final previews = <_Map>[];
  final receipts = <_Map>[];
  Completer<_Map>? slow;
  final providers = <String, FutureOr<_Map> Function()>{};
  final gates = <String>{};
  ReferenceExit? result;
  bool closed = false;
  bool cancelSave = false;
  bool severalRecords = false;
  bool longSource = false;

  List<_Map> sent(String action) =>
      calls.where((item) => item['action'] == action).toList();

  @override
  dynamic noSuchMethod(Invocation invocation) {
    unexpected.add(invocation.memberName.toString());
    throw StateError('Unexpected transport operation');
  }

  _Map card(String key, String title, {bool online = false}) => {
        'source': online ? _mp : 'cod',
        'kind': online ? 'online' : 'lesson',
        'id': online ? _id : key,
        'key': key,
        'title': title,
        'summary': online ? 'NaSi · 2' : '用合成晶胞检查位点和占位率，打开卡片查看练习。',
        'fields': online
            ? {'最简化学式': 'NaSi', '位点数': '2'}
            : {'试一试': '算出晶胞体积', '要点': '先确认长度单位为 Å。'},
        'format': online ? 'json' : '',
        'url': online
            ? 'https://optimade.materialsproject.org/v1/structures/$_id'
            : 'https://www.crystallography.net/cod/',
        'saved': bookmarks.containsKey(key)
      };

  _Map answer(String source, String key,
      {String? title,
      String format = 'cif',
      bool cached = false,
      bool stale = false}) {
    final domain = _sources.firstWhere((s) => s.$1 == source).$4;
    final formula = key.startsWith('agm') ? 'SiO2' : 'NaSi';
    return {
      'source': source,
      'checkedAt': '2026-12-28T08:45:00+00:00',
      'transport': domain.split('/').first,
      if (cached) 'cached': true,
      if (stale) 'stale': true,
      'items': [
        {
          ...card(key, title ?? '教学结构 $key', online: true),
          'id': key,
          'source': source,
          'format': format,
          'url': 'https://$domain$key',
          if (source == 'heas') ...{
            'title': '$formula · $key',
            'summary':
                '${key.startsWith('agm') ? 'Alexandria' : 'Materials Project'} · 计算结构 · HEAS',
            'url': 'https://heas.labs.gt.ac.cn/cn/query',
            'fields': {
              '化学式': formula,
              '原数据库':
                  key.startsWith('agm') ? 'Alexandria' : 'Materials Project',
              '记录编号': key,
              '结构类型': '计算结构',
              '获取平台': 'HEAS',
              '引用与许可': 'https://heas.labs.gt.ac.cn/cn/document/legal'
            },
          },
        }
      ]
    };
  }

  _Map _feed(_Map body) {
    final scope = body['scope'];
    final offset = body['offset'] as int, limit = body['limit'] as int;
    final total = scope == 'learn' ? 24 : 4;
    final items = body['query'] == '未找到'
        ? <_Map>[]
        : switch (scope) {
            'saved' => bookmarks.values.toList(),
            'mineral' when body['query'] == 'NaSi' => [
                <String, dynamic>{
                  ...card('mineral-local', '本机合成矿物 · NaSi'),
                  'kind': 'mineral',
                  'source': 'mineral',
                  'url': '',
                }
              ],
            'learn' || 'discover' => [
                for (var i = offset; i < offset + limit && i < total; i++)
                  card('$scope-$i', '练习 $i · 显式晶胞')
              ],
            _ => <_Map>[],
          };
    return _copy({
      'items': items,
      'next':
          scope == 'learn' && offset + limit < total ? offset + limit : null,
    });
  }

  @override
  Future<dynamic> postJson(String path, _Map body) async {
    if (path != '/api/desktop/references') {
      unexpected.add(path);
      throw ApiError('Unexpected endpoint');
    }
    calls.add(_copy(body));
    if (gates.contains(body['action'])) {
      return <String,dynamic>{'source':_mp,'gate':<String,dynamic>{
        'operation':body['action'],'source':_mp,'ticket':'c'*48,
        'host':'optimade.materialsproject.org',
        'url':'https://optimade.materialsproject.org/v1/structures/mp-523','status':401}};
    }
    if (body['action']=='resume') {
      if (body['cancel']==true) return <String,dynamic>{'cancelled':true};
      expect(body['ticket'],'c'*48);
      expect(body['source'],_mp);
      if(body['operation']=='website') {
        expect(body['size'],290);
        return <String,dynamic>{
          'website':true,'source':_mp,'id':_id,'format':'cif','filename':'$_id.cif',
          'transport':'materialsproject.org','handle':'b'*32,
          'details':<String,dynamic>{'formula':'NaSi','spaceGroup':'P 1','cell':[2,3,4,90,90,90]},
          'choices':[<String,dynamic>{..._cifChoice,'derived':false}]
        };
      }
      expect(body['data'],base64Encode(utf8.encode('{"data":[]}')));
      body={...body,'action':body['operation']};
    }
    switch (body['action']) {
      case 'reader':
        return <String,dynamic>{'url':'https://materialsproject.org/'};
      case 'website':
        if(body['discard']==true)return <String,dynamic>{'discarded':true};
        return <String,dynamic>{'ticket':'c'*48,'handle':'b'*32,'stage':'fixture.part','maximum':8388608};
      case 'catalog':
        return <String, dynamic>{
          'topics': 4,
          'mineralCount': 16,
          'sources': [
            for (final s in _sources)
              <String, dynamic>{
                'id': s.$1,
                'title': s.$2,
                'mode': s.$3,
                'url': 'https://' + s.$4,
                'group': 'crystal',
                'terms': '晶体结构 CIF',
                'access': s.$1==_mp?'partial':'site',
                'hosts':[s.$4.split('/').first],
                'bookmark': <String, dynamic>{
                  'kind': 'source',
                  'source': s.$1,
                  'id': s.$1,
                  'title': s.$2,
                  'key': 'source:${s.$1}',
                  'url': 'https://' + s.$4,
                  'summary': longSource
                      ? ('晶体结构 CIF。核对位点占位、晶胞和引用条件。' * 70)
                      : '晶体结构 CIF',
                  'fields': {'类型': '公开教学库'},
                  'saved': bookmarks.containsKey('source:${s.$1}')
                },
              }
          ],
        };
      case 'feed':
        return _feed(body);
      case 'mark':
        final key = body['key'] as String;
        if (body['saved'] == true) {
          bookmarks[key] = _copy(body['item'])..['saved'] = true;
        } else {
          bookmarks.remove(key);
        }
        return <String, dynamic>{
          'key': key,
          'saved': bookmarks.containsKey(key)
        };
      case 'online':
        final provider = providers[body['source']];
        if (provider != null) return provider();
        if (body['source'] == 'cod') {
          if (slow != null) return slow!.future;
          throw ApiError('教学库暂不可用');
        }
        return <String, dynamic>{
          'source': _mp,
          'items': [
            card('record', '合成晶胞 $_id', online: true),
            if (severalRecords)
              for (final n in [524, 525])
                <String, dynamic>{
                  ...card('record-$n', '合成晶胞 mp-$n', online: true),
                  'id': 'mp-$n',
                  'url':
                      'https://optimade.materialsproject.org/v1/structures/mp-$n',
                },
          ],
          'next': null,
        };
      case 'preview':
        return <String, dynamic>{
          'id': _id,
          'source': _mp,
          'handle': 'c' * 32,
          'format': 'json',
          'details': <String, dynamic>{
            'formula': 'NaSi',
            'cell': [2, 3, 4, 90, 90, 90],
            'cell_volume': 24.0,
            'nsites': 2,
            'sites': [
              {
                'label': 'Na',
                'element': 'Na',
                'occupancy': 1.0,
                'components': [
                  {'element': 'Na', 'occupancy': 1.0}
                ],
                'frac': [0, 0, 0]
              },
              {
                'label': 'Si',
                'element': 'Si',
                'occupancy': 1.0,
                'components': [
                  {'element': 'Si', 'occupancy': 1.0}
                ],
                'frac': [.25, .5, .75]
              },
            ],
            'warnings': <String>[],
          },
          'choices': [_jsonChoice, _cifChoice],
          if (previews.isNotEmpty) ...previews.removeAt(0)
        };
      case 'save':
        if (cancelSave) throw const ExportCancelled();
        final cif = body['format'] == 'cif';
        return <String, dynamic>{
          'source': _mp,
          'id': _id,
          'format': cif ? 'cif' : 'json',
          'sha256': cif ? _derived : _original,
          'size': cif ? 290 : 610,
          'path': cif ? _path : r'F:\合成\来源.json',
          if (receipts.isNotEmpty) ...receipts.removeAt(0)
        };
      default:
        unexpected.add(body['action'].toString());
        throw ApiError('Unexpected action');
    }
  }
}

Finder _key(String k) => find.byKey(Key('ref-$k'));
Finder _timeline(String tab) => find.byKey(PageStorageKey('ref-list-$tab'));

Future<void> _tap(WidgetTester t, Finder target, {bool wait = true}) async {
  expect(target, findsOneWidget);
  await t.ensureVisible(target);
  await t.pump();
  expect(target.hitTestable(), findsOneWidget,
      reason: 'Not reachable: $target');
  await t.tap(target);
  if (wait) {
    await t.pumpAndSettle();
  } else {
    await t.pump();
    await t.pump(const Duration(milliseconds: 450));
  }
}

Future<void> _press(WidgetTester t, String key, {bool wait = true}) =>
    _tap(t, _key(key), wait: wait);

Future<_Library> _open(WidgetTester t,
    {Size size = const Size(1330, 800),
    ReferenceView? view,
    bool dark = false,
    bool english = false,
    double scale = 1,
    bool longSource = false}) async {
  final api = _Library()..longSource = longSource;
  await t.binding.setSurfaceSize(size);
  addTearDown(() async {
    await t.pumpWidget(const SizedBox.shrink());
    await t.pump();
    await t.binding.setSurfaceSize(null);
    expect(api.unexpected, isEmpty);
    expect(McpLocalOnly.active, isFalse);
  });
  await t.pumpWidget(MaterialApp(
      builder: (context, child) => MediaQuery(
          data: MediaQuery.of(context)
              .copyWith(size: size, textScaler: TextScaler.linear(scale)),
          child: child!),
      theme: buildTheme(dark ? Tok.dark : Tok.light,
          dark ? Brightness.dark : Brightness.light),
      home: Scaffold(
          body: Builder(
              builder: (context) => TextButton(
                  onPressed: () async {
                    api.result =
                        await showReferenceDesk(context, api, english: english, view: view);
                    api.closed = true;
                  },
                  child: const Text('打开数据库'))))));
  await _tap(t, find.text('打开数据库'));
  expect(find.byType(ReferenceDesk), findsOneWidget);
  expect(api.calls.map((r) => r['action']), ['catalog', 'feed']);
  return api;
}

Future<void> _choose(WidgetTester t, _Library api, {bool both = true}) async {
  await _press(t, 'tab-sources');
  await t.enterText(_key('query'), 'NaSi');
  await t.pumpAndSettle();
  await _press(t, 'pick');
  final input = find.byKey(const Key('source-keyword'));
  if (both) {
    await t.enterText(input, 'cod');
    await t.pumpAndSettle();
    await _press(t, 'pick-cod');
  }
  await t.enterText(input, 'materials');
  await t.pumpAndSettle();
  await _press(t, 'pick-$_mp');
  expect(find.text(both ? '选用 2 个库' : '选用 1 个库'), findsOneWidget);
  await _press(t, 'pick-confirm');
  expect(McpLocalOnly.active, isTrue);
  expect(find.text('核对联网检索'), findsOneWidget);
  if (both)
    expect(find.textContaining('www.crystallography.net'), findsOneWidget);
  expect(find.textContaining('optimade.materialsproject.org'), findsOneWidget);
  expect(api.sent('online'), isEmpty);
}

Future<void> _lookup(WidgetTester t, _Library api) async {
  await _choose(t, api, both: false);
  await _press(t, 'allow-network');
  expect(api.sent('online').single, {
    'action': 'online',
    'source': _mp,
    'query': 'NaSi',
    'limit': 18,
    'interactive': true,
    'confirm': true
  });
  expect(_key('story-record'), findsOneWidget);
}

Future<void> _browse(WidgetTester t, _Library api,
    {bool cancel = false}) async {
  final before = api.sent('preview').length;
  await _press(t, 'story-record');
  await _press(t, 'get');
  expect(find.text('发送记录编号'), findsOneWidget);
  expect(find.text(_id), findsOneWidget);
  expect(McpLocalOnly.active, isTrue);
  expect(api.sent('preview'), hasLength(before));
  // The protected network prompt must finish its exit transition before
  // loading. A completed record review has no indeterminate activity.
  await _press(t, cancel ? 'cancel-network' : 'allow-network');
  expect(McpLocalOnly.active, isFalse);
  if (cancel) {
    expect(api.sent('preview'), hasLength(before));
    return;
  }
  expect(api.sent('preview').last, {
    'action': 'preview',
    'source': _mp,
    'id': _id,
    'interactive': true,
    'confirm': true,
  });
}

class _Shell extends BootApi {
  _Shell(super.directory, this.changed);
  final bool changed;
  final library = _Library();
  final inspected = <_Map>[];
  String get local => '$directory${Platform.pathSeparator}synthetic.cif';

  @override
  Future<dynamic> postJson(String path, _Map body) async {
    if (path == '/api/desktop/references') {
      final data = await library.postJson(path, body) as _Map;
      if (body['action'] == 'save' && body['format'] == 'cif') {
        // A native picker would supply this path. Only the local file type
        // check is real; the CIF service and metadata remain synthetic.
        const content = '''data_teaching
_cell_length_a 2
_cell_length_b 3
_cell_length_c 4
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
_space_group_IT_number 1
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
Na1 Na 0 0 0
Si1 Si 0.25 0.50 0.75
''';
        final file = File(local)..writeAsStringSync(content);
        if (changed)
          file.writeAsStringSync(content.replaceFirst('0.25', '0.35'));
        data['path'] = local;
      }
      return data;
    }
    if (path.endsWith('/documents/inspect')) {
      inspected.add(body);
      return <String, dynamic>{
        'name': 'synthetic.cif',
        'sha256': changed ? _swapped : _derived,
        'advice': {
          'kind': 'structure',
          'reason': 'crystal',
          'options': ['structure']
        }
      };
    }
    return super.postJson(path, body);
  }
}

Finder _insideDetail(String text) =>
    find.descendant(of: find.byType(AlertDialog), matching: find.text(text));

bool _active(WidgetTester t, String id) =>
    t.widget<IconButton>(_key(id)).onPressed != null;

void main() {
  testWidgets('A signed-in site export requires consent before fetching the original and opens a native review',(t)async {
    const channel=MethodChannel('crystal/reference-access');
    final messenger=t.binding.defaultBinaryMessenger;
    final sent=<MethodCall>[];
    var view='';
    messenger.setMockMethodCallHandler(channel,(c)async{
      sent.add(c);
      if(c.method=='create')view=c.arguments['view'];
      if(c.method=='accept')return true;
      return null;
    });
    addTearDown(()=>messenger.setMockMethodCallHandler(channel,null));
    Future<void> emit(String method,_Map args)async{
      final call=MethodCall(method,{'view':view,...args});
      unawaited(messenger.handlePlatformMessage(channel.name,channel.codec.encodeMethodCall(call),(_){}));
      await t.pump();await t.pump(const Duration(milliseconds:430));await t.pump();
    }
    final api=await _open(t);
    await _press(t,'tab-sources');
    await _press(t,'site-$_mp',wait:false);
    await t.pump(const Duration(milliseconds:400));
    expect(view,isNotEmpty);
    expect(McpLocalOnly.active,isTrue);
    expect(sent.first.arguments['provider'],_mp);
    await emit('loading',{'navigation':1,'host':'materialsproject.org'});
    await emit('loaded',{'navigation':1,'status':200,'atTarget':false});
    const offer={'size':290,'filename':'$_id.cif','host':'materialsproject.org'};
    await emit('offer',{...offer,'serial':1,'host':'example.org'});
    expect(sent.last.method,'cancel');
    expect(api.sent('website'),isEmpty);
    await emit('offer',{...offer,'serial':2});
    expect(api.sent('website'),isEmpty);
    await _tap(t,find.text('返回官网'));
    await emit('offer',{...offer,'serial':3});
    await _tap(t,find.byKey(const Key('portal-preview')),wait:false);
    expect(api.sent('website').single['name'],'$_id.cif');
    expect(sent.last.method,'accept');
    await emit('complete',{'serial':3,'received':290});
    await t.pumpAndSettle();
    expect(find.text('核对记录'),findsOneWidget);
    expect(find.text('NaSi'),findsOneWidget);
    expect(api.sent('save'),isEmpty);
    await _press(t,'save-cif');
    expect(api.sent('save').single['sha256'],_derived);
    expect(api.sent('website').last['discard'],true);
    expect(McpLocalOnly.active,isFalse);
  });
  testWidgets('Access gate consumes only the current verified source response and honors cancellation',(t)async {
    const channel=MethodChannel('crystal/reference-access');
    final messenger=t.binding.defaultBinaryMessenger;
    var view='';
    messenger.setMockMethodCallHandler(channel,(call) async {
      if(call.method=='create')view=call.arguments['view'];
      return null;
    });
    addTearDown(()=>messenger.setMockMethodCallHandler(channel,null));
    Future<void> emit(String method,int navigation,[_Map args=const {}])async {
      final call=MethodCall(method,{'view':view,'navigation':navigation,...args});
      unawaited(messenger.handlePlatformMessage(channel.name,channel.codec.encodeMethodCall(call),(_){}));
      await t.pump();await t.pump(const Duration(milliseconds:440));await t.pump();
    }
    final api=await _open(t);
    api.gates.addAll(['online','preview']);
    await _choose(t,api,both:false);
    await _press(t,'allow-network',wait:false);
    await t.pump(const Duration(milliseconds:400));
    expect(view,isNotEmpty);
    await emit('loading',1);
    await emit('loaded',1,{'status':401});
    expect(find.byKey(const Key('reference-gate-retry')),findsOneWidget);
    expect(McpLocalOnly.active,isTrue);
    await emit('loading',2);
    final content={'data':Uint8List.fromList(utf8.encode('{"data":[]}'))};
    await emit('response',1,content);
    expect(api.sent('resume'),isEmpty);
    await emit('response',2,content);
    await t.pumpAndSettle();
    expect(McpLocalOnly.active,isFalse);
    expect(_key('story-record'),findsOneWidget);
    expect(api.sent('resume').single['operation'],'online');
    await _press(t,'story-record');
    await _press(t,'get');
    await _press(t,'allow-network',wait:false);
    await t.pump(const Duration(milliseconds:400));
    await emit('loading',3);
    await emit('loaded',3,{'status':403});
    await _tap(t,find.byKey(const Key('reference-gate-cancel')));
    expect(api.sent('resume').last['cancel'],true);
    expect(api.sent('resume').last['operation'],'preview');
    expect(api.sent('save'),isEmpty);
    expect(McpLocalOnly.active,isFalse);
  });
  test('Reference hints only use unambiguous public IDs and declared Raman units', () {
    final views = ReferenceViews();
    final viewA = views.open(('a','v1'), asset: {
      'name':'private__R040081-3__Raman__514__45-000__ccw.txt', 'kind':'raman'},
      unit:'cm⁻¹', cursor:435.00491);
    final viewB = views.open(('a','v2'), asset: {
      'name':'私人编号0404005.cif', 'kind':'structure'}, unit:'nm', cursor:440);
    expect(viewA.publicTerm, 'R040081-3');
    expect(viewA.raman, 435.00491);
    expect(viewB.publicTerm, isEmpty);
    expect(viewB.raman, isNull);
    expect(views.open('c', asset:{'name':'a_AMCSD0000556_Cohen1977.cif'}).publicTerm,'0000556');
    expect(views.open('d', asset:{'name':'a_AMCSD0000556_RRUFFID_R040081.txt'}).publicTerm, isEmpty);
    expect(views.open('e', asset:{'kind':'structure','metadata':{'formula_sum':'Si O2'}}).publicTerm,'SiO2');
    expect(views.open('f', asset:{'kind':'raman'},unit:'nm',cursor:450).raman,isNull);
    expect(views.open('g', asset:{'kind':'ftir'},unit:'cm⁻¹',cursor:450).raman,isNull);
  });
  testWidgets('Local cursor filters and search text follow the document, never its network consent', (t) async {
    final views=ReferenceViews();
    final memory=views.open(('a','r1'),asset:{'kind':'raman','name':'a__R040081-3__Raman.txt'},
        cursor:453.123456,unit:'cm⁻¹');
    final api = await _open(t,view:memory);
    await _press(t, 'filter');
    expect(find.text('453.123456'), findsOneWidget);
    await _press(t, 'filter-apply');
    expect(api.sent('feed').last['filters']['peak'],453.123456);
    await _press(t, 'tab-sources');
    expect(t.widget<TextField>(_key('query')).controller!.text, 'R040081-3');
    await t.enterText(_key('query'),'Cordierite');
    await t.pumpAndSettle();
    await _press(t,'close');
    await _tap(t,find.text('打开数据库'));
    expect(t.widget<TextField>(_key('query')).controller!.text,'Cordierite');
    expect(api.sent('online'),isEmpty);
    await _press(t, 'tab-discover');
    expect(api.sent('feed').last['filters']['peak'],453.123456);
    expect(views.open(('b','r1')).raman,isNull);
    expect(api.sent('online'),isEmpty);
  });

  testWidgets(
      'Weak links: four sources on a narrow screen expose cache, rate limit, slow and live states independently',
      (t) async {
    final api = await _open(t, size: const Size(390, 580), scale: 1.5);
    final lag = Completer<_Map>();
    api.slow = lag;
    api.providers['heas'] = () => throw ApiError('请求频繁，请稍后重试。');
    api.providers['refractiveindex'] = () => api.answer(
        'refractiveindex', 'cached-index',
        format: 'yml', cached: true, stale: true);
    await _press(t, 'tab-sources');
    await t.enterText(_key('query'), 'SiO2');
    await t.pumpAndSettle();
    await _press(t, 'pick');
    const ids = ['cod', _mp, 'heas', 'refractiveindex'];
    for (final id in ids) {
      await t.enterText(find.byKey(const Key('source-keyword')), id);
      await t.pumpAndSettle();
      await _press(t, 'pick-$id');
    }
    await _press(t, 'pick-confirm');
    expect(api.sent('online'), isEmpty);
    expect(find.textContaining('HEAS 会记录 API 请求'), findsOneWidget);
    expect(find.textContaining('检索词只在本机筛选'), findsOneWidget);
    await _press(t, 'allow-network');
    expect(api.sent('online').map((q) => q['source']), ids);
    expect(_key('retry-heas'), findsOneWidget);
    expect(_key('stop-cod'), findsOneWidget);
    expect(_key('refresh-refractiveindex'), findsOneWidget);
    expect(_key('refresh-$_mp'), findsOneWidget);
    expect(_key('local-same').hitTestable(), findsOneWidget);
    expect(find.textContaining('请求频繁'), findsOneWidget);
    expect(find.textContaining('沿用缓存'), findsOneWidget);
    expect(_key('first-cod'), findsNothing);
    expect(_key('first-$_mp').hitTestable(), findsOneWidget);
    await _press(t, 'first-$_mp');
    expect(_insideDetail(_id), findsOneWidget);
    await _press(t, 'detail-close');
    await _press(t, 'selected-cod');
    await _press(t, 'all-sources');
    lag.complete(api.answer('cod', 'obsolete'));
    await t.pumpAndSettle();
    expect(_key('story-obsolete'), findsNothing);
    expect(_key('story-record'), findsNothing);
    expect(_key('select-cod'), findsOneWidget);
    expect(api.sent('online'), hasLength(4));
    expect(api.sent('preview'), isEmpty);
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Weak links: malformed refresh cannot replace previously verified results',
      (t) async {
    final api = await _open(t);
    await _lookup(t, api);
    final broken = api.answer(_mp, 'bad', format: 'json');
    final row = broken['items'].first as _Map;
    final responses = <_Map>[
      {
        ...broken,
        'items': [row, row]
      },
      {
        ...broken,
        'items': [
          row,
          <String, dynamic>{...row, 'key': 'duplicate-id'}
        ]
      },
      {
        ...broken,
        'items': [
          <String, dynamic>{...row, 'title': null}
        ]
      },
      api.answer('cod', 'bad'),
    ];
    for (final (i, result) in responses.indexed) {
      api.providers[_mp] = () => result;
      await _press(t, i == 0 ? 'refresh-$_mp' : 'retry-$_mp');
      await _press(t, 'allow-network');
      expect(find.textContaining('来源或记录编号不符'), findsOneWidget);
      expect(_key('story-record'), findsOneWidget);
      expect(_key('story-bad'), findsNothing);
    }
    expect(api.sent('online'), hasLength(5));
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Weak links: reopening a cached record asks again before refresh, and saves only the new bytes',
      (t) async {
    final api = await _open(t, size: const Size(390, 580), scale: 1.5);
    await _lookup(t, api);
    final cached = <String, dynamic>{
      'checkedAt': '2026-12-28T08:45:00+00:00',
      'cached': true,
      'transport': 'optimade.materialsproject.org',
    };
    api.previews.addAll([cached, cached]);
    final freshDigest = '4' * 64;
    api.previews.add({
      ...cached,
      'cached': false,
      'handle': '7' * 32,
      'checkedAt': '2026-12-28T09:00:00+00:00',
      'choices': [
        <String, dynamic>{..._jsonChoice, 'size': 620, 'sha256': freshDigest}
      ],
    });
    for (final cancel in [true, false]) {
      await _browse(t, api);
      expect(find.textContaining('复用预览'), findsOneWidget);
      expect(
          find.textContaining('optimade.materialsproject.org'), findsOneWidget);
      expect(find.textContaining('2026-12-28'), findsOneWidget);
      expect(_insideDetail(_original), findsOneWidget);
      final n = api.sent('preview').length;
      await _press(t, 'refresh-preview');
      expect(McpLocalOnly.active, isTrue);
      expect(find.text('发送记录编号'), findsOneWidget);
      expect(_insideDetail(_id), findsOneWidget);
      expect(find.textContaining('重新获取这条记录'), findsOneWidget);
      expect(api.sent('preview'), hasLength(n));
      if (cancel) {
        await _press(t, 'cancel-network');
        expect(api.sent('preview'), hasLength(n));
        expect(api.sent('save'), isEmpty);
      } else {
        await _press(t, 'allow-network');
      }
    }
    expect(api.sent('preview').length, 3);
    expect(api.sent('preview').last, {
      'action': 'preview', 'interactive': true,
      'source': _mp,
      'id': _id,
      'confirm': true,
      'refresh': true
    });
    expect(_key('refresh-preview'), findsNothing);
    expect(_insideDetail(_original), findsNothing);
    expect(_insideDetail(freshDigest), findsOneWidget);
    expect(_key('import-cif'), findsNothing);
    api.receipts.add({'sha256': freshDigest, 'size': 620});
    await _press(t, 'save-json');
    expect(api.sent('save').single, {
      'action': 'save',
      'source': _mp,
      'id': _id,
      'format': 'json',
      'handle': '7' * 32,
      'sha256': freshDigest
    });
    expect(api.sent('online'), hasLength(1));
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Weak links: cached HEAS CIF reports real fields, preserves source identity and supports offline reading',
      (t) async {
    final api = await _open(t);
    const id = 'agm523';
    final digest = '8' * 64;
    api.providers['heas'] = () => api.answer('heas', id, cached: true);
    await _press(t, 'tab-sources');
    await t.enterText(_key('query'), 'alex:SiO2');
    await t.pumpAndSettle();
    await _press(t, 'heas');
    await _press(t, 'allow-network');
    await _press(t, 'pin-$id');
    await _press(t, 'tab-saved');
    await _press(t, 'story-$id');
    expect(_insideDetail('Alexandria'), findsOneWidget);
    expect(_insideDetail('SiO2 · $id'), findsOneWidget);
    expect(api.sent('online'), hasLength(1));
    expect(api.sent('preview'), isEmpty);
    await _press(t, 'get');
    expect(_insideDetail(id), findsWidgets);
    expect(find.textContaining('HEAS 会记录 API 请求'), findsOneWidget);
    expect(api.sent('preview'), isEmpty);
    api.previews.add({
      'source': 'heas',
      'id': id,
      'format': 'cif',
      'handle': 'b' * 32,
      'cached': true,
      'checkedAt': '2026-12-28T08:45:00+00:00',
      'transport': 'heas.labs.gt.ac.cn',
      'details': <String, dynamic>{
        'formula': 'SiO2',
        'spaceGroup': 'P 31 2 1',
        'cell': [4.918, 4.918, 5.402, 90, 90, 120],
        'asymmetricSites': 2,
        'warnings': <String>[],
      },
      'choices': [
        <String, dynamic>{
          'format': 'cif',
          'size': 632,
          'derived': false,
          'sha256': digest
        }
      ],
    });
    await _press(t, 'allow-network');
    expect(api.sent('preview').single,
        {'action': 'preview', 'interactive': true, 'source': 'heas', 'id': id, 'confirm': true});
    expect(find.textContaining('计算结构 · 请注明 HEAS'), findsOneWidget);
    expect(find.textContaining('来源记录 CIF'), findsOneWidget);
    expect(find.textContaining('派生 CIF'), findsNothing);
    expect(_insideDetail('SiO2'), findsOneWidget);
    expect(_insideDetail('P 31 2 1'), findsOneWidget);
    expect(_insideDetail('4.918000    4.918000    5.402000'), findsOneWidget);
    expect(_insideDetail('90.00000    90.00000    120.0000'), findsOneWidget);
    expect(_insideDetail('列出的位点'), findsOneWidget);
    expect(_insideDetail(digest), findsOneWidget);
    expect(_key('refresh-preview'), findsOneWidget);
    expect(_key('save-json'), findsNothing);
    expect(_key('import-cif'), findsOneWidget);
    api.receipts
        .add({'source': 'heas', 'id': id, 'sha256': digest, 'size': 632});
    await _press(t, 'import-cif');
    expect(api.sent('save').single, {
      'action': 'save',
      'source': 'heas',
      'id': id,
      'format': 'cif',
      'handle': 'b' * 32,
      'sha256': digest
    });
    expect(api.closed, isTrue);
    expect(api.result?.sha256, digest);
    expect(api.sent('online'), hasLength(1));
    expect(t.takeException(), isNull);
  });

  testWidgets('Compact source header and search button open one review without sending the query', (t) async {
    final api = await _open(t, size: const Size(924, 719));
    await _press(t, 'tab-sources');
    await t.enterText(_key('query'), '0000556');
    await t.pumpAndSettle();
    final catalog = find.byKey(const PageStorageKey('ref-sources'));
    final label = find.descendant(of: catalog, matching: find.text('AMCSD'));
    await t.scrollUntilVisible(label, 210,
        scrollable: find.descendant(of: catalog, matching: find.byType(Scrollable)).first);
    const field = Key('rruff-input');
    for (final target in [label, _key('find-amcsd')]) {
      await _tap(t, target);
      expect(t.widget<TextField>(find.byKey(field)).controller!.text, '0000556');
      expect(find.descendant(of: find.byKey(const Key('rruff-dataset')),
          matching: find.text('晶体结构')), findsOneWidget);
      await _tap(t, find.byKey(const Key('rruff-close')));
      expect(find.byKey(field), findsNothing);
    }
    expect(api.sent('online'), isEmpty);
    expect(api.sent('reader'), isEmpty);
    expect(api.sent('rruff'), isEmpty);
  });

  testWidgets(
      'Weak links: domestic sites are local choices, HEAS is an explicit two-step lookup',
      (t) async {
    final api = await _open(t);
    api.providers['heas'] = () => api.answer('heas', 'agm523');
    await _press(t, 'tab-sources');
    await _press(t, 'filter-cn');
    expect(_key('select-cod'), findsNothing);
    expect(_key('select-heas'), findsOneWidget);
    expect(find.textContaining('alex:SiO2'), findsOneWidget);
    for (final id in ['nimrf', 'cugb_gem', 'jogg']) {
      final site = _key('site-$id');
      if (site.evaluate().isEmpty) {
        await t.drag(find.byKey(const PageStorageKey('ref-sources')),
            const Offset(0, -260));
        await t.pumpAndSettle();
      }
      await t.ensureVisible(site);
      await t.pumpAndSettle();
      expect(site.hitTestable(), findsOneWidget);
      expect(_key('select-$id'), findsNothing);
    }
    expect(api.sent('reader'), isEmpty);
    expect(api.sent('online'), isEmpty);
    await t.enterText(_key('query'), 'alex:SiO2');
    await t.pumpAndSettle();
    await _press(t, 'heas');
    expect(_insideDetail('alex:SiO2'), findsOneWidget);
    expect(find.textContaining('HEAS 会记录 API 请求'), findsOneWidget);
    expect(find.textContaining('heas.labs.gt.ac.cn'), findsOneWidget);
    expect(api.sent('online'), isEmpty);
    await _press(t, 'cancel-network');
    expect(api.sent('online'), isEmpty);
    await _press(t, 'search-online');
    await _press(t, 'allow-network');
    expect(api.sent('online').single, {
      'action': 'online', 'interactive': true,
      'source': 'heas',
      'query': 'alex:SiO2',
      'limit': 18,
      'confirm': true
    });
    await _press(t, 'story-agm523');
    await _press(t, 'get');
    expect(_insideDetail('agm523'), findsOneWidget);
    expect(find.textContaining('HEAS 会记录 API 请求'), findsOneWidget);
    expect(api.sent('preview'), isEmpty);
    await _press(t, 'cancel-network');
    expect(api.sent('preview'), isEmpty);
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Weak links: both optical endpoints are disclosed before query and file preview',
      (t) async {
    final api = await _open(t, size: const Size(390, 580), scale: 1.5);
    api.providers['refractiveindex'] =
        () => api.answer('refractiveindex', 'synthetic-si', format: 'yml');
    await _press(t, 'tab-sources');
    await t.enterText(_key('query'), 'Si');
    await t.pumpAndSettle();
    await _press(t, 'pick');
    await t.enterText(
        find.byKey(const Key('source-keyword')), 'refractiveindex');
    await t.pumpAndSettle();
    await _press(t, 'pick-refractiveindex');
    await _press(t, 'pick-confirm');
    void hosts() {
      final modal = find.byType(AlertDialog);
      for (final host in [
        'raw.githubusercontent.com',
        'refractiveindex.info'
      ]) {
        expect(find.descendant(of: modal, matching: find.textContaining(host)),
            findsOneWidget);
      }
    }

    hosts();
    expect(find.textContaining('检索词只在本机筛选'), findsOneWidget);
    expect(api.sent('online'), isEmpty);
    await _press(t, 'allow-network');
    await _press(t, 'story-synthetic-si');
    await _press(t, 'get');
    hosts();
    expect(_insideDetail('synthetic-si'), findsOneWidget);
    expect(find.textContaining('检索词只在本机筛选'), findsNothing);
    await _press(t, 'cancel-network');
    expect(api.sent('online').single['source'], 'refractiveindex');
    expect(api.sent('preview'), isEmpty);
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Weak links: English cached status, large text and local fallback remain usable',
      (t) async {
    final api =
        await _open(t, english: true, size: const Size(390, 580), scale: 1.5);
    api.providers['heas'] = () => api.answer('heas', 'mp-523', cached: true);
    await _press(t, 'tab-sources');
    await _press(t, 'heas');
    expect(api.sent('online'), isEmpty);
    expect(find.textContaining('Formula, mp- ID or agm ID'), findsOneWidget);
    await t.enterText(_key('query'), 'NaSi');
    await t.pumpAndSettle();
    await _press(t, 'search-online');
    expect(find.textContaining('HEAS logs API requests'), findsOneWidget);
    expect(api.sent('online'), isEmpty);
    await _press(t, 'allow-network');
    expect(find.textContaining('Cached'), findsWidgets);
    expect(find.textContaining('Offline'), findsNothing);
    expect(find.textContaining('2026-12-28'), findsOneWidget);
    await _press(t, 'refresh-heas');
    expect(
        find.textContaining('Refresh only the listed source'), findsOneWidget);
    await _press(t, 'cancel-network');
    expect(api.sent('online'), hasLength(1));
    await _press(t, 'local-same');
    expect(_key('story-mineral-local'), findsOneWidget);
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Weak links: removing a pending provider leaves completed cards intact',
      (t) async {
    final api = await _open(t);
    final late = Completer<_Map>();
    api.slow = late;
    await _choose(t, api);
    await _press(t, 'allow-network');
    final chip = _key('selected-cod');
    expect(chip.hitTestable(), findsOneWidget);
    await t.tapAt(t.getRect(chip).centerRight - const Offset(16, 0));
    await t.pumpAndSettle();
    expect(_key('selected-cod'), findsNothing);
    expect(_key('story-record'), findsOneWidget);
    expect(_key('status-cod'), findsNothing);
    late.complete(api.answer('cod', 'orphan'));
    await t.pumpAndSettle();
    expect(_key('story-orphan'), findsNothing);
    expect(_key('story-record'), findsOneWidget);
    await _press(t, 'all-sources');
    expect(t.widget<Checkbox>(_key('select-cod')).value, isFalse);
    expect(t.widget<Checkbox>(_key('select-$_mp')).value, isTrue);
    expect(api.sent('online'), hasLength(2));
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Weak links: read the quick result, go offline with the same term, ignore late data',
      (t) async {
    final api = await _open(t, size: const Size(390, 580), scale: 1.5);
    final lag = Completer<_Map>();
    api.slow = lag;
    await _choose(t, api);
    await _press(t, 'allow-network');
    expect(find.textContaining('COD · 检索中'), findsOneWidget);
    expect(find.textContaining('Materials Project · 1 条'), findsOneWidget);
    expect(_key('stop-cod'), findsOneWidget);
    await _press(t, 'story-record');
    expect(_insideDetail(_id), findsOneWidget);
    await _press(t, 'detail-close');
    await _press(t, 'pin-record');
    await _press(t, 'local-same');
    expect(t.widget<TextField>(_key('query')).controller!.text, 'NaSi');
    expect(api.sent('feed').last['scope'], 'mineral');
    expect(api.sent('feed').last['query'], 'NaSi');
    expect(_key('status-cod'), findsNothing);
    await _press(t, 'story-mineral-local');
    expect(_insideDetail('本机合成矿物 · NaSi'), findsOneWidget);
    await _press(t, 'detail-close');
    await _press(t, 'tab-saved');
    await _press(t, 'story-record');
    await _press(t, 'detail-close');
    await _press(t, 'tab-sources');
    await _press(t, 'selected-cod');
    expect(_key('retry-cod').hitTestable(), findsOneWidget);
    expect(_key('story-record'), findsOneWidget);
    lag.complete(api.answer('cod', 'stale-response'));
    await t.pumpAndSettle();
    expect(_key('story-stale-response'), findsNothing);
    expect(_key('retry-cod'), findsOneWidget);
    expect(api.sent('online'), hasLength(2));
    expect(api.sent('preview'), isEmpty);
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Weak links: retry just the failed source and keep dated cache until fresh success',
      (t) async {
    final api = await _open(t);
    await _choose(t, api);
    await _press(t, 'allow-network');
    expect(_key('retry-cod'), findsOneWidget);
    await _press(t, 'retry-cod');
    expect(_insideDetail('NaSi'), findsOneWidget);
    expect(_insideDetail('COD · www.crystallography.net'), findsOneWidget);
    expect(
        find.descendant(
            of: find.byType(AlertDialog),
            matching: find.textContaining('materialsproject')),
        findsNothing);
    expect(McpLocalOnly.active, isTrue);
    await _press(t, 'cancel-network');
    expect(api.sent('online'), hasLength(2));
    expect(_key('story-record'), findsOneWidget);
    api.providers['cod'] =
        () => api.answer('cod', '9000001', cached: true, stale: true);
    await _press(t, 'retry-cod');
    await _press(t, 'allow-network');
    expect(api.sent('online').last, {
      'action': 'online', 'interactive': true,
      'source': 'cod',
      'query': 'NaSi',
      'limit': 18,
      'confirm': true,
      'refresh': true
    });
    final checked = DateTime.parse('2026-12-28T08:45:00+00:00')
        .toLocal()
        .toString()
        .split('.')
        .first;
    expect(find.textContaining('沿用缓存'), findsOneWidget);
    expect(find.textContaining(checked), findsOneWidget);
    expect(find.textContaining('www.crystallography.net'), findsOneWidget);
    expect(_key('story-9000001'), findsOneWidget);
    expect(_key('story-record'), findsOneWidget);
    api.providers['cod'] = () => throw ApiError('模拟网络限流');
    await _press(t, 'refresh-cod');
    await _press(t, 'allow-network');
    expect(find.textContaining('模拟网络限流'), findsOneWidget);
    expect(find.textContaining('保留上次 1 条'), findsOneWidget);
    expect(_key('story-9000001'), findsOneWidget);
    final completion = Completer<_Map>();
    api.providers['cod'] = () => completion.future;
    await _press(t, 'retry-cod');
    await _press(t, 'allow-network');
    expect(_key('retry-cod'), findsNothing);
    expect(_key('refresh-cod'), findsNothing);
    expect(_key('stop-cod'), findsOneWidget);
    expect(_key('story-9000001'), findsOneWidget);
    expect(_key('story-record'), findsOneWidget);
    completion.complete(api.answer('cod', '9000001', title: '更新完成'));
    await t.pumpAndSettle();
    expect(_key('story-9000001'), findsOneWidget);
    expect(find.text('更新完成'), findsOneWidget);
    expect(find.textContaining('沿用缓存'), findsNothing);
    expect(_key('story-record'), findsOneWidget);
    expect(api.sent('online').map((r) => r['source']),
        ['cod', _mp, 'cod', 'cod', 'cod']);
    expect(
        api.sent('online').skip(2).every((r) => r['refresh'] == true), isTrue);
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Weak links: stop a source, retry before its first response and reject late overwrites',
      (t) async {
    final api = await _open(t);
    final old = Completer<_Map>(), latest = Completer<_Map>();
    api.slow = old;
    await _choose(t, api);
    await _press(t, 'allow-network');
    await _press(t, 'stop-cod');
    expect(find.textContaining('已停止等待'), findsOneWidget);
    api.slow = latest;
    await _press(t, 'retry-cod');
    await _press(t, 'allow-network');
    expect(_key('story-record'), findsOneWidget);
    old.complete(api.answer('cod', 'old'));
    await t.pumpAndSettle();
    expect(_key('story-old'), findsNothing);
    expect(_key('stop-cod'), findsOneWidget);
    latest.complete(api.answer('cod', 'latest'));
    await t.pumpAndSettle();
    expect(_key('story-latest'), findsOneWidget);
    expect(_key('story-record'), findsOneWidget);
    expect(api.sent('online'), hasLength(3));
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Detail ignores vertical, short, interrupted, held and multi-touch movement',
      (t) async {
    final api = await _open(t, size: const Size(390, 580));
    await _press(t, 'tab-learn');
    await _press(t, 'story-learn-0');
    final area = find.byType(AlertDialog);
    final origin = t.getCenter(area);
    Future<void> stillHere() async {
      await t.pumpAndSettle();
      expect(_insideDetail('练习 0 · 显式晶胞'), findsOneWidget);
      expect(_active(t, 'detail-previous'), isFalse);
    }

    await t.fling(area, const Offset(-35, 1), 420);
    await stillHere();
    await t.fling(area, const Offset(-78, -150), 720);
    await stillHere();
    final scroll = await t.startGesture(origin);
    await scroll.moveBy(const Offset(0, -55));
    await scroll.moveBy(const Offset(-160, 42));
    await scroll.up();
    await stillHere();
    final interrupted = await t.startGesture(origin);
    await interrupted.moveBy(const Offset(-122, 0));
    await interrupted.cancel();
    await stillHere();
    final first = await t.startGesture(origin);
    final second = await t.startGesture(origin + const Offset(16, 32));
    await first.moveBy(const Offset(-90, 1));
    await second.moveBy(const Offset(-90, 1));
    await second.up();
    await first.up();
    await stillHere();
    final hold = await t.startGesture(origin);
    await t.pump(const Duration(milliseconds: 650));
    await hold.moveBy(const Offset(-127, 3));
    await hold.up();
    await stillHere();
    await t.fling(area, const Offset(-140, 1), 780,
        deviceKind: PointerDeviceKind.stylus);
    await t.pumpAndSettle();
    expect(_insideDetail('练习 1 · 显式晶胞'), findsOneWidget);
    expect(api.sent('online'), isEmpty);
    expect(api.sent('preview'), isEmpty);
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Mouse can select detail text and use the page controls without swiping',
      (t) async {
    final api = await _open(t);
    await _press(t, 'story-discover-0');
    final summary = _insideDetail('用合成晶胞检查位点和占位率，打开卡片查看练习。');
    expect(summary.hitTestable(), findsOneWidget);
    await t.flingFrom(t.getRect(summary).centerLeft + const Offset(196, 0),
        const Offset(-175, 0), 640,
        deviceKind: PointerDeviceKind.mouse);
    await t.pumpAndSettle();
    expect(_insideDetail('练习 0 · 显式晶胞'), findsOneWidget);
    final editable = find.descendant(
        of: summary, matching: find.byType(EditableText), matchRoot: true);
    final selection = t.widget<EditableText>(editable).controller.selection;
    expect(selection.isValid, isTrue);
    expect(selection.isCollapsed, isFalse);
    final button = _key('detail-next').hitTestable();
    final mouse = await t.startGesture(t.getCenter(button),
        kind: PointerDeviceKind.mouse);
    await mouse.up();
    await t.pumpAndSettle();
    expect(_insideDetail('练习 1 · 显式晶胞'), findsOneWidget);
    expect(api.sent('online'), isEmpty);
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Next crosses the local twelve-card boundary in the same query, then stops',
      (t) async {
    final api = await _open(t, size: const Size(800, 520));
    await _press(t, 'tab-learn');
    await t.enterText(_key('query'), '晶胞');
    await t.pump(const Duration(milliseconds: 300));
    await t.pumpAndSettle();
    await _press(t, 'story-learn-0');
    void verify(int i) {
      expect(_insideDetail('练习 $i · 显式晶胞'), findsOneWidget);
      expect(_active(t, 'detail-previous'), i > 0);
      expect(_active(t, 'detail-next'), i < 23);
    }

    List<dynamic> offsets() => api
        .sent('feed')
        .where((r) => r['scope'] == 'learn' && r['query'] == '晶胞')
        .map((r) => r['offset'])
        .toList();
    verify(0);
    for (var i = 1; i <= 11; i++) {
      await _press(t, 'detail-next');
      verify(i);
    }
    expect(offsets(), [0]);
    await _press(t, 'detail-next');
    verify(12);
    expect(offsets(), [0, 12]);
    await _press(t, 'detail-previous');
    verify(11);
    for (var i = 12; i <= 23; i++) {
      await _press(t, 'detail-next');
      verify(i);
    }
    expect(offsets(), [0, 12]);
    await _press(t, 'detail-close');
    expect(t.widget<TextField>(_key('query')).controller!.text, '晶胞');
    expect(api.sent('online'), isEmpty);
    expect(api.sent('preview'), isEmpty);
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Swiping online cards uses the displayed ID for bookmarks and preview consent',
      (t) async {
    final api = await _open(t, size: const Size(390, 580));
    api.severalRecords = true;
    await _lookup(t, api);
    await _press(t, 'story-record');
    Future<void> swipe(double direction) async {
      final area = find.byType(AlertDialog);
      await t.fling(area, Offset(150 * direction, 1), 760);
      await t.pumpAndSettle();
    }

    expect(_insideDetail(_id), findsOneWidget);
    await swipe(-1);
    expect(_insideDetail('mp-524'), findsOneWidget);
    await swipe(-1);
    expect(_insideDetail('mp-525'), findsOneWidget);
    expect(_active(t, 'detail-next'), isFalse);
    await _tap(
        t,
        find.descendant(
            of: find.byType(AlertDialog), matching: find.byTooltip('收藏')));
    expect(api.bookmarks.keys, ['record-525']);
    expect(api.sent('mark').single['item']['id'], 'mp-525');
    await swipe(1);
    expect(_insideDetail('mp-524'), findsOneWidget);
    expect(
        find.descendant(
            of: find.byType(AlertDialog), matching: find.byTooltip('收藏')),
        findsOneWidget);
    await swipe(-1);
    expect(_insideDetail('mp-525'), findsOneWidget);
    expect(
        find.descendant(
            of: find.byType(AlertDialog), matching: find.byTooltip('取消收藏')),
        findsOneWidget);
    await _press(t, 'get');
    expect(find.text('发送记录编号'), findsOneWidget);
    expect(_insideDetail('mp-525'), findsOneWidget);
    await _press(t, 'cancel-network');
    expect(api.sent('online'), hasLength(1));
    expect(api.sent('preview'), isEmpty);
    expect(api.sent('save'), isEmpty);
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Alt arrows stay within saved providers and search follows the active card',
      (t) async {
    final api = await _open(t, longSource: true);
    await _press(t, 'tab-sources');
    await _press(t, 'pin-source:cod');
    await _press(t, 'pin-source:$_mp');
    await _press(t, 'tab-saved');
    await _press(t, 'story-source:cod');
    Future<void> key(LogicalKeyboardKey direction) async {
      await t.sendKeyDownEvent(LogicalKeyboardKey.altLeft);
      try {
        await t.sendKeyEvent(direction);
      } finally {
        await t.sendKeyUpEvent(LogicalKeyboardKey.altLeft);
      }
      await t.pumpAndSettle();
    }

    const address = 'https://materialsproject.org/';
    const cod = 'https://www.crystallography.net/cod/';
    expect(_insideDetail(cod), findsOneWidget);
    await key(LogicalKeyboardKey.arrowLeft);
    expect(_insideDetail(cod), findsOneWidget);
    await t.drag(find.byType(AlertDialog), const Offset(0, -410));
    await t.pumpAndSettle();
    expect(_key('detail-next').hitTestable(), findsNothing);
    await key(LogicalKeyboardKey.arrowRight);
    expect(_insideDetail(address), findsOneWidget);
    expect(_key('detail-previous').hitTestable(), findsOneWidget);
    await key(LogicalKeyboardKey.arrowRight);
    expect(_insideDetail(address), findsOneWidget);
    await key(LogicalKeyboardKey.arrowLeft);
    expect(_insideDetail(cod), findsOneWidget);
    await key(LogicalKeyboardKey.arrowRight);
    expect(_insideDetail(address), findsOneWidget);
    await _tap(t, _insideDetail('查这个库'));
    expect(find.text('检索 1 库'), findsOneWidget);
    expect(t.widget<Checkbox>(_key('select-$_mp')).value, isTrue);
    await t.enterText(_key('query'), 'NaSi');
    await t.testTextInput.receiveAction(TextInputAction.search);
    await t.pumpAndSettle();
    expect(
        find.textContaining('optimade.materialsproject.org'), findsOneWidget);
    expect(find.textContaining('www.crystallography.net'), findsNothing);
    await _press(t, 'cancel-network');
    expect(api.sent('online'), isEmpty);
    expect(api.sent('preview'), isEmpty);
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Source bookmarks stay synchronized on both tabs without sending a query',
      (t) async {
    final api = await _open(t);
    await _press(t, 'tab-sources');
    const bookmark = 'pin-source:cod';
    expect(t.widget<IconButton>(_key(bookmark)).tooltip, '收藏');
    await _press(t, bookmark);
    expect(t.widget<IconButton>(_key(bookmark)).tooltip, '取消收藏');
    expect(api.sent('mark').single['item']['kind'], 'source');
    expect(api.sent('mark').single['item']['source'], 'cod');
    expect(api.sent('mark').single['key'], 'source:cod');
    await _press(t, 'tab-saved');
    await _press(t, 'story-source:cod');
    expect(find.text('查这个库'), findsOneWidget);
    await _press(t, 'detail-close');
    await _press(t, bookmark);
    expect(api.bookmarks, isEmpty);
    await _press(t, 'tab-sources');
    expect(t.widget<IconButton>(_key(bookmark)).tooltip, '收藏');
    await _press(t, bookmark);
    await _press(t, bookmark);
    expect(api.sent('mark').map((r) => r['saved']), [true, false, true, false]);
    expect(api.sent('online'), isEmpty);
    expect(api.sent('preview'), isEmpty);
    expect(t.takeException(), isNull);
  });

  testWidgets('Local edits hide the previous term during debounce', (t) async {
    final api = await _open(t);
    expect(_key('story-discover-0'), findsOneWidget);
    await t.enterText(_key('query'), '未找到');
    await t.pump();
    expect(_key('story-discover-0'), findsNothing);
    expect(api.sent('feed'), hasLength(1));
    await t.pump(const Duration(milliseconds: 330));
    await t.pumpAndSettle();
    expect(api.sent('feed').last['query'], '未找到');
    expect(find.textContaining('没有符合条件的记录'), findsOneWidget);
    await _press(t, 'clear');
    await t.pump(const Duration(milliseconds: 330));
    await t.pumpAndSettle();
    expect(_key('story-discover-0'), findsOneWidget);
    expect(api.sent('online'), isEmpty);
  });

  for (final size in const [Size(800, 520), Size(390, 580)]) {
    testWidgets('Large type at $size keeps the full online path reachable',
        (t) async {
      final api = await _open(t, size: size, scale: 1.5);
      expect(MediaQuery.textScalerOf(t.element(_key('tab-sources'))).scale(10),
          15);
      await _press(t, 'tab-learn');
      await _press(t, 'story-learn-0');
      await _press(t, 'detail-close');
      await _choose(t, api);
      await _press(t, 'allow-network');
      await _browse(t, api);
      await _press(t, 'save-json');
      expect(api.sent('save').single['sha256'], _original);
      await t.pump(const Duration(seconds: 5));
      await t.pumpAndSettle();
      await t.enterText(_key('query'), 'Fe2O3');
      await t.pump();
      expect(_key('story-record'), findsNothing);
      expect(find.textContaining('教学库暂不可用'), findsNothing);
      expect(_key('select-cod'), findsOneWidget);
      expect(api.sent('online'), hasLength(2));
      await _press(t, 'close');
      expect(t.takeException(), isNull);
    });
  }

  testWidgets(
      'Correlated disorder keeps component fractions and offers only JSON',
      (t) async {
    final api = await _open(t, size: const Size(500, 620));
    await _lookup(t, api);
    api.previews.add({
      'choices': [_jsonChoice],
      'details': <String, dynamic>{
        'nsites': 13,
        'sites': [
          {
            'label': 'Na-K',
            'frac': [0, 0, 0],
            'occupancy': .525,
            'probability': .75,
            'components': [
              {'element': 'Na', 'occupancy': .2},
              {'element': 'K', 'occupancy': .5},
              {'element': 'vacancy', 'occupancy': .3}
            ]
          },
          for (var i = 1; i < 12; i++)
            {
              'label': 'Si',
              'frac': [i / 13, 0, 0],
              'occupancy': 1.0,
              'components': [
                {'element': 'Si', 'occupancy': 1.0}
              ],
            }
        ],
        'warnings': ['合成结构存在关联无序。'],
        'limitation': '本条记录仅保留结构 JSON。'
      }
    });
    await _browse(t, api);
    expect(find.textContaining('显示前 12 个位点，共 13 个'), findsOneWidget);
    expect(find.text('合成结构存在关联无序。'), findsOneWidget);
    expect(find.text('本条记录仅保留结构 JSON。'), findsOneWidget);
    await _tap(t, find.text('分数坐标预览'), wait: false);
    expect(find.text('1 · Na-K'), findsOneWidget);
    expect(find.textContaining('占位率 0.525'), findsOneWidget);
    expect(find.textContaining('组合概率 0.75'), findsOneWidget);
    for (final slot in ['Na 0.2', 'K 0.5', 'vacancy 0.3']) {
      expect(find.textContaining(slot), findsOneWidget);
    }
    expect(_key('save-cif'), findsNothing);
    expect(_key('import-cif'), findsNothing);
    expect(_key('save-json'), findsOneWidget);
    await _tap(
        t,
        find.descendant(
            of: find.byType(AlertDialog), matching: find.text('关闭')));
    expect(api.sent('save'), isEmpty);
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Malformed provider formats and digests cannot offer any downloads',
      (t) async {
    final api = await _open(t);
    await _lookup(t, api);
    for (final invalid in <_Map>[
      {'handle': 'not-a-preview'},
      {'choices': <_Map>[]},
      {
        'choices': [_jsonChoice, _jsonChoice]
      },
      {
        'choices': [_jsonChoice, _cifChoice..['sha256'] = 'a' * 63]
      },
      {
        'choices': [_jsonChoice, _cifChoice..['sha256'] = 'z' * 64]
      },
      {
        'choices': [_jsonChoice, _cifChoice..['size'] = 0]
      },
      {
        'choices': [_jsonChoice, _cifChoice..['format'] = 'csv']
      },
      {
        'choices': [_jsonChoice, _cifChoice..['format'] = 'txt']
      },
      {
        'choices': [_jsonChoice, _cifChoice..['derived'] = false]
      },
      {
        'format': 'cif',
        'choices': [_cifChoice..['derived'] = false]
      },
    ]) {
      api.previews.add(invalid);
      await _browse(t, api);
      expect(find.text('核对记录'), findsNothing,
          reason: 'Invalid preview $invalid');
      expect(find.text('选择位置另存'), findsNothing);
      expect(find.byType(SnackBar), findsOneWidget);
      expect(api.sent('save'), isEmpty);
      await t.pump(const Duration(seconds: 5));
      await t.pumpAndSettle();
    }
    expect(api.closed, isFalse);
    expect(t.takeException(), isNull);
  });

  for (final (changed, size, scale) in const [
    (false, Size(1366, 768), 1.0),
    (true, Size(1366, 768), 1.0),
    (false, Size(800, 520), 1.5),
    (false, Size(390, 580), 1.5),
  ]) {
    testWidgets(
        'Home to CIF review at $size · file changed after save = $changed',
        (t) async {
      await t.binding.setSurfaceSize(size);
      final root = Directory('build').absolute.createTempSync('desk-test-');
      final shell = _Shell(root.path, changed);
      addTearDown(() async {
        await t.pumpWidget(const SizedBox.shrink());
        await t.pumpAndSettle();
        shell.close();
        if (root.existsSync()) root.deleteSync(recursive: true);
        await t.binding.setSurfaceSize(null);
        expect(shell.library.unexpected, isEmpty);
      });
      await t.pumpWidget(MaterialApp(
          builder: (context, child) => MediaQuery(
              data: MediaQuery.of(context)
                  .copyWith(size: size, textScaler: TextScaler.linear(scale)),
              child: child!),
          theme: buildTheme(Tok.light, Brightness.light),
          home: HomePage(tok: Tok.light, onSetTheme: (_) {}, service: shell)));
      await t.pumpAndSettle();
      final menu = find.byTooltip('导航与样品');
      if (menu.evaluate().isNotEmpty) await _tap(t, menu);
      final references = find.byKey(const Key('area-references'));
      if (references.hitTestable().evaluate().isEmpty) {
        final nav = find.byKey(const Key('area-data')).hitTestable();
        expect(nav, findsOneWidget);
        await t.drag(nav, const Offset(0, -240));
        await t.pumpAndSettle();
      }
      await _tap(t, references);
      await t.enterText(find.byKey(const Key('directory-search')), '数据库与学习');
      await t.pumpAndSettle();
      await _tap(t, find.byKey(const Key('cmd-reference.explore')));
      expect(find.byType(ReferenceDesk), findsOneWidget);
      expect(shell.library.sent('online'), isEmpty);
      await _lookup(t, shell.library);
      await _browse(t, shell.library);
      await _press(t, 'import-cif');
      await t.runAsync(() async {
        for (var i = 0; i < 40 && shell.inspected.isEmpty; i++) {
          await Future<void>.delayed(const Duration(milliseconds: 10));
          if (t.binding.hasScheduledFrame) break;
        }
      });
      await t.pumpAndSettle();
      expect(shell.inspected.single, {'path': shell.local, 'mode': 'identify'});
      expect(find.byType(DropReview), findsOneWidget);
      expect(find.text('文件识别与制图'), findsOneWidget);
      expect(File(shell.local).lengthSync(), 290);
      final accept =
          t.widget<FilledButton>(find.byKey(const Key('confirm-drop')));
      if (changed) {
        expect(accept.onPressed, isNull);
        expect(find.textContaining('文件与参考库预览不一致'), findsOneWidget);
      } else {
        expect(accept.onPressed, isNotNull);
        expect(
            t
                .widget<ChoiceChip>(find.byKey(const Key('drop-structure')))
                .selected,
            isTrue);
      }
      await _tap(t, find.text('取消').last);
      expect(find.byType(DropReview), findsNothing);
      expect(
          shell.calls.where((s) =>
              s.endsWith('/project/import') || s.endsWith('/project/create')),
          isEmpty);
      expect(t.takeException(), isNull);
    });
  }

  testWidgets('Provider selection is a local draft, keyboard search still asks',
      (t) async {
    final api = await _open(t);
    await _press(t, 'tab-sources');
    await _press(t, 'select-cod');
    expect(t.widget<Checkbox>(_key('select-cod')).value, isTrue);
    await _press(t, 'pick');
    for (final key in [_mp, 'oqmd', 'nomad']) {
      await _press(t, 'pick-$key');
    }
    expect(t.widget<CheckboxListTile>(_key('pick-aflow')).onChanged, isNull);
    expect(find.text('选用 4 个库'), findsOneWidget);
    await _tap(t, find.text('取消'));
    expect(t.widget<Checkbox>(_key('select-$_mp')).value, isFalse);
    expect(find.text('检索 1 库'), findsOneWidget);
    await t.enterText(_key('query'), '9000123');
    await t.testTextInput.receiveAction(TextInputAction.search);
    await t.pumpAndSettle();
    expect(
        find.textContaining('COD · www.crystallography.net'), findsOneWidget);
    expect(find.textContaining('optimade.materialsproject.org'), findsNothing);
    expect(api.sent('online'), isEmpty);
    await _press(t, 'cancel-network');
    expect(api.sent('online'), isEmpty);
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Compact panel validates optical filters and cancels both sources',
      (t) async {
    final api = await _open(t, size: const Size(683, 384));
    await _press(t, 'tab-local');
    await _press(t, 'filter-gem');
    await _press(t, 'filter');
    final prior = api.sent('feed').length;
    await t.enterText(_key('value-ri'), '0');
    await _press(t, 'filter-apply');
    expect(find.text('请核对输入值。'), findsWidgets);
    expect(api.sent('feed'), hasLength(prior));
    await t.enterText(_key('value-ri'), '1.543');
    await t.enterText(_key('value-biref'), '0.009');
    await _press(t, 'filter-apply');
    expect(api.sent('feed').last['scope'], 'gem');
    expect(api.sent('feed').last['filters'], {'ri': 1.543, 'biref': 0.009});
    await _press(t, 'filter-mineral');
    expect(api.sent('feed').last.containsKey('filters'), isFalse);
    await _choose(t, api);
    await _press(t, 'cancel-network');
    expect(api.sent('online'), isEmpty);
    expect(t.takeException(), isNull);
  });

  testWidgets('Reading a saved online result is offline until a new opt-in',
      (t) async {
    final api = await _open(t);
    await _lookup(t, api);
    await _press(t, 'pin-record');
    expect(api.sent('mark').single['item']['id'], _id);
    expect(api.sent('mark').single['item']['saved'], isFalse);
    await _press(t, 'tab-saved');
    await _browse(t, api, cancel: true);
    await _press(t, 'history');
    await _tap(
        t,
        find.descendant(
            of: find.byType(AlertDialog), matching: find.text('清空记录')));
    expect(_key('history'), findsNothing);
    expect(api.sent('online'), hasLength(1));
    expect(api.sent('preview'), isEmpty);
    expect(api.sent('save'), isEmpty);
    expect(api.bookmarks.keys, ['record']);
    await _press(t, 'tab-sources');
    expect(t.widget<IconButton>(_key('pin-record')).tooltip, '取消收藏');
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Narrow dark panel retains learning position, history and bookmarks',
      (t) async {
    final api = await _open(t, size: const Size(456, 648), dark: true);
    await _press(t, 'tab-learn');
    await t.enterText(_key('query'), '晶胞');
    await t.pump(const Duration(milliseconds: 300));
    await t.pumpAndSettle();
    final contents = find
        .descendant(of: _timeline('learn'), matching: find.byType(Scrollable))
        .first;
    final card = _key('story-learn-14');
    await t.scrollUntilVisible(card, 265, scrollable: contents, maxScrolls: 20);
    await t.pumpAndSettle();
    expect(
        api
            .sent('feed')
            .where((r) => r['query'] == '晶胞')
            .map((r) => r['offset']),
        [0, 12]);
    await _tap(t, card);
    expect(find.text('先确认长度单位为 Å。'), findsOneWidget);
    await _press(t, 'detail-close');
    await _press(t, 'pin-learn-14');
    final y = t.getTopLeft(card).dy;
    expect(api.bookmarks.keys, ['learn-14']);
    expect(t.widget<IconButton>(_key('pin-learn-14')).tooltip, '取消收藏');
    await _press(t, 'tab-saved');
    expect(find.text('练习 14 · 显式晶胞'), findsOneWidget);
    await _press(t, 'history');
    await _tap(
        t,
        find.descendant(
            of: find.byType(AlertDialog), matching: find.text('练习 14 · 显式晶胞')));
    await _press(t, 'detail-close');
    await _press(t, 'pin-learn-14');
    expect(api.bookmarks, isEmpty);
    expect(api.sent('mark').last,
        {'action': 'mark', 'saved': false, 'key': 'learn-14'});
    await _press(t, 'tab-learn');
    expect(t.widget<TextField>(_key('query')).controller!.text, '晶胞');
    expect(t.getTopLeft(card).dy, closeTo(y, 1));
    expect(t.widget<IconButton>(_key('pin-learn-14')).tooltip, '收藏');
    expect(api.sent('online'), isEmpty);
    expect(api.sent('preview'), isEmpty);
    await _press(t, 'close');
    expect(api.closed, isTrue);
    expect(api.result, isNull);
    expect(t.takeException(), isNull);
  });

  testWidgets('Narrow record review, picker cancellation and explicit import',
      (t) async {
    final api = await _open(t, size: const Size(465, 620));
    await _lookup(t, api);
    await _browse(t, api);
    expect(find.textContaining('不能当作原始空间群'), findsOneWidget);
    expect(find.text(_original), findsOneWidget);
    expect(find.text(_derived), findsOneWidget);
    expect(_key('import-json'), findsNothing);
    await _tap(t, find.text('分数坐标预览'), wait: false);
    expect(
        find.textContaining('0.250000   0.500000   0.750000'), findsOneWidget);
    expect(api.sent('save'), isEmpty);
    api.cancelSave = true;
    await _press(t, 'import-cif');
    expect(api.sent('save').single, {
      'action': 'save',
      'source': _mp,
      'id': _id,
      'format': 'cif',
      'handle': 'c' * 32,
      'sha256': _derived
    });
    expect(find.text('已取消保存'), findsOneWidget);
    expect(api.closed, isFalse);
    await t.pump(const Duration(seconds: 5));
    await t.pumpAndSettle();
    api.cancelSave = false;
    await _browse(t, api);
    await _press(t, 'save-json');
    expect(api.sent('save').last, {
      'action': 'save',
      'source': _mp,
      'id': _id,
      'format': 'json',
      'handle': 'c' * 32,
      'sha256': _original
    });
    expect(find.textContaining(r'已保存到 F:\合成\来源.json'), findsOneWidget);
    expect(api.closed, isFalse);
    await t.pump(const Duration(seconds: 5));
    await t.pumpAndSettle();
    await _browse(t, api);
    await _press(t, 'import-cif');
    expect(api.sent('save'), hasLength(3));
    expect(api.closed, isTrue);
    expect(api.result?.file, _path);
    expect(api.result?.sha256, _derived);
    expect(api.result?.command, isNull);
    expect(t.takeException(), isNull);
  });

  testWidgets('Preview data is tied to source and record before enabling Save',
      (t) async {
    final api = await _open(t);
    await _lookup(t, api);
    for (final invalid in [
      {'id': 'mp-other'},
      {'source': 'oqmd'}
    ]) {
      api.previews.add(invalid);
      await _browse(t, api);
      expect(_key('save-json'), findsNothing);
      expect(find.textContaining('记录编号已变'), findsOneWidget);
      expect(api.sent('save'), isEmpty);
      await t.pump(const Duration(seconds: 5));
      await t.pumpAndSettle();
    }
    expect(api.closed, isFalse);
  });

  testWidgets('Mismatched receipt cannot return a file to the sample importer',
      (t) async {
    final api = await _open(t);
    await _lookup(t, api);
    for (final invalid in [
      {'id': 'mp-other'},
      {'source': 'other'},
      {'format': 'json'},
      {'sha256': _original},
      {'size': 291},
      {'path': null},
      {'path': ''},
      {'path': r'F:\合成\非目标.csv'},
    ]) {
      api.receipts.add(invalid);
      await _browse(t, api);
      await _press(t, 'import-cif');
      expect(api.closed, isFalse, reason: 'Receipt $invalid');
      expect(api.result, isNull);
      expect(find.textContaining('保存回执不一致'), findsOneWidget);
      expect(find.textContaining('已保存到'), findsNothing);
      await t.pump(const Duration(seconds: 5));
      await t.pumpAndSettle();
    }
    expect(api.sent('online'), hasLength(1));
    expect(t.takeException(), isNull);
  });

  testWidgets('No result from a slow provider can replace a newer query',
      (t) async {
    final api = await _open(t);
    api.slow = Completer<_Map>();
    await _choose(t, api);
    await _press(t, 'allow-network', wait: false);
    await t.pump(const Duration(milliseconds: 300));
    expect(api.sent('online'), hasLength(2));
    expect(find.text('合成晶胞 $_id'), findsOneWidget);
    await t.enterText(_key('query'), 'SiO2');
    await t.pumpAndSettle();
    expect(_key('story-record'), findsNothing);
    api.slow!.complete({
      'source': 'cod',
      'items': [api.card('stale', '上次检索残留', online: true)..['source'] = 'cod']
    });
    await t.pumpAndSettle();
    expect(api.sent('online'), hasLength(2));
    expect(find.text('上次检索残留'), findsNothing);
    expect(t.widget<TextField>(_key('query')).controller!.text, 'SiO2');
    await _press(t, 'search-online');
    expect(find.text('SiO2'), findsWidgets);
    await _press(t, 'cancel-network');
    expect(api.sent('online'), hasLength(2));
    expect(t.takeException(), isNull);
  });

  testWidgets(
      'Two sources need explicit approval and isolate the failed source',
      (t) async {
    final api = await _open(t);
    await _choose(t, api);
    await _press(t, 'cancel-network');
    expect(api.sent('online'), isEmpty);
    expect(McpLocalOnly.active, isFalse);
    await _press(t, 'search-online');
    expect(api.sent('online'), isEmpty);
    await _press(t, 'allow-network');
    expect(api.sent('online').map((it) => it['source']), ['cod', _mp]);
    for (final request in api.sent('online')) {
      expect(request, {
        'action': 'online', 'interactive': true,
        'source': request['source'],
        'query': 'NaSi',
        'limit': 18,
        'confirm': true
      });
    }
    expect(find.textContaining('COD · 教学库暂不可用'), findsOneWidget);
    expect(find.text('合成晶胞 $_id'), findsOneWidget);
    await _browse(t, api, cancel: true);
    expect(api.sent('save'), isEmpty);
    await _press(t, 'tab-saved');
    expect(find.textContaining('收藏后可离线阅读'), findsOneWidget);
  });
}
