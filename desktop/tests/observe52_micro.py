"""Windows source-service observation of the main microscopy editor, no system picker."""
import argparse
from contextlib import closing
import json
from math import dist, isclose
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
from uuid import uuid4

import observe52 as observe
import observe52_current as current
from observe52_cases import micro
from observe52_crystal import BUILD, prepare, with_mode
from observe52_native import private
from observe52_scene import DRIVER
from observe52_verify import check, sha, traces
from private_windows import ROOT, _private_child

CASES = {"studioMicro1366": (1366, 768), "studioMicro1920": (1920, 1080)}
SEED = """
import os
from pathlib import Path
from workbench.tutorial import scale_target
raw = scale_target()
for name in ('合成标尺.png', '同图复核.png'):
    with (Path(os.environ['CRYSTAL_DATA_ROOT']).parent / name).open('xb') as f:
        f.write(raw)
"""
IMPORTS = """
import 'package:flutter/gestures.dart';
import 'package:crystal_ui/ui/micro_studio_session.dart';
"""
ACTIONS = r"""
          case 'pickPhoto':
            if(!['合成标尺.png','同图复核.png'].contains(a[1]))throw StateError('Unexpected fixture');
            api.pick=out(a[1]).path;
            final control=a[1]=='合成标尺.png'
                ? find.byKey(const Key('cmd-sample.importPhoto')):find.text('导入另一张照片');
            where=t.getCenter(control.hitTestable().first);
            await t.tapAt(where);
          case 'photoPoint':
            final frame=t.getRect(find.byKey(const Key('micro-canvas')));
            final d=t.widget<MicroStudioView>(find.byType(MicroStudioView)).doc;
            if(d.native!=const Size(600,400))throw StateError('Unexpected calibration photo');
            final rect=d.camera.destination(frame.size,d.native);
            where=frame.topLeft+rect.topLeft+Offset(rect.width*a[1]/600,rect.height*a[2]/400);
            await t.tapAt(where);
          case 'zoomPhoto':
            where=t.getCenter(find.byKey(const Key('micro-canvas')));
            await t.sendEventToBinding(PointerScrollEvent(position:where,scrollDelta:const Offset(0,-100)));
          case 'reveal':
            final item=find.byKey(Key(a[1]));
            await t.ensureVisible(item);
            await settle();
            where=t.getCenter(item.hitTestable());
            await t.tapAt(where);
"""
FACTS = r"""
        final editors=find.byType(MicroStudioView);
        if(editors.evaluate().isNotEmpty){
          final d=t.widget<MicroStudioView>(editors.first).doc;
          final other=d.companion;
          record({'photo_editor':id,'asset':d.asset['id'],'photo_sha256':d.photoHash,
            'confirmed':d.confirmed,'scale':d.scale,'regions':d.items.length,
            'preview':d.preview!=null,'frozen':d.frozen,'version':d.version,
            'linked':d.linked,'zoom':d.camera.zoom,
            if(other!=null)'other':{'asset':other.asset['id'],'photo_sha256':other.photoHash,
              'confirmed':other.confirmed,'scale':other.scale,'regions':other.items.length,
              'zoom':other.camera.zoom,'frozen':other.frozen}});
        }
"""


def steps(width, height):
    def tap(frame, key, expect=None, **options):
        return micro(frame, ["reveal", "micro-"+key], expect, **options)

    def field(name, value):
        return micro(name, ["scopeInput", "micro-field-"+name, value])

    def point(frame, x, y):
        return micro(frame, ["photoPoint", x, y])

    return [
        micro("home", ["home", width, height], "打开拉曼示例"),
        micro("tools", ["palette"]),
        micro("found", ["scopeInput", "directory-search", "导入显微照片"], "导入显微照片"),
        micro("preview", ["pickPhoto", "合成标尺.png"], "归档照片并打开", pumps=18),
        micro("name", ["scopeInput", "micro-sample-name", "标尺与读数"]),
        tap("opened", "import-save", "校准标尺", pumps=24),
        point("left", 100, 340), point("right", 300, 340),
        tap("span", "add"),
        field("length", "100"), field("source", "同平面合成标尺 · 200 px"),
        field("magnification", "像素标定"), field("direction", "正视"),
        tap("confirmed", "confirm"),
        tap("line", "tool-length"),
        point("a", 150, 130), point("b", 390, 130),
        tap("added", "add"),
        tap("polygon", "tool-area"),
        point("corner-a", 150, 130), point("corner-b", 390, 130),
        point("corner-c", 390, 250), point("corner-d", 150, 250),
        tap("area", "add"),
        tap("calculated", "calculate", "7200", pumps=16),
        tap("review", "archive", "保存新版本"),
        tap("archived", "save-version", "已归档", pumps=22),
        micro("choose", "双图对照", "导入另一张照片"),
        micro("inspect-again", ["pickPhoto", "同图复核.png"], "归档照片并打开", pumps=16),
        tap("pair", "import-save", "联动缩放", pumps=25),
        micro("linked", "联动缩放"),
        micro("zoom", ["zoomPhoto"]),
    ]


def child(label, name):
    folder = Path.cwd()
    stage = folder.parent
    if (stage.parent != BUILD or not stage.name.startswith("observe52-micro-") or name not in CASES
            or name != folder.name or not re.fullmatch("Observe52-[a-f0-9]{32}", label)
            or folder.resolve(strict=True) != folder or Path(os.environ["CRYSTAL_DATA_ROOT"]) != folder/"store"):
        raise ValueError("Unexpected microscopy stage")
    private(label)
    sys.stdout = sys.stderr = (folder/"child.log").open("x", encoding="utf8", buffering=1)
    print("PRIVATE DESKTOP VERIFIED")
    subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", SEED], cwd=stage/"python",
                   stdout=sys.stdout, stderr=sys.stderr, timeout=45, check=True,
                   creationflags=subprocess.CREATE_NO_WINDOW)
    current.CASES[name] = with_mode(steps(*CASES[name]), stage)
    observe.scene(stage, folder, name, dict(os.environ))


def verify(folder):
    logs = [json.loads(line) for line in (folder/"events.jsonl").read_text("utf8").splitlines()]
    facts = traces(folder, logs)
    check(not facts["alerts"], "Microscopy UI or HTTP failure")
    snapshots = {e["photo_editor"][3:]:e for e in logs if "photo_editor" in e}
    photo = observe.digest(folder/"合成标尺.png")
    check(photo == observe.digest(folder/"同图复核.png"), "Unexpected target")
    check(snapshots["confirmed"]["confirmed"] and snapshots["calculated"]["preview"]
          and snapshots["archived"]["frozen"], "Missing review or archive")
    zoom = snapshots["zoom"]
    other = zoom["other"]
    check(zoom["asset"] != other["asset"] and zoom["photo_sha256"] == photo == other["photo_sha256"]
          and zoom["linked"] and zoom["zoom"] == other["zoom"] > 1
          and zoom["regions"] == 0 and zoom["scale"] is None
          and other["regions"] == 2 and isclose(other["scale"], .5) and other["frozen"],
          "Scale or region leaked across observations")
    path = folder / "store/项目/projects.sqlite3"
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        sources = {r["id"]:r for r in db.execute("SELECT * FROM assets")}
        observations = list(db.execute("SELECT * FROM results WHERE operation='gem'"))
        record, = db.execute("SELECT * FROM results WHERE operation='microscopy'")
        params = json.loads(record["params"])
        data = json.loads(record["data"])
        calibration = params["calibration"]
        span = dist(*calibration["points"])
        line, area = data["rows"]
        check(len(sources)==len(observations)==2 and set(sources)=={zoom["asset"],other["asset"]}
              and all(sha(r["content"])==r["sha256"] for r in sources.values())
              and all(json.loads(r["data"])["photo_sha256"]==photo for r in observations)
              and record["asset"]==other["asset"] and params["photo_sha256"]==photo
              and params["provenance"]["output_sha256"]==sha(record["data"].encode())
              and calibration["unit"]=="μm" and calibration["length"]==100 and isclose(span,200)
              and len(params["items"][1]["points"])==4
              and line["单位"]=="μm" and area["单位"]=="μm²"
              and isclose(line["数值"],120) and isclose(area["数值"],7200),
              "Invalid measurement, targets or lineage")
    facts.update(photo_sha256=photo, calibration_pixels=span, length_um=line["数值"], area_um2=area["数值"],
                 measurement=record["id"], verified_output=params["provenance"]["output_sha256"],
                 observations=[r["id"] for r in observations], linked_zoom=zoom["zoom"])
    return facts


def main():
    if os.name != "nt" or Path.cwd()!=ROOT or BUILD.resolve()!=BUILD:
        raise ValueError("Run at desktop root on Windows")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expert",action="store_true",help="Run the 1366 px professional view")
    parser.add_argument("--case", choices=CASES)
    args = parser.parse_args()
    stage = Path(tempfile.mkdtemp(prefix="observe52-micro-", dir=BUILD))
    print(stage, flush=True)
    driver = DRIVER.replace("import 'dart:async';","import 'dart:async';"+IMPORTS)
    driver = driver.replace("          case 'home':", ACTIONS+"          case 'home':")
    driver = driver.replace("        final need=row['expect'];", FACTS+"        final need=row['expect'];")
    prepare(stage, driver, expert=args.expert)
    for name in ([args.case] if args.case else ["studioMicro1366"] if args.expert else CASES):
        folder = stage/name
        folder.mkdir()
        label = "Observe52-" + uuid4().hex
        command = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()), "--child", label, name]
        code = _private_child(label, folder, observe.environment(folder), command)
        if code or not (folder/"child.log").read_bytes().startswith(b"PRIVATE DESKTOP VERIFIED"):
            raise RuntimeError("Microscopy trial failed", name, code)
        facts = verify(folder)
        observe.save(folder/"facts.json", facts)
        print(name, facts["frames"], "frames verified", flush=True)


if __name__ == "__main__":
    if len(sys.argv)==4 and sys.argv[1]=="--child":
        child(*sys.argv[2:])
    else:
        main()
