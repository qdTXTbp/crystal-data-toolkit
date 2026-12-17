"""Per-sample path checks shared with the CIE analysis dialog."""
from unittest import TestCase

from workbench.workflow_color import confirmed_path


class ColorReviewLimits(TestCase):
    def test_path_limits(self):
        cases = (
            ('valid_lower_limit_unrecorded', None, 1e-06, True),
            ('valid_upper_limit_unrecorded', None, 100000, True),
            ('valid_exact_recorded_match', 2.5, 2.5, True),
            ('valid_near_match_inside_tolerance', 100, 100.000099, True),
            ('invalid_numeric_string', None, '1.2', False),
            ('invalid_boolean_true', None, True, False),
            ('invalid_below_minimum', None, 5e-07, False),
            ('invalid_near_mismatch_outside_tolerance', 100, 100.000101, False),
        )
        for label, recorded, submitted, accepted in cases:
            with self.subTest(label):
                review = dict(token="test", path_mm=recorded)
                answer = dict(token="test", confirmed=True, path_mm=submitted)
                if accepted:
                    self.assertEqual(confirmed_path(review, answer), submitted)
                else:
                    with self.assertRaises(ValueError):
                        confirmed_path(review, answer)
