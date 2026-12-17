import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from server import routes_desktop
from workbench import lattice, publication, tutorial
from workbench.store import Projects


CASES = json.loads(Path(__file__).with_name("lattice_cases.json").read_text())


class LatticeTests(TestCase):
    def test_all_settings_using_metric_tensor(self):
        self.assertEqual({c["system"] for c in CASES},set(lattice.SYSTEMS))
        for case in CASES:
            with self.subTest(system=case["system"]):
                data=lattice.calculate(case)[1]["lattice"]
                a,b,c,*angles=case["cell"]
                p,q,r=np.cos(np.radians(angles))
                g=np.array([[a*a,a*b*r,a*c*q],[a*b*r,b*b,b*c*p],[a*c*q,b*c*p,c*c]])
                h,u=np.array(case["hkl"]),np.array(case["uvw"])
                self.assertAlmostEqual(data["volume"],np.sqrt(np.linalg.det(g)),places=8)
                self.assertAlmostEqual(data["spacing"],1/np.sqrt(h@np.linalg.inv(g)@h),places=10)
                self.assertAlmostEqual(np.linalg.norm(data["direction"]),np.sqrt(u@g@u),places=10)
                self.assertEqual(data["zone"]==0,case["zone"])
                self.assertAlmostEqual(np.dot(data["direction"],data["normal"]),h@u)
                self.assertAlmostEqual(data["inclination"],np.degrees(np.arcsin(min(1,abs(h@u)*data["spacing"]/np.sqrt(u@g@u)))),places=5)

    def test_nonorthogonal(self):
        data=lattice.calculate({**CASES[3],"uvw":[1,0,0],"uvw2":[0,1,0],"hkl2":[0,1,0]})[1]["lattice"]
        self.assertAlmostEqual(data["inclination"],60)
        self.assertAlmostEqual(data["direction_angle"],120)
        self.assertAlmostEqual(data["plane_angle"],60)
        self.assertAlmostEqual(data["spacing"],2*np.sqrt(3))

    def test_limits(self):
        data=routes_desktop.lattice_preview({**CASES[0],"wavelength":2.5})["data"]
        self.assertAlmostEqual(data["lattice"]["two_theta"],60)
        high=routes_desktop.lattice_preview({**CASES[0],"wavelength":6})["data"]
        self.assertNotIn("two_theta", high["lattice"])
        self.assertIn("λ",high["warnings"][0])
        for invalid in (dict(hkl=[0,0,0]),dict(uvw=[True,1,0]),dict(uvw2=[1,0]),
                        dict(wavelength=-1),dict(cell=[1,1,2,90,90,90]),dict(cell=[1,1,1,170,170,170],system="triclinic"),
                        dict(cell=[1,1,1,120,120,120],system="trigonal_rhombo")):
            with self.assertRaises(ValueError):
                lattice.calculate({**CASES[0],**invalid})

    def test_cif_snapshot(self):
        with TemporaryDirectory(dir=Path(__file__).parent) as root:
            db=Projects(Path(root)/"test.sqlite3")
            guide=tutorial.create(db,"xrd")
            project=guide["project"]
            asset=db.result(project,guide["result"])["asset"]
            body=dict(project=project,asset=asset,uvw=[0,1,1],hkl=[1,-1,1])
            with patch.object(routes_desktop,"store",return_value=db):
                preview=routes_desktop.lattice_preview(body)
                self.assertEqual(preview["params"]["system"],"cif")
                with self.assertRaisesRegex(ValueError,"不一致"):
                    routes_desktop.lattice_preview({**body,"cell":[1]*6})
                saved=routes_desktop.project_analyze(dict(project=project,asset=asset,operation="lattice",options=preview["params"]))
                self.assertEqual(preview["data"],saved["data"])
                self.assertTrue(publication.build(saved,"example",{},preview=True).startswith(b"\x89PNG"))
