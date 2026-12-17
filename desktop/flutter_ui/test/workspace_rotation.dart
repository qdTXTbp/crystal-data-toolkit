// Release / Profile probe. Drive the existing project page and the real gesture
// recognizers. A pulse only counts if its painter has a new camera orientation.
import 'dart:async';
import 'dart:io';
import 'dart:math' as math;
import 'package:crystal_ui/api.dart';
import 'package:crystal_ui/ui/crystal_sync.dart';
import 'package:crystal_ui/ui/mol3d.dart';
import 'package:crystal_ui/ui/projects.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/scheduler.dart';
import 'windows_performance.dart' as perf;

Element? _find(Element root, bool Function(Widget) matches) {
  Element? result;
  void visit(Element e) {
    if (result != null || !e.mounted) return;
    if (matches(e.widget)) {
      result = e;
    } else {
      e.visitChildren(visit);
    }
  }

  visit(root);
  return result;
}

Future<Element> _wait(String label, bool Function(Widget) test,
    {Element? inside}) async {
  final watch = Stopwatch()..start();
  while (watch.elapsed < const Duration(seconds: 60)) {
    await perf.binding.endOfFrame;
    final found = _find(inside ?? perf.binding.rootElement!, test);
    if (found != null) return found;
    await Future<void>.delayed(const Duration(milliseconds: 40));
  }
  throw StateError('未找到结构测量目标 · $label');
}

final _clock = Stopwatch()..start();
int _pointer = 173000;
Offset _center(RenderBox box) {
  final xy = box.localToGlobal(box.size.center(Offset.zero));
  final hit = HitTestResult();
  perf.binding.hitTestInView(
      hit, xy, perf.binding.platformDispatcher.views.single.viewId);
  if (!hit.path.any((e) => e.target == box)) {
    throw StateError('结构控件被遮挡或未命中');
  }
  return xy;
}

void _down(Offset xy) => perf.binding.handlePointerEvent(PointerDownEvent(
    timeStamp: _clock.elapsed, pointer: ++_pointer, position: xy));
void _up(Offset xy) => perf.binding.handlePointerEvent(
    PointerUpEvent(timeStamp: _clock.elapsed, pointer: _pointer, position: xy));

Future<void> _button(Element root, String caption) async {
  final text =
      await _wait(caption, (w) => w is Text && w.data == caption, inside: root);
  await Scrollable.ensureVisible(text, alignment: .5);
  await Future<void>.delayed(const Duration(milliseconds: 400));
  await perf.binding.endOfFrame;
  final point = _center(text.findRenderObject() as RenderBox);
  _down(point);
  await Future<void>.delayed(const Duration(milliseconds: 48));
  _up(point);
}

Future<Map<String, dynamic>> _rotate(
    Element scene, bool orbit, int bonds) async {
  await Future<void>.delayed(const Duration(milliseconds: 600));
  await perf.binding.endOfFrame;
  final canvas = await _wait(
      '结构绘图', (w) => w is CustomPaint && w.painter != null,
      inside: scene);
  final box = canvas.findRenderObject() as RenderCustomPaint;
  final size = box.size;
  if (size.shortestSide < 150) throw StateError('结构绘制区太小');
  final origin = _center(box);
  // Read the actual renderer supplied to RenderCustomPaint. No camera mutation.
  (double, double) angles() {
    final dynamic painter = box.painter!;
    if (orbit) {
      final pose = painter.pose as CrystalPose;
      return (pose.yaw, pose.pitch);
    }
    final camera = painter.cam as Camera3;
    return (camera.yaw, camera.pitch);
  }

  var last = angles();
  var lastPainter = box.painter;
  final frames = <int>{};
  final done = Completer<void>();
  final radius = math.min(155.0, size.width * .35);
  int attempted = 0;
  var finger = origin;
  final ticker = Ticker((elapsed) {
    if (done.isCompleted) return;
    if (elapsed >= perf.warmup + perf.measure) {
      done.complete();
      return;
    }
    final t = elapsed.inMicroseconds / 1e6;
    final pos =
        origin + Offset(radius * math.sin(t * 65 / radius), 25 * math.sin(t));
    final delta = pos - finger;
    if (delta == Offset.zero) return;
    finger = pos;
    perf.binding.handlePointerEvent(PointerMoveEvent(
        timeStamp: _clock.elapsed,
        pointer: _pointer,
        position: pos,
        delta: delta));
    final number = perf.frame;
    final measuring = elapsed >= perf.warmup;
    if (measuring) attempted++;
    perf.binding.addPostFrameCallback((_) {
      if (done.isCompleted) return;
      if (!box.attached || box.size != size) {
        done.completeError(StateError('旋转时绘图区变化'));
        return;
      }
      final next = angles();
      if (measuring && box.painter != lastPainter && next != last)
        frames.add(number);
      lastPainter = box.painter;
      last = next;
    });
  });
  _down(origin);
  try {
    ticker.start();
    await done.future.timeout(const Duration(seconds: 32));
  } finally {
    ticker.dispose();
    _up(finger);
  }
  if (frames.length < 2) throw StateError('结构拖动未产生有效镜头变化');
  await perf.waitFrame(frames.last);
  final summary = perf.summarize(perf.timings, frames);
  return {
    ...summary,
    'scope': orbit ? 'ProjectsDialog/CrystalSync' : 'HomePage/Struct3View',
    'input': 'synthetic-cif-pointer-drag',
    'bonds': bonds,
    'pointer_moves': attempted,
    'camera_frames': frames.length,
    'logical_width': size.width,
    'logical_height': size.height
  };
}

Future<Map<String, dynamic>> workspaceRotations(Api api) async {
  if (!Platform.isWindows || kDebugMode)
    throw StateError('仅允许 Windows Release 或 Profile 测量');
  final path = Platform.environment['CRYSTAL_PERF_CIF']!;
  final home =
      await _wait('科研工作台', (w) => w is ProjectsDialog && w.onOpenTool != null);
  final state = (home as StatefulElement).state as ProjectsState;
  await state.flushLayout();
  const base = '/api/desktop/project';
  final created =
      await api.postJson('$base/create', {'name': '合成晶胞 · 1000 Si/O'});
  final id = created['id'] as String;
  final imported = await api.postJson('$base/import', {
    'project': id,
    'kind': 'structure',
    'paths': [path]
  });
  if (imported['added'].length != 1 || imported['errors'].isNotEmpty) {
    throw StateError('合成晶胞未能归档');
  }
  final asset = imported['added'].single['id'];
  await state.reloadLibrary();
  final menu = await _wait(
      '选择合成样品',
      (w) =>
          w is DropdownButton<String> &&
          w.onChanged != null &&
          w.items!.any((item) => item.value == id),
      inside: home);
  (menu.widget as DropdownButton<String>).onChanged!(id);
  await _wait(
      '合成样品生效',
      (w) =>
          w is DropdownButton<String> && w.value == id && w.onChanged != null,
      inside: home);
  if (state.id != id ||
      state.layout.find(state.layout.active)?.asset != asset) {
    throw StateError('当前文档不是本次合成晶胞');
  }
  await _button(home, '晶胞视角');
  final sync = await _wait('晶胞视角', (w) => w is CrystalSync);
  final panel =
      (sync.widget as CrystalSync).data['projection']['panels'].single;
  if (panel['atoms'].length != 1000) throw StateError('投影位点数不足 1000');
  final detector =
      await _wait('晶胞手势', (w) => w.key == const Key('orbit-0'), inside: sync);
  final orbit = await _rotate(detector, true, 0);
  await _button(sync, '关闭');
  await Future<void>.delayed(const Duration(milliseconds: 500));
  await _button(home, '在工作区打开');
  final solid =
      await _wait('工作台球棍视图', (w) => w is Struct3View && w.onDrag != null);
  final view = solid.widget as Struct3View;
  if (view.geometry.atoms.length != 1000 ||
      view.style != StructStyle.ballStick) {
    throw StateError('球棍样式或原子数量不符');
  }
  final ball = await _rotate(solid, false, view.geometry.bonds.length);
  return {'crystal_sync': orbit, 'ball_stick': ball};
}
