import ast
from contextlib import redirect_stderr
import io
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import Mock,patch
from zipfile import ZipFile

import launcher
import server_main
from core import settings
from server import routes_desktop as routes
from workbench import first_run as wizard
from workbench.store import Projects


def archive():
    stream=io.BytesIO()
    with ZipFile(stream,"w") as z:
        z.writestr("Si__R10001__sample.txt","##NAMES=Si\n##RRUFFID=R10001\n100,10\n101,12")
    return stream.getvalue()


class FirstRun(TestCase):
    key="fair_oriented"
    def setUp(self):
        tmp=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.pref=self.root/"user"/"welcome.json"
        for module,func,value in [(wizard.settings,"data_root",str(self.root)),
                                  (wizard,"preferences_path",self.pref),
                                  (wizard.engine,"detect_ui_lang","zh")]:
            p=patch.object(module,func,return_value=value)
            p.start()
            self.addCleanup(p.stop)
        self.fetch=Mock()
        self.service=wizard.Installer(self.fetch)

    def act(self,action,**kw):
        return self.service.handle(dict(action=action,**kw))

    def wait(self):
        self.service.worker.join(35)
        self.assertFalse(self.service.worker.is_alive())
        return self.act("status")

    def test_welcome_persistence(self):
        self.assertEqual(self.act("preferences"),dict(language="zh",completed=False))
        info=self.act("catalog")
        self.assertGreater(len(info["items"]),3)
        self.fetch.assert_not_called()
        self.assertFalse(self.pref.exists())
        self.act("save",language="en")
        with self.assertRaises(ValueError):
            self.act("save",language="XX")
        self.assertEqual(wizard.Installer().handle(dict(action="preferences")),dict(language="en",completed=True))
        self.pref.write_text("broken",encoding="utf-8")
        self.assertFalse(self.act("preferences")["completed"])

    def test_write_probe_preserves_existing_file(self):
        marker = self.root / ".writetest"
        marker.write_bytes(b"preserve existing contents")
        self.assertTrue(settings._can_write(self.root))
        self.assertEqual(marker.read_bytes(), b"preserve existing contents")
        self.assertEqual(list(self.root.iterdir()), [marker])

    def test_old_ui_cannot_launch(self):
        engine = Mock()
        with patch("subprocess.Popen") as start, patch.dict(sys.modules, jws2csv=engine):
            with self.assertRaisesRegex(ValueError, "已停用"):
                routes.ROUTES[("POST", "/api/desktop/legacy")]({})
            error = io.StringIO()
            with redirect_stderr(error), self.assertRaises(SystemExit) as stop:
                server_main.main(["--legacy"])
            self.assertEqual(stop.exception.code, 2)
            self.assertIn("已停用", error.getvalue())
            for args in (["--legacy"], ["--ui", "tk"], ["--ui"]):
                with self.assertRaises(SystemExit):
                    launcher.main(args)
            start.assert_not_called()
            engine.main.assert_not_called()

    def test_launcher_web_default_and_cli_batch(self):
        web, engine = Mock(), Mock()
        before = sys.argv
        with patch.dict(sys.modules, webapp=web, jws2csv=engine):
            for args, rest in [([], []), (["--browser"], ["--browser"]),
                               (["--ui", "web", "--browser"], ["--browser"])]:
                launcher.main(args)
                web.main.assert_called_once_with(rest)
                web.reset_mock()
            engine.main.assert_not_called()
            args = ["--batch", "合成 样品", "--out", "输出 目录"]
            engine.main.side_effect = lambda: sys.argv[:]
            self.assertEqual(launcher.main(args), ["jws2csv.py", *args])
            self.assertIs(sys.argv, before)
            web.main.assert_not_called()

    def test_runtime_data_omits_only_legacy_web_assets(self):
        # 仅提取收集函数，不初始化 PyInstaller 或启动构建。
        spec = Path(__file__).resolve().parents[1] / "packaging" / "server.spec"
        tree = ast.parse(spec.read_text("utf8"))
        tree.body = [node for node in tree.body
                     if isinstance(node, ast.FunctionDef) and node.name == "runtime_data"]
        scope = {"Path": Path}
        exec(compile(tree, str(spec), "exec"), scope)
        keep = {"webui/index.html", "webui/app-v5-live.js", "assets/crystalwalk/app.js"}
        for name in keep | {"webui/index-legacy.html", "webui/app.js"}:
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.touch()
        files = scope["runtime_data"](self.root.resolve())
        self.assertEqual({Path(f).relative_to(self.root.resolve()).as_posix() for f, _ in files}, keep)

    def test_consent_and_collision(self):
        for extra in [dict(keys=["guide"]),dict(keys=["wrong"],confirm=True),dict(keys=[self.key],confirm=True),
                      dict(keys=["samples","samples"],confirm=True),dict(keys=[self.key],confirm=True,online=1)]:
            with self.assertRaises(ValueError):
                self.act("install",**extra)
        for addr in ("http://www.rruff.net/foo","https://rruff.net.example.org/","file:///tmp"):
            with self.assertRaises(ValueError):
                wizard.allowed(addr)
        dst=wizard.targets(self.root)[self.key][0]
        dst.parent.mkdir()
        dst.write_bytes(b"old")
        with self.assertRaises(ValueError):
            self.act("install",keys=[self.key],confirm=True,online=True)
        self.assertEqual(dst.read_bytes(),b"old")
        self.fetch.assert_not_called()

    def test_upgrade_keeps_previous_reading_material(self):
        study=self.root/"学习资料"
        study.mkdir()
        old=[study/f"{title}-v50-17.html" for title in ("使用说明书与实操课程","科研算法说明")]
        for p in old:
            p.write_bytes(b"old annotated notes")
        states={row["key"]:row["state"] for row in self.act("catalog")["items"]}
        self.assertEqual([states[k] for k in ("guide","methods")],["missing","missing"])
        self.act("install",keys=["guide","methods"],confirm=True)
        self.assertEqual(self.wait()["done"],["guide","methods"])
        for p in old:
            self.assertEqual(p.read_bytes(),b"old annotated notes")
        self.assertIn("S-0032",wizard.targets(self.root)["guide"][0].read_text("utf8"))
        self.fetch.assert_not_called()

    def test_algorithm_guide(self):
        from workbench import algorithm_guide
        item = next(p for p in self.act("catalog")["items"] if p["key"]=="methods")
        self.assertFalse(item["network"])
        self.assertEqual(item["state"],"missing")
        with self.assertRaises(ValueError):
            self.act("install",keys=["methods"])
        self.act("install",keys=["methods"],confirm=True)
        self.assertEqual(self.wait()["done"],["methods"])
        target = wizard.targets(self.root)["methods"][0]
        self.assertEqual(target.read_bytes(),algorithm_guide.html())
        page = target.read_text("utf8")
        root = Path(__file__).resolve().parents[1]
        self.assertEqual(page,(root/"docs/科研算法说明.html").read_text("utf8"))
        self.assertEqual(algorithm_guide.markdown(),(root/"docs/科研算法说明.md").read_text("utf8"))
        self.assertEqual(page.count("<section "), 19)
        self.assertIn("PLS1 分组验证与跨项目重建", page)
        for i,(title,modules,tests,notes,check) in enumerate(algorithm_guide.SECTIONS,1):
            self.assertIn(f'href="#m{i}"',page)
            self.assertIn(f'id="m{i}"',page)
            for m in modules.split():
                self.assertTrue((root/"workbench"/(m+".py")).is_file(),m)
            for t in tests.split():
                self.assertTrue((root/"tests"/("test_"+t+".py")).is_file(),t)
        target.write_text("local edits",encoding="utf8")
        with self.assertRaises(ValueError):
            self.act("install",keys=["methods"],confirm=True)
        self.assertEqual(target.read_text("utf8"),"local edits")
        self.fetch.assert_not_called()

    def test_offline_and_indexed_example(self):
        self.act("install",keys=["guide","samples"],confirm=True)
        state=self.wait()
        self.assertEqual(state["done"],["guide","samples"],state)
        self.fetch.assert_not_called()
        files=wizard.targets(self.root)
        self.assertIn("实操",files["guide"][0].read_text("utf8"))
        folder=files["samples"][0]
        self.assertTrue((folder/"教学晶胞.cif").exists())
        self.assertTrue((folder/"合成标尺.png").read_bytes().startswith(b"\x89PNG"))
        self.assertEqual(len((folder/"合成透过率.csv").read_bytes().splitlines()),352)
        self.assertEqual(len((folder/"中性滤光片.csv").read_bytes().splitlines()),472)
        self.assertEqual(len(list(folder.glob("联合*"))),4)
        self.assertEqual(len(list(folder.glob("窗口对照-*.csv"))),2)
        raw=(folder/"立方索引峰表.csv").read_bytes()
        db=Projects(self.root/"demo.db")
        project=db.create("synthetic")["id"]
        a=db.import_file(project,"example.csv","table",raw)["id"]
        record=db.calculate(project,a,"cell_refine",dict(system="cubic",columns=[1,2,3,4,5],wavelength=1.5406,fit_zero=True))
        self.assertAlmostEqual(record["data"]["metrics"]["晶胞体积 (Å³)"],125,places=6)
        self.assertAlmostEqual(record["data"]["metrics"]["零点 (°)"],.045,places=7)
        def load_width(name):
            return db.import_file(project,name,"table",(folder/name).read_bytes())["id"]
        config=dict(standard="S1",instrument="Demo",shape="gaussian",unit="deg",wavelength=1.5406)
        cal=db.calculate(project,load_width("合成标准峰宽.csv"),"width_standard",config)
        sample=db.calculate(project,load_width("合成样品峰宽.csv"),"crystallite",dict(config,
                confirmed=True,mode="reference",reference=dict(project=project,id=cal["id"]),k=.9))
        wh=sample["data"]["line_width"]["wh"]
        self.assertAlmostEqual(wh["size_nm"],80,places=5)
        self.assertAlmostEqual(wh["strain"],.002,places=7)

    def test_upgrade_study_materials_is_local_and_non_destructive(self):
        from workbench import practice_files
        study=self.root/"学习资料"
        prior=study/"合成练习-v50-5"
        prior.mkdir(parents=True)
        (prior/"笔记.txt").write_bytes(b"my notes")
        old=study/"使用说明书与实操课程-v50-32.html"
        old.write_bytes(b"annotated")
        info=self.act("catalog")
        self.assertEqual(info["study_path"],str(study))
        rows={r["key"]:r for r in info["items"]}
        self.assertTrue(all(rows[k]["upgrade"] for k in ("guide","samples")))
        with patch.object(wizard.os,"startfile",create=True) as launch:
            with self.assertRaises(ValueError):
                self.act("open_study")
            self.act("install",keys=["guide","samples"],confirm=True)
            self.assertEqual(self.wait()["done"],["guide","samples"])
            with self.assertRaises(ValueError):
                self.act("open_study",path="other")
            self.act("open_study")
            launch.assert_called_once_with(str(study),"explore")
        self.assertEqual(old.read_bytes(),b"annotated")
        self.assertEqual((prior/"笔记.txt").read_bytes(),b"my notes")
        samples=next(r for r in self.act("catalog")["items"] if r["key"]=="samples")
        self.assertEqual(samples["state"],"ready")
        self.assertEqual(samples["examples_count"],len(practice_files.FILES))
        self.assertNotEqual(Path(samples["path"]), prior)
        target=Path(samples["path"])/"示例工程"
        self.assertTrue((target/"科研制图"/"钻石磷光.csv").is_file())
        for name in practice_files.FILES:
            self.assertEqual((target/name).read_bytes(),(practice_files.source_root()/name).read_bytes())
        index=(target/"练习索引.txt").read_text("utf-8-sig")
        self.assertIn("GSAS-II",index)
        self.assertIn("COD 1527410",index)
        self.assertEqual({p.name for p in (target/"论文制图").iterdir()},set(practice_files.PAPER_INPUTS))
        self.assertEqual(len(practice_files.PAPER_INPUTS),33)
        self.assertIn("Na+K,Ca,空位,分组",(target/"论文制图/ternary.csv").read_text("utf8"))
        self.fetch.assert_not_called()

    def test_missing_bundled_examples_do_not_publish_partial_directories(self):
        with patch("workbench.practice_files.source_root",return_value=self.root/"missing"):
            self.act("install",keys=["samples"],confirm=True)
            self.assertEqual(self.wait()["failed"][0]["key"],"samples")
        self.assertFalse(wizard.targets(self.root)["samples"][0].exists())

    def test_local_zip_cannot_use_unconfirmed_remote_or_redirected_paths(self):
        params = dict(keys=[self.key],online=False,confirm=True)
        filename = wizard.package_name(self.key)
        local = self.root / filename
        local.write_bytes(archive())
        with patch.object(wizard,"_local_drive",side_effect=AssertionError("drive was probed")):
            with self.assertRaises(ValueError):
                self.act("install",keys=[self.key],confirm=False,local={self.key:str(local)})
            for name in ("\\\\server\\share\\", "//server/share/", "\\\\?\\UNC\\server\\share\\",
                         "\\\\.\\C:\\", "C:\\stage\\..\\", "C:\\stream:content\\"):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    self.act("install",local={self.key:name+filename},**params)
        with patch.object(wizard,"_local_drive",return_value=False), \
                patch.object(wizard,"_plain",side_effect=AssertionError("mapped disk was probed")):
            with self.assertRaises(ValueError):
                self.act("install", local={self.key:str(local)}, **params)
        with patch.object(wizard, "_plain", return_value=False), self.assertRaises(ValueError):
            self.act("install", local={self.key:str(local)}, **params)
        self.fetch.assert_not_called()

    def test_local_zip_changed_after_confirm_fails_without_download(self):
        name = self.root / wizard.package_name(self.key)
        name.write_bytes(archive())
        real_copy = wizard._copy_local
        def replace(key, approved, dest, check):
            name.write_bytes(archive()+b"different")
            real_copy(key,approved,dest,check)
        with patch.object(wizard, "_copy_local",side_effect=replace):
            self.act("install",keys=[self.key],confirm=True,online=False,local={self.key:str(name)})
            state=self.wait()
        self.assertEqual(state["failed"][0]["stage"],"copy")
        self.assertFalse(any(p.exists() for p in wizard.targets(self.root)[self.key]))
        self.fetch.assert_not_called()

    def test_browser_challenge_local_retry_and_index(self):
        denied=io.BytesIO(b"<html/>")
        denied.headers={"Content-Type":"text/html"}
        self.fetch.return_value=denied
        self.act("install",keys=[self.key,"guide"],confirm=True,online=True)
        state=self.wait()
        self.assertEqual(state["failed"][0]["stage"],"browser")
        self.assertEqual(state["done"],["guide"])
        files=wizard.targets(self.root)[self.key]
        self.assertFalse(any(p.exists() for p in files))
        local=self.root/(self.key+".zip")
        local.write_bytes(archive())
        self.act("install",keys=[self.key],local={self.key:str(local)},confirm=True)
        self.assertEqual(self.wait()["done"],[self.key])
        self.assertEqual(files[0].read_bytes(),local.read_bytes())
        self.assertIn("R10001",files[1].read_text("utf8"))
        self.fetch.assert_called_once()

    def test_valid_and_corrupt_remote(self):
        for payload in [b"oops",archive()]:
            stream=io.BytesIO(payload)
            stream.headers={"Content-Length":str(len(payload))}
            self.fetch.return_value=stream
            self.act("install",keys=[self.key],online=True,confirm=True)
            state=self.wait()
            self.assertEqual(bool(state["done"]),payload!=b"oops")
            self.assertEqual(wizard.targets(self.root)[self.key][0].exists(),payload!=b"oops")

    def test_cancel(self):
        started=Event()
        resume=Event()
        def block(url):
            started.set()
            resume.wait(5)
            stream=io.BytesIO(archive())
            stream.headers={}
            return stream
        self.fetch.side_effect=block
        self.act("install",keys=[self.key,"guide"],confirm=True,online=True)
        self.assertTrue(started.wait(3))
        self.act("cancel")
        resume.set()
        state=self.wait()
        self.assertEqual(state["state"],"cancelled")
        self.assertEqual(state["remaining"],[self.key,"guide"])
        self.assertFalse(any(p.exists() for p in wizard.targets(self.root)[self.key]))
