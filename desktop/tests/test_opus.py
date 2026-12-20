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

    def test_history_is_bounded_file_metadata_only(self):
        from workbench import method_fields
        from workbench.preprocessing import quality
        raw = fixture()
        def append(*logs):
            count = 3+len(logs)
            out = bytearray(raw[:24])
            struct.pack_into("<II", out, 16, count, count)
            out += struct.pack("<III", 13312, count*3, 24)
            for start in (36,48):
                tag, words, off = struct.unpack_from("<III", raw, start)
                out += struct.pack("<III", tag, words, off+12*len(logs))
            payload = raw[60:]
            for tag, log in logs:
                log += b"\x00" * (-len(log)%4)
                out += struct.pack("<III", tag, len(log)//4, 24+count*12+len(payload))
                payload += log
            return bytes(out)+payload

        log = (b'Operator=private\x00Baseline (["C:\\private.0":AB],{BME=2,BPO=64,BCO=0});\r\n'
               b"Smooth(0,{QSP=17});\x00Smooth(0,{QSP=8});\x00Do not Normalize")
        tag = 5 << 19
        text = "平滑\x00Smooth(0,{QSP=25});".encode("utf-16")
        source = append((tag,log),(tag|4111,b"Derivative"),(tag,text))
        info = opus.preview(source, "ir")
        self.assertEqual(info["history"]["block_count"], 2)
        self.assertNotIn("private",json.dumps(info))
        record = asset(source)
        meta = analysis.inspect(record)
        history = meta["opus"]["history"]
        self.assertEqual(history, info["history"])
        self.assertEqual([s["operation"] for s in history["steps"]], ["Baseline","Smooth","Smooth","Smooth"])
        self.assertEqual(history["steps"][0]["parameters"]["BPO"],64)
        self.assertEqual(history["blocks"][0]["skipped"],3)
        record["metadata"] = json.dumps(meta)
        fields = method_fields.embedded(record)
        self.assertIn("QSP=25",json.dumps(fields))
        self.assertNotIn("private",json.dumps(fields))
        _,_,channels = analysis.read_series(record)
        self.assertEqual(channels, analysis.read_series(asset(raw))[2])
        self.assertIn(meta["opus"]["warnings"][0],quality(record, channels[0][1])["flags"])
        self.assertNotIn("history", opus.preview(raw,"ir"))
        self.assertTrue(opus.file_history(append((tag,b"\x80\x80bad")))["limited"])
        many = opus.file_history(append((tag,b"Baseline\x00"*60)))
        self.assertTrue(many["limited"])
        self.assertEqual(len(many["steps"]),32)

    def test_truncated_overlapping_unselected(self):
        raw = fixture()
        for bad in (raw[:23], raw[:-1], raw[:44] + struct.pack("<I", 40) + raw[48:]):
            with self.assertRaises(ValueError):
                opus.preview(bad, "ir")
        for mapping in (None, {}, {"opus_block": "b2"}, {"opus_block": "b1", "channel": 0}):
            with self.assertRaises(ValueError):
                analysis.read_series(dict(asset(raw), mapping=mapping))
