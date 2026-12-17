"""Opt-in checks using simulated time, isolated preferences and in-memory responses."""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from unittest import TestCase, skipUnless
from unittest.mock import patch
from urllib.error import HTTPError

from workbench import updates as up


class UpdateRestart(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.prefs=self.root/"prefs.json"
        timer=patch.object(up.time,"time",return_value=2_000_000_000)
        self.clock=timer.start()
        self.addCleanup(timer.stop)
        self.tag="v5.1"
        self.blob=b"synthetic archive"
        self.name="CrystalDataToolkit-v5.1-windows-portable.zip"
        self.asset=dict(name=self.name,state="uploaded",browser_download_url=up.DOWNLOAD+self.tag+"/"+self.name,
                        size=len(self.blob),digest="sha256:"+sha256(self.blob).hexdigest())
        self.meta=dict(tag_name=self.tag,prerelease=False,draft=False,assets=[self.asset])
        self.calls=[]
        self.u=self.open()

    def request(self,url):
        self.calls.append(url)
        return BytesIO(json.dumps(self.meta).encode() if url==up.FEED else self.blob)

    def open(self,current="5.0.0",fetch=None):
        return up.Updater(self.prefs,self.root/"download",current,fetch or self.request)

    def enable(self):
        self.u.handle(dict(action="configure",auto=True))

    def test_notice_is_only_a_reminder_manual_check_uses_original_feed(self):
        self.enable()
        live=self.u.check(startup=True)
        self.assertTrue(live["available"])
        cached=json.loads(self.prefs.read_bytes())
        self.assertEqual(set(cached),{"auto","last","attempted","notice"})
        self.assertEqual(set(cached["notice"]),{"tag","checksum"})
        self.clock.return_value+=up.DAY-1
        restart=self.open()
        info=restart.handle(dict(action="startup"))
        self.assertTrue(info["cached"])
        self.assertTrue(info["available"])
        self.assertEqual(info["release"],dict(tag=self.tag,packages={}))
        self.assertIsNone(restart.handle(dict(action="status"))["release"])
        self.assertFalse(self.open(self.tag).check(startup=True)["available"])
        with self.assertRaises(ValueError):
            restart.start(self.tag,"portable")
        self.assertEqual(self.calls,[up.FEED])
        report=restart.check()
        self.assertTrue(report["available"])
        report["release"]["packages"]["portable"]["name"]="changed.zip"
        restart.start(self.tag,"portable","cnb")
        restart.worker.join(3)
        self.assertEqual(restart.status()["task"]["state"],"downloaded")
        self.assertEqual(self.calls,[up.FEED,up.FEED,up.MIRROR+self.tag+"/"+self.name])

    def test_offline_attempt_survives_restart_manual_retry_and_expiry(self):
        self.enable()
        first=self.u.check(startup=True)
        self.clock.return_value+=up.DAY
        def offline(url):
            self.calls.append(url)
            raise ConnectionError("private details")
        failed=self.open(fetch=offline).check(startup=True)
        self.assertIn("网络",failed["error"])
        self.assertNotIn("private",failed["error"])
        self.assertIsNone(failed["release"])
        self.assertEqual(failed["last"],first["last"])
        self.clock.return_value+=up.DAY-1
        same=self.open().check(startup=True)
        self.assertFalse(same["available"])
        self.assertEqual(same["error"],failed["error"])
        self.assertEqual(len(self.calls),2)
        self.clock.return_value+=1
        self.assertTrue(self.open().check(startup=True)["available"])
        self.assertEqual(len(self.calls),3)
        # A failed manual refresh must invalidate even a same-second hint.
        self.open(fetch=offline).check()
        again=self.open()
        self.assertFalse(again.check(startup=True)["available"])
        self.assertTrue(again.check()["available"])
        self.assertEqual(self.calls,[up.FEED]*5)

    def test_check_in_progress_releases_lock_and_reserves_attempt(self):
        self.enable()
        entered=Event()
        proceed=Event()
        def slow(url):
            entered.set()
            proceed.wait(3)
            return self.request(url)
        u=self.open(fetch=slow)
        replies=[]
        worker=Thread(target=lambda: replies.append(u.check(startup=True)))
        worker.start()
        try:
            self.assertTrue(entered.wait(1))
            self.assertTrue(u.handle({"action":"status"})["checking"])
            self.assertTrue(u.check(startup=True)["checking"])
            self.assertIn("未完成",self.open().check(startup=True)["error"])
            self.assertEqual(self.calls,[])
            u.handle(dict(action="configure",auto=False))
        finally:
            proceed.set()
            worker.join(3)
        self.assertFalse(replies[0]["available"])
        self.assertFalse(self.open().check(startup=True)["auto"])
        self.assertEqual(self.calls,[up.FEED])

    def test_settings_migration_and_read_only_preferences(self):
        now=self.clock.return_value
        self.prefs.write_text(json.dumps(dict(auto=True,last=now)))
        u=self.open()
        self.assertTrue(u.check(startup=True)["auto"])
        self.assertFalse(self.calls)
        self.clock.return_value+=up.DAY
        with patch.object(u,"save_prefs",side_effect=PermissionError):
            self.assertIn("保存",u.check(startup=True)["error"])
            self.assertFalse(self.calls)
            self.assertTrue(u.check()["available"])
            with self.assertRaisesRegex(ValueError,"偏好保存失败"):
                u.handle(dict(action="configure",auto=False))
            self.assertTrue(u.auto)
        u.handle(dict(action="configure",auto=False))
        self.assertFalse(u.check(startup=True)["available"])
        self.assertFalse(self.open().check(startup=True)["available"])
        self.assertNotIn("notice",json.loads(self.prefs.read_bytes()))
        self.assertEqual(self.calls,[up.FEED])
        self.assertTrue(self.open().check()["available"])

    def test_reject_malformed_or_forged_cache(self):
        self.enable()
        self.u.check(startup=True)
        pristine=json.loads(self.prefs.read_bytes())
        for override in [{"tag":"v5.1/../other"},{"tag":"v99.9"},{"tag":{}},{"checksum":"x"},
                         {"url":"https://example.invalid/"},{"packages":{"portable":self.asset}}]:
            altered=deepcopy(pristine)
            altered["notice"].update(override)
            self.prefs.write_text(json.dumps(altered))
            u=self.open()
            self.assertFalse(u.check(startup=True)["available"])
            with self.assertRaises(ValueError):
                u.start(self.tag,"portable")
        for raw in (b"null",b'{"auto":true,"auto":false}',b'{"auto":1}',b'{"auto":"true"}',
                    b'{"auto":true}'+b" "*4096,b"{",b"\xff"):
            self.prefs.write_bytes(raw)
            self.assertFalse(self.open().check(startup=True)["auto"])
        self.assertEqual(self.calls,[up.FEED])
        # Even a locally recomputed checksum cannot supply a package or a source.
        pristine["notice"]=up._notice("v99.0",pristine["last"])
        self.prefs.write_text(json.dumps(pristine))
        u=self.open()
        self.assertTrue(u.check(startup=True)["cached"])
        with self.assertRaises(ValueError):
            u.start("v99.0","portable")
        self.assertEqual(u.check()["release"]["tag"],self.tag)
        self.assertEqual(self.calls,[up.FEED,up.FEED])

    def test_time_rollback_metadata_and_http_failure(self):
        self.enable()
        self.u.check(startup=True)
        self.clock.return_value-=5
        def bad(url):
            self.calls.append(url)
            return BytesIO(b'{"tag_name":"v1.2","tag_name":"v2.2"}')
        stream=BytesIO()
        def unavailable(url):
            self.calls.append(url)
            raise HTTPError(url,503,"private","",stream)
        failure=self.open(fetch=bad).check(startup=True)
        self.assertIn("格式",failure["error"])
        self.assertFalse(failure["available"])
        self.assertEqual(failure["last"],0)
        self.assertEqual(self.open().check(startup=True)["error"],failure["error"])
        current=self.open(fetch=unavailable).check()
        self.assertIn("HTTP 503",current["error"])
        self.assertTrue(stream.closed)
        self.assertNotIn("private",current["error"])
        self.assertEqual(self.open().check(startup=True)["error"],current["error"])
        self.assertEqual(self.calls,[up.FEED]*3)

    @skipUnless(os.name=="nt","Windows zone identifiers")
    def test_mark_of_web_failure_explains_failing_stage_without_network_retry(self):
        self.u.check()
        for op,args in (("write_bytes",dict(side_effect=OSError("private path"))),
                        ("read_bytes",dict(return_value=b"wrong"))):
            self.calls.clear()
            with patch.object(Path,op,**args):
                self.u.start(self.tag,"portable")
                self.u.worker.join(3)
            task=self.u.status()["task"]
            self.assertEqual(task["state"],"failed")
            self.assertIn("Zone.Identifier",task["error"])
            self.assertNotIn("private",task["error"])
            self.assertNotIn("path",task)
            self.assertEqual(len(self.calls),1)
            self.assertEqual(list(self.u.folder.iterdir()),[])
