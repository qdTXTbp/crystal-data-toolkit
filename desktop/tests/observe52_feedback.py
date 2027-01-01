"""Optional warm UI feedback trial in a separate private Release process.

Only the staged test entry point is instrumented. No measurement is taken
from HTTP reply times or the delivery time of a batched FrameTiming callback.
"""
import json
import math
from pathlib import Path
import statistics
import uuid


ACTIONS = {
    "show-sheet": "数据",
    "hide-sheet": "图谱",
    "preprocess": "光谱预处理",
    "peaks": "找峰",
    "fit": "分峰拟合",
}
WARMUP = 3
ROUNDS = 40
LIMIT_US = 200_000
FIRST_INPUT = "704b25c777d0c3382177847a5a0c7dfc3c2687bbf5d1ba462a890323cc64ed13"


DART = r"""
final _measureFeedback = Platform.environment['CRYSTAL_UI_FEEDBACK']=='1';

Element? _locate(Element? parent, bool Function(Widget) match) {
  Element? found;
  void visit(Element child) {
    if (found!=null || !child.mounted) return;
    if (match(child.widget)) {
      found = child;
    } else {
      child.visitChildren(visit);
    }
  }
  parent?.visitChildren(visit);
  return found;
}

// Only accept a marker on a laid-out render surface at its hit-testable center.
Offset? _centerIfVisible(Element? element) {
  final box = element?.findRenderObject();
  if (box is! RenderBox || !box.attached || !box.hasSize || box.size.isEmpty) return null;
  final xy = box.localToGlobal(box.size.center(Offset.zero));
  final hit = HitTestResult();
  perf.binding.hitTestInView(hit,xy,perf.binding.platformDispatcher.views.single.viewId);
  return hit.path.any((entry)=>entry.target==box) ? xy : null;
}

Future<Map> _feedbackTrial(Element home, SpectrumDocument doc, String sha) async {
  final clock = Stopwatch()..start();
  int wall()=>DateTime.now().microsecondsSinceEpoch;
  final anchor = wall()-clock.elapsedMicroseconds;
  final observations = <Map<String,dynamic>>[];
  final actions = [
    ('show-sheet','trace-sheet','数据'),
    ('hide-sheet','trace-sheet','图谱'),
    ('preprocess','run-preprocess','光谱预处理'),
    ('peaks','run-peaks','找峰'),
    ('fit','run-fit','分峰拟合'),
  ];
  void source() {
    if (!home.mounted || doc.frozen || doc.hasDraft || doc.recovery!=null ||
        doc.autoPreview || doc.preview!=null || doc.running || doc.error!=null ||
        doc.persistenceError!=null || doc.original?.source['sha256']!=sha ||
        doc.input.x.length!=100000 || doc.selectedCount!=100000 || doc.channel!=0) {
      throw StateError('Unexpected document, analysis or draft state');
    }
  }
  Element? find(bool Function(Widget) match)=>_locate(home,match);
  Element? sheet()=>find((w)=>w is SpectrumSheet && w.doc==doc);
  Element? plot()=>find((w)=>w is GestureDetector && w.key==const Key('studio-spectrum-canvas'));
  double plotHeight() {
    final box=plot()?.findRenderObject();
    return box is RenderBox && box.hasSize ? box.size.height : 0;
  }
  Element? action(String key)=>find((w)=>w is StudioAction && w.key==Key(key) && w.onPressed!=null);
  int pointer = 901000;
  const warmup = 3, rounds = 40;
  for (var round=0;round<warmup+rounds;round++) {
    for (final (name,key,label) in actions) {
      phase = 'feedback $name $round';
      // Exclude pauses and hit-test preparation from each measured click.
      await Future<void>.delayed(const Duration(milliseconds:260));
      await perf.binding.endOfFrame;
      source();
      final target = action(key);
      final xy = _centerIfVisible(target);
      final oldHeight = plotHeight();
      final isSheet = key=='trace-sheet';
      final show = name=='show-sheet';
      // Since 5.2.3 the footer is a reversible action ("数据表" /
      // "返回图谱"), not a selected toolbar tab. Also require the actual
      // sheet or enlarged plot below, never time the caption alone.
      bool matches(Element? element, bool active) {
        if (element==null) return false;
        final item = element.widget as StudioAction;
        if (isSheet && (item.caption=='数据表' || item.caption=='返回图谱')) {
          return item.caption==(active ? '返回图谱' : '数据表');
        }
        return item.selected==active;
      }
      if (xy==null || !matches(target,isSheet && !show) ||
          ((sheet()!=null)!=(isSheet && !show)) ||
          (!isSheet && doc.inspectTool==name)) {
        throw StateError('Missing, covered or stale starting control');
      }
      bool changed() {
        final control = action(key);
        if (!matches(control,!isSheet || show)) return false;
        if (isSheet && !show) {
          return sheet()==null && plotHeight()>oldHeight &&
              _centerIfVisible(plot())!=null;
        }
        final holder = isSheet ? sheet() :
            find((w)=>w is SpectrumInspector && w.doc==doc);
        if (!isSheet && doc.inspectTool!=name) return false;
        final header = _locate(holder,(w)=>isSheet ?
            w is StudioAction && w.caption==label && w.selected :
            w is StudioHeading && w.label==label);
        return _centerIfVisible(_locate(header,(w)=>w is Text && w.data==label))!=null;
      }
      // Observe after the normal render pipeline. Never synthesize frames to
      // discover a changed state, and never use the timings callback arrival time.
      final match = Completer<int>();
      final previous = perf.frame;
      int seen = 0;
      void inspect(Duration _) {
        if (match.isCompleted) return;
        try {
          seen++;
          if (changed()) {
            match.complete(perf.frame);
          } else {
            perf.binding.addPostFrameCallback(inspect);
          }
        } catch(e,stack) {
          match.completeError(e,stack);
        }
      }
      perf.binding.addPostFrameCallback(inspect);
      final id = ++pointer;
      final started = wall();
      final monotonic = clock.elapsedMicroseconds;
      perf.binding.handlePointerEvent(PointerDownEvent(
        pointer:id, position:xy, kind:ui.PointerDeviceKind.mouse, timeStamp:clock.elapsed));
      perf.binding.handlePointerEvent(PointerUpEvent(
        pointer:id, position:xy, kind:ui.PointerDeviceKind.mouse, timeStamp:clock.elapsed));
      final submitted = wall();
      final number = await match.future.timeout(const Duration(seconds:5));
      final markerTime = wall();
      final markerElapsed = clock.elapsedMicroseconds - monotonic;
      source();
      if (number<=previous) throw StateError('No new frame for feedback');
      observations.add({
        'action':name,'round':round+1,'warmup':round<warmup,'label':label,
        'target_xy':[xy.dx,xy.dy],'frame_before':previous,'frame':number,
        'frames_checked':seen,'down_wall_us':started,'submitted_wall_us':submitted,
        'marker_wall_us':markerTime,'marker_monotonic_us':markerElapsed,
        'clock_offset_us':started-monotonic-anchor,
      });
    }
  }
  // Timings are batched. Join by Flutter frame ID after all input is complete.
  await perf.waitFrame(observations.last['frame'] as int);
  final byFrame = {for(final frame in perf.timings) frame.frameNumber:frame};
  for(final sample in observations) {
    final frame=byFrame[sample['frame']];
    if(frame==null)throw StateError('Missing raster frame for $sample');
    final finish=frame.timestampInMicroseconds(ui.FramePhase.rasterFinishWallTime);
    sample.addAll({
      'raster_wall_us':finish,
      'raster_us':frame.timestampInMicroseconds(ui.FramePhase.rasterFinish),
      'duration_us':finish-(sample['down_wall_us'] as int),
    });
  }
  return {'sha256':sha,'points':doc.input.x.length,'warmup_rounds':warmup,
    'rounds':rounds,'samples':observations};
}
"""


def install(ui):
    """Instrument the temporary v5.2 Release driver, after adapting both import paths."""
    path = ui / "test/workspace_performance.dart"
    source = path.read_text(encoding="utf8")

    def insert(before, addition):
        nonlocal source
        if source.count(before) != 1:
            raise ValueError("Unexpected Release driver at " + before)
        source = source.replace(before, addition + "\n" + before)

    insert("final small=Platform.environment", """
import 'package:crystal_ui/ui/spectrum_document.dart';
import 'package:crystal_ui/ui/spectrum_sheet.dart';
import 'package:crystal_ui/ui/spectrum_inspector.dart';
import 'package:crystal_ui/ui/studio_controls.dart';
""")
    insert("String phase = 'launch';", DART)
    insert("  final box=area.findRenderObject() as RenderBox;", """
  if(_measureFeedback) {
    final result = await _feedbackTrial(root,doc,item['sha256'] as String);
    await state.flushLayout();
    return result;
  }""")
    insert("    final values = records.map", """
    if(_measureFeedback) {
      if(!small || items.length!=1 || guard.changed || failures.isNotEmpty ||
          view.physicalSize!=size || view.devicePixelRatio!=ratio) {
        throw StateError('Unexpected display changes or Flutter errors');
      }
      await output.create(exclusive:true);
      await output.writeAsString(jsonEncode({
        'mode':'release-feedback-private', ...records.single,
        'physical_width':size.width, 'physical_height':size.height,
        'device_pixel_ratio':ratio, 'refresh_hz':view.display.refreshRate,
      }), flush:true);
      exit(0);
    }""")
    path.write_text(source,encoding="utf8")


def _summary(values):
    ordered = sorted(values)
    rank = math.ceil(len(ordered)*.95)
    within = sum(value <= LIMIT_US for value in ordered)
    return {
        "n": len(values), "p95_rank": rank, "p95_ms": ordered[rank-1]/1000,
        "median_ms": statistics.median(ordered)/1000, "max_ms": ordered[-1]/1000,
        "within_200ms": within, "within_percent": round(100*within/len(values), 3),
    }


def verify(data):
    """Check all samples, including warmup. Reject missing or unpaired frames."""
    if (data["mode"] != "release-feedback-private" or data["sha256"] != FIRST_INPUT
            or data["points"] != 100000 or data["warmup_rounds"] != WARMUP
            or data["rounds"] != ROUNDS or data["device_pixel_ratio"] <= 0):
        raise ValueError("Unexpected warm UI feedback scope")
    rows = data["samples"]
    if len(rows) != len(ACTIONS)*(WARMUP+ROUNDS):
        raise ValueError("Missing or extra sample")
    previous = last_down = last_raster = 0
    calibration = None
    groups = {key:[] for key in ACTIONS}
    for i, row in enumerate(rows):
        number, action = divmod(i, len(ACTIONS))
        key = tuple(ACTIONS)[action]
        if (row["action"] != key or row["label"] != ACTIONS[key] or
                row["round"] != number+1 or row["warmup"] is not (number < WARMUP)):
            raise ValueError("Non-matching click sequence")
        down = row["down_wall_us"]
        finish = row["raster_wall_us"]
        duration = row["duration_us"]
        skew = row["marker_wall_us"]-down-row["marker_monotonic_us"]
        clock = finish-row["raster_us"]
        if calibration is None:
            calibration = clock
        x, y = row["target_xy"]
        ratio = data["device_pixel_ratio"]
        if not (0 < x*ratio < data["physical_width"] and 0 < y*ratio < data["physical_height"]):
            raise ValueError("Pointer target outside the workspace")
        if (not 0 <= previous <= row["frame_before"] < row["frame"]
                or row["frames_checked"] < 1 or down <= last_down or row["raster_us"] <= last_raster
                or not down <= row["submitted_wall_us"] <= row["marker_wall_us"]
                or duration != finish-down or duration <= 0
                or max(abs(skew), abs(row["clock_offset_us"]), abs(clock-calibration)) > 5000):
            raise ValueError("Unmatched frame or unstable clock at click " + str(i+1))
        previous, last_down, last_raster = row["frame"], down, row["raster_us"]
        if number >= WARMUP:
            groups[key].append(duration)
    return {**{key:_summary(values) for key,values in groups.items()},
            "all":_summary([v for values in groups.values() for v in values])}


def run(folder, program, server, *, backend, frozen):
    from observe52 import digest, environment, _private_child
    path = folder / "spectrum0.csv"
    rows = "".join(f"{x},{11 if x==50000 else 1},{-33 if x==49999 else 3}\n"
                   for x in range(99999, -1, -1))
    with path.open("xb") as stream:
        stream.write(("Shift,A,B\n" + rows).encode())
    if digest(path) != FIRST_INPUT:
        raise RuntimeError("Different 100k test file")
    env = {k:str(v) for k,v in environment(folder).items()}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    report = folder / "measure.json"
    with backend(server, env, local_client=True) as (read, port, token):
        status = read("health")
        if (bool(status.get("frozen")) != frozen or Path(status["data_root"]) != folder / "store"
                or read("desktop/projects")["projects"]):
            raise RuntimeError("Expected an isolated, empty feedback library")
        project = read("desktop/project/create", {"name":path.stem})["id"]
        item = dict(project=project, file=str(path), sha256=FIRST_INPUT)
        client = dict(env, CRYSTAL_PERF_PORT=port, CRYSTAL_PERF_TOKEN=token,
                      CRYSTAL_PERF_INPUTS=json.dumps([item]), CRYSTAL_PERF_OUTPUT=report,
                      CRYSTAL_PERF_POINTS=100000, CRYSTAL_UI_FEEDBACK=1)
        code = _private_child("Perf-"+uuid.uuid4().hex, program.parent, client, [str(program)])
        if code != 0:
            failure = folder / "measure.json.failure"
            if failure.exists():
                raise RuntimeError(failure.read_text("utf8").replace(token,"[redacted]")[:590])
            raise RuntimeError("Feedback trial failed", code)
        entry = read("desktop/project?id="+project)
        asset, = entry["assets"]
        if (entry["results"] or asset["metadata"]["points"] != 100000
                or not asset["sha256"] == digest(path) == FIRST_INPUT):
            raise RuntimeError("Data or results changed during UI checks")
    data = json.loads(report.read_text("utf8"))
    data["statistics"] = verify(data)
    return data
