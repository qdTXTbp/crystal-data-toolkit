"""Synthetic GSAS-II powder CIF exchange examples, not independent benchmarks."""
from unittest import TestCase

from workbench.gsas_pdcif import preview, read


def phase(index, name):
    return f"""data_phase_{index}
_pd_block_id 'demo|phase_{index}|external'
_pd_phase_name '{name}'
_space_group_name_H-M_alt 'P 1'
_cell_length_a 4.025(2)
_cell_length_b 4.50
_cell_length_c 5.61
_cell_angle_alpha 88
_cell_angle_beta 104.2(1)
_cell_angle_gamma 90
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_occupancy
_atom_site_adp_type
_atom_site_U_iso_or_equiv
_atom_site_site_symmetry_multiplicity
Al1 Al -.123(5) 0.20 1.081(2)e0 0.950(12) Uiso .008 1
O1 O 0.333 0.20 0.500 1.0 Uiso .011 1
""".encode()


SINGLE = phase(0, "Model A")
POWDER = b"""data_demo_pwd_0
_pd_block_id 'demo|powder'
_diffrn_radiation_wavelength 1.54060
loop_ _pd_phase_id _pd_phase_block_id _pd_phase_mass_%
2 demo|phase_2|external 0.625(4)
0 demo|phase_0|external 0.375(4)
"""
PD = b"""data_overall
loop_ _pd_phase_block_id
demo|phase_0|external
demo|phase_2|external
""" + SINGLE + phase(2, "Model B") + POWDER


class PowderCif(TestCase):
    def test_links_and_uncertainties(self):
        self.assertEqual(preview(PD), {"blocks": [
            dict(block="demo_pwd_0", phases=2, wavelength=1.5406, quantitative=True)]})
        result = read(PD, "demo_pwd_0", "fraction", 1.5406)
        first, second = result["phases"]
        self.assertEqual((first["相号"], first["相名"], second["相名"]), ("2", "Model B", "Model A"))
        self.assertEqual(first["质量分数 (%)"], 62.5)
        self.assertAlmostEqual(first["标准不确定度 (%)"], 0.4)
        self.assertEqual(first["a (Å) 标准不确定度"], 0.002)
        self.assertEqual(first["空间群"], "P 1")
        self.assertEqual(len(result["sites"]), 4)
        site = result["sites"][0]
        self.assertEqual((site["相号"], site["位点"], site["多重性"]), ("2", "Al1", 1))
        self.assertEqual(site["x 标准不确定度"], .005)
        self.assertAlmostEqual(site["占位 标准不确定度"], .012)
        self.assertIsNone(site["y 标准不确定度"])
        self.assertAlmostEqual(site["z 标准不确定度"], .002)
        self.assertEqual((site["x"], site["z"]), (-.123, 1.081))

    def test_percent_selection_does_not_renormalize(self):
        other = (POWDER.replace(b"pwd_0", b"pwd_1").replace(b"|powder", b"|powder2")
                 .replace(b"0.625(4)", b"62.50(12)").replace(b"0.375(4)", b"37.44")
                 .replace(b"2 demo|", b"'Model B' demo|"))
        self.assertEqual(len(preview(PD + other)["blocks"]), 2)
        first, second = read(PD + other, "demo_pwd_1", "percent", 1.5406)["phases"]
        self.assertEqual(first["相号"], "Model B")
        self.assertEqual(first["标准不确定度 (%)"], .12)
        self.assertEqual(second["质量分数 (%)"], 37.44)
        self.assertIsNone(second["标准不确定度 (%)"])

    def test_structure_only(self):
        self.assertEqual(preview(SINGLE)["blocks"], [
            dict(block="phase_0", phases=1, quantitative=False, wavelength=None)])
        result = read(SINGLE, "phase_0", "none", 1.5406)
        self.assertIsNone(result["phases"][0]["质量分数 (%)"])
        self.assertTrue(any("波长" in w for w in result["warnings"]))
        with self.assertRaises(ValueError):
            read(SINGLE, "phase_0", "percent", 1.5406)

    def test_requires_explicit_scale_block_and_matching_wavelength(self):
        for block, unit, wave in [
            ("phase_0", "fraction", 1.5406), ("demo_pwd_0", "none", 1.5406),
            ("demo_pwd_0", "percent", 1.5406), ("demo_pwd_0", "fraction", 1.5407),
            ("demo_pwd_0", "fraction", float("nan")), ("demo_pwd_0", None, 1.5406),
        ]:
            with self.subTest(block=block, unit=unit, wave=wave), self.assertRaises(ValueError):
                read(PD, block, unit, wave)

    def test_ambiguous_and_incomplete_exchanges(self):
        for old, new in [
            (b"data_phase_2", b"data_Phase_0"),
            (b"2 demo|phase_2", b"2 demo|phase_1"),
            (b"2 demo|phase_2", b"2 demo|phase_0"),
            (b"2 demo|phase_2", b"0 demo|phase_2"),
            (b"'Model B'", b"'Model A'"),
            (b"0.375(4)", b"0.373(4)"),
            (b"0.375(4)", b"?"),
            (b"0.375(4)", b""),
            (b"0.375(4)", b"NaN"),
            (b"0.950(12)", b"1.1"),
            (b"-.123(5)", b"1e999"),
            (b"O1 O", b"Al1 O"),
            (b"beta 104.2(1)", b"beta 178"),
            (b"_diffrn_radiation_wavelength 1.54060", b""),
            (b"_diffrn_radiation_wavelength 1.54060", b"loop_ _diffrn_radiation_wavelength 1.54 1.55"),
        ]:
            with self.subTest(old=old, new=new), self.assertRaises(ValueError):
                read(PD.replace(old, new), "demo_pwd_0", "fraction", 1.5406)
