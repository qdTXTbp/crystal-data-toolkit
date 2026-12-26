"""Cross-check the accelerated prominence walk and physical distance filter."""
from random import Random
from unittest import TestCase

from core.peaks import _flank_minima, _separated, find_peaks


def axes(first, second):
    xs = [first, *range(301, 389)]
    ys = [100 if x == 325 else 95 if x == second else 0 for x in xs]
    return xs, ys


class PeakSpacing(TestCase):
    def test_no_first_step_assumption_and_inclusive_distance(self):
        for first, second, expected in (
            (300.9, 355, [325, 355]),
            (300, 345, [325, 345]),
            (297, 340, [325]),
            (300, 344, [325])
        ):
            for direction in (1, -1):
                with self.subTest(first=first, second=second, direction=direction):
                    x, y = axes(first, second)
                    found = find_peaks(x[::direction], y[::direction], 20)
                    self.assertEqual(sorted(p['x'] for p in found), expected)

    def test_filter_equals_exhaustive_greedy_reference(self):
        rng = Random(520)
        for step in (1.2, 2, 5, 10.2, 15.25, 20):
            for _ in range(10):
                x = sorted(rng.sample(range(-3000, 3000), 72), reverse=rng.choice([True, False]))
                candidates = sorted([(i, rng.randrange(1, 7), 0) for i in range(len(x))],
                                    key=lambda item: -item[1])
                expected = []
                for row in candidates:
                    i = row[0]
                    if all(abs(i-j) >= 3 and abs(x[i]-x[j]) >= step for j, _, _ in expected):
                        expected.append(row)
                self.assertEqual(_separated(x, candidates, step), sorted(expected))

    def test_prominence_matches_direct_walk_including_equal_height_repeats(self):
        rng = Random(520)
        for y in ([3, 1, 2, 1, 2, 0, 4], [0, 4, 1, 4, 1, 4, 0],
                  *[[rng.randrange(6) for _ in range(64)] for _ in range(40)]):
            keys = set(range(len(y)))
            for direction in (1, -1):
                floors = _flank_minima(y, range(len(y))[::direction], keys)
                for i, value in enumerate(y):
                    j, low = i, value
                    while 0 <= j < len(y) and y[j] <= value:
                        low = min(low, y[j])
                        j -= direction
                    self.assertEqual(floors[i], low)

    def test_extreme_input_cannot_silently_become_a_flat_reference(self):
        with self.assertRaises(ValueError):
            find_peaks(list(range(25)), [1e308] * 25)
