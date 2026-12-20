"""Verify a trusted local candidate matching the source version. No installation or publishing. Optional isolated GUI smoke test.

From desktop: python3.15 -B packaging/verify_candidate.py "<candidate directory>"
The manifest checks consistency, not the identity of an external distributor.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

import build_windows
import smoke_frozen

STAGING = build_windows.ROOT.parent / "_desktop_build"
APP = "CrystalDataToolkit"
DATA = APP + "/工具数据/"
RELEASE, FILE_VERSION = build_windows.version(build_windows.UI / "pubspec.yaml")
PREFIX = f"{APP}-v{RELEASE}-windows-"
RECEIPT = f"verified-v{RELEASE}.json"
LIMIT = 2 * 1024**3


def plain(path, *, directory=False):
    """Disallow redirection through a reparse point before reading a file."""
    info = path.lstat()
    if (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not (stat.S_ISDIR if directory else stat.S_ISREG)(info.st_mode)
            or not directory and info.st_nlink != 1):
        raise ValueError(f"禁止链接或特殊文件 {path.name}")
    return info.st_size


def candidate_folder(path):
    candidate = path.absolute()
    if (candidate.parent != STAGING or ".." in candidate.parts
            or not re.fullmatch(rf"candidate-v{re.escape(RELEASE)}-[a-z0-9_]{{8}}", candidate.name)):
        raise ValueError(f"只接受 _desktop_build 下新建的 candidate-v{RELEASE}-随机目录。")
    plain(STAGING, directory=True)
    plain(candidate, directory=True)
    if candidate.resolve(strict=True) != candidate:
        raise ValueError("候选路径不可重定向。")
    return candidate


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_manifest(folder, *, with_digest=False):
    portable = folder / (PREFIX + "portable.zip")
    setup = folder / (PREFIX + "setup.exe")
    manifest = folder / "SHA256SUMS.txt"
    if not 0 < plain(manifest) <= 1024:
        raise ValueError("SHA256SUMS.txt 大小异常。")
    hashes = {}
    raw = manifest.read_bytes()
    for line in raw.decode("ascii").splitlines():
        match = re.fullmatch(r"([0-9a-fA-F]{64})  (.+)", line)
        if not match or match[2] not in (portable.name, setup.name) or match[2] in hashes:
            raise ValueError("SHA256SUMS.txt 含重名、异常条目或未知附件。")
        hashes[match[2]] = match[1].lower()
    for path in (portable, setup):
        if not 0 < plain(path) <= LIMIT or hashes.get(path.name) != sha256(path):
            raise ValueError(f"附件大小、清单或 SHA-256 不匹配 {path.name}")
    print("PASS SHA256SUMS.txt", flush=True)
    if with_digest:
        return portable, setup, hashlib.sha256(raw).hexdigest()
    return portable, setup


def verify_sidecars(folder):
    """Authenticate the external verifier scripts and their instructions."""
    for source in build_windows.VERIFICATION_FILES:
        target = folder / source.name
        size = plain(source)
        expected = sha256(source)
        if not size or plain(target) != size or sha256(target) != expected:
            raise ValueError(f"包外核验材料与源码不一致 {source.name}")
        print("PASS sidecar", target.name, expected, flush=True)


def verify_offline_static(folder, dist, manifest_hash):
    """Exercise the actual clean-machine checks before starting any product processes."""
    report = dist.parent / "offline-static.json"
    ps = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    # Never run a script from the candidate. The reviewed source copy must match it.
    command = [ps, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
               build_windows.PACKAGE / "verify_offline.ps1", "-AppDir", dist,
               "-Manifest", folder / "SHA256SUMS.txt", "-TrustedManifestSHA256", manifest_hash,
               "-Report", report, "-CheckOnly", "-RequireInstaller"]
    subprocess.run(command, cwd=build_windows.ROOT, check=True, timeout=300,
                   creationflags=subprocess.CREATE_NO_WINDOW)
    if not 0 < plain(report) <= 65536:
        raise ValueError("离线静态报告大小异常。")
    result = json.loads(report.read_text(encoding="utf8"))
    if (result.get("passed") is not True or result.get("mode") != "static" or result.get("started") != 0
            or result.get("installer_checked") is not True or result.get("installer_version") != FILE_VERSION
            or result.get("version") != FILE_VERSION.rsplit(".", 1)[0] or result.get("manifest_sha256") != manifest_hash):
        raise ValueError("离线静态报告未确认绿色包和安装器。")
    print("PASS offline verifier, portable and installer", manifest_hash, flush=True)


def verify_pe(path, expected):
    import pefile

    with pefile.PE(str(path), fast_load=True) as pe:
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
        versions = getattr(pe, "VS_FIXEDFILEINFO", ())
        if not versions or pe.is_dll():
            raise ValueError(f"缺少可执行文件版本 {path.name}")
        for record in versions:
            high, low = record.FileVersionMS, record.FileVersionLS
            value = f"{high >> 16}.{high & 65535}.{low >> 16}.{low & 65535}"
            if value != expected:
                raise ValueError(f"文件版本不匹配 {path.name}，期望 {expected}，实际 {value}")
    print("PASS PE", path.name, expected, flush=True)


def extract_checked(portable, app, files, dist):
    # Build all targets from the trusted staged tree, never from archive paths.
    allowed = {}
    for file in files:
        relative = file.relative_to(app)
        if any(part in ("", ".", "..") or part.endswith((".", " ")) or
               re.search(r'[<>:"/\\|?*\x00-\x1f]', part) or
               getattr(os.path, "isreserved", lambda _: False)(part)
               for part in relative.parts):
            raise ValueError(f"Windows 路径无效 {relative}")
        key = APP + "/" + relative.as_posix()
        allowed[key] = (file, relative, plain(file))

    with ZipFile(portable) as archive:
        seen = set()
        for entry in archive.infolist():
            name = entry.filename
            directory = name == DATA
            mode = stat.S_IFMT(entry.external_attr >> 16)
            flags = entry.external_attr & 0xffff
            if (entry.orig_filename != name or name.casefold() in seen
                    or not directory and name not in allowed):
                raise ValueError(f"ZIP 名称异常、重复或不在白名单 {name!r}")
            seen.add(name.casefold())
            if (mode not in (0, stat.S_IFDIR if directory else stat.S_IFREG)
                    or flags & stat.FILE_ATTRIBUTE_REPARSE_POINT
                    or bool(flags & stat.FILE_ATTRIBUTE_DIRECTORY) != directory
                    or entry.flag_bits & 1 or entry.compress_type not in (ZIP_STORED, ZIP_DEFLATED)):
                raise ValueError(f"ZIP 含链接、特殊文件或不支持的压缩方式 {name!r}")
            if entry.file_size != (0 if directory else allowed[name][2]):
                raise ValueError(f"ZIP 文件大小不匹配 {name!r}")
        if len(seen) != len(allowed) + 1:
            raise ValueError("ZIP 缺少文件或工具数据目录。")

        dist.mkdir()
        (dist / "工具数据").mkdir()
        if archive.read(DATA):
            raise ValueError("ZIP 工具数据目录应为空。")
        for name, (original, relative, size) in allowed.items():
            target = dist / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(name) as source, target.open("xb") as output:
                shutil.copyfileobj(source, output, 1024 * 1024)
            if plain(target) != size or sha256(target) != sha256(original):
                raise ValueError(f"ZIP 解压内容不匹配 {relative}")
    print("PASS ZIP paths, sizes, CRC and SHA-256", len(allowed), "files", flush=True)


def verify(path, *, window=False, record=False):
    folder = candidate_folder(path)
    expected = build_windows.release_version()
    if expected != (RELEASE, FILE_VERSION):
        raise ValueError("源码版本与候选版本不一致。")
    verify_sidecars(folder)
    portable, setup, manifest_hash = verify_manifest(folder, with_digest=True)
    app = folder / APP
    plain(app, directory=True)
    files = build_windows.payload_files(app, expected)
    verify_pe(app / "晶体数据处理工具.exe", expected[1])
    verify_pe(setup, expected[1])
    from branding import verify_icons
    verify_icons(app, setup)

    with TemporaryDirectory(prefix=smoke_frozen.verification_prefix(), dir=STAGING) as tmp:
        stage = Path(tmp)
        dist = stage / "dist"
        extract_checked(portable, app, files, dist)
        build_windows.payload_files(dist, expected)
        verify_offline_static(folder, dist, manifest_hash)
        smoke_frozen.run(stage)
        if window:
            import smoke_window
            smoke_window.run(stage)
    if record:
        if not window:
            raise ValueError('A verified workspace launcher requires --window')
        # This local convenience receipt guards against picking an older build
        # by mistake. It does not authenticate a download or replace code signing.
        hashes = {str(p): sha256(app / p) for p in map(Path, (
            '晶体数据处理工具.exe', 'data/app.so', 'CrystalServer/CrystalServer.exe',
            'CrystalServer/_internal/flutter_ui/pubspec.yaml', 'flutter_windows.dll',
            'data/flutter_assets/assets/logo.png'))}
        with TemporaryDirectory(dir=STAGING, prefix='receipt-') as scratch:
            temp = Path(scratch) / RECEIPT
            temp.write_text(json.dumps(dict(candidate=folder.name, hashes=hashes,
                                             version=FILE_VERSION)), encoding='ascii')
            temp.replace(STAGING / temp.name)
    print("PASS candidate", folder.name, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path, help=f"本机受信构建生成的 v{RELEASE} 候选目录")
    parser.add_argument('--window', action='store_true', help='在不切换桌面的独立窗口站桌面测试应用启停')
    parser.add_argument('--record', action='store_true', help='验证通过后将本地 Start.cmd 指向此构建')
    args = parser.parse_args()
    if args.record and not args.window:
        parser.error('--record requires --window')
    verify(args.candidate, window=args.window, record=args.record)
