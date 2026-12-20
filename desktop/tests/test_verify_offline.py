"""Exercise PowerShell 5.1 using inert synthetic fixtures. Never launch a packaged app."""
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT/"packaging"/"verify_offline.ps1"
SAMPLE = "docs/示例工程/科研工作台-合成示例-v50-8.crystalproject"
RUNNER = "晶体数据处理工具.exe"
SERVER = "CrystalServer/CrystalServer.exe"
PUBSPEC = "CrystalServer/_internal/flutter_ui/pubspec.yaml"
PUBSPEC_VERSION = next(line.partition(":")[2].strip() for line in
                       (ROOT/"flutter_ui/pubspec.yaml").read_text(encoding="utf-8-sig").splitlines()
                       if line.startswith("version:"))
SEMVER, _, BUILD = PUBSPEC_VERSION.partition("+")
MAJOR, MINOR, PATCH = map(int, SEMVER.split("."))
VERSION = SEMVER if PATCH else f"{MAJOR}.{MINOR}"
FILE_VERSION = f"{SEMVER}.{BUILD or '0'}"
PREFIX = f"CrystalDataToolkit-v{VERSION}-windows-"
PS = Path(os.environ.get("SystemRoot", r"C:\Windows"))/"System32/WindowsPowerShell/v1.0/powershell.exe"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def version_fixture(major=MAJOR, patch=PATCH):
    """Minimal PE resource envelope for FileVersionInfo. No code or entry point."""
    buf = bytearray(1024)
    def write(offset, fmt, *values):
        struct.pack_into("<"+fmt, buf, offset, *values)
    buf[:2] = b"MZ"
    write(60, "I", 128)
    write(128, "4sHHIIIHH", b"PE\0\0",0x8664,1,0,0,0,240,0x22)
    optional = 152
    write(optional, "H", 0x20b)
    write(optional+24, "QII", 0x140000000,4096,512)
    write(optional+40, "HHHHHH", 6,0,0,0,6,0)
    write(optional+56, "II",8192,512)
    write(optional+68, "H",3)
    write(optional+108, "I",16)
    write(optional+128, "II",4096,512)
    write(optional+240, "8sIIIIIIHHI",b".rsrc",512,4096,512,512,0,0,0,0,0x40000040)
    for pos,key,child in ((0,16,0x80000018),(24,1,0x80000030),(48,1033,72)):
        write(512+pos,"IIHHHHII",0,0,0,0,0,1,key,child)
    write(512+72,"IIII",4096+96,92,0,0)
    write(512+96,"HHH",92,52,0)
    key = "VS_VERSION_INFO\0".encode("utf-16-le")
    buf[512+102:512+102+len(key)] = key
    high, low = (major << 16) | MINOR, (patch << 16) | int(BUILD or 0)
    write(512+136,"13I",0xFEEF04BD,0x10000,high,low,high,low,0x3f,0,0x40004,1,0,0,0)
    return bytes(buf)


@unittest.skipUnless(os.name=="nt" and PS.is_file(),"Windows PowerShell 5.1")
class VerifyOffline(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=ROOT/"tests",prefix="offline-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.script = SCRIPT
        self.app = self.root/"临时 假包"
        self.scratch = self.root/"临时 文件"
        self.scratch.mkdir()
        self.manifest = self.root/"SHA256SUMS.txt"
        self.portable = self.root/(PREFIX+"portable.zip")
        self.setup_exe = self.root/(PREFIX+"setup.exe")
        self.require_installer = False
        self.report = self.root/"本地 核验.json"
        self.files = {name:b"not executable" for name in (
            SERVER,"data/app.so","flutter_windows.dll","WebView2Loader.dll",
            "webview_windows_plugin.dll","msvcp140.dll","vcruntime140.dll","vcruntime140_1.dll",
            "data/icudtl.dat","data/flutter_assets/AssetManifest.bin","data/flutter_assets/assets/logo.png",
            "CrystalServer/_internal/webui/index.html","CrystalServer/_internal/webui/app-v5-live.js",
            "CrystalServer/_internal/assets/icon_64.b64","CrystalServer/_internal/assets/3Dmol-min.js",
            "CrystalServer/_internal/base_library.zip","CrystalServer/_internal/_sqlite3.pyd")}
        self.files.update({RUNNER:version_fixture(), PUBSPEC:f"name: crystal_ui\nversion: {PUBSPEC_VERSION}\n".encode(),
                           SAMPLE:(ROOT/SAMPLE).read_bytes()})
        self.fixture()

    def fixture(self, *, extra=None):
        (self.app/"工具数据").mkdir(parents=True,exist_ok=True)
        with ZipFile(self.portable,"w",ZIP_DEFLATED) as bundle:
            bundle.mkdir("CrystalDataToolkit/工具数据/")
            for key,data in self.files.items():
                dest = self.app/key
                dest.parent.mkdir(exist_ok=True,parents=True)
                dest.write_bytes(data)
                bundle.writestr("CrystalDataToolkit/"+key,data)
            if extra:
                bundle.writestr(extra,b"unexpected")
        setup_hash = sha(self.setup_exe.read_bytes()) if self.setup_exe.is_file() else "a"*64
        self.manifest.write_text(f"{sha(self.portable.read_bytes())}  {self.portable.name}\n"
                                 f"{setup_hash}  {PREFIX}setup.exe\n",encoding="ascii")
        self.trusted = sha(self.manifest.read_bytes())

    def invoke(self, *, static=True):
        args = [PS,"-NoProfile","-NonInteractive","-ExecutionPolicy","Bypass","-File",self.script,
                "-AppDir",self.app,"-Manifest",self.manifest,"-TrustedManifestSHA256",self.trusted,
                "-Report",self.report]
        if self.require_installer:
            args.append("-RequireInstaller")
        if static:
            args.append("-CheckOnly")
        env = dict(os.environ,TEMP=str(self.scratch),TMP=str(self.scratch),
                   CRYSTAL_DESKTOP_TOKEN="synthetic-secret",CRYSTAL_PROJECT_DB=str(self.root/"private.db"))
        return subprocess.run(args,cwd=self.root,env=env,capture_output=True,timeout=45,
                              creationflags=subprocess.CREATE_NO_WINDOW)

    def check(self, stage=None, *, static=True):
        proc = self.invoke(static=static)
        self.assertTrue(self.report.is_file(),proc.stdout+proc.stderr)
        raw = self.report.read_bytes()
        self.report.unlink()
        self.assertNotIn(self.root.name.encode(),raw)
        self.assertNotIn(b"synthetic-secret",raw+proc.stdout+proc.stderr)
        self.assertFalse((self.root/"private.db").exists())
        result = json.loads(raw)
        self.assertEqual(result["started"],0,result)
        self.assertEqual(result["passed"],stage is None,result)
        self.assertEqual(result.get("failure"),stage,result)
        self.assertEqual(proc.returncode,0 if stage is None else 1,result)
        self.assertFalse(list(self.scratch.glob("CDT-*")))
        return result

    def test_static_valid_package_without_developer_tools(self):
        self.assertTrue(SCRIPT.read_bytes().startswith(b"\xef\xbb\xbf"))
        data = self.check()
        self.assertEqual(data["mode"],"static")
        self.assertFalse(data["installer_checked"])
        self.assertNotIn("installer_sha256", data)
        self.assertTrue(data["powershell"].startswith("5.1."))
        self.assertEqual(data["files"],len(self.files))
        self.assertEqual(data["engine_sha256"],sha(self.files[SERVER]))
        self.assertEqual(data["version"],SEMVER)

    def test_candidate_requires_external_source_copies_and_both_artifacts(self):
        import sys
        from unittest.mock import patch
        with patch.object(sys, "path", [str(ROOT/"packaging"), *sys.path]):
            import verify_candidate as candidate

        self.setup_exe.write_bytes(version_fixture())
        self.fixture()
        self.assertEqual(candidate.verify_manifest(self.root), (self.portable, self.setup_exe))
        self.assertEqual(candidate.verify_manifest(self.root, with_digest=True)[2], self.trusted)
        with self.assertRaises(FileNotFoundError):
            candidate.verify_sidecars(self.root)
        for source in candidate.build_windows.VERIFICATION_FILES:
            (self.root/source.name).write_bytes(source.read_bytes())
        candidate.verify_sidecars(self.root)
        for sidecar in candidate.build_windows.VERIFICATION_FILES:
            target = self.root/sidecar.name
            data = target.read_bytes()
            target.write_bytes(data[:-1]+bytes([data[-1]^1]))
            with self.assertRaisesRegex(ValueError, "包外核验材料"):
                candidate.verify_sidecars(self.root)
            target.write_bytes(data)
        # Exercise the production candidate gate with a synthetic ZIP, an
        # inert PE envelope and the source verifier. Never call smoke_frozen.
        candidate.verify_offline_static(self.root, self.app, self.trusted)
        report = self.root/"offline-static.json"
        result = json.loads(report.read_bytes())
        self.assertEqual(result["started"], 0)
        self.assertTrue(result["installer_checked"])
        report.unlink()
        self.setup_exe.unlink()
        with self.assertRaises(FileNotFoundError):
            candidate.verify_manifest(self.root)
        with self.assertRaises(subprocess.CalledProcessError):
            candidate.verify_offline_static(self.root, self.app, self.trusted)
        self.assertEqual(json.loads(report.read_bytes())["failure"], "installer-file")

    def test_previous_patch_rejected_even_if_manifest_hash_matches(self):
        old = self.manifest.read_bytes().replace(PREFIX.encode(), b"CrystalDataToolkit-v5.0-windows-")
        self.manifest.write_bytes(old)
        self.trusted = sha(old)
        self.check("manifest")
        self.setup_exe.write_bytes(version_fixture(patch=0))
        self.fixture()
        self.check("installer-version")

    def test_workspace_launcher_pins_receipt_and_binary_to_source_version(self):
        # All files are inert fixtures in a private checkout, never a real build.
        packaging = self.root/"desktop/packaging"
        packaging.mkdir(parents=True)
        launcher = packaging/"start_verified.ps1"
        launcher.write_bytes((ROOT/"packaging/start_verified.ps1").read_bytes())
        source = self.root/"desktop/flutter_ui/pubspec.yaml"
        source.parent.mkdir()
        source.write_bytes(self.files[PUBSPEC])
        stage = self.root/"_desktop_build"
        name = f"candidate-v{VERSION}-abcd1234"
        app = stage/name/"CrystalDataToolkit"
        app.mkdir(parents=True)
        hashes = {}
        for rel in (RUNNER, "data/app.so", SERVER, PUBSPEC, "flutter_windows.dll",
                    "data/flutter_assets/assets/logo.png"):
            file = app/rel
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(self.files[rel])
            hashes[str(Path(rel))] = sha(self.files[rel])
        record = dict(candidate=name, version=FILE_VERSION, hashes=hashes)
        receipt = stage/f"verified-v{VERSION}.json"
        old = stage/"verified-v5.0.json"
        old.write_text(json.dumps(record),encoding="ascii")

        def check(accepted):
            reply = subprocess.run([PS,"-NoProfile","-NonInteractive","-ExecutionPolicy","Bypass",
                                    "-File",launcher,"-CheckOnly"],cwd=self.root,timeout=15,
                                   capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
            self.assertEqual(reply.returncode == 0, accepted, reply.stderr[-500:])

        check(False)
        for item in (dict(record,version="5.0.0.0"), dict(record,candidate="candidate-v5.0-abcd1234")):
            receipt.write_text(json.dumps(item),encoding="ascii")
            check(False)
        receipt.write_text(json.dumps(record),encoding="ascii")
        check(True)
        self.assertEqual(json.loads(old.read_text(encoding="ascii")), record)
        (app/PUBSPEC).write_bytes(b"version: 5.0.0\n")
        hashes[str(Path(PUBSPEC))] = sha((app/PUBSPEC).read_bytes())
        receipt.write_text(json.dumps(record),encoding="ascii")
        check(False)
        (app/PUBSPEC).write_bytes(self.files[PUBSPEC])
        hashes[str(Path(PUBSPEC))] = sha(self.files[PUBSPEC])
        (app/RUNNER).write_bytes(version_fixture(patch=0))
        hashes[RUNNER] = sha((app/RUNNER).read_bytes())
        receipt.write_text(json.dumps(record),encoding="ascii")
        check(False)

    def test_optional_setup_present_and_authenticated(self):
        self.setup_exe.write_bytes(version_fixture())
        self.fixture()
        result = self.check()
        self.assertTrue(result["installer_checked"])
        self.assertEqual(result["installer_version"], FILE_VERSION)
        self.assertEqual(result["installer_sha256"], sha(self.setup_exe.read_bytes()))
        self.assertIn("installer-sha256", result["checks"])
        self.setup_exe.write_bytes(version_fixture(4))
        self.check("installer-sha256", static=False)
        self.fixture()
        self.check("installer-version", static=False)
        self.setup_exe.unlink()
        self.require_installer = True
        self.check("installer-file", static=False)

    def test_packaged_webui_must_be_current(self):
        for name in ("webui/index.html", "webui/app-v5-live.js", "assets/icon_64.b64"):
            key = "CrystalServer/_internal/"+name
            data = self.files.pop(key)
            (self.app/key).unlink()
            self.fixture()
            self.check("required-files", static=False)
            self.files[key] = data
        for key in ("CrystalServer/_internal/webui/index-legacy.html",
                    "CrystalServer/_internal/webui/APP.JS",
                    "CrystalServer/_internal/assets/publish_github.py",
                    "CrystalServer/_internal/assets/crystalwalk/run_windows_chrome.bat",
                    "assets/crystalwalk/run_windows_chrome.bat"):
            with self.subTest(key=key):
                self.files[key] = b"legacy"
                self.fixture()
                self.check("archive-paths", static=False)
                del self.files[key]
                (self.app/key).unlink()
                # Do not let empty directories from this negative case mask
                # the next result by failing a different inventory check.
                folder = (self.app/key).parent
                while folder != self.app and not any(folder.iterdir()):
                    folder.rmdir()
                    folder = folder.parent
        self.fixture()
        self.check()

    def test_wrong_trust_or_attachment_never_reaches_launch(self):
        trusted = self.trusted
        self.trusted = "0"*64
        self.check("manifest",static=False)
        self.trusted = trusted
        self.portable.write_bytes(b"changed")
        self.check("zip-sha256",static=False)
        self.fixture()
        self.manifest.write_bytes(self.manifest.read_bytes()*2)
        self.trusted = sha(self.manifest.read_bytes())
        self.check("manifest",static=False)

    def test_extra_file_data_collision_and_altered_engine(self):
        for name in ("leftover.dll","CrystalServer/_internal/extra.pyd","工具数据/用户库.db"):
            with self.subTest(name=name):
                (self.app/name).write_bytes(b"synthetic")
                self.check("archive-paths",static=False)
                (self.app/name).unlink()
        (self.app/SERVER).write_bytes(b"X"*len(self.files[SERVER]))
        self.check("files-sha256",static=False)

    def test_unsafe_zip_names(self):
        for name in ("CrystalDataToolkit/../unsafe","CrystalDataToolkit/DATA/APP.SO",
                     "CrystalDataToolkit/工具数据/user.txt","Another/other.dll"):
            with self.subTest(name=name):
                self.fixture(extra=name)
                self.check("archive-paths",static=False)
                self.assertFalse((self.root/"unsafe").exists())

    def test_required_files_sample_and_version(self):
        original = self.files.copy()
        for key,value,stage in ((RUNNER,version_fixture(4),"version"),(PUBSPEC,b"version: 4.1.0\n","version"),
                                (RUNNER,version_fixture(patch=0),"version"),(PUBSPEC,b"version: 5.0.0\n","version"),
                                (SAMPLE,b"substitute","required-files"),(SERVER,b"","required-files")):
            with self.subTest(key=key):
                self.files = dict(original)
                self.files[key] = value
                self.fixture()
                self.check(stage,static=False)

    def test_isolation_and_cleanup_on_interrupted_launch(self):
        # Instrument a private test copy at the exact process boundary, with
        # no launch switch or test-only bypass in the production script.
        source = SCRIPT.read_text(encoding="utf-8-sig")
        start = "$started = $proc.Start()"
        self.assertEqual(source.count(start),1)
        probe = r"""
        Assert-OfflineCheck ($psi.CreateNoWindow -and -not $psi.UseShellExecute)
        Assert-OfflineCheck (-not $psi.EnvironmentVariables.ContainsKey('CRYSTAL_PROJECT_DB'))
        Assert-OfflineCheck ($psi.EnvironmentVariables['CRYSTAL_DESKTOP_TOKEN'] -cmatch '^[A-F0-9]{64}$')
        Assert-OfflineCheck ($psi.EnvironmentVariables['CRYSTAL_DATA_ROOT'] -eq $Data)
        foreach ($name in @('USERPROFILE','APPDATA','LOCALAPPDATA','TEMP','TMP')) {
            Assert-OfflineCheck ($psi.EnvironmentVariables[$name] -eq $Root)
        }
        Assert-OfflineCheck ($Root -ne $AppDir -and $exe.StartsWith($Root+'\'))
        Assert-OfflineCheck ([IO.File]::Exists([IO.Path]::Combine($Root,$sample)))
        Assert-OfflineCheck (-not [IO.File]::Exists([IO.Path]::Combine($Root,$runner)))
        $script:stage = 'isolated-probe'
        throw 'Synthetic failure before starting any executable'
        """
        self.script = self.root/"probe.ps1"
        self.script.write_text(source.replace(start,probe),encoding="utf-8-sig")
        result = self.check("isolated-probe",static=False)
        self.assertIn("scratch-removed",result["checks"])
        self.assertIn("isolated-copy",result["checks"])
        self.assertEqual((self.app/SERVER).read_bytes(),self.files[SERVER])

    def test_protocol_with_synthetic_loopback_and_no_process(self):
        # A private copy talks to a minimal loopback double. Retain real HTTP,
        # ZIP hash checks, path guards, status reporting and scratch cleanup.
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from threading import Thread
        scratch = self.scratch
        ids = [f"{i:032x}" for i in range(4)]
        peak = "a"*32

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def send_json(self, value, status=200):
                data = json.dumps(value).encode()
                self.send_response(status)
                self.send_header("Content-Length",str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                if self.path=="/api/state" and not self.headers.get("X-Crystal-Desktop"):
                    return self.send_json({},403)
                if not self.headers.get("X-Crystal-Desktop"):
                    return self.send_json({},401)
                data = next(scratch.glob("CDT-*"))/"隔离 核验"
                target = data/"恢复副本"/"样例"
                if self.path=="/api/health":
                    self.server.starts += 1
                    root = data if self.server.starts==1 else target
                    return self.send_json(dict(data_root=str(root),frozen=True,writable=True,version=VERSION))
                if self.path=="/api/desktop/projects":
                    return self.send_json({"projects":[] if self.server.starts==1 else [{"id":i} for i in ids]})
                if self.path=="/api/desktop/project/protection" and self.command=="POST":
                    doc = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                    if doc!={"action":"import","path":str(data.parent/SAMPLE)}:
                        return self.send_json({},400)
                    (target/"项目").mkdir(parents=True)
                    (target/"项目"/"projects.sqlite3").write_bytes(b"fixture")
                    counts = {key:{"count":n} for key,n in (("projects",4),("assets",7),("results",13))}
                    return self.send_json(dict(unavailable=0,counts=counts,path=str(target)))
                if self.path.startswith("/api/desktop/project?id="):
                    first = self.path.split("=")[1]==ids[0]
                    results = [{"operation":"quality"}]*3
                    if first:
                        results.append(dict(operation="peaks",id=peak))
                    return self.send_json(dict(assets=[{}]*(1 if first else 2),results=results))
                if self.path.startswith(f"/api/desktop/project/publication?id={ids[0]}&result={peak}&"):
                    dest = target/"分析结果"/"模拟.zip"
                    dest.parent.mkdir()
                    hashes = {}
                    with ZipFile(dest,"x") as out:
                        for ext in ("png","svg","pdf","tiff","eps","xlsx","docx"):
                            name = ("table." if ext.endswith("x") else "figure.")+ext
                            out.writestr(name,ext)
                            hashes[name] = sha(ext.encode())
                        if self.server.corrupt:
                            hashes["table.docx"] = "0"*64
                        out.writestr("manifest.json",json.dumps(dict(project=ids[0],result=peak,sha256=hashes)))
                    return self.send_json({"path":str(dest)})
                self.send_json({},404)

            do_POST = do_GET

        with HTTPServer(("127.0.0.1",0),Handler) as server:
            source = SCRIPT.read_text(encoding="utf-8-sig")
            first = source.index("$started = $proc.Start()")
            end = source.index("$script:stage = 'loopback-health'",first)
            self.script = self.root/"loopback.ps1"
            code = source[:first]+f"$port = {server.server_port}\n        "+source[end:]
            self.assertNotIn("$proc.Start()",code)
            self.script.write_text(code,encoding="utf-8-sig")
            worker = Thread(target=server.serve_forever,daemon=True)
            worker.start()
            try:
                for corrupt in (False,True):
                    server.starts = 0
                    server.corrupt = corrupt
                    result = self.check("publication-integrity" if corrupt else None,static=False)
                    self.assertEqual((result["projects"],result["assets"],result["results"]),(4,7,13))
                    self.assertEqual(server.starts,2)
                    self.assertIn("scratch-removed",result["checks"])
                    if not corrupt:
                        self.assertEqual(result["export_formats"],7)
            finally:
                server.shutdown()
                worker.join(timeout=5)

    def test_report_must_be_new_outside_app(self):
        self.report.write_bytes(b"keep")
        self.assertNotEqual(self.invoke().returncode,0)
        self.assertEqual(self.report.read_bytes(),b"keep")
        self.report = self.app/"extra.json"
        self.assertNotEqual(self.invoke().returncode,0)
        self.assertFalse(self.report.exists())
