"""Build a local Windows candidate in a fresh directory. Never install or upload it."""
import argparse
from base64 import urlsafe_b64encode
import hashlib
from importlib import metadata
from importlib.util import find_spec
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

PACKAGE = Path(__file__).resolve().parent
ROOT = PACKAGE.parent
sys.path.insert(0, str(ROOT))
from workbench import distribution_docs, practice_files, sc_fonts

UI = ROOT/"flutter_ui"
GSAS_WORKER = "workbench/gsas_refine_worker.py"
UI_FILES = ("webui/index.html", "webui/app-v5-live.js", "assets/icon_64.b64",
            "assets/mcp_catalog.json")
DOCS = ("操作与参考库-v5.3.0.md",
        "发行说明-v5.2.3.md", "命令目录-v5.2.3.md", "命令入口验收-v5.2.3.md",
        "论文图表对照-v5.2.3.html", "论文图表对照-v5.2.3.json", "科研制图验收-v5.2.3.md",
        "专业组件-5.2.3.md", "GSAS精修-5.2.3.md", "工作流节点-5.2.3.md",
        "晶体视图-5.2.3.md", "位移与配位-5.2.3.md", "倾转与位移-5.2.3.md",
        "高压与应变-5.2.3.md", "体数据制图-5.2.3.md", "专业谱学-5.2.3.md",
        "宝石制图-5.2.3.md", "地学制图-5.2.3.md", "同位素年代学-5.2.3.md",
        "参考库与学习-5.2.3.md", "MCP接入-5.2.3.md",
        "迁移与回退-5.2.3.md", "科研出版核查-5.2.3.json",
        "发行说明-v5.2.2.md", "命令目录-v5.2.2.md", "命令入口验收-v5.2.2.md",
        "论文图表对照-v5.2.2.html", "论文制图实操-v5.2.2.md", "论文图表对照-v5.2.2.json",
        "观察-v5.2.2/位点表-出版预览.png", "观察-v5.2.2/分数坐标-85mm.png",
        "观察-v5.2.2/堇青石-周期像.png", "观察-v5.2.2/报告-PCA.png",
        "发行说明-v5.2.1.md", "发行说明-v5.2.0.md", "验证报告-v5.2.0.md", "迁移与回退-v5.2.0.md",
        "命令目录-v5.2.0.md", "命令入口验收-v5.2.0.md", "交换兼容-v5.2.0.md",
        "晶体工作区-v5.2.0.md", "光谱工作区接口.md", "批量与任务中心-v5.2.0.md",
        "专业工作区核验-v5.2.0.md", "专业工作区核验-v5.2.0.json",
        "发行说明-v5.1.0.md", "专业使用说明书.md", "说明书与实操课程.html", "说明书与实操课程.pdf", "工具实操课程.md",
        "科研算法说明.md", "科研算法说明.html", "迁移指南.md", "验证报告-v5.0.md",
        "晶体与XRD独立验证.md", "XRD独立反射核对.csv", "色度参考验证.md", "升级进度-v5.0.md",
        "XRD展宽验证.md", "光谱独立验证.md", "旧版迁移验证.md", "出版物理尺寸验证.md",
        "离线服务验证.md", "交互性能测量.md", "工作台验收清单.md", "科研功能验收清单.md", "平台验收清单.md", "GSAS交换验证.md", "更新验证.md", "LaTeX导出验证.md",
        "干净机核验.md", "安装卸载核验.md", "集中回归记录-v5.0.json",
        "修复与验证-v5.0.1.md", "集中回归记录-v5.0.1.json",
        "JWS实测验证.md", "JASCO二代实测验证.md", "OPUS序列实测验证.md",
        "采集回执与仪器能力.md", "仪器外标重建.md", "报告模板交换.md", "仪器目录与方法记录.md",
        "厂商结果对照.md",
        "仪器档案与状态.md", "样品与参考校正.md", "SPC序列与子谱.md", "OPUS光谱.md",
        "序列特征窗趋势.md", "线性外标复用.md", "JCAMP光谱交换.md", "仪器文本与数据点表.md",
        "工作流整批定量.md", "多变量光谱定量.md",
        "示例工程/README.md", "示例工程/科研工作台-合成示例-v50-8.crystalproject",
        *("示例工程/"+n for n in practice_files.FILES))
CRT = ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll")
INTERNAL = "CrystalServer/_internal/"
CERTIFI = "certifi/cacert.pem"
NATIVE_MANIFEST = "data/flutter_assets/NativeAssetsManifest.json"
FONT_MANIFEST = "data/flutter_assets/FontManifest.json"
FONT_SOURCE = UI/"assets/fonts"
FONT_DIR = "data/flutter_assets/assets/fonts"
SC_ASSETS = (*sc_fonts.FILES, *sc_fonts.NOTICES)
ICON_FONT = "CrystalScience.ttf"
ICON_FAMILY = "Crystal Science"
EMPTY_NATIVE = b'{"format-version":[1,0,0],"native-assets":{}}'
SAMPLE_PROJECT = "docs/示例工程/科研工作台-合成示例-v50-8.crystalproject"
SAMPLE_HASH = "d725490bb2ed30abe0139c6dbd523b8d10f9150c3641308f479d945242282341"
GUIDES = (PACKAGE/"README.md", ROOT/"使用说明.txt", ROOT/"User_Guide.txt")
REQUIRED = ("晶体数据处理工具.exe", "CrystalServer/CrystalServer.exe",
            "CrystalServer/_internal/flutter_ui/pubspec.yaml", "data/app.so",
            "WebView2Loader.dll", "webview_windows_plugin.dll", "LICENSE", *CRT,
            "flutter_windows.dll", "data/icudtl.dat", "data/flutter_assets/AssetManifest.bin",
            "native_assets.json", NATIVE_MANIFEST, FONT_MANIFEST,
            "data/flutter_assets/NOTICES.Z", "data/flutter_assets/fonts/MaterialIcons-Regular.otf",
            "data/flutter_assets/shaders/ink_sparkle.frag", "data/flutter_assets/shaders/stretch_effect.frag",
            "README.md", "使用说明.txt", "User_Guide.txt",
            "assets/crystalwalk/index.html", INTERNAL+"assets/3Dmol-min.js",
            "data/flutter_assets/assets/logo.png", INTERNAL+"base_library.zip",
            INTERNAL+f"python{sys.version_info.major}{sys.version_info.minor}.dll",
            INTERNAL+"_sqlite3.pyd", INTERNAL+"_tkinter.pyd",
            INTERNAL+GSAS_WORKER,
            INTERNAL+"wasmtime/win32-x86_64/_wasmtime.dll",
            INTERNAL+"third-party/wasmtime/LICENSE", INTERNAL+"matplotlib/mpl-data/matplotlibrc",
            *(INTERNAL+"assets/cie/"+name+".csv" for name in (
                "CIE_xyz_1931_2deg","CIE_xyz_1964_10deg","CIE_std_illum_D65",
                "CIE_std_illum_D50","CIE_std_illum_A_1nm")),
            *(INTERNAL+name for name in UI_FILES),
            *(f"{FONT_DIR}/{name}" for name in (*SC_ASSETS, ICON_FONT)))


def science_icons(path):
    """Compare rendered glyphs by code point, independent of Flutter subsetting metadata."""
    # Build/verification only. The packaged application does not need this parser.
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    from fontTools.ttLib import TTFont, TTLibError

    try:
        with TTFont(path) as font:
            cmap = font.getBestCmap()
            if font["name"].getBestFamilyName() != ICON_FAMILY or not cmap:
                raise ValueError
            glyphs = font.getGlyphSet()
            icons = {}
            for code, name in cmap.items():
                pen = DecomposingRecordingPen(glyphs)
                glyphs[name].draw(pen)
                if not pen.value:
                    raise ValueError
                icons[code] = (glyphs[name].width, pen.value)
            return font["head"].unitsPerEm, icons
    except (TTLibError, KeyError, IndexError, struct.error, ValueError) as exc:
        raise ValueError(f"图标字体无效 {path.name}") from exc


def verify_fonts(folder):
    """Check the family/weight mappings and the single shared offline font directory."""
    expected = {
        "MaterialIcons": [(400, "fonts/MaterialIcons-Regular.otf")],
        ICON_FAMILY: [(400, "assets/fonts/"+ICON_FONT)],
        sc_fonts.SANS: [(w, "assets/fonts/"+n) for w, n in zip((400, 600, 700), sc_fonts.FILES[:3], strict=True)],
        sc_fonts.SERIF: [(w, "assets/fonts/"+n) for w, n in zip((400, 700), sc_fonts.FILES[3:], strict=True)],
    }
    try:
        manifest = json.loads((folder/FONT_MANIFEST).read_text("utf8"))
        families = {}
        for item in manifest:
            family = item["family"]
            if family in families or any(face.get("style", "normal") != "normal" for face in item["fonts"]):
                raise ValueError
            families[family] = sorted((face.get("weight", 400), face["asset"]) for face in item["fonts"])
        if families != expected:
            raise ValueError
    except (ValueError, KeyError, AttributeError, TypeError) as exc:
        raise ValueError("Flutter 字体清单中的字体、路径或字重不符。") from exc

    bundled = folder/FONT_DIR
    for name in SC_ASSETS:
        with (FONT_SOURCE/name).open("rb") as src, (bundled/name).open("rb") as dst:
            if hashlib.file_digest(src, "sha256").digest() != hashlib.file_digest(dst, "sha256").digest():
                raise ValueError(f"随包字体或许可与源码不一致 {name}")
    if science_icons(bundled/ICON_FONT) != science_icons(FONT_SOURCE/ICON_FONT):
        raise ValueError(f"随包图标字体字符或轮廓与源码不一致 {ICON_FONT}")


def crt_source():
    # Flutter runner and WebView plug-in directly import these three libraries.
    # Use the x64 redistributable tree, never the build machine's System32/PATH.
    roots = {Path(os.environ[key])/"Microsoft Visual Studio"
             for key in ("ProgramFiles", "ProgramFiles(x86)") if os.environ.get(key)}
    dirs = [p for root in roots for p in root.glob("*/*/VC/Redist/MSVC/*")
            if re.fullmatch(r"14(?:\.\d+)+",p.name)]
    if os.environ.get("VCToolsRedistDir"):
        path = Path(os.environ["VCToolsRedistDir"])
        if path.is_absolute() and re.fullmatch(r"14(?:\.\d+)+",path.name):
            dirs.append(path)
    for root in sorted(dirs,key=lambda p:tuple(map(int,p.name.split("."))),reverse=True):
        for path in sorted(root.glob("x64/Microsoft.VC*.CRT")):
            if all((path/name).is_file() for name in CRT):
                return path
    raise FileNotFoundError("缺少 Visual Studio 的 MSVC x64 再分发运行库。")


def stage_crt(source, folder):
    for name in CRT:
        src, dst = source/name, folder/name
        if dst.is_symlink() or (dst.exists() and dst.read_bytes()!=src.read_bytes()):
            raise ValueError(f"候选目录存在冲突的运行库 {name}")
        if not dst.exists():
            with src.open("rb") as stream, dst.open("xb") as target:
                shutil.copyfileobj(stream,target)


def public_ca_bundle(path, rel):
    # A PEM extension is never sufficient. Accept only the certifi wheel's
    # recorded certificate bundle at PyInstaller's exact expected location.
    if rel.as_posix()!=INTERNAL+CERTIFI or path.stat().st_size>2*1024*1024:
        return False
    try:
        wheel = metadata.distribution("certifi")
    except metadata.PackageNotFoundError:
        return False
    entries = [entry for entry in wheel.files or () if entry.as_posix()==CERTIFI]
    if len(entries)!=1 or not entries[0].hash or entries[0].hash.mode!="sha256":
        return False
    data = path.read_bytes()
    digest = urlsafe_b64encode(hashlib.sha256(data).digest()).decode("ascii").rstrip("=")
    return (digest==entries[0].hash.value and b"-----BEGIN CERTIFICATE-----" in data and
            b"-----END CERTIFICATE-----" in data and b"PRIVATE KEY" not in data.upper())


def version(manifest):
    text = manifest.read_text(encoding="utf-8-sig")
    lines = [line for line in text.splitlines() if line.startswith("version:")]
    match = (re.fullmatch(r"version:[ \t]*([0-9]+)\.([0-9]+)\.([0-9]+)(?:\+([0-9]+))?[ \t]*", lines[0])
             if len(lines) == 1 else None)
    if not match or any(part and len(part) > 1 and part.startswith("0") for part in match.groups()):
        raise ValueError("Flutter 版本格式无效。")
    parts = tuple(int(n or 0) for n in match.groups())
    if any(n > 65535 for n in parts):
        raise ValueError("Windows 版本号各段不得超过 65535。")
    # Only the historical 5.0.0 release was published under a two-part tag.
    label = "5.0" if parts[:3] == (5, 0, 0) else ".".join(map(str, parts[:3]))
    return label, ".".join(map(str, parts))


VERIFICATION_FILES = (PACKAGE/"verify_offline.ps1", ROOT/"docs"/"干净机核验.md",
                      PACKAGE/"verify_install.ps1", ROOT/"docs"/"安装卸载核验.md")


def release_version():
    """The standalone clean-machine scripts have no checkout to consult.
    Check their independent version pins before staging or verifying a release.
    """
    current, numeric = version(UI/"pubspec.yaml")
    classic = re.findall(r'^_MANUAL_VERSION\s*=\s*"([^"]+)"', (ROOT/"jws2csv.py").read_text("utf-8"), re.M)
    if classic != [current]:
        raise ValueError("经典引擎版本与 Flutter 版本不一致。")
    for path in VERIFICATION_FILES:
        if path.suffix != ".ps1":
            continue
        pins = re.findall(r"^\$targetVersion = \[version\]'([^']+)'$", path.read_text("utf-8-sig"), re.M)
        if pins != [numeric]:
            raise ValueError(f"{path.name} 的离线核验版本与 Flutter 不一致，应为 {numeric}。")
    return current, numeric


def stage_verification(out):
    """Keep the evaluator outside the app being checked and the two-entry update manifest."""
    files = []
    for source in VERIFICATION_FILES:
        target = out/source.name
        with source.open("rb") as src, target.open("xb") as dst:
            shutil.copyfileobj(src, dst)
        files.append(target)
    lines = []
    for path in [out/"SHA256SUMS.txt", *files]:
        with path.open("rb") as stream:
            lines.append(f"{hashlib.file_digest(stream,'sha256').hexdigest()}  {path.name}")
    return lines


def preflight(flutter, compiler):
    root = subprocess.check_output(["git","rev-parse","--show-toplevel"], cwd=ROOT, text=True).strip()
    if Path(root).resolve() != ROOT.parent:
        raise ValueError("源码位置与 Git 根不一致。")
    for file in (flutter, compiler, *VERIFICATION_FILES, PACKAGE/"installer.iss", PACKAGE/"server.spec",
                 PACKAGE/"workspace_launcher.py", PACKAGE/"launcher/launcher.cpp",
                 PACKAGE/"launcher/launcher.rc", PACKAGE/"launcher/CMakeLists.txt",
                 UI/"windows/runner/resources/app_icon.ico",
                 *(FONT_SOURCE/name for name in (*SC_ASSETS, ICON_FONT)),
                 PACKAGE/"publish_desktop.ps1", PACKAGE/"ChineseSimplified.isl", *GUIDES,
                 ROOT/"assets/icon.ico", ROOT/"LICENSE", ROOT/"assets/crystalwalk/index.html",
                 ROOT/GSAS_WORKER, PACKAGE/"mcp_smoke523.py",
                 ROOT/"assets/3Dmol-min.js",
                 ROOT/".extension-runtime/wasmtime-51.0.0.dist-info/licenses/LICENSE",
                 ROOT/".extension-runtime/wasmtime/win32-x86_64/_wasmtime.dll",
                 *(ROOT/"docs"/n for n in DOCS)):
        if not file.is_file():
            raise FileNotFoundError(file)
    # Fail before invoking either compiler if the app and the broker diverge.
    subprocess.run([sys.executable, "-B", "-X", "utf8", str(ROOT/"tests/build_mcp_catalog523.py")],
                   cwd=ROOT, check=True)
    distribution_docs.validate_handbook(ROOT/"docs")
    for name in DOCS:
        distribution_docs.document(name, DOCS)
    for name in UI_FILES:
        if not (ROOT/name).stat().st_size:
            raise ValueError(f"界面资源为空 {name}")
    entry = (ROOT/UI_FILES[0]).read_text("utf8")
    if 'src="app-v5-live.js"' not in entry or re.search(r"""src\s*=\s*["'](?:\./)?app\.js""", entry, re.I):
        raise ValueError("网页入口未使用新版界面。")
    for module in ("PyInstaller","tkinter","_tkinter","_sqlite3","matplotlib","numpy","PIL","openpyxl","fontTools"):
        if not find_spec(module):
            raise ValueError(f"当前 Python 缺少 {module}。")
    science_icons(FONT_SOURCE/ICON_FONT)
    runtime = crt_source()
    import pefile  # Already included in PyInstaller on Windows.
    for name in CRT:
        with pefile.PE(str(runtime/name),fast_load=True) as dll:
            if dll.FILE_HEADER.Machine!=0x8664 or not dll.is_dll():
                raise ValueError(f"不是 x64 再分发运行库 {name}")
    print("x64 运行库",runtime)
    return release_version()


# The installer consumes the entire candidate, so fail on unexpected paths
# instead of filtering them out of the portable ZIP alone.
BLOCKED_DIRS = {".git", ".svn", ".ssh", ".aws", ".azure", ".gnupg", ".dsh", ".codex",
                ".cache", "__pycache__", ".pytest_cache", "cache", "caches", "code cache",
                "gpucache", "logs", "log", "crashpad", "temp", "tmp", "user data", "userdata",
                "profiles", "user_data", "backup", "backups", "工具数据", "项目", "分析结果",
                "恢复副本", "备份", "日志", "缓存", "用户数据"}
PRIVATE_NAME = re.compile(
    r"(?:^|[._ -])(?:credentials?|tokens?|passwords?|secrets?|api[_-]?key|private[_-]?key|"
    r"id_rsa|id_ed25519|cookies|login data|web data|local state|令牌|密钥)(?:[._ -]|$)")
PRIVATE_EXT = re.compile(
    r"\.(?:sqlite3?|db3?|key|p12|pfx|jks|kdbx|ppk|drafts|crystalbackup|crystalproject|"
    r"log|dmp|bak|tmp|cache|pyc|pyo|pdb|partial|jsonl)(?:[.-]|$)")
SAMPLES = {"示例数据/demo.csv", "示例数据/标定.csv", "示例数据/参考峰表.csv"}


def permitted_file(path, rel, allowed):
    name = rel.as_posix()
    if name==SAMPLE_PROJECT:
        return path.stat().st_size==432502 and hashlib.sha256(path.read_bytes()).hexdigest()==SAMPLE_HASH
    lower = path.name.casefold()
    if PRIVATE_EXT.search(lower) or lower.endswith((".pem",".crt")):
        return public_ca_bundle(path,rel)
    # Some Python and Tcl runtimes include modules named secrets or token.
    if PRIVATE_NAME.search(lower) and path.suffix.lower() not in (".py",".tcl",".pyd",".dll"):
        return False
    if name in allowed or name in SAMPLES:
        return True
    if name.startswith("third-party/"):
        return len(rel.parts)==2 and lower.endswith("-license.txt")
    if name.startswith("assets/crystalwalk/"):
        return (len(rel.parts)>=4 and rel.parts[2] in ("Images","scripts","sounds","styles","vendor")
                and path.suffix.lower() in (".png",".svg",".gif",".mp3",".css",".js",".map",
                                            ".ttf",".woff",".woff2",".otf",".eot")) or name=="assets/crystalwalk/LICENSE"
    if not name.startswith(INTERNAL):
        return False
    relative = name[len(INTERNAL):].casefold()
    if relative in ("webui/index-legacy.html", "webui/app.js"):
        return False
    if relative.startswith("assets/") and lower.endswith((".py", ".pyw", ".bat", ".ps1", ".sh", ".cmd")):
        return False
    if lower.endswith((".csv",".xlsx",".xls",".cif",".crystalproject",".docx",".tsv",".xy")):
        return name.startswith(INTERNAL+"matplotlib/mpl-data/sample_data/")
    return True


def payload_files(folder, expected):
    required = set(REQUIRED) | {"docs/"+n for n in DOCS}
    roots = {name.split("/")[0] for name in required if "/" in name} | {"工具数据","示例数据","third-party"}
    files = []
    def check_link(path):
        if path.is_symlink() or getattr(path,"is_junction",lambda: False)():
            raise ValueError(f"分发目录含链接 {path.relative_to(folder)}")

    def checked_walk(parent):
        # iterdir propagates access errors. Check directories before descending.
        for path in sorted(parent.iterdir()):
            rel = path.relative_to(folder)
            check_link(path)
            if not path.resolve().is_relative_to(base):
                raise ValueError(f"分发目录含链接 {rel}")
            lower = path.name.casefold()
            if lower.startswith(".env") or (lower in BLOCKED_DIRS and rel.as_posix()!="工具数据"):
                raise ValueError(f"分发目录含用户数据或敏感文件 {rel}")
            if path.is_dir():
                if ((parent==folder and path.name not in roots) or parent==folder/"工具数据"
                        or (parent==folder/"CrystalServer" and path.name!="_internal")):
                    raise ValueError(f"分发目录含未声明或敏感目录 {rel}")
                checked_walk(path)
            elif not path.is_file() or not permitted_file(path,rel,required):
                raise ValueError(f"分发目录含未声明、用户数据或敏感文件 {rel}")
            else:
                files.append(path)

    check_link(folder)
    base=folder.resolve(strict=True)
    checked_walk(folder)
    for name in sorted(required):
        if not (folder/name).is_file() or not (folder/name).stat().st_size:
            raise FileNotFoundError(name)
    if not (folder/"工具数据").is_dir():
        raise ValueError("缺少工具数据目录。")
    if version(folder/REQUIRED[2]) != expected:
        raise ValueError("已打包服务端的更新检查版本与界面不一致。")
    for name in ("native_assets.json", NATIVE_MANIFEST):
        file=folder/name
        if file.stat().st_size!=len(EMPTY_NATIVE) or file.read_bytes()!=EMPTY_NATIVE:
            raise ValueError(f"Flutter 原生资产清单未经核验 {name}")
    # A separate Python interpreter runs this exact script, outside the PYZ.
    # Matching the ZIP to the candidate alone would accept a stale worker in both.
    worker, source = folder/INTERNAL/GSAS_WORKER, ROOT/GSAS_WORKER
    if worker.stat().st_size != source.stat().st_size or worker.read_bytes() != source.read_bytes():
        raise ValueError(f"GSAS-II 计算脚本与源码不一致 {GSAS_WORKER}")
    verify_fonts(folder)
    distribution_docs.validate_handbook(folder/"docs")
    for name in DOCS:
        if (folder/"docs"/name).read_bytes() != distribution_docs.document(name, DOCS):
            raise ValueError(f"离线文档与源码不一致 {name}")
    for name in UI_FILES:
        if (folder/INTERNAL/name).read_bytes() != (ROOT/name).read_bytes():
            raise ValueError(f"界面资源与源码不一致 {name}")
    for source in GUIDES:
        if (folder/source.name).read_bytes() != source.read_bytes():
            raise ValueError(f"随包说明与源码不一致 {source.name}")
    return files


def installer_command(compiler, source, dest, current, numeric):
    output = dest/f"CrystalDataToolkit-v{current}-windows-setup.exe"
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if dest.resolve().is_relative_to(source.resolve()):
        raise ValueError("安装器输出目录不能位于安装源内。")
    return [compiler,"/Qp",f"/DMySourceDir={source}",f"/DMyOutputDir={dest}",
            f"/DMyAppVersion={current}",f"/DMyFileVersion={numeric}",PACKAGE/"installer.iss"]


# These are the two SDK packages required by webview_windows 0.4.0.
# Verify the extracted compiler inputs too, not just the package files.
OFFLINE_SDK = {
    "Microsoft.Web.WebView2": "d67144c38d18196af4c20d3e28c5cc1dcc0971f69c688032e3159fe37903f8d3",
    "Microsoft.Windows.ImplementationLibrary": "b6b1d55bc8df309105cd7733fd200cccc678d703b61b31398a63a146a7148b09",
}


def verify_sdk_cache(packages, pins):
    for name, expected in pins.items():
        folder = packages/name
        package = folder/(name+".nupkg")
        if not package.is_file() or hashlib.sha256(package.read_bytes()).hexdigest() != expected:
            raise ValueError(f"本地缓存缺失或版本不符，离线构建已停止。{name}")
        with ZipFile(package) as archive:
            required = f"build/native/{name}.targets"
            if required not in archive.namelist():
                raise ValueError(f"找不到 {required}")
            for item in archive.infolist():
                if item.is_dir() or not item.filename.startswith(("build/", "include/", "runtimes/")):
                    continue
                file = folder/item.filename
                if (not file.is_file() or file.resolve() != file or file.read_bytes() != archive.read(item)):
                    raise ValueError(f"离线编译依赖与缓存包不一致。{file.name}")


def preflight_offline(flutter):
    cache = flutter.parent/"cache"
    for path in (cache/"flutter_tools.snapshot", cache/"dart-sdk/bin/dart.exe",
                 cache/"artifacts/engine/windows-x64-release/flutter_windows.dll",
                 UI/".dart_tool/package_config.json", UI/"pubspec.lock"):
        if not path.is_file():
            raise FileNotFoundError(f"离线构建缺少 {path.name}")
    if not shutil.which("nuget.exe"):
        raise FileNotFoundError("离线构建缺少本地 NuGet。")
    verify_sdk_cache(UI/"build/windows/x64/packages", OFFLINE_SDK)


def build(flutter, compiler, current, numeric, *, offline=False):
    staging = ROOT.parent/"_desktop_build"
    if staging.resolve()!=staging:
        raise ValueError("构建目录不得指向源码库外的链接。")
    staging.mkdir(exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix=f"candidate-v{current}-",dir=staging))
    print("构建目录",out,flush=True)
    app = out/"CrystalDataToolkit"
    env = dict(os.environ, PYINSTALLER_CONFIG_DIR=str(out/"cache"),
               FLUTTER_SUPPRESS_ANALYTICS="true", DART_SUPPRESS_ANALYTICS="true")
    if offline:
        env.update(CRYSTAL_OFFLINE_BUILD="1", NUGET_CERT_REVOCATION_MODE="offline",
                   FLUTTER_STORAGE_BASE_URL="http://127.0.0.1:1", PUB_HOSTED_URL="http://127.0.0.1:1",
                   CI="true", PIP_NO_INDEX="1")
    subprocess.run([flutter,"--no-version-check","build","windows","--release","--no-pub","--dart-define=API_BASE=__AUTO__"],
                   cwd=UI,env=env,check=True)
    subprocess.run([sys.executable,"-B","-m","PyInstaller",PACKAGE/"server.spec",
                    "--distpath",out/"engine","--workpath",out/"work"],cwd=ROOT,env=env,check=True)
    subprocess.run(["powershell.exe","-NoProfile","-ExecutionPolicy","Bypass","-File",
                    PACKAGE/"publish_desktop.ps1","-Engine",out/"engine/CrystalServer",
                    "-Output",app],cwd=ROOT,env=env,check=True)
    stage_crt(crt_source(),app)
    for file in GUIDES:
        shutil.copy2(file,app/file.name)
    for name in DOCS:
        target = app/"docs"/name
        target.parent.mkdir(exist_ok=True,parents=True)
        target.write_bytes(distribution_docs.document(name, DOCS))
    files = payload_files(app,(current,numeric))
    prefix = f"CrystalDataToolkit-v{current}-windows-"
    portable, setup = out/(prefix+"portable.zip"),out/(prefix+"setup.exe")
    with ZipFile(portable,"x",compression=ZIP_DEFLATED,compresslevel=6) as z:
        z.mkdir(app.name+"/工具数据/")
        for file in files:
            z.write(file, file.relative_to(out).as_posix())
    with ZipFile(portable) as z:
        if z.testzip() is not None:
            raise ValueError("绿色包 ZIP 校验失败。")
    subprocess.run(installer_command(compiler,app,out,current,numeric),cwd=PACKAGE,check=True)
    lines = []
    for file in (portable, setup):
        if not 0 < file.stat().st_size <= 2*1024**3:
            raise ValueError("候选包为空或超过更新器大小限制。")
        with file.open("rb") as stream:
            lines.append(f"{hashlib.file_digest(stream,'sha256').hexdigest()}  {file.name}")
    with (out/"SHA256SUMS.txt").open("x",encoding="utf-8") as manifest:
        manifest.write("\n".join(lines)+"\n")
    print("\n".join(lines))
    print("请通过独立可信渠道传递以下核验摘要")
    print("\n".join(stage_verification(out)))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--flutter",type=Path,default=shutil.which("flutter.bat") or r"F:\toolchains\flutter\bin\flutter.bat")
    parser.add_argument("--iscc",type=Path,default=shutil.which("ISCC.exe") or
                        str(Path(os.environ.get("LOCALAPPDATA",""))/"Programs/Inno Setup 6/ISCC.exe"))
    parser.add_argument("--build",metavar="EXPECTED_VERSION",help="指定与源码一致的目标版本，例如 5.2.3。省略时仅检查。")
    parser.add_argument("--offline",action="store_true",help="只使用本机已缓存的 Flutter 与 Windows 依赖。")
    args=parser.parse_args()
    flutter,compiler=args.flutter.resolve(),args.iscc.resolve()
    current,numeric=preflight(flutter,compiler)
    if args.offline:
        preflight_offline(flutter)
    print(f"构建依赖检查通过，源码 v{current}，Windows {numeric}。")
    if args.build is not None:
        if args.build!=current:
            parser.error("目标版本与源码不一致，未构建。")
        build(flutter,compiler,current,numeric,offline=args.offline)
