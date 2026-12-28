"""Reference desk through the desktop route. Temporary stores, mocked providers only."""
from collections import Counter
from contextlib import closing
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from server import routes_desktop as desktop
from server.export_destination import destination
from workbench import reference_desk523 as desk, reference_online523 as online
from workbench.reference_directory523 import official_url
from workbench.store import Projects


GROUPS = {
    "gem": "gia gg gemdat mindat rruff handbook ima gema nimrf cugb_gem jogg",
    "crystal": "cod heas amcsd bilbao iucr icsd ccdc icdd materials_project oqmd nomad aflow optimade",
    "chem": "pubchem nist cas chemspider sdbs usgs refractiveindex scifinder reaxys",
}


def encoded(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False).encode()


def compounds(*ids):
    return encoded({"PropertyTable": {"Properties": [
        {"CID": cid, "MolecularFormula": "SiO2", "MolecularWeight": "60.08",
         "IUPACName": "=Synthetic " + str(cid), "InChIKey": "SYNTHETIC"}
        for cid in ids]}})


class ReferenceDeskRoute(unittest.TestCase):
    def setUp(self):
        build = Path(__file__).resolve().parents[1] / "flutter_ui/build"
        build.mkdir(parents=True, exist_ok=True)
        self.root = Path(self.enterContext(TemporaryDirectory(dir=build, prefix="test-reference-desk-")))
        self.enterContext(patch("socket.socket.connect", side_effect=AssertionError("Network forbidden")))
        self.enterContext(patch("socket.getaddrinfo", side_effect=AssertionError("DNS forbidden")))
        self.enterContext(patch.object(desktop, "project_path", side_effect=AssertionError("Not the personal store")))
        self.projects = Projects(self.root / "工作台" / "projects.sqlite3")
        self.enterContext(patch.object(desktop, "store", side_effect=lambda: self.projects))
        self.enterContext(patch.object(desk, "_CACHE", {}))
        self.fetch = Mock(side_effect=AssertionError("Unexpected request"))
        self.factory = self.enterContext(patch.object(online, "ApprovedFetch", return_value=self.fetch))

    def call(self, action, **values):
        result = desktop.reference_desk(dict(action=action, **values))
        return json.loads(encoded(result))

    def pages(self, scope, limit=17, **values):
        items = []
        while True:
            page = self.call("feed", scope=scope, offset=len(items), limit=limit, **values)
            self.assertLessEqual(len(page["items"]), limit)
            items.extend(page["items"])
            if page["next"] is None:
                break
            self.assertEqual(len(page["items"]), limit)
            self.assertEqual(page["next"], len(items))
            self.assertLess(len(items), 2500)
        self.assertEqual(len(items), len({card["key"] for card in items}))
        return items

    def mark(self, card, save=True):
        expected = dict(key=card["key"], saved=save)
        self.assertEqual(self.call("mark", item=card, **expected), expected)

    def test_catalog_disciplines_lessons_pagination_and_local_search(self):
        info = self.call("catalog")
        self.assertEqual((len(info["sources"]), info["lessonCount"]), (33, 33))
        for name, keys in GROUPS.items():
            wanted = keys.split()
            self.assertEqual([s["id"] for s in info["sources"] if s["group"] == name], wanted)
            for scope, kind in (("sources", "source"), ("learn", "lesson")):
                cards = self.pages(scope, group=name, limit=3)
                self.assertEqual([card["id"] for card in cards], wanted)
                self.assertTrue(all(c["kind"] == kind and c["fields"] and c["summary"] for c in cards))
        self.assertEqual(self.pages("mineral", query="QuArTz SiO₂")[0]["id"], "Quartz")
        by_element = self.pages("mineral", query="元素：Si")
        self.assertTrue(any(c["id"] == "Quartz" for c in by_element))
        self.assertEqual(by_element, self.pages("mineral", query="element:Si", limit=2))
        self.assertEqual([v["kind"] for v in self.pages("discover", limit=30)[:3]],
                         ["mineral", "lesson", "guide"])
        self.assertEqual([c["id"] for c in self.pages("sources", query="PＵＢCHEM")], ["pubchem"])
        self.assertEqual(self.call("feed", scope="sources", offset=33)["items"], [])
        self.assertEqual([c["id"] for c in self.pages("sources", query="国内")],
                         ["nimrf","cugb_gem","jogg","heas"])
        self.assertEqual(self.pages("saved"), [])
        self.assertFalse(self.projects.path.with_suffix(".reading.sqlite3").exists())
        self.factory.assert_not_called()

    def test_every_builtin_card_can_be_saved_reopened_and_removed(self):
        catalog = self.call("catalog")
        cards = self.pages("discover", limit=30) + self.pages("sources")
        self.assertEqual(Counter(c["kind"] for c in cards),
                         dict(source=33, lesson=33, mineral=catalog["mineralCount"], guide=catalog["topics"]))
        self.assertGreaterEqual(len(cards), 368)
        for card in cards:
            self.assertFalse(card["saved"])
            self.mark(card)
        self.projects = Projects(self.projects.path)
        saved = self.pages("saved", limit=30)
        self.assertEqual([c["key"] for c in saved], [c["key"] for c in reversed(cards)])
        self.assertTrue(all(c["saved"] and c["savedAt"] for c in saved))
        self.assertTrue(all(c["saved"] for c in self.pages("sources")))
        self.assertEqual([c["bookmark"] for c in self.call("catalog")["sources"]], self.pages("sources"))
        self.assertIn("Quartz", [c["id"] for c in self.pages("saved", query="Quartz")])
        self.mark(cards[0])
        self.assertEqual(len(self.pages("saved", limit=30)), len(cards))
        for card in saved:
            self.mark(card, False)
        self.projects = Projects(self.projects.path)
        self.assertEqual(self.pages("saved"), [])
        self.assertTrue(all(not c["saved"] for c in self.pages("discover", limit=30)))
        self.assertFalse(any(s["bookmark"]["saved"] for s in self.call("catalog")["sources"]))
        self.factory.assert_not_called()

    def test_filter_boundaries_techniques_and_retirement(self):
        entry = dict(title="合成演练", citation="离线示例", conditions="室温")
        sample = desktop.gem_reference(dict(action="save", entry=dict(entry,
                    ranges=dict(ri=[1.5, 1.6], biref=[0, .01], density=[2.5, 2.9]))))
        for ri, biref, density in ((1.5, 0, 2.5), (1.6, .01, 2.9)):
            card, = self.pages("gem", filters=dict(ri=ri, biref=biref, density=density))
            self.assertEqual(card["fields"]["来源"], entry["citation"])
        self.assertEqual(self.pages("gem", filters={"ri": 1.60001}), [])
        desktop.gem_reference(dict(action="retire", id=sample["id"], version=sample["version"]))
        self.assertEqual(self.pages("gem"), [])
        for kind in ("uvvis", "ir", "raman"):
            desktop.spectral_library(dict(action="save", entry=dict(entry, title=kind, kind=kind,
                                                                    positions=[464, 600])))
        self.assertEqual(len(self.pages("peak")), 3)
        hit, = self.pages("peak", filters=dict(peak=465, tolerance=1))
        self.assertEqual((hit["title"], hit["unit"], hit["bands"]), ("raman", "cm⁻¹", [464, 600]))
        self.assertEqual(self.pages("peak", filters=dict(peak=465, tolerance=.99)), [])
        combined = self.pages("discover", filters=dict(peak=464, tolerance=0))
        self.assertEqual({c["kind"] for c in combined}, {"mineral", "peak"})
        self.assertTrue(all(c["unit"] == "cm⁻¹" and 464 in c["bands"] for c in combined))
        self.mark(hit)
        self.assertEqual(self.pages("saved")[0]["bands"], [464, 600])

    def test_rruff_members_and_replicates_remain_distinct_across_pages(self):
        from server import routes_rruff

        packages = [dict(key="spectra", downloaded=True, indexed=True),
                    dict(key="pending", downloaded=True, indexed=False)]
        members = ["合成/重复01.txt", "合成/重复02.txt", "合成/重复01.txt"]
        rows = [["Quartz", "R10000", "532", "Processed", name] for name in members]
        replies = []
        original = routes_rruff.rruff

        def local_results(params):
            replies.append(original(params))
            return replies[-1]

        # Keep the real RRUFF query and route. Never scan a user's ZIP or index.
        with patch.object(routes_rruff, "_pack_rows", return_value=packages), \
                patch.object(routes_rruff.J, "_read_index", return_value=rows) as index, \
                patch.object(routes_rruff, "rruff", side_effect=local_results):
            with self.assertRaises(ValueError):
                self.call("feed", scope="rruff", query="")
            index.assert_not_called()
            result = self.call("feed", scope="rruff", query="Quartz", limit=3)
            self.assertEqual((result["total"], result["unindexed"], result["next"]), (3, 1, None))
            index.assert_called_once_with("spectra")
            self.assertEqual([v["member_sha256"] for v in replies[0]["rows"]],
                             [sha256(name.encode()).hexdigest() for name in members])
            self.assertNotIn("重复01.txt", str(replies[0]))
            cards = self.pages("rruff", query="R10000", limit=1)
            self.assertEqual(cards, result["items"])
            self.assertEqual(len({c["fields"]["记录标识"] for c in cards}), 3)
            self.assertEqual(cards[2]["fields"]["记录标识"], cards[0]["fields"]["记录标识"] + "-2")
            self.mark(cards[2])
            self.assertEqual([v["saved"] for v in self.pages("rruff", query="Quartz", limit=2)],
                             [False, False, True])
            self.assertEqual(self.pages("saved")[0]["key"], cards[2]["key"])
            self.mark(cards[2], False)
            self.assertEqual(self.pages("saved"), [])
        self.factory.assert_not_called()

    def test_bad_filters_and_paging_are_rejected(self):
        for options in (dict(scope="missing"), dict(offset=True), dict(limit=False), dict(limit=0),
                        dict(limit=31), dict(offset=-1), dict(offset=1000001), dict(scope="gem", group="gem"),
                        dict(scope="saved", filters={"ri": 1.5}), dict(scope="gem", filters={"ri": float("nan")}),
                        dict(scope="gem", filters={"ri": 0}), dict(filters={"peak": 464, "density": 2}),
                        dict(filters={"peak": True}), dict(filters={"tolerance": 1}),
                        dict(filters={"peak": 464, "tolerance": -1}), dict(query="a"*161)):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.call("feed", **options)
        self.factory.assert_not_called()

    def test_export_requires_picker_and_valid_shelf_digests(self):
        card = self.pages("mineral", query="Quartz")[0]
        self.mark(card)
        with self.assertRaises(ValueError):
            self.call("mark", item=dict(card, id="forged"), key=card["key"], saved=True)
        picked = self.root / "收藏资料.json"
        with self.assertRaisesRegex(ValueError, "选择保存位置"):
            self.call("export", path=str(picked))
        self.assertFalse(picked.exists())
        with destination(picked):
            result = self.call("export")
        raw = picked.read_bytes()
        self.assertEqual((result["sha256"], result["size"]), (sha256(raw).hexdigest(), len(raw)))
        saved = json.loads(raw)
        self.assertEqual(saved["schema"], "crystal.reading.v1")
        self.assertEqual(saved["items"][0]["key"], card["key"])
        with closing(sqlite3.connect(self.projects.path.with_suffix(".reading.sqlite3"))) as db, db:
            db.execute("UPDATE saved SET digest=?", ("0"*64,))
        with self.assertRaisesRegex(ValueError, "校验失败"):
            self.call("feed", scope="saved")
        other = self.root / "损坏.json"
        with destination(other), self.assertRaisesRegex(ValueError, "校验失败"):
            self.call("export")
        self.assertFalse(other.exists())
        self.assertEqual(picked.read_bytes(), raw)

    def test_exact_official_hosts_only_and_reader_routes_do_not_fetch(self):
        for source in self.call("catalog")["sources"]:
            key = source["id"]
            link = self.call("reader", source=key, query="石英", url="file:///never")["url"]
            self.assertTrue(official_url(key, link))
            self.assertIn(urlsplit(link).hostname, source["hosts"])
            for host in source["hosts"]:
                self.assertTrue(official_url(key, "https://" + host + ":443/"))
                for bogus in (f"http://{host}/", f"https://{host}.invalid/", f"https://@{host}/",
                              f"https://{host}@evil.invalid", f"https://{host}:444/", f"https://{host}\\evil/",
                              f"https://{host}:/", f"https://{host}:00443/", f"https://node.{host}/",
                              "file:///never", "data:text/plain,none"):
                    self.assertFalse(official_url(key, bogus))
        self.assertEqual(self.call("reader", source="cod", query="1234567")["url"],
                         "https://www.crystallography.net/cod/1234567.html")
        self.assertEqual(self.call("reader", source="pubchem", query="123")["url"],
                         "https://pubchem.ncbi.nlm.nih.gov/compound/123")
        nist = self.call("reader", source="nist", query="7732-18-5")["url"]
        self.assertEqual(parse_qs(urlsplit(nist).query), dict(ID=["C7732185"], Units=["SI"]))
        self.factory.assert_not_called()

    def test_no_request_before_explicit_consent_or_for_private_query(self):
        for confirm in (False, None, 1, "yes"):
            for action in ("online", "preview"):
                with self.subTest(action=action, confirm=confirm), self.assertRaisesRegex(ValueError, "确认联网"):
                    self.call(action, source="pubchem", confirm=confirm, query="123", id="123")
        with self.assertRaises(ValueError):
            self.call("online", source="pubchem", confirm=True, query="")
        for value in ("https://example.org", r"F:\example.csv", "/example.csv", "demo@example.com",
                      "C:/synthetic/file.csv", "../demo.csv", "./demo/foo", "词中 D:/演练/测试",
                      "source=/private/data", "record (../demo.csv)"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.call("online", source="pubchem", confirm=True, query=value)
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.call("reader", source="nist", query=value)
        for term in ("10.0000/test.523", "SiO2/TiO2"):
            link = self.call("reader", source="nist", query=term)["url"]
            self.assertEqual(parse_qs(urlsplit(link).query)["Name"], [term])
        self.factory.assert_not_called()

    def test_pubchem_formula_and_identifier_consistency(self):
        self.fetch.side_effect = [encoded({"IdentifierList": {"CID": [123, 124, 125]}}),
                                  compounds(123, 124), compounds(124), compounds(124)]
        result = self.call("online", source="pubchem", confirm=True, query="分子式:SiO2", limit=2)
        self.assertEqual([card["id"] for card in result["items"]], ["123", "124"])
        self.assertIsNone(result["next"])
        self.factory.assert_called_once_with(("pubchem.ncbi.nlm.nih.gov",))
        first, second = [args.args[0] for args in self.fetch.call_args_list]
        self.assertIn("/fastformula/SiO2/cids/JSON?MaxRecords=2", first)
        self.assertIn("/cid/123,124/property/", second)
        sample = result["items"][0]
        self.assertEqual((sample["kind"], sample["format"], sample["fields"]["分子式"]),
                         ("online", "json", "SiO2"))
        with self.assertRaisesRegex(ValueError, "官方来源"):
            self.mark(dict(sample, url="https://pubchem.ncbi.nlm.nih.gov.invalid/compound/123"))
        self.mark(sample)
        self.assertEqual(self.pages("saved")[0]["url"], sample["url"])
        with self.assertRaisesRegex(ValueError, "CID"):
            self.call("online", source="pubchem", confirm=True, query="CID:123")
        with self.assertRaisesRegex(ValueError, "CID"):
            self.call("preview", source="pubchem", confirm=True, id="123")

    def test_pubchem_preview_save_does_not_refetch_or_accept_substitution(self):
        raw = compounds(123)
        self.fetch.side_effect = [raw]
        page = self.call("preview", source="pubchem", id="123", confirm=True)
        self.assertEqual(len(page["handle"]), 32)
        self.assertEqual(page["details"]["fields"]["分子式"], "SiO2")
        choices = {v["format"]: v for v in page["choices"]}
        self.assertEqual(set(choices), {"json", "csv"})
        self.assertFalse(choices["json"]["derived"])
        self.assertTrue(choices["csv"]["derived"])
        self.assertEqual(choices["json"]["sha256"], sha256(raw).hexdigest())
        params = dict(handle=page["handle"], source="pubchem", id="123",
                      format="json", sha256=choices["json"]["sha256"])
        file = self.root / "记录.json"
        with self.assertRaisesRegex(ValueError, "保存位置"):
            self.call("save", **params, path=str(file))
        wrong = self.root / "错误类型.csv"
        with destination(wrong), self.assertRaisesRegex(ValueError, "json"):
            self.call("save", **params)
        self.assertFalse(wrong.exists())
        with destination(file):
            for changes in [dict(handle="0"*32), dict(id="124"), dict(source="cod"),
                            dict(sha256="0"*64), dict(format="csv"), dict(format="cif")]:
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    self.call("save", **{**params, **changes})
            original = self.projects
            self.projects = Projects(self.root / "另一台" / "projects.sqlite3")
            with self.assertRaisesRegex(ValueError, "预览已过期"):
                self.call("save", **params)
            self.projects = original
            self.assertFalse(file.exists())
            result = self.call("save", **params)
        self.assertEqual(Path(result["path"]), file)
        self.assertEqual(file.read_bytes(), raw)
        self.assertEqual(result["sha256"], params["sha256"])
        self.assertEqual(result["size"], len(raw))
        derivative = self.root / "物性.csv"
        with destination(derivative):
            result = self.call("save", **dict(params, format="csv", sha256=choices["csv"]["sha256"]))
        self.assertEqual(result["sha256"], sha256(derivative.read_bytes()).hexdigest())
        self.assertEqual(result["size"], choices["csv"]["size"])
        header, values = list(csv.reader(StringIO(derivative.read_text("utf-8-sig"))))
        row = dict(zip(header, values, strict=True))
        self.assertEqual(row["CID"], "123")
        self.assertEqual(row["原始记录 SHA-256"], sha256(raw).hexdigest())
        self.assertEqual(row["IUPAC 名称"], "'=Synthetic 123")
        self.assertEqual(row["来源"], "https://pubchem.ncbi.nlm.nih.gov/compound/123")
        expired = self.root / "过期.json"
        with patch.object(desk, "time", SimpleNamespace(monotonic=lambda: float("inf"))), \
                destination(expired), self.assertRaisesRegex(ValueError, "预览已过期"):
            self.call("save", **params)
        self.assertFalse(expired.exists())
        self.fetch.assert_called_once()

    def test_crossref_filters_other_journals_and_keeps_only_citation(self):
        for source, issn in (("gg", "0016-626X"), ("gema", "1355-4565")):
            article = {"DOI": "10.0000/TEST.523", "ISSN": [issn], "title": ["<b>晶体</b> &amp; 石英"],
                       "published": {"date-parts": [[2024, 4]]}, "page": "12-23", "volume": 6,
                       "author": [{"family": "Author", "given": "Example"}],
                       "URL": "https://other.example.org/test", "abstract": "不得导入",
                       "link": [{"URL": "https://other.example.org/file"}]}
            self.fetch.side_effect = [encoded({"message": {"items": [
                article, article, dict(article, ISSN=["0000-0000"], DOI="10.0000/WRONG"),
                dict(article, DOI="invalid"),
            ]}})]
            result = self.call("online", source=source, query="晶体", confirm=True, limit=4)
            card, = result["items"]
            self.factory.assert_called_with(("api.crossref.org",))
            endpoint = urlsplit(self.fetch.call_args.args[0])
            self.assertEqual((endpoint.scheme, endpoint.netloc, endpoint.path),
                             ("https", "api.crossref.org", f"/journals/{issn}/works"))
            self.assertEqual(parse_qs(endpoint.query)["query.bibliographic"], ["晶体"])
            self.assertEqual(card["title"], "晶体 & 石英")
            self.assertEqual(card["fields"]["ISSN"], issn)
            self.assertEqual(card["fields"]["作者"], "Example Author")
            self.assertEqual(card["fields"]["出版年"], "2024")
            self.assertEqual(card["format"], "")
            self.assertTrue(official_url(source, card["url"]))
            self.assertNotIn("other.example", str(card))
            self.assertNotIn("不得导入", str(card))
            self.mark(card)
            with self.assertRaisesRegex(ValueError, "书目信息"):
                self.call("preview", source=source, id=card["id"], confirm=True)
        self.assertEqual(self.fetch.call_count, 2)
        self.assertEqual({c["source"] for c in self.pages("saved")}, {"gg", "gema"})

    def test_no_hit_and_malformed_records_do_not_become_downloads(self):
        self.fetch.side_effect = [online.NoHit("合成空结果"), b"<!doctype html>", compounds(),
                                  encoded({"PropertyTable": {"Properties": [{"CID": 123}]}})]
        data = dict(source="pubchem", confirm=True)
        self.assertEqual(self.call("online", query="synthetic", **data)["items"], [])
        for i in range(3):
            with self.subTest(i=i), self.assertRaises(ValueError):
                self.call("preview", id="123", **data)
        self.assertEqual(desk._CACHE, {})
        self.assertEqual(self.pages("saved"), [])
        self.assertEqual([path for path in self.root.rglob("*") if path.suffix in {".csv", ".json"}], [])


if __name__ == "__main__":
    unittest.main()
