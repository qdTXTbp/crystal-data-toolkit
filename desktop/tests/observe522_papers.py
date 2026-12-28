"""Human-path UI checks for 5.2.2 figures on a private Windows desktop.

Run in desktop with python3.15.exe -B tests/observe522_papers.py --case ...
This tester drives the actual HomePage and a fresh local service. It never calls
a feature, dispatch method, navigation callback or state setter directly. Taps
must land on visible hit targets. File choices are restricted to the named
teaching inputs, including COD 1527410. The save picker supplies a path in the chosen/
folder and exercises the normal validation. No research library is opened.
"""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import mkdtemp
from urllib.parse import urlsplit
from uuid import uuid4

import observe52 as base
import observe52_current as current
from observe52_native import private
from observe52_scene import DRIVER
from private_windows import ROOT, _private_child

# Remove the old reference driver's unprompted export block. The actual HTTP
# client always requests a destination. Replace only the native OS dialog.
SERVER = current.SERVER[:current.SERVER.index("    suffix =")] + """
    import json
    with (out.parent / "dialogs.jsonl").open("a", encoding="utf8") as log:
        print(json.dumps(dict(dialog="save", folder=plan.folder, suggested=plan.name),
                         ensure_ascii=False),file=log,flush=True)
    if (out.parent / 'cancel-next').exists():
        (out.parent / 'cancel-next').unlink()
        return None
    if plan.folder:
        return export_prompt._validate(out,plan)
    if Path(plan.name).name != plan.name:
        raise ValueError("Invalid file name")
    return export_prompt._validate(out / plan.name, plan)

export_prompt.ask = choose
server_main.main()
"""


def driver():
    simple = DRIVER[:DRIVER.index("    if(const {'/api/export'")] + DRIVER[DRIVER.index("    return super.getJson(path);"):]
    simple = simple[:simple.index("    Map<String,dynamic> viewDetails()")] + simple[simple.index("    Future<void> capture(String name) async {"):]
    simple = simple[:simple.index("    for(final row in rows){")]
    simple = simple.replace("import 'package:flutter/services.dart';","import 'package:flutter/services.dart';\nimport 'package:flutter/gestures.dart';")
    simple = simple.replace("'paths':<String>[choice]", "'paths':choice.isEmpty ? <String>[] : choice.split('|')")
    return simple + GESTURES


GESTURES = r"""
    final path=Directory(env['OBS_INPUTS']!);
    final approved=path.listSync().whereType<File>().map((f)=>f.uri.pathSegments.last).toSet();
    final viewport=Offset.zero & t.view.physicalSize;
    final mouse=await t.createGesture(kind:ui.PointerDeviceKind.mouse);
    await mouse.addPointer(location: const Offset(3,3));
    Future<void> action(List x) async {
      final kind=x.first;
      Finder labelled(String label) => find.byWidgetPredicate((w)=>w is TextField &&
          (w.decoration?.labelText==label || w.decoration?.hintText==label));
      Finder one(Finder f,[int? index]) {
        final visible=f.hitTestable();
        final count=visible.evaluate().length;
        if(count==0 || (index==null && count!=1) || (index!=null && index>=count)){
          throw StateError('expected a visible unique target, found $count for $x');
        }
        return visible.at(index??0);
      }
      Future<void> click(Offset pt) async {
        if(!viewport.contains(pt)) throw StateError('Off-screen click at $pt');
        record({'tap':[pt.dx.round(),pt.dy.round()]});
        await mouse.moveTo(pt);
        await t.pump(const Duration(milliseconds:80));
        await mouse.down(pt);
        await t.pump(const Duration(milliseconds:60));
        await mouse.up();
      }
      Future<void> clickFinder(Finder f) async {
        final before=t.getCenter(f);
        await click(before);
      }
      switch(kind){
        case 'home': break;
        case 'wait':
          await settle(x[1]);
        case 'point': await click(Offset(x[1].toDouble(),x[2].toDouble()));
        case 'hover':
          await mouse.moveTo(Offset(x[1].toDouble(),x[2].toDouble()));
          await t.pump(const Duration(milliseconds:900));
        case 'drag':
          final start=Offset(x[1].toDouble(),x[2].toDouble());
          final dist=Offset(x[3].toDouble(),x[4].toDouble());
          await mouse.moveTo(start);await mouse.down(start);
          for(var j=1;j<=14;j++){
            await mouse.moveTo(start+dist*(j/14.0));
            await t.pump(const Duration(milliseconds:16));
          }
          await mouse.up();
        case 'wheel':
          final pt=Offset(x[1].toDouble(),x[2].toDouble());
          await mouse.moveTo(pt);
          await t.sendEventToBinding(PointerScrollEvent(position:pt,
              scrollDelta:Offset(x.length>4?x[4].toDouble():0,x[3].toDouble()),
              kind:ui.PointerDeviceKind.mouse));
        case 'tap':
        case 'contains':
        case 'tip':
          final f=kind=='tip'?find.byTooltip(x[1]):kind=='tap'
            ?find.text(x[1]):find.textContaining(x[1]);
          await clickFinder(one(f,x.length>2?x[2]:null));
        case 'input':
        case 'field':
          final f=one(kind=='input'?labelled(x[1]):find.byType(EditableText),
                    kind=='field'?x[1]:x.length>3?x[3]:null);
          await clickFinder(f);
          await t.pump(const Duration(milliseconds:120));
          if(!t.testTextInput.isVisible)throw StateError('Selected field is not accepting input');
          t.testTextInput.enterText(x[2]);
        case 'type':
          if(!t.testTextInput.isVisible)throw StateError('No active input');
          t.testTextInput.enterText(x[1]);
        case 'key':
          final key=const {
            'enter':LogicalKeyboardKey.enter,'esc':LogicalKeyboardKey.escape,
            'tab':LogicalKeyboardKey.tab,'down':LogicalKeyboardKey.arrowDown,
            'up':LogicalKeyboardKey.arrowUp,'space':LogicalKeyboardKey.space,
            'k':LogicalKeyboardKey.keyK,'o':LogicalKeyboardKey.keyO,
            's':LogicalKeyboardKey.keyS,'w':LogicalKeyboardKey.keyW,
            'home':LogicalKeyboardKey.home,'end':LogicalKeyboardKey.end,
          }[x[1]];
          if(key==null)throw StateError('Unrecognised key');
          if(x.length>2 && x[2]=='ctrl')await t.sendKeyDownEvent(LogicalKeyboardKey.controlLeft);
          await t.sendKeyEvent(key);
          if(x.length>2 && x[2]=='ctrl')await t.sendKeyUpEvent(LogicalKeyboardKey.controlLeft);
        default: throw StateError('Unknown gesture $kind');
      }
    }
    for(;;){
      Map row;
      if(active<rows.length){
        row=rows[active];
      }else if(env['OBS_LIVE']=='yes'){
        final next=out('next-$active.json');
        final value=await t.runAsync<String>(() async{
          for(var i=0;i<1200;i++){
            if(next.existsSync())return next.readAsStringSync();
            await Future<void>.delayed(const Duration(milliseconds:90));
          }
          return '{"action":["end"]}';
        });
        row=jsonDecode(value!);
      }else{break;}
      final x=row['action'] as List;
      if(x.first=='end')break;
      final id=(active++).toString().padLeft(3,'0');
      issues.clear();
      record({'id':id,'action':x,'fixture':row['files']});
      if(row['files'] is List){
        final files=List<String>.from(row['files']);
        if(!files.every(approved.contains))throw StateError('Unknown fixture');
        api.pick=files.map((s)=>path.path+'/'+s).join('|');
      }
      if(row['cancelSave']==true)out('cancel-next').writeAsStringSync('1');
      String? problem;
      try{
        await action(x);
        await settle(row['pumps']??(x.first=='home'?30:9));
        if(row['expect']!=null){
          // A refresh may queue another request after its network reply.
          // Wait only for a visible control. Never click a hidden match.
          final target=find.textContaining(row['expect']).hitTestable();
          for (int i=0;i<12 && target.evaluate().isEmpty && issues.isEmpty;i++){
            await settle(4);
          }
          if(target.evaluate().isEmpty)throw StateError('Expected text missing: '+row['expect']);
        }
        if(api.pick!=null)throw StateError('Input chooser did not open');
        if(issues.isNotEmpty)throw StateError('Flutter issue: $issues');
      }catch(e){
        problem=e.toString().split('\n').first;
        api.pick=null;
      }
      await capture(id);
      final status={'id':id,'action':x,if(problem!=null)'failed':problem};
      record(status);
      out('$id.done').writeAsStringSync(jsonEncode(status),flush:true);
      if(problem!=null && env['OBS_LIVE']!='yes')throw StateError(problem);
    }
    if (env['OBS_LIVE']!='yes') {
      // Windows requests a close before the widget tree is disposed. Allow
      // document viewports to flush while the loopback client is still open.
      ui.AppExitResponse? answer;
      final closing = WidgetsBinding.instance.handleRequestAppExit().then((v) => answer=v);
      // The embedded test app has no user draft directory. If a change of
      // view is pending, exercise the real protection dialog, declining to
      // discard changes. Never acknowledge an unfamiliar prompt.
      for (var i=0; i<25 && answer==null; i++) {
        await settle(3);
        if(i==4){
          for (final pair in const {'部分编辑尚未安全暂存':'返回工作台','退出科研工作台？':'继续工作'}.entries) {
            if(find.text(pair.key).hitTestable().evaluate().length==1) {
              await capture('close-prompt');
              record({'closePrompt':pair.key,'choice':pair.value});
              await action(['tap',pair.value]);
            }
          }
        }
      }
      if (answer == null) throw StateError('Close request timed out');
      await closing;
      record({'close':answer!.name});
      await settle(6);
      if (issues.isNotEmpty) throw StateError('Closing issue: $issues');
    }
    await mouse.removePointer();
    await t.pumpWidget(const SizedBox.shrink());
    await settle(8);
    t.view.resetDevicePixelRatio();
    t.view.resetPhysicalSize();
    await t.binding.setSurfaceSize(null);
    out('complete').writeAsStringSync(active.toString());
  },timeout:Timeout.none);
}
"""


def fixtures(dest, *, study=False):
    """Use the exact files users get with the optional offline examples."""
    sys.path.insert(0, str(ROOT))
    try:
        from workbench.practice_files import FILES, PAPER_INPUTS, source_root
    finally:
        sys.path.pop(0)
    dest.mkdir()
    if study:
        root = source_root().resolve()
        for name in FILES:
            if not name.startswith("科研制图/") or name.endswith(".txt"):
                continue
            source = root / name
            target = dest / source.name
            if (not source.is_file() or not source.resolve().is_relative_to(root) or
                    source.resolve() != source or target.exists()):
                raise ValueError("Unexpected or duplicate 5.2.3 fixture")
            shutil.copyfile(source, target)
        return
    folder = source_root() / '论文制图'
    for name in PAPER_INPUTS:
        source = folder / name
        if source.resolve() != source or not source.is_file() or Path(name).name != name:
            raise ValueError("Unexpected teaching input")
        shutil.copyfile(source, dest / name)


def make_teaching_inputs(dest):
    """Reproducible source of the fixtures, never invoked by the UI tests."""
    dest.mkdir()
    # Synthetic calibration slide. The image is an input only. Draw and save
    # the actual measurements with the same tools that the researcher uses.
    from PIL import Image, ImageDraw, ImageFont
    slide = Image.new('RGB', (800, 500), '#e1e9eb')
    pen = ImageDraw.Draw(slide)
    corners = [(200, 100), (600, 100), (600, 300), (200, 300)]
    pen.polygon(corners, fill='#94b5b0', outline='#294354', width=2)
    for x, y in corners:
        pen.ellipse((x-6, y-6, x+6, y+6), fill='#294354')
    pen.line((100, 400, 300, 400), fill='#172e45', width=4)
    for x in (100, 300):
        pen.line((x, 390, x, 410), fill='#172e45', width=2)
    pen.text((155, 420), "100 μm", font=ImageFont.truetype(str(ROOT / "flutter_ui/assets/fonts/CrystalSansSC-Regular.ttf"), 23), fill='#172e45')
    slide.save(dest / "micro.png")
    shutil.copyfile(ROOT.parent / "examples/raman-demo.csv", dest / "synthetic-raman.csv")
    shutil.copyfile(ROOT.parent / "examples/silicon-demo.cif", dest / "silicon.cif")
    shutil.copyfile(ROOT / "tests/synthetic_raman_scan.csv", dest / "scan.csv")
    shutil.copyfile(next((ROOT / "tests/cordierite_refs").glob("*1527410.cif")), dest / "堇青石.cif")
    (dest / "ternary.csv").write_text(
        "Na+K,Ca,空位,分组\n.65,.13,.22,甲组\n.52,.37,.11,甲组\n.21,.69,.10,乙组\n.24,.21,.55,丙组\n.1,.1,.8,丙组\n",
        encoding="utf-8")
    (dest / "grid.csv").write_text("x,y,signal\n" + "".join(
        f"{x},{y},{math.exp(-((x-8)**2+(y-6)**2)/19):.6f}\n"
        for x in range(17) for y in range(13)), encoding="utf8")
    for i in range(2):
        (dest / f"point-{i+1}.csv").write_text(
            f"x,signal,error\n420,{1.234+i:.3f},0.005\n520,{2.318+i:.3f},0.012\n", encoding="utf8")
    def pairs(name, header, rows):
        (dest / name).write_text(header+"\n"+"".join(f"{x},{y:.9g}\n" for x,y in rows),encoding="utf8")
    for angle in range(0, 360, 30):
        height = 8 + 6*math.cos(2*math.radians(angle))
        pairs(f"angle-{angle}.csv", "shift,counts", ((x, 1 + height*math.exp(-((x-465)/7)**2)
              + (3+angle/50)*math.exp(-((x-493)/4)**2)) for x in range(420,521)))
    pairs("synthetic-transmittance.csv", "nm,T", ((n, .86-.62*math.exp(-((n-546)/56)**2))
          for n in range(360,831)))
    # Synthetic external standards. The independent QC and test do not train the line.
    for name, value in [("00-空白", 4), ("01-标准1", 9.1), ("02-标准2", 11.8),
                        ("03-标准3", 15.2), ("04-标准4.5", 19.25), ("05-标准6", 24.15),
                        ("06-质控4", 18), ("07-未知", 21)]:
        pairs(name+".csv", "nm,counts", ((500+i,v) for i,v in enumerate([0, value/2, value, value/2, 0])))
    positions = [math.degrees(2*math.asin(1.5406/(2*a)))+.08 for a in (4,5)]
    xs = [10 + i*.01 for i in range(3101)]
    pairs("synthetic-xrd.csv", "2theta,I", ((x, 10+.05*x+sum(160*math.exp(-((x-u)/.06)**2)
          for u in positions+[13.5, 25.83])) for x in xs))
    for a in (4, 5):
        (dest/f"phase-{a}.cif").write_text(f"""data_test
_cell_length_a {a}
_cell_length_b 6
_cell_length_c 8
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
_space_group_name_H-M_alt 'P 1'
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
Si1 Si 0.2 0.3 0.4
O1 O 0.7 0.8 0.9
""", encoding="utf8")


def child(label):
    folder = Path.cwd()
    stage = folder.parent
    if (not re.fullmatch("Observe52-[a-f0-9]{32}", label) or stage.parent != base.BUILD
            or not stage.name.startswith(("paperui522-", "paperui523-")) or not re.fullmatch(r"walk(?:-[a-z0-9_-]+)?", folder.name)
            or folder.resolve(strict=True) != folder or Path(os.environ["CRYSTAL_DATA_ROOT"]) != folder / "store"):
        raise ValueError("Not an observation stage")
    private(label)
    (folder/"private").write_text("OK")
    env = dict(os.environ, OBS_INPUTS=str(stage/"inputs"))
    ui, dist = stage / "flutter_ui", stage / base.DIST
    deps = ui / ".dart_tool/package_config.json"
    config = json.loads(deps.read_text(encoding="utf8"))
    sdk = Path(urlsplit(config["flutterRoot"]).path.lstrip("/"))
    cache = sdk / "bin/cache"
    engine = cache / "artifacts/engine"
    windows = engine / "windows-x64"
    kernel = ui / "observe.dill"
    assets = ui / "test_assets" if (ui / "test_assets").is_dir() else dist / "data/flutter_assets"
    if not kernel.exists():
        pending = ui / ("compile-" + uuid4().hex + ".dill")
        build = [cache / "dart-sdk/bin/dartaotruntime.exe", windows / "frontend_server_aot.dart.snapshot",
                 "--sdk-root", str(engine / "common/flutter_patched_sdk") + "/", "--target=flutter",
                 "--packages", deps, "--output-dill", pending, "--enable-asserts",
                 "--track-widget-creation", ui / "driver.dart"]
        with (folder / "compiler.log").open("xb") as out:
            subprocess.run(build, cwd=ui, env=env, stdout=out, stderr=subprocess.STDOUT,
                           check=True, timeout=90, creationflags=subprocess.CREATE_NO_WINDOW)
        pending.rename(kernel)
    with current.service(None, env, local_client=True) as (call, port, token):
        env.update(OBS_PORT=str(port), OBS_TOKEN=token, OBS_ROOT=str(folder),
                   OBS_DIST=str(dist), OBS_ASSETS=str(assets))
        args = [windows / "flutter_tester.exe", "--disable-vm-service",
                f"--icu-data-file-path={windows}/icudtl.dat", "--enable-checked-mode",
                "--verify-entry-points", "--enable-software-rendering", "--non-interactive",
                f"--packages={deps}", f"--flutter-assets-dir={assets}", kernel]
        log = folder / "tester.log"
        with log.open("xb") as out:
            subprocess.run(args, cwd=ui, env=env, stdout=out, stderr=subprocess.STDOUT,
                           check=True, timeout=1400, creationflags=subprocess.CREATE_NO_WINDOW)
        if not (folder / "complete").exists() or b"All tests passed!" not in log.read_bytes():
            raise RuntimeError(f"Incomplete script papers. See tester.log and events.jsonl")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--child")
    parser.add_argument("--live", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--study", action="store_true", help="Use only the 5.2.3 scientific teaching files")
    mode.add_argument("--reference", action="store_true",
                      help="Run a 5.2.3 reference desk or MCP gesture script without a real database download")
    parser.add_argument("--allow-heas-sio2", action="store_true",
                        help="Allow a bounded public SiO2 search and CIF retrieval in the HEAS UI scenario only")
    parser.add_argument("--size", default="1366x768")
    parser.add_argument("--case")
    parser.add_argument("--batch", nargs="+", help="Run the named walks with one compiled UI and independent stores")
    args = parser.parse_args()
    if args.child:
        return child(args.child)
    if Path.cwd() != ROOT:
        raise ValueError("Run from desktop")
    if args.batch and (args.case or args.live):
        parser.error("Choose --batch, --case or --live")
    width, height = map(int, args.size.split("x"))
    paths = "reference_paths523" if args.reference else "paper_paths523" if args.study else "paper_paths522"
    service_code = SERVER
    if args.allow_heas_sio2 and not (args.reference and args.case == "heas" and not args.batch):
        parser.error("Public lookup is only allowed with --reference --case heas")
    if args.reference:
        if args.allow_heas_sio2:
            from observe523_heas import GUARD
            service_code = SERVER.replace("server_main.main()", GUARD + "\nserver_main.main()")
        elif args.live or args.batch or args.case != "desk":
            parser.error("Use --reference --case desk for the offline walkthrough")
        args.study = True
    cases = {}
    for name in args.batch or [args.case]:
        rows = [dict(action=["home", width, height])]
        if name:
            if not re.fullmatch(r"[a-z0-9_-]+", name) or name in cases:
                raise ValueError("Invalid or duplicate test name")
            rows = json.loads((ROOT/"tests"/paths/(name+".json")).read_text("utf8"))
            if not rows or rows[0]["action"][0] != "home":
                raise ValueError("Start from home")
        cases[name] = rows
    stage = Path(mkdtemp(prefix="paperui523-" if args.study else "paperui522-", dir=base.BUILD))
    print(stage, flush=True)
    shutil.copytree(base.BUILD/"unit_test_assets", stage/base.DIST/"data/flutter_assets")
    fixtures(stage/"inputs", study=args.study)
    snap = base.prepare_ui(stage,False)
    origin = current.prepare(ROOT,stage)
    shutil.copytree(ROOT/"assets/cie", stage/"python/assets/cie")
    origin["cie"] = {p.name: base.digest(p) for p in (stage/"python/assets/cie").glob("*.csv")}
    (stage/"flutter_ui/driver.dart").write_text(driver(), encoding="utf8")
    (stage/"python/observe_service.py").write_text(service_code, encoding="utf8")
    snap["harness_sha256"] = base.digest(stage/"flutter_ui/driver.dart")
    base.save(stage/"origin.json", dict(utc=datetime.now(timezone.utc).isoformat(), ui=snap, **origin))
    failures = []
    for name, rows in cases.items():
        # The executable code and teaching inputs are reused, the service,
        # preferences, home window and all saved data start empty each time.
        folder = stage/("walk-"+name if args.batch else "walk")
        folder.mkdir()
        env = base.environment(folder)
        env["OBS_LIVE"] = "yes" if args.live else "no"
        base.save(folder/"steps.json",rows)
        label = "Observe52-"+uuid4().hex
        argv = [sys.executable, "-B", str(Path(__file__).resolve()), "--child", label]
        code = _private_child(label, folder, env, argv, timeout_ms=1500000 if args.live else 360000)
        total = folder/"complete"
        count = int(total.read_text()) if total.is_file() else 0
        if code or not total.is_file() or not (folder/"private").is_file() or count < len(rows):
            problem = next((v["failed"] for path in sorted(folder.glob("*.done"),reverse=True)
                            if "failed" in (v:=json.loads(path.read_text("utf8")))), "")
            failures.append(folder.name)
            print(f"{folder.name} failed ({code}) {problem} see compiler.log, tester.log and *.done", flush=True)
            if not (stage/"flutter_ui/observe.dill").exists():
                break
        else:
            print(folder.name,"Complete", count, "steps", flush=True)
    if failures:
        raise RuntimeError("Incomplete scenarios: "+", ".join(failures))


if __name__ == "__main__":
    main()
