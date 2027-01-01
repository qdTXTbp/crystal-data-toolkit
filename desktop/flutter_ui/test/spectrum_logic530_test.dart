import 'dart:async';
import 'dart:math' as math;
import 'package:crystal_ui/ui/spectrum_document.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'studio_workflow_test.dart' show StudioApi, start;
import 'spectrum_editing_test.dart' show live;

class _LateApi extends StudioApi {
  final outstanding = <Completer<void>>[];
  final stopped = <String>[];

  @override
  Future<dynamic> postJson(String path, JsonMap body) async {
    if (body['action'] == 'cancel') {
      stopped.add(body['target_id']);
      return {'cancelled': false};
    }
    final data = await super.postJson(path, body);
    if (body['action'] == 'preview') {
      final release = Completer<void>();
      outstanding.add(release);
      await release.future;
    }
    return data;
  }
}

class _DamagedReceipt extends StudioApi {
  bool damaged = true;
  @override
  Future<dynamic> postJson(String path, JsonMap body) async {
    final reply = await super.postJson(path,body);
    return body['action']=='archive' && damaged
        ? <String,dynamic>{...reply, 'review_sha256':'other-preview'}
        : reply;
  }
}

void main() {
  test('A mismatched archive acknowledgement keeps the same applied draft for retry', () async {
    final api = _DamagedReceipt();
    final published = <String>[];
    final d = SpectrumDocument(api:api, project:'p', asset:api.files.first,
        onArchived:(data)=>published.add(data.result!));
    addTearDown(api.close);
    addTearDown(d.dispose);
    await d.open();
    await d.calculate();
    d.apply();
    final accepted=d.applied;
    await d.archive();
    expect(d.task!.state,'failed');
    expect(d.applied,same(accepted));
    expect(d.canArchive,isTrue);
    expect(published,isEmpty);
    d.history(false);
    d.history(true);
    api.damaged=false;
    await d.archive();
    final sent=api.calls.where((b)=>b['action']=='archive').toList();
    expect(sent.length,2);
    expect(sent.first['request_id'],isNot(sent.last['request_id']));
    expect(sent.first['submission_id'],accepted!.raw['request_id']);
    expect(sent.last['submission_id'],sent.first['submission_id']);
    expect(published,hasLength(1));
    expect(d.applied,isNull);
    expect(d.task!.state,'done');
  });
  test('A superseded preview cannot replace a newer curve or report a late error', () async {
    final api = _LateApi();
    final d = SpectrumDocument(api: api, project: 'p', asset: api.files.first);
    addTearDown(api.close);
    addTearDown(d.dispose);
    await d.open();
    final first = d.calculate();
    final old = d.task!;
    expect(d.running, isTrue);
    expect(d.controlsLocked, isFalse);
    expect(d.setRange(414, 490), isTrue);
    expect(old.state, 'cancelled');
    final second = d.calculate();
    final secondId = d.task!.request;
    d.configure({'distance': 16.0});
    final current = d.calculate();
    await Future<void>.delayed(Duration.zero);
    expect(api.stopped, [old.request, secondId]);
    expect(api.outstanding.length, 3);
    api.outstanding.last.complete();
    await current;
    final active = d.preview!;
    expect(active.range, (414.0,490.0));
    expect(d.canApply,isTrue);
    api.outstanding[0].complete();
    api.outstanding[1].completeError(StateError('retired'));
    await Future.wait([first,second]);
    expect(d.preview, same(active));
    expect(d.error, isNull);
    expect(d.task!.state,'done');
    d.configure({'distance': 17.0});
    expect(d.lastPlot, same(active));
    expect(d.canApply, isFalse);
    expect(d.canArchive, isFalse);
    final pending = d.calculate();
    await Future<void>.delayed(Duration.zero);
    d.editBounds('x','435');
    api.outstanding.last.complete();
    await pending;
    expect(d.preview, isNull);
    expect(d.canApply, isFalse);
  });

  test('Block extrema keep narrow peaks across irregular and partial pixel bins', () {
    final random = math.Random(530);
    final y = List.generate(100000, (i) => i % 64 == 63 ? 999.0 : random.nextDouble());
    y[64] = -1000;
    final t = SpectrumTrace.from({'x':List.generate(y.length,(i)=>i*i),'y':y,'role':'input'});
    for (var k=0;k<160;k++) {
      final a = random.nextInt(y.length - 2300);
      final b = a + 1 + random.nextInt(2299);
      final result=t.extrema(a,b);
      final slice = y.sublist(a,b);
      expect(result.$1, a + slice.indexOf(slice.reduce(math.min)));
      expect(result.$2, a + slice.indexOf(slice.reduce(math.max)));
    }
    expect(t.extrema(63,128),(64,63));
    expect(t.y, y);
  });

  testWidgets('Escape aborts a range gesture, double-click resets only zoom', (t) async {
    await start(t, StudioApi());
    final d=live(t);
    final canvas=find.byKey(const Key('studio-spectrum-canvas'));
    final box=t.getRect(canvas);
    final begin=box.center, end=begin+Offset(box.width*.18,0);
    final before=d.range;
    final a=await t.startGesture(begin);
    await a.moveTo(end);
    await t.pump();
    await t.sendKeyEvent(LogicalKeyboardKey.escape);
    await a.up();
    await t.pumpAndSettle();
    expect(d.range,before);
    expect(d.hasChanges,isFalse);
    d.zoom=(425.0, 545.0);
    d.update();
    await t.pumpAndSettle();
    await t.tapAt(begin);
    await t.pump(const Duration(milliseconds:80));
    await t.tapAt(begin);
    await t.pumpAndSettle();
    expect(d.zoom,isNull);
    expect(d.range,before);
    expect(t.takeException(),isNull);
  });
}
