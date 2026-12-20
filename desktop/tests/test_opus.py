"""Synthetic reader fixtures without original sample data."""
import json
import struct
import unittest
from pathlib import Path

from workbench import analysis, opus


def fixture(tag=4111, **changes):
    params = dict(NPT=11, FXV=4000.0, LXV=500.0, CSF=1.0, DPF=1, DXU="WN")
    params.update(changes)
    status = bytearray()
    for key, value in params.items():
        if key in ("NPT", "DPF"):
            dtype, data = 0, struct.pack("<i", value)
        elif key == "DXU":
            dtype, data = 3, value.encode().ljust(4, b"\0")
        else:
            dtype, data = 1, struct.pack("<d", value)
        status += struct.pack("<3sxHH", key.encode(), dtype, len(data)//2) + data
    status += struct.pack("<3sxHH", b"END", 0, 0)
    directory = [(13312, 9, 24), (tag, 12, 60), (tag | 16, len(status)//4, 108)]
    raw = struct.pack("<4sdIII", b"\n\n\xfe\xfe", 920622., 24, 3, 3)
    raw += b"".join(struct.pack("<III", *entry) for entry in directory)
    return raw + struct.pack("<12i" if params["DPF"] == 2 else "<12f", *range(12)) + status


def asset(raw, kind="ir"):
    return dict(suffix=".123456", mapping={"opus_block": "b1"}, kind=kind, content=raw)


class Opus(unittest.TestCase):
    def test_bad_parameters(self):
        cases = json.loads(Path(__file__).with_name("opus_invalid.json").read_text("utf8"))
        self.assertEqual(len(cases), 10)
        for case in cases:
            with self.subTest(case=case):
                raw = fixture(**{case["field"]: case["value"]})
                self.assertFalse(opus.preview(raw, "ir")["blocks"][0]["available"])
                with self.assertRaises(ValueError):
                    analysis.read_series(asset(raw))

    def test_units_and_padding(self):
        for dpf in (1, 2):
            _, xs, ((_, ys),) = analysis.read_series(asset(fixture(DPF=dpf, CSF=.25)))
            self.assertEqual((xs[0], xs[-1]), (500., 4000.))
            self.assertEqual(ys, [i*.25 for i in reversed(range(11))])
        self.assertEqual(analysis.instrument_signal(asset(fixture()), 0), "ABSORBANCE")
        self.assertEqual(analysis.read_series(asset(fixture(DXU="NM"), "uvvis"))[0], "nm")
        with self.assertRaises(ValueError):
            analysis.read_series(asset(fixture(), "raman"))
        self.assertIn("Raman", analysis.read_series(asset(fixture(10*1024+7), "raman"))[0])

    def test_truncated_overlapping_unselected(self):
        raw = fixture()
        for bad in (raw[:23], raw[:-1], raw[:44] + struct.pack("<I", 40) + raw[48:]):
            with self.assertRaises(ValueError):
                opus.preview(bad, "ir")
        for mapping in (None, {}, {"opus_block": "b2"}, {"opus_block": "b1", "channel": 0}):
            with self.assertRaises(ValueError):
                analysis.read_series(dict(asset(raw), mapping=mapping))
