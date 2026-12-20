"""Only synthetic labels: aliases must describe the original saved units."""
import unittest

from workbench.paper_tables import fields_for, paper_heading


class PreservedUnits(unittest.TestCase):
    def sheet(self, heading, unit=""):
        return fields_for({
            "operation": "sheet_table",
            "params": {"columns": [{"role": "Y", "unit": unit}]},
            "data": {"rows": [{heading: 2.0}]},
        })[heading]

    def test_relabel_keeps_spectral_and_cell_units_once(self):
        for heading, alias, expected in (
            ("C1 Wavelength [nm]", "波长", "波长 [nm]"),
            ("C2 Δν（cm⁻¹）", "峰位", "峰位 （cm⁻¹）"),
            ("C3 2θ(°)", "衍射角", "衍射角 (°)"),
            ("C4 d (Å)", "间距(Å)", "间距(Å)"),
            ("C5 T (%)", "透过率 [%]", "透过率 [%]"),
        ):
            with self.subTest(heading=heading):
                field = self.sheet(heading)
                self.assertEqual(paper_heading(field, alias), expected)
                self.assertEqual(paper_heading(field, ""), heading)
                self.assertEqual(paper_heading(field, expected), expected)

    def test_alias_cannot_relabel_nm_as_um(self):
        field = self.sheet("C1 Wavelength (nm)", "nm")
        with self.assertRaisesRegex(ValueError, "不一致"):
            paper_heading(field, "波长 (μm)")

    def test_compound_explicit_unit_and_non_unit_text(self):
        field = self.sheet("C1 Signal (counts / (s·mW))", "counts / (s·mW)")
        self.assertEqual(paper_heading(field, "响应"), "响应 (counts / (s·mW))")
        description = self.sheet("C2 原谱（同网格）")
        self.assertEqual(paper_heading(description, "原始值"), "原始值")

    def test_instrument_peak_units_survive_alias(self):
        fields = fields_for({"operation": "fit", "params": {},
            "data": {"axis": "2θ (°)", "rows": [{"peak_id": 1, "center": 25.6, "center_err": .1}]}})
        self.assertEqual(paper_heading(fields["center"], "位置"), "位置 (°)")
        self.assertEqual(fields["center"]["error"], "center_err")


if __name__ == "__main__":
    unittest.main()
