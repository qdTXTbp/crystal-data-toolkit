"""100k supplement for the v5.1.0 Release workspace probe.

Below the 150k threshold v5.1 opens the raw table, with plots created by
analysis. Keep the official import and window guards. Replace only the post-
import observation, so the smaller data path also proves a visible real plot.
"""
import json
import statistics
import uuid

from observe52 import digest, environment, _private_child
from smoke_frozen import service


SMALL_MARKERS = r"""
    if ((path == '/api/desktop/project/analyze' && payload['operation'] == 'peaks') ||
        (path == spectrumWindowPath && payload['action']=='preview')) {
      markers['analysis_request_ms'] = elapsed.elapsedMicroseconds / 1000;
    }
    final response = await super.postJson(path, payload);
    if(check) markers['initial_reply_ms'] = elapsed.elapsedMicroseconds/1000;
"""

SMALL_TRIAL = r"""
  Future<double> visibleFrame(Element area) async {
    final box = area.findRenderObject() as RenderBox;
    bool visible() {
      final hit = HitTestResult();
      perf.binding.hitTestInView(hit,box.localToGlobal(box.size.center(Offset.zero)),
          perf.binding.platformDispatcher.views.single.viewId);
      return hit.path.any((e) => e.target == box);
    }
    if (!visible()) await Scrollable.ensureVisible(area, alignment: .5);
    for(int i=0;i<180 && !visible();i++) { await perf.binding.endOfFrame; }
    if(!visible() || box.size.isEmpty) throw StateError('hidden or empty target');
    final timing = await perf.waitFrame(perf.frame);
    final ms = (timing.timestampInMicroseconds(ui.FramePhase.rasterFinishWallTime) - api.start!) / 1000;
    if(ms > api.elapsed.elapsedMicroseconds / 1000 + 2 ||
       ((DateTime.now().microsecondsSinceEpoch - api.start!) - api.elapsed.elapsedMicroseconds).abs()>10000){
      throw StateError('unstable clock');
    }
    return ms;
  }

  final page = await until('source page',(w)=>w is IconButton && w.tooltip=='下一页' && w.onPressed!=null);
  final first = await visibleFrame(page);
  await toggleTools(root);
  final menu = await until('analysis menu',(w)=>w is PopupMenuButton<String> && w.tooltip=='分析并记录' && w.enabled);
  (menu.widget as PopupMenuButton<String>).onSelected!('peaks');
  final confirm = await until('peak options',(w)=>w is FilledButton && w.child is Text &&
      (w.child as Text).data=='分析并保存' && w.onPressed!=null);
  (confirm.widget as FilledButton).onPressed!();
  final area = await until('plot',(w)=>w is GestureDetector && w.key==const Key('spectrum-plot') && w.onTapDown!=null);
  final plot = await visibleFrame(area);
  final review = await until('series',(w)=>w is PeakReview && w.data['rows'].isNotEmpty);
  final data=(review.widget as PeakReview).data;
  await state.flushLayout();
  final row=data['rows'].single;
  if(row['x']!=50000) throw StateError('unexpected peak');
  return {
    ...api.markers,
    'first_page_ms':first,'plot_frame_ms':plot,'interactive_ms':plot,
    'analysis_ms':api.markers['analysis_response_ms']!-api.markers['analysis_request_ms']!,
    'post_analysis_ms':plot-api.markers['analysis_response_ms']!,
    'probe_x':row['x'],'probe_y':row['y'],'sha256':item['sha256'],
    'display_vertices':(data['series'] as List).first['x'].length,
    'flutter_peak_rss_bytes':ProcessInfo.maxRss,
  };
}
"""


def small_driver(ui):
    path = ui / "test/workspace_performance.dart"
    text = path.read_text(encoding="utf8")
    pos = text.index("  await until(\n      'spectrum'")
    text = (text[:pos] + "  if (small) {\n" + SMALL_TRIAL + text[pos:]).replace(
        "import 'workspace_rotation.dart';", "import 'workspace_rotation.dart';\n"
        "import 'package:crystal_ui/ui/peak_review.dart';\n"
        "final small=Platform.environment['CRYSTAL_PERF_POINTS']=='100000';")
    text = text.replace("    final response = await super.postJson(path, payload);", SMALL_MARKERS)
    text = text.replace("    final v = done.$3;", """    final v = done.$3;
    if((path=='/api/desktop/project/analyze' && payload['operation']=='peaks') ||
        (path==spectrumWindowPath && payload['action']=='preview')){
      markers['analysis_response_ms'] = elapsed.elapsedMicroseconds/1000;
    }""")
    text = text.replace("    final rotations = await workspaceRotations(api);",
                        "    final rotations = small ? <String,dynamic>{} : await workspaceRotations(api);")
    text = text.replace("    'frame': n,", """    'frame': n,
    'analysis_ms':api.markers['analysis_response_ms']!-api.markers['analysis_request_ms']!,
    'post_analysis_ms':ms-api.markers['analysis_response_ms']!,
    'flutter_peak_rss_bytes':ProcessInfo.maxRss,
    'display_vertices':api.preview!['x'].length, 'count':api.preview!['count'],
    'integrated_area':api.preview!['stats']['area'],""")
    path.write_text(text, encoding="utf8")
    path = ui / "test/workspace_rotation.dart"
    text = path.read_text("utf8")
    text = text.replace("  await _button(home, '晶胞视角');", "  await toggleTools(home);\n  await _button(home, '晶胞视角');")
    text = text.replace("  await _button(home, '在工作区打开');", "  await toggleTools(home);\n  await _button(home, '在工作区打开');")
    text += """
Future<void> toggleTools(Element root) async {
  await _button(root, '全部样品工具');
  await Future<void>.delayed(const Duration(milliseconds: 340));
}
"""
    path.write_text(text, encoding="utf8")


def small_run(folder, program, server, *, backend=service, frozen=True):
    files = {}
    for i in range(5):
        path = folder / f"spectrum{i}.csv"
        rows = "".join(f"{x},{11 if x==50000 else 1},{-33 if x==49999 else 3+i}\n"
                       for x in range(99999,-1,-1))
        path.write_bytes(("Shift,A,B\n" + rows).encode())
        files[path] = digest(path)
    env = dict(environment(folder), PYINSTALLER_RESET_ENVIRONMENT="1")
    env = {k:str(v) for k,v in env.items()}
    report = folder / "measure.json"
    with backend(server, env, local_client=True) as (read, port, token):
        health = read("health")
        if bool(health.get("frozen")) != frozen or health["data_root"] != env["CRYSTAL_DATA_ROOT"] or read("desktop/projects")["projects"]:
            raise RuntimeError("Expected an empty test library")
        items = [dict(project=read("desktop/project/create", {"name":p.stem})["id"],
                      file=str(p), sha256=h) for p,h in files.items()]
        client = dict(env, CRYSTAL_PERF_PORT=port, CRYSTAL_PERF_TOKEN=token,
                      CRYSTAL_PERF_INPUTS=json.dumps(items), CRYSTAL_PERF_OUTPUT=report, CRYSTAL_PERF_POINTS=100000)
        code = _private_child("Perf-"+uuid.uuid4().hex, program.parent, client, [str(program)])
        if code != 0:
            failure = folder / "measure.json.failure"
            if failure.exists():
                raise RuntimeError(failure.read_text("utf8")[:560].replace(token, "[redacted]"))
            raise RuntimeError("Release driver failed", code)
        data = json.loads(report.read_text("utf8"))
        for item, row in zip(items, data["spectrum_trials"], strict=True):
            entry = read("desktop/project?id=" + item["project"])
            asset, = entry["assets"]
            result, = entry["results"]
            if (asset["metadata"]["points"] != 100000 or result["operation"] != "peaks" or
                    not item["sha256"] == row["sha256"] == asset["sha256"] or
                    row["probe_x"] != 50000 or row["probe_y"] != 11 or not 0 <
                    row["checked_ms"] <= row["imported_ms"] <= row["overview_ms"] <= row["first_page_ms"]
                    <= row["analysis_request_ms"] <= row["analysis_response_ms"] <= row["plot_frame_ms"]):
                raise RuntimeError("Unverified analysis or frame", row)
    fields = ("checked_ms", "first_page_ms", "analysis_ms", "post_analysis_ms", "plot_frame_ms")
    data["medians"] = {k:statistics.median(row[k] for row in data["spectrum_trials"]) for k in fields}
    data["inputs_sha256"] = list(files.values())
    return data
