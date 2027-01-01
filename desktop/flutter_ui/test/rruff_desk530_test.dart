// All records and widget-channel replies here are synthetic. No site or picker.
import 'dart:async';
import 'dart:convert';

import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/mol3d.dart';
import 'package:crystal_ui/ui/rruff_dialog.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart' show RenderParagraph;
import 'package:flutter/semantics.dart' show SemanticsNode;
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

typedef _Data = Map<String, dynamic>;
const _host = 'https://www.rruff.net';
const _zero =
    'Cordierite__R040081-3__Raman__514__0-000__Raman_Data_Processed__SYN.txt';
const _angle =
    'Cordierite__R040081-3__Raman__514__45-000__ccw__Raman_Data_Processed__SYN.txt';
const _cif = '0000556.cif';
String _digest(String id) =>
    id.codeUnitAt(0).toRadixString(16).padLeft(64, '0');

_Data _file(String id) {
  final name = switch (id) {
    'cif' => _cif,
    'ima' => 'IMA.csv',
    'zip' => 'Raman.zip',
    'zero' => _zero,
    'other' => _angle.replaceFirst('-3', '-30'),
    _ => _angle
  };
  return {
    'id': id,
    'name': name,
    'dataset': switch (id) {
      'cif' => 'amcsd',
      'ima' => 'ima',
      'zip' => 'packs',
      _ => 'samples'
    },
    if (name.endsWith('.txt')) ...{
      'mineral': 'Cordierite',
      'record': id == 'other' ? 'R040081-30' : 'R040081-3',
      'direction': id == 'zero' ? '0-000' : '45-000 ccw',
      'technique': 'Raman',
      'wavelength': '514 nm',
      'processing': 'processed'
    },
    if (id == 'cif') ...{'mineral': 'Cordierite', 'record': '0000556'}
  };
}

_Data _table([String query = '', int offset = 0]) => {
      'kind': 'table',
      'count': query.isEmpty ? 101 : 1,
      'total': 101,
      'columns': ['Name', 'Notes'],
      'rows': [
        ['Name', 'Notes'],
        [query.isEmpty ? 'Quartz' : 'Cordierite', 'Synthetic $offset']
      ],
      'query': query,
      'pageSize': 99,
      'offset': offset,
      'next': query.isEmpty && offset == 0 ? 99 : null,
    };

_Data _zip([String query = '']) => {
      'kind': 'archive',
      'members': [
        if (query.isEmpty) {'index': 0, 'name': _zero, 'size': 42},
        {'index': 1, 'name': _angle, 'size': 42},
      ],
      'count': query.isEmpty ? 2 : 1,
      'total': 2,
      'query': query,
      'offset': 0,
      'next': null
    };

_Data _preview(String id, String handle) => {
      ..._file(id),
      'handle': handle,
      'size': 42,
      'sha256': _digest(id),
      'source': '$_host/test/${_file(id)["name"]}',
      'details': switch (id) {
        'zip' => _zip(),
        'ima' => _table(),
        'cif' => <String, dynamic>{
            'kind': 'structure',
            'group': 'P 1',
            'formula': 'Si O',
            'cell': [5, 6, 7, 90, 90, 90],
            'cellRaw': ['5.000(4)', '6', '7', '90', '90', '90'],
            'issues': ['partial'],
            'sites': 2,
            'siteRows': [
              ['Si1', 'Si', '0.120(4)', '0', '0', '1'],
              ['O1', 'O', '0.4', '0', '0', '0.5']
            ],
            'text': 'data_Synthetic\n_database_code_amcsd 0000556',
            'geometry': <String, dynamic>{
              'atoms': [
                {'x': -0.5, 'y': 0, 'z': 0, 'element': 'Si', 'source_site': 1},
                {'x': 0.5, 'y': 0, 'z': 0, 'element': 'O', 'source_site': 2},
                {'x': 0, 'y': 1, 'z': 0, 'element': 'O', 'source_site': 2},
              ],
              'polys': [
                {
                  'centre': 0,
                  'element': 'Si',
                  'faces': [
                    [
                      [-0.5, 0, 0],
                      [0.5, 0, 0],
                      [0, 1, 0]
                    ]
                  ]
                }
              ],
              'bonds': [
                {'i': 0, 'j': 1}
              ]
            }
          },
        _ => <String, dynamic>{
            'kind': 'spectrum',
            'comparison': <String, dynamic>{
              'axis': 'raman-cm-1',
              'wavelengthA': id == 'other' ? '7850' : '5140',
            },
            'points': [
              [100.1, 1],
              [102.2, 2],
              [109.9, -1.5],
              [111.01, 0]
            ],
            'count': 4,
            'x': 'cm⁻¹',
            'y': 'counts',
            'bounds': [100.1, -1.5, 111.01, 2],
            'rawRows': <String, dynamic>{
              'offset': 0,
              'next': null,
              'rows': [
                ['100.10', '1.0000'],
                ['102.20', '2.0000'],
                ['109.90', '-1.5'],
                ['111.01', '0.0']
              ]
            }
          }
      }
    };

class _Offline extends Api {
  _Offline() : super('offline');
  final calls = <_Data>[];
  final stored = <String, _Data>{};
  final sessions = <String, _Data>{};
  final leases = <String, String>{};
  int serial = 0;
  bool browser = false, cancelSave = false, partial = false, expired = false;
  bool verification = false;
  Completer<_Data>? delayed;
  List<_Data> op(String operation) =>
      calls.where((c) => c['op'] == operation).toList();
  _Data row(String id) {
    final handle = 'lease-${++serial}';
    leases[handle] = id;
    return _preview(id, handle);
  }

  _Data save(_Data body) {
    final id = leases[body['handle']]!;
    final item = stored[id] = <String, dynamic>{
      ..._file(id),
      'path': 'F:/synthetic/${_file(id)["name"]}',
      'key': 'saved-$id',
      'sha256': _digest(id)
    };
    return {
      'path': item['path'],
      'item': item,
      'registered': true,
      'handle': body['handle']
    };
  }

  @override
  Future<dynamic> postJson(String path, _Data body) async {
    if (path != '/api/desktop/references' || body['action'] != 'rruff') {
      throw StateError('Unexpected transport: $path');
    }
    calls.add(body);
    final q = body['query'] ?? '';
    final dataset = q == '0000556' ? 'amcsd' : body['dataset'];
    final term = q == '堇青石' ? 'Cordierite' : q;
    switch (body['op']) {
      case 'plan':
        return <String, dynamic>{
          'dataset': dataset,
          'term': term,
          'ambiguous': false
        };
      case 'search':
        if (body['confirm'] != true) throw StateError('Missing consent');
        final id = 'session-${++serial}';
        final items = switch (dataset) {
          'amcsd' => [_file('cif')],
          'ima' => [_file('ima')],
          'packs' => [_file('zip')],
          _ => q == 'absent'
              ? <_Data>[]
              : [_file('zero'), _file('angle'), _file('other')]
        };
        return sessions[id] = <String, dynamic>{
          'session': id,
          'query': q,
          'term': term,
          'dataset': dataset,
          'items': verification ? <_Data>[] : items,
          'next': dataset == 'samples' && q != 'absent' ? 'cursor' : null,
          'advanced': body['advanced'],
          'direct': body['advanced'] != true,
          'access': verification
              ? 'verification'
              : body['advanced'] == true
                  ? 'form'
                  : q == 'absent'
                      ? 'empty'
                      : 'direct',
          'url': '$_host/$term',
          'form': '$_host/odr/amcsd'
        };
      case 'page':
        if (body['id'] != 'cursor') throw StateError('Invalid cursor');
        return <String, dynamic>{
          ...sessions[body['session']]!,
          'items': [_file('angle')],
          'next': null
        };
      case 'fetch':
        if (delayed != null) return delayed!.future;
        if (expired) throw ApiError('预览已过期或参考库已切换，请重新选择。', 400);
        if (browser)
          return <String, dynamic>{
            'access': 'browser',
            'name': _file(body['id'])['name']
          };
        return row(body['id']);
      case 'discard':
        return <String, dynamic>{'discarded': true};
      case 'list':
        return <String, dynamic>{
          'items': stored.values.toList(),
          'more': false
        };
      case 'open':
        final id = (body['key'] as String).substring(6);
        return <String, dynamic>{
          ...row(id),
          'key': body['key'],
          'existing': stored[id],
          'offline': true
        };
      case 'save':
        if (cancelSave) throw const ExportCancelled();
        return save(body);
      case 'saveMany':
        final files = (body['items'] as List).cast<_Data>();
        if (cancelSave) throw const ExportCancelled();
        return <String, dynamic>{
          'items': [
            for (final pair in files.indexed)
              if (partial && pair.$1 == 1)
                <String, dynamic>{
                  'handle': pair.$2['handle'],
                  'error': 'Synthetic conflict'
                }
              else
                save(pair.$2)
          ]
        };
      case 'table':
        return _table(q, body['offset']);
      case 'columns':
        return <String, dynamic>{
          'path': 'F:/synthetic/columns.csv',
          'sha256': _digest('projection'),
          'size': 103,
          'source_sha256': body['sha256']
        };
      case 'members':
        return _zip(q);
      case 'member':
        return row(body['index'] == 1 ? 'angle' : 'zero');
      case 'offer':
        final id = body['filename'] == _angle ? 'angle' : 'zero';
        final r = row(id);
        return <String, dynamic>{
          'handle': r['handle'],
          'name': r['name'],
          'maximum': 1024,
          'stage': 'test.part'
        };
      case 'finish':
        return _preview(leases[body['handle']]!, body['handle']);
    }
    throw StateError('Unexpected call ${body["op"]}');
  }
}

Finder _key(String id) => find.byKey(Key('rruff-$id'));
Future<void> _pump(WidgetTester t) async {
  await t.pump();
  await t.pump(const Duration(milliseconds: 350));
  await t.pump();
}

Future<void> _tap(WidgetTester t, Finder finder) async {
  expect(finder, findsOneWidget);
  await t.ensureVisible(finder);
  await t.pump();
  await t.tap(finder);
  await _pump(t);
}

Future<void> _ctrl(WidgetTester t, LogicalKeyboardKey key) async {
  await t.sendKeyDownEvent(LogicalKeyboardKey.controlLeft);
  await t.sendKeyEvent(key);
  await t.sendKeyUpEvent(LogicalKeyboardKey.controlLeft);
  await _pump(t);
}

Future<_Offline> _start(WidgetTester t,
    {bool english = false,
    double scale = 1,
    void Function(String, String)? onImport,
    String? initialKey,
    String dataset = 'samples',
    Size size = const Size(1400, 950)}) async {
  final api = _Offline();
  if (initialKey != null) {
    final id = initialKey.substring(6);
    api.save(api.row(id));
  }
  addTearDown(api.close);
  t.view.devicePixelRatio = 1;
  t.view.physicalSize = size;
  addTearDown(t.view.resetDevicePixelRatio);
  addTearDown(t.view.resetPhysicalSize);
  await t.pumpWidget(MaterialApp(
      builder: (c, child) => MediaQuery(
          data: MediaQuery.of(c).copyWith(textScaler: TextScaler.linear(scale)),
          child: child!),
      home: Builder(
          builder: (c) => Scaffold(
              body: TextButton(
                  onPressed: () => showRruffDesk(c, api,
                      english: english,
                      dataset: dataset,
                      onImport: onImport,
                      initialKey: initialKey),
                  child: const Text('Launch'))))));
  await _tap(t, find.text('Launch'));
  return api;
}

Future<void> _search(WidgetTester t, String query,
    {bool advanced = false}) async {
  await t.enterText(_key('input'), query);
  if (advanced) {
    await _tap(t, _key('advanced'));
  } else {
    await t.testTextInput.receiveAction(TextInputAction.done);
    await _pump(t);
  }
  expect(_key('consent'), findsOneWidget);
  await _tap(t, _key('confirm'));
  await _pump(t);
}

class _Web {
  _Web(this.t) {
    final messenger = t.binding.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(channel, (call) async {
      calls.add(call);
      if (call.method == 'create') view = call.arguments['view'];
      if (call.method == 'page') {
        if ((call.arguments['script'] as String).contains('"op":"choose"')) {
          choices++;
          return jsonEncode({'state': selectionStatus});
        }
        return jsonEncode(page);
      }
      if (call.method == 'accept') return true;
      return null;
    });
    addTearDown(() => messenger.setMockMethodCallHandler(channel, null));
  }
  static const channel = MethodChannel('crystal/rruff');
  final WidgetTester t;
  final calls = <MethodCall>[];
  int choices = 0;
  String selectionStatus = 'requested';
  String view = '';
  _Data page = {'verification': true};
  Future<void> emit(String method, [_Data data = const {}]) async {
    final msg = channel.codec
        .encodeMethodCall(MethodCall(method, {'view': view, ...data}));
    unawaited(t.binding.defaultBinaryMessenger
        .handlePlatformMessage(channel.name, msg, (_) {}));
    await _pump(t);
  }

  Future<void> loaded(int navigation, int status, {int wait = 0}) async {
    await emit('loaded', {
      'navigation': navigation,
      'status': status,
      'url': '$_host/odr/amcsd',
      'back': false,
      'retryAfter': wait
    });
  }

  Future<void> offer(String name, int serial) => emit('offer', {
        'serial': serial,
        'filename': name,
        'size': 42,
        'origin': '$_host/test/$name'
      });

  Future<void> catalogue(int nav, {bool detail = true}) async {
    page = {
      'state': 'ready',
      'revision': nav * 10,
      'detail': detail,
      'complete': true,
      'records': [
        {
          'record': 'R040081',
          'mineral': 'Cordierite',
          'locality': 'Synthetic location',
          'formula': 'Synthetic formula'
        },
        if (!detail) {'record': 'R040082', 'mineral': 'Cordierite'}
      ],
      'files': [
        if (detail) ...[
          {'name': _zero, 'index': 0, 'kind': 'odr', 'number': '107580'},
          {'name': _angle, 'index': 1, 'kind': 'odr', 'number': '107582'}
        ]
      ]
    };
    await emit('loading', {'navigation': nav});
    await loaded(nav, 200);
    await t.pump(const Duration(milliseconds: 1100));
    await _pump(t);
  }

  Future<void> original(int serial, String number) => emit('offer', {
        'serial': serial,
        'filename': _angle,
        'size': 42,
        'origin': '$_host/odr/view/downloadfile/$number'
      });
}

void main() {
  testWidgets(
      'Human check returns to native samples and one exact file, save and offline reopen',
      (t) async {
    final web = _Web(t);
    final api = await _start(t);
    api.verification = true;
    await _search(t, '堇青石');
    expect(_key('reading'), findsOneWidget);
    expect(web.calls.where((m) => m.method == 'bounds'), isEmpty);
    await web.emit('loading', {'navigation': 1});
    await web.loaded(1, 403);
    expect(find.textContaining('真人验证'), findsOneWidget);
    await web.catalogue(2, detail: false);
    expect(_key('page-files'), findsNothing);
    expect(_key('record-R040081'), findsOneWidget);
    await _tap(t, _key('record-R040081'));
    expect(web.calls.lastWhere((v) => v.method == 'navigate').arguments['url'],
        '$_host/R040081');
    await web.catalogue(3);
    expect(find.text('Synthetic location'), findsOneWidget);
    await t.enterText(_key('filter'), '514 ccw');
    await _pump(t);
    expect(_key('file-107580-odr'), findsNothing);
    await _tap(t, _key('file-107582-odr'));
    await web.original(1, '107580');
    expect(api.op('offer'), isEmpty);
    expect(web.calls.where((c) => c.method == 'cancel'), hasLength(1));
    await _tap(t, _key('file-107582-odr'));
    await web.original(2, '107582');
    expect(api.op('offer').single['officialFile'], '107582');
    expect(api.op('offer').single['selectedRecord'], 'R040081-3');
    await web.emit('complete', {'serial': 2, 'received': 42});
    expect(_key('trace'), findsOneWidget);
    expect(api.stored, isEmpty);
    await _tap(t, _key('save'));
    expect(api.stored.keys, ['angle']);
    await _tap(t, _key('return'));
    await _tap(t, _key('return'));
    expect(_key('record-R040081'), findsOneWidget);
    await _tap(t, _key('downloaded'));
    await _tap(t, find.text(_angle).first);
    expect(_key('trace'), findsOneWidget);
    expect(api.op('search'), hasLength(1));
    await _tap(t, _key('close'));
  });

  testWidgets(
      'Login expiry resumes only the selected official ID once, cancellation rejects late transfers',
      (t) async {
    final web = _Web(t);
    final api = await _start(t, size: const Size(545, 735), scale: 1.6);
    api.verification = true;
    await _search(t, 'R040081.3');
    expect(api.op('search').single['term'], 'R040081-3');
    await web.catalogue(1);
    await _tap(t, _key('record-details'));
    expect(find.text('Synthetic location'), findsOneWidget);
    await _tap(t, find.text('关闭'));
    web.selectionStatus = 'blocked';
    web.page = {'state': 'blocked'};
    await _tap(t, _key('file-107582-odr'));
    expect(web.choices, 1);
    web.selectionStatus = 'requested';
    await web.catalogue(2);
    expect(web.choices, 2);
    await _tap(t, _key('stop'));
    await web.original(1, '107582');
    expect(api.op('offer'), isEmpty);
    await _tap(t, _key('file-107582-odr'));
    await web.original(2, '107582');
    expect(api.op('offer'), hasLength(1));
    await _tap(t, _key('stop'));
    await web.emit('complete', {'serial': 2, 'received': 42});
    expect(api.op('finish'), isEmpty);
    await _tap(t, _key('close'));
  });
  testWidgets('Clearing downloaded files keeps focus for the next local query',
      (t) async {
    final api = await _start(t);
    await _tap(t, _key('downloaded'));
    await t.enterText(_key('input'), 'R040081-3');
    await _tap(t, _key('search'));
    expect(api.op('list').last['query'], 'R040081-3');
    await _tap(t, find.byTooltip('清空'));
    expect(api.op('list').last['query'], '');
    final field = t.widget<TextField>(_key('input'));
    expect(field.focusNode!.hasPrimaryFocus, isTrue);
    // No tap or enterText here: those would refocus a broken field.
    t.testTextInput.enterText('堇青石');
    await _pump(t);
    await t.testTextInput.receiveAction(TextInputAction.done);
    await _pump(t);
    expect(api.op('list').last['query'], '堇青石');
    expect(api.op('search'), isEmpty);
    await _tap(t, _key('close'));
  });

  testWidgets(
      'A library key opens only that local original without an online search',
      (t) async {
    final api = await _start(t, initialKey: 'saved-cif');
    await _pump(t);
    expect(_key('crystal'), findsOneWidget);
    expect(api.op('open').single['key'], 'saved-cif');
    expect(api.op('search'), isEmpty);
    expect(api.op('fetch'), isEmpty);
    await _tap(t, _key('return'));
    expect(find.byKey(const ValueKey('saved-cif')), findsOneWidget);
    await _tap(t, _key('close'));
  });

  testWidgets(
      'Pinned reference compares only compatible X and never enters a save',
      (t) async {
    final api = await _start(t, english: true);
    await _search(t, 'Cordierite');
    await _tap(t, find.byKey(const ValueKey('zero')));
    await _tap(t, _key('pin-trace'));
    await _tap(t, _key('return'));
    await _tap(t, find.byKey(const ValueKey('angle')));
    expect(_key('reference-trace'), findsOneWidget);
    expect(find.textContaining('separate Y'), findsOneWidget);
    final slider = find.byType(RangeSlider);
    final track = t.getRect(slider);
    await t.tapAt(track.centerLeft + Offset(track.width * .27, 0));
    await _pump(t);
    final window = t.widget<RangeSlider>(slider).values;
    expect(window.start, greaterThan(0));
    await _tap(t, find.text('Data'));
    expect(find.text('100.10'), findsOneWidget);
    await _tap(t, find.text('Spectrum'));
    expect(t.widget<RangeSlider>(slider).values, window);
    expect(_key('reference-trace'), findsOneWidget);
    await _tap(t, _key('save'));
    expect(api.stored.keys, ['angle']);
    await _tap(t, _key('return'));
    await _tap(t, find.byKey(const ValueKey('other')));
    expect(t.widget<RangeSlider>(slider).values, const RangeValues(0, 1));
    expect(_key('reference-trace'), findsNothing);
    expect(find.textContaining('Wavelengths differ'), findsOneWidget);
    await _tap(t, _key('pin-trace'));
    expect(find.textContaining('Wavelengths differ'), findsNothing);
    await _tap(t, _key('close'));
  });

  testWidgets(
      'Expired leases require renewed consent and retain the pending queue',
      (t) async {
    final api = await _start(t, english: true);
    await _search(t, 'R040081-3');
    await _tap(t, find.byKey(const ValueKey('zero')));
    await _tap(t, _key('enqueue'));
    api.expired = true;
    await _tap(t, find.byKey(const ValueKey('angle')));
    expect(find.textContaining('Preview expired'), findsOneWidget);
    await _tap(t, _key('recover'));
    expect(_key('consent'), findsOneWidget);
    expect(api.op('search'), hasLength(1));
    api.expired = false;
    await _tap(t, _key('confirm'));
    await _pump(t);
    expect(api.op('search'), hasLength(2));
    await _tap(t, _key('basket'));
    await _tap(t, _key('save-many'));
    expect(api.stored.keys, ['zero']);
    await _tap(t, _key('close'));
  });

  testWidgets(
      'Offline-ready Raman preview remains readable at 200 percent in a narrow window',
      (t) async {
    final api =
        await _start(t, english: true, scale: 2, size: const Size(390, 720));
    await _search(t, 'R040081');
    await t.enterText(_key('filter'), '45-000 ccw R040081-3');
    await t.pump();
    await _tap(t, find.byKey(const ValueKey('angle')));
    await _tap(t, _key('trace'));
    await _tap(t, find.text('Data'));
    expect(find.text('100.10'), findsOneWidget);
    await _tap(t, _key('return'));
    expect(t.widget<TextField>(_key('filter')).controller!.text,
        '45-000 ccw R040081-3');
    expect(api.op('search'), hasLength(1));
    await _tap(t, _key('close'));
  });

  testWidgets(
      'A slow WebView creation remains pending until a real navigation succeeds',
      (t) async {
    final web = _Web(t);
    final api = await _start(t, english: true);
    await _search(t, '0000556', advanced: true);
    await t.pump(const Duration(seconds: 30));
    expect(find.textContaining('Slow response'), findsOneWidget);
    expect(t.widget<FilledButton>(_key('page-files')).onPressed, isNull);
    await _tap(t, _key('reload'));
    await web.emit('loading', {'navigation': 4});
    web.page = {'empty': true};
    await web.loaded(4, 200);
    await t.pump(const Duration(seconds: 1));
    await _pump(t);
    expect(find.textContaining('No matching records reported'), findsOneWidget);
    expect(api.op('offer'), isEmpty);
    await _tap(t, _key('close'));
  });

  testWidgets(
      'A saved import needs an explicit action, protects pending work and exits first',
      (t) async {
    final imports = <(String, String)>[];
    final api = await _start(t, onImport: (path, digest) {
      expect(find.byType(RruffDesk), findsNothing);
      imports.add((path, digest));
    });
    await _search(t, 'R040081');
    await _tap(t, find.byKey(const ValueKey('zero')));
    expect(_key('import'), findsNothing);
    await _tap(t, _key('enqueue'));
    await _tap(t, find.byKey(const ValueKey('angle')));
    await _tap(t, _key('save'));
    expect(imports, isEmpty);
    await _tap(t, _key('import'));
    await _tap(t, _key('keep'));
    expect(imports, isEmpty);
    await _tap(t, _key('import'));
    await _tap(t, _key('discard'));
    await _pump(t);
    expect(imports, [(api.stored['angle']!['path'], _digest('angle'))]);
  });

  testWidgets(
      'Official verification binds the selected direction through a download',
      (t) async {
    final web = _Web(t);
    final api = await _start(t);
    api.browser = true;
    await _search(t, 'R040081-3');
    await _tap(t, find.byKey(const ValueKey('angle')));
    expect(web.view, isNotEmpty);
    expect(t.widget<FilledButton>(_key('page-files')).onPressed, isNull);
    await web.emit('loading', {'navigation': 1});
    await web.loaded(1, 403);
    expect(find.textContaining('真人验证'), findsOneWidget);
    await web.emit('loading', {'navigation': 2});
    web.page = {'files': []};
    await web.loaded(2, 200);
    await web.offer(_zero, 1);
    expect(api.op('offer'), isEmpty);
    expect(web.calls.where((c) => c.method == 'cancel'), hasLength(1));
    await web.offer(_angle, 2);
    await _tap(t, _key('take'));
    await _pump(t);
    expect(api.op('offer'), hasLength(1));
    expect(api.op('offer').single['id'], 'angle');
    expect(
        api.op('offer').single['session'], api.op('fetch').single['session']);
    await web.emit('complete', {'serial': 1, 'received': 42});
    expect(api.op('finish'), isEmpty);
    await web.emit('complete', {'serial': 2, 'received': 42});
    expect(_key('trace'), findsOneWidget);
    expect(api.stored, isEmpty);
    await _tap(t, _key('return'));
    await _tap(t, _key('close'));
  });

  testWidgets(
      'Stale navigation cannot override an active rate limit on the official form',
      (t) async {
    final web = _Web(t);
    final api =
        await _start(t, english: true, scale: 2, size: const Size(480, 780));
    await _search(t, '0000556', advanced: true);
    expect(web.view, isNotEmpty);
    await web.emit('loading', {'navigation': 1});
    await web.emit('loading', {'navigation': 2});
    await web.loaded(2, 429, wait: 37);
    await web.loaded(1, 200);
    expect(find.textContaining('Rate limited'), findsOneWidget);
    expect(t.widget<IconButton>(_key('reload')).onPressed, isNull);
    expect(t.widget<IconButton>(_key('form')).onPressed, isNull);
    await web.offer(_angle, 1);
    expect(api.op('offer'), isEmpty);
    await t.pump(const Duration(seconds: 38));
    await _tap(t, _key('form'));
    expect(web.calls.lastWhere((c) => c.method == 'navigate').arguments['url'],
        '$_host/odr/amcsd');
    await web.emit('loading', {'navigation': 3});
    web.page = {'filled': true};
    await web.loaded(3, 200);
    await t.pump(const Duration(seconds: 1));
    await _pump(t);
    final script = web.calls
        .lastWhere((c) => c.method == 'page')
        .arguments['script'] as String;
    expect(script, contains('"term":"0000556"'));
    expect(script, contains('"advanced":true'));
    expect(find.textContaining('Check the term'), findsOneWidget);
    await _tap(t, _key('close'));
  });

  testWidgets(
      'A user can drop the bound attachment and explicitly reselect on RRUFF',
      (t) async {
    final web = _Web(t);
    final api = await _start(t);
    api.browser = true;
    await _search(t, 'R040081');
    await _tap(t, find.byKey(const ValueKey('angle')));
    await web.emit('loading', {'navigation': 1});
    web.page = {
      'files': [
        {'index': 1, 'name': _zero},
        {'index': 2, 'name': _angle}
      ]
    };
    await web.loaded(1, 200);
    await _tap(t, _key('reselect'));
    await _tap(t, _key('page-files'));
    await t.enterText(_key('page-filter'), '0-000');
    await t.pump();
    expect(find.text(_angle), findsNothing);
    web.page = {'requested': true};
    await _tap(t, find.text(_zero));
    await web.offer(_zero, 1);
    await _tap(t, _key('take'));
    await _pump(t);
    expect(api.op('offer'), hasLength(1));
    expect(api.op('offer').single.containsKey('id'), isFalse);
    await web.emit('complete', {'serial': 1, 'received': 42});
    await _tap(t, _key('save'));
    expect(api.stored.keys, ['zero']);
    await _tap(t, _key('close'));
  });

  testWidgets(
      'Wide results use exact suffix, wavelength and orientation, with a retained queue',
      (t) async {
    final api = await _start(t);
    await t.enterText(_key('input'), '堇青石');
    await t.testTextInput.receiveAction(TextInputAction.done);
    await _pump(t);
    expect(find.text('堇青石  →  Cordierite'), findsOneWidget);
    expect(api.op('search'), isEmpty);
    await _tap(t, _key('confirm'));
    await _pump(t);
    expect(_key('split'), findsOneWidget);
    await _tap(t, _key('more'));
    expect(find.byKey(const ValueKey('angle')), findsOneWidget);
    expect(_key('more'), findsNothing);
    await t.enterText(_key('filter'), 'R040081-3 514 nm 45-000 ccw');
    await t.pump();
    expect(find.byKey(const ValueKey('other')), findsNothing);
    expect(find.byKey(const ValueKey('zero')), findsNothing);
    await _tap(t, find.byKey(const ValueKey('angle')));
    expect(_key('trace'), findsOneWidget);
    expect(t.getTopLeft(_key('trace')).dx,
        greaterThan(t.getTopLeft(_key('filter')).dx));
    // Windows must expose both panes, even when the preview replaces
    // the empty prompt in a single update while the same list is mounted.
    bool announces(String pane, String text) {
      final region = t.getSemantics(_key('pane-$pane'));
      bool found = false;
      bool visit(SemanticsNode node) {
        found = node.label.contains(text) || node.value.contains(text);
        if (!found) node.visitChildren(visit);
        return !found;
      }

      region.visitChildren(visit);
      return found;
    }

    expect(announces('results', 'R040081-3 514 nm 45-000 ccw'), isTrue);
    expect(announces('preview', '选择位置并下载'), isTrue);
    expect(announces('results', '选择位置并下载'), isFalse);
    // Read the painted text bounds, not the full width of the flex cell.
    Rect numberBounds(String text) {
      final rich = find.text(text);
      final node = t.renderObject<RenderParagraph>(rich);
      final box = node
          .getBoxesForSelection(
              TextSelection(baseOffset: 0, extentOffset: text.length))
          .first;
      return box.toRect().shift(t.getTopLeft(rich));
    }

    final plot = t.getRect(_key('trace'));
    expect(numberBounds('100.100').left, closeTo(plot.left, 1));
    expect(numberBounds('111.010').right, closeTo(plot.right, 1));
    expect(numberBounds('cm⁻¹').center.dx, closeTo(plot.center.dx, 1));
    await _tap(t, find.text('原始数据'));
    expect(find.text('100.10'), findsOneWidget);
    expect(announces('preview', '选择位置并下载'), isTrue);
    await _tap(t, _key('enqueue'));
    expect(_key('basket'), findsOneWidget);
    await t.enterText(_key('filter'), '0-000');
    await t.pump();
    await _tap(t, find.byKey(const ValueKey('zero')));
    await _tap(t, _key('enqueue'));
    expect(api.op('discard'), isEmpty);
    await _tap(t, _key('close'));
    expect(_key('unsaved'), findsOneWidget);
    await _tap(t, _key('keep'));
    await _tap(t, _key('basket'));
    api.cancelSave = true;
    await _tap(t, _key('save-many'));
    expect(find.text('已取消保存。'), findsOneWidget);
    expect(api.stored, isEmpty);
    api.cancelSave = false;
    api.partial = true;
    await _tap(t, _key('save-many'));
    expect(find.textContaining('Synthetic conflict'), findsOneWidget);
    expect(api.stored.keys, ['angle']);
    await _tap(t, _key('save-many'));
    expect(api.stored.keys, ['angle', 'zero']);
    await _tap(t, _key('return'));
    expect(t.widget<TextField>(_key('filter')).controller!.text, '0-000');
    await _tap(t, _key('close'));
    expect(find.byType(RruffDesk), findsNothing);
  });

  testWidgets(
      'CIF preview ties picks to source rows, keeps the camera and drops it on another lease',
      (t) async {
    final api = await _start(t);
    await _search(t, '0000556');
    final item = find.byKey(const ValueKey('cif'));
    await _tap(t, item);
    final canvas = _key('crystal');
    Struct3View scene() => t.widget<Struct3View>(canvas);
    final camera = scene().camera;
    expect(find.textContaining('5.000(4)'), findsOneWidget);
    expect(find.textContaining('部分占位'), findsOneWidget);
    final bounds = t.getRect(canvas);
    final points = projectGeometry(
        scene().geometry, camera, bounds.width, bounds.height,
        radiusScale: scene().style.radiusScale);
    for (final i in [0, 1]) {
      final p = points.singleWhere((v) => v.index == i);
      await t.tapAt(bounds.topLeft + Offset(p.x, p.y));
      await _pump(t);
    }
    expect(scene().order, [0, 1]);
    expect(find.textContaining('1.000 Å'), findsOneWidget);
    await t.drag(canvas, const Offset(44, -9));
    await _pump(t);
    final yaw = camera.yaw;
    await _tap(t, find.byTooltip('配位多面体'));
    expect(scene().order, [0, 1]);
    await _tap(t, find.text('原文'));
    await _tap(t, find.text('来源与校验'));
    expect(find.textContaining('部分占位'), findsWidgets);
    expect(find.textContaining('5.000(4)'), findsOneWidget);
    await _tap(t, find.text('三维结构'));
    expect(scene().camera, same(camera));
    expect(scene().camera.yaw, yaw);
    expect(scene().style, StructStyle.polyhedra);
    expect(scene().order, [0, 1]);
    expect(find.byTooltip('在原子表中定位'), findsOneWidget);
    final locate = find.bySemanticsLabel('在原子表中定位');
    expect(locate, findsOneWidget);
    expect(t.getSize(find.byKey(const Key('viewer-measurement-table'))),
        const Size(34, kMinInteractiveDimension));
    await _tap(t, locate);
    final grid = t.widget<DataTable>(find.byType(DataTable));
    expect(grid.rows.where((r) => r.selected), hasLength(2));
    await _tap(t, find.text('O1'));
    expect(scene().highlight, {1, 2},
        reason: 'One asymmetric site can generate several atoms');
    expect(scene().order, [0, 1]);
    await _ctrl(t, LogicalKeyboardKey.keyZ);
    expect(scene().order, [0]);
    await _ctrl(t, LogicalKeyboardKey.keyY);
    expect(scene().order, [0, 1]);
    await _tap(t, _key('return'));
    await _tap(t, item);
    expect(scene().camera, isNot(same(camera)));
    expect(scene().order, isEmpty);
    expect(api.stored, isEmpty);
    await _tap(t, _key('close'));
  });

  for (final english in [true, false]) {
    testWidgets(
        'Narrow 200 percent CIF save, keyboard return and offline reopen (English $english)',
        (t) async {
      final api = await _start(t,
          english: english, scale: 2, size: const Size(460, 830));
      await _search(t, '0000556');
      expect(_key('split'), findsNothing);
      await _tap(t, find.byKey(const ValueKey('cif')));
      expect(_key('crystal'), findsOneWidget);
      await t.drag(_key('crystal'), const Offset(25, -15));
      await t.pump();
      await _tap(t, find.text(english ? 'Atom sites' : '原子位点'));
      expect(find.text('0.120(4)'), findsOneWidget);
      await _tap(t, find.text(english ? 'Text' : '原文'));
      expect(
          find.textContaining('_database_code_amcsd 0000556'), findsOneWidget);
      api.cancelSave = true;
      await _tap(t, _key('save'));
      expect(api.stored, isEmpty);
      api.cancelSave = false;
      await _ctrl(t, LogicalKeyboardKey.keyS);
      expect(api.op('save'), hasLength(2),
          reason: '${FocusManager.instance.primaryFocus}');
      expect(api.stored.keys, ['cif']);
      await t.sendKeyEvent(LogicalKeyboardKey.escape);
      await _pump(t);
      expect(find.byKey(const ValueKey('cif')), findsOneWidget);
      await _tap(t, _key('downloaded'));
      await _tap(t, find.byKey(const ValueKey('saved-cif')));
      expect(_key('crystal'), findsOneWidget);
      await _tap(t, _key('return'));
      expect(api.op('list'), hasLength(1));
      expect(api.op('search'), hasLength(1));
      expect(api.op('open'), hasLength(1));
      expect(find.byKey(const ValueKey('saved-cif')), findsOneWidget);
      await _tap(t, _key('close'));
    });
  }

  testWidgets(
      'Cancelling a late attachment leaves a new verified empty response intact',
      (t) async {
    final api = await _start(t);
    await _search(t, 'R040081-3');
    api.delayed = Completer<_Data>();
    await _tap(t, find.byKey(const ValueKey('angle')));
    await _tap(t, _key('stop'));
    await _ctrl(t, LogicalKeyboardKey.keyL);
    await _search(t, 'absent');
    expect(_key('empty'), findsOneWidget);
    final late = api.row('angle');
    api.delayed!.complete(late);
    await _pump(t);
    expect(api.op('discard').last['handle'], late['handle']);
    expect(_key('trace'), findsNothing);
    expect(_key('empty'), findsOneWidget);
    await _tap(t, _key('close'));
  });

  testWidgets('A filtered archive reopens at the selected directory entry',
      (t) async {
    final api = await _start(t, dataset: 'packs', size: const Size(640, 780));
    await _tap(t, _key('search'));
    await _tap(t, _key('confirm'));
    await _pump(t);
    await _tap(t, find.byKey(const ValueKey('zip')));
    await t.enterText(_key('member-filter'), 'R040081-3 45-000 ccw');
    await t.testTextInput.receiveAction(TextInputAction.done);
    await _pump(t);
    await _tap(t, _key('member-1'));
    expect(_key('trace'), findsOneWidget);
    expect(api.op('member').single['index'], 1);
    await _tap(t, _key('return'));
    expect(t.widget<TextField>(_key('member-filter')).controller!.text,
        'R040081-3 45-000 ccw');
    expect(_key('member-0'), findsNothing);
    await _tap(t, _key('close'));
    await _tap(t, _key('discard'));
    expect(find.byType(RruffDesk), findsNothing);
  });

  testWidgets('IMA table original remains selected while filtering or paging',
      (t) async {
    final api = await _start(t, dataset: 'ima', english: true);
    await _search(t, 'Cordierite');
    await _tap(t, find.byKey(const ValueKey('ima')));
    await _tap(t, _key('member-next'));
    expect(find.text('Synthetic 99'), findsOneWidget);
    await t.enterText(_key('member-filter'), '堇青石');
    await t.testTextInput.receiveAction(TextInputAction.done);
    await _pump(t);
    expect(api.op('table').last['offset'], 0, reason: '${api.op("table")}');
    expect(find.text('Synthetic 0'), findsOneWidget);
    await _tap(t, _key('columns'));
    await _tap(t, _key('column-0'));
    await _tap(t, _key('columns-save'));
    expect(api.op('columns').single['columns'], [1]);
    expect(api.op('columns').single['query'], '堇青石');
    expect(api.op('columns').single['sha256'], _digest('ima'));
    expect(api.stored, isEmpty);
    expect(find.textContaining('Exported 1 column, 1 record'), findsOneWidget);
    expect(_key('temporary'), findsOneWidget);
    await _tap(t, _key('save'));
    expect(api.op('save').single['name'], 'IMA.csv');
    expect(api.op('table').last['handle'], api.op('save').single['handle']);
    await _tap(t, _key('close'));
  });
}
