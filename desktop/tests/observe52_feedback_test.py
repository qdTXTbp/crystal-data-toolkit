"""Synthetic verifier tests only. No app, service or desktop is started."""
import unittest

from observe52_feedback import ACTIONS, FIRST_INPUT, WARMUP, ROUNDS, verify


def fixture():
    rows = []
    for index in range(WARMUP + ROUNDS):
        for key, label in ACTIONS.items():
            n = len(rows)+1
            down = n*2_000_000
            measured = index-WARMUP
            delay = 900_000 if measured < 0 else 100_000+measured*1000
            if measured >= ROUNDS-2:
                delay = (200_000,420_000)[measured-ROUNDS+2]
            rows.append(dict(action=key, label=label, round=index+1, warmup=index < WARMUP,
                             target_xy=[55,44], frame_before=n*2-1, frame=n*2,
                             frames_checked=1, down_wall_us=down, submitted_wall_us=down+50,
                             marker_wall_us=down+1100, marker_monotonic_us=1100,
                             clock_offset_us=0, raster_wall_us=down+delay,
                             raster_us=down+delay-100_000, duration_us=delay))
    return dict(mode="release-feedback-private", sha256=FIRST_INPUT, points=100000,
                warmup_rounds=WARMUP, rounds=ROUNDS, device_pixel_ratio=2,
                physical_width=1366, physical_height=768, samples=rows)


class FeedbackVerifier(unittest.TestCase):
    def test_nearest_rank_warmup_and_boundary(self):
        result = verify(fixture())
        for action in ACTIONS:
            item = result[action]
            self.assertEqual((item["n"],item["p95_rank"],item["p95_ms"]), (40,38,137))
            self.assertEqual((item["within_200ms"],item["max_ms"]), (39,420))
        summary = result["all"]
        self.assertEqual((summary["n"],summary["p95_rank"],summary["p95_ms"]), (200,190,137))
        self.assertEqual((summary["within_200ms"],summary["within_percent"]), (195,97.5))

    def test_missing_or_repeated_frame(self):
        for change in ("drop","duplicate","reused","order","outside"):
            with self.subTest(change=change), self.assertRaises(ValueError):
                d = fixture()
                rows = d["samples"]
                if change=="drop":
                    rows.pop(-1)
                elif change=="duplicate":
                    rows[7]["frame"] = rows[6]["frame"]
                elif change=="reused":
                    rows[8]["frame_before"] = rows[8]["frame"]
                elif change=="order":
                    rows[20],rows[21] = rows[21],rows[20]
                else:
                    rows[0]["target_xy"] = [683,33]
                verify(d)

    def test_changed_or_unverified_sample(self):
        for key, bad in (("sha256","0"*64), ("points",99999), ("rounds",39)):
            with self.subTest(field=key), self.assertRaises(ValueError):
                d = fixture()
                d[key] = bad
                verify(d)
        for key,bad in (("warmup", True),("label","旧界面"),("round",1),("frames_checked",0)):
            with self.subTest(field=key), self.assertRaises(ValueError):
                d = fixture()
                d["samples"][-1][key] = bad
                verify(d)

    def test_drift_and_mismatched_raster(self):
        for field in ("clock_offset_us","raster_us","marker_monotonic_us","duration_us",
                      "submitted_wall_us","down_wall_us","raster_wall_us"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                d = fixture()
                d["samples"][21][field] += 10_000
                verify(d)


if __name__ == "__main__":
    unittest.main()
