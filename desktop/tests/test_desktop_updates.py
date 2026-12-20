import hashlib
from http.client import IncompleteRead
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
import threading
from unittest import TestCase, skipUnless
from unittest.mock import MagicMock, patch
from urllib.request import Request

from workbench import updates as up, windows_release


class Updates(TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(t.cleanup)
        root=Path(t.name)
        self.calls=[]
        self.content=b"test fixture"*30000
        self.response=self.content
        self.tag="v4.10"
        self.release=dict(tag_name=self.tag,draft=False,prerelease=False,assets=[])
        for suffix in up.SUFFIXES.values():
            name=f"CrystalDataToolkit-{self.tag}-windows-{suffix}"
            self.release["assets"].append(dict(state="uploaded",name=name,size=len(self.content),
                digest="sha256:"+hashlib.sha256(self.content).hexdigest(),
                browser_download_url=up.DOWNLOAD+self.tag+"/"+name))
        self.u=up.Updater(root/"prefs",root/"out","4.9.1",self.request)

    def request(self,url):
        self.calls.append(url)
        return BytesIO(json.dumps(self.release).encode() if url==up.FEED else self.response)

    def wait(self):
        self.u.worker.join(3)
        self.assertFalse(self.u.worker.is_alive())
        return self.u.status()["task"]

    def test_version(self):
        self.assertEqual(up.version("4.1.0"),up.version("v4.1"))
        self.assertGreater(up.version("v4.10"),up.version("4.9.9"))
        self.assertTrue(up.version(up.installed()))
        for value in ("v5.1-rc.2","v_1.2","4.1/../evil",42,None):
            with self.assertRaises(ValueError):
                up.version(value)
        self.u.current="5.0.0"
        self.assertFalse(self.u.check()["available"])
        with self.assertRaises(ValueError):
            self.u.start(self.tag,"setup")

    def release_asset(self,tag,label,kind="setup"):
        name=f"CrystalDataToolkit-{label}-windows-{up.SUFFIXES[kind]}"
        return dict(self.release["assets"][0],name=name,
                    browser_download_url=up.DOWNLOAD+tag+"/"+name)

    def test_patch_releases_only_offer_a_strictly_newer_version(self):
        for patch in (1, 2):
            tag=f"v5.0.{patch}"
            assets=[self.release_asset(tag,tag,kind) for kind in up.SUFFIXES]
            self.release.update(tag_name=tag,assets=assets)
            for installed in ("5.0", "5.0.0", "5.0.1", "5.0.2", "5.0.3"):
                with self.subTest(tag=tag, current=installed):
                    self.u.current=installed
                    status=self.u.check()
                    expected=installed=="5.0" or int(installed.split(".")[-1])<patch
                    self.assertEqual(status["available"],expected)
                    self.assertEqual(set(status["release"]["packages"]),set(up.SUFFIXES))

    def test_workspace_release_is_available_to_all_50_builds(self):
        tag = "v5.1.0"
        self.release.update(tag_name=tag, assets=[
            self.release_asset(tag, tag, kind) for kind in up.SUFFIXES
        ])
        for current in ("5.0", "5.0.0", "5.0.1", "5.0.2", "5.0.3", "5.1.0", "5.1.1"):
            with self.subTest(current=current):
                self.u.current = current
                status = self.u.check()
                self.assertEqual(status["available"], current.startswith("5.0"))
                self.assertEqual(set(status["release"]["packages"]), {"portable", "setup"})

    def test_zero_patch_asset_names_and_mirror_urls(self):
        for tag in ("v5.0","v5.0.0"):
            for label in ("v5.0","v5.0.0"):
                with self.subTest(tag=tag,label=label):
                    assets=[self.release_asset(tag,label,k) for k in up.SUFFIXES]
                    self.release.update(tag_name=tag,assets=assets)
                    release=self.u.check()["release"]
                    self.assertEqual(release["tag"],tag)
                    for kind,origin,host in [("setup",up.DOWNLOAD,"github"),("portable",up.MIRROR,"cnb")]:
                        asset=self.release_asset(tag,label,kind)
                        self.assertEqual(release["packages"][kind]["name"],asset["name"])
                        self.u.start(tag,kind,host)
                        task=self.wait()
                        self.assertEqual(task["state"],"downloaded")
                        self.assertEqual(Path(task["path"]).name,asset["name"])
                        self.assertEqual(self.calls[-1],origin+tag+"/"+asset["name"])
                    self.u.current="5.0.0"
                    self.assertFalse(self.u.status()["available"])
                    self.u.current="4.9.1"

    def test_zero_patch_reject_duplicate_or_ambiguous_names_per_kind(self):
        tag="v5.0.0"
        exact=self.release_asset(tag,tag)
        alias=self.release_asset(tag,"v5.0")
        other=self.release_asset(tag,"v5.0","portable")
        for duplicate in (exact,alias,dict(alias,digest=None),dict(alias,state="new")):
            self.release.update(tag_name=tag,assets=[exact,other,duplicate])
            self.assertEqual(list(self.u.check()["release"]["packages"]),["portable"])
            with self.assertRaises(ValueError):
                self.u.start(tag,"setup","cnb")
        self.assertTrue(all(url==up.FEED for url in self.calls))

    def test_zero_patch_keeps_exact_origin_tag_and_real_filename(self):
        tag="v5.0.0"
        alias=self.release_asset(tag,"v5.0")
        good=alias["browser_download_url"]
        for bad in (good.replace("/v5.0.0/","/v5.0/"),good.replace("-v5.0-","-v5.0.0-"),
                    good.replace("github.com","example.invalid"),good+"?download",good+"#fragment"):
            self.release.update(tag_name=tag,assets=[dict(alias,browser_download_url=bad)])
            self.assertEqual(up.parse_release(self.release)["packages"],{})
        for actual,label in ((tag,"v5.0.1"),(tag,"v5.00"),(tag,"5.0"),("v5.0.1","v5.0"),
                             ("v5.0.1","v5.0.0"),("v5.0","v5.0.00")):
            self.release.update(tag_name=actual,assets=[self.release_asset(actual,label),{"name":[]}])
            self.assertEqual(up.parse_release(self.release)["packages"],{})

    def test_opt_in(self):
        self.u.handle({"action":"startup"})
        self.assertFalse(self.calls)
        self.u.handle({"action":"configure","auto":True})
        self.assertTrue(self.u.handle({"action":"startup"})["available"])
        again=up.Updater(self.u.prefs,self.u.folder,"4.9.1",self.request)
        self.assertTrue(again.check(startup=True)["auto"])
        self.assertEqual(self.calls,[up.FEED])
        again.check()
        self.assertEqual(len(self.calls),2)

    def test_packages(self):
        with self.assertRaises(ValueError):
            self.u.start(self.tag,"setup")
        self.assertTrue(self.u.check()["available"])
        for tag,kind,host in [("v4.2","setup","github"),(self.tag,"../test","github"),
                              (self.tag,"portable","https://untrusted.invalid")]:
            with self.assertRaises(ValueError):
                self.u.start(tag,kind,host)
        for kind,host in [("setup","github"),("portable","cnb")]:
            self.u.handle(dict(action="download",kind=kind,tag=self.tag,source=host))
            task=self.wait()
            self.assertEqual(task["state"],"downloaded",task)
            path=Path(task["path"])
            self.assertEqual(path.read_bytes(),self.content)
            if os.name=="nt":
                self.assertIn("ZoneId=3",Path(str(path)+":Zone.Identifier").read_text())
            self.assertEqual(self.calls[-1],(up.DOWNLOAD if host=="github" else up.MIRROR)+self.tag+"/"+path.name)
        self.assertEqual(len(list(self.u.folder.iterdir())),2)

    def test_network_fallback(self):
        self.u.check()
        class Interrupted(BytesIO):
            def read(self,n):
                if self.tell():
                    raise ConnectionResetError
                return super().read(n)
        self.u.fetch=lambda url: Interrupted(self.content) if url.startswith(up.DOWNLOAD) else self.request(url)
        self.u.start(self.tag,"portable")
        result=self.wait()
        self.assertEqual(result["source"],"cnb")
        self.assertEqual(Path(result["path"]).read_bytes(),self.content)

    def test_corrupt(self):
        self.u.check()
        for payload in (b"x",self.content+b"x",b"Z"*len(self.content)):
            self.response=payload
            self.u.start(self.tag,"portable")
            self.assertEqual(self.wait()["state"],"failed")
            self.assertFalse(list(self.u.folder.iterdir()))

    def test_invalid_metadata(self):
        asset=self.release["assets"][0]
        for bad in (dict(size=0),dict(size=up.LIMIT+1),dict(digest=None),
                    dict(state="new"),dict(browser_download_url="http://example.invalid")):
            self.release["assets"][0]=dict(asset,**bad)
            self.assertNotIn("setup",self.u.check()["release"]["packages"])
        self.release["draft"]=True
        self.assertTrue(self.u.check()["error"])
        with self.assertRaises(ValueError):
            self.u.start(self.tag,"portable")
        for dest in ("https://untrusted.invalid/file","http://asset.cnb.cool/file",
                     "https://objects.githubusercontent.com@evil.invalid/file"):
            with self.assertRaises(ValueError):
                up.TrustedRedirect().redirect_request(Request(up.DOWNLOAD),None,302,"",{},dest)

    def test_offline_and_stale_result(self):
        self.u.check()
        now=self.u.last
        for clock in (now-1,now+up.DAY):
            with patch.object(up.time,"time",return_value=clock):
                self.assertFalse(self.u.status()["available"])
                with self.assertRaises(ValueError):
                    self.u.start(self.tag,"setup")
        def offline(url):
            raise OSError("private connection info")
        self.u.fetch=offline
        bad=self.u.check()
        self.assertNotIn("private",bad["error"])
        self.assertIsNone(bad["release"])
        self.assertEqual(bad["last"],now)
        self.assertFalse(bad["available"])
        with self.assertRaises(ValueError):
            self.u.start(self.tag,"setup")
        self.u.fetch=self.request
        self.assertTrue(self.u.check()["available"])

    def test_interrupted_chunk_mirror_and_integrity(self):
        self.u.check()
        class Interrupted(BytesIO):
            def read(self,n):
                if self.tell():
                    raise IncompleteRead(b"abc")
                return super().read(n)
        self.u.fetch=lambda url: Interrupted(self.content) if url.startswith(up.DOWNLOAD) else self.request(url)
        self.u.start(self.tag,"portable")
        task=self.wait()
        self.assertEqual(task["source"],"cnb")
        self.assertEqual(Path(task["path"]).read_bytes(),self.content)
        self.u.fetch=self.request
        self.response=b"X"*len(self.content)
        self.calls.clear()
        self.u.start(self.tag,"portable")
        failed=self.wait()
        self.assertEqual(failed["state"],"failed")
        self.assertIn("SHA-256",failed["error"])
        self.assertEqual(len(self.calls),1)
        self.assertEqual(Path(task["path"]).read_bytes(),self.content)
        self.assertFalse(list(self.u.folder.rglob("*.part")))

    def test_offline_retry_and_moved_package(self):
        self.u.check()
        def offline(url):
            raise ConnectionError
        self.u.fetch=offline
        self.u.start(self.tag,"setup")
        self.assertEqual(self.wait()["state"],"failed")
        self.assertFalse(list(self.u.folder.iterdir()))
        self.u.fetch=self.request
        self.u.start(self.tag,"setup")
        task=self.wait()
        self.assertEqual(task["state"],"downloaded")
        Path(task["path"]).unlink()
        with self.assertRaises(ValueError):
            self.u.handle({"action":"folder"})

    def test_metadata_partial_curl_response(self):
        proc=MagicMock()
        proc.stdout=BytesIO(json.dumps(self.release).encode())
        proc.wait.return_value=18
        with self.assertRaises(OSError):
            windows_release.Stream(proc,metadata=True).read(1024*1024+1)

    @skipUnless(os.name=="nt","Windows curl adapter")
    def test_cancel_while_waiting_for_headers(self):
        self.u.check()
        self.u.fetch=up.fetch
        started=threading.Event()
        killed=threading.Event()
        def wait_for_cancel(_n):
            started.set()
            killed.wait(2)
            return b""
        proc=MagicMock()
        proc.stdout.readline.side_effect=wait_for_cancel
        proc.kill.side_effect=killed.set
        invocation=MagicMock()
        invocation.__enter__.return_value=proc
        with patch.object(windows_release.subprocess,"Popen",return_value=invocation) as child, \
                patch.object(windows_release,"executable",return_value=Path(__file__)), \
                patch.object(up,"python_fetch") as fallback:
            self.u.start(self.tag,"portable")
            self.assertTrue(started.wait(2))
            state=self.u.handle({"action":"cancel"})["task"]
            self.assertTrue(state["cancelling"])
            self.assertTrue(killed.wait(0.5))
            task=self.wait()
            self.assertEqual(task["state"],"cancelled")
            self.assertNotIn("cancelling",task)
            self.assertIsNone(self.u.transfer)
            self.assertFalse(list(self.u.folder.iterdir()))
            self.assertEqual(child.call_count,1)
            self.assertIn("--globoff",child.call_args.args[0])
            fallback.assert_not_called()

    def test_verify_is_local_and_restricted_to_downloaded_file(self):
        self.u.check()
        self.u.start(self.tag,"portable")
        package=Path(self.wait()["path"])
        network=list(self.calls)
        with patch.object(up.os,"startfile",create=True) as explore:
            report=self.u.handle(dict(action="verify",path="unknown.exe",sha256="0"*64))
            self.assertEqual(report["task"]["state"],"downloaded")
            self.assertTrue(report["task"]["rechecked"])
            explore.assert_not_called()
            self.u.handle(dict(action="folder",path="unknown.exe"))
            explore.assert_called_once_with(str(package.parent),"explore")
        self.assertEqual(network,self.calls)

    def test_non_windows_verify_does_not_require_a_zone_stream(self):
        self.u.check()
        self.u.start(self.tag,"portable")
        self.assertEqual(self.wait()["state"],"downloaded")
        # Do not change os.name globally: pathlib must keep using the host filesystem.
        with patch.object(up,"os",wraps=os) as platform, patch.object(up,"_verify_internet_zone") as marker:
            platform.name="posix"
            self.assertEqual(self.u.handle(dict(action="verify"))["task"]["state"],"downloaded")
            marker.assert_not_called()

    @skipUnless(os.name=="nt","Windows zone identifiers")
    def test_identical_copy_without_zone_cannot_be_reverified_or_opened(self):
        self.u.check()
        for action,kind in (("verify","setup"),("folder","portable")):
            with self.subTest(action=action):
                self.u.start(self.tag,kind)
                package=Path(self.wait()["path"])
                copy=package.with_name("identical.bin")
                copy.write_bytes(self.content)
                copy.replace(package)
                network=list(self.calls)
                with patch.object(up.os,"startfile") as explore:
                    with self.assertRaisesRegex(ValueError,"SHA-256 已核对.*Zone.Identifier.*缺失或无法读取"):
                        self.u.handle(dict(action=action))
                    explore.assert_not_called()
                task=self.u.status()["task"]
                self.assertEqual(task["state"],"failed")
                self.assertNotIn("path",task)
                self.assertEqual(package.read_bytes(),self.content)
                self.assertFalse(Path(str(package)+":Zone.Identifier").exists())
                self.assertEqual(self.calls,network)

    @skipUnless(os.name=="nt","Windows zone identifiers")
    def test_zone_recheck_accepts_extra_fields_but_not_ambiguous_or_changed_zone(self):
        self.u.check()
        for marker,valid in (
                (b"[ZoneTransfer]\r\nReferrerUrl=https://example.invalid/\r\nZoneId=3\r\n",True),
                (b"[ZoneTransfer]\r\nZoneId=3\r\nZoneId=0\r\n",False),
                (b"[ZoneTransfer]\r\nZoneId=1\r\n",False),
                (b"[Other]\r\nZoneId=3\r\n",False),
                (b"[ZoneTransfer]\r\nZoneId=3\r\nHostUrl="+b"x"*65536,False)):
            with self.subTest(marker=marker[:55]):
                self.u.start(self.tag,"setup")
                package=Path(self.wait()["path"])
                copy=package.with_name("fixture.bin")
                copy.write_bytes(self.content)
                Path(str(copy)+":Zone.Identifier").write_bytes(marker)
                copy.replace(package)
                network=list(self.calls)
                with patch.object(up.os,"startfile") as explore:
                    if valid:
                        self.assertEqual(self.u.handle(dict(action="verify"))["task"]["state"],"downloaded")
                        self.u.handle(dict(action="folder"))
                        explore.assert_called_once_with(str(package.parent),"explore")
                    else:
                        with self.assertRaisesRegex(ValueError,"Zone.Identifier.*格式异常"):
                            self.u.handle(dict(action="folder"))
                        explore.assert_not_called()
                self.assertEqual(package.read_bytes(),self.content)
                self.assertEqual(Path(str(package)+":Zone.Identifier").read_bytes(),marker)
                self.assertEqual(self.calls,network)

    def test_staged_file_must_match_before_rename(self):
        self.u.check()
        verify=up.verify_file
        def changed(path,*args):
            self.assertEqual(path.name,"download.part")
            path.write_bytes(b"a"*len(self.content))
            verify(path,*args)
        with patch.object(up,"verify_file",side_effect=changed):
            self.u.start(self.tag,"setup")
            task=self.wait()
        self.assertEqual(task["state"],"failed")
        self.assertIn("SHA-256",task["error"])
        self.assertFalse(list(self.u.folder.iterdir()))
        self.assertEqual(len(self.calls),2)

    def test_cancel_while_rechecking_disk_bytes(self):
        self.u.check()
        started,resume=threading.Event(),threading.Event()
        verify=up.verify_file
        def blocked(path,*args):
            started.set()
            resume.wait(2)
            verify(path,*args)
        with patch.object(up,"verify_file",side_effect=blocked):
            self.u.start(self.tag,"portable")
            self.assertTrue(started.wait(2))
            self.assertTrue(self.u.status()["task"]["verifying"])
            self.u.handle({"action":"cancel"})
            resume.set()
            task=self.wait()
        self.assertEqual(task["state"],"cancelled")
        self.assertNotIn("verifying",task)
        self.assertFalse(list(self.u.folder.iterdir()))

    def test_replacement_does_not_open_folder(self):
        self.u.check()
        self.u.start(self.tag,"portable")
        package=Path(self.wait()["path"])
        altered=b"z"*len(self.content)
        package.write_bytes(altered)
        with patch.object(up.os,"startfile",create=True) as explore:
            with self.assertRaisesRegex(ValueError,"SHA-256"):
                self.u.handle(dict(action="folder"))
            explore.assert_not_called()
        report=self.u.status()["task"]
        self.assertEqual(report["state"],"failed")
        self.assertNotIn("path", report)
        self.assertNotIn("sha256", report)
        self.assertEqual(package.read_bytes(),altered)

    def test_cancel(self):
        self.u.check()
        started=threading.Event()
        resume=threading.Event()
        def slow(url):
            started.set()
            resume.wait(2)
            return BytesIO(self.content)
        self.u.fetch=slow
        self.u.start(self.tag,"setup")
        self.assertTrue(started.wait(2))
        with self.assertRaises(ValueError):
            self.u.start(self.tag,"setup")
        self.u.handle(dict(action="cancel"))
        resume.set()
        self.assertEqual(self.wait()["state"],"cancelled")
        self.assertFalse(list(self.u.folder.iterdir()))
