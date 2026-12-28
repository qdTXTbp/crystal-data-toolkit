"""Opt-in v5.1.0 reference + workstation comparison, Windows x64, entirely local.

Run from desktop with python.exe -B tests/observe52.py. Each run creates a new
flutter_ui/build/observe52-* stage. The worktree and existing libraries are not
used to stage the 5.1.0 application. No downloads, desktop activation or pub get.
"""
import argparse
import ctypes as c
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
import uuid
import zipfile

from private_windows import ROOT, _private_child
from smoke_frozen import service
from smoke_window import TITLE
from observe52_native import private, run as run_native

BUILD = ROOT / "flutter_ui/build"
DIST = "CrystalDataToolkit"
NATIVE_CASES = ("native", "drop", "drop-multi")
TAG = "a5451a37b5a8ec69f28e20dddeb79c7930307874"
BASE = ROOT.parent / "_desktop_build/candidate-v5.1.0-pwhqql30"
SUMS = "cabc71fc0040b7ec05f3ba08522297f049c543a64f9bafaef108b51e23ae7b75"
ZIP = "36cfddbe1e0f932298691f403b9a8e6e70598dc4b56f40c94615ff2bd258472d"
SAMPLE = "d725490bb2ed30abe0139c6dbd523b8d10f9150c3641308f479d945242282341"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save(path, data):
    with path.open("x", encoding="utf8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def studio_candidate(name):
    """Preserve trusted history and add v5.2.3 to the candidate checks."""
    return re.fullmatch(r"candidate-v5\.2\.(?:0|2|3)-[\w-]+", name) is not None


def extract(stage, candidate, sums):
    if (candidate.parent != ROOT.parent / "_desktop_build" or candidate.resolve() != candidate
            or not (re.fullmatch(r"candidate-v5\.1\.0-[\w-]+", candidate.name)
                    or studio_candidate(candidate.name))):
        raise ValueError("Expected an absolute local v5.1/5.2 build candidate")
    manifest = candidate / "SHA256SUMS.txt"
    if not re.fullmatch("[0-9a-f]{64}", sums) or digest(manifest) != sums:
        raise ValueError("Unexpected manifest hash")
    archives = list(candidate.glob("CrystalDataToolkit-*-windows-portable.zip"))
    archive, = archives
    sha = digest(archive)
    if ((candidate == BASE and sha != ZIP) or
            [sha, archive.name] not in [line.split() for line in manifest.read_text().splitlines()]):
        raise ValueError("Unexpected ZIP hash")
    with zipfile.ZipFile(archive) as bundle:
        for item in bundle.infolist():
            path = Path(item.filename)
            if (not path.parts or path.parts[0] != DIST or ".." in path.parts
                    or ":" in item.filename or "\\" in item.filename):
                raise ValueError("Invalid release member")
            if "工具数据" not in path.parts:
                bundle.extract(item, stage)
    dist = stage / DIST
    app = dist / (TITLE + ".exe")
    server = dist / "CrystalServer/CrystalServer.exe"
    frozen = dict(application=digest(app), server=digest(server), app_so=digest(dist / "data/app.so"))
    if candidate == BASE and frozen != dict(
        application="7af11f0810acdabcfb63738190cba667643cc7ed17ead27073892798931c878e",
        server="6bab104b2aaae2be7c94d12f46cd52a5473a6b214e9c449580f264e474973438",
        app_so="fcd100e18930facef8cc0528e69b21cc4e0418152ac6150d35a036f6cf81bdb1"):
        raise RuntimeError("Unexpected frozen application")
    return dict(candidate=candidate.name, sha256sums=sums, portable_zip=sha, **frozen)


def prepare_ui(stage, baseline):
    ui = stage / "flutter_ui"
    if baseline:
        raw = subprocess.check_output(["git", "archive", "--format=zip", TAG, "flutter_ui/lib"],
                                      cwd=ROOT)
        with zipfile.ZipFile(io.BytesIO(raw)) as bundle:
            bundle.extractall(stage)
    else:
        shutil.copytree(ROOT / "flutter_ui/lib", ui / "lib")
    deps = Path(".dart_tool/package_config.json")
    (ui / deps).parent.mkdir()
    shutil.copyfile(ROOT / "flutter_ui" / deps, ui / deps)
    config = json.loads((ui / deps).read_text(encoding="utf8"))
    # flutter_tester uses Windows fonts here. The normal 'flutter test' command
    # forces Ahem, rendering unthemed chart axis labels as solid blocks.
    from observe52_scene import DRIVER
    code = DRIVER
    if baseline:
        code = "\n".join(line for line in code.splitlines() if 'DesktopLocale.' not in line)
    (ui / "driver.dart").write_text(code, encoding="utf8")
    files = sorted((ui / "lib").rglob("*.dart"))
    summary = hashlib.sha256("".join(
        f"{p.relative_to(ui).as_posix()} {digest(p)}\n" for p in files).encode()).hexdigest()
    # Release fonts contain only that binary's IconData. A new source snapshot
    # can reference additional glyphs, so use the cached SDK font in a disposable
    # asset tree for source-service exercises. The original bundle stays intact.
    icons = None
    if not baseline:
        sdk = Path(urlsplit(config["flutterRoot"]).path.lstrip("/"))
        assets = ui / "test_assets"
        shutil.copytree(stage / DIST / "data/flutter_assets", assets)
        bundled = assets / "assets/fonts"
        if not bundled.exists():
            shutil.copytree(ROOT / "flutter_ui/assets/fonts", bundled)
        font = sdk / "bin/cache/artifacts/material_fonts/MaterialIcons-Regular.otf"
        target = assets / "fonts/MaterialIcons-Regular.otf"
        icons = dict(bundle=digest(target), sdk=digest(font))
        shutil.copyfile(font, target)
    return dict(source=TAG if baseline else "workspace", dart_files=len(files), tree_sha256=summary, icons=icons,
                flutter=config["flutterVersion"], harness_sha256=digest(ui / "driver.dart"))


def environment(folder):
    root = Path(os.environ["SystemRoot"])
    data = folder / "store"
    data.mkdir()
    prefs = folder / DIST
    prefs.mkdir()
    save(prefs / "welcome.json", dict(language="zh", completed=True))
    save(prefs / "updates.json", dict(auto=False))
    # Neither a user token, an existing settings file nor an update preference is inherited.
    return dict(SystemRoot=root, WINDIR=root, PATH=root / "System32", HOME=folder, USERPROFILE=folder,
                TEMP=folder, TMP=folder, TMPDIR=folder, LOCALAPPDATA=folder, APPDATA=folder,
                CRYSTAL_DATA_ROOT=data, MPLCONFIGDIR=folder / "mpl", MPLBACKEND="Agg",
                HTTP_PROXY="http://127.0.0.1:9", HTTPS_PROXY="http://127.0.0.1:9",
                NO_PROXY="localhost,127.0.0.1", FLUTTER_TEST="true", PYTHONDONTWRITEBYTECODE="1")


def scene(stage, folder, name, env):
    current = name.startswith("studio")
    if current:
        from observe52_current import CASES, service as backend
    else:
        from observe52_cases import CASES
        backend = service
    ui, dist = stage / "flutter_ui", stage / DIST
    deps = ui / ".dart_tool/package_config.json"
    config = json.loads(deps.read_text(encoding="utf8"))
    sdk = Path(urlsplit(config["flutterRoot"]).path.lstrip("/"))
    cache = sdk / "bin/cache"
    engine = cache / "artifacts/engine"
    windows = engine / "windows-x64"
    kernel = ui / "observe.dill"
    assets = ui / "test_assets" if (ui / "test_assets").is_dir() else dist / "data/flutter_assets"
    if not kernel.exists():
        pending = ui / ("compile-" + uuid.uuid4().hex + ".dill")
        build = [cache / "dart-sdk/bin/dartaotruntime.exe", windows / "frontend_server_aot.dart.snapshot",
                 "--sdk-root", str(engine / "common/flutter_patched_sdk") + "/", "--target=flutter",
                 "--packages", deps, "--output-dill", pending, "--enable-asserts",
                 "--track-widget-creation", ui / "driver.dart"]
        with (folder / "compiler.log").open("xb") as out:
            subprocess.run(build, cwd=ui, env=env, stdout=out, stderr=subprocess.STDOUT,
                           check=True, timeout=90, creationflags=subprocess.CREATE_NO_WINDOW)
        pending.rename(kernel)
    exe = dist / "CrystalServer/CrystalServer.exe"
    data = Path(env["CRYSTAL_DATA_ROOT"])
    fixture = dist / "docs/示例工程/科研工作台-合成示例-v50-8.crystalproject"
    if digest(fixture) != SAMPLE:
        raise RuntimeError("Unexpected teaching package")
    if name != "empty" and not current:
        with service(exe, env) as call:
            result = call("desktop/project/protection", dict(action="import", path=str(fixture)))
        restored = Path(result["path"]).resolve(strict=True)
        counts = [result["counts"][k]["count"] for k in ("projects", "assets", "results")]
        if not restored.is_relative_to(data) or counts != [4, 7, 13] or result["unavailable"]:
            raise RuntimeError("Unexpected teaching archive")
        env.update(CRYSTAL_DATA_ROOT=str(restored))
    save(folder / "steps.json", CASES[name])
    with backend(exe, env, local_client=True) as (call, port, token):
        env.update(OBS_PORT=str(port), OBS_TOKEN=token, OBS_ROOT=str(folder),
                   OBS_DIST=str(dist), OBS_ASSETS=str(assets))
        args = [windows / "flutter_tester.exe", "--disable-vm-service",
                f"--icu-data-file-path={windows}/icudtl.dat", "--enable-checked-mode",
                "--verify-entry-points", "--enable-software-rendering", "--non-interactive",
                f"--packages={deps}", f"--flutter-assets-dir={assets}", kernel]
        log = folder / "tester.log"
        with log.open("xb") as out:
            subprocess.run(args, cwd=ui, env=env, stdout=out, stderr=subprocess.STDOUT,
                           check=True, timeout=210, creationflags=subprocess.CREATE_NO_WINDOW)
        if not (folder / "complete").exists() or b"All tests passed!" not in log.read_bytes():
            raise RuntimeError(f"Incomplete script {name}. See tester.log and events.jsonl")
        print("Recorded", name)


def child(label, name):
    folder = Path.cwd()
    stage = folder.parent
    if (not re.fullmatch("Observe52-[a-f0-9]{32}", label) or stage.parent != BUILD
            or not stage.name.startswith("observe52-") or name != folder.name
            or folder.resolve(strict=True) != folder or Path(os.environ["CRYSTAL_DATA_ROOT"]) != folder / "store"):
        raise ValueError("Not an observation stage")
    private(label)
    print("PRIVATE DESKTOP VERIFIED")
    env = dict(os.environ)
    if name in NATIVE_CASES:
        origin = json.loads((stage / "origin.json").read_text("utf8"))
        app = stage / DIST / (TITLE + ".exe")
        if (origin["application"] != digest(app) or
                origin["server"] != digest(stage / DIST / "CrystalServer/CrystalServer.exe") or
                origin["app_so"] != digest(stage / DIST / "data/app.so")):
            raise RuntimeError("Staged application changed")
        studio = studio_candidate(origin["candidate"])
        if name != "native" and not studio:
            raise RuntimeError("WM_DROPFILES is tested only on v5.2")
        output = run_native(label, app, folder / "store", env, studio=studio, drop=name != "native")
        save(folder / "receipt.json", output)
    else:
        scene(stage, folder, name, env)


def main():
    if os.name != "nt" or Path.cwd() != ROOT or c.sizeof(c.c_void_p) != 8 or BUILD.resolve() != BUILD:
        raise ValueError("Run from the desktop source folder on Windows x64")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", action="store_true", help="Source UI + source service, Python 3.15")
    parser.add_argument("--pages",action="store_true",help="All Standard and Expert page checks (use with --workspace)")
    parser.add_argument("--strict", action="store_true", help="Fail for recorded alerts as well")
    parser.add_argument("--case", action="append", help="Repeat to select cases. --workspace defaults to the two Raman sizes")
    parser.add_argument("--candidate", type=Path, default=BASE,
                        help="A v5.2.0, v5.2.2 or v5.2.3 candidate for native, single and multi-file drop checks")
    parser.add_argument("--sums-sha256", help="Trusted SHA-256 of the alternate SHA256SUMS.txt")
    args = parser.parse_args()
    baseline = args.candidate == BASE
    if not baseline and (not studio_candidate(args.candidate.name) or not args.sums_sha256):
        parser.error("A v5.2.0, v5.2.2 or v5.2.3 comparison needs a candidate path and trusted manifest digest")
    if args.workspace:
        if not baseline:
            parser.error("Use --workspace or --candidate separately")
        from observe52_current import CASES
        known = list(CASES)
    elif baseline:
        from observe52_cases import CASES
        known = ["native", *CASES]
    else:
        # A real candidate runs its own UI and frozen service. Scripted screen
        # captures and save-dialog substitution are separate --workspace runs.
        known = list(NATIVE_CASES)
    default = ["studio1366", "studio1920"] if args.workspace else known
    if args.pages:
        if not args.workspace or args.case:
            parser.error("Use --pages with --workspace, without --case")
        default=[k for k in known if k.startswith(("studioStandard","studioExpert"))]
    cases = list(dict.fromkeys(args.case or default))
    if not set(cases).issubset(known):
        parser.error("Available cases: " + ", ".join(known))
    stage = Path(tempfile.mkdtemp(prefix="observe52-", dir=BUILD))
    print(stage, flush=True)
    if args.workspace:
        # Only current fixtures and assets belong in a source UI review.
        # Do not expand an old release or depend on its app icon/font subset.
        dist = stage / DIST
        assets = BUILD / "unit_test_assets"
        shutil.copytree(assets, dist / "data/flutter_assets")
        for rel in ("示例数据/demo.csv", "docs/示例工程/JCAMP-三谱块.jdx",
                    "docs/示例工程/科研工作台-合成示例-v50-8.crystalproject"):
            (dist / rel).parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(ROOT / rel, dist / rel)
        receipt = {"asset_source": "flutter_ui/build/unit_test_assets",
                   "fonts": digest(assets / "FontManifest.json")}
    else:
        receipt = extract(stage, args.candidate, SUMS if baseline else args.sums_sha256.lower())
    receipt.update(utc=datetime.now(timezone.utc).isoformat(), os=sys.getwindowsversion().build)
    if not set(cases).issubset(NATIVE_CASES):
        receipt["ui"] = prepare_ui(stage, baseline and not args.workspace)
    if args.workspace:
        from observe52_current import prepare
        receipt = dict(utc=receipt["utc"], os=receipt["os"], ui=receipt["ui"],
                       asset_source=receipt["asset_source"], fonts=receipt["fonts"], **prepare(ROOT, stage))
    save(stage / "origin.json", receipt)
    failed, alerts = [], []
    from observe52_verify import inspect, studio
    for name in cases:
        folder = stage / name
        folder.mkdir()
        label = "Observe52-" + uuid.uuid4().hex
        argv = [sys.executable, "-B", str(Path(__file__).resolve()), "--child", label, name]
        code = _private_child(label, folder, environment(folder), argv)
        log = folder / "child.log"
        if code != 0 or not log.exists() or not log.read_bytes().startswith(b"PRIVATE DESKTOP VERIFIED"):
            failed.append(name)
            print(f"FAILED {name} ({code}) see {folder}", flush=True)
        else:
            try:
                if name not in NATIVE_CASES:
                    if name.startswith(("studioStandard", "studioExpert")):
                        from observe52_routes import inspect as inspect_pages
                        facts = inspect_pages(folder)
                    else:
                        facts = studio(folder) if args.workspace else inspect(folder, stage / DIST)
                    save(folder / "facts.json", facts)
                    for problem in facts["alerts"]:
                        alerts.append(name)
                        print(name, "OBSERVATION:", problem, flush=True)
                print("RECORDED", name, flush=True)
            except Exception as exc:
                failed.append(name)
                print("VERIFY FAILED", name, repr(exc), flush=True)
    if alerts and args.strict:
        failed.extend(sorted(set(alerts) - set(failed)))
    if failed:
        raise SystemExit("Incomplete: " + ", ".join(failed))


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--child":
        # Do not create a log outside a freshly verified private test directory.
        if (Path.cwd().parent.parent != BUILD or not Path.cwd().parent.name.startswith("observe52-")
                or Path.cwd().name != sys.argv[3]):
            raise SystemExit(2)
        private(sys.argv[2])
        sys.stdout = sys.stderr = Path("child.log").open("x", encoding="utf8", buffering=1)
        child(*sys.argv[2:])
    else:
        main()
