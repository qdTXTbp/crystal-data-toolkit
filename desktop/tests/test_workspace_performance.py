"""The private Release measurement must fail closed on incomplete results."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from measure_workspace import verify, MODE, specimen


class WorkspacePerformanceTests(unittest.TestCase):
    def setUp(self):
        self.hashes = [format(i,'064x') for i in range(5)]
        self.report = dict(mode=MODE, physical_width=1366, physical_height=768,
                           device_pixel_ratio=1.25, flutter_peak_rss_bytes=200000000,
                           median_ms=3000, meets_3s=True, spectrum_trials=[])
        for i, ms in enumerate((3001,500,3000,3090,680)):
            self.report['spectrum_trials'].append(dict(points=1000000,channels=2,probe_x=500000,
                probe_y=11,frame=i+100,interactive_ms=ms,checked_ms=80,imported_ms=300,
                overview_ms=400,sha256=self.hashes[i],scroll_required=False))
        for key, scope, bonds in (('crystal_sync','ProjectsDialog/CrystalSync',0),
                                  ('ball_stick','HomePage/Struct3View',2700)):
            self.report[key]=dict(scope=scope,bonds=bonds,atoms=1000,input='synthetic-cif-pointer-drag',
                pointer_moves=370,animation_callbacks=365,camera_frames=365,rasterized_frames=360,
                elapsed_us=12000000,fps=30,meets_30fps=True)

    def test_default_crystal_bonds_reach_the_renderer(self):
        import tempfile
        sys.path.insert(0,str(HERE.parent))
        import structurelib as sl
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            path=Path(tmp)/"fixture.cif"
            specimen(path)
            model=sl.build_model(sl.parse_cif(path.read_text(encoding="ascii")))
            self.assertEqual(len(model["atoms"]),1000)
            self.assertEqual(len(model["bonds"]),3000)
            self.assertEqual(sum(not b["image"] for b in model["bonds"]),2700)

    def test_boundary_and_honest_miss(self):
        verify(self.report,self.hashes)
        self.report['spectrum_trials'][2]['interactive_ms']=3000.1
        self.report.update(median_ms=3000.1,meets_3s=False)
        self.report['ball_stick'].update(rasterized_frames=350,fps=350/12,meets_30fps=False)
        verify(self.report,self.hashes)

    def test_reject_invalid_fields(self):
        cases=json.loads((HERE/'workspace_perf_invalid.json').read_text(encoding='utf8'))
        self.assertEqual([v['field'] for v in cases],
                         ['points','channels','probe_x','probe_y','interactive_ms','frame'])
        for case in cases:
            with self.subTest(case=case),self.assertRaises(ValueError):
                changed=deepcopy(self.report)
                changed['spectrum_trials'][0][case['field']]=case['value']
                verify(changed,self.hashes)

    def test_missing_swapped_or_duplicated_measurements(self):
        for key,value in (('frame',100),('sha256',self.hashes[0]),('overview_ms',600),
                          ('imported_ms',float('nan')),('interactive_ms',True),('scroll_required',1)):
            with self.subTest(key=key),self.assertRaises(ValueError):
                changed=deepcopy(self.report)
                changed['spectrum_trials'][1][key]=value
                verify(changed,self.hashes)
        with self.assertRaises(ValueError):
            verify(self.report,self.hashes[::-1])
        self.report['spectrum_trials'].pop()
        with self.assertRaises(ValueError):
            verify(self.report,self.hashes)

    def test_reject_fake_rotation(self):
        for key,value in (('camera_frames',20),('pointer_moves',100),('scope','bare widget'),
                          ('bonds',0),('elapsed_us',11000000),('fps',31),('meets_30fps',False)):
            with self.subTest(key=key),self.assertRaises(ValueError):
                changed=deepcopy(self.report)
                changed['ball_stick'][key]=value
                verify(changed,self.hashes)


if __name__=='__main__':
    unittest.main()
