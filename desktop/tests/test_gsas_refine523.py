"""Boundary and compatibility checks. No GSAS-II installation is needed here.

Run verify_refine523.py separately to compare with the official local engine.
"""
from concurrent.futures import CancelledError
from hashlib import sha256
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from verify_gsas_reference import generate
from verify_refine523 import INSTRUMENT
from workbench import gsas_refine as core
from workbench import gsas_refine_cif as cif
from workbench.store import Projects


class Refine(TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory(dir=Path(__file__).resolve().parent, prefix="gsas523-")
        cls.addClassCleanup(temp.cleanup)
        cls.base = Path(temp.name)
        sample = cls.base/"synthetic"
        generate(sample,.036)
        db = Projects(cls.base/"work.sqlite")
        project = db.create("synthetic")["id"]

        def asset(name, kind):
            item = db.import_file(project, name, kind, (sample/name).read_bytes())
            return db.asset(project, item["id"])

        cls.raw = asset("raw.csv","xrd")
        cls.phases = [asset(s+".cif","structure") for s in ("Al", "Ni")]
        cls.options = dict(confirmed=True, wavelength=1.5406, channel=0, weights="sigma",
                           sigma_channel=1, instrument_confirmed=True, instrument=INSTRUMENT)

    def variant(self, content):
        return dict(self.phases[0], content=content, sha256=sha256(content).hexdigest())

    def prepare(self, **changes):
        return core._prepare(self.raw, self.phases, dict(self.options, **changes))

    def test_no_paths_commands_or_unchecked_instrument(self):
        bad = [dict(confirmed=False), dict(instrument_confirmed=False), dict(weights="cps"),
               dict(sigma_channel=0), dict(sigma_channel=True), dict(instrument=None),
               dict(channel=False), dict(weights="counts", channel=1), dict(channel=1),
               dict(script="print(0)"), dict(python="python.exe"), dict(gpx="model.gpx"),
               dict(phases=["wrong"]), dict(phase_sha256=["wrong"]), dict(source_sha256="wrong")]
        for changes in bad:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.prepare(**changes)
        with self.assertRaises(ValueError):
            core.run(self.raw, self.phases, self.options, python="not-real", gsas_root=self.base,
                     scratch=self.base)

    def test_only_calibrated_finite_physical_profile(self):
        for changes in ({"Zero":float("nan")}, {"V":float("inf")}, {"U":"0\nType:PNC"},
                        {"SH/L":0}, {"name":"../../data.gpx"}, {"Polariz.":False},
                        {"Polariz.":1.01}, {"X":-1, "Y":-1}, {"Zero":5.1},
                        {"U":1,"V":-2,"W":.99}, {"X":1.,"Y":-.6,"Z":-.81}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.prepare(instrument={**INSTRUMENT,**changes})

    def test_refinement_plan_and_interval_validation(self):
        for changes in (dict(stages=[]), dict(stages=["zero","zero"]), dict(stages="scale"),
                        dict(stages=["cell","background"]), dict(stages=["script"]),
                        dict(background_terms=0), dict(background_terms=13), dict(cycles=False),
                        dict(cycles=21), dict(excluded_ranges=[[10,120]]),
                        dict(excluded_ranges=[[10,10]]), dict(excluded_ranges=[[2,12]]),
                        dict(excluded_ranges=[[11,12],[12,13]]), dict(excluded_ranges=[[11,"12"]])):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.prepare(**changes)
        params, files, _, xs, _, mask, _ = self.prepare(excluded_ranges=[[30,32]])
        self.assertEqual(params["stages"], ["background", "scale"])
        self.assertEqual((len(xs), sum(mask)), (2201, 41))
        self.assertEqual(set(files), {"data.xye","p01.cif","p02.cif","crystal.instprm","request.json"})
        self.assertEqual(json.loads(files["request.json"])["phases"][1]["alias"], "P02")
        self.assertIn(b"Type:PXC", files["crystal.instprm"])
        self.assertNotIn(b"script", files["request.json"])

    def test_cross_sample_duplicate_and_integrity_errors(self):
        a = self.phases[0]
        same = dict(self.variant(a["content"]+b"# New name\n"),id="new")
        for phases in ([], [a,a], [a,same], [dict(a, kind="table")], [dict(a, project="elsewhere")],
                       [dict(a, content=a["content"]+b"#")], self.phases*5):
            with self.assertRaises(ValueError):
                core._prepare(self.raw, phases, self.options)
        with self.assertRaises(ValueError):
            core._prepare(dict(self.raw,sha256="changed"),self.phases,self.options)

    def test_cif_is_canonical_and_original_never_executed(self):
        original = self.phases[0]["content"]
        raw = original.replace(b"data_Al", b"data_PRIVATE\n_audit_creation_method 'unrelated words'")
        raw = raw.replace(b"Al1 Al", b"secret Al") + b"\n# file://foreign\n"
        result, spec, warnings = cif.prepare(self.variant(raw), self.raw["project"],"P01",1.5406,120.)
        self.assertNotRegex(result, b"PRIVATE|unrelated|secret|foreign")
        self.assertIn(b"A1 Al 0 0 0 1 0.005", result)
        self.assertEqual(spec["sites"], 1)
        self.assertEqual(spec["number"], 225)
        self.assertEqual(warnings, [])
        self.assertEqual(original,self.phases[0]["content"])

    def test_b_to_u_and_full_anisotropic_tensor(self):
        raw = self.phases[0]["content"]
        text = raw.replace(b"_U_iso",b"_B_iso").replace(b"0.005", str(8*math.pi**2*.005).encode())
        canonical, _, _ = cif.prepare(self.variant(text),self.raw["project"],"P01",1.5406,120.)
        self.assertAlmostEqual(float(canonical.split()[-1]), .005)
        tags = b"loop_\n_atom_site_aniso_label\n" + b"".join(
            b"_atom_site_aniso_U_"+c+b"\n" for c in b"11 22 33 12 13 23".split())
        tensor = self.variant(raw + tags + b"Al1 .005 .005 .005 0 0 0\n")
        content, spec, _ = cif.prepare(tensor,self.raw["project"],"P01",1.5406,120.)
        self.assertEqual(spec["anisotropic"], [1])
        self.assertIn(b"A1 0.005 0.005 0.005 0 0 0", content)
        for end in (b"other .005 .005 .005 0 0 0", b"Al1 .005 .005 .005 1 1 1",
                    b"Al1 .005 .005 .005 0 0 ?", b"Al1 .005 .005 .005 0 0"):
            with self.assertRaises(ValueError):
                cif.prepare(self.variant(raw+tags+end),self.raw["project"],"P01",1.5406,120.)

    def test_cif_rejects_ambiguous_or_unsupported_models(self):
        data = self.phases[0]["content"]
        for raw in (data + data, data + b"\nAl2 Al\n", data + b"\nAl1 Al .5 0 0 1 .002\n",
                    data.replace(b"Al1 Al",b"Al1 Xx"), data.replace(b"0 0 0 1 ",b"0 0 0 ? "),
                    data.replace(b"0.005",b"-0.69"),data.replace(b"225",b"225.6"),
                    data.replace(b"F m -3 m", b"other; / bad"),
                    data+b"\n_atom_site_moment.label Fe1\n"):
            with self.subTest(raw=raw[-45:]), self.assertRaises(ValueError):
                cif.prepare(self.variant(raw),self.raw["project"],"P01",1.5406,120.)

    def test_worker_cancel_before_start_and_discard_late_result(self):
        cancel = Event()
        cancel.set()
        with patch.object(core.subprocess, "Popen") as child, self.assertRaises(CancelledError):
            core.run(self.raw,self.phases,self.options,python="",gsas_root="",scratch=self.base,
                     cancel=cancel)
        child.assert_not_called()
        cancel.clear()
        with TemporaryDirectory(dir=self.base) as d:
            root = Path(d)
            (root/"GSASII").mkdir()
            (root/"GSASII/GSASIIscriptable.py").touch()
            scratch = root/"private"
            with patch.object(core, "_run_worker", side_effect=lambda *args:cancel.set()), \
                    patch.object(core, "_assemble") as assemble, self.assertRaises(CancelledError):
                core.run(self.raw,self.phases,self.options,python=Path(__file__).resolve(),gsas_root=root,
                         scratch=scratch,cancel=cancel)
            assemble.assert_not_called()
            self.assertFalse(list(scratch.iterdir()))

    def test_worker_uses_dedicated_paths_and_minimal_environment(self):
        with patch.dict("os.environ", {"EXAMPLE_PRIVATE_VALUE":"never copy"}):
            env = core._env(self.base, self.base/"ref/bin/python")
        self.assertNotIn("EXAMPLE_PRIVATE_VALUE", env)
        for key in ("HOME","TEMP","TMP","LOCALAPPDATA","APPDATA","USERPROFILE"):
            self.assertEqual(env[key], str(self.base))
        self.assertTrue(core._WORKER.is_file())

    def test_full_profile_checks_mask_zero_weight_q_and_residuals(self):
        params, files, _, xs, ys, mask, _ = self.prepare(excluded_ranges=[[30,32]])
        x, y = np.array(xs), np.array(ys)
        w = np.where(y>0, 1./(2+np.arange(len(y))%5)**2, 0.)
        yc = np.full_like(y,80.)
        q = 4*np.pi*np.sin(np.radians((x-.036)/2))/1.5406
        included = np.array(list(mask))==0
        chi2 = float(np.sum(w[included]*(y[included]-yc[included])**2))
        rwp = 100*math.sqrt(chi2/np.sum(w*y*y))
        base = np.column_stack([x,y,w,yc,yc*.5,q,list(mask)])
        result = dict(zero=.036,wavelength=1.5406,stages=[dict(chi2=chi2,rwp=rwp,gof=1.2)])
        with TemporaryDirectory(dir=self.base) as tmp:
            folder = Path(tmp)
            def read(values, info=result):
                values.astype("<f8").tofile(folder/"profile.f64")
                return core._profile(folder, params, files, xs, ys, mask, info)
            rows, metrics = read(base)
            self.assertEqual(rows[400][3:], [None]*4)
            self.assertEqual(rows[440][3:], [None]*4)
            self.assertEqual(rows[441][-1], ys[441]-80)
            self.assertEqual(metrics["正权重点数"], 2159)
            self.assertGreater(metrics["有效点 Rwp (%)"], rwp)
            self.assertEqual(result["rwp_denominator"], "all_observations")
            for col in (0,1,2,3,5,6):
                bad = base.copy()
                bad[3,col] += 1
                with self.subTest(column=col), self.assertRaises(ValueError):
                    read(bad)
            with self.assertRaises(ValueError):
                read(base[1:])
            with self.assertRaises(ValueError):
                read(base, dict(result, wavelength=1.54))
            with self.assertRaises(ValueError):
                read(base, dict(result, stages=[dict(chi2=chi2, rwp=2)]))
