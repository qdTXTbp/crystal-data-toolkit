"""Build and activate a native workspace Start.exe after package verification.

The generated executable pins one receipt and six files. End users of the
portable or installed application run the Flutter executable directly.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess

import build_windows

SOURCE = Path(__file__).resolve().parent / "launcher"
PROGRAM = "晶体数据处理工具.exe"
MANIFEST = r"CrystalServer\_internal\flutter_ui\pubspec.yaml"
FILES = (PROGRAM, r"data\app.so", r"CrystalServer\CrystalServer.exe", MANIFEST,
         "flutter_windows.dll", r"data\flutter_assets\assets\logo.png")
LAUNCHER = "Start.exe"
STAMP = "Start.exe.sha256"


def plain(path, *, directory=False):
    info = path.lstat()
    if (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not (stat.S_ISDIR if directory else stat.S_ISREG)(info.st_mode)
            or (not directory and info.st_nlink != 1)
            or path.resolve(strict=True) != path):
        raise ValueError(f"启动器拒绝重定向或特殊文件 {path.name}")
    return info.st_size


def digest(path):
    plain(path)
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def compiler():
    # Use the Visual Studio CMake already used by Flutter, including on
    # computers where CMake itself is not installed in PATH.
    options = []
    path = shutil.which("cmake.exe")
    if path:
        options.insert(0, path)
    for base in ("ProgramFiles(x86)", "ProgramFiles"):
        vs = Path(os.environ.get(base, "")) / "Microsoft Visual Studio/2022"
        if vs.is_absolute():
            options.extend(vs.glob("*/Common7/IDE/CommonExtensions/Microsoft/CMake/CMake/bin/cmake.exe"))
    for name in options:
        candidate = Path(name)
        if candidate.is_absolute() and candidate.is_file():
            return candidate
    raise FileNotFoundError("生成 Start.exe 需本机 Visual Studio 2022 C++ 与 CMake。")


def record_for(app, candidate, version):
    tag, numeric = version
    if not re.fullmatch(rf"candidate-v{re.escape(tag)}-[a-z0-9_]{{8}}", candidate):
        raise ValueError("启动目标名称与工作台版本不一致。")
    return dict(candidate=candidate, version=numeric, hashes={key: digest(app / key) for key in FILES})


def _literal(value):
    # Values passed here are fixed relative paths or validated release names.
    return 'L"' + value.replace("\\", "\\\\") + '"'


def build(stage, candidate, manifest):
    """Generate pins from the verified unpacked files, never from a supplied JSON."""
    plain(stage, directory=True)
    plain(manifest)
    tag, numeric = build_windows.version(manifest)
    text = manifest.read_text("utf-8-sig")
    version_line, = [line[8:].strip(" \t") for line in text.splitlines() if line.startswith("version:")]
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:\+[0-9]+)?", version_line):
        raise ValueError("启动器版本格式无效。")
    record_name = f"verified-v{tag}.json"
    folder = Path("_desktop_build") / candidate / "CrystalDataToolkit"
    record = record_for(stage / folder, candidate, (tag, numeric))
    work = stage / "native"
    work.mkdir()
    # Use the same artwork as the main runner. No runtime lookup of icon files.
    shutil.copyfile(build_windows.UI / "windows/runner/resources/app_icon.ico", work / "app_icon.ico")
    (work / "launch_version.h").write_text(
        f'#define CDT_VERSION_PARTS {numeric.replace(".", ",")}\n'
        f'#define CDT_FILE_VERSION "{numeric}\\0"\n', encoding="ascii")
    receipt = stage / "_desktop_build" / record_name
    with receipt.open("xb") as stream:
        stream.write(json.dumps(record, sort_keys=True, ensure_ascii=True).encode("ascii"))
    major, minor, patch, build_no = map(int, numeric.split("."))
    pins = [
        f'constexpr DWORD kHigh = {(major << 16) | minor}u;',
        f'constexpr DWORD kLow = {(patch << 16) | build_no}u;',
        f'constexpr char kManifestVersion[] = "{version_line}";',
        f'constexpr wchar_t kFolder[] = {_literal(str(folder))};',
        f'constexpr wchar_t kReceipt[] = {_literal(str(receipt.relative_to(stage)))};',
        f'constexpr char kReceiptHash[] = "{digest(receipt)}";',
        f'constexpr wchar_t kProgram[] = {_literal(PROGRAM)};',
        f'constexpr wchar_t kPackedManifest[] = {_literal(MANIFEST)};',
        'constexpr Pin kFiles[] = {',
        *(f'    {{{_literal(key)}, "{value}"}},' for key, value in record["hashes"].items()),
        '};',
    ]
    (work / "launch_pins.h").write_text("\n".join(pins) + "\n", encoding="utf8")
    workspace_source = stage / "desktop/flutter_ui/pubspec.yaml"
    workspace_source.parent.mkdir(parents=True)
    shutil.copyfile(manifest, workspace_source)
    cmake = compiler()
    for options in (["--log-level=WARNING", "-S", SOURCE, "-B", work,
                     "-G", "Visual Studio 17 2022", "-A", "x64"],
                    ["--build", work, "--config", "Release", "--target", "Start"]):
        subprocess.run([cmake, *options], check=True, timeout=180, cwd=stage)
    launcher = stage / LAUNCHER
    (work / "Release" / LAUNCHER).rename(launcher)
    return launcher, receipt


def check(launcher, app):
    plain(launcher)
    reply = subprocess.run([launcher, "--check-only"], cwd=app.parent, capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW, timeout=30)
    if reply.returncode or reply.stdout.decode("utf8").rstrip("\r\n") != str(app / PROGRAM):
        raise ValueError(f"Start.exe 目标核验失败，退出码 {reply.returncode}。")


def _prior(path):
    if not os.path.lexists(path):
        return None
    if plain(path) > 2 * 1024 * 1024:
        raise ValueError(f"已有文件未由本工具生成，保留 {path.name}。")
    return path.read_bytes()


def activate(launcher, receipt, app):
    """Switch the workspace after the private desktop run. Preserve unknown EXEs."""
    root = app.parents[2]
    staging = root / "_desktop_build"
    plain(staging, directory=True)
    if app.parent.parent != staging or app.name != "CrystalDataToolkit":
        raise ValueError("工作台必须使用已验证的本地候选目录。")
    manifest = root / "desktop/flutter_ui/pubspec.yaml"
    version = build_windows.version(manifest)
    if (receipt.name != f"verified-v{version[0]}.json"
            or json.loads(receipt.read_bytes()) != record_for(app, app.parent.name, version)):
        raise ValueError("启动前版本或本地文件发生变化，请重新核验。")
    dest = root / LAUNCHER
    stamp = staging / STAMP
    target = staging / receipt.name
    previous = {path: _prior(path) for path in (target, stamp, dest)}
    if previous[dest] is not None:
        expected = hashlib.sha256(previous[dest]).hexdigest().encode("ascii")
        if previous[stamp] != expected:
            raise ValueError("根目录已有未识别的 Start.exe，未覆盖。")
    staged_stamp = launcher.parent / STAMP
    signature = digest(launcher).encode("ascii")
    # An interrupted switch may have moved this exact stamp back into staging.
    if os.path.lexists(staged_stamp):
        if _prior(staged_stamp) != signature:
            raise ValueError("待启用的 Start.exe 已更改，请重新核验。")
    else:
        with staged_stamp.open("xb") as stream:
            stream.write(signature)
    switched = []
    try:
        for src, dst in ((receipt, target), (staged_stamp, stamp), (launcher, dest)):
            if _prior(dst) != previous[dst]:
                raise ValueError("核验期间启动文件被更改。")
            if previous[dst] is None:
                src.rename(dst)
            else:
                src.replace(dst)
            switched.append((src, dst))
        check(dest, app)
    except Exception:
        for src, dst in reversed(switched):
            dst.rename(src)
            if previous[dst] is not None:
                with dst.open("xb") as stream:
                    stream.write(previous[dst])
        raise
    print("PASS workspace launcher", dest, "->", app / PROGRAM, flush=True)
