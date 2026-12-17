"""Offline product checks against frozen, externally generated Gemmi values."""
import hashlib
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import numpy as np
import structurelib as sl
from workbench import analysis, crystal_section, lattice, xrd_phases
from test_crystal_tables import asset

ROOT = Path(__file__).with_name("crystal_refs")
REFERENCE = json.loads((ROOT / "reference.json").read_bytes())
CASES = REFERENCE["structures"]
WAVELENGTH = REFERENCE["wavelength"]


def source(ref):
    raw = (ROOT / ref["file"]).read_bytes()
    if hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest() != ref["sha256"]:
        raise ValueError(ref["file"])
    return dict(content=raw, suffix=".cif", kind="structure")


def measured_geometry(ref, item):
    """Locate the same four periodic images by label and fractional coordinates."""
    atoms = sl.expand(analysis.read_structure(item), merge_disorder=False)
    geo = ref["geometry"]
    if len(atoms) != geo["sites"]:
        raise ValueError(("expanded atom count", len(atoms), geo["sites"]))
    positions = np.array([[a[k] for k in ("fx", "fy", "fz")] for a in atoms])
    picks = []
    for pick in geo["picks"]:
        delta = np.array(pick["frac"]) - positions
        matches = np.max(abs(delta - np.rint(delta)), axis=1) < 2e-5
        idx, = [i for i in np.where(matches)[0] if atoms[i]["label"] == pick["label"]]
        picks.append((idx, np.rint(delta[idx]).astype(int)))
    shifts = np.array([shift for _, shift in picks])
    lower = shifts.min(axis=0)
    reps = (shifts.max(axis=0) - lower + 1).tolist()
    selected = [int(np.ravel_multi_index(shift - lower, reps) * len(atoms) + idx + 1)
                for idx, shift in picks]
    opts = dict(hkl=[1, 1, 1], reps=reps, selected=selected, radius=geo["radius"])
    return crystal_section.calculate(item, opts)[1]["metrics"]


def compare(ref):
    item = source(ref)
    cell = analysis.crystal_table(item, "cell")[1]["rows"][0]
    grid = dict(wavelength=WAVELENGTH, hi=ref["hi"])
    rows = analysis.diffraction(item, grid)[1]["rows"]
    lookup = {(row["h"], row["k"], row["l"]): row for row in rows}
    lines = []
    for line in ref["lines"]:
        hkl = line["hkl"]
        row = lookup[tuple(hkl)]
        cfg = dict(uvw=[1, 0, 0], hkl=hkl, wavelength=WAVELENGTH)
        calc = lattice.calculate(cfg, item)[1]["lattice"]
        lines.append((line, row, calc))
    return cell, lines, measured_geometry(ref, item)


class IndependentCrystals(TestCase):
    def test_sources(self):
        self.assertEqual(len(CASES), 15)
        self.assertEqual(len({c["sha256"] for c in CASES}), 15)
        self.assertEqual({c["system"] for c in CASES}, {
            "triclinic", "monoclinic", "orthorhombic", "tetragonal",
            "trigonal", "hexagonal", "cubic"})
        self.assertEqual(sum(len(c["lines"]) for c in CASES), 45)
        self.assertEqual(sum(c["reported"] is not None for c in CASES), 14)
        self.assertEqual(WAVELENGTH, 1.5406)

    def test_references(self):
        for ref in CASES:
            with self.subTest(file=ref["file"]):
                cell, lines, m = compare(ref)
                self.assertEqual(cell["IT_number"], ref["number"])
                for volume in (ref["volume"], ref["reported"]):
                    if volume is not None:
                        self.assertLessEqual(abs(cell["V_Å³"] / volume - 1), .0001)
                self.assertEqual(len(lines), 3)
                for line, row, calc in lines:
                    self.assertGreater(row["rel"], .00001)
                    for d in (row["d"], calc["spacing"]):
                        self.assertAlmostEqual(d, line["d"], delta=1e-8)
                    for t in (row["two_theta"], calc["two_theta"]):
                        self.assertAlmostEqual(t, line["two_theta"], delta=.02)
                geo = ref["geometry"]
                self.assertEqual(m["几何配位数"], geo["neighbors"])
                for key, value in zip(("A–B", "B–C", "C–D"), geo["distances"]):
                    self.assertAlmostEqual(m[key+" (Å)"], value, delta=.0002)
                for key, value in zip(("A–B–C", "B–C–D"), geo["angles"]):
                    self.assertAlmostEqual(m[key+" (°)"], value, delta=.02)
                delta = (m["A–B–C–D (°)"] - geo["torsion"] + 180) % 360 - 180
                self.assertLessEqual(abs(delta), .02)


class Occupancy(TestCase):
    def test_shared_site(self):
        cases = json.loads(Path(__file__).with_name("cif_occupancy_cases.json").read_bytes())
        self.assertEqual([c["id"] for c in cases], list("abcdefghij"))
        for case in cases:
            first, second = case["occ"]
            for label in ("Ge1", "Si2"):
                with self.subTest(case=case["id"], label=label):
                    item = asset(sites=f"Si1 0 0 0 {first}\n{label} 1 0 0 {second}")
                    data = analysis.crystal_table(item, "sites")[1]
                    self.assertEqual([r["occupancy"] for r in data["rows"]], case["occ"])
                    if case["ok"]:
                        model = analysis.powder_model(analysis.read_structure(item), 1.5406, 90)
                        self.assertEqual(len(model["atoms"]), 2)
                        self.assertTrue(analysis.diffraction(item, {})[1]["rows"])
                    else:
                        with self.assertRaisesRegex(ValueError, "占位率"):
                            analysis.diffraction(item, {})

    def test_partial_sic(self):
        # Independent parser fixture crystals 1.7.0, SiC_partial_site_occ.
        ref = next(c for c in CASES if c["file"] == "cod_1010995.cif")
        item = source(ref)
        item["content"] = item["content"].replace(b"0. 1. 0 d", b"0. 0.75 0 d").replace(
            b"0.25 1. 0 d", b"0.25 0.85 0 d")
        structure = analysis.read_structure(item)
        self.assertEqual(sl.build_model(structure)["chemistry"], {"Si": 3., "C": 3.4})
        result = crystal_section.calculate(item, dict(hkl=[1,0,0], selected=[1], radius=2.2))[1]
        self.assertNotIn("几何配位数", result["metrics"])
        self.assertTrue(any("部分占位" in w for w in result["warnings"]))

    def test_symmetry_shared_site_and_limits(self):
        item = asset(sites="Si1 0.25 0 0 0.67\nSi2 0.75 0 0 0.67")
        item["content"] = item["content"].replace(b"_space_group_symop_operation_xyz 'x,y,z'",
            b"loop_\n_space_group_symop_operation_xyz\n'x,y,z'\n'-x,-y,-z'")
        with self.assertRaisesRegex(ValueError, "超过"):
            analysis.diffraction(item, {})
        with self.assertRaisesRegex(ValueError, "超过"):
            xrd_phases.phase_pattern(item, dict(wavelength=1.5406, fwhm=.12, zero=0, eta=.5),
                                     np.linspace(5, 90, 100), .1)
        parent = dict(params={}, data=dict(metrics=dict(shift=0, scale=1)))
        cfg = dict(grid="measured", scale_mode="none", background="none")
        with patch.object(analysis, "selected_series", return_value=(range(5, 91), [1]*86, "", 0)):
            with self.assertRaisesRegex(ValueError, "超过"):
                analysis.diffraction_difference(item, cfg, {}, parent)
        with self.assertRaisesRegex(ValueError, "倒易格"):
            analysis.diffraction(asset((1000, 1000, 1000, 90, 90, 90)), {})

    def test_full_precision_weighting(self):
        item = asset(sites="Si1 0 0 0 0.33333\nSi2 0 0 0 0.33333\nSi3 0 0 0 0.33334")
        st = analysis.read_structure(item)
        self.assertEqual(sl.build_model(st)["chemistry"]["Si"], 1.)
        split = analysis.powder_model(st, 1.5406, 90)
        whole = analysis.powder_model(analysis.read_structure(asset()), 1.5406, 90)
        self.assertAlmostEqual(sl.structure_factor(split, [1,1,1]),
                               sl.structure_factor(whole, [1,1,1]))
