"""Offline, disposable Release driver. Uses only generated data on private Win32 desktops."""
import argparse
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid
import zipfile

from observe52 import BASE, BUILD, DIST, ROOT, SUMS, TAG, digest, environment, extract, private, save, studio_candidate
from private_windows import _private_child
import measure_workspace as launch
import observe52_small as scaling
import observe52_driver as driver

SDK = Path(r"F:\toolchains\flutter\bin\flutter.bat")


def offline():
    os.environ.update(CRYSTAL_OFFLINE_BUILD="1", FLUTTER_ALREADY_LOCKED="true",
                      NUGET_CERT_REVOCATION_MODE="offline", PIP_NO_INDEX="1",
                      FLUTTER_STORAGE_BASE_URL="http://127.0.0.1:1",
                      HTTP_PROXY="http://127.0.0.1:1", HTTPS_PROXY="http://127.0.0.1:1",
                      NO_PROXY="localhost,127.0.0.1", CI="true", DART_SUPPRESS_ANALYTICS="true",
                      FLUTTER_SUPPRESS_ANALYTICS="true")
    launch.candidate.build_windows.preflight_offline(SDK)


def stage_release(stage, base, *, feedback=False):
    ui = stage / "source/flutter_ui"
    current = launch.UI
    if base:
        files = ["lib", "windows/runner", "assets/logo.png", "pubspec.yaml", "pubspec.lock",
                 "windows/CMakeLists.txt", "windows/flutter/CMakeLists.txt",
                 *["test/" + item for item in launch.DRIVER]]
        data = subprocess.check_output(["git", "archive", "--format=zip", TAG,
                                        *["flutter_ui/" + item for item in files]], cwd=ROOT)
        with zipfile.ZipFile(io.BytesIO(data)) as bundle:
            bundle.extractall(stage / "source")
    else:
        for name in ("lib", "windows/runner"):
            shutil.copytree(current / name, ui / name)
        for name in (*launch.probe_assets(current), "pubspec.yaml", "pubspec.lock",
                     "windows/CMakeLists.txt", "windows/flutter/CMakeLists.txt",
                     *["test/" + item for item in launch.DRIVER]):
            (ui / name).parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(current / name, ui / name)
    for name in launch.candidate.build_windows.OFFLINE_SDK:
        rel = Path("build/windows/x64/packages") / name / (name + ".nupkg")
        (ui / rel).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(current / rel, ui / rel)
    scaling.small_driver(ui)
    if not base:
        driver.adapt(ui)
        if feedback:
            import observe52_feedback
            observe52_feedback.install(ui)
    launch.UI = ui
    return launch.build(stage, SDK)


def run(stage, trial):
    label = "ObservePerf-" + uuid.uuid4().hex
    path = stage / trial
    path.mkdir()
    args = [sys.executable, "-B", str(Path(__file__).resolve()), "--child", label]
    code = _private_child(label, path, environment(path), args)
    if code or not (path / "validated.json").exists():
        log = (path / "probe.log").read_text("utf8") if (path / "probe.log").exists() else ""
        raise RuntimeError("Release trial failed", code, log[-740:])
    data = json.loads((path / "validated.json").read_text("utf8"))
    if trial == "feedback":
        print(json.dumps(data["statistics"]),flush=True)
        return
    if trial == "small":
        print(data["medians"],flush=True)
        return
    print(json.dumps(dict(median_ms=data["median_ms"], cell_fps=data["crystal_sync"]["fps"],
                          bonds_fps=data["ball_stick"]["fps"], flutter_peak=data["flutter_peak_rss_bytes"])))


def child(label):
    folder = Path.cwd()
    stage = folder.parent
    if (stage.parent != BUILD or not stage.name.startswith("observe52-perf-") or
            folder.name not in ("million", "small", "feedback") or stage.resolve() != stage):
        raise ValueError("Unexpected test folder")
    private(label)
    sys.stdout = sys.stderr = Path("probe.log").open("x", encoding="utf8", buffering=1)
    print("PRIVATE DESKTOP VERIFIED")
    program, = (stage / "probe/build/windows").glob("*/runner/Release/crystal_ui.exe")
    origin = json.loads((stage / "origin.json").read_text("utf8"))
    server = stage / DIST / "CrystalServer/CrystalServer.exe"
    if digest(program) != origin["program"] or digest(server) != origin["server"]:
        raise RuntimeError("Probe executables changed")
    trial = folder / "test"
    trial.mkdir()
    runner = launch.run if folder.name == "million" else scaling.small_run
    if origin.get("source_service"):
        shutil.copytree(stage/"python",folder/"python")
    if folder.name == "feedback":
        import observe52_feedback as feedback
        if digest(Path(feedback.__file__)) != origin.get("feedback_driver"):
            raise RuntimeError("Unverified feedback driver")
        frozen = not origin.get("source_service")
        data = feedback.run(trial, program, server, frozen=frozen,
                            backend=scaling.service if frozen else driver.live)
    elif origin.get("source_service"):
        if folder.name == "million":
            data = driver.million_live(trial,program,server)
        else:
            data = scaling.small_run(trial,program,server,backend=driver.live,frozen=False)
    else:
        data = runner(trial, program, server)
    if folder.name == "million" and origin.get("source") == "workspace":
        if data["ball_stick"].get("verified_scope") != "CrystalStudioView/Struct3View":
            raise RuntimeError("Could not confirm the active sample crystal view")
    save(folder / "validated.json", data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, default=BASE)
    parser.add_argument("--sums-sha256")
    parser.add_argument("--source", action="store_true", help="Preflight with a non-frozen service")
    parser.add_argument("--feedback", action="store_true",
                        help="v5.2 only, extra isolated warm-click measurement after both trials")
    args = parser.parse_args()
    base = args.candidate == BASE
    if args.feedback and not args.source and not studio_candidate(args.candidate.name):
        parser.error("Use --feedback with --source or a verified v5.2.0 or v5.2.2 candidate")
    if args.source and not base:
        parser.error("Test a source service or a candidate, separately")
    if not base and not args.sums_sha256:
        parser.error("Supply the verified manifest hash")
    if os.name != "nt" or Path.cwd() != ROOT or BUILD.resolve() != BUILD:
        raise RuntimeError("Run from the desktop source folder on Windows")
    offline()
    stage = Path(tempfile.mkdtemp(prefix="observe52-perf-", dir=BUILD))
    print(stage, flush=True)
    origin = extract(stage, args.candidate, SUMS if base else args.sums_sha256.lower())
    if args.source:
        from observe52_current import prepare
        origin["source_service"] = prepare(ROOT, stage)
        base = False
    if args.feedback:
        import observe52_feedback
        origin["feedback_driver"] = digest(Path(observe52_feedback.__file__))
    program, hashes = stage_release(stage, base, feedback=args.feedback)
    origin.update(source=TAG if base else "workspace", program=digest(program), inputs=hashes,
                  utc=datetime.now(timezone.utc).isoformat(), os=sys.getwindowsversion().build,
                  driver=digest(Path(__file__)), supplement=digest(Path(scaling.__file__)), adapter=digest(Path(driver.__file__)), launcher=digest(Path(launch.__file__)))
    save(stage / "origin.json", origin)
    failures = []
    trials = ["million", "small"]
    if args.feedback:
        trials.append("feedback")
    for trial in trials:
        try:
            run(stage, trial)
        except RuntimeError as exc:
            failures.append(trial)
            print(str(exc), flush=True)
    if failures:
        raise RuntimeError("Incomplete trials", failures)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--child":
        child(sys.argv[2])
    else:
        main()
