"""Role checks for the identified V-730 R2 raw channels. Synthetic inputs only."""
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from unittest import TestCase

from workbench import beam_correction, beam_plot, beam_records
from workbench.store import Projects


def binary(container, code, intensity, model):
    data = bytearray(0x740 + 5 * 4)
    data[:4] = b"L~S "
    struct.pack_into("<16s", data, 8, container.encode("ascii"))
    struct.pack_into("<16s", data, 32, b"R2.0.0")
    struct.pack_into("<32s", data, 320, model.encode("ascii"))
    struct.pack_into("<I3dII", data, 132, 5, 700., 680., -5., 0x10000103, code)
    struct.pack_into("<I", data, 200, 20)
    struct.pack_into("<5f", data, 0x740, *([intensity] * 5))
    return bytes(data)


class BeamRoles(TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(temp.cleanup)
        self.db = Projects(Path(temp.name) / "beam.sqlite")
        self.project = self.db.create("V-730 roles")["id"]

    def add(self, code, value, container="SPECMAN", model="V-730"):
        # Misleading filenames must not override header roles.
        filename = ("reference" if code == 10 else "sample") + (".jws" if container == "SPECMAN" else ".jrs")
        raw = binary(container, code, value, model)
        return self.db.import_file(self.project, filename, "uvvis", raw)["id"]

    def body(self, sample, reference, dark=None):
        options = dict(mode="fraction", align="exact", confirmed=True, channel=0,
                       reference=dict(asset=reference, channel=0))
        if dark:
            options["dark"] = dict(asset=dark, channel=0)
        return dict(project=self.project, asset=sample, options=options, action="preview")

    def test_roles_report_and_derived_source(self):
        for container in ("SPECMAN", "SPECIRM"):
            with self.subTest(container=container):
                body = self.body(self.add(10, 1., container), self.add(9, 2., container))
                preview = beam_records.handle(self.db, body)
                saved = beam_records.handle(self.db, dict(body, action="save", review_sha256=preview["review_sha256"]))
                record = self.db.result(self.project, saved["id"])
                data = record["data"]
                self.assertEqual(data["beam_points"]["value"], [.5] * 5)
                info = data["beam_correction"]["sources"]
                self.assertEqual([s["jasco_beam"]["code"] for s in info], [10, 9])
                self.assertEqual([s["jasco_beam"]["role"] for s in info], ["sample", "reference"])
                report = beam_plot.report(data)
                self.assertIn(f"V-730 · {container} R2.0.0", report)
                self.assertIn("代码 10 · 样品光束", report)
                self.assertIn("代码 9 · 参考光束", report)
                derived = beam_records.handle(self.db, dict(project=self.project, action="derive", result=saved["id"]))
                asset = self.db.asset(self.project, derived["asset"])
                beam_records.verify_asset(self.db, asset, unit="fraction")
                self.assertEqual(json.loads(asset["metadata"])["derivation"]["sources"], info)

    def test_reverse_wrong_reference_and_dark_are_refused(self):
        s, r = self.add(10, 1.), self.add(9, 2., "SPECIRM")
        for body, code in ((self.body(r, s), 9), (self.body(s, self.add(10, 2.)), 10),
                           (self.body(s, r, self.add(9, .1)), 9), (self.body(s, r, self.add(10, .1)), 10)):
            for action in ("preview", "save"):
                with self.subTest(body=body, action=action):
                    with self.assertRaisesRegex(ValueError, f"V-730 代码 {code}"):
                        beam_records.handle(self.db, dict(body, action=action, review_sha256="0" * 64))

    def test_unknown_model_is_manual_and_tampered_metadata_fails(self):
        body = self.body(self.add(9, 1., model="V-999"), self.add(10, 2., model="V-999"))
        result = beam_records.handle(self.db, body)
        self.assertTrue(all("jasco_beam" not in s for s in result["beam_correction"]["sources"]))
        asset = self.db.asset(self.project, self.add(10, 3.))
        meta = json.loads(asset["metadata"])
        meta["jws"]["signals"][0]["code"] = 9
        with self.assertRaisesRegex(ValueError, "归档文件头不一致"):
            beam_correction.checked_jasco_beam(asset, meta, 0, "reference")
