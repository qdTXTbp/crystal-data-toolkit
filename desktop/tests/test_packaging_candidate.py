"""Local candidate packaging checks. Never launch an installer or a packaged app."""
import hashlib
import json
import importlib.util
from base64 import urlsafe_b64encode
from importlib import metadata
import os
import shutil
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("candidate",ROOT/"packaging/build_windows.py")
candidate=importlib.util.module_from_spec(spec)
spec.loader.exec_module(candidate)


class Packaging(unittest.TestCase):
    def setUp(self):
        build=ROOT/"flutter_ui/build"
        build.mkdir(exist_ok=True)
        tmp=tempfile.TemporaryDirectory(prefix="构建 空格 ",dir=build)
        self.addCleanup(tmp.cleanup)
        self.out=Path(tmp.name)
        self.app=self.out/"CrystalDataToolkit"
        for key in candidate.REQUIRED:
            file=self.app/key
            file.parent.mkdir(parents=True,exist_ok=True)
            file.write_text("fixture only",encoding="utf8")
        # Tiny, distinct digest fixtures keep the full CJK files (136 MB) out of
        # each temporary tree and of the synthetic installer. Only the icon font
        # needs actual glyphs, and it is safe to mutate the private copy.
        self.fonts=self.app/candidate.FONT_DIR
        source=self.out/"source-fonts"
        source.mkdir()
        for name in candidate.SC_ASSETS:
            (source/name).write_bytes(name.encode())
            shutil.copyfile(source/name,self.fonts/name)
        shutil.copyfile(candidate.FONT_SOURCE/candidate.ICON_FONT,source/candidate.ICON_FONT)
        shutil.copyfile(source/candidate.ICON_FONT,self.fonts/candidate.ICON_FONT)
        self.enterContext(patch.object(candidate,"FONT_SOURCE",source))
        self.font_manifest=self.app/candidate.FONT_MANIFEST
        self.font_manifest.write_text(json.dumps([
            {"family":"MaterialIcons","fonts":[{"asset":"fonts/MaterialIcons-Regular.otf"}]},
            {"family":"Crystal Sans SC","fonts":[
                {"asset":"assets/fonts/CrystalSansSC-Regular.ttf","weight":400},
                {"asset":"assets/fonts/CrystalSansSC-SemiBold.ttf","weight":600},
                {"asset":"assets/fonts/CrystalSansSC-Bold.ttf","weight":700}]},
            {"family":"Crystal Serif SC","fonts":[
                {"asset":"assets/fonts/CrystalSerifSC-Regular.ttf","weight":400},
                {"asset":"assets/fonts/CrystalSerifSC-Bold.ttf","weight":700}]},
            {"family":"Crystal Science","fonts":[{"asset":"assets/fonts/CrystalScience.ttf"}]},
        ]),encoding="utf8")
        for key in (candidate.NATIVE_MANIFEST,"native_assets.json"):
            (self.app/key).write_bytes(candidate.EMPTY_NATIVE)
        for key in candidate.DOCS:
            file=self.app/"docs"/key
            file.parent.mkdir(parents=True,exist_ok=True)
            file.write_bytes(candidate.distribution_docs.document(key, candidate.DOCS))
        for key in (*candidate.UI_FILES, candidate.GSAS_WORKER):
            shutil.copyfile(ROOT/key,self.app/candidate.INTERNAL/key)
        for source in candidate.GUIDES:
            shutil.copyfile(source,self.app/source.name)
        (self.app/"工具数据").mkdir()
        self.manifest=self.app/candidate.REQUIRED[2]
        shutil.copyfile(ROOT/"flutter_ui/pubspec.yaml", self.manifest)
        self.version = candidate.version(self.manifest)

    def test_shared_fonts_and_notices_match_their_named_sources(self):
        names={"CrystalSansSC-Regular.ttf","CrystalSansSC-SemiBold.ttf","CrystalSansSC-Bold.ttf",
               "CrystalSerifSC-Regular.ttf","CrystalSerifSC-Bold.ttf","CrystalScience.ttf",
               "LICENSE-sans.txt","LICENSE-serif.txt","NOTICE.txt"}
        self.assertEqual({p.name for p in self.fonts.iterdir()},names)
        self.assertEqual({key for key in candidate.REQUIRED if key.startswith(candidate.FONT_DIR+"/")},
                         {"data/flutter_assets/assets/fonts/"+name for name in names})
        candidate.verify_fonts(self.app)
        for name in candidate.SC_ASSETS:
            file=self.fonts/name
            original=file.read_bytes()
            file.write_bytes(original[:-1]+b"!")
            with self.subTest(name=name), self.assertRaisesRegex(ValueError,"字体或许可"):
                candidate.payload_files(self.app,self.version)
            file.write_bytes(original)
        for name in names:
            file=self.fonts/name
            original=file.read_bytes()
            file.unlink()
            with self.subTest(missing=name), self.assertRaisesRegex(FileNotFoundError,name):
                candidate.payload_files(self.app,self.version)
            file.write_bytes(original)

    def test_font_manifest_requires_sc_weights_and_icon_family(self):
        raw=self.font_manifest.read_text("utf8")
        for bad in ("{}", "not json", raw.replace("600","700"),
                    raw.replace("Crystal Science","Other"),
                    raw.replace('"weight": 600','"weight": 600, "style": "italic"'),
                    raw.replace("CrystalSerifSC-Regular.ttf","CrystalSansSC-Regular.ttf"),
                    raw.replace("CrystalScience.ttf","crystalscience.ttf")):
            self.font_manifest.write_text(bad,encoding="utf8")
            with self.subTest(manifest=bad), self.assertRaisesRegex(ValueError,"字体清单"):
                candidate.verify_fonts(self.app)

    def test_icon_subset_requires_every_original_glyph(self):
        from fontTools.subset import Subsetter
        from fontTools.ttLib import TTFont
        source=candidate.FONT_SOURCE/candidate.ICON_FONT
        staged=self.fonts/candidate.ICON_FONT
        with TTFont(source) as font:
            codes=set(font.getBestCmap())
        self.assertTrue(codes)
        for remove_one in (False,True):
            with TTFont(source) as font:
                subset=Subsetter()
                subset.populate(unicodes=codes-{min(codes)} if remove_one else codes)
                subset.subset(font)
                font.save(staged)
            if remove_one:
                with self.assertRaisesRegex(ValueError,"图标字体"):
                    candidate.verify_fonts(self.app)
            else:
                candidate.verify_fonts(self.app)
        # A stale font can have the right code points and wrong drawings.
        with TTFont(source) as font:
            first,second=sorted(codes)[:2]
            for table in font["cmap"].tables:
                if table.isUnicode():
                    table.cmap[first]=table.cmap[second]
            font.save(staged)
        with self.assertRaisesRegex(ValueError,"图标字体"):
            candidate.verify_fonts(self.app)
        staged.write_bytes(b"invalid")
        with self.assertRaisesRegex(ValueError,"图标字体"):
            candidate.verify_fonts(self.app)

    def test_offline_dependency_checks_include_extracted_build_files(self):
        from zipfile import ZipFile
        folder = self.out/"packages"/"Example"
        folder.mkdir(parents=True)
        file = folder/"Example.nupkg"
        targets = "build/native/Example.targets"
        with ZipFile(file, "w") as package:
            package.writestr(targets, b"cached")
        pins = {"Example":hashlib.sha256(file.read_bytes()).hexdigest()}
        with self.assertRaises(ValueError):
            candidate.verify_sdk_cache(folder.parent, pins)
        (folder/targets).parent.mkdir(parents=True)
        (folder/targets).write_bytes(b"cached")
        candidate.verify_sdk_cache(folder.parent, pins)
        (folder/targets).write_bytes(b"stale")
        with self.assertRaises(ValueError):
            candidate.verify_sdk_cache(folder.parent, pins)
        with self.assertRaises(ValueError):
            candidate.verify_sdk_cache(folder.parent, {"Example":"0"*64})

    def test_patch_release_version_and_standalone_verifier_pins(self):
        self.assertEqual(candidate.release_version(), self.version)
        # Both creation and the private desktop guard must use the patch version.
        import sys
        spec = importlib.util.spec_from_file_location("smoke", ROOT/"packaging/smoke_frozen.py")
        smoke = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(smoke)
        with patch.dict(sys.modules, build_windows=candidate), patch.object(smoke, "STAGING", self.out):
            self.assertEqual(smoke.verification_prefix(), f"verify-v{self.version[0]}-")
            with tempfile.TemporaryDirectory(prefix=smoke.verification_prefix(), dir=self.out) as folder:
                stage = Path(folder)
                smoke.require_verification_stage(stage)
                for invalid in (self.out/"verify-v50-abcd1234", self.out/"verify-v5.0-abcd1234",
                                self.out/(stage.name+"-old"), self.app/stage.name):
                    invalid.mkdir()
                    with self.assertRaises(ValueError):
                        smoke.require_verification_stage(invalid)
        for raw, expected in (("5.0.0", ("5.0","5.0.0.0")),
                              ("5.0.1", ("5.0.1","5.0.1.0")),
                              ("5.1.0", ("5.1.0","5.1.0.0")),
                              ("5.0.2", ("5.0.2","5.0.2.0")),
                              ("5.0.1+2", ("5.0.1","5.0.1.2"))):
            self.manifest.write_text(f"version: {raw}\n", encoding="utf8")
            self.assertEqual(candidate.version(self.manifest), expected)
        for raw in ("5.0.01", "5.0.1\nversion: 5.0.0"):
            self.manifest.write_text(f"version: {raw}\n", encoding="utf8")
            with self.assertRaisesRegex(ValueError, "版本"):
                candidate.version(self.manifest)
        wrong = self.out/"wrong.ps1"
        wrong.write_text("$targetVersion = [version]'4.1.0.0'\n", encoding="utf8")
        with patch.object(candidate, "VERIFICATION_FILES", (wrong,)):
            with self.assertRaisesRegex(ValueError, "离线核验版本"):
                candidate.release_version()

    def test_frozen_stdio_uses_both_scopes_in_independent_empty_folders(self):
        import sys
        spec = importlib.util.spec_from_file_location("smoke", ROOT/"packaging/smoke_frozen.py")
        smoke = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(smoke)
        exe = self.app/"CrystalServer/CrystalServer.exe"
        calls = []

        def transcript(command, folder, readonly, *, version):
            self.assertEqual(command, [exe])
            self.assertEqual(version, self.version[0])
            self.assertEqual(folder.parent, self.out)
            self.assertEqual(list(folder.iterdir()), [])
            (folder/"marker").touch()
            calls.append((readonly, folder))
            return 10

        with patch.dict(sys.modules, mcp_smoke523=SimpleNamespace(transcript=transcript)):
            smoke.mcp_broker(exe, self.out, self.version[0])
        self.assertEqual([k for k, _ in calls], [True, False])
        self.assertNotEqual(calls[0][1], calls[1][1])
        self.assertFalse(any(path.exists() for _, path in calls))

    def test_verification_files_are_separate_from_release_manifest(self):
        manifest = self.out/"SHA256SUMS.txt"
        original = b"first\nsecond\n"
        manifest.write_bytes(original)
        checks = candidate.stage_verification(self.out)
        self.assertEqual(manifest.read_bytes(), original)
        self.assertEqual({p.name for p in candidate.VERIFICATION_FILES},
                         {"verify_offline.ps1", "干净机核验.md", "verify_install.ps1", "安装卸载核验.md"})
        self.assertEqual(len(checks), 5)
        for check, source in zip(checks, (manifest, *candidate.VERIFICATION_FILES), strict=True):
            digest, name = check.split("  ")
            self.assertEqual(name, source.name)
            self.assertEqual((self.out/name).read_bytes(), source.read_bytes())
            self.assertEqual(digest, hashlib.sha256(source.read_bytes()).hexdigest())
            self.assertFalse((self.app/name).exists())
        with self.assertRaises(FileExistsError):
            candidate.stage_verification(self.out)

    def test_document_links(self):
        docs = candidate.distribution_docs
        cases = json.loads((ROOT/"tests/document_link_cases.json").read_text("utf8"))
        bundled = ("index.md", "samples/guide.md", "samples/甲.json", "test file.md")
        for path in ("tests/alpha.py", "docs/dev.md", "docs/.private.md", "other/a.py"):
            file=self.out/path
            file.parent.mkdir(exist_ok=True)
            file.write_text("sample")
        self.assertEqual(len(cases),12)
        for link in ("../../file", "..%2F..%2Ffile", "..%5Cprivate", "C%3A/Users",
                     "%00a.md", "%2fdata", ".private.md", "../other/a.py", "missing.md"):
            cases.append(["index.md", link, None])
        for doc, href, expected in cases:
            with self.subTest(doc=doc, href=href):
                if expected is None:
                    with self.assertRaises(ValueError):
                        docs.target(doc, href, bundled, self.out)
                else:
                    path, url = docs.target(doc, href, bundled, self.out)
                    self.assertEqual(path, expected)
                    if path == "source":
                        self.assertEqual(url, docs.SOURCE+("tests/alpha.py#L10" if doc=="index.md" else "docs/dev.md"))
                    else:
                        self.assertIsNone(url)
        data = (self.app/"docs/升级进度-v5.0.md").read_text("utf8")
        self.assertIn("（源码仓库，需联网）]("+docs.SOURCE, data)
        self.assertIn("](验证报告-v5.0.md)", data)

    def test_standalone_refinement_worker_exact_bytes(self):
        path = "CrystalServer/_internal/workbench/gsas_refine_worker.py"
        self.assertIn(path, candidate.REQUIRED)
        worker = self.app / path
        original = worker.read_bytes()
        self.assertEqual(original, (ROOT/"workbench/gsas_refine_worker.py").read_bytes())
        for stale in (original[:-1], bytes([original[0] ^ 1]) + original[1:]):
            worker.write_bytes(stale)
            with self.subTest(size=len(stale)), self.assertRaisesRegex(ValueError, "GSAS-II"):
                candidate.payload_files(self.app, self.version)
        worker.write_bytes(original)
        self.assertIn(worker, candidate.payload_files(self.app, self.version))

    def test_stale_docs_and_legacy_entry(self):
        for key in ("docs/说明书与实操课程.pdf","docs/说明书与实操课程.html","docs/工具实操课程.md",
                    "docs/干净机核验.md","使用说明.txt",*(candidate.INTERNAL+n for n in candidate.UI_FILES)):
            file=self.app/key
            original=file.read_bytes()
            file.write_bytes(b"%PDF-stale%%EOF")
            with self.subTest(path=key), self.assertRaises(ValueError):
                candidate.payload_files(self.app,self.version)
            file.write_bytes(original)
        for key in ("webui/app.js","webui/INDEX-legacy.html","assets/publish_github.py",
                    "assets/crystalwalk/run_windows_chrome.bat"):
            file=self.app/candidate.INTERNAL/key
            file.parent.mkdir(parents=True,exist_ok=True)
            file.write_bytes(b"old")
            with self.subTest(path=key), self.assertRaisesRegex(ValueError,"敏感"):
                candidate.payload_files(self.app,self.version)
            file.unlink()

    def test_isolation(self):
        self.assertEqual(candidate.version(self.manifest),self.version)
        candidate.payload_files(self.app,self.version)
        with self.assertRaisesRegex(ValueError,"版本"):
            candidate.payload_files(self.app,("5.1","5.1.0.0"))
        for name in ("工具数据/data.csv","demo.sqlite3",".env.test","private.key","client.pfx","key.pem"):
            target=self.app/name
            target.write_text("synthetic",encoding="utf8")
            with self.assertRaisesRegex(ValueError,"敏感"):
                candidate.payload_files(self.app,self.version)
            target.unlink()

    def test_unexpected_files_and_private_runtime_artifacts(self):
        for name in ("old.exe","leftover.dll","events.txt","desktop.ini","Release/build.env",
                     "data/old.dll","data/flutter_assets/assets/private.jpg","CrystalServer/debug.exe",
                     "data/flutter_assets/assets/fonts/extra.ttf","data/flutter_assets/assets/fonts/LICENSE.txt",
                     "docs/private.txt","示例数据/real.csv","assets/crystalwalk/scripts/debug.log",
                     "工具数据/项目/one.txt",*(candidate.INTERNAL+item for item in (
                         "service.LOG.2","debug.dmp","cache/ids.json","Code Cache/items.json",
                         "Logs/server.txt","__pycache__/m.pyc","本机/分析结果/results.zip",
                         ".GiT/config",".env.local","app.sqlite3-wal","archive.sqlite-shm",
                         "user.db-journal","user.crystalbackup","old.crystalproject","tmp/run.dat",
                         "session.jsonl","one.drafts-wal","cache.tmp","private.key","id_rsa",
                         "api-key.txt","access_token.json","credentials.ini","private-data.csv"))):
            with self.subTest(name=name):
                target=self.app/name
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(b"synthetic")
                try:
                    with self.assertRaisesRegex(ValueError,"敏感"):
                        candidate.payload_files(self.app,self.version)
                finally:
                    target.unlink()
                    # Remove only newly created, empty fixture directories.
                    parent=target.parent
                    while parent!=self.app and parent!=self.app/"工具数据" and not any(parent.iterdir()):
                        parent.rmdir()
                        parent=parent.parent
        candidate.payload_files(self.app,self.version)

    def test_runtime_exceptions_and_manifests(self):
        for name in ("assets/crystalwalk/scripts/start.js","assets/crystalwalk/styles/font.woff2",
                     *candidate.SAMPLES,"third-party/CrystalWalk-LICENSE.txt",
                     candidate.INTERNAL+"matplotlib/mpl-data/sample_data/demo.csv",
                     candidate.INTERNAL+"wasmtime/__init__.py",candidate.INTERNAL+"token.py"):
            target=self.app/name
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(b"synthetic")
        candidate.payload_files(self.app,self.version)
        for name in (candidate.NATIVE_MANIFEST,"native_assets.json",candidate.SAMPLE_PROJECT):
            target=self.app/name
            backup=target.read_bytes()
            target.write_bytes(backup[:-1]+b"!")
            with self.assertRaisesRegex(ValueError,"清单|敏感"):
                candidate.payload_files(self.app,self.version)
            target.write_bytes(backup)

    @unittest.skipUnless(os.name=="nt","Windows PowerShell")
    def test_publish_only_named_flutter_files(self):
        # Run a copy of the staging script against synthetic files. No compiler,
        # real release folder, project library or installer is accessed.
        source=self.out/"source"
        script=source/"packaging/publish_desktop.ps1"
        script.parent.mkdir(parents=True)
        shutil.copyfile(ROOT/"packaging"/script.name,script)
        self.assertTrue(script.read_bytes().startswith(b"\xef\xbb\xbf"))
        ui=source/"flutter_ui/build/windows/x64/runner/Release"
        engine=source/"engine"
        dest=self.out/"synthetic release"
        runtime=[k for k in candidate.REQUIRED if k.startswith("data/") or
                 ("/" not in k and k.endswith(".dll") and k not in candidate.CRT)]
        for key in (*runtime,"crystal_ui.exe","native_assets.json","old.dll","user.db","old.log",
                    "data/debug.txt","data/flutter_assets/private.json","_cache/secret.key",
                    "data/flutter_assets/assets/fonts/unreviewed.ttf"):
            target=ui/key
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(candidate.EMPTY_NATIVE if key==candidate.NATIVE_MANIFEST else b"stale")
        for folder in ("示例数据","third-party","engine",
                       *("assets/crystalwalk/"+d for d in ("Images","scripts","sounds","styles","vendor"))):
            (source/folder).mkdir(parents=True)
        for key in ("LICENSE","assets/crystalwalk/index.html","assets/crystalwalk/LICENSE",
                    "engine/CrystalServer.exe","assets/crystalwalk/run_windows_chrome.bat"):
            (source/key).write_bytes(b"fixture")
        def publish(output):
            return subprocess.run(["powershell.exe","-NoProfile","-ExecutionPolicy","Bypass","-File",
                                   script,"-Engine",engine,"-Output",output],cwd=source,
                                  capture_output=True,timeout=30)
        proc=publish(dest)
        self.assertEqual(proc.returncode,0,(proc.stdout+proc.stderr)[-900:])
        actual={f.relative_to(dest).as_posix() for f in dest.rglob("*") if f.is_file()}
        self.assertEqual(actual,{*runtime,"晶体数据处理工具.exe","native_assets.json","LICENSE",
                                 "CrystalServer/CrystalServer.exe","assets/crystalwalk/index.html",
                                 "assets/crystalwalk/LICENSE"})
        self.assertEqual((dest/"native_assets.json").read_bytes(),candidate.EMPTY_NATIVE)
        for name in ("CrystalSerifSC-Bold.ttf","CrystalScience.ttf","NOTICE.txt"):
            missing=ui/candidate.FONT_DIR/name
            missing.unlink()
            rejected=self.out/"missing-font"
            self.assertNotEqual(publish(rejected).returncode,0)
            self.assertFalse(rejected.exists())
            missing.write_bytes(b"stale")
        (ui/candidate.NATIVE_MANIFEST).write_bytes(b"unexpected")
        rejected=self.out/"rejected"
        self.assertNotEqual(publish(rejected).returncode,0)
        self.assertFalse(rejected.exists())

    def test_offline_payload(self):
        for name in ("flutter_windows.dll", "data/icudtl.dat", *candidate.CRT,
                     candidate.INTERNAL+"_sqlite3.pyd", candidate.INTERNAL+"base_library.zip",
                     candidate.INTERNAL+"wasmtime/win32-x86_64/_wasmtime.dll"):
            file=self.app/name
            file.write_bytes(b"")
            with self.assertRaises(FileNotFoundError):
                candidate.payload_files(self.app,self.version)
            file.write_bytes(b"fixture")

    def test_runtime_staging(self):
        redist=self.out/"x64"/"Microsoft.VC143.CRT"
        redist.mkdir(parents=True)
        for name in candidate.CRT:
            (redist/name).write_bytes(b"fixture only")
            (self.app/name).unlink()
        candidate.stage_crt(redist,self.app)
        candidate.payload_files(self.app,self.version)
        prior=self.app/candidate.CRT[0]
        prior.write_bytes(b"previous output")
        with self.assertRaisesRegex(ValueError,"冲突"):
            candidate.stage_crt(redist,self.app)
        self.assertEqual(prior.read_bytes(),b"previous output")

    def test_certifi_requires_exact_path_and_wheel_hash(self):
        ca=self.app/candidate.INTERNAL/candidate.CERTIFI
        ca.parent.mkdir(parents=True)
        public=b"-----BEGIN CERTIFICATE-----\nfixture\n-----END CERTIFICATE-----"
        ca.write_bytes(public)
        entry=metadata.PackagePath(candidate.CERTIFI)
        entry.hash=metadata.FileHash("sha256="+urlsafe_b64encode(hashlib.sha256(public).digest()).decode().rstrip("="))
        with patch.object(metadata,"distribution",side_effect=metadata.PackageNotFoundError):
            with self.assertRaisesRegex(ValueError,"敏感"):
                candidate.payload_files(self.app,self.version)
        with patch.object(metadata,"distribution",return_value=SimpleNamespace(files=[entry])):
            self.assertIn(ca,candidate.payload_files(self.app,self.version))
            copied=self.app/"cacert.pem"
            copied.write_bytes(public)
            with self.assertRaisesRegex(ValueError,"敏感"):
                candidate.payload_files(self.app,self.version)
            copied.unlink()
            ca.write_bytes(public+b"modified")
            with self.assertRaisesRegex(ValueError,"敏感"):
                candidate.payload_files(self.app,self.version)
            private=public+b"-----BEGIN PRIVATE KEY-----"
            ca.write_bytes(private)
            entry.hash=metadata.FileHash("sha256="+urlsafe_b64encode(hashlib.sha256(private).digest()).decode().rstrip("="))
            with self.assertRaisesRegex(ValueError,"敏感"):
                candidate.payload_files(self.app,self.version)

    def test_existing_installer_is_never_replaced(self):
        output=self.out/f"CrystalDataToolkit-v{self.version[0]}-windows-setup.exe"
        output.write_bytes(b"previous output")
        with self.assertRaises(FileExistsError):
            candidate.installer_command("ISCC",self.app,self.out,*self.version)
        with self.assertRaisesRegex(ValueError,"安装源内"):
            candidate.installer_command("ISCC",self.app,self.app/"candidate",*self.version)
        self.assertEqual(output.read_bytes(),b"previous output")

    def test_inno_with_synthetic_files(self):
        compiler=Path(os.environ.get("LOCALAPPDATA",""))/"Programs/Inno Setup 6/ISCC.exe"
        if not compiler.is_file():
            self.skipTest("本机没有 Inno Setup 6")
        proc=subprocess.run(candidate.installer_command(compiler,self.app,self.out,*self.version),
                            cwd=ROOT,capture_output=True,timeout=60)
        self.assertEqual(proc.returncode,0,(proc.stdout+proc.stderr)[-900:])
        output=self.out/f"CrystalDataToolkit-v{self.version[0]}-windows-setup.exe"
        self.assertTrue(output.stat().st_size>0)
        script=(ROOT/"packaging/installer.iss").read_text(encoding="utf-8-sig")
        self.assertNotIn("release-v4.1",script)
        self.assertIn('Name: "{app}\\工具数据"; Flags: uninsneveruninstall',script)
