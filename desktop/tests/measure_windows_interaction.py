"""Build and run an isolated Windows Profile harness only with --measure."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import secrets
import shutil
import statistics
import subprocess
import sys
import tempfile
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "flutter_ui"
FILES = ("lib/api.dart", "lib/ui/crystal_sync.dart", "lib/ui/crystal_window.dart", "lib/ui/mol3d.dart",
         "lib/ui/large_spectrum.dart", "lib/ui/spectrum_comparison.dart", "lib/ui/spectrum_task.dart",
         "lib/ui/spectrum_reference.dart", "test/windows_performance.dart")


def stage(folder):
    """No application startup, plugin downloads, developer credentials or previous builds."""
    folder.mkdir()
    sources = {}
    for name in FILES:
        source = UI / name
        dest = folder / ("lib/main.dart" if name.startswith("test/") else name)
        dest.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(source, dest)
        sources[name] = sha256(dest.read_bytes()).hexdigest()
    shutil.copytree(UI/"windows"/"runner", folder/"windows"/"runner")
    (folder/"windows"/"flutter").mkdir()
    for name in ("windows/CMakeLists.txt", "windows/flutter/CMakeLists.txt"):
        shutil.copyfile(UI/name, folder/name)
    (folder/"pubspec.yaml").write_text(
        'name: crystal_ui\nversion: 0.0.1\nenvironment:\n  sdk: ">=3.4.0 <4.0.0"\n'
        'dependencies:\n  flutter:\n    sdk: flutter\nflutter:\n  uses-material-design: true\n',
        encoding="utf8")
    return sources


def synthetic(folder):
    files = {}
    for i in range(5):
        path = folder / f"spectrum{i}.csv"
        with path.open("xb") as f:
            f.write(b"Shift,A,B\n")
            for hi in range(999999,0,-10000):
                f.write("".join(f"{x},{11 if x==500000 else 1},{-33 if x==499999 else 3+i}\n"
                                for x in range(hi,hi-10000,-1)).encode())
        files[path] = sha256(path.read_bytes()).hexdigest()
    if len(set(files.values())) != 5:
        raise ValueError("合成谱哈希重复")
    return files


def build(folder, flutter):
    env = dict(os.environ, FLUTTER_SUPPRESS_ANALYTICS="true", DART_SUPPRESS_ANALYTICS="true",
               CI="true")
    for args in (["pub", "get", "--offline"],["build", "windows", "--profile", "--no-pub"]):
        subprocess.run([str(flutter),"--no-version-check",*args],cwd=folder,env=env,check=True,timeout=900)
    paths = list((folder/"build"/"windows").glob("*/runner/Profile/crystal_ui.exe"))
    if len(paths)!=1:
        raise RuntimeError("未找到独立的 Windows Profile 测量程序")
    return paths[0]


def verify(report):
    trials = report["spectrum_trials"]
    if report["mode"]!="profile" or len(trials)!=5 or any(
            v["probe_x"]!=500000 or v.get("probe_y")!=11 or not 0<v["interactive_ms"]<=60000 for v in trials):
        raise ValueError("谱图实测记录不完整")
    median = statistics.median(v["interactive_ms"] for v in trials)
    if median!=report["median_ms"] or report["meets_3s"]!=(median<=3000):
        raise ValueError("中位数不一致")
    for key,bonds in (("crystal_sync",0),("ball_stick",2700)):
        row=report[key]
        if (row["atoms"]!=1000 or row["bonds"]!=bonds or row["elapsed_us"]<12000000 or
                not 2<=row["rasterized_frames"]<=row["animation_callbacks"] or
                row["fps"]!=row["rasterized_frames"]*1e6/row["elapsed_us"] or
                row["meets_30fps"]!=(row["fps"]>=30)):
            raise ValueError("旋转帧计数与计时不符")
    return report


def run(folder, program, files):
    sys.path.insert(0,str(ROOT))
    dbpath=folder/"synthetic.db"
    os.environ.update(CRYSTAL_DATA_ROOT=str(folder),CRYSTAL_PROJECT_DB=str(dbpath))
    from server.app import serve
    from workbench.store import Projects
    db=Projects(dbpath)
    items=[dict(project=db.create(path.stem)["id"],file=str(path)) for path in files]
    report=folder/"measure.json"
    nonce=secrets.token_hex(24)
    server,port=serve(token=nonce)
    try:
        env=dict(os.environ,CRYSTAL_PERF_PORT=str(port),CRYSTAL_PERF_TOKEN=nonce,
                 CRYSTAL_PERF_INPUTS=json.dumps(items),CRYSTAL_PERF_OUTPUT=str(report))
        attempt=subprocess.run([str(program)],cwd=program.parent,env=env,timeout=460)
        if attempt.returncode:
            failure=folder/"measure.json.failure"
            if failure.exists():
                raise RuntimeError(failure.read_text(encoding="utf8"))
            attempt.check_returncode()
    finally:
        server.shutdown()
        server.server_close()
    for item,path in zip(items,files,strict=True):
        overview=db.overview(item["project"])
        assets=overview["assets"]
        if (len(assets)!=1 or overview["results"] or assets[0]["metadata"]["points"]!=1000000
                or assets[0]["sha256"]!=files[path] or sha256(path.read_bytes()).hexdigest()!=files[path]):
            raise ValueError("合成原件数量、哈希或点数不符")
    return verify(json.loads(report.read_text(encoding="utf8")))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--measure",metavar="FLUTTER_BAT",type=Path,
                        help="仅本选项会构建并打开独立的 Profile 测量窗口")
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(dir=ROOT/"tests",prefix="perf_") as temp:
        folder=Path(temp)
        ui=folder/"probe"
        source_hashes=stage(ui)
        files=synthetic(folder)
        if args.measure is None:
            print("预检成功，已准备 5 份不同的百万点输入和隔离源码。未构建、启动或记录实测成绩。")
            return
        if sys.platform!="win32":
            raise RuntimeError("仅支持 Windows")
        program=build(ui,args.measure.resolve(strict=True))
        result=run(folder,program,files)
        result.update(utc=datetime.now(timezone.utc).isoformat(),windows=platform.version(),
                      cpu=platform.processor(),python=platform.python_version(),
                      source_sha256=source_hashes,inputs_sha256=list(files.values()))
        target=ROOT/"tests"/("windows-performance-"+uuid4().hex+".json")
        with target.open("x",encoding="utf8") as stream:
            json.dump(result,stream,ensure_ascii=False,indent=2,allow_nan=False)
        print(target)
        if not (result["meets_3s"] and result["crystal_sync"]["meets_30fps"] and
                result["ball_stick"]["meets_30fps"]):
            raise SystemExit(1)


if __name__=="__main__":
    main()
