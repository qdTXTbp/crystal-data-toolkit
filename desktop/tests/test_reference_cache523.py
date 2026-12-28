"""Deterministic network availability and isolation tests. No network or user store."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Barrier
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
import json

from workbench import reference_cache523 as cache, reference_desk523 as desk, reference_online523 as online


def hits(ident="mp-888", formula="SiO2"):
    return json.dumps(dict(success=True, data=[dict(mp_id=ident,formula=formula)])).encode()


def compound(ident):
    return json.dumps({"PropertyTable":{"Properties":[{"CID":ident,"MolecularFormula":"SiO2"}]}}).encode()


class QueryCache(TestCase):
    def setUp(self):
        self.enterContext(patch("socket.create_connection",side_effect=AssertionError("real network")))
        self.enterContext(patch("socket.getaddrinfo",side_effect=AssertionError("real DNS")))
        build = Path(__file__).resolve().parents[1]/"flutter_ui/build"
        build.mkdir(exist_ok=True, parents=True)
        self.root = Path(self.enterContext(TemporaryDirectory(dir=build, prefix="offline-cache-")))
        self.store = SimpleNamespace(path=self.root/"local.db")
        self.enterContext(patch.object(desk,"_SEARCH",cache.MemoryReads()))
        self.enterContext(patch.object(desk,"_CACHE",{}))
        self.clock = self.enterContext(patch.object(cache,"time"))
        self.clock.monotonic.return_value = 200
        self.fetch = Mock(transport="heas.labs.gt.ac.cn", return_value=hits())
        self.enterContext(patch.object(online, "ApprovedFetch", return_value=self.fetch))
        self.data=dict(action="online", source="heas", query="SiO2", limit=10, confirm=True)

    def search(self, store=None, **args):
        return desk.handle(store or self.store, {**self.data,**args})

    def test_confirm_every_time_pin_is_fresh_and_no_history_written(self):
        one = self.search()
        self.assertFalse(one["cached"])
        one["items"][0]["fields"]["化学式"] = "changed"
        two = self.search()
        self.assertTrue(two["cached"])
        self.assertEqual(two["transport"],"heas.labs.gt.ac.cn")
        self.assertEqual(two["items"][0]["fields"]["化学式"],"SiO2")
        self.assertEqual(list(self.root.iterdir()),[])
        self.assertTrue(all(isinstance(k,bytes) and len(k)==32 for k in desk._SEARCH.cache))
        item = two["items"][0]
        desk.handle(self.store, dict(action="mark",item=item,key=item["key"],saved=True))
        self.assertTrue(self.search()["items"][0]["saved"])
        for bad in ({"refresh":"yes"},{"confirm":False},{"confirm":1},{"query":"path\\file"}):
            with self.assertRaises(ValueError):
                self.search(**bad)
        self.fetch.assert_called_once()

    def test_directory_case_and_page_size_are_not_interchangeable(self):
        self.search()
        self.search(SimpleNamespace(path=self.root/"b.db"))
        self.search(query="sio2")
        self.search(limit=9)
        self.search()
        self.assertEqual(self.fetch.call_count,4)

    def test_expiration_retry_and_stale_only_on_transient_failure(self):
        self.search()
        self.fetch.side_effect=online.NetworkUnavailable("timeout")
        self.assertTrue(self.search(refresh=True)["stale"])
        self.clock.monotonic.return_value=380
        record=self.search()
        self.assertEqual((record["cached"],record["stale"]),(True,True))
        self.fetch.side_effect=ValueError("wrong record")
        with self.assertRaisesRegex(ValueError,"wrong record"):
            self.search(refresh=True)
        self.clock.monotonic.return_value=1100
        self.fetch.side_effect=online.NetworkUnavailable("timeout")
        with self.assertRaisesRegex(ValueError,"timeout"):
            self.search()
        self.assertFalse(desk._SEARCH.cache)
        self.fetch.side_effect=None
        self.fetch.return_value=hits("mp-999")
        self.assertEqual(self.search()["items"][0]["id"],"mp-999")

    def test_empty_result_clears_old_rows_and_is_not_cached(self):
        self.search()
        self.fetch.return_value=b'{"success":true,"data":[]}'
        self.assertEqual(self.search(refresh=True)["items"],[])
        self.assertFalse(self.search()["cached"])
        self.assertFalse(desk._SEARCH.cache)
        self.fetch.return_value=hits("mp-999")
        self.assertEqual(self.search()["items"][0]["id"],"mp-999")
        self.assertEqual(self.fetch.call_count,4)

    def test_identical_queries_share_one_call_while_unrelated_work_runs(self):
        barrier = Barrier(5)
        release = Event()
        started = Event()
        def lookup(url):
            if "q=SiO2" in url:
                started.set()
                if not release.wait(8):
                    raise AssertionError("did not release")
            return hits()
        self.fetch.side_effect = lookup
        def search():
            barrier.wait(timeout=8)
            return self.search()
        with ThreadPoolExecutor(6) as pool:
            workers = [pool.submit(search) for _ in range(5)]
            try:
                self.assertTrue(started.wait(6))
                other=pool.submit(self.search,query="Al2O3")
                self.assertTrue(other.result(timeout=5)["items"])
            finally:
                release.set()
            data = [f.result(timeout=6) for f in workers]
        self.assertEqual(self.fetch.call_count,2)
        self.assertEqual(sum(row["cached"] for row in data),4)
        self.assertFalse(desk._SEARCH.pending)

    def test_memory_limits_and_lru(self):
        local = cache.MemoryReads(entries=2,size=5)
        for k in ("a","b","a","c"):
            local.read(k,lambda:b"12")
        self.assertEqual(list(local.cache),["a","c"])
        local.read("d",lambda:b"1234")
        self.assertEqual(local.used,4)
        self.assertEqual(list(local.cache),["d"])
        local.read("d",lambda:b"123456",refresh=True)
        self.assertEqual(local.used,0)

    def test_reopen_preview_does_not_refetch_and_cannot_skip_consent(self):
        self.fetch.side_effect = lambda url: compound(int(url.split("/cid/")[1].split("/")[0]))
        data = dict(action="preview",source="pubchem",id="101",confirm=True)
        first = desk.handle(self.store,data)
        retry = desk.handle(self.store,data)
        self.assertEqual(first["handle"],retry["handle"])
        self.assertTrue(retry["cached"])
        with self.assertRaises(ValueError):
            desk.handle(self.store,dict(data,confirm=False))
        self.fetch.assert_called_once()
        new = desk.handle(self.store,dict(data,refresh=True))
        self.assertNotEqual(first["handle"],new["handle"])
        self.assertEqual(self.fetch.call_count,2)
        self.assertEqual(desk.handle(self.store,data)["handle"],new["handle"])
        self.fetch.side_effect=online.NetworkUnavailable("offline")
        with self.assertRaisesRegex(ValueError,"offline"):
            desk.handle(self.store,dict(data,refresh=True))
        self.assertEqual(desk.handle(self.store,data)["handle"],new["handle"])
        self.fetch.side_effect=None
        with patch.object(desk,"time",SimpleNamespace(monotonic=lambda:float("inf"))):
            desk._prune()
            self.assertFalse(desk._CACHE)
