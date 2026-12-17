"""Selective spike repair must never suppress unreviewed narrow lines."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from server import routes_desktop as routes
from workbench import batches, preprocessing, spectral_noise
from workbench.store import Projects


def raw(n=55):
    # Descending input with narrow candidates at 12 and 41.
    return ("shift,channel,other\n" + "".join(
        f"{x},{x + (500 if x in (12, 41) else 0)},{2*x}\n" for x in reversed(range(n)))).encode()


class SpikeReview(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(root.cleanup)
        self.db = Projects(Path(root.name) / "review.sqlite3")
        self.p = self.db.create("synthetic")["id"]
        self.a = self.db.import_file(self.p, "two.csv", "raman", raw())["id"]
        self.asset = self.db.asset(self.p, self.a)
        self.review = dict(channel=0, sigma=8, sha256=hashlib.sha256(raw()).hexdigest(),
                           repair=[dict(x=41, before=541)])
        self.opts = dict(channel=0, sigma=8, spikes="repair", spike_review=self.review)
        mock = patch.object(routes, "store", return_value=self.db)
        mock.start()
        self.addCleanup(mock.stop)

    def test_selective_repair_replay_and_undo(self):
        body = dict(project=self.p, asset=self.a)
        preview = routes.spectrum_preview(dict(body, options=self.opts))
        self.assertFalse(self.db.overview(self.p)["results"])
        self.assertEqual([(c["x"], c["after"], c["repaired"]) for c in preview["candidates"]],
                         [(12, 512, False), (41, 41, True)])
        body.update(operation="preprocess")
        saved = routes.project_analyze(dict(body, options=preview["options"]))
        replay = routes.project_analyze(dict(body, parent=saved["id"]))
        self.assertEqual(replay["data"], saved["data"])
        self.assertEqual(replay["params"]["spike_review"], self.review)
        self.assertEqual(saved["data"]["rows"][12]["despiked"], 512)
        self.assertEqual(saved["data"]["rows"][41]["despiked"], 41)
        with self.assertRaisesRegex(ValueError, "批量模板"):
            batches.save(self.db, dict(project=self.p, result=saved["id"], title="review"))
        clear = routes.spectrum_preview(dict(body, options=dict(spikes="mark", spike_review=None)))
        undo = routes.project_analyze(dict(body, parent=saved["id"], options=clear["options"]))
        self.assertEqual(undo["data"]["rows"][41]["processed"], 541)
        self.assertIsNone(undo["params"]["spike_review"])
        self.assertEqual(undo["params"]["provenance"]["changes"]["spike_review"], [self.review, None])
        self.assertEqual(self.db.asset(self.p, self.a)["content"], raw())

    def test_no_automatic_fallback(self):
        opts = dict(self.opts, spike_review=dict(self.review, repair=[]), step=.5)
        params, out = preprocessing.calculate(self.asset, opts)
        self.assertEqual(out["rows"][24]["despiked"], 512)
        self.assertEqual(out["rows"][82]["despiked"], 541)
        old, automatic = preprocessing.calculate(self.asset, dict(spikes="repair", step=.5))
        self.assertNotIn("spike_review", old)
        self.assertEqual(automatic["rows"][24]["despiked"], 12)
        self.assertEqual(automatic["rows"][82]["despiked"], 41)
        self.assertNotEqual(spectral_noise.processing(params), spectral_noise.processing(old))

    def test_mismatch_rejected(self):
        for fields in [dict(sha256="stale"), dict(sigma=9), dict(channel=False), dict(channel=1),
                       dict(repair=[dict(x=12, before=500)]), dict(repair=[dict(x=11, before=11)]),
                       dict(repair=self.review["repair"]*2), dict(repair=[{}]), dict(repair=[False])]:
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                preprocessing.calculate(self.asset, dict(self.opts, spike_review={**self.review, **fields}))
        for changes in [dict(sigma=9), dict(channel=1), dict(spikes="mark"), dict(spikes="none")]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                preprocessing.calculate(self.asset, {**self.opts, **changes})

    def test_preview_limit_and_endpoints(self):
        content = raw(170)
        asset = dict(self.asset, content=content, sha256=hashlib.sha256(content).hexdigest())
        review = dict(self.review, sha256=asset["sha256"])
        with patch.object(preprocessing.signal, "remove_spikes", return_value=([], [*range(120),169])):
            for x in (0, 105, 169):
                with self.subTest(x=x), self.assertRaises(ValueError):
                    preprocessing.calculate(asset, dict(self.opts,
                        spike_review=dict(review, repair=[dict(x=x, before=x)])))
            _, out = preprocessing.calculate(asset, dict(self.opts, spike_review=review))
            self.assertFalse(out["preprocessing"]["spikes"][0]["selectable"])
            self.assertEqual(out["rows"][105]["despiked"], 105)
            self.assertEqual(sum(c["repaired"] for c in out["preprocessing"]["spikes"]), 1)
