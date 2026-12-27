"""Geometric checks independent of rendering and the choice of face diagonals."""
from itertools import product
import math
import unittest

from structurelib import polyhedra


def shell(points, center=(0., 0., 0.)):
    return polyhedra(dict(
        atoms=[dict(element="Mg", cart=center),
               *(dict(element="O", cart=p) for p in points)],
        bonds=[dict(i=0, j=i + 1) for i in range(len(points))],
        cell_matrix=((10, 0, 0), (0, 10, 0), (0, 0, 10))))


def normal(tri):
    a, b, c = tri
    x, y, z = (t-s for s, t in zip(a, b))
    i, j, k = (t-s for s, t in zip(a, c))
    return (y*k-z*j, z*i-x*k, x*j-y*i)


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


class CoordinationFaceTests(unittest.TestCase):
    def test_square_faces_are_not_painted_twice(self):
        cube = list(product((-1., 1.), repeat=3))
        for pts in (cube, cube[::-1], cube[2:]+cube[:2]):
            with self.subTest(first=pts[0]):
                poly, = shell(pts)
                faces = poly["faces"]
                self.assertEqual((poly["cn"], len(faces)), (8, 12))
                self.assertEqual(len({frozenset(f) for f in faces}), 12)
                self.assertAlmostEqual(sum(math.hypot(*normal(f))/2 for f in faces), 24.)
                self.assertTrue(all(dot(normal(f), f[0]) > 0 for f in faces))
                self.assertAlmostEqual(sum(dot(normal(f), f[0])/6 for f in faces), 8.)

    def test_flat_and_collinear(self):
        pts = [(-1., -1., 1.), (1., -1., 1.), (1., 1., 1.), (-1., 1., 1.),
               (0., 0., 1.), (-1., 0., 1.)]
        for data in (pts, pts[::-1], pts[:3]):
            poly, = shell(data)
            self.assertEqual(poly["cn"], len(data))
            self.assertEqual(len(poly["faces"]), 1 if len(data) == 3 else 2)
            self.assertTrue(all(normal(f)[2] > 0 for f in poly["faces"]))
        self.assertEqual(shell([(1., 0., 0.), (2., 0., 0.), (3., 0., 0.)]), [])

    def test_skew_prism_keeps_three_quads_and_two_triangles(self):
        base = [(0.,0.,0.), (0.,2.,0.), (3.,1.,0.)]
        pts = base + [(x + .2, y + .4, 2.) for x, y, z in base]
        for center in ((1.,1.,1.), (-5.,0.,0.)):
            poly, = shell(pts, center)
            self.assertEqual(len(poly["faces"]), 8)
            self.assertAlmostEqual(sum(dot(normal(f), f[0])/6 for f in poly["faces"]), 6.)

    def test_periodic_image_is_still_a_vertex(self):
        poly, = polyhedra(dict(
            atoms=[dict(element="Mg", cart=(0.,0.,0.)),
                   dict(element="O", cart=(1.,1.,1.))],
            bonds=[dict(i=0, j=1, shift=s, image=any(s)) for s in product((-1,0),repeat=3)],
            cell_matrix=((2,0,0),(0,2,0),(0,0,2))))
        self.assertEqual(sum(n["image"] for n in poly["neighbours"]), 7)
        self.assertEqual(poly["cn"], 8)
        self.assertEqual(len(poly["faces"]), 12)
        self.assertEqual(set(v for f in poly["faces"] for v in f), set(product((-1.,1.), repeat=3)))


if __name__ == "__main__":
    unittest.main()
