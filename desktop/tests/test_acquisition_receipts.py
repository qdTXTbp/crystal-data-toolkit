"""Acquisition receipts on local synthetic JCAMP files. No device or driver access."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from workbench import instrument_inbox as inbox, instrument_profiles as profiles, workflows
from workbench.store import Projects, input_record


EXAMPLES = Path(__file__).resolve().parents[1] / "docs" / "示例工程"
SINGLE = (EXAMPLES / "JCAMP-差分重复.dx").read_bytes()
LINK = (EXAMPLES / "JCAMP-三谱块.jdx").read_bytes()


class AcquisitionReceipts(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.folder = root / "export"
        self.folder.mkdir()
        self.db = Projects(root / "study.sqlite")
        self.project = self.db.create("合成红外接收")["id"]
        self.clock = 100.
        self.enterContext(patch.object(inbox, "time", SimpleNamespace(monotonic=lambda: self.clock)))
        self.enterContext(patch.dict(inbox._seen, clear=True))
        self.enterContext(patch.object(profiles, "preferences_path", return_value=root / "prefs.json"))
        self.identity = dict(label="教学光谱仪 A", vendor="other", model="LAB-IR-01",
                             software="教学软件 1", firmware="demo-1")
        self.config = dict(self.identity, enabled=True, adapter="files",
                           permissions=["acquire"], evidence="DEMO-ONLY")
        profile = profiles.handle(dict(action="save", kind="ir", profile=self.config))
        self.ref = dict(id=profile["id"], revision=profile["revision"])
        self.path = self.folder / "scan.dx"
        self.path.write_bytes(SINGLE)

    def sidecar(self):
        return self.path.with_name(self.path.name + ".acq.json")

    def receipt(self, status="completed", **changes):
        fields = dict(self.identity, schema="crystal.acquisition/1", run="RUN-01", kind="ir",
                      filename=self.path.name, status=status, started="2025-01-01T00:00:00Z",
                      observed="2025-01-01T00:01:00Z")
        if status == "completed":
            fields["source_sha256"] = sha256(self.path.read_bytes()).hexdigest()
        fields.update(changes)
        raw = json.dumps(fields, ensure_ascii=False).encode("utf-8")
        self.sidecar().write_bytes(raw)
        return sha256(raw).hexdigest()

    def request(self, action, **options):
        body = dict(action=action, project=self.project, kind="ir", folder=str(self.folder),
                    profile=self.ref, require_receipt=True)
        body.update(options)
        return inbox.handle(self.db, {k: v for k, v in body.items() if v is not None})

    def scan(self, **options):
        self.clock += inbox._STABLE + 1
        items = self.request("scan", **options)["items"]
        return next(i for i in items if i["name"] == self.path.name)

    def stable(self, **options):
        self.scan(**options)
        return self.scan(**options)

    def receive(self, receipt=None, **options):
        return self.request("import", name=self.path.name,
                            sha256=sha256(self.path.read_bytes()).hexdigest(),
                            receipt_sha256=receipt, **options)

    def proof(self, reply):
        return input_record(self.db.asset(self.project, reply["id"]))["instrument_source"]

    def test_completed_receipt_survives_archive_and_starts_workflow_once(self):
        flow = workflows.handle(self.db, dict(action="save", title="完成后寻峰", spec=dict(
            schema=1, kind="ir", channel=0, nodes=[
                {"op": "quality", "from": "source", "options": {}},
                {"op": "peaks", "from": "quality", "options": {}},
            ])))
        digest = self.receipt()
        self.assertEqual(self.scan()["status"], "writing")
        ready = self.scan()
        self.assertEqual(ready["status"], "ready")
        self.assertEqual(ready["acquisition"]["sha256"], digest)
        args = dict(automatic=True, template=flow["id"])
        first = self.receive(digest, **args)
        proof = self.proof(first)
        self.assertEqual(proof["profile"]["id"], self.ref["id"])
        self.assertEqual(proof["acquisition"]["run"], "RUN-01")
        self.assertEqual(proof["acquisition"]["status"], "completed")
        self.assertEqual(proof["acquisition"]["sha256"], digest)
        self.assertEqual(proof["source_sha256"], sha256(SINGLE).hexdigest())
        self.assertNotIn("DEMO-ONLY", json.dumps(proof))
        self.assertNotIn("workflow_error", first)
        self.assertEqual(self.stable()["status"], "archived")
        repeated = self.receive(digest, **args)
        self.assertTrue(repeated["reused"])
        self.assertEqual(first["id"], repeated["id"])
        runs = workflows.handle(self.db, dict(action="list", project=self.project))["runs"]
        self.assertEqual([row["id"] for row in runs], [first["run"]])
        self.sidecar().unlink()
        self.assertEqual(self.proof(first), proof)

    def test_missing_and_incomplete_receipts_do_not_authorize_import(self):
        self.assertEqual(self.stable()["status"], "writing")
        with self.assertRaises(ValueError):
            self.receive()
        for status in ("running", "timeout", "failed", "cancelled"):
            with self.subTest(status=status):
                digest = self.receipt(status)
                self.assertEqual(self.stable()["status"], "writing" if status == "running" else "error")
                with self.assertRaises(ValueError):
                    self.receive(digest, automatic=True)
        digest = self.receipt()
        self.assertEqual(self.scan()["status"], "writing")
        self.assertEqual(self.scan()["status"], "ready")
        self.assertFalse(self.receive(digest)["reused"])

    def test_present_receipt_cannot_be_bypassed_by_optional_mode(self):
        for change in (dict(vendor="jasco"), dict(model="other"), dict(software="different"),
                       dict(firmware="v2"), dict(kind="raman"), dict(filename="other.dx"),
                       dict(source_sha256="0"*64), dict(observed="2024-12-31T20:00:00Z"),
                       dict(started="2025-01-01T00:00:00"), dict(schema="crystal.acquisition/2")):
            with self.subTest(change=change):
                digest = self.receipt(**change)
                self.assertEqual(self.stable(require_receipt=False)["status"], "error")
                with self.assertRaises(ValueError):
                    self.receive(digest, require_receipt=False)

    def test_ambiguous_receipts_are_never_ignored_as_optional(self):
        self.receipt()
        valid = self.sidecar().read_bytes()
        for raw in (valid[:-1], valid.replace(b'{', b'{"run":"RUN-02",', 1),
                    valid.replace(b'{', b'{"extra":"not part of this protocol",', 1)):
            with self.subTest(payload=raw):
                self.sidecar().write_bytes(raw)
                self.assertEqual(self.stable(require_receipt=False)["status"], "error")
                with self.assertRaises(ValueError):
                    self.receive(sha256(raw).hexdigest(), require_receipt=False)

    def test_profile_must_still_be_enabled_and_current(self):
        digest = self.receipt()
        self.assertEqual(self.stable()["status"], "ready")
        with self.assertRaises(ValueError):
            self.receive(digest, profile=None, require_receipt=False)
        disabled = profiles.handle(dict(action="save", kind="ir",
                                       profile=dict(self.config, **self.ref, enabled=False)))
        for ref in (self.ref, dict(id=disabled["id"], revision=disabled["revision"])):
            with self.subTest(profile=ref), self.assertRaises(ValueError):
                self.receive(digest, profile=ref)

    def test_replacing_only_receipt_invalidates_both_scan_and_import(self):
        old = self.receipt()
        self.assertEqual(self.stable()["status"], "ready")
        with self.assertRaises(ValueError):
            self.receive()
        new = self.receipt(run="RUN-02")
        with self.assertRaises(ValueError):
            self.receive(old)
        self.assertEqual(self.scan()["status"], "writing")
        self.assertEqual(self.scan()["status"], "ready")
        with self.assertRaises(ValueError):
            self.receive(old)
        self.assertEqual(self.proof(self.receive(new))["acquisition"]["run"], "RUN-02")

    def test_receipt_removed_after_optional_scan(self):
        digest = self.receipt()
        self.assertEqual(self.stable(require_receipt=False)["status"], "ready")
        self.sidecar().unlink()
        with self.assertRaises(ValueError):
            self.receive(digest, require_receipt=False)

    def test_run_id_cannot_move_to_a_different_spectrum(self):
        digest = self.receipt()
        self.stable()
        first = self.receive(digest)
        self.path = self.folder / "other.dx"
        self.path.write_bytes(SINGLE.replace(b"IR D", b"IR E"))
        second_digest = self.receipt()
        self.stable()
        with self.assertRaises(ValueError):
            self.receive(second_digest)
        self.assertEqual(self.proof(first)["acquisition"]["sha256"], digest)

    def test_two_blocks_share_the_receipt_of_one_acquisition(self):
        self.path = self.folder / "multi.jdx"
        self.path.write_bytes(LINK)
        digest = self.receipt()
        items = []
        for block in ("b1", "b2"):
            self.stable()
            result = self.receive(digest, jcamp_selection=dict(block=block, sha256=sha256(LINK).hexdigest()))
            self.assertEqual(self.proof(result)["acquisition"]["sha256"], digest)
            items.append(result["id"])
        self.assertNotEqual(*items)

    def test_legacy_ingest_accepts_no_sidecar_and_forbids_retroactive_attribution(self):
        legacy = dict(profile=None, require_receipt=None)
        self.assertEqual(self.stable(**legacy)["status"], "ready")
        self.assertNotIn("acquisition", self.proof(self.receive(**legacy)))
        self.path = self.folder / "profile.dx"
        self.path.write_bytes(SINGLE.replace(b"IR D", b"IR F"))
        self.stable(require_receipt=False)
        prior = self.receive(require_receipt=False)
        digest = self.receipt()
        self.stable()
        with self.assertRaises(ValueError):
            self.receive(digest)
        self.assertNotIn("acquisition", self.proof(prior))

    def test_receipt_before_spectrum_and_timeout_without_file(self):
        self.path.unlink()
        self.receipt("running")
        self.assertEqual(self.scan()["acquisition"]["run"], "RUN-01")
        self.receipt("timeout")
        self.assertEqual(self.scan()["status"], "error")
        self.path.write_bytes(SINGLE)
        digest = self.receipt()
        self.assertEqual(self.stable()["status"], "ready")
        self.receive(digest)

    def test_archive_and_matrix_require_original_receipt_bytes(self):
        from workbench import acquisition_receipts, instrument_capabilities
        digest = self.receipt()
        self.stable()
        key = self.receive(digest)["id"]
        body = dict(action="capabilities", kind="ir")
        matrix = instrument_capabilities.handle(self.db, body)
        profile, = matrix["items"]
        self.assertEqual(profile["counts"]["receipts"], 1)
        self.assertEqual(profile["counts"]["files"], 1)
        self.assertFalse(profile["can_control"])
        self.assertNotIn("DEMO-ONLY", json.dumps(matrix))
        with self.db.connect() as conn:
            acquisition_receipts.verify_archive(conn)
            conn.execute("""UPDATE assets SET metadata=json_set(metadata,'$._receipt_text',
                json_extract(metadata,'$._receipt_text') || ' ') WHERE id=?""", (key,))
        with self.db.connect() as conn, self.assertRaises(ValueError):
            acquisition_receipts.verify_archive(conn)
        with self.assertRaises(ValueError):
            input_record(self.db.asset(self.project, key))
        with self.assertRaises(ValueError):
            instrument_capabilities.handle(self.db, body)

    def test_unique_method_attachment_link(self):
        from workbench import instrument_methods
        anchor = self.db.import_file(self.project, "reference.dx", "ir", SINGLE.replace(b"IR D", b"IR X"))
        method = self.folder / "method.csv"
        method.write_bytes(b"parameter,value\nmode,absorbance\n")
        args = dict(project=self.project, asset=anchor["id"], title="公开方法", path=str(method),
                    vendor="other", model="LAB-IR-01", software="教学软件 1", firmware="demo-1")
        token = instrument_methods.handle(self.db, args)["review_sha256"]
        saved = instrument_methods.handle(self.db, dict(args, save=True, review_sha256=token))
        digest = self.receipt(method_sha256=sha256(method.read_bytes()).hexdigest())
        self.assertEqual(self.stable()["acquisition"]["method_result"], saved["id"])
        self.assertEqual(self.proof(self.receive(digest))["acquisition"]["method_title"], "公开方法")
