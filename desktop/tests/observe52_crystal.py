"""Opt-in Windows x64 crystal recordings against the real local source service.

Use Python 3.15 -B -X utf8 tests/observe52_crystal.py after the Flutter tests.
Copies only cached unit-test assets, current source and listed teaching files.
No installed binaries, user desktop, network downloads or existing libraries.
"""
import argparse
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
from math import isclose
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from uuid import uuid4

import observe52 as observe
import observe52_current as current
from observe52_cases import crystal
from observe52_native import private
from observe52_scene import DRIVER
from observe52_verify import check
from private_windows import ROOT, _private_child

BUILD = observe.BUILD
CASES = {"studioCrystal1366": (1366, 768), "studioCrystal1920": (1920, 1080)}
FIXTURE = Path("docs/示例工程/科研工作台-合成示例-v50-8.crystalproject")
CORD = "堇青石-1527410.cif"
CIF = b"""data_demo
_cell_length_a 4
_cell_length_b 4
_cell_length_c 4
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
_space_group_name_H-M_alt 'P 1'
_space_group_IT_number 1
loop_
_space_group_symop_operation_xyz
'x,y,z'
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_occupancy
Si1 Si .25 .75 .25 1
O1 O .25 .25 .25 1
O2 O .75 .25 .25 1
O3 O .75 .75 .75 1
"""
SEED = """
import os
from pathlib import Path
from workbench.store import Projects
store=Path(os.environ["CRYSTAL_DATA_ROOT"])
db=Projects(store / "项目/projects.sqlite3")
project=db.create("几何参考")["id"]
for name in ("选点参考.cif","堇青石-1527410.cif"):
    db.import_file(project,name,"structure",(store.parent/name).read_bytes())
"""

# Exercise actual canvas hits (including after the camera moved). Extract the
# displayed path at each frame instead of treating a matching button as proof.
DART_IMPORTS = """
import 'package:crystal_ui/ui/crystal_studio_view.dart';
import 'package:crystal_ui/ui/mol3d.dart';
"""
DART_ACTIONS = r"""
          case 'site':
            final f=find.byType(Struct3View).hitTestable();
            final model=t.widget<Struct3View>(f);
            final size=t.getSize(f);
            final point=projectGeometry(model.geometry,model.camera,size.width,size.height,
              radiusScale:model.style.radiusScale).singleWhere((p)=>p.index==a[1]);
            where=t.getTopLeft(f)+Offset(point.x,point.y);
            await t.tapAt(where);
          case 'move':
            final f=find.byType(Struct3View).hitTestable();
            where=t.getCenter(f);
            await t.drag(f,Offset(a[1].toDouble(),a[2].toDouble()));
          case 'night':
            dark.value=true;
"""
DART_FACTS = r"""
        final models=find.byType(CrystalStudioView);
        if(models.evaluate().isNotEmpty){
          final d=t.widget<CrystalStudioView>(models.first).p.d;
          record({'crystal':id,'ready':d.ready,'version':d.owner['result'],
            'source':d.digest,'picks':d.picks,'paths':d.paths,'metrics':d.metrics,
            'view':d.viewId,'mode':d.mode,'options':d.options,'camera':d.state['camera'],
            'issues':d.ready?d.issues:[],'sites':d.ready?d.atoms.length:0,
            'error':d.error??d.measureError??d.draftError});
        }
"""


def steps(width, height):
    def step(frame, event, expect=None):
        return crystal(frame, ["key", "crystal-" + event] if isinstance(event, str) else event, expect)
    return [
        step("model", ["home", width, height], "选点参考.cif"),
        step("supercell", "geometry", "晶面、超胞与切片"),
        step("repeat", ["input", "a", "2"]),
        step("expanded", "apply", "2 × 1 × 1"),
        step("parallel", "perspective"),
        step("perspective", "perspective"),
        step("pan", "tool-pan"),
        step("moved", ["move", 33, -21]),
        step("angle", "tool-angle"),
        step("a", ["site", 0]),
        step("b", ["site", 1]),
        step("abc", ["site", 2]),
        step("orthogonal", "perspective"),
        step("restored", "perspective"),
        step("pinned", "pin"),
        step("torsion", "tool-dihedral"),
        step("first", ["site", 0]),
        step("second", ["site", 1]),
        step("third", ["site", 2]),
        step("fourth", ["site", 3]),
        step("undo", "undo"),
        step("ab-c-d", ["site", 3]),
        step("table", "mode-atoms"),
        step("projection", "mode-projection"),
        step("space", "mode-space"),
        step("archived", "archive", "晶体测量已归档"),
        step("cordierite", ["tap", CORD], "132"),
        step("notes", "notes", "共占"),
        step("return", ["tap", "关闭"]),
        step("slice", "mode-slice", "厚度"),
        step("thickness", ["input", "厚度", "1.5"]),
        step("section", "apply"),
        step("dark", ["night"]),
        step("projected", "mode-projection"),
    ]


def prepare(stage, override=None, expert=False):
    dist = stage / observe.DIST
    assets = BUILD / "unit_test_assets"
    names = ["AssetManifest.bin", "FontManifest.json", "NativeAssetsManifest.json", "NOTICES.Z",
             "assets/logo.png", "fonts/MaterialIcons-Regular.otf", "shaders/ink_sparkle.frag",
             "shaders/stretch_effect.frag"]
    names += [p.relative_to(assets).as_posix() for p in sorted((assets / "assets/fonts").glob("*"))]
    for name in names:
        source = assets/name
        if source.resolve(strict=True) != source:
            raise ValueError("Unexpected link in the test assets")
        path = dist / "data/flutter_assets" / name
        path.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(source, path)
    (dist / FIXTURE).parent.mkdir(parents=True)
    shutil.copyfile(ROOT/FIXTURE, dist/FIXTURE)
    ui = observe.prepare_ui(stage, False)
    code = DRIVER.replace("import 'dart:async';", "import 'dart:async';" + DART_IMPORTS)
    code = code.replace("          case 'home':", DART_ACTIONS + "          case 'home':")
    code = code.replace("        final need=row['expect'];", DART_FACTS + "        final need=row['expect'];")
    driver = stage / "flutter_ui/driver.dart"
    code = (override or code).replace("          case 'home':", """
          case 'expert':
            final item=find.byWidgetPredicate((w)=>w is CheckedPopupMenuItem<String> && w.value=='expert');
            where=t.getCenter(item);
            await t.tapAt(where);
          case 'home':""")
    driver.write_text(code, encoding="utf8")
    ui["harness_sha256"] = observe.digest(driver)
    observe.save(stage/"origin.json", dict(utc=datetime.now(timezone.utc).isoformat(),
        ui=ui, mode="expert" if expert else "normal", assets={name: observe.digest(assets / name) for name in names}, **current.prepare(ROOT, stage)))


def with_mode(sequence, stage):
    origin = json.loads((stage/"origin.json").read_text(encoding="utf8"))
    if origin.get("mode") == "expert":
        return [sequence[0], crystal("mode", ["tap", "普通模式"], "专业模式"),
                crystal("expert", ["expert"], "专业模式"), *sequence[1:]]
    return sequence


def child(label, name):
    folder = Path.cwd()
    stage = folder.parent
    if (stage.parent != BUILD or not stage.name.startswith("observe52-crystal-") or
            name not in CASES or name != folder.name or not re.fullmatch("Observe52-[a-f0-9]{32}", label) or
            folder.resolve(strict=True) != folder or Path(os.environ["CRYSTAL_DATA_ROOT"]) != folder/"store"):
        raise ValueError("Unexpected crystal stage")
    private(label)
    sys.stdout = sys.stderr = (folder/"child.log").open("x", encoding="utf8", buffering=1)
    print("PRIVATE DESKTOP VERIFIED")
    sample, = (ROOT/"tests/cordierite_refs").glob("*1527410.cif")
    data = sample.read_bytes()
    check(sha256(data.replace(b"\r\n", b"\n")).hexdigest() ==
          "3510849a68d7ff2d641f7962262c7ce1a080975cec0d1a67d366be32b28268a3", "Unknown fixture")
    (folder/"选点参考.cif").write_bytes(CIF)
    (folder/CORD).write_bytes(data)
    with (folder/"seed.log").open("xb") as log:
        subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", SEED], cwd=stage/"python",
                       stdout=log, stderr=subprocess.STDOUT, timeout=60, check=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    current.CASES[name] = with_mode(steps(*CASES[name]), stage)
    observe.scene(stage, folder, name, dict(os.environ))


def verify(folder):
    records = [json.loads(line) for line in (folder/"events.jsonl").read_text(encoding="utf8").splitlines()]
    check(not any("framework_issue" in r or "failed" in r or r.get("error") for r in records), "UI/HTTP issue")
    snapshots = {r["crystal"][3:]: r for r in records if "crystal" in r}
    cases = with_mode(steps(*CASES[folder.name]), folder.parent)
    check(len(snapshots) == len(cases) and all(r["ready"] for r in snapshots.values()), "Missing model")
    check(snapshots["expanded"]["sites"] == 8, "Supercell")
    check(snapshots["moved"]["camera"]["pan_x"] > 0, "Pan")
    check(snapshots["model"]["camera"]["perspective"] is True, "Default perspective")
    check(snapshots["expanded"]["camera"]["perspective"] is True, "Supercell keeps perspective")
    check(snapshots["parallel"]["camera"]["perspective"] is False, "Allow orthographic")
    check(snapshots["perspective"]["camera"]["perspective"] is True, "Perspective enabled")
    for key, perspective in (("abc", True), ("orthogonal", False), ("restored", True)):
        snap = snapshots[key]
        check(snap["camera"] == {**snapshots["moved"]["camera"], "perspective": perspective}, key+" pose")
        check(snap["metrics"] == snapshots["abc"]["metrics"] and snap["picks"] == [0, 1, 2],
              key+" consistent angle, picks and distances")
    check(isclose(snapshots["abc"]["metrics"]["A–B–C (°)"], 90), "Angle")
    check(snapshots["undo"]["picks"] == [0, 1, 2] and snapshots["undo"]["paths"] == [[0, 1, 2]], "Undo")
    for key, mode in (("table", "atoms"), ("projection", "projection"), ("archived", "space")):
        snap = snapshots[key]
        check(snap["mode"] == mode and snap["picks"] == [0, 1, 2, 3], key)
        check(isclose(snap["metrics"]["A–B–C–D (°)"], -45), "Signed torsion")
    check(snapshots["cordierite"]["sites"] == 132 and "shared" in snapshots["cordierite"]["issues"], "Cordierite")
    check(snapshots["section"]["mode"] == "slice" and snapshots["section"]["options"]["thickness"] == 1.5 and
          0 < snapshots["section"]["sites"] < 132, "Slab")
    check(snapshots["projected"]["mode"] == "projection", "Projection")
    path = folder/"store/项目/projects.sqlite3"
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True)) as con:
        for name, digest, content in con.execute("SELECT name, sha256, content FROM assets"):
            check(name in ("选点参考.cif", CORD), "Unexpected file")
            check(digest == observe.digest(folder/name) == sha256(content).hexdigest(), name)
        (key, params, data), = con.execute("SELECT id, params, data FROM results WHERE operation='section'")
    trace, scene = json.loads(params)["provenance"], json.loads(data)["section"]["studio"]
    check(sha256(data.encode()).hexdigest()==trace["output_sha256"], "Result hash")
    check(key==snapshots["archived"]["version"] and scene["view_id"]==snapshots["archived"]["view"], "Version")
    check(scene["measurements"][0]["atoms"] == [1, 2, 3], "Pinned path")
    check(scene["state"]["camera"]==snapshots["moved"]["camera"], "Camera restoration")
    return dict(frames=len(snapshots), alerts=[], calls=sum("api" in r for r in records),
                workspace_calls=sum(r.get("api") == "/api/desktop/crystallography/workspace" for r in records),
                angle=snapshots["abc"]["metrics"], torsion=snapshots["archived"]["metrics"],
                supercell=snapshots["expanded"]["options"], records=1, result_hash=trace["output_sha256"],
                sites=snapshots["cordierite"]["sites"], issues=snapshots["cordierite"]["issues"],
                images={p.name:observe.digest(p) for p in folder.glob("*.png")})


def main():
    if os.name != "nt" or Path.cwd()!=ROOT or BUILD.resolve()!=BUILD:
        raise ValueError("Run at desktop root on Windows")
    stage = Path(tempfile.mkdtemp(prefix="observe52-crystal-", dir=BUILD))
    print(stage, flush=True)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expert",action="store_true",help="Run the 1366 px professional view")
    args = parser.parse_args()
    prepare(stage,expert=args.expert)
    for name in (["studioCrystal1366"] if args.expert else CASES):
        folder = stage/name
        folder.mkdir()
        label = "Observe52-" + uuid4().hex
        args = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()), "--child", label, name]
        code = _private_child(label, folder, observe.environment(folder), args)
        if code or not (folder/"child.log").read_bytes().startswith(b"PRIVATE DESKTOP VERIFIED"):
            raise RuntimeError("Crystal trial failed", name, code)
        facts = verify(folder)
        observe.save(folder/"facts.json", facts)
        print(name, facts["frames"], "frames verified", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--child":
        child(*sys.argv[2:])
    else:
        main()
