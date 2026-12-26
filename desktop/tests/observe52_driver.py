"""v5.2 target selectors for the isolated Release benchmark, never part of the app."""
from contextlib import contextmanager
import http.client
import json
from pathlib import Path
from uuid import uuid4

from observe52 import digest, environment, _private_child
from observe52_current import service as source_service
from measure_workspace import synthetic, specimen, verify


SWITCH = r"""
  final tree = (await until('switch',(w)=>w is StudioSources &&
      !w.busy && w.samples.any((s)=>s['id']==project))).widget as StudioSources;
  if(tree.selected!=project)tree.pickProject(project);
  await until('selected',(w)=>w is StudioSources && w.selected==project && !w.busy);
"""


SMALL = r"""
  final canvas=(await until('raw chart',(w)=>w is SpectrumCanvas &&
      w.doc.key==api.source && w.doc.original!=null)).widget as SpectrumCanvas;
  final doc=canvas.doc;
  final area=await until('chart target',(w)=>w is GestureDetector && w.key==const Key('studio-spectrum-canvas') && w.onTapUp!=null);
  final first=await visibleFrame(area);
  if(doc.input.x.length!=100000||doc.input.x[50000]!=50000||doc.input.y[50000]!=11 ||
     doc.original!.source['sha256']!=item['sha256'])throw StateError('wrong input trace');
  final box=area.findRenderObject() as RenderBox;
  final left=box.size.width<440?59.0:78.0;
  final pt=box.localToGlobal(Offset(left+(box.size.width-left-22)*50000/99999,box.size.height/2));
  final n=perf.frame;
  perf.binding.handlePointerEvent(PointerDownEvent(pointer:n, position:pt,kind:ui.PointerDeviceKind.mouse));
  perf.binding.handlePointerEvent(PointerUpEvent(pointer:n, position:pt,kind:ui.PointerDeviceKind.mouse));
  await until('raw probe',(w)=>w is SpectrumCanvas && w.doc==doc && doc.cursor==50000);
  final studio=(root.widget as ProjectsDialog).studio!;
  await studio.run('peaks');
  await studio.run('spectrum.preview');
  final preview=doc.preview;
  if(preview==null || preview.operation!='peaks'||preview.rows.single['x']!=50000 ||
      preview.input.x.length!=100000)throw StateError('wrong preview or missing peak / ${doc.error}');
  await until('peaks',(w)=>w is SpectrumCanvas && w.doc==doc && w.doc.canApply);
  final chart=await until('peak frame',(w)=>w is GestureDetector && w.key==const Key('studio-spectrum-canvas') && w.onTapUp!=null);
  final plot=await visibleFrame(chart);
  final firstMs=api.markers['analysis_request_ms']!;
  final lastMs=api.markers['analysis_response_ms']!;
  final row=preview.rows.single;
  final measured={
    ...api.markers,
    'first_page_ms':first,'plot_frame_ms':plot,'interactive_ms':plot,
    'analysis_ms':lastMs-firstMs,'post_analysis_ms':plot-lastMs,
    'probe_x':row['x'],'probe_y':doc.input.y[50000],'sha256':item['sha256'],
    'chart_input_points':preview.input.x.length,
    'flutter_peak_rss_bytes':ProcessInfo.maxRss,
  };
  await studio.run('spectrum.apply');
  await studio.run('spectrum.archive');
  await until('saved peak',(w)=>w is StudioSources && !w.busy && w.records.any((r)=>r['operation']=='peaks'));
  await state.flushLayout();
  return measured;
  }
"""


def adapt(ui):
    """Work with public tree/command callbacks and keep real input/rotation hit tests."""
    path=ui/"test/workspace_performance.dart"
    text=path.read_text(encoding="utf8")
    text=text[:text.index("  final chooser =")] + SWITCH + text[text.index("  final root = await until('library'"):]
    text=text[:text.index("  final page = await until")] + SMALL + text[text.index("  await until(\n      'spectrum'"):]
    text=text.replace("import 'package:crystal_ui/ui/peak_review.dart';",
                      "import 'package:crystal_ui/ui/studio_sources.dart';\n"
                      "import 'package:crystal_ui/ui/spectrum_canvas.dart';")
    text=text.replace("path == '/api/desktop/project/analyze' && payload['operation'] == 'peaks'",
                      "path == '/api/desktop/spectroscopy/workspace' && payload['action'] == 'preview'")
    text=text.replace("path=='/api/desktop/project/analyze' && payload['operation']=='peaks'",
                      "path=='/api/desktop/spectroscopy/workspace' && payload['action']=='preview'")
    path.write_text(text, encoding="utf8")
    path=ui/"test/workspace_rotation.dart"
    text=path.read_text(encoding="utf8")
    text=text.replace("import 'dart:async';", "import 'dart:async';\nimport 'package:crystal_ui/ui/studio_sources.dart';")
    text=text[:text.index("  final menu = await _wait(")] + """
  final tree=(await _wait('tree',(w)=>w is StudioSources && !w.busy && w.samples.any((s)=>s['id']==id),
      inside:home)).widget as StudioSources;
  if(tree.selected!=id)tree.pickProject(id);
  await _wait('active CIF',(w)=>w is StudioSources && !w.busy && w.selected==id && w.active==asset,inside:home);
""" + text[text.index("  if (state.id != id ||"):]
    text=text.replace("  await toggleTools(home);\n  await _button(home, '晶胞视角');",
                      "  unawaited((home.widget as ProjectsDialog).studio!.run('crystal_view'));")
    text=text.replace("  await toggleTools(home);\n  await _button(home, '在工作区打开');","")
    # The shared validator uses "HomePage/Struct3View" as a legacy discriminator.
    # Verify the actual v5.2 parent, its active sample and the imported CIF.
    marker = "  final solid =\n      await _wait('工作台球棍视图', (w) => w is Struct3View && w.onDrag != null);"
    rotate = "  final ball = await _rotate(solid, false, view.geometry.bonds.length);"
    if text.count(marker)!=1 or text.count(rotate)!=1:
        raise RuntimeError("Unexpected workspace rotation entry")
    text=text.replace("import 'dart:async';", "import 'dart:async';\n"
                      "import 'package:crystal_ui/ui/crystal_studio_view.dart';")
    text=text.replace(marker, """
  final crystal = await _wait('当前晶体工作台',
      (w) => w is CrystalStudioView && w.p.d.ready &&
             w.p.d.key.project == id && w.p.d.key.asset == asset, inside:home);
  final solid = await _wait('工作台球棍视图',
      (w) => w is Struct3View && w.onDrag != null, inside:crystal);""")
    text=text.replace(rotate,rotate+"\n  ball['verified_scope'] = 'CrystalStudioView/Struct3View';")
    text=text[:text.index("\nFuture<void> toggleTools")]
    path.write_text(text, encoding="utf8")

@contextmanager
def live(exe, env, *, local_client):
    """Diagnostic only. Explicitly non-frozen and isolated, like the page tests."""
    with source_service(exe, env, local_client=local_client) as (_, port, token):
        def read(path, body=None):
            client=http.client.HTTPConnection("127.0.0.1",port,timeout=45)
            try:
                client.request("GET" if body is None else "POST", "/api/"+path,
                               None if body is None else json.dumps(body).encode(),
                               {"Content-Type":"application/json","X-Crystal-Desktop":token})
                response=client.getresponse()
                if response.status!=200:
                    raise RuntimeError(path,response.status)
                return json.loads(response.read())
            finally:
                client.close()
        yield read,port,token


def million_live(folder,program,server):
    raw=synthetic(folder)
    cif=folder/"test.cif"
    specimen(cif)
    env={k:str(v) for k,v in environment(folder).items()}
    report=folder/"measure.json"
    with live(server,env,local_client=True) as (read,port,token):
        status=read("health")
        if status.get("frozen") or Path(status["data_root"])!=folder/"store" or read("desktop/projects")["projects"]:
            raise ValueError("Expected an empty source-service test library")
        items=[dict(project=read("desktop/project/create",{"name":p.stem})["id"],
                    file=str(p),sha256=h) for p,h in raw.items()]
        client=dict(env,CRYSTAL_PERF_PORT=port,CRYSTAL_PERF_TOKEN=token,CRYSTAL_PERF_CIF=cif,
                    CRYSTAL_PERF_INPUTS=json.dumps(items),CRYSTAL_PERF_OUTPUT=report)
        code=_private_child("Perf-"+uuid4().hex,program.parent,client,[str(program)])
        if code!=0:
            failure=folder/"measure.json.failure"
            if failure.exists():
                raise RuntimeError(failure.read_text("utf8")[:560].replace(token,"[redacted]"))
            raise RuntimeError("Release diagnostic failed", code)
        for item in items:
            entry=read("desktop/project?id="+item["project"])
            asset,=entry["assets"]
            if (entry["results"] or asset["metadata"]["points"]!=1000000 or
                    not item["sha256"]==asset["sha256"]==digest(Path(item["file"]))):
                raise RuntimeError("Modified or incomplete test spectrum")
        extra,=[r for r in read("desktop/projects")["projects"] if r["id"] not in {v["project"] for v in items}]
        source,=read("desktop/project?id="+extra["id"])["assets"]
        if source["sha256"]!=digest(cif):
            raise RuntimeError("Changed CIF")
    data=verify(json.loads(report.read_text("utf8")),list(raw.values()))
    data.update(cif_sha256=digest(cif),inputs_sha256=list(raw.values()))
    return data
