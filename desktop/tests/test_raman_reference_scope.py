"""Strict synthetic reference checks on the current native grid. Never use a user library."""
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from test_spectrum_workspace import WorkspaceCase, five
from workbench.raman_references import _decode, _phase
from workbench.reference import legacy


def sample(code="SYN", unit="cm-1", label="Raw Raman", start=300, end=800, shift=0):
    text = (f"##NAMES=Test\n##RRUFFID={code}\n##FILETYPE={label}\n##XUNITS={unit}\n"
            "##YUNITS=counts\n##ORIENTATION=V/H\n##RAMAN WAVELENGTH=532 nm\n"
            "##CITATION=Synthesised reference for testing only\n")
    body = "\n".join(f"{i},{five(i, shift)}" for i in range(end, start - 1, -1))
    return (text + body).encode()


class Scope(WorkspaceCase):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(legacy, "rruff_dir", return_value=str(self.root)))
        self.key = legacy.RRUFF_PACKAGES[0]["key"]
        self.bundle = Path(legacy.rruff_zip_path(self.key))
        self.input = ("Raman shift (cm-1),X (counts),Y (counts)\n" +
                      "".join(f"{i},{five(i, 8)},{five(i)}\n" for i in range(300, 801))).encode()
        self.asset = self.db.import_file(self.project, "shared.csv", "raman", self.input,
                                         conditions={"laser_nm": 532, "direction": "c"})["id"]
        self.source = self.call("read", channel=1)["source"]

    def load(self, files):
        with ZipFile(self.bundle, "w") as z:
            for i, raw in enumerate(files):
                z.writestr(f"entry-{i}.txt", raw)

    def search(self, **kwargs):
        body = dict(project=self.project, query="SYN", **kwargs)
        return self.routes.ROUTES["POST", "/api/desktop/project/reference"](body)

    def test_uses_frozen_channel_and_exact_intersection_for_peak_evidence(self):
        example = sample(start=430, end=493)
        self.load([example, sample("SYN2", shift=1), sample("SYN3", start=630)])
        frozen = self.archive(self.preview("peaks", [400, 600]))
        result = self.search(result=frozen["result"])
        self.assertEqual(result["window"], [400, 600])
        self.assertEqual(result["observed"], [450, 550])
        self.assertEqual(result["channel"], 1)
        self.assertEqual(result["trace"]["source"]["sha256"], sha256(self.input).hexdigest())
        self.assertEqual(result["trace"]["output_sha256"], frozen["output_sha256"])
        self.assertEqual(result["excluded"]["no_overlap"], 1)
        self.assertEqual(result["total"], 2)
        both, one = result["candidates"]
        self.assertEqual(both["pairs"], [[450, 451], [550, 551]])
        self.assertEqual(both["reference"], [451, 551])
        self.assertEqual(one["outside"], [550])
        self.assertEqual(one["unmatched"], [])
        self.assertEqual(one["pairs"], [[450, 450]])
        self.assertEqual(one["overlap"], [430, 493])
        self.assertEqual(one["sha256"], sha256(example).hexdigest())
        self.assertEqual(one["orientation"], "V/H")
        self.assertEqual(one["condition"], "一致")
        self.assertEqual(one["phase"], "raw")
        self.assertEqual(one["grid"], "descending")
        self.assertEqual(one["citation"], "Synthesised reference for testing only")

    def test_browse_never_assigns_peaks_and_detects_changed_source_or_archive(self):
        self.load([sample()])
        request = dict(source=self.source, action="browse", range=[420, 490])
        result = self.search(**request)
        self.assertEqual(result["candidates"][0]["reference"], [450])
        self.assertIsNone(result["tolerance"])
        self.assertEqual(result["observed"], [])
        self.assertEqual(result["candidates"][0]["pairs"], [])
        self.load([sample(shift=1)])
        self.assertEqual(self.search(**request)["candidates"][0]["reference"], [451])
        for field, value in (("sha256", "a" * 64), ("channel", 0), ("x_unit", "nm")):
            with self.assertRaises(ValueError):
                self.search(**dict(request, source=dict(self.source, **{field: value})))
        with self.assertRaises(ValueError):
            self.search(**dict(request, range=[700, 910]))
        self.assertEqual(self.db.overview(self.project)["results"], [])

    def test_processed_scope_and_invalid_records_are_not_silently_mixed(self):
        self.load([sample(label="Processed Raman"), sample(unit="nm"),
                   sample().replace(b"410,", b"411,"), sample().replace(b"455,", b"455,,")])
        prep = self.archive(self.preview("preprocess", [421, 488], {"normalize": "max"}))
        reviewed = self.search(action="browse", result=prep["result"])
        self.assertEqual(reviewed["window"], [421, 488])
        self.assertEqual(reviewed["total"], 1)
        self.assertEqual(reviewed["candidates"][0]["phase"], "processed")
        self.assertEqual(len([s for s in reviewed["warnings"] if "跳过" in s]), 3)
        with self.assertRaisesRegex(ValueError, "拉曼"):
            self.search(result=prep["result"])

    def test_twelve_technique_header_combinations(self):
        rows = json.loads(Path(__file__).with_name("raman_header_cases.json").read_text(encoding="utf-8"))
        self.assertEqual([case["id"] for case in rows], [f"H{i:02}" for i in range(1, 13)])
        self.assertEqual([case["accept"] for case in rows], [False]*8 + [True]*4)
        for case in rows:
            markers = [*case["headers"], "##RRUFFID=SYN", "##XUNITS=cm-1"]
            data = "\n".join(markers + [f"{x},1" for x in range(30)]).encode()
            with self.subTest(case=case["id"]):
                if case["accept"]:
                    self.assertEqual(_decode(data, "example.txt", self.key)["technique"], "Raman")
                else:
                    with self.assertRaisesRegex(ValueError, "拉曼"):
                        _decode(data, "example.txt", self.key)

    def test_no_wrong_source_after_end_or_conflicting_duplicate_headers(self):
        raw = sample()
        ok = _decode(raw + b"\n##END=\n", "reference.txt", self.key)
        self.assertEqual(ok["points"], 501)
        for broken in [raw+b"\n##END=\n299,2", raw+b"\n##ENDnote=1",
                       b"##FILETYPE=FTIR\n"+raw, b"##X UNITS=nm\n"+raw,
                       b"##X FACTOR=2\n"+raw, b"##NPOINTS=500\n"+raw,
                       b"##RRUFFID=WRONG\n"+raw]:
            with self.assertRaises(ValueError):
                _decode(broken, "reference.txt", self.key)

    def test_irregular_grid_enforces_twenty_wavenumbers_in_archive_search(self):
        def write(first, second):
            values = [f"{x},{100 if x == 325 else 95 if x == second else 0}"
                      for x in [first, *range(301, 389)]]
            return ("##NAMES=Test\n##RRUFFID=SYN-IRREG\n##XUNITS=cm-1\n"+"\n".join(values)).encode()
        for first, second, expected in ((300.9, 355, [325,355]), (297, 340, [325]), (300, 345, [325,345])):
            self.load([write(first, second)])
            rows = self.search(source=self.source, action="browse", range=[301,380])["candidates"]
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["reference"], expected)

    def test_unit_and_processing_records(self):
        cases = json.loads(Path(__file__).with_name("raman_reference_cases.json").read_text(encoding="utf-8"))
        self.assertEqual(len(cases), 10)
        for case in cases:
            with self.subTest(case=case["id"]):
                self.assertEqual(_phase(case["filetype"]), case["phase"])
                raw = sample(case["id"], case["xunit"], case["filetype"])
                if case["ok"]:
                    parsed = _decode(raw, "example.txt", self.key)
                    self.assertEqual(parsed["unit_basis"], "header" if case["xunit"] else "package")
                    self.assertEqual(parsed["phase"], case["phase"])
                    self.assertEqual(parsed["unit"], "cm⁻¹")
                else:
                    with self.assertRaisesRegex(ValueError, "单位"):
                        _decode(raw, "example.txt", self.key)
