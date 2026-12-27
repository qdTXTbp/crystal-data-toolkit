"""CIF notices and XRD display geometry. No figure generation or service calls."""
from copy import deepcopy
from unittest import TestCase

from workbench import crystal_warnings, spectrum_output, xrd_phases


class CrystalPresentation522(TestCase):
    def test_identity_only_is_expected_for_p1_but_not_for_missing_or_conflicting_groups(self):
        for name, number in (("P 1", None), ("p1", 1), ("?", 1)):
            source = dict(sg_name=name, it_number=number, warnings=["no_symmetry"])
            fields = crystal_warnings.fields(source)
            self.assertEqual(fields["warnings"], [])
            self.assertEqual(fields["cif_warning_codes"], ["no_symmetry"])
            self.assertIsNot(fields["cif_warning_codes"], source["warnings"])
        for name, number in ((None, None), ("P -1", 2), ("P 1", 2), ("P -1", 1)):
            source = dict(sg_name=name, it_number=number, warnings=["no_symmetry"])
            notes = crystal_warnings.messages(source)
            self.assertIn("恒等操作", notes[0])
            self.assertNotIn("no_symmetry", notes[0])

    def test_unreadable_symmetry_operations_are_not_excused_by_the_space_group(self):
        codes = ["bad_symop:x,z", "no_symmetry", "alt_setting", "future_notice"]
        source = dict(sg_name="P 1", warnings=codes)
        notes = crystal_warnings.messages(source)
        self.assertIn("x,z", notes[0])
        self.assertIn("备选", notes[1])
        self.assertEqual(notes[2], "future_notice")
        self.assertEqual(crystal_warnings.fields(source)["cif_warning_codes"], codes)

    def test_xrd_step_statistics_are_based_on_the_original_grid_only(self):
        for op, xs, expected in (
            ("simulate", [10, 10.25, 10.5, 10.75, 11], [.25, .25]),
            ("compare", [10, 10.25, 10.375, 10.75, 11], [.125, .375]),
        ):
            curve = dict(x=[10, 10.75, 11], y=[2, 8, 3], native_points=len(xs),
                         native=dict(x=xs, y=[2, 2, 4, 8, 3]))
            saved = dict(operation=op, data=dict(series=[curve]))
            old = deepcopy(saved)
            preview = spectrum_output.desktop_view(saved)["data"]["series"][0]
            self.assertNotIn("native", preview)
            self.assertEqual(preview["native_step"], expected)
            self.assertEqual(preview["native_points"], len(xs))
            self.assertEqual(saved, old)
            self.assertEqual(spectrum_output.publication_data(saved)["series"][0]["x"], xs)

    def test_never_guess_a_step_from_a_truncated_grid_or_a_different_profile(self):
        short = dict(x=[5, 6], y=[3, 4])
        full = dict(short, native_points=4, native=dict(x=[5, 5.5, 6], y=[3, 3, 4]))
        for op, curves in (("compare", [short, full]), ("simulate", [full]), ("peaks", [full])):
            preview = spectrum_output.desktop_view(dict(operation=op, data=dict(series=curves)))
            self.assertNotIn("native_step", preview["data"]["series"][0])

    def test_hkl_leaders_do_not_cross_and_separated_peaks_stay_aligned(self):
        isolated = [17.8046, 22.2862]
        self.assertEqual(xrd_phases._label_positions(isolated, 10, 41, 180, 9), isolated)
        for count in (1, 2, 12):
            for angle in (10, 20, 41):
                labels = xrd_phases._label_positions([angle] * count, 10, 41, 85, 8)
                self.assertEqual(len(labels), count)
                self.assertGreater(labels[0], 10)
                self.assertLess(labels[-1], 41)
                self.assertTrue(all(a < b for a, b in zip(labels, labels[1:])))
