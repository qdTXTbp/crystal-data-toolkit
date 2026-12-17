from io import BytesIO
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np
from PIL import Image
from server import routes_desktop as routes
from workbench import coordination,publication
from workbench.store import Projects


CIF = b"""data_demo
_cell_length_a 4
_cell_length_b 4
_cell_length_c 4
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
_space_group_name_H-M_alt 'P 1'
_space_group_IT_number 1
loop_
_space_group_symop_operation_xyz
'x,y,z'
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_occupancy
Si1 Si 0.5 0.5 0.5 1
O1 O 0.0 0.5 0.5 1
O2 O 0.5 0.0 0.5 1
O3 O 0.5 0.5 0.0 1
"""


class Sections(TestCase):
    def setUp(self):
        temp=TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        self.db=Projects(Path(temp.name)/"demo.sqlite3")
        self.p=self.db.create("demo")["id"]
        self.a=self.db.import_file(self.p,"demo.cif","structure",CIF)["id"]
        self.params=dict(hkl=[0,0,1],selected=[1,2],radius=2.01,element="O")

    def test_periodic_octahedron(self):
        result=self.db.calculate(self.p,self.a,"section",self.params)
        data=result["data"]
        m=data["metrics"]
        self.assertAlmostEqual(m["A–B (Å)"],2)
        self.assertEqual(m["几何配位数"],6)
        self.assertAlmostEqual(m["邻位凸包体积 (Å³)"],32/3)
        self.assertAlmostEqual(m["键长畸变指数"],0)
        self.assertEqual(len(data["section"]["hull"]["faces"]),8)
        self.assertEqual(len(data["rows"]),4)
        with ZipFile(BytesIO(publication.build(result,"demo",dict(transparent=True,tiff=True)))) as archive:
            self.assertIn("section-geometry.json",archive.namelist())
            for name in ("figure.png","figure.tiff"):
                with Image.open(BytesIO(archive.read(name))) as image:
                    self.assertEqual(image.getpixel((0,0))[-1],0)
                    self.assertAlmostEqual(image.width,85*300/25.4,delta=1)

    def test_geometry_and_revision(self):
        body=dict(project=self.p,asset=self.a)
        with patch.object(routes,"store",return_value=self.db):
            preview=routes.section_preview(dict(**body,options=dict(hkl=[0,0,1],reps=[2,1,1],thickness=.01)))
            self.assertEqual(len(preview["atoms"]),6)
            self.assertTrue(all(abs(a[-1])<1e-10 for a in preview["atoms"]))
            v1=routes.project_analyze(dict(**body,operation="section",options=self.params))
            v2=routes.project_analyze(dict(**body,operation="section",parent=v1["id"],options=dict(hkl=[1,-1,0],selected=[])))
            self.assertNotIn("neighbors",v2["data"]["section"])
            axes=np.array(v2["data"]["section"]["axes"])
            np.testing.assert_allclose(axes@axes.T,np.eye(3),atol=1e-9)
            for bad in [dict(selected=[1,1]),dict(thickness=-1),dict(selected=[5]),dict(offset=2),dict(reps=[0,1,1])]:
                with self.assertRaises(ValueError):
                    self.db.calculate(self.p,self.a,"section",{**self.params,**bad})

    def test_disorder(self):
        a=self.db.import_file(self.p,"partial.cif","structure",CIF.replace(b"0.0 1\n",b"0.0 0.5\n"))["id"]
        data=self.db.calculate(self.p,a,"section",self.params)["data"]
        self.assertNotIn("几何配位数",data["metrics"])
        self.assertIsNone(data["section"]["hull"])

    def test_hull_and_angles(self):
        cube=coordination.hull(list(product((-1,1),repeat=3)))
        self.assertEqual(len(cube["faces"]),6)
        self.assertAlmostEqual(cube["volume"],8)
        self.assertIsNone(coordination.hull([(0,0,0),(0,0,1),(1,0,1),(1,0,0)]))
        coords=np.array([[1,0,0],[0,0,0],[0,1,0],[0,1,1]],float)
        metrics=coordination.measurements(coords)
        self.assertEqual(metrics["A–B–C (°)"],90)
        self.assertEqual(metrics["A–B–C–D (°)"],-90)
        with self.assertRaisesRegex(ValueError,"共线"):
            coordination.measurements(np.array([[1,0,0],[2,0,0],[3,0,0],[0,1,0]],float))
