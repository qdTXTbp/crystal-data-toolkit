"""Synthetic catalog and YMLs only. No live requests or database snapshots."""
import csv
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from core.io import load_csv_series
from workbench import reference_online523 as online
from workbench import reference_optics523 as optics


SOURCE = "refractiveindex"
BASE = "https://refractiveindex.info/database/"
CATALOG = BASE + "catalog-nk.yml"
IDENT = "main/SiO2/Example"
RECORD = BASE + "data/main/SiO2/nk/Example.yml"
INDEX = """# Synthetic catalog. Names and numbers are for software tests.
- DIVIDER: "Research data"
- SHELF: main
  name: "Simple materials"
  content:
    - DIVIDER: "Si - Silicon"
    - BOOK: SiO2
      name: "SiO<sub>2</sub> (Silicon dioxide, Silica, Quartz)"
      content:
        - DIVIDER: "Fused silica"
        - PAGE: Example
          name: "Example 2025: n,k 0.4–0.6 µm; 298 K"
          data: main/SiO2/nk/Example.yml
        - PAGE: Test
          name: "Müller 2026: n 0.5–2 µm; 77 K"
          data: main/SiO2/nk/Test.yml
    - BOOK: CaCO3
      name: "CaCO<sub>3</sub> (Ca carbonate, Calcite)"
      content:
        - PAGE: Example-e
          name: "Example 2025: n(e) 0.2–2 µm"
          data: main/CaCO3/nk/Example-e.yml
    - BOOK: Ag
      name: "Ag (Silver)"
      content:
        - DIVIDER: "Experimental: thick film"
        - PAGE: Tester-298K
          name: "Tester 2026: n,k 200–600 nm; 298 K"
          data: main/Ag/nk/Tester-298K.yml
- SHELF: organic
  name: "Organic"
  content:
    - BOOK: CH4
      name: "Methane"
      content:
        - PAGE: Demo
          name: "Demo 2025: n 0.4–0.6 µm"
          data: organic/CH4 - methane/nk/Demo (liquid).yml
""".encode()
META = """# Demo only
REFERENCES: |
    A. Example, B. Author.
    <a href="https://doi.org/10.0000/synthetic"><i>Journal</i> 1, 2025, 44</a>
COMMENTS: |
    Synthetic, orientation <100>; not an observation.
CONDITIONS:
    temperature: 298
    direction: o
DATA:
"""
NK = """  - type: tabulated nk
    data: |
        0.4000 1.6000 1.2e-7
        0.5000 1.55 0
        0.6000 1.510 0.01
"""
N = """  - type: tabulated n
    data: |
        0.4000 1.6000
        0.5000 1.55
"""
K = """  - type: tabulated k
    data: |
        .4 1.2e-7
        .5 0
"""
FORMULA = """  - type: formula 1
    wavelength_range: 0.40 0.60
    coefficients: 0 0.99 0.11
"""


class Optics(TestCase):
    def setUp(self):
        guard = patch("socket.create_connection", side_effect=AssertionError("Unexpected network"))
        self.addCleanup(guard.stop)
        self.addCleanup(guard.start().assert_not_called)

    def fetch(self, record=b"", catalog=INDEX, url=RECORD):
        calls = {CATALOG: catalog, url: record}
        return Mock(side_effect=calls.__getitem__)

    def get(self, block, meta=META):
        return optics.acquire(SOURCE, IDENT, self.fetch((meta+block).encode()))

    def test_official_catalog_cached_per_origin_and_store_not_sensitive_queries(self):
        from workbench.reference_cache523 import MemoryReads
        fetch = self.fetch((META+N).encode())
        fetch.scope = b"workspace1"
        fetch.refresh = False
        with patch.object(optics, "_INDEX", MemoryReads()):
            for query in ("SiO2", "Ag", "石英"):
                self.assertTrue(optics.search(SOURCE,query,5,fetch))
            fetch.assert_called_once_with(CATALOG)
            self.assertEqual(optics.acquire(SOURCE,IDENT,fetch)[1],"csv")
            self.assertEqual(fetch.call_count,2)
            self.assertEqual(fetch.call_args.args, (RECORD,))
            fetch.scope=b"workspace2"
            optics.search(SOURCE,"Ag",2,fetch)
            self.assertEqual(fetch.call_count,3)
            fetch.refresh=True
            optics.search(SOURCE,"Ag",2,fetch)
            self.assertEqual(fetch.call_count,4)

    def test_different_conditions_or_path_after_search_cannot_reuse_optical_id(self):
        first = self.fetch()
        row = online.search(SOURCE,IDENT,1,first)[0]
        digest = row["catalogDigest"]
        self.assertRegex(digest, r"^[a-f0-9]{64}$")
        for change in (INDEX.replace(b"Example.yml",b"Other.yml"),
                       INDEX.replace(b"298 K", b"77 K")):
            fetch=self.fetch(catalog=change)
            with self.assertRaisesRegex(ValueError, "目录不一致"):
                online.acquire(SOURCE,IDENT,fetch,expected=digest)
            fetch.assert_called_once_with(CATALOG)
        valid = self.fetch((META+N).encode())
        self.assertEqual(online.acquire(SOURCE,IDENT,valid,expected=digest)[1],"csv")

    def test_transient_fallback_rechecks_the_entire_catalog_and_record_path(self):
        offline = optics.NetworkUnavailable("unreachable")
        fetch = Mock(side_effect=[INDEX, offline, INDEX, (META+N).encode()])
        self.assertEqual(optics.acquire(SOURCE, IDENT, fetch)[1],"csv")
        self.assertEqual([c.args[0] for c in fetch.call_args_list],
                         [CATALOG,RECORD,optics._REPO+"catalog-nk.yml",RECORD.replace(BASE,optics._REPO)])
        fetch = Mock(side_effect=[INDEX, offline, INDEX.replace(b"Example.yml",b"Another.yml")])
        with self.assertRaisesRegex(ValueError,"不一致"):
            optics.acquire(SOURCE,IDENT,fetch)
        self.assertEqual(fetch.call_count,3)
        fetch = Mock(side_effect=[offline, INDEX])
        self.assertTrue(optics.search(SOURCE, "SiO2", 3, fetch))
        self.assertEqual(fetch.call_count,2)
        for error in (online.NoHit("404"), ValueError("403"), ValueError("certificate")):
            fetch = Mock(side_effect=error)
            with self.assertRaises(ValueError):
                optics.search(SOURCE,"SiO2",3,fetch)
            fetch.assert_called_once_with(CATALOG)

    def test_catalog_formula_name_conditions_author_and_chinese_terms(self):
        fetch = self.fetch()
        for query, expected in (
            ("SiO₂ Example 298 K", IDENT), ("SiO2 0.6 μm", IDENT),
            ("石英 298", IDENT), ("熔融石英 2025", IDENT),
            ("Muller 77", "main/SiO2/Test"), ("方解石 非寻常光", "main/CaCO3/Example-e"),
            ("Ag film", "main/Ag/Tester-298K"), ("银 298", "main/Ag/Tester-298K"),
            ("methane", "organic/CH4/Demo"),
        ):
            with self.subTest(query=query):
                row, = optics.search(SOURCE, query, 2, fetch)
                self.assertEqual(row["id"], expected)
                self.assertEqual(set(row), {"id","title","summary","fields","url","format","catalogDigest"})
                self.assertEqual(row["format"], "yml")
                self.assertTrue(all(type(v) is str for v in row["fields"].values()))
                self.assertNotIn("<sub>", row["title"])
                u = urlsplit(row["url"])
                self.assertEqual((u.scheme, u.hostname), ("https", "refractiveindex.info"))
                query_fields = parse_qs(u.query)
                self.assertEqual("/".join(query_fields[k][0] for k in ("shelf", "book", "page")), expected)
        self.assertEqual(len(optics.search(SOURCE, "SiO2", 1, fetch)), 1)
        self.assertEqual(optics.search(SOURCE, "not-a-real-material", 10, fetch), [])
        self.assertTrue(all(c.args == (CATALOG,) for c in fetch.call_args_list))

    def test_online_adapter_returns_record_url_and_preserves_numerical_text(self):
        fetch = self.fetch((META+NK).encode())
        row, = online.search(SOURCE, IDENT, limit=1, fetch=fetch)
        self.assertEqual(row["source"], SOURCE)
        self.assertIn("page=Example", row["url"])
        data, suffix = online.acquire(SOURCE, row["id"], fetch=fetch)
        self.assertEqual(suffix, "csv")
        self.assertEqual([c.args[0] for c in fetch.call_args_list], [CATALOG, CATALOG, RECORD])
        rows = list(csv.reader(StringIO(data.decode("utf-8"))))
        self.assertEqual(rows[0][:3], ["Wavelength (μm)", "n", "k"])
        self.assertEqual(rows[1][:3], ["0.4000", "1.6000", "1.2e-7"])
        self.assertEqual(rows[-1][:3], ["0.6000", "1.510", "0.01"])
        self.assertEqual(rows[1][3], row["url"])
        self.assertIn("https://doi.org/10.0000/synthetic", rows[1][4])
        self.assertIn("temperature: 298", rows[1][5])
        self.assertIn("<100>", rows[1][5])
        # The desktop's simple numeric CSV reader must not invent extra series
        # from commas, publication years, temperature or page numbers.
        with TemporaryDirectory(dir=Path(__file__).parent) as folder:
            path = Path(folder) / "optics.csv"
            path.write_bytes(data)
            label, series = load_csv_series(path)
        self.assertEqual(label, "Wavelength (μm)")
        self.assertEqual([s[0] for s in series], ["n", "k"])
        self.assertEqual(series[0][1], [.4, .5, .6])
        self.assertEqual(series[1][2], [1.2e-7, 0., .01])

    def test_n_k_and_only_exactly_aligned_n_and_k_grids_convert(self):
        for data, expected in ((N, ["n"]), (K, ["k"]), (N+K, ["n","k"]), (K+N, ["n","k"])):
            raw, suffix = self.get(data)
            self.assertEqual(suffix, "csv")
            rows = list(csv.reader(StringIO(raw.decode())))
            self.assertEqual(rows[0][1:1+len(expected)], expected)
            self.assertEqual(len(rows), 3)
            if len(expected) == 2:
                self.assertEqual(rows[1][:3], ["0.4000", "1.6000", "1.2e-7"])

    def test_formula_mixed_or_distinct_grids_remain_byte_exact(self):
        for block in (FORMULA, FORMULA+K, N+K.replace(".5 0", ".50000000000000000001 0")):
            raw = ("\ufeff"+META+block).replace("\n","\r\n").encode()
            self.assertEqual(optics.acquire(SOURCE, IDENT, self.fetch(raw)), (raw, "yml"))

    def test_manufacturer_glass_path_and_secondary_thermal_formula_are_preserved(self):
        index = b"""- SHELF: specs
  name: "Optical products"
  content:
    - BOOK: Demo-optical
      name: "Demo glass"
      content:
        - PAGE: Test-E
          name: "Demo Test-E: n, k; 293 K"
          data: specs/demo/optical/Test-E.yml
"""
        raw = (META + FORMULA + K + "PROPERTIES:\n    thermal_dispersion:\n"
               "      - type: formula A\n        coefficients: 1.0 2.0\n").encode()
        fetch = self.fetch(raw, index, BASE+"data/specs/demo/optical/Test-E.yml")
        row, = optics.search(SOURCE, "玻璃 293", 1, fetch)
        self.assertEqual(row["id"], "specs/Demo-optical/Test-E")
        self.assertEqual(optics.acquire(SOURCE, row["id"], fetch), (raw, "yml"))

    def test_data_path_uses_catalog_not_guessed_filename_and_is_percent_encoded(self):
        url = BASE+"data/organic/CH4%20-%20methane/nk/Demo%20%28liquid%29.yml"
        fetch = self.fetch((META+N).encode(), url=url)
        self.assertEqual(optics.acquire(SOURCE, "organic/CH4/Demo", fetch)[1], "csv")
        self.assertEqual(fetch.call_args.args, (url,))

    def test_rejects_forged_identifiers_before_any_request(self):
        fetch = self.fetch()
        for ident in ("../SiO2/Test", "main/%2e%2e/Test", "https://other/SiO2/Test",
                      "main/x/y?query", "main/x/y#fragment", "main/x\\y/z", "a/b/x\n", "a/b/"+"a"*121):
            with self.assertRaises(ValueError):
                optics.acquire(SOURCE, ident, fetch)
        with self.assertRaises(ValueError):
            optics.search("unknown", "Si", 1, fetch)
        with self.assertRaises(ValueError):
            optics.search(SOURCE, " ", 1, fetch)
        fetch.assert_not_called()

    def test_untrusted_catalog_never_picks_a_host_or_ambiguous_file(self):
        for path in ("https://evil.test/nk/a.yml", "main/../nk/a.yml", "/main/x/nk/a.yml",
                     "main/SiO2/nk/../a.yml", "main/SiO2/nk/%2e%2e.yml", "main/x/nk/a.yml?x=1",
                     "main/SiO2/nk/x.csv", "main/SiO2/n2/y.yml", r"main/SiO2/nk/b\c.yml"):
            fetch = self.fetch(catalog=INDEX.replace(b"main/SiO2/nk/Example.yml", path.encode()))
            with self.assertRaises(ValueError):
                optics.acquire(SOURCE, IDENT, fetch)
            fetch.assert_called_once_with(CATALOG)
        fetch = self.fetch(catalog=INDEX+INDEX)
        with self.assertRaises(ValueError):
            optics.acquire(SOURCE, IDENT, fetch)
        fetch.assert_called_once_with(CATALOG)

    def test_rejects_empty_non_utf8_oversize_or_unrelated_records(self):
        for raw in (b"", b"\x80", b"0"*(8*1024**2+1), b"<html>error</html>", b"x\x00"):
            with self.assertRaises(ValueError):
                optics.acquire(SOURCE, IDENT, self.fetch(raw))
            with self.assertRaises(ValueError):
                optics.search(SOURCE, "Quartz", 1, self.fetch(catalog=raw))

    def test_invalid_or_incomplete_data_cannot_turn_into_quantitative_csv(self):
        for block in (NK.replace("1.6000", "NaN"), NK.replace("1.6000", "-1e999"),
                      NK.replace("0.01", "1e-999"), NK.replace("0.01", "1.#INVALID"),
                      NK.replace("1.6000", "=2+2"), NK.replace("0.4000", "-1"),
                      NK.replace("0.5000","0.4000"), NK.replace("1.510 0.01", "1.510"),
                      N+N, NK+"DATA:\n"+NK, NK.replace("data: |","data: !tag"),
                      FORMULA.replace("0.40 0.60", "0.60 0.40"), FORMULA.replace("coefficients","other"),
                      FORMULA+K.replace("1.2e-7", "INF"), "  - type: tabulated nk\n"):
            with self.assertRaises(ValueError):
                self.get(block)

    def test_notes_and_untrusted_reference_text_are_inert_in_spreadsheets(self):
        raw, _ = self.get(N, META.replace("COMMENTS:", "NOTES:").replace("A. Example", "=Example"))
        row = list(csv.reader(StringIO(raw.decode())))[1]
        self.assertTrue(row[3].startswith("'=Example"))
        self.assertIn("NOTES: Synthetic", row[4])
